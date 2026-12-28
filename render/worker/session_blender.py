"""The in-Blender half of a render session: Blender keeps the scene loaded and renders one call at a time.

``session_server.py`` starts Blender as uid 1000 on the session's blend file with this script, ``blender -b
--factory-startup --disable-autoexec -noaudio <blend> --python-exit-code 3 --python session_blender.py -- --socket
<path> --compute cpu|gpu``. The script connects to the server's Unix socket and speaks newline-delimited JSON:

- once the file is loaded it turns on Cycles' persistent data for the loaded scene (``hold_render_data``), then sends
  ``{"hello": true, "blender", "file", "engine", "persistent_data"}`` (the server times the start and the load, the
  cost a session pays once instead of on every call);
- for each ``{"seq", "patch", "max_samples", "out", "max_frames", "reload"?}`` it first reloads the images and
  libraries whose file is one of ``reload`` (a world writer's render, as an ``exec`` below: the world's changed files
  are drawn, never the copies loaded before, 10 Dec 2026), named in the answer's ``reloaded``, then applies the checked
  patch and the device rule
  (``blender_scene.apply``, with the session op's sample bound ``max_samples``), renders the patched frame range (the file's current frame alone when the patch names no
  range) to ``<out>/frame_####`` with ``bpy.ops.render.render(animation=True)``, restores the scene
  (``Undo.restore``) whatever happened, and answers ``{"seq", "ok": true, "files", "engine", "gpu", "render_s"}`` or
  ``{"seq", "ok": false, "error", "fatal"}``. A range of more than ``max_frames`` frames (the call's output slots)
  renders nothing and answers ``OUTPUT_SLOTS_EXCEEDED``. ``fatal`` is true when the render ran on the wrong
  device (``BLENDER_GPU_UNAVAILABLE``): the server ends the session rather than keep a cache that renders wrong;
- with ``"script": <path>`` beside the patch (a warm state's ``blender.render`` call with a script; Scripts below) the
  file runs first, as ``blender --python <script>`` runs it in a one-shot render, then the patch, the render and the
  restore, and then the scene is reset; the answer may carry ``"retire": <reason>``, after which the server ends the
  state;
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

Every answer to a render, ``exec`` or ``save`` carries ``"facts"``: the scene's facts (``blender_facts.collect``,
``render.scene_facts.v1``: objects, materials, missing textures and libraries, unapplied scale, closed meshes'
signed volumes, bounds, cameras and lights), read after the render and before its patch is undone, after an
``exec`` ran, or as a ``save`` wrote the scene. ``session_server`` judges them (``scene_facts``) into the call's
``metrics.json``, so the call's record names what is wrong with the scene. Collecting them never fails a call: an
error is ``{"error": ...}`` in their place, and a worker without ``blender_facts.py`` sends none.

Kernels, shaders, the BVH and the loaded textures stay in this process between calls; nothing a patch changed survives
its call, so a session render equals the one-shot render of the same file and patch, until an ``exec`` changes the
scene on purpose (``save`` then hands back the file that reproduces it).

**Scripts** (8 Dec 2026). A one-shot ``blender.render`` with a script starts Blender, loads the file and runs the
script before the scene rule; a warm state skips the start and the load. The script runs with ``__name__`` ``"__main__"``
and its own ``__file__``, and with the ``sys.argv`` of that one-shot render from the ``--`` on (``--compute`` and the
call's ``--patch``, where a script reads its frame range); a ``SystemExit`` is the call's failure, as its exit code
fails a one-shot render. After the render, whatever happened, ``Reset.after`` loads the state's file again (``open_mainfile``, no UI, no autoexec), turns
persistent data back on, puts the app handlers, ``sys.path``, ``sys.argv`` and working directory back, and
answers ``retire`` when the file could not be loaded again, after ``RECYCLE_CALLS`` scripted calls, or when this
process has grown ``RECYCLE_GROWTH_BYTES`` since its hello. What a reload does not undo (modules the script imported,
classes it registered, timers, preferences, a child process it left running) stays in this process until it retires;
the engine shares a state only between its tenant's calls in one scope (``dispatcher._state_place``). The reload drops
the scene Cycles held, so a scripted call saves Blender's start and its compiled kernels, not the scene's sync.

**Persistent data.** Without ``scene.render.use_persistent_data`` Cycles frees its render session after every render
and the next call rebuilds the scene: the sync, the BVH, the image upload. A held session and a warm state (both run
this script; a one-shot render sets it for a run of frames on CPU alone, ``blender_scene.keep_between_frames``) turn it on once, after the load. Cycles then keeps its session in the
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


def facts_of(bpy) -> dict:
    """The live scene's facts, or ``{"error"}``; never raises (module docstring)."""
    try:
        import blender_facts  # noqa: PLC0415 - beside this file; a worker baked before it sends no facts

        return blender_facts.collect(bpy)
    except Exception as error:  # noqa: BLE001 - facts are evidence beside the answer, never the answer
        return {"error": f"{type(error).__name__}: {str(error)[:300]}"}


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


#: A state that ran this many scripted calls, or whose process grew this much since its hello, retires (Scripts).
RECYCLE_CALLS = 50
RECYCLE_GROWTH_BYTES = 2 * 1024 ** 3


def run_script(path: str, compute: str, patch: dict) -> None:
    """The caller's script on the live scene, as ``blender --python <path>`` runs it; ``SystemExit`` is a failure. The
    arguments after ``--`` are the one-shot render's (``ops_gpu.blender_argv``) and stay until ``Reset.after``, so the
    handlers the script adds see them too. Until 20 Dec 2026 a script saw this process's own: the eleven film tutorials
    found no ``--patch``, took their block for frame 1, and joined no film from frames 52 to 57."""
    sys.argv = [sys.argv[0], "--python", path, "--", "--compute", compute,
                "--patch", json.dumps(patch, sort_keys=True, separators=(",", ":"))]
    with open(path, "rb") as handle:
        code = compile(handle.read(), path, "exec")
    try:
        exec(code, {"__name__": "__main__", "__file__": path, "__builtins__": __builtins__})  # noqa: S102 - the caller's script, as a one-shot render runs it
    except SystemExit as stop:
        raise RuntimeError(f"the script exited {stop.code}") from None


def resident_bytes() -> int:
    """This process's resident memory (Linux ``/proc``); 0 where there is none."""
    try:
        with open("/proc/self/statm") as handle:
            return int(handle.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return 0


class Reset:
    """What a scripted call leaves is put back after it (module docstring, Scripts)."""

    def __init__(self, bpy, file: str) -> None:
        self.file, self.calls, self.base = file, 0, resident_bytes()
        self.handlers = {name: list(value) for name, value in self._handler_lists(bpy)}
        self.path, self.argv, self.cwd = list(sys.path), list(sys.argv), os.getcwd()

    @staticmethod
    def _handler_lists(bpy):
        handlers = getattr(bpy.app, "handlers", None)
        for name in dir(handlers) if handlers is not None else ():
            value = getattr(handlers, name, None)
            if isinstance(value, list):
                yield name, value

    def after(self, bpy) -> dict:
        """Reset the process for the next call: ``{}``, or ``{"retire": reason}``."""
        self.calls += 1
        try:
            for name, value in self._handler_lists(bpy):
                kept = self.handlers.get(name, [])
                value[:] = [fn for fn in value if any(fn is k for k in kept)]
            sys.path[:], sys.argv = self.path, list(self.argv)
            os.chdir(self.cwd)
            bpy.ops.wm.open_mainfile(filepath=self.file, load_ui=False, use_scripts=False)
            hold_render_data(bpy)
        except Exception as error:  # noqa: BLE001 - a scene that cannot be put back is never rendered again
            return {"retire": f"the scene could not be loaded again: {type(error).__name__}: {str(error)[:300]}"}
        if self.calls >= RECYCLE_CALLS:
            return {"retire": f"{self.calls} scripted calls"}
        grown = resident_bytes() - self.base
        if grown > RECYCLE_GROWTH_BYTES:
            return {"retire": f"grew {grown // 1024 ** 2} MiB since it loaded"}
        return {}


def render_one(bpy, message: dict, compute: str) -> dict:
    """One call: the script if any, patch, render, restore. Never raises; the answer names any failure."""
    seq = message.get("seq")
    started = time.monotonic()
    try:
        max_samples = int(message["max_samples"])
        patch = blender_scene.validate_patch(message.get("patch") or {}, compute=compute, max_samples=max_samples)
        out = message["out"]
        os.makedirs(out, exist_ok=True)
        reloaded = reload_files(bpy, message.get("reload"))   # a writer's render draws the files it just brought
        if message.get("script"):
            run_script(str(message["script"]), compute, patch)
        undo = blender_scene.apply(bpy, patch, compute, max_samples)
        try:
            scene = bpy.context.scene
            if RESYNC:
                # Cycles' persistent data keeps the images it synced; image.reload() refreshes Blender's copy only,
                # so the first render after a reload (this call's or an exec's) syncs afresh, then holds again
                # (live 10 Dec 2026: a session's plane stayed red after its world's tex.png turned blue).
                undo.set(scene.render, "use_persistent_data", False)
            engine = scene.render.engine
            if "frame_start" not in patch:
                undo.set(scene, "frame_start", scene.frame_current)
                undo.set(scene, "frame_end", scene.frame_current)
            frames = scene.frame_end - scene.frame_start + 1
            if frames > int(message.get("max_frames") or 0):
                raise RuntimeError(f"OUTPUT_SLOTS_EXCEEDED: {frames} frames do not fit the call's "
                                   f"{message.get('max_frames')} output slots")
            undo.set(scene.render, "filepath", os.path.join(out, "frame_####"))
            try:
                bpy.ops.render.render(animation=True)
            except Exception as error:   # EEVEE that cannot start is named, and the session ends: never a Cycles frame
                if engine != blender_scene.EEVEE:
                    raise
                return {"seq": seq, "ok": False, "fatal": True,
                        "error": f"{blender_scene.EEVEE_UNAVAILABLE}: EEVEE could not render on this machine: "
                                 f"{type(error).__name__}: {str(error)[:400]}; no Cycles frame takes its place"}
            RESYNC.clear()
            facts = facts_of(bpy)   # the scene as it rendered, its patch still on
        finally:
            undo.restore()
        refusal = blender_scene.gpu_check(compute, engine)
        if refusal:
            return {"seq": seq, "ok": False, "error": refusal, "fatal": True}
        return {"seq": seq, "ok": True, "files": sorted(os.listdir(out)), "engine": engine,
                **({"reloaded": reloaded} if reloaded else {}),
                "gpu": blender_scene.gpu_libraries(), "render_s": round(time.monotonic() - started, 3), "facts": facts}
    except Exception as error:  # noqa: BLE001 - every failure is this call's answer, and the scene was restored
        return {"seq": seq, "ok": False, "error": f"{type(error).__name__}: {str(error)[:1500]}", "fatal": False}


#: The most of an exec's stdout kept in ``stdout.txt``.
STDOUT_MAX_BYTES = 1024 * 1024


#: Set by a reload that changed something, cleared by the render that synced it again (``render_one``).
RESYNC: set[str] = set()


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
    RESYNC.update(done)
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
                "engine": bpy.context.scene.render.engine, "render_s": round(time.monotonic() - started, 3),
                "facts": facts_of(bpy)}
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
                "render_s": round(time.monotonic() - started, 3), "facts": facts_of(bpy)}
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
    reset = Reset(bpy, bpy.data.filepath)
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
        elif message.get("script"):
            answer = render_one(bpy, message, compute)
            send({**answer, **reset.after(bpy)})   # put back before the answer: the next call meets the file as loaded
        else:
            send(render_one(bpy, message, compute))
    connection.close()


if __name__ == "__main__":
    main()
