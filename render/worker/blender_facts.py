"""A loaded Blender scene's facts (``render.scene_facts.v1``), collected inside Blender; ``scene_facts.py`` judges them.

Two callers: ``session_blender.py`` collects them after every session call, on the live scene, and ``blender.check``
runs this file on a ``.blend``, ``blender -b --factory-startup --disable-autoexec -noaudio <blend> --python-exit-code
3 --python blender_facts.py -- --out <dir> [--frame N]``, which writes ``<dir>/facts.json``.

Collection is bounded so a session call pays little for it: every object, material, image, library, camera and light
is listed (up to ``LIST_MAX`` rows each, the rest counted in ``truncated``), and each mesh's closedness and signed
volume are read from its own data (no modifiers), with numpy over the loops and loop triangles, only while the meshes
read so far stay under ``VERTS_BUDGET`` vertices and the mesh itself under ``VERTS_PER_MESH``; a mesh past either is
listed with ``checked: false``. Nothing in the scene is changed.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

SCHEMA = "render.scene_facts.v1"
LIST_MAX = 400
VERTS_PER_MESH = 500_000
VERTS_BUDGET = 3_000_000


def _vec(v) -> list[float]:
    return [round(float(x), 6) for x in v]


def _mesh_shape(obj, np) -> tuple[bool | None, float | None]:
    """Whether the object's own mesh is closed (every edge used by exactly two faces) and the volume its faces enclose,
    signed, in object space."""
    mesh = obj.data
    if not len(mesh.polygons):
        return False, 0.0
    uses = np.zeros(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get("edge_index", uses)
    counts = np.bincount(uses, minlength=len(mesh.edges))
    closed = bool(len(counts) and (counts == 2).all())
    mesh.calc_loop_triangles()
    tris = np.zeros(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("vertices", tris)
    co = np.zeros(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    t = co[tris.reshape(-1, 3)]
    volume = float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6.0)
    return closed, round(volume, 9)


def collect(bpy) -> dict:
    """The facts of the current scene (module docstring)."""
    import numpy as np  # noqa: PLC0415 - Blender bundles numpy
    from mathutils import Vector  # noqa: PLC0415 - Blender's own module

    started = time.monotonic()
    scene = bpy.context.scene
    by_type: dict[str, int] = {}
    meshes, cameras, lights = [], [], []
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    checked = skipped = renderable = 0
    without = []
    for obj in scene.objects:
        by_type[obj.type] = by_type.get(obj.type, 0) + 1
        if obj.type == "MESH":
            verts = len(obj.data.vertices)
            row = {"name": obj.name, "verts": verts, "faces": len(obj.data.polygons), "scale": _vec(obj.scale),
                   "det": round(float(obj.matrix_world.to_3x3().determinant()), 9), "dims": _vec(obj.dimensions),
                   "slots": len(obj.material_slots),
                   "empty_slots": sum(1 for s in obj.material_slots if s.material is None),
                   "checked": False, "closed": None, "volume": None}
            if verts <= VERTS_PER_MESH and checked + verts <= VERTS_BUDGET:
                row["closed"], row["volume"] = _mesh_shape(obj, np)
                row["checked"] = True
                checked += verts
            else:
                skipped += verts
            if not any(s.material for s in obj.material_slots):
                without.append(obj.name)
            if not obj.hide_render:
                renderable += 1
                for corner in obj.bound_box:
                    w = obj.matrix_world @ Vector(corner)
                    for k in range(3):
                        lo[k], hi[k] = min(lo[k], w[k]), max(hi[k], w[k])
            meshes.append(row)
        elif obj.type == "CAMERA":
            cameras.append({"name": obj.name, "lens_mm": round(obj.data.lens, 4),
                            "sensor_mm": round(obj.data.sensor_width, 4), "location": _vec(obj.matrix_world.translation),
                            "clip": [round(obj.data.clip_start, 6), round(obj.data.clip_end, 6)]})
        elif obj.type == "LIGHT":
            lights.append({"name": obj.name, "type": obj.data.type, "energy_w": round(float(obj.data.energy), 6),
                           "location": _vec(obj.matrix_world.translation)})
    used = {s.material.name for o in scene.objects for s in getattr(o, "material_slots", []) if s.material}
    images = []
    for image in bpy.data.images:
        if image.source not in ("FILE", "SEQUENCE", "TILED") or not image.filepath:
            continue
        path = bpy.path.abspath(image.filepath, library=image.library)
        packed = image.packed_file is not None
        exists = True if packed else (os.path.exists(path) if image.source == "FILE" else
                                      os.path.isdir(os.path.dirname(path) or "."))
        images.append({"name": image.name, "path": image.filepath, "packed": packed, "exists": exists})
    libraries = [{"name": lib.name, "path": lib.filepath, "exists": os.path.exists(bpy.path.abspath(lib.filepath))}
                 for lib in bpy.data.libraries]
    strength = None
    world = scene.world
    if world is not None:
        strength = 0.0
        if world.use_nodes and world.node_tree:
            for node in world.node_tree.nodes:
                if node.type == "BACKGROUND":
                    colour = node.inputs["Color"].default_value
                    strength = max(strength, float(node.inputs["Strength"].default_value) * max(colour[:3]))
                    if node.inputs["Color"].is_linked:
                        strength = max(strength, float(node.inputs["Strength"].default_value))
        else:
            strength = max(float(c) for c in world.color[:3])
    # no renderable mesh: no bounds; a vertex that is not finite: bounds named broken (JSON has no NaN)
    bounds = None if not renderable else ({"min": _vec(lo), "max": _vec(hi)} if all(math.isfinite(v) for v in lo + hi)
                                          else {"min": None, "max": None, "broken": True})
    return {"schema": SCHEMA, "blender": bpy.app.version_string, "file": bpy.data.filepath, "scene": scene.name,
            "frame": scene.frame_current, "frame_range": [scene.frame_start, scene.frame_end],
            "fps": round(scene.render.fps / scene.render.fps_base, 6), "engine": scene.render.engine,
            "unit_scale": round(float(scene.unit_settings.scale_length), 6),
            "camera": scene.camera.name if scene.camera else None,
            "objects": {"count": len(scene.objects), "by_type": by_type},
            "meshes": meshes[:LIST_MAX],
            "materials": {"count": len(bpy.data.materials),
                          "unused": sorted(m.name for m in bpy.data.materials if m.name not in used)[:LIST_MAX],
                          "without": without[:LIST_MAX]},
            "images": images[:LIST_MAX], "libraries": libraries[:LIST_MAX], "bounds": bounds,
            "cameras": cameras[:LIST_MAX], "lights": lights[:LIST_MAX], "world_strength": strength,
            "truncated": {"meshes": max(0, len(meshes) - LIST_MAX), "images": max(0, len(images) - LIST_MAX)},
            "budget": {"verts_checked": checked, "verts_skipped": skipped},
            "collect_s": round(time.monotonic() - started, 3)}


def _arguments(argv: list[str]) -> tuple[str, int | None]:
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    values = dict(zip(tail[::2], tail[1::2]))
    if "--out" not in values:
        raise SystemExit("blender_facts.py needs -- --out <dir> [--frame N]")
    return values["--out"], int(values["--frame"]) if "--frame" in values else None


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    out, frame = _arguments(sys.argv)
    if frame is not None:
        bpy.context.scene.frame_set(frame)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "facts.json"), "w", encoding="utf-8") as handle:
        json.dump(collect(bpy), handle, sort_keys=True, indent=1)


if __name__ == "__main__":
    main()
