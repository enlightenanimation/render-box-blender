# SPDX-License-Identifier: GPL-3.0-or-later
"""``blender.render``'s smoke (``params.smoke``): every Mantaflow gas domain of the scene (smoke, fire or both)
baked, then checked against its own cache before anything renders.

Blender runs this after the scene rule (``blender_scene.py``, which sets the call's frame range) and before the object
log and the frames, as ``blender_liquid.py`` does for liquid. The call's ``.blend`` or script builds the gas with
Blender's own Fluid modifier: a ``DOMAIN`` of type ``GAS`` and ``FLOW`` objects of type ``SMOKE``, ``FIRE`` or
``BOTH``. Each domain bakes from its ``cache_frame_start`` to the scene's ``frame_end`` into a temporary folder of its
own, removed when Blender exits, never ``out/``, keeping the call's resolution, noise and every other setting, with an
``ALL`` cache in ``UNI`` data so ``gas_check`` can read the density and flame grids. ``out/smoke.json``
(``render.smoke.v1``, one output slot) records each frame's smoke cells, mass, height and flame; a failed blocker ends
Blender with the scene rule's exit code before any frame renders (``SMOKE_EMPTY`` or ``FIRE_AT_WALL`` in the log).

Run as ``blender -b [file.blend] [--python script.py] -o ... --python blender_scene.py --python blender_smoke.py
-a -- ...``: Blender's own Python.
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

OUT = os.path.join("out", "smoke.json")


def fluid(obj: Any, kind: str) -> Any:
    """The object's Fluid modifier of that kind (``DOMAIN``, ``FLOW``), or None."""
    return next((m for m in obj.modifiers if m.type == "FLUID" and m.fluid_type == kind), None)


def emitting(scene: Any, flows: list[Any], first: int, last: int) -> list[int]:
    """The frames of the range on which some flow emits, read from the scene's own animation: an ``INFLOW`` with
    ``use_inflow`` on and some density or fuel, or a ``GEOMETRY`` flow (placed once, at the first frame)."""
    frames = []
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        settings = [fluid(o, "FLOW").flow_settings for o in flows]
        if any(s.use_inflow and (s.density > 0 or s.flow_type != "SMOKE") if s.flow_behavior == "INFLOW" else s.flow_behavior == "GEOMETRY" and frame == first
               for s in settings):
            frames.append(frame)
    return frames


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gas_check  # noqa: PLC0415 - beside this file

    scene = bpy.context.scene
    domains = [o for o in scene.objects if (m := fluid(o, "DOMAIN")) and m.domain_settings.domain_type == "GAS"]
    if not domains:
        raise RuntimeError("SMOKE_NO_DOMAIN: params.smoke needs a Fluid modifier DOMAIN of type GAS in the scene")
    flows = [o for o in scene.objects if (m := fluid(o, "FLOW")) and m.flow_settings.flow_type in ("SMOKE", "FIRE", "BOTH")]
    burning = any(fluid(o, "FLOW").flow_settings.flow_type in ("FIRE", "BOTH") for o in flows)
    if os.path.exists(OUT):
        raise RuntimeError("out/smoke.json is already there: an input may not claim an output's name")
    root = tempfile.mkdtemp(prefix="smoke-")
    atexit.register(shutil.rmtree, root, True)
    started, entries = time.time(), []
    for k, obj in enumerate(domains):
        d = fluid(obj, "DOMAIN").domain_settings
        if d.cache_frame_start > scene.frame_end:
            raise RuntimeError(f"SMOKE_NO_FRAMES: {obj.name}'s cache starts at frame {d.cache_frame_start}, after the "
                               f"call's last frame {scene.frame_end}")
        d.cache_type = "ALL"
        d.cache_data_format = "UNI"
        d.cache_directory = os.path.join(root, f"domain{k}")
        d.cache_frame_end = scene.frame_end
        # the domain's own mesh, never obj.dimensions: an adaptive domain's evaluated box shrinks to the gas
        corners = [obj.matrix_world.to_scale() * v.co for v in obj.data.vertices]
        cell_m = round(max(max(c[k] for c in corners) - min(c[k] for c in corners) for k in range(3)) / d.resolution_max, 5)
        emits = emitting(scene, flows, d.cache_frame_start, scene.frame_end)
        if not emits and not any(o.animation_data for o in flows):
            raise RuntimeError(f"SMOKE_EMPTY: {obj.name}: no FLOW object of type SMOKE, FIRE or BOTH emits, and none is "
                               "keyed to start later")
        scene.frame_set(d.cache_frame_start)
        baked = time.time()
        with bpy.context.temp_override(scene=scene, object=obj, active_object=obj, selected_objects=[obj]):
            result = bpy.ops.fluid.bake_all()
        if "FINISHED" not in result:
            raise RuntimeError(f"SMOKE_BAKE_FAILED: {obj.name}: {result}")
        bake_s = time.time() - baked
        data = Path(d.cache_directory) / "data"
        rows = [gas_check.frame_row(data, frame) for frame in range(d.cache_frame_start, scene.frame_end + 1)]
        entry = gas_check.check(obj.name, gas_check.grid_size(data, scene.frame_end), burning, rows,
                                obj.get("first_smoke_frame"), emits, bool(d.use_dissolve_smoke))
        entry["cell_m"] = cell_m
        entry["bake_s"] = round(bake_s, 3)
        entries.append(entry)
        print(f"BLENDER_SMOKE {obj.name} frames {len(rows)} fire {burning} bake {bake_s:.1f} s "
              f"{'ok' if entry['ok'] else 'FAILED'}", flush=True)
    scene.frame_set(scene.frame_start)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as handle:
        json.dump({"schema": gas_check.SCHEMA, "engine": "mantaflow", "blender": bpy.app.version_string,
                   "seconds": round(time.time() - started, 3), "domains": entries}, handle, indent=1)
    message = gas_check.failure(entries)
    if message:
        raise RuntimeError(message)


if __name__ == "__main__":
    main()
