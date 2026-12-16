# SPDX-License-Identifier: GPL-3.0-or-later
# cloth.drape: Blender's own cloth solver on one object of a .blend, baked into the file, with each frame's stretch
# and speed measured; or a thin shell for paper and card (cloth_shell.py); a cycle made to loop for a motion clip;
# and a garment or armour fitted to a body first. Runs inside Blender (render-box-blender).
#   blender -b --factory-startup <file.blend> --python blender_cloth.py -- <recipe.json> <out folder>
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import blender_load as bl  # noqa: E402
import cloth_shell as cs  # noqa: E402

SCHEMA = "render.cloth_measures.v1"
#: Starting values per fabric: mass (kg a vertex), tension, compression and shear stiffness, bending stiffness.
PRESETS = {"silk": (0.15, 5.0, 5.0, 5.0, 0.05), "cotton": (0.3, 15.0, 15.0, 15.0, 0.5),
           "denim": (1.0, 40.0, 40.0, 40.0, 10.0), "leather": (0.4, 80.0, 80.0, 80.0, 150.0),
           "rubber": (3.0, 15.0, 15.0, 15.0, 25.0), "hair": (0.05, 10.0, 10.0, 5.0, 2.0),
           "paper": (0.2, 80.0, 80.0, 80.0, 2.0), "card": (0.4, 120.0, 120.0, 120.0, 20.0)}
#: How far a fitted piece sits outside the body when the call names no fit_offset, in metres.
FIT_OFFSETS = {"garment": 0.004, "armour": 0.01}
#: A fitted vertex nearer the body than this is counted as inside it.
FIT_INSIDE_M = -0.001
#: An edge this many times its rest length means the cloth tore loose or blew up.
STRETCH_MAX = 3.0


def stretch(rest, points, edges):
    """The longest edge over its rest length, or None when the evaluated mesh no longer has the rest mesh's edges."""
    if len(edges) != len(rest):
        return None
    worst = 0.0
    for (a, b), length in zip(edges, rest):
        if length > 1e-9:
            worst = max(worst, math.dist(points[a], points[b]) / length)
    return worst


def top_band(heights, share):
    """The indexes of the vertices within the top ``share`` of the cloth's height (0 to 0.5), at least one."""
    low, high = min(heights), max(heights)
    cut = high - share * (high - low)
    picked = [i for i, z in enumerate(heights) if z >= cut - 1e-9]
    return picked or [max(range(len(heights)), key=heights.__getitem__)]


def body_tree(body):
    """A BVH of the body's rest mesh in world space, so polygon indices are the mesh's own."""
    mesh, matrix = body.data, body.matrix_world
    points = [matrix @ v.co for v in mesh.vertices]
    return BVHTree.FromPolygons(points, [tuple(p.vertices) for p in mesh.polygons]), mesh


def nearest_on(tree, points):
    """The nearest body point, its normal and its polygon for every point (world space)."""
    near, normals, faces = [], [], []
    for point in points:
        location, normal, index, _distance = tree.find_nearest(point)
        if location is None:
            raise bl.Blocked("CLOTH_FIT_BODY", "the body has no surface to fit against")
        near.append(tuple(location))
        normals.append(tuple(normal))
        faces.append(index)
    return np.array(near), np.array(normals), faces


def mesh_edges(mesh):
    return np.array([tuple(e.vertices) for e in mesh.edges], dtype=np.int64).reshape(-1, 2)


def fit(piece, body, mode, offset):
    """Pushes every vertex of the piece that sits inside the body, or nearer than offset, out along the body's normal,
    with the moves smoothed over the piece's edges so it does not crumple; armour then takes the body's bone weights
    and follows its armature. Returns the fit's facts."""
    tree, body_mesh = body_tree(body)
    matrix, inverse = piece.matrix_world, piece.matrix_world.inverted()
    world = np.array([tuple(matrix @ v.co) for v in piece.data.vertices])
    near, normals, faces = nearest_on(tree, world)
    before = cs.signed_gaps(world, near, normals)
    moved_points, _move = cs.push_out(world, near, normals, offset)
    moves = cs.smooth_moves(moved_points - world, mesh_edges(piece.data))
    fitted = world + moves
    near, normals, faces = nearest_on(tree, fitted)
    fitted, _move = cs.push_out(fitted, near, normals, offset)
    near, normals, faces = nearest_on(tree, fitted)
    after = cs.signed_gaps(fitted, near, normals)
    for vertex, point in zip(piece.data.vertices, fitted):
        vertex.co = inverse @ Vector(point)
    facts = {"fit": mode, "fit_to": body.name, "fit_offset_m": offset, "vertices": len(fitted),
             "inside_before": int((before < FIT_INSIDE_M).sum()), "inside_after": int((after < FIT_INSIDE_M).sum()),
             "max_move_m": round(float(np.linalg.norm(fitted - world, axis=1).max(initial=0.0)), 5),
             "mean_gap_m": round(float(after.mean()), 5) if len(after) else None}
    if mode == "armour":
        facts.update(bind_to_body(piece, body, body_mesh, faces, fitted))
    return facts


def bind_to_body(piece, body, body_mesh, faces, fitted):
    """Each armour vertex takes the bone weights of the nearest body polygon's vertices, by inverse distance, and the
    piece follows the body's armature."""
    rig = next((m.object for m in body.modifiers if m.type == "ARMATURE" and m.object is not None), None)
    if rig is None:
        raise bl.Blocked("CLOTH_FIT_NO_RIG", f"{body.name} has no Armature modifier with a rig to follow")
    bones = {b.name for b in rig.data.bones if b.use_deform}
    names = {g.index: g.name for g in body.vertex_groups if g.name in bones}
    matrix = body.matrix_world
    weights = {}
    for index, (face, point) in enumerate(zip(faces, fitted)):
        corners = body_mesh.polygons[face].vertices
        share = {}
        for corner in corners:
            gap = max(float(np.linalg.norm(np.array(tuple(matrix @ body_mesh.vertices[corner].co)) - point)), 1e-6)
            for group in body_mesh.vertices[corner].groups:
                if group.group in names and group.weight > 0:
                    share[names[group.group]] = share.get(names[group.group], 0.0) + group.weight / gap
        total = sum(share.values())
        for name, value in share.items():
            weights.setdefault(name, []).append((index, value / total))
    for name, rows in weights.items():
        group = piece.vertex_groups.get(name) or piece.vertex_groups.new(name=name)
        for index, value in rows:
            group.add([index], value, "REPLACE")
    if not any(m.type == "ARMATURE" for m in piece.modifiers):
        piece.modifiers.new("armature", "ARMATURE").object = rig
    world = piece.matrix_world.copy()
    piece.parent = rig
    piece.matrix_world = world
    weighted = {i for rows in weights.values() for i, _ in rows}
    return {"rig": rig.name, "bones_used": len(weights), "unweighted_vertices": len(fitted) - len(weighted)}


def fcurves(action):
    """Every F-curve of an action, for a layered action as well as a plain one."""
    found = list(getattr(action, "fcurves", None) or [])
    for layer in getattr(action, "layers", None) or []:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", None) or []:
                found.extend(bag.fcurves)
    return found


def cycle_actions():
    """Makes every action repeat past its end, so the body moves for every warm cycle; returns each one's length."""
    lengths = {}
    for action in bpy.data.actions:
        for curve in fcurves(action):
            if not any(m.type == "CYCLES" for m in curve.modifiers):
                curve.modifiers.new("CYCLES")
        start, end = action.frame_range
        lengths[action.name] = round(end - start, 3)
    return lengths


def evaluated_points(obj, scene, frame):
    scene.frame_set(frame)
    shaped = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    made = shaped.to_mesh()
    points = np.array([tuple(v.co) for v in made.vertices])
    shaped.to_mesh_clear()
    return points


def play_cache(obj, path, until, start, loop=None):
    """Replaces the object's modifiers up to and including until (the cloth, or none for the shell) with a Mesh Cache
    that plays path: from start at the scene's pace, or round and round every loop frames."""
    while until is not None and obj.modifiers and obj.modifiers[0] != until:
        obj.modifiers.remove(obj.modifiers[0])
    if until is not None:
        obj.modifiers.remove(until)
    cache = obj.modifiers.new("cloth_cache", "MESH_CACHE")
    cache.cache_format, cache.filepath, cache.interpolation = "PC2", "//" + os.path.basename(path), "LINEAR"
    if loop:
        cache.play_mode, cache.time_mode = "CUSTOM", "FRAME"
        curve = cache.driver_add("eval_frame")
        curve.driver.type = "SCRIPTED"
        curve.driver.expression = f"frame - {start} - {loop} * floor((frame - {start}) / {loop})"
    else:
        cache.play_mode, cache.frame_start = "SCENE", float(start)
    obj.modifiers.move(len(obj.modifiers) - 1, 0)


def write_pc2(path, frames):
    import struct
    frames = np.ascontiguousarray(frames, dtype="<f4")
    with open(path, "wb") as handle:
        handle.write(b"POINTCACHE2\0" + struct.pack("<iiffi", 1, frames.shape[1], 0.0, 1.0, frames.shape[0]))
        handle.write(frames.tobytes())


def shell_work(recipe, scene, cloth_object, colliders, pin, start, end, started, extra):
    """The thin-shell solver (cloth_shell.py) on the object, pushed out of every collider each substep."""
    material = recipe.get("preset") or "paper"
    if material not in cs.SHELLS:
        raise bl.Blocked("CLOTH_SHELL_PRESET", f"the shell takes preset {' or '.join(cs.SHELLS)}, not {material}")
    for modifier in [m for m in cloth_object.modifiers if m.type == "CLOTH"]:
        cloth_object.modifiers.remove(modifier)
    mesh, matrix = cloth_object.data, cloth_object.matrix_world
    if len(mesh.vertices) > cs.SHELL_VERTICES_MAX:
        raise bl.Blocked("CLOTH_SHELL_TOO_DENSE", f"{len(mesh.vertices)} vertices; the shell takes {cs.SHELL_VERTICES_MAX}")
    mesh.calc_loop_triangles()
    triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
    points = np.array([tuple(matrix @ v.co) for v in mesh.vertices])
    pinned = []
    if pin:
        index = cloth_object.vertex_groups[pin].index
        pinned = [v.index for v in mesh.vertices if any(g.group == index and g.weight > 0.5 for g in v.groups)]
    trees = [body_tree(obj)[0] for obj in colliders]

    def collide(x):
        for tree in trees:
            near, normals, _faces = nearest_on(tree, x)
            x, _move = cs.push_out(x, near, normals, 0.002)
        return x

    try:
        frames, facts = cs.shell(points, triangles, frames=end - start + 1, fps=scene.render.fps, material=material,
                                 pinned=pinned, substeps=int(recipe.get("quality") or 8), collide=collide if trees else None)
    except FloatingPointError as error:
        raise bl.Blocked("CLOTH_EXPLODED", f"{error}: raise quality") from None
    inverse = np.array(matrix.inverted())
    local = frames @ inverse[:3, :3].T + inverse[:3, 3]
    name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or "cloth"
    path = os.path.join(OUT, f"{name}_shell.pc2")
    write_pc2(path, local)
    play_cache(cloth_object, path, None, start)
    if facts["max_stretch"] > STRETCH_MAX:
        raise bl.Blocked("CLOTH_EXPLODED", f"an edge reached {facts['max_stretch']:.1f} times its rest length")
    bl.save(OUT, name, export_glb=False)
    speeds = np.linalg.norm(np.diff(frames, axis=0), axis=2).mean(axis=1) * scene.render.fps
    return {"name": name, "solver": "shell", "cloth": cloth_object.name, "colliders": [o.name for o in colliders],
            "pin_group": pin, "preset": material, "quality": int(recipe.get("quality") or 8), "frame_start": start,
            "frame_end": end, "vertices": len(points), "stretch_measured": True, "max_stretch": facts["max_stretch"],
            "creased_stencils": facts["creased_stencils"], "cache": os.path.basename(path),
            "end_speed_m_s": round(float(speeds[-1]), 5) if len(speeds) else None,
            "frames": [{"frame": start + i, "mean_speed_m_s": None if i == 0 else round(float(speeds[i - 1]), 5)}
                       for i in range(len(frames))], **extra, "seconds": round(time.time() - started, 2)}


def work(recipe):
    started = time.time()
    scene = bpy.context.scene
    cloth_object = bpy.data.objects.get(recipe["cloth"])
    if cloth_object is None or cloth_object.type != "MESH":
        raise bl.Blocked("CLOTH_OBJECT", f"the file has no mesh object named {recipe['cloth']}")
    colliders = []
    for name in recipe.get("colliders") or []:
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            raise bl.Blocked("CLOTH_COLLIDER", f"the file has no mesh object named {name}")
        colliders.append(obj)
    pin = recipe.get("pin_group")
    if recipe.get("pin_top"):
        heights = [(cloth_object.matrix_world @ v.co)[2] for v in cloth_object.data.vertices]
        group = cloth_object.vertex_groups.get("pin_top") or cloth_object.vertex_groups.new(name="pin_top")
        group.add(top_band(heights, float(recipe["pin_top"])), 1.0, "REPLACE")
        pin = "pin_top"
    if pin and pin not in cloth_object.vertex_groups:
        raise bl.Blocked("CLOTH_PIN_GROUP", f"{cloth_object.name} has no vertex group named {pin}")
    start, end = int(recipe.get("frame_start") or scene.frame_start), int(recipe.get("frame_end") or scene.frame_end)
    extra = {}
    if recipe.get("fit_to"):
        body = bpy.data.objects.get(recipe["fit_to"])
        if body is None or body.type != "MESH":
            raise bl.Blocked("CLOTH_FIT_BODY", f"the file has no mesh object named {recipe['fit_to']}")
        mode = recipe.get("fit") or "garment"
        extra["fit"] = fit(cloth_object, body, mode, float(recipe.get("fit_offset") or FIT_OFFSETS[mode]))
        if mode == "armour":
            name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or "cloth"
            bl.save(OUT, name, export_glb=True)
            return {"name": name, "solver": "fit", "cloth": cloth_object.name, **extra,
                    "seconds": round(time.time() - started, 2)}
        if body not in colliders:
            colliders.append(body)
    loop = int(recipe.get("loop") or 0)
    if loop:
        warm = int(recipe.get("loop_warm", 1))
        blend = max(1, min(12, loop // 4))
        extra["loop"] = {"frames": loop, "warm_cycles": warm, "blend_frames": blend, "actions": cycle_actions()}
        end = start + (warm + 1) * loop + blend - 1
    if end <= start:
        raise bl.Blocked("CLOTH_RANGE", "frame_end must be after frame_start")
    if recipe.get("solver") == "shell":
        return shell_work(recipe, scene, cloth_object, colliders, pin, start, end, started, extra)
    cloth = next((m for m in cloth_object.modifiers if m.type == "CLOTH"), None)
    if cloth is None:
        cloth = cloth_object.modifiers.new("cloth", "CLOTH")
    settings = cloth.settings
    (settings.mass, settings.tension_stiffness, settings.compression_stiffness, settings.shear_stiffness,
     settings.bending_stiffness) = PRESETS[recipe.get("preset") or "cotton"]
    settings.quality = int(recipe.get("quality") or 8)
    cloth.collision_settings.use_self_collision = bool(recipe.get("self_collision", True))
    if pin:
        settings.vertex_group_mass = pin
        if recipe.get("pin_stiffness") is not None:
            settings.pin_stiffness = float(recipe["pin_stiffness"])
    for obj in colliders:
        if not any(m.type == "COLLISION" for m in obj.modifiers):
            obj.modifiers.new("collision", "COLLISION")
        if recipe.get("collider_thickness") is not None:
            obj.collision.thickness_outer = float(recipe["collider_thickness"])
        if recipe.get("collider_friction") is not None:
            obj.collision.cloth_friction = float(recipe["collider_friction"])
    cloth.point_cache.frame_start, cloth.point_cache.frame_end = start, end
    with bpy.context.temp_override(scene=scene):
        bpy.ops.ptcache.bake_all(bake=True)
    mesh = cloth_object.data
    rest = [math.dist(mesh.vertices[e.vertices[0]].co, mesh.vertices[e.vertices[1]].co) for e in mesh.edges]
    frames, before, worst, comparable = [], None, 0.0, True
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        shaped = cloth_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
        made = shaped.to_mesh()
        points = [tuple(v.co) for v in made.vertices]
        ratio = stretch(rest, points, [tuple(e.vertices) for e in made.edges])
        shaped.to_mesh_clear()
        if any(not math.isfinite(c) for p in points for c in p):
            raise bl.Blocked("CLOTH_EXPLODED", f"a vertex is not finite at frame {frame}: raise quality")
        speed = None
        if before is not None and len(before) == len(points):
            speed = sum(math.dist(a, b) for a, b in zip(before, points)) / len(points) * scene.render.fps
        before = points
        comparable = comparable and ratio is not None
        worst = max(worst, ratio or 0.0)
        frames.append({"frame": frame, "max_stretch": None if ratio is None else round(ratio, 4),
                       "mean_speed_m_s": None if speed is None else round(speed, 5)})
    if worst > STRETCH_MAX:
        raise bl.Blocked("CLOTH_EXPLODED", f"an edge reached {worst:.1f} times its rest length: raise quality, or pin less")
    name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or "cloth"
    if loop:
        first = start + warm * loop
        cycle = np.stack([evaluated_points(cloth_object, scene, f) for f in range(first, first + loop + blend)])
        looped, jump = cs.loop_seam(cycle, blend)
        path = os.path.join(OUT, f"{name}_loop.pc2")
        write_pc2(path, looped)
        play_cache(cloth_object, path, cloth, start, loop)
        extra["loop"].update({"cache": os.path.basename(path), "seam_jump": round(jump, 3)})
    bl.save(OUT, name, export_glb=False)
    return {"name": name, "solver": "cloth", "cloth": cloth_object.name, "colliders": [o.name for o in colliders], "pin_group": pin,
            "pinned_vertices": sum(1 for v in mesh.vertices for g in v.groups
                                   if pin and g.group == cloth_object.vertex_groups[pin].index and g.weight > 0),
            "preset": recipe.get("preset") or "cotton", "quality": settings.quality, "frame_start": start,
            "frame_end": end, "vertices": len(mesh.vertices), "stretch_measured": comparable,
            "max_stretch": round(worst, 4) if comparable else None,
            "end_speed_m_s": frames[-1]["mean_speed_m_s"], "frames": frames, **extra,
            "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    RECIPE, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
    with open(RECIPE, encoding="utf-8") as handle:
        bl.main(lambda: work(json.load(handle)), OUT, SCHEMA)
    if os.path.isfile(os.path.join(OUT, "report.json")):
        os.replace(os.path.join(OUT, "report.json"), os.path.join(OUT, "measures.json"))
