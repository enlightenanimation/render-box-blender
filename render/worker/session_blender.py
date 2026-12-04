"""The in-Blender half of a render session: Blender keeps the scene loaded and renders one call at a time.

``session_server.py`` starts Blender as uid 1000 on the session's blend file with this script, ``blender -b
--factory-startup --disable-autoexec -noaudio <blend> --python-exit-code 3 --python session_blender.py -- --socket
<path> --compute cpu|gpu``. The script connects to the server's Unix socket and speaks newline-delimited JSON:

- once the file is loaded it turns on Cycles' persistent data for the loaded scene (``hold_render_data``), then sends
  ``{"hello": true, "blender", "file", "engine", "persistent_data"}`` (the server times the start and the load, the
  cost a session pays once instead of on every call);
- for each ``{"seq", "patch", "max_samples", "out", "max_frames"}`` it applies the checked patch and the device rule
  (``blender_scene.apply``, with the session op's sample bound ``max_samples``), renders the patched frame range (the file's current frame alone when the patch names no
  range) to ``<out>/frame_####`` with ``bpy.ops.render.render(animation=True)``, restores the scene
  (``Undo.restore``) whatever happened, and answers ``{"seq", "ok": true, "files", "engine", "gpu", "render_s"}`` or
  ``{"seq", "ok": false, "error", "fatal"}``. A range of more than ``max_frames`` frames (the call's output slots)
  renders nothing and answers ``OUTPUT_SLOTS_EXCEEDED``. ``fatal`` is true when the render ran on the wrong
  device (``BLENDER_GPU_UNAVAILABLE``): the server ends the session rather than keep a cache that renders wrong;
- ``{"seq", "exec", "out", "reload"?}`` first reloads every image and library whose file is one of ``reload`` (the
  world files the server just wrote into the project; ``reload_files``), named in the answer's ``reloaded``, then
  runs the Python text against the live scene with ``bpy`` in its globals, its stdout and
  stderr (and a traceback, if it raised) written to ``<out>/stdout.txt``; what it changed stays for the calls after
  it, and an exception is named in ``exec_error`` beside the file, never a lost session;
- ``{"seq", "save": true, "out"}`` writes the live scene as ``<out>/scene.blend`` (a compressed copy; the loaded file
  is unchanged), with the scene's own ``use_persistent_data``: the file's value, or the value an ``exec`` set when it
  changed the flag (an ``exec`` that writes the value the flag already holds, on, is not seen), so the copy carries no
  setting the caller never made;
- ``{"quit": true}``, or the socket closing, ends Blender.

Kernels, shaders, the BVH and the loaded textures stay in this process between calls; nothing a patch changed survives
its call, so a session render equals the one-shot render of the same file and patch, until an ``exec`` changes the
scene on purpose (``save`` then hands back the file that reproduces it).

**Persistent data.** Without ``scene.render.use_persistent_data`` Cycles frees its render session after every render
and the next call rebuilds the scene: the sync, the BVH, the image upload. A held session and a warm state (both run
this script; a one-shot render never does) turn it on once, after the load. Cycles then keeps its session in the
scene's render and on the next render re-syncs only what the dependency graph tagged since; every patch key and
``Undo.restore`` sets plain RNA properties (transforms, ``hide_render``, a socket's ``default_value``, the camera, the
frame range, samples, the device), each of which tags its datablock as the viewport's live render relies on, so an
edited scene renders the edit. A changed device, sample count or resolution resets the Cycles session itself. What
persistent data also changes: Cycles builds a dynamic BVH instead of the static one a single background render
builds (``BlenderSync::get_scene_params``), and memory grows by the kept scene. That BVH choice is why a session
frame's byte-equality to the one-shot frame is a cloud check, not an assumption (render-engine.md, Sessions).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import socket
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import blender_scene  # noqa: E402


def _arguments(argv: list[str]) -> tuple[str, str]:
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    values = dict(zip(tail[::2], tail[1::2]))
    if "--socket" not in values or values.get("--compute") not in blender_scene.COMPUTE:
        raise SystemExit("session_blender.py needs -- --socket <path> --compute cpu|gpu")
    return values["--socket"], values["--compute"]


def hold_render_data(bpy) -> bool:
    """Turn on Cycles' persistent data for the loaded scene, so a held Blender keeps the synced scene and its BVH
    between renders (module docstring). Returns the file's own value, which ``save_one`` writes back into its copy."""
    render = bpy.context.scene.render
    own = bool(render.use_persistent_data)
    render.use_persistent_data = True
    return own


def render_one(bpy, message: dict, compute: str) -> dict:
    """One call: patch, render, restore. Never raises; the answer names any failure."""
    seq = message.get("seq")
    started = time.monotonic()
    try:
        max_samples = int(message["max_samples"])
        patch = blender_scene.validate_patch(message.get("patch") or {}, compute=compute, max_samples=max_samples)
        out = message["out"]
        os.makedirs(out, exist_ok=True)
        undo = blender_scene.apply(bpy, patch, compute, max_samples)
        try:
            scene = bpy.context.scene
            engine = scene.render.engine
            if "frame_start" not in patch:
                undo.set(scene, "frame_start", scene.frame_current)
                undo.set(scene, "frame_end", scene.frame_current)
            frames = scene.frame_end - scene.frame_start + 1
            if frames > int(message.get("max_frames") or 0):
                raise RuntimeError(f"OUTPUT_SLOTS_EXCEEDED: {frames} frames do not fit the call's "
                                   f"{message.get('max_frames')} output slots")
            undo.set(scene.render, "filepath", os.path.join(out, "frame_####"))
            bpy.ops.render.render(animation=True)
        finally:
            undo.restore()
        refusal = blender_scene.gpu_check(compute, engine)
        if refusal:
            return {"seq": seq, "ok": False, "error": refusal, "fatal": True}
        return {"seq": seq, "ok": True, "files": sorted(os.listdir(out)), "engine": engine,
                "gpu": blender_scene.gpu_libraries(), "render_s": round(time.monotonic() - started, 3)}
    except Exception as error:  # noqa: BLE001 - every failure is this call's answer, and the scene was restored
        return {"seq": seq, "ok": False, "error": f"{type(error).__name__}: {str(error)[:1500]}", "fatal": False}


#: The most of an exec's stdout kept in ``stdout.txt``.
STDOUT_MAX_BYTES = 1024 * 1024


def reload_files(bpy, paths) -> list[str]:
    """The images (from a file, not packed) and linked libraries whose file is one of ``paths`` reloaded from disk:
    their names. A file nothing in the scene uses yet is only on disk, for the Python that comes next."""
    wanted = {os.path.realpath(p) for p in paths or ()}
    if not wanted:
        return []
    done = []
    for image in bpy.data.images:
        if image.source in ("FILE", "SEQUENCE", "TILED") and image.filepath and image.packed_file is None and \
                os.path.realpath(bpy.path.abspath(image.filepath, library=image.library)) in wanted:
            image.reload()
            done.append(image.name)
    for library in bpy.data.libraries:
        if os.path.realpath(bpy.path.abspath(library.filepath)) in wanted:
            library.reload()
            done.append(library.name)
    return done


def exec_one(bpy, message: dict) -> dict:
    """One ``exec``: the changed files reloaded, then the text run against the live scene, its output to
    ``stdout.txt``. Never raises."""
    seq, started = message.get("seq"), time.monotonic()
    try:
        out = message["out"]
        os.makedirs(out, exist_ok=True)
        reloaded = reload_files(bpy, message.get("reload"))
        buffer, failure = io.StringIO(), None
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                exec(compile(str(message["exec"]), "<session exec>", "exec"),  # noqa: S102 - the caller's own session
                     {"bpy": bpy, "__name__": "__session__"})
            except Exception as error:  # noqa: BLE001 - the caller's code; its traceback is its answer
                traceback.print_exc()
                failure = f"{type(error).__name__}: {str(error)[:500]}"
        with open(os.path.join(out, "stdout.txt"), "wb") as handle:
            handle.write(buffer.getvalue().encode("utf-8", "replace")[-STDOUT_MAX_BYTES:])
        return {"seq": seq, "ok": True, "files": ["stdout.txt"], "exec_error": failure,
                **({"reloaded": reloaded} if reloaded else {}),
                "engine": bpy.context.scene.render.engine, "render_s": round(time.monotonic() - started, 3)}
    except Exception as error:  # noqa: BLE001 - the output could not be written
        return {"seq": seq, "ok": False, "error": f"{type(error).__name__}: {str(error)[:1500]}", "fatal": False}


def save_one(bpy, message: dict, file_persistent: bool = False) -> dict:
    """One ``save``: the live scene written as ``scene.blend``, with the scene's own ``use_persistent_data``
    (``file_persistent``: the file's value, or the one an ``exec`` changed it to) rather than the session's. Never
    raises. Turning the flag off for the copy frees Cycles' kept
    scene, so the render after a save rebuilds it once."""
    seq, started = message.get("seq"), time.monotonic()
    try:
        out = message["out"]
        os.makedirs(out, exist_ok=True)
        render = bpy.context.scene.render
        held = render.use_persistent_data
        render.use_persistent_data = file_persistent
        try:
            # The copy goes back into the world at the scene's own path, so its relative links (//tex/a.png) must
            # stay as written: Blender's default rewrites them against out/, and the next machine finds no texture.
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "scene.blend"), copy=True, compress=True,
                                        relative_remap=False)
        finally:
            render.use_persistent_data = held
        return {"seq": seq, "ok": True, "files": ["scene.blend"], "engine": bpy.context.scene.render.engine,
                "render_s": round(time.monotonic() - started, 3)}
    except Exception as error:  # noqa: BLE001 - every failure is this call's answer
        return {"seq": seq, "ok": False, "error": f"{type(error).__name__}: {str(error)[:1500]}", "fatal": False}


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    path, compute = _arguments(sys.argv)
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.connect(path)
    stream = connection.makefile("rwb")

    def send(doc: dict) -> None:
        if "seq" in doc:   # the server closes the call's log once it has read this line (session_server.ANSWERED)
            sys.stdout.flush()
            os.write(1, b"render_session: answered %d\n" % doc["seq"])
        stream.write(json.dumps(doc).encode() + b"\n")
        stream.flush()

    saved_persistent = hold_render_data(bpy)
    send({"hello": True, "blender": bpy.app.version_string, "file": bpy.data.filepath,
          "engine": bpy.context.scene.render.engine,
          "persistent_data": bool(bpy.context.scene.render.use_persistent_data)})
    for line in stream:
        message = json.loads(line)
        if message.get("quit"):
            break
        if "exec" in message:
            before = bpy.context.scene.render.use_persistent_data
            send(exec_one(bpy, message))
            after = bpy.context.scene.render.use_persistent_data
            if after != before:  # the exec set the flag itself: from now on that is the scene's own value
                saved_persistent = bool(after)
        elif message.get("save"):
            send(save_one(bpy, message, saved_persistent))
        else:
            send(render_one(bpy, message, compute))
    connection.close()


if __name__ == "__main__":
    main()
