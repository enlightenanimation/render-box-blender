# SPDX-License-Identifier: GPL-3.0-or-later
# volume.vdb: numpy grids (density, temperature, flame ...) written as OpenVDB files by Blender's own openvdb module,
# read back and compared, and placed in a .blend as one Volume object with a Principled Volume, a camera and a light, so
# blender.render draws any solver's gas. Runs inside Blender; needs no extension.
#   blender -b --python blender_volume.py -- <grids.npz> <voxel m> <ox> <oy> <oz> <fps> <floor> <out>
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.volume_facts.v1"
CELLS_MAX = 512 ** 3
FRAMES_MAX = 240


def grids(path):
    """{name: [frame, x, y, z] float32} of a .npz whose arrays are [x, y, z] or [frame, x, y, z], one shape."""
    try:
        with np.load(path, allow_pickle=False) as z:
            held = {k: np.asarray(z[k]) for k in z.files}
    except (OSError, ValueError) as error:
        raise bl.Blocked("GRIDS_UNREADABLE", f"the .npz could not be read: {str(error)[:200]}") from None
    if "density" not in held:
        raise bl.Blocked("NO_DENSITY", f"the .npz needs an array named density [x, y, z] or [frame, x, y, z]; it holds {sorted(held)}")
    shape = held["density"].shape
    if len(shape) not in (3, 4) or min(shape) < 1:
        raise bl.Blocked("GRID_SHAPE", f"density is [x, y, z] or [frame, x, y, z], not {list(shape)}")
    out = {}
    for name, a in held.items():
        if a.shape != shape or a.dtype.kind not in "fiu":
            raise bl.Blocked("GRID_SHAPE", f"{name} is {a.dtype} {list(a.shape)}: every array is numbers of density's shape {list(shape)}")
        a = a.astype(np.float32)
        if not np.isfinite(a).all():
            raise bl.Blocked("GRID_NOT_FINITE", f"{name} holds a value that is not finite")
        out[name] = a if a.ndim == 4 else a[None]
    frames, cells = out["density"].shape[0], int(np.prod(out["density"].shape[1:]))
    if frames > FRAMES_MAX or cells > CELLS_MAX:
        raise bl.Blocked("GRID_TOO_LARGE", f"{frames} frames of {cells} cells: at most {FRAMES_MAX} frames of {CELLS_MAX} cells")
    return out


def write(vdb, held, frame, voxel, origin, floor, path):
    """One frame's grids to ``path``, read back; returns each grid's facts."""
    written = []
    for name, a in held.items():
        g = vdb.FloatGrid(0.0)
        g.name = name
        g.copyFromArray(np.ascontiguousarray(a[frame]), tolerance=floor)
        # a cell's value sits at its centre: index i covers origin + [i, i + 1] voxel
        g.transform = vdb.createLinearTransform([[voxel, 0, 0, 0], [0, voxel, 0, 0], [0, 0, voxel, 0],
                                                 [origin[0] + voxel / 2, origin[1] + voxel / 2, origin[2] + voxel / 2, 1]])
        if name == "density":
            g.gridClass = vdb.GridClass.FOG_VOLUME
        written.append(g)
    vdb.write(path, grids=written)
    facts = {}
    for name, a in held.items():
        back = np.zeros(a.shape[1:], dtype=np.float32)
        grid = vdb.read(path, name)
        grid.copyToArray(back)
        gap = float(np.abs(back - a[frame]).max())
        if gap > floor + 1e-6 * max(1.0, float(np.abs(a[frame]).max())):
            raise bl.Blocked("VDB_READBACK", f"{name} came back {gap:g} off: not the grid that was written")
        facts[name] = {"min": float(back.min()), "max": float(back.max()), "sum": float(back.sum(dtype=np.float64)),
                       "active_voxels": int(grid.activeVoxelCount()), "readback_error": gap}
    return facts


def scene_for(paths, held, voxel, origin, fps, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    data = bpy.data.volumes.new("volume")
    obj = bpy.data.objects.new("volume", data)
    scene.collection.objects.link(obj)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "volume.blend"))
    data.filepath = "//" + os.path.basename(paths[0])
    if len(paths) > 1:
        data.is_sequence, data.frame_start, data.frame_duration = True, 1, len(paths)
    scene.render.fps = fps
    scene.frame_start, scene.frame_end = 1, len(paths)
    look = bpy.data.materials.new("volume")
    look.use_nodes = True
    tree = look.node_tree
    tree.nodes.clear()
    gas, end = tree.nodes.new("ShaderNodeVolumePrincipled"), tree.nodes.new("ShaderNodeOutputMaterial")
    size = [n * voxel for n in held["density"].shape[1:]]
    peak = float(held["density"].max()) or 1.0
    gas.inputs["Density Attribute"].default_value = "density"
    gas.inputs["Density"].default_value = 10.0 / (max(size) * peak)
    if "temperature" in held:
        gas.inputs["Temperature Attribute"].default_value = "temperature"
    if "flame" in held:
        glow = tree.nodes.new("ShaderNodeAttribute")
        glow.attribute_name = "flame"
        tree.links.new(glow.outputs["Fac"], gas.inputs["Emission Strength"])
        gas.inputs["Emission Color"].default_value = (1.0, 0.35, 0.06, 1)
    tree.links.new(gas.outputs[0], end.inputs["Volume"])
    data.materials.append(look)
    from mathutils import Vector
    middle = Vector(origin[k] + size[k] / 2 for k in range(3))
    span = sum(s * s for s in size) ** 0.5
    away = Vector((1.0, -1.6, 0.4)).normalized()
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.location = middle + away * span * 1.8
    camera.rotation_euler = (-away).to_track_quat("-Z", "Y").to_euler()
    camera.data.clip_end = span * 50
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.rotation_euler = 4.0, (math.radians(45), 0, math.radians(30))
    for thing in (camera, sun):
        scene.collection.objects.link(thing)
    scene.camera = camera
    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    scene.world = world
    for node in world.node_tree.nodes:
        if node.type == "BACKGROUND":
            node.inputs[0].default_value, node.inputs[1].default_value = (0.25, 0.4, 0.7, 1), 0.6
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "volume.blend"), relative_remap=False)


def work(source, voxel, origin, fps, floor, out):
    import openvdb as vdb
    started = time.time()
    held = grids(source)
    frames = held["density"].shape[0]
    paths, rows = [], []
    for k in range(frames):
        paths.append(os.path.join(out, f"volume_{k + 1:04d}.vdb"))
        rows.append(write(vdb, held, k, voxel, origin, floor, paths[-1]))
    scene_for(paths, held, voxel, origin, fps, out)
    return {"openvdb": ".".join(str(v) for v in vdb.LIBRARY_VERSION), "grids": sorted(held), "frames": frames, "fps": fps,
            "cells": list(held["density"].shape[1:]), "voxel_m": voxel, "origin_m": origin,
            "size_m": [round(n * voxel, 6) for n in held["density"].shape[1:]], "frame_facts": rows,
            "bytes": sum(os.path.getsize(p) for p in paths), "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    ARGS = sys.argv[sys.argv.index("--") + 1:]
    OUT = ARGS[-1]
    bl.main(lambda: work(ARGS[0], float(ARGS[1]), [float(v) for v in ARGS[2:5]], int(ARGS[5]), float(ARGS[6]), OUT), OUT, SCHEMA)
