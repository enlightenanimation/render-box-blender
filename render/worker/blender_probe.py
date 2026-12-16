"""Blender's three engines, rendered headless on the node they will serve: the image's proof that each works.

``gpu_start.sh`` runs it on every GPU node boot, ``blender -b --factory-startup --disable-autoexec -noaudio --python
blender_probe.py -- --compute gpu --out <dir>``, and the CPU image's recipe can run it with ``--compute cpu``. On the
factory scene (cube, camera, light) it renders one 64 x 64 frame with each engine the device rule allows (on a GPU
node ``CYCLES`` at 4 samples, ``BLENDER_EEVEE`` at 4 and ``BLENDER_WORKBENCH``; on the CPU, ``CYCLES`` alone), through
``blender_scene`` (the same patch and device rule every call uses: on a GPU node Cycles must find OptiX, and EEVEE and
Workbench must render through NVIDIA's driver). It prints one line, ``BLENDER_PROBE {"blender", "compute", "engines":
{engine: {"ok", "s", "bytes", "gpu", "error"}}, "backend", "renderer"}``, and exits 0 only when every engine wrote its
image.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import blender_scene  # noqa: E402

SAMPLES = {"CYCLES": 4, "BLENDER_EEVEE": 4}


def _arguments(argv: list[str]) -> tuple[str, str]:
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    values = dict(zip(tail[::2], tail[1::2]))
    if values.get("--compute") not in blender_scene.COMPUTE or "--out" not in values:
        raise SystemExit("blender_probe.py needs -- --compute cpu|gpu --out <dir>")
    return values["--compute"], values["--out"]


def probe(bpy, compute: str, out: str) -> dict:
    os.makedirs(out, exist_ok=True)
    engines = {}
    for engine in blender_scene.COMPUTE_ENGINES[compute]:
        patch = {"engine": engine, "resolution_x": 64, "resolution_y": 64, "resolution_percentage": 100}
        if engine in SAMPLES:
            patch["samples"] = SAMPLES[engine]
        target = os.path.join(out, f"{engine.lower()}.png")
        started = time.monotonic()
        row = {"ok": False, "s": None, "bytes": 0, "gpu": None, "error": None}
        try:
            undo = blender_scene.apply(bpy, blender_scene.validate_patch(patch, compute=compute), compute)
            try:
                undo.set(bpy.context.scene.render, "filepath", target)
                bpy.ops.render.render(write_still=True)
            finally:
                undo.restore()
            row["gpu"] = blender_scene.gpu_libraries()
            refusal = blender_scene.gpu_check(compute, engine)
            row["bytes"] = os.path.getsize(target) if os.path.exists(target) else 0
            row["error"] = refusal or (None if row["bytes"] else "no image was written")
            row["ok"] = row["error"] is None
        except Exception as error:  # noqa: BLE001 - each engine's failure is its row
            row["error"] = f"{type(error).__name__}: {str(error)[:400]}"
        row["s"] = round(time.monotonic() - started, 2)
        engines[engine] = row
    doc = {"blender": bpy.app.version_string, "compute": compute, "engines": engines}
    try:
        import gpu  # noqa: PLC0415

        doc["backend"] = gpu.platform.backend_type_get()
        doc["renderer"] = gpu.platform.renderer_get()
    except Exception as error:  # noqa: BLE001 - a record, not a gate
        doc["backend"] = doc["renderer"] = f"unknown ({type(error).__name__})"
    return doc


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    compute, out = _arguments(sys.argv)
    doc = probe(bpy, compute, out)
    print("BLENDER_PROBE " + json.dumps(doc, sort_keys=True), flush=True)
    sys.stdout.flush()
    os._exit(0 if all(row["ok"] for row in doc["engines"].values()) else blender_scene.EXIT_CODE)


if __name__ == "__main__":
    main()
