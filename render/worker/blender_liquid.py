# SPDX-License-Identifier: GPL-3.0-or-later
"""``blender.render``'s liquid (``params.liquid``): every Mantaflow liquid domain of the scene baked, then checked
against its own cache before anything renders.

Blender runs this after the scene rule (``blender_scene.py``, which sets the call's frame range) and before the
object log and the frames. The call's ``.blend`` or script builds the liquid with Blender's own Fluid modifier: a
``DOMAIN`` of type ``LIQUID``, ``FLOW`` objects of type ``LIQUID`` with behaviour ``GEOMETRY`` (a fixed amount of
liquid, placed at the domain's first cache frame) and any ``EFFECTOR`` obstacles. A liquid flow that adds or removes
liquid (``INFLOW``, ``OUTFLOW``) is refused (``LIQUID_FLOW_UNCHECKED``): the volume check holds a fixed amount.

Each domain bakes from its ``cache_frame_start`` to the scene's ``frame_end`` into a temporary folder of its own,
removed when Blender exits, never ``out/``. The bake keeps the call's resolution, solver and every other setting,
and sets these: FLIP particles on, particle radius ``liquid_check.PARTICLE_RADIUS`` with the adaptive timesteps it was
measured at (``liquid_check.CFL``, ``TIMESTEPS_MIN`` to ``TIMESTEPS_MAX``), the surface mesh on, ``ALL`` cache in
``UNI`` data and resumable, so the level set is kept for the check. A frame item of a split range bakes from
the cache's start again; the bake is deterministic, and ``out/liquid.json`` records every frame's particle hash so
overlapping items can be compared.

Then ``liquid_check`` reads each frame's particles and level set, and this file counts the rendered surface's
vertices more than one cell outside the domain's box. ``out/liquid.json`` (``render.liquid.v1``, one output slot)
records each domain's frames and checks. A failed blocker ends Blender with the scene rule's exit code before any
frame renders (``LIQUID_VOLUME_DRIFT`` or ``LIQUID_ESCAPED`` in the log).

Run as ``blender -b [file.blend] [--python script.py] -o ... --python blender_scene.py --python blender_liquid.py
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

OUT = os.path.join("out", "liquid.json")
#: Minimum Cycles bounce settings for liquid scenes so thick refractive viscous liquids (honey, syrup) do not
#: terminate internal-reflection rays as black specks.
CYCLES_LIQUID_BOUNCES = {
    "max_bounces": 24,
    "transmission_bounces": 20,
    "glossy_bounces": 12,
    "transparent_max_bounces": 16,
    "volume_bounces": 4,
}


def fluid(obj: Any, kind: str) -> Any:
    """The object's Fluid modifier of that kind (``DOMAIN``, ``FLOW``), or None."""
    return next((m for m in obj.modifiers if m.type == "FLUID" and m.fluid_type == kind), None)


def is_viscous_liquid_material(material: Any) -> bool:
    """True when a material looks like a transmissive/absorbing thick liquid (honey, syrup, or refractive volume)."""
    if material is None:
        return False
    name = str(getattr(material, "name", "")).lower()
    if any(word in name for word in ("honey", "syrup", "viscous", "caramel", "amber")):
        return True
    tree = getattr(material, "node_tree", None)
    nodes = getattr(tree, "nodes", ()) if tree is not None else ()
    for node in nodes:
        if getattr(node, "type", "") == "VOLUME_ABSORPTION":
            return True
        inputs = getattr(node, "inputs", {})
        if hasattr(inputs, "get"):
            weight = inputs.get("Transmission Weight") or inputs.get("Transmission")
            if weight is not None and float(getattr(weight, "default_value", 0.0)) > 0.0:
                return True
    return False


def configure_cycles_for_liquid(scene: Any) -> dict[str, int]:
    """Raise Cycles bounce limits to at least ``CYCLES_LIQUID_BOUNCES`` without lowering higher caller values."""
    render = getattr(scene, "render", None)
    cycles = getattr(scene, "cycles", None)
    if getattr(render, "engine", None) != "CYCLES" or cycles is None:
        return {}
    applied: dict[str, int] = {}
    for key, minimum in CYCLES_LIQUID_BOUNCES.items():
        current = int(getattr(cycles, key, 0))
        target = max(current, minimum)
        setattr(cycles, key, target)
        applied[key] = target
    if applied["max_bounces"] < applied["transmission_bounces"]:
        cycles.max_bounces = applied["transmission_bounces"]
        applied["max_bounces"] = applied["transmission_bounces"]
    return applied


def signed_mesh_volume(verts: Any, faces: Any, np: Any) -> float:
    """Signed enclosed volume of a triangulated mesh; negative means inward-facing winding."""
    verts = np.asarray(verts, dtype=np.float64).reshape(-1, 3)
    faces = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    if not len(verts) or not len(faces):
        return 0.0
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6


def evaluated_mesh_signed_volume(obj: Any, depsgraph: Any, np: Any) -> float:
    """Signed volume of the evaluated domain surface mesh in the domain's own space."""
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        n_verts = len(mesh.vertices)
        if not n_verts or not len(mesh.polygons):
            return 0.0
        co = np.empty(n_verts * 3, dtype=np.float64)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mesh.calc_loop_triangles()
        n_tris = len(mesh.loop_triangles)
        if not n_tris:
            return 0.0
        tris = np.empty(n_tris * 3, dtype=np.int64)
        mesh.loop_triangles.foreach_get("vertices", tris)
        return signed_mesh_volume(co, tris.reshape(-1, 3), np)
    finally:
        evaluated.to_mesh_clear()


def attach_flip_faces_modifier(bpy: Any, obj: Any) -> Any:
    """Ensure an inward-wound liquid domain mesh renders with outward normals without altering the bake cache."""
    existing = obj.modifiers.get("LiquidOutwardNormals")
    if existing is not None:
        return existing
    group = bpy.data.node_groups.new(f"{obj.name}_OutwardNormals", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gin = group.nodes.new("NodeGroupInput")
    flip = group.nodes.new("GeometryNodeFlipFaces")
    gout = group.nodes.new("NodeGroupOutput")
    group.links.new(gin.outputs[0], flip.inputs["Mesh"])
    group.links.new(flip.outputs["Mesh"], gout.inputs[0])
    mod = obj.modifiers.new("LiquidOutwardNormals", "NODES")
    mod.node_group = group
    return mod


def outside_count(obj: Any, depsgraph: Any, np: Any, low: Any, high: Any) -> int:
    """The rendered surface's vertices (the evaluated domain's mesh, in the domain's own space) outside the box."""
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        n = len(mesh.vertices)
        if not n:
            return 0
        co = np.empty(n * 3, dtype=np.float64)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        return int(((co < low) | (co > high)).any(axis=1).sum())
    finally:
        evaluated.to_mesh_clear()


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender
    import numpy as np  # noqa: PLC0415 - Blender's own NumPy

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import liquid_check  # noqa: PLC0415 - beside this file

    scene = bpy.context.scene
    domains = [o for o in scene.objects if (m := fluid(o, "DOMAIN")) and m.domain_settings.domain_type == "LIQUID"]
    if not domains:
        raise RuntimeError("LIQUID_NO_DOMAIN: params.liquid needs a Fluid modifier DOMAIN of type LIQUID in the scene")
    pouring = [o.name for o in scene.objects if (m := fluid(o, "FLOW")) and m.flow_settings.flow_type == "LIQUID"
               and m.flow_settings.flow_behavior != "GEOMETRY"]
    if pouring:
        raise RuntimeError(f"LIQUID_FLOW_UNCHECKED: {pouring} add or remove liquid; params.liquid holds a fixed amount, "
                           "so a liquid flow's behaviour is GEOMETRY")
    if os.path.exists(OUT):
        raise RuntimeError("out/liquid.json is already there: an input may not claim an output's name")
    root = tempfile.mkdtemp(prefix="liquid-")
    atexit.register(shutil.rmtree, root, True)
    started, entries = time.time(), []
    for k, obj in enumerate(domains):
        d = fluid(obj, "DOMAIN").domain_settings
        if d.cache_frame_start > scene.frame_end:
            raise RuntimeError(f"LIQUID_NO_FRAMES: {obj.name}'s cache starts at frame {d.cache_frame_start}, after the "
                               f"call's last frame {scene.frame_end}")
        d.use_flip_particles = True
        d.particle_radius = liquid_check.PARTICLE_RADIUS
        d.use_adaptive_timesteps = True
        d.cfl_condition = liquid_check.CFL
        d.timesteps_min, d.timesteps_max = liquid_check.TIMESTEPS_MIN, liquid_check.TIMESTEPS_MAX
        d.use_mesh = True
        d.cache_type = "ALL"
        d.cache_data_format = "UNI"
        d.cache_resumable = True
        d.cache_directory = os.path.join(root, f"domain{k}")
        d.cache_frame_end = scene.frame_end
        baked = time.time()
        with bpy.context.temp_override(scene=scene, object=obj, active_object=obj, selected_objects=[obj]):
            result = bpy.ops.fluid.bake_all()
        if "FINISHED" not in result:
            raise RuntimeError(f"LIQUID_BAKE_FAILED: {obj.name}: {result}")
        bake_s = time.time() - baked
        data = Path(d.cache_directory) / "data"
        grid = liquid_check.read_particles(data / f"pp_{d.cache_frame_start:04d}.uni")[0]
        # The domain's box from its own mesh (its evaluated mesh is the liquid), in its space and in the world's.
        local = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
        extent = local.max(axis=0) - local.min(axis=0)
        cell_volume = float(np.prod(extent * np.array(obj.matrix_world.to_scale())) / np.prod(grid))
        cell = extent / np.array(grid, dtype=np.float64)
        low, high = local.min(axis=0) - cell, local.max(axis=0) + cell
        rows = []
        signed_volumes = []
        for frame in range(d.cache_frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            mesh_outside = outside_count(obj, depsgraph, np, low, high)
            signed_volumes.append(evaluated_mesh_signed_volume(obj, depsgraph, np))
            rows.append(liquid_check.frame_row(data, frame, cell_volume, mesh_outside))
        if signed_volumes and max(signed_volumes, key=abs) < 0.0:
            attach_flip_faces_modifier(bpy, obj)
            print(f"BLENDER_LIQUID_NORMALS {obj.name} flipped outward", flush=True)
        entry = liquid_check.check(obj.name, grid, cell_volume, rows)
        entry["bake_s"] = round(bake_s, 3)
        entries.append(entry)
        print(f"BLENDER_LIQUID {obj.name} grid {grid} frames {len(rows)} volume {entry['volume_range']} bake "
              f"{bake_s:.1f} s {'ok' if entry['ok'] else 'FAILED'}", flush=True)
    bounces = configure_cycles_for_liquid(scene)
    if bounces:
        viscous = any(
            is_viscous_liquid_material(mat)
            for obj in domains
            for mat in getattr(getattr(obj, "data", None), "materials", ())
        )
        print(f"BLENDER_LIQUID_CYCLES {bounces} viscous={viscous}", flush=True)
    scene.frame_set(scene.frame_start)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as handle:
        json.dump({"schema": liquid_check.SCHEMA, "engine": "mantaflow", "blender": bpy.app.version_string,
                   "drift": liquid_check.DRIFT, "seconds": round(time.time() - started, 3), "domains": entries},
                  handle, indent=1)
    message = liquid_check.failure(entries)
    if message:
        raise RuntimeError(message)


if __name__ == "__main__":
    main()
