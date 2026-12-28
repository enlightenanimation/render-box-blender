# SPDX-License-Identifier: GPL-3.0-or-later
"""The Blender half of the scene rule: it runs inside Blender and applies what ``scene_rule.py`` checks.

It uses Blender's Python API (``bpy``), so this file is GPL-3.0-or-later. It lives in the render-box-blender
repository; ``render setup --only blender`` (or the image build) places it beside ``scene_rule.py``.

Three paths run it, so a one-shot render, a session render and the node's boot probe never disagree:

- **One-shot** (``blender.preview`` and ``blender.render`` on the CPU class, through ``ops_cpu``, and the kept GPU row
  ``blender.render.gpu``, through ``ops_gpu.blender_command``): Blender runs this file as a script after loading the
  call's blend file (and after the call's own script), ``blender -b … [<blend>] --python-exit-code 3 [--python
  <script>] -o out/frame_#### --python blender_scene.py -a -- --compute cpu|gpu --patch '<json>'``; the script applies
  the patch and the device rule, then ``-a`` renders the patched frame range.
- **Session** (``session_blender.py``, inside the long-lived Blender of ``session_server.py``): ``apply`` before each
  render and ``Undo.restore`` after it, so every session render is the loaded file plus that call's own patch and
  nothing a previous call changed.
- **Probe** (``blender_probe.py``, with ``--compute cpu`` or ``gpu``).

The device rule and the patch are described in ``scene_rule.py``.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Callable, Mapping

try:   # imported as part of the engine (its tests)
    from .scene_rule import (  # noqa: F401
        COMPUTE,
        COMPUTE_ENGINES,
        ENGINES,
        EXIT_CODE,
        ENGINE_NEEDS_GPU,
        EEVEE,
        EEVEE_UNAVAILABLE,
        GPU_UNAVAILABLE,
        OPTIX_UNAVAILABLE,
        TARGET_MISSING,
        TOO_MANY_SAMPLES,
        TRANSFORM_KEYS,
        PATCH_KEYS,
        MAX_SAMPLES,
        PatchError,
        validate_patch,
        gpu_libraries,
        nvidia_gpu_present,
        machine_refusal,
        gpu_check)
except ImportError:   # run by path inside Blender: scene_rule.py sits in this file's folder
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from scene_rule import (  # type: ignore[no-redef]  # noqa: F401
        COMPUTE,
        COMPUTE_ENGINES,
        ENGINES,
        EXIT_CODE,
        ENGINE_NEEDS_GPU,
        EEVEE,
        EEVEE_UNAVAILABLE,
        GPU_UNAVAILABLE,
        OPTIX_UNAVAILABLE,
        TARGET_MISSING,
        TOO_MANY_SAMPLES,
        TRANSFORM_KEYS,
        PATCH_KEYS,
        MAX_SAMPLES,
        PatchError,
        validate_patch,
        gpu_libraries,
        nvidia_gpu_present,
        machine_refusal,
        gpu_check)


class Undo:
    """What ``apply`` changed, restored in reverse order."""

    def __init__(self) -> None:
        self.steps: list[tuple[Callable[[Any], None], Any]] = []

    def set(self, owner: Any, attr: str, value: Any) -> None:
        old = getattr(owner, attr)
        if not hasattr(old, "bl_rna") and hasattr(old, "__len__") and not isinstance(old, str):
            old = tuple(old)   # a vector, an Euler or a property array, by value; a datablock stays a reference
        self.steps.append((lambda v, owner=owner, attr=attr: setattr(owner, attr, v), old))
        setattr(owner, attr, value)

    def restore(self) -> None:
        for setter, old in reversed(self.steps):
            setter(old)
        self.steps.clear()


def _optix_if_listed(bpy: Any, scene: Any, undo: Undo) -> str | None:
    """The ``cpu`` rule on a machine with an NVIDIA GPU: render on OptiX when Cycles lists a device for it, and say so
    (None); otherwise return why not, for the caller's one line, and render on the CPU. Everything it changes goes through ``undo``,
    so a session's next render starts from the file's own device choice."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        undo.set(prefs, "compute_device_type", "OPTIX")
        prefs.refresh_devices()
        optix = [device for device in prefs.devices if device.type == "OPTIX"]
        if optix:
            for device in prefs.devices:
                undo.set(device, "use", device.type == "OPTIX")
    except Exception as error:   # a driver Cycles cannot start is a slower render, never a failed job
        return f"an NVIDIA GPU is present but Cycles could not use it: {error}"
    if not optix:
        return "an NVIDIA GPU is present but Cycles lists no OptiX device"
    undo.set(scene.cycles, "device", "GPU")
    if hasattr(scene.cycles, "denoising_use_gpu"):
        undo.set(scene.cycles, "denoising_use_gpu", True)
    print("BLENDER_DEVICE OPTIX " + ", ".join(device.name for device in optix), flush=True)
    return None


def configure_device(bpy: Any, scene: Any, compute: str, undo: Undo) -> None:
    """The device rule for the scene's current engine (see the module docstring)."""
    refusal = machine_refusal(compute, scene.render.engine)
    if refusal:
        raise RuntimeError(refusal)
    if scene.render.engine == EEVEE:
        print("BLENDER_DEVICE EEVEE", flush=True)
    if scene.render.engine != "CYCLES":
        return
    if compute == "cpu":
        undo.set(scene.render, "threads_mode", "AUTO")
        why_not = _optix_if_listed(bpy, scene, undo) if nvidia_gpu_present() else ""
        if why_not is None:
            return
        undo.set(scene.cycles, "device", "CPU")
        if hasattr(scene.cycles, "denoising_use_gpu"):
            undo.set(scene.cycles, "denoising_use_gpu", False)
        print(f"BLENDER_DEVICE CPU ({why_not})" if why_not else "BLENDER_DEVICE CPU", flush=True)
        return
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    optix = [device for device in prefs.devices if device.type == "OPTIX"]
    if not optix:
        raise RuntimeError(f"{OPTIX_UNAVAILABLE}: Cycles lists no OptiX device on this node")
    for device in prefs.devices:
        device.use = device.type == "OPTIX"
    undo.set(scene.cycles, "device", "GPU")
    print("BLENDER_DEVICE OPTIX " + ", ".join(device.name for device in optix), flush=True)


def _object(bpy: Any, name: str) -> Any:
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise RuntimeError(f"{TARGET_MISSING}: the file has no object {name!r}")
    return obj


def apply(bpy: Any, patch: Mapping[str, Any], compute: str, max_samples: int = MAX_SAMPLES) -> Undo:
    """Apply a checked patch and the device rule to the current scene; the returned ``Undo`` puts everything back.
    ``max_samples`` is the op's bound, which a file's own Cycles samples must also keep."""
    scene = bpy.context.scene
    undo = Undo()
    try:
        if "engine" in patch:
            try:
                undo.set(scene.render, "engine", patch["engine"])
            except TypeError as error:   # this Blender's engine list has no such id
                if patch["engine"] != EEVEE:
                    raise
                raise RuntimeError(f"{EEVEE_UNAVAILABLE}: this Blender has no EEVEE engine: {error}") from None
        if "samples" in patch:
            if scene.render.engine == "CYCLES":
                undo.set(scene.cycles, "samples", patch["samples"])
            elif scene.render.engine == EEVEE:
                undo.set(scene.eevee, "taa_render_samples", patch["samples"])
        if scene.render.engine == "CYCLES" and scene.cycles.samples > max_samples:
            raise RuntimeError(f"{TOO_MANY_SAMPLES}: the file asks {scene.cycles.samples} Cycles samples; this op "
                               f"renders at most {max_samples} (send samples)")
        if "denoise" in patch and scene.render.engine == "CYCLES":
            undo.set(scene.cycles, "use_denoising", patch["denoise"])
            if patch["denoise"]:
                undo.set(scene.cycles, "denoiser", "OPENIMAGEDENOISE")
        if "noise_limit" in patch and scene.render.engine == "CYCLES":  # samples then says the most a pixel takes
            undo.set(scene.cycles, "use_adaptive_sampling", True)
            undo.set(scene.cycles, "adaptive_threshold", patch["noise_limit"])
        if "frame_start" in patch:
            undo.set(scene, "frame_start", patch["frame_start"])
            undo.set(scene, "frame_end", patch["frame_end"])
        if "camera" in patch:
            camera = bpy.data.objects.get(patch["camera"])
            if camera is None or camera.type != "CAMERA":
                raise RuntimeError(f"{TARGET_MISSING}: the file has no camera {patch['camera']!r}")
            undo.set(scene, "camera", camera)
        for key in ("resolution_x", "resolution_y", "resolution_percentage"):
            if key in patch:
                undo.set(scene.render, key, patch[key])
        settings = scene.render.image_settings
        if hasattr(settings, "media_type"):   # Blender 5 splits image, multilayer and video output by media type
            undo.set(settings, "media_type", "IMAGE")
        undo.set(settings, "file_format", patch.get("format", "PNG"))
        undo.set(scene.render, "use_file_extension", True)
        for name, change in (patch.get("transforms") or {}).items():
            obj = _object(bpy, name)
            for key, value in change.items():
                undo.set(obj, key, value)
        for name, shown in (patch.get("visibility") or {}).items():
            undo.set(_object(bpy, name), "hide_render", not shown)
        for name, inputs in (patch.get("materials") or {}).items():
            material = bpy.data.materials.get(name)
            if material is None or not getattr(material, "node_tree", None):
                raise RuntimeError(f"{TARGET_MISSING}: the file has no node material {name!r}")
            for path, value in inputs.items():
                node_name, _, socket_name = path.partition("/")
                node = material.node_tree.nodes.get(node_name)
                socket = node.inputs.get(socket_name) if node is not None else None
                if socket is None or not hasattr(socket, "default_value"):
                    raise RuntimeError(f"{TARGET_MISSING}: material {name!r} has no input {path!r}")
                undo.set(socket, "default_value", value)
        configure_device(bpy, scene, compute, undo)
    except Exception:
        undo.restore()
        raise
    return undo


def _arguments(argv: list[str]) -> tuple[str, dict[str, Any]]:
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    compute, patch = None, None
    for k, token in enumerate(tail):
        if token == "--compute" and k + 1 < len(tail):
            compute = tail[k + 1]
        elif token == "--patch" and k + 1 < len(tail):
            patch = json.loads(tail[k + 1])
    if compute is None or patch is None:
        raise SystemExit("blender_scene.py needs -- --compute cpu|gpu --patch <json>")
    return compute, validate_patch(patch, compute=compute)


def eevee_starts(bpy: Any) -> str | None:
    """EEVEE proved on this machine before the call's frames: one 64 x 64 frame of the scene as it stands, one sample,
    written nowhere. None when it drew through NVIDIA's driver; otherwise the ``EEVEE_UNAVAILABLE`` refusal. The frame
    also compiles the scene's shaders, which the call's first frame would have paid for."""
    scene = bpy.context.scene
    undo = Undo()
    try:
        undo.set(scene.render, "resolution_x", 64)
        undo.set(scene.render, "resolution_y", 64)
        undo.set(scene.render, "resolution_percentage", 100)
        undo.set(scene.eevee, "taa_render_samples", 1)
        bpy.ops.render.render(write_still=False)
    except Exception as error:   # no GPU context, a driver fault, a missing engine setting
        return (f"{EEVEE_UNAVAILABLE}: EEVEE could not render on this machine: {type(error).__name__}: "
                f"{str(error)[:400]}; no Cycles frame takes its place")
    finally:
        undo.restore()
    return gpu_check("cpu", EEVEE)


#: A run stops keeping its scene when less than this share of the machine's memory is left after a frame.
KEEP_MEMORY_FREE = 0.35


def memory_free() -> float:
    """The share of the machine's memory still available (Linux ``/proc/meminfo``); 1.0 where there is none."""
    try:
        with open("/proc/meminfo") as handle:
            rows = dict(line.split(":", 1) for line in handle)
        return int(rows["MemAvailable"].split()[0]) / max(1, int(rows["MemTotal"].split()[0]))
    except (OSError, ValueError, KeyError, IndexError):
        return 1.0


def keep_between_frames(scene: Any, handlers: Any) -> bool:
    """A Cycles run of several frames on CPU keeps its scene from one frame to the next, so what stands still is exported
    and its search tree built once; what moved is synced again, to the same pixels (measured on CPU; not on a GPU, so
    not there). Turned off for the frames left when memory runs short."""
    if (scene.render.engine != "CYCLES" or scene.cycles.device != "CPU" or scene.frame_end <= scene.frame_start
            or scene.render.use_persistent_data):
        return False
    scene.render.use_persistent_data = True

    def watch(*_args: Any) -> None:
        if memory_free() < KEEP_MEMORY_FREE:
            scene.render.use_persistent_data = False
            handlers.render_write.remove(watch)
            print("BLENDER_KEEP off: memory is short, each frame loads the scene anew", flush=True)

    handlers.render_write.append(watch)
    print("BLENDER_KEEP on: the scene stays loaded between frames", flush=True)
    return True


def main() -> None:
    """The one-shot form: apply the patch and the device rule, prove EEVEE when it is the engine, keep the scene between
    a run's frames, and watch the first frame's backend."""
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    compute, patch = _arguments(sys.argv)
    apply(bpy, patch, compute)
    engine = bpy.context.scene.render.engine
    print(f"BLENDER_PATCH {json.dumps(sorted(patch))} engine {engine} compute {compute}", flush=True)
    if engine == EEVEE:
        refusal = eevee_starts(bpy)
        if refusal:
            print(refusal, flush=True)
            sys.stdout.flush()
            os._exit(EXIT_CODE)

    def after_frame(*_args: Any) -> None:
        refusal = gpu_check(compute, engine)
        print(f"BLENDER_GPU {gpu_libraries()}", flush=True)
        if refusal:
            print(refusal, flush=True)
            os._exit(EXIT_CODE)
        bpy.app.handlers.render_post.remove(after_frame)

    bpy.app.handlers.render_post.append(after_frame)
    keep_between_frames(bpy.context.scene, bpy.app.handlers)


if __name__ == "__main__":
    main()
