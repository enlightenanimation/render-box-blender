# SPDX-License-Identifier: GPL-3.0-or-later
# blender.rigid_drop: pieces (mesh.fracture's piece_NNN.obj, or any meshes) dropped onto a floor in Blender's rigid
# body world (Bullet), simulated frame by frame, measured (nothing sinks through the floor; the pieces come to rest)
# and baked to keyframes in an animated GLB. Runs inside Blender (render-box-blender); needs no extension.
#   blender -b --python blender_rigid_drop.py -- <frames> <fps> <drop m> <friction> <bounce> <density> <piece...> <out>
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.rigid_drop_facts.v1"
#: A piece's lowest point may sit this far under the floor (Bullet's collision margin) before it counts as sunk.
SINK_M = 0.02
#: Every piece moves slower than this over the last frame when the drop has come to rest.
REST_M_S = 0.05
#: Vertex-frames read for the floor check; past it the vertices are sampled evenly.
CHECK_BUDGET = 20_000_000


def parse(args):
    """(frames, fps, drop, friction, bounce, density, pieces, out) from the script's arguments."""
    if len(args) < 8:
        raise bl.Blocked("NO_PIECES", "give at least one piece file")
    frames, fps = int(args[0]), int(args[1])
    drop, friction, bounce, density = (float(v) for v in args[2:6])
    return frames, fps, drop, friction, bounce, density, list(args[6:-1]), args[-1]


def speeds(track_a, track_b, fps):
    """Each piece's speed in m/s between two frames' locations."""
    return [sum((a - b) ** 2 for a, b in zip(pa, pb)) ** 0.5 * fps for pa, pb in zip(track_a, track_b)]


def volume(obj):
    import bmesh
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    mesh.transform(obj.matrix_world)
    try:
        return abs(mesh.calc_volume(signed=False))
    finally:
        mesh.free()


def work(frames, fps, drop, friction, bounce, density, paths, out):
    started = time.time()
    pieces = []
    for k, path in enumerate(paths):
        pieces += bl.meshes(bl.load(path, fresh=(k == 0)))
    if not pieces:
        raise bl.Blocked("NO_MESHES", "the piece files hold no meshes")
    scene = bpy.context.scene
    scene.render.fps = fps
    scene.frame_start, scene.frame_end = 1, frames
    for obj in pieces:
        bl.only([obj], obj)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bpy.ops.object.origin_set(type="ORIGIN_CENTER_OF_VOLUME")
    low, high = bl.bounds(pieces)
    for obj in pieces:
        obj.location.z += drop - low.z
    span = max(high.x - low.x, high.y - low.y, 1.0)
    bpy.ops.mesh.primitive_plane_add(size=span * 20, location=(0.5 * (low.x + high.x), 0.5 * (low.y + high.y), 0))
    floor = bpy.context.active_object
    floor.name = "floor"
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.substeps_per_frame, world.solver_iterations = 10, 20
    world.point_cache.frame_start, world.point_cache.frame_end = 1, frames
    bl.only([floor], floor)
    bpy.ops.rigidbody.object_add(type="PASSIVE")
    floor.rigid_body.collision_shape = "BOX"
    floor.rigid_body.friction, floor.rigid_body.restitution = friction, bounce
    facts = []
    for obj in pieces:
        bl.only([obj], obj)
        bpy.ops.rigidbody.object_add(type="ACTIVE")
        body = obj.rigid_body
        body.collision_shape, body.collision_margin = "CONVEX_HULL", 0.001
        body.friction, body.restitution = friction, bounce
        size = volume(obj)
        body.mass = max(density * size, 1e-4)
        facts.append({"name": obj.name, "volume_m3": round(size, 9), "mass_kg": round(body.mass, 6)})
    vertices = sum(len(o.data.vertices) for o in pieces)
    step = max(1, int(vertices * frames / CHECK_BUDGET) + 1)
    tracks, lowest = [], float("inf")
    for frame in range(1, frames + 1):
        scene.frame_set(frame)
        row = []
        for obj in pieces:
            m = obj.matrix_world
            lowest = min(lowest, min((m @ v.co).z for v in obj.data.vertices[::step]))
            q = m.to_quaternion()
            row.append([round(c, 5) for c in (*m.translation, q.w, q.x, q.y, q.z)])
        tracks.append(row)
    last = speeds([r[:3] for r in tracks[-1]], [r[:3] for r in tracks[-2]], fps) if frames > 1 else [0.0]
    if lowest < -SINK_M:
        raise bl.Blocked("SANK", f"a piece went {-lowest:.3f} m under the floor: give the pieces closed meshes, or "
                                 "more frames per second")
    # The recorded fall becomes keyframes directly: bpy.ops.rigidbody.bake_to_keyframes needs a 3D view's context,
    # which a background Blender has none of (farm proof, 14 Dec 2026). With the world off, the keys move the pieces.
    world.enabled = False
    for i, obj in enumerate(pieces):
        obj.rotation_mode = "QUATERNION"
        for frame, row in enumerate(tracks, start=1):
            obj.location, obj.rotation_quaternion = row[i][:3], row[i][3:]
            obj.keyframe_insert("location", frame=frame)
            obj.keyframe_insert("rotation_quaternion", frame=frame)
    bpy.data.objects.remove(floor, do_unlink=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, "drop.glb"), export_format="GLB", export_animations=True)
    with open(os.path.join(out, "tracks.json"), "w", encoding="utf-8") as handle:
        json.dump({"fps": fps, "frames": frames, "columns": ["x", "y", "z", "qw", "qx", "qy", "qz"],
                   "pieces": [dict(f, track=[row[i] for row in tracks]) for i, f in enumerate(facts)]}, handle)
    return {"pieces": len(pieces), "frames": frames, "fps": fps, "drop_m": drop, "friction": friction,
            "bounce": bounce, "density_kg_m3": density, "mass_kg": round(sum(f["mass_kg"] for f in facts), 6),
            "min_z_m": round(lowest, 5), "final_speed_max_m_s": round(max(last), 5),
            "settled": max(last) < REST_M_S, "vertex_step": step, "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    ARGS = sys.argv[sys.argv.index("--") + 1:]
    OUT = ARGS[-1]
    bl.main(lambda: work(*parse(ARGS)), OUT, SCHEMA)
