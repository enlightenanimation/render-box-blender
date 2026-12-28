# SPDX-License-Identifier: GPL-3.0-or-later
# cloth.drape: Blender's own cloth solver on one object of a .blend, baked into the file, with each frame's stretch
# and speed measured; or a thin shell for paper and card (cloth_shell.py); a cycle made to loop for a motion clip;
# a garment or armour fitted to a body first; and a figure's own hair hanging from its head (hair_hang.py).
# Runs inside Blender (render-box-blender).
#   blender -b --factory-startup <file.blend> --python blender_cloth.py -- <recipe.json> <out folder>
import json
import math
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from mathutils.kdtree import KDTree  # noqa: E402

import blender_load as bl  # noqa: E402
import cloth_shell as cs  # noqa: E402
import hair_hang as hh  # noqa: E402

SCHEMA = "render.cloth_measures.v1"
#: Starting values per fabric: areal density (kg/m^2), tension, compression and shear stiffness, bending stiffness.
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
#: ``make: skirt``: the frames before the first in which the figure goes from its rest pose into the motion while the cloth falls.
SETTLE_FRAMES = 48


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


def _transform_point(matrix_world, co):
    """Transform a 3D point by a Blender 4x4 Matrix, nested sequence, or numpy array."""
    if matrix_world is None:
        return (float(co[0]), float(co[1]), float(co[2]))
    if isinstance(matrix_world, (tuple, list, np.ndarray)):
        x, y, z = float(co[0]), float(co[1]), float(co[2])
        return (
            float(matrix_world[0][0]) * x + float(matrix_world[0][1]) * y + float(matrix_world[0][2]) * z + float(matrix_world[0][3]),
            float(matrix_world[1][0]) * x + float(matrix_world[1][1]) * y + float(matrix_world[1][2]) * z + float(matrix_world[1][3]),
            float(matrix_world[2][0]) * x + float(matrix_world[2][1]) * y + float(matrix_world[2][2]) * z + float(matrix_world[2][3]),
        )
    p = matrix_world @ co
    return (float(p[0]), float(p[1]), float(p[2]))


def mesh_area_m2(mesh, matrix_world=None) -> float:
    """Total world-space surface area (m^2) across mesh polygons via triangle-fan cross products."""
    points = [_transform_point(matrix_world, v.co) for v in mesh.vertices]
    total = 0.0
    for poly in mesh.polygons:
        verts = poly.vertices
        if len(verts) < 3:
            continue
        p0x, p0y, p0z = points[verts[0]]
        for i in range(1, len(verts) - 1):
            p1x, p1y, p1z = points[verts[i]]
            p2x, p2y, p2z = points[verts[i + 1]]
            ax, ay, az = p1x - p0x, p1y - p0y, p1z - p0z
            bx, by, bz = p2x - p0x, p2y - p0y, p2z - p0z
            cx = ay * bz - az * by
            cy = az * bx - ax * bz
            cz = ax * by - ay * bx
            total += 0.5 * math.sqrt(cx * cx + cy * cy + cz * cz)
    return float(total)


def cloth_vertex_mass(areal_density_kg_m2: float, area_m2: float, vertex_count: int) -> float:
    """Per-vertex mass (kg) so total mesh mass equals areal density times surface area, clamped cleanly."""
    if area_m2 > 0 and vertex_count > 0:
        raw = (areal_density_kg_m2 * area_m2) / vertex_count
    else:
        raw = areal_density_kg_m2 / max(vertex_count, 1)
    return min(10.0, max(1e-5, float(raw)))


def cloth_air_damping(area_m2: float, vertex_count: int) -> float:
    """Per-vertex air damping scaled by area per vertex for realistic terminal fall speed."""
    if area_m2 > 0 and vertex_count > 0:
        return min(10.0, max(0.0, 150.0 * area_m2 / vertex_count))
    return 1.0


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


def posed_lengths(obj, scene, modifier, frames):
    """Each edge's longest length over ``frames`` with the pose alone, the solver off, and never under a quarter of the
    middle edge: a raised arm stretches a skinned sleeve several times over before any cloth moves, and a 1 mm edge in a
    collar that opens to 4 mm is no explosion."""
    pairs = np.array([tuple(e.vertices) for e in obj.data.edges])
    shown, modifier.show_viewport = modifier.show_viewport, False
    longest = np.array([math.dist(obj.data.vertices[a].co, obj.data.vertices[b].co) for a, b in pairs])
    for frame in frames:
        points = evaluated_points(obj, scene, frame)
        if len(points) != len(obj.data.vertices):
            break
        longest = np.maximum(longest, np.linalg.norm(points[pairs[:, 0]] - points[pairs[:, 1]], axis=1))
    modifier.show_viewport = shown
    return np.maximum(longest, 0.25 * np.median(longest)).tolist()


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


def rest_points(obj):
    """An object's points at rest as the picture shapes them, in the world. A human.build body and its clothes keep the
    person's height and build in shape keys: their plain mesh is somebody else's."""
    n = len(obj.data.vertices)
    base = np.empty(3 * n)
    obj.data.vertices.foreach_get("co", base)
    keys = obj.data.shape_keys
    if keys is not None and keys.use_relative:
        of = {}
        for block in keys.key_blocks:
            of[block.name] = np.empty(3 * n)
            block.data.foreach_get("co", of[block.name])
        base = of[keys.reference_key.name].copy()
        for block in keys.key_blocks:
            if block.value and not block.mute:
                base += block.value * (of[block.name] - of[block.relative_key.name])
    here = np.array(obj.matrix_world)
    return base.reshape(-1, 3) @ here[:3, :3].T + here[:3, 3]


def body_ring(points, z, around, band=0.02):
    """How far a body reaches from its middle in each of ``around`` directions at height z: the middle and the reaches."""
    slab = points[np.abs(points[:, 2] - z) < band]
    if len(slab) < 8:
        raise bl.Blocked("CLOTH_SKIRT_BODY", f"the body has no waist or hips at {z:.2f} m to hang a skirt on")
    middle = (slab[:, :2].max(axis=0) + slab[:, :2].min(axis=0)) / 2
    ways = np.stack([np.cos(around), np.sin(around)], axis=1)
    return middle, ((slab[:, :2] - middle) @ ways.T).max(axis=0)


#: How stiff the sewn hem of a skirt is against bending.
HEM_BENDING = 80.0
#: Friction of a skirt on the legs, as a lining has it. With the solver's own 5 the cloth clings to a leg and bunches behind it.
LINING = 0.5
#: How many skin points a point of the waistband follows.
BAND_NEAR = 60


def make_skirt(body, rig, recipe):
    """A skirt built on a figure at rest: a ring at the waist, over the hips with room to spare, then out by ``flare`` to its
    hem. Its waistband rides the hips' bone; everything under it is the solver's. A garment drawn tight around two legs has
    no cloth for a stride: the hem must be longer round than the step is wide."""
    bones = rig.data.bones
    if any(n not in bones for n in ("pelvis", "spine_01", "thigh_l", "calf_l")):
        raise bl.Blocked("CLOTH_SKIRT_BODY", "a skirt hangs on a figure with game_engine bones (human.build's)")
    length, flare = float(recipe.get("skirt_length") or 0.5), float(recipe.get("skirt_flare") or 0.4)
    trunk = {g.index for g in body.vertex_groups if g.name in ("pelvis", "spine_01", "spine_02", "thigh_l", "thigh_r", "calf_l", "calf_r")}
    # a human.build body carries unseen helper shapes, wider than the person: its group "body" is the person
    skin = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    chosen = [v for v in body.data.vertices if sum(g.weight for g in v.groups if g.group in trunk) > 0.5
              and (skin is None or any(g.group == skin and g.weight > 0 for g in v.groups))]
    points = rest_points(body)[[v.index for v in chosen]]
    under = [rest_points(o) for o, _heavy, _high in garments_over(body, rig, (rig.matrix_world @ bones["thigh_l"].head_local).z)]
    hip = (rig.matrix_world @ bones["thigh_l"].head_local).z
    waist = hip + 0.10
    count, step = 96, 0.0135
    around = np.linspace(0, 2 * math.pi, count, endpoint=False)
    rows, faces, reach, middle = [], [], None, None
    down = int(round(length / step))
    for k in range(down + 1):
        z = waist - k * step
        if z > hip - 0.09:
            middle, now = body_ring(points, z, around, 0.01 if k < 2 else 0.02)
            now = now + 0.007 + 0.011 * min(1.0, k * step / 0.08)
            for blouse in under:                # and over what is tucked into it: its buttons stay inside
                slab = blouse[np.abs(blouse[:, 2] - z) < 0.02]
                slab = slab[np.abs(slab[:, :2] - middle).max(axis=1) < 0.24]        # a hand by the hip is no blouse
                if len(slab):
                    way = np.arctan2(slab[:, 1] - middle[1], slab[:, 0] - middle[0]) % (2 * math.pi)
                    far = np.linalg.norm(slab[:, :2] - middle, axis=1) + 0.004
                    for i, r in zip((way / (2 * math.pi) * count).astype(int), far):
                        for j in (i % count, (i + 1) % count):
                            now[j] = max(now[j], min(r, now[j] + 0.02))
            reach = now if reach is None else np.maximum(reach, now)
        else:                                   # below the seat a skirt hangs from its widest place and opens
            reach = reach + step * flare
        for a, r in zip(around, reach):
            rows.append((middle[0] + r * math.cos(a), middle[1] + r * math.sin(a), z))
    for k in range(down):
        for i in range(count):
            j = (i + 1) % count
            faces.append((k * count + i, (k + 1) * count + i, (k + 1) * count + j, k * count + j))
    mesh = bpy.data.meshes.new(recipe["cloth"])
    mesh.from_pydata(rows, [], faces)
    mesh.shade_smooth()
    skirt = bpy.data.objects.new(recipe["cloth"], mesh)
    for collection in body.users_collection:
        collection.objects.link(skirt)
    paint = bpy.data.materials.new(recipe["cloth"])
    paint.use_nodes = True
    shader = paint.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value, shader.inputs["Roughness"].default_value = (0.10, 0.13, 0.22, 1), 0.85
    mesh.materials.append(paint)
    follow, band = skirt.vertex_groups.new(name="pelvis"), skirt.vertex_groups.new(name="waistband")
    follow.add(range(4 * count, len(rows)), 1.0, "REPLACE")
    names = {g.index: g.name for g in body.vertex_groups}
    for i in range(4 * count):                  # the band bends with the waist under it, not with the hips alone
        near, share = np.argsort(((points - np.array(rows[i])) ** 2).sum(axis=1))[:BAND_NEAR], {}
        for k in near:                          # many skin points, not the nearest: neighbours on the band move alike
            for g in chosen[int(k)].groups:
                if g.weight > 0 and names[g.group] in bones:
                    share[names[g.group]] = share.get(names[g.group], 0.0) + g.weight / len(near)
        for name, weight in share.items():
            (skirt.vertex_groups.get(name) or skirt.vertex_groups.new(name=name)).add([i], weight, "REPLACE")
    for k in range(4):                          # the band holds, and lets go over two rows
        band.add(range(k * count, (k + 1) * count), (1.0, 1.0, 0.6, 0.25)[k], "REPLACE")
    sewn = skirt.vertex_groups.new(name="hem")      # a hem is folded and sewn: stiffer than the cloth over it
    for k, w in zip(range(down, down - 7, -1), (1.0, 1.0, 1.0, 0.8, 0.55, 0.3, 0.12)):
        sewn.add(range(k * count, (k + 1) * count), w, "REPLACE")
    skirt.modifiers.new("armature", "ARMATURE").object = rig
    skirt.parent = rig
    skirt.matrix_parent_inverse = rig.matrix_world.inverted()
    thick = skirt.modifiers.new("thickness", "SOLIDIFY")
    thick.thickness, thick.offset = 0.002, 1.0
    hem = 2 * math.pi * float(np.mean(reach))
    return skirt, {"length_m": length, "flare": flare, "hem_round_m": round(hem, 3), "vertices": len(rows)}


#: ``make: top``: how much of the shirt below the shoulder joint is still held (m), and what a cuff keeps of the hold.
TOP_HELD, CUFF_HOLD = (0.03, 0.17), 0.3
#: How much lower (m) the cloth is held at the sides, where a hanging arm lies against the ribs.
SIDE_HELD = 0.08
#: The shirt is cut from the skin no lower than this under the hip joints (m): below it the trunk parts into legs.
TOP_CUT = 0.05
#: How high over the hip joints (m) trousers may reach; what goes higher is a dress, and is cut there.
WAIST_MOST = 0.14
#: How much cloth may fall back towards the body for each metre under its widest place.
HANGS_IN = 0.25
#: Room over the shoulders, and at a cuff: a sleeve with a hem's room stands off the arm like a cap once the arm hangs.
SHOULDER_ROOM, CUFF_ROOM = 0.0025, 0.012
#: What the upper side of a sleeve keeps of its room: it lies on the arm and has its width below. Room all round stands off the
#: outside of a hanging arm like padding.
SLEEVE_TOP = 0.15
#: How wide (m) the chest under a shirt is evened out before it is cut and solved: cloth bridges the fine shape of a chest, and a
#: shirt that prints it looks wet. The skin there is hidden, so the evened chest is also what the finished cloth is read against.
CHEST_EVEN = 0.025
#: How wide a shirt's sewn edge is at the hem, and at neck and cuffs (m), and how stiff against bending.
HEM_WIDE, EDGE_WIDE, SHIRT_HEM = 0.025, 0.018, 80.0
#: The hem's light hold (the solver takes its fourth power): a hem that a hip or a hand once folded over comes out again.
HEM_HELD = 0.55
#: How far (m) from the neckline cloth still follows the skin instead of lying over its hollows: bridged, the neckline gapes.
NECK_CLOSE = 0.06
#: A shirt's neckband: its height, its rows, and its room over the skin (m).
NECKBAND, BAND_ROWS, BAND_ROOM = 0.02, 3, 0.003
#: Skin this far (m) inside a shirt's edges is never seen, so it is not drawn; at the hem more, which swings.
COVERED, COVERED_HEM = 0.04, 0.09


def longer(points, faces, below, end, step=0.02):
    """A garment's lower edge drawn straight down to the height ``end`` in rings: the edge is every open edge whose points lie
    under ``below``. The points, the faces, and for each new point the edge point it hangs from."""
    open_edges = {}
    for f in faces:
        for a, b in zip(f, (*f[1:], f[0])):
            if (b, a) in open_edges:
                del open_edges[b, a]
            else:
                open_edges[a, b] = True
    edge = [(a, b) for a, b in open_edges if points[a][2] < below and points[b][2] < below]
    ring = sorted({i for e in edge for i in e})
    if not ring:
        return points, faces, []
    turns = max(1, int(np.ceil((min(points[i][2] for i in ring) - end) / step)))
    middle = np.mean([points[i][:2] for i in ring], axis=0)
    points, faces, more, last = [tuple(p) for p in points], list(faces), [], {i: i for i in ring}
    for k in range(1, turns + 1):
        now = {}
        for i in ring:
            x, y, z = points[i]
            down = (z - end) * k / turns
            away = np.array([x, y]) - middle
            away = away / max(float(np.linalg.norm(away)), 1e-6) * 0.08 * down
            now[i] = len(points)
            points.append((x + float(away[0]), y + float(away[1]), z - down))
            more.append(i)
        faces += [(last[b], last[a], now[a], now[b]) for a, b in edge]
        last = now
    return np.array(points), faces, more


def hung(points, trunk, middle, top, bottom, step=0.01, count=72):
    """How far cloth hangs from the line through ``middle`` at each height and direction: round the outside of the trunk as a
    tape measure goes (across the hollows, not into them), down from its widest place, and evened out without ever coming
    nearer than the trunk itself. A function of points: their distance on that surface."""
    around = np.linspace(0, 2 * math.pi, count, endpoint=False)
    ways = np.stack([np.cos(around), np.sin(around)], axis=1)
    lean = np.cos(around[:, None] - around[None])
    heights, rows = np.arange(top, bottom - step, -step), []
    for z in heights:
        slab = trunk[np.abs(trunk[:, 2] - z) < 0.015]
        if len(slab) < 8:
            rows.append(rows[-1] if rows else np.zeros(count))
            continue
        support = ((slab[:, :2] - middle) @ ways.T).max(axis=0)
        reach = np.where(lean > 0.05, support[None] / np.maximum(lean, 0.05), np.inf).min(axis=1)
        rows.append(np.maximum(reach, rows[-1] - HANGS_IN * step) if rows else reach)
    grid = np.array(rows)
    wide = [np.roll(grid, k, axis=1) for k in (-2, -1, 0, 1, 2)]
    grid = np.max(wide, axis=0)
    grid = np.mean([np.roll(grid, k, axis=1) for k in (-2, -1, 0, 1, 2)], axis=0)
    tall = np.pad(grid, ((3, 3), (0, 0)), mode="edge")
    tall = np.max([tall[k:len(tall) - 6 + k] for k in range(7)], axis=0)
    tall = np.pad(tall, ((3, 3), (0, 0)), mode="edge")
    grid = np.mean([tall[k:len(tall) - 6 + k] for k in range(7)], axis=0)

    def reach_of(p):
        row = np.clip((top - p[:, 2]) / step, 0, len(grid) - 1.001)
        col = (np.arctan2(p[:, 1] - middle[1], p[:, 0] - middle[0]) % (2 * math.pi)) / (2 * math.pi) * count
        i, j = row.astype(int), col.astype(int) % count
        f, g = row - i, col - np.floor(col)
        n = (j + 1) % count
        return (1 - f) * ((1 - g) * grid[i, j] + g * grid[i, n]) + f * ((1 - g) * grid[i + 1, j] + g * grid[i + 1, n])
    return reach_of


def open_loops(faces):
    """The neighbours of every point on an open edge: a neckline, two cuffs and a hem."""
    seen = {}
    for f in faces:
        for a, b in zip(f, (*f[1:], f[0])):
            seen[min(a, b), max(a, b)] = seen.get((min(a, b), max(a, b)), 0) + 1
    beside = {}
    for (a, b), n in seen.items():
        if n == 1:
            beside.setdefault(a, []).append(b)
            beside.setdefault(b, []).append(a)
    return beside


def even_edges(points, faces, skin, turns=40):
    """A cut along the skin's own faces has teeth: its open edges are drawn even, on the skin, and three rows beside them
    follow. The points, and which of them moved."""
    beside = {i: n for i, n in open_loops(faces).items() if len(n) == 2}
    if not beside:
        return points, np.zeros(0, dtype=int)
    points = points.copy()
    rim = np.array(sorted(beside))
    sides = np.array([beside[i] for i in rim])
    for _ in range(turns):
        points[rim] = 0.5 * points[rim] + 0.25 * (points[sides[:, 0]] + points[sides[:, 1]])
        points[rim] = [tuple(skin.find_nearest(Vector(p))[0]) for p in points[rim]]
    around = {}
    for f in faces:
        for a, b in zip(f, (*f[1:], f[0])):
            around.setdefault(a, set()).add(b)
            around.setdefault(b, set()).add(a)
    known, row, rows = set(rim.tolist()), set(rim.tolist()), []
    for _ in range(3):
        row = {n for i in row for n in around[i]} - known
        known |= row
        rows += sorted(row)
    for _ in range(12):
        for i in rows:
            near = np.mean([points[n] for n in around[i]], axis=0)
            points[i] = tuple(skin.find_nearest(Vector(0.5 * points[i] + 0.5 * near))[0])
    return points, np.array(sorted(known))


def level_hem(points, faces, rim, reach, middle, rows=5, turns=30):
    """The cut's lower edge at one height and evenly round the body, and the rows over it with it: a cut along the skin follows
    the seat's fold inwards, and that cloth hangs out as a rag. ``reach`` keeps it outside the body."""
    beside, around = open_loops(faces), {}
    for f in faces:
        for a, b in zip(f, (*f[1:], f[0])):
            around.setdefault(a, set()).add(b)
            around.setdefault(b, set()).add(a)
    rim = [int(i) for i in rim if len(beside[int(i)]) == 2 and all(n in set(map(int, rim)) for n in beside[int(i)])]
    if len(rim) < 12:
        return points
    points, known, row, over = points.copy(), set(rim), set(rim), []
    for _ in range(rows):
        row = {n for i in row for n in around[i]} - known
        known |= row
        over += sorted(row)
    points[rim, 2] = float(np.median(points[rim, 2]))
    sides = np.array([beside[i] for i in rim])
    for _ in range(turns):
        points[rim] = 0.5 * points[rim] + 0.25 * (points[sides[:, 0]] + points[sides[:, 1]])
        for i in over:
            points[i] = 0.5 * points[i] + 0.5 * np.mean([points[n] for n in around[i]], axis=0)
        some = np.array(rim + over)
        now = np.linalg.norm(points[some, :2] - middle, axis=1)
        points[some, :2] += (points[some, :2] - middle) * np.maximum(0.0, reach(points[some]) / np.maximum(now, 1e-6) - 1.0)[:, None]
    return points


def garments_over(body, rig, height, skip=None):
    """The pack's garments that reach over ``height``: each with its points' heaviest bones and their heights at rest."""
    low = {"thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r", "pelvis", "spine_01", "spine_02", "spine_03",
           "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"}
    for obj in [o for o in rig.children_recursive if o.type == "MESH" and o not in (body, skip) and not o.hide_render]:
        names = {g.index: g.name for g in obj.vertex_groups}
        heavy = [max(((g.weight, names.get(g.group, "")) for g in v.groups if names.get(g.group, "") in rig.data.bones), default=(0, ""))[1]
                 for v in obj.data.vertices]
        high = rest_points(obj)[:, 2]
        # hair, eyes and shoes are no garment that reaches a shirt
        if heavy and sum(1 for h in heavy if h in low) >= 0.8 * len(heavy) and max(high) >= height:
            yield obj, heavy, high


def islands(faces, corners):
    """The faces in groups that share an edge or a corner on the flat pattern (``corners``: each face's points there)."""
    parent = list(range(len(faces)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    first = {}
    for i, (f, uv) in enumerate(zip(faces, corners)):
        for v, (a, b) in zip(f, uv):
            key = (v, round(a, 4), round(b, 4))
            if key in first:
                parent[root(i)] = root(first[key])
            else:
                first[key] = i
    out = {}
    for i in range(len(faces)):
        out.setdefault(root(i), []).append(i)
    return list(out.values())


def sewn_pieces(obj):
    """A garment's faces in the pieces it is sewn from: its pieces on the flat pattern, or without one its loose parts."""
    layer = obj.data.uv_layers.active
    faces = [tuple(f.vertices) for f in obj.data.polygons]
    corners = [[tuple(layer.data[k].uv) if layer else (0.0, 0.0) for k in f.loop_indices] for f in obj.data.polygons]
    return faces, islands(faces, corners)


def neckband(points, faces, ring, skin, axis):
    """A sewn band carried up the neck from the neckline: ``BAND_ROWS`` rows that lie on the skin. ``ring``: the neckline's points.
    The points and the faces with the band's at their end, in the direction of the faces they join."""
    ring = {int(i) for i in ring}
    ways = {(a, b) for f in faces for a, b in zip(f, (*f[1:], f[0])) if a in ring and b in ring}
    ahead = {b: a for a, b in ways if (b, a) not in ways}       # an edge between two faces is no edge of the opening
    last = [next(iter(ahead))] if ahead else []
    while last and ahead.get(last[-1]) not in (None, last[0]) and len(last) <= len(ahead):
        last.append(ahead[last[-1]])
    if len(last) < 8 or ahead.get(last[-1]) != last[0]:         # no closed neckline: the shirt goes without a band
        return points, faces
    rows, faces, row = [points], list(faces), points[last]
    for k in range(BAND_ROWS):
        row = row + axis * NECKBAND / BAND_ROWS
        for _ in range(4):
            row = 0.25 * np.roll(row, 1, axis=0) + 0.5 * row + 0.25 * np.roll(row, -1, axis=0)
        for i, q in enumerate(row):
            near, normal, _face, _far = skin.find_nearest(Vector(q))
            row[i] = np.array(near) + BAND_ROOM * np.array(normal)
        rows.append(row.copy())
        now = list(range(len(points) + k * len(row), len(points) + (k + 1) * len(row)))
        faces += [(last[i], last[(i + 1) % len(row)], now[(i + 1) % len(row)], now[i]) for i in range(len(row))]
        last = now
    return np.concatenate(rows), faces


def make_top(body, rig, recipe):
    """A loose shirt cut from the figure's own surface: the skin of trunk and upper arms, moved out by a little at the shoulders
    and by ``ease`` at the hem and cuffs, to just under the hips. So it starts near the body, has a person's
    shoulders, and carries the body's own weights: held at the shoulders, softly on the arm, free from the chest down."""
    import bmesh  # noqa: PLC0415

    bones = rig.data.bones
    if any(n not in bones for n in ("pelvis", "spine_02", "neck_01", "thigh_l", "upperarm_l", "upperarm_r", "lowerarm_l")):
        raise bl.Blocked("CLOTH_TOP_BODY", "a shirt is cut on a figure with game_engine bones (human.build's)")
    ease, sleeve = float(recipe.get("ease") or 0.035), float(recipe.get("sleeve") or 0.62)
    at = lambda n, end="head_local": np.array(rig.matrix_world @ getattr(bones[n], end))      # noqa: E731
    hip = float(at("thigh_l")[2])
    end = hip - float(recipe["hem_below_hip"] if recipe.get("hem_below_hip") is not None else TOP_CUT)
    hem = max(end, hip - TOP_CUT)
    shoulder = float(at("upperarm_l")[2])
    middle, half = float(at("spine_02")[0]), abs(float(at("upperarm_l")[0]) - float(at("spine_02")[0]))
    names = {g.index: g.name for g in body.vertex_groups}
    skin = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    trunk = ("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "thigh_l", "thigh_r")
    own, keep, hold, shaped, skinned = [], [], [], rest_points(body) + plain_chest(body, rig), []
    for v in body.data.vertices:
        row = {names[g.group]: g.weight for g in v.groups if g.weight > 0 and names[g.group] in bones}
        p = shaped[v.index]
        is_skin = skin is None or any(g.group == skin and g.weight > 0 for g in v.groups)
        arm = max(("l", "r"), key=lambda s: row.get(f"upperarm_{s}", 0.0) + row.get(f"lowerarm_{s}", 0.0))
        on_arm = row.get(f"upperarm_{arm}", 0.0) + row.get(f"lowerarm_{arm}", 0.0)
        a, b = at(f"upperarm_{arm}"), at(f"lowerarm_{arm}")
        along = float((p - a) @ (b - a) / ((b - a) @ (b - a)))
        ok = is_skin and p[2] > hem and row.get("neck_01", 0.0) + row.get("head", 0.0) < 0.5
        if on_arm > 0.5:
            ok = ok and along < sleeve
            hold.append(1.0 - (1.0 - CUFF_HOLD) * min(1.0, max(0.0, along) / sleeve))
        else:
            ok = ok and sum(row.get(n, 0.0) for n in trunk) + on_arm > 0.5
            # by the armpit the cloth goes with the arm: left free there it is crushed between arm and ribs
            side = SIDE_HELD * cs_smooth((abs(p[0] - middle) / max(half, 1e-3) - 0.5) / 0.3)
            free = cs_smooth((shoulder - TOP_HELD[0] - side - p[2]) / (TOP_HELD[1] - TOP_HELD[0]))
            hold.append(max(1.0 - free, min(0.9, 4.0 * on_arm)))
        low = min(1.0, max(0.0, (shoulder - p[2]) / max(shoulder - hem, 1e-3))) ** 1.5
        reach = min(1.0, max(0.0, along) / sleeve)
        arm_room, trunk_room = SHOULDER_ROOM + (CUFF_ROOM - SHOULDER_ROOM) * reach, SHOULDER_ROOM + (ease - SHOULDER_ROOM) * low
        along_arm = (b - a) / np.linalg.norm(b - a)
        over = np.array([0.0, 0.0, 1.0]) - along_arm[2] * along_arm
        own.append((p, row, min(1.0, on_arm) * arm_room + (1.0 - min(1.0, on_arm)) * trunk_room, on_arm, over / np.linalg.norm(over)))
        keep.append(ok)
        skinned.append(is_skin)
    faces = [tuple(f.vertices) for f in body.data.polygons if all(keep[i] for i in f.vertices)]
    if len(faces) < 200:
        raise bl.Blocked("CLOTH_TOP_BODY", "the body has too little skin between neck and hip to cut a shirt from")
    used = sorted({i for f in faces for i in f})
    new = {i: k for k, i in enumerate(used)}
    points, faces = np.array([own[i][0] for i in used]), [tuple(new[i] for i in f) for f in faces]
    from mathutils.interpolate import poly_3d_calc  # noqa: PLC0415

    skin_faces = [tuple(f.vertices) for f in body.data.polygons if all(skinned[i] for i in f.vertices)]
    surface = BVHTree.FromPolygons(shaped.tolist(), skin_faces)
    points, moved = even_edges(points, faces, surface)
    carried = {}                                # a point that moved along the skin bends as the skin does where it is now

    def skin_there(p):
        near, _normal, face, _far = surface.find_nearest(Vector(p))
        row = {}
        for i, share in zip(skin_faces[face], poly_3d_calc([Vector(shaped[i]) for i in skin_faces[face]], near)):
            for n, w in own[i][1].items():
                row[n] = row.get(n, 0.0) + max(0.0, share) * w
        return row, min(skin_faces[face], key=lambda i: float(((shaped[i] - p) ** 2).sum()))

    for k in moved.tolist():
        carried[k] = skin_there(points[k])[0]
    rim = np.array(sorted(open_loops(faces)))
    at_neck = rim[points[rim, 2] > shoulder - 0.05]
    at_neck = at_neck[np.abs(points[at_neck, 0] - middle) < 0.75 * half]
    to_neck = np.linalg.norm(points[:, None] - points[at_neck][None], axis=2).min(axis=1) if len(at_neck) else np.full(len(points), 9.0)
    at_hem = rim[points[rim, 2] < hem + 0.05]
    to_hem = np.linalg.norm(points[:, None] - points[at_hem][None], axis=2).min(axis=1) if len(at_hem) else np.full(len(points), 9.0)
    to_rim = np.linalg.norm(points[:, None] - points[rim][None], axis=2).min(axis=1)
    covered = [i for k, i in enumerate(used) if to_rim[k] > COVERED and to_hem[k] > COVERED_HEM]
    # cloth goes round the trunk, not along the skin: every point off the arms moves out to where cloth would hang
    arm_of = np.array([own[i][3] for i in used])
    middle = np.array([middle, float(at("spine_02")[1])])
    trunk_points = np.array([o[0] for o, k in zip(own, keep) if k and o[3] < 0.1])
    hung_at = hung(points, trunk_points, middle, shoulder, hem)
    reach = hung_at(points)
    now = np.linalg.norm(points[:, :2] - middle, axis=1)
    share = np.clip(1.0 - 3.0 * arm_of, 0.0, 1.0) * np.array([cs_smooth((shoulder - z) / 0.08) for z in points[:, 2]])
    points[:, :2] += (points[:, :2] - middle) * (np.maximum(0.0, reach / np.maximum(now, 1e-6) - 1.0) * share)[:, None]
    mesh = bpy.data.meshes.new(recipe["cloth"])
    mesh.from_pydata(points.tolist(), [], faces)
    mesh.update()
    normals = np.array([tuple(v.normal) for v in mesh.vertices])
    edges = np.array([tuple(e.vertices) for e in mesh.edges])
    count = np.bincount(edges.ravel(), minlength=len(points))[:, None]

    def even(values, turns):
        for _ in range(turns):
            total = np.zeros_like(values)
            np.add.at(total, edges[:, 0], values[edges[:, 1]])
            np.add.at(total, edges[:, 1], values[edges[:, 0]])
            values = 0.5 * values + 0.5 * total / count
        return values

    normals = even(normals, 12)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    # cloth lies over the hollows of a body: evened out, then never nearer the skin than its room
    over = np.clip((normals * np.array([own[i][4] for i in used])).sum(axis=1) + 0.3, 0, 1) * np.clip(arm_of, 0, 1)
    room = even((np.array([own[i][2] for i in used]) * (1 - (1 - SLEEVE_TOP) * over))[:, None], 6)
    near = np.array([cs_smooth(d / NECK_CLOSE) for d in to_neck])[:, None]
    room = SHOULDER_ROOM + (room - SHOULDER_ROOM) * near
    out = points + normals * room
    out = out + near * (even(out, 6) - out)
    short = np.maximum(0.0, room[:, 0] - ((out - points) * normals).sum(axis=1))
    out = out + normals * short[:, None]
    out = level_hem(out, faces, at_hem, lambda p: hung_at(p) + ease * 0.5, middle)
    source = list(used)
    if end < hem - 0.005:                       # the rest of the hem hangs straight down from the cut, round both legs
        out, faces, more = longer(out, faces, hem + 0.08, end)
        source += [used[i] for i in more]
    cut = len(out)
    neck = at("neck_01", "tail_local") - at("neck_01")
    out, faces = neckband(np.asarray(out, dtype=float), faces, at_neck, surface, neck / np.linalg.norm(neck))
    for k in range(cut, len(out)):
        carried[k], i = skin_there(out[k])
        source.append(i)
    mesh.clear_geometry()
    mesh.from_pydata(out.tolist(), [], faces)
    mesh.update()
    top = bpy.data.objects.new(recipe["cloth"], mesh)
    for collection in body.users_collection:
        collection.objects.link(top)
    groups = {n: top.vertex_groups.new(name=n) for n in sorted({n for i in source for n in own[i][1]})}
    held, sewn = top.vertex_groups.new(name="held"), top.vertex_groups.new(name="sewn")
    for k, i in enumerate(source):
        for n, w in carried.get(k, own[i][1]).items():
            groups[n].add([k], w, "REPLACE")
        rows_from_edge = to_rim[k] if k < len(to_rim) else 0.0 if k >= cut else 1.0
        if rows_from_edge < EDGE_WIDE or (k < len(to_hem) and to_hem[k] < HEM_WIDE):      # a sewn edge is cloth laid double
            sewn.add([k], 1.0, "REPLACE")
        grip = 1.0 if k >= cut else max(hold[i], HEM_HELD if k < len(to_hem) and to_hem[k] < HEM_WIDE else 0.0)
        if grip > 0.01:
            held.add([k], grip, "REPLACE")
    work_mesh = bmesh.new()
    work_mesh.from_mesh(mesh)
    bmesh.ops.subdivide_edges(work_mesh, edges=work_mesh.edges, cuts=1, use_grid_fill=True, smooth=0.0)
    work_mesh.to_mesh(mesh)
    work_mesh.free()
    mesh.shade_smooth()
    paint = bpy.data.materials.new(recipe["cloth"])
    paint.use_nodes = True
    shader = paint.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value, shader.inputs["Roughness"].default_value = (0.42, 0.36, 0.28, 1), 0.9
    mesh.materials.append(paint)
    top.modifiers.new("armature", "ARMATURE").object = rig
    top.parent = rig
    top.matrix_parent_inverse = rig.matrix_world.inverted()
    thick = top.modifiers.new("thickness", "SOLIDIFY")
    thick.thickness, thick.offset = 0.0026, 1.0
    thick.vertex_group, thick.thickness_vertex_group = "sewn", 0.55
    hidden = body.vertex_groups.new(name="under_top")
    hidden.add(covered, 1.0, "REPLACE")
    return top, {"skin_hidden": len(covered), "ease_m": ease, "sleeve_share": sleeve, "hem_height_m": round(end, 3), "hem_below_hip_m": round(hip - end, 3),
                 "cut_height_m": round(hem, 3), "neckband_points": len(out) - cut, "vertices": len(mesh.vertices)}


def cs_smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def take_off_the_old_top(body, rig, top, hem):
    """The pack's own shirt goes from under the new one, piece by sewn piece: a suit is one object, and a cut at one height would
    go through the waistband of its trousers. Trousers stay whole; what reaches far over the waist (a dress) is cut there. The
    skin that shirt had hidden shows again above the trousers. What is left of the clothes, to collide with."""
    import bmesh  # noqa: PLC0415

    left, cut = [], 0
    hip = float((rig.matrix_world @ rig.data.bones["thigh_l"].head_local).z)
    upper, waist = max(hem, hip) + 0.02, hip + 0.02
    for obj, heavy, high in list(garments_over(body, rig, upper, top)):
        faces, pieces = sewn_pieces(obj)
        sleeve = [h.startswith(("upperarm", "lowerarm", "clavicle")) for h in heavy]
        gone = set()
        for piece in pieces:
            over = sum(1 for i in piece if np.mean([high[v] for v in faces[i]]) > upper or any(sleeve[v] for v in faces[i]))
            gone.update(piece if over > 0.5 * len(piece) else [i for i in piece if max(high[v] for v in faces[i]) > hip + WAIST_MOST])
        if not gone and obj.data.shape_keys:        # a skirt solved before this shirt: its frames live in its mesh
            left.append(obj)
            continue
        waist = max([waist, *(float(high[v]) for i, f in enumerate(faces) if i not in gone for v in f)])
        shell = bmesh.new()
        shell.from_mesh(obj.data)
        shell.faces.ensure_lookup_table()
        before = len(shell.verts)
        bmesh.ops.delete(shell, geom=[shell.faces[i] for i in gone], context="FACES")
        cut += before - len(shell.verts)
        shell.to_mesh(obj.data)
        shell.free()
        if len(obj.data.polygons):
            left.append(obj)
    hands = np.flatnonzero(rest_points(body)[:, 2] > waist - 0.03).tolist()
    show_skin(body, hands)
    # and what the new one covers is not drawn: no skin there can show through a fold
    unseen = body.modifiers.new("under top", "MASK")
    unseen.vertex_group, unseen.invert_vertex_group = "under_top", True
    return left, cut


def show_skin(body, points):
    """The skin a garment had hidden shows again, now that the garment is off."""
    for modifier in body.modifiers:
        if modifier.type == "MASK" and "helper" not in modifier.name.lower() and modifier.vertex_group in body.vertex_groups:
            group = body.vertex_groups[modifier.vertex_group]
            if modifier.invert_vertex_group:
                group.remove(points)
            else:
                group.add(points, 1.0, "REPLACE")


def take_off_the_old_skirt(body, rig):
    """The pack's own skirt or trousers go before a new skirt hangs there: each sewn piece that lies mostly under the hips, and of a
    piece that reaches over them (a dress, a long blouse) only what hangs under them. Shoes stay. How many points went."""
    import bmesh  # noqa: PLC0415

    hip, cut = float((rig.matrix_world @ rig.data.bones["thigh_l"].head_local).z), 0
    for obj, heavy, high in list(garments_over(body, rig, hip)):
        faces, pieces = sewn_pieces(obj)
        arm = [h.startswith(("upperarm", "lowerarm", "clavicle")) for h in heavy]
        gone = set()
        for piece in pieces:
            piece = [i for i in piece if not any(arm[v] for v in faces[i])]
            low = [i for i in piece if np.mean([high[v] for v in faces[i]]) < hip]
            gone.update(piece if len(low) > 0.5 * len(piece) else [i for i in piece if max(high[v] for v in faces[i]) < hip - 0.02])
        shell = bmesh.new()
        shell.from_mesh(obj.data)
        shell.faces.ensure_lookup_table()
        before = len(shell.verts)
        bmesh.ops.delete(shell, geom=[shell.faces[i] for i in gone], context="FACES")
        cut += before - len(shell.verts)
        shell.to_mesh(obj.data)
        shell.free()
    if cut:
        show_skin(body, np.flatnonzero(rest_points(body)[:, 2] < hip).tolist())
    return cut


def plain_chest(body, rig):
    """How far each point of the body moves (world, at rest) when its chest is evened out: every chest point goes to the mean of
    the skin within CHEST_EVEN of it, by distance and by the skin each point stands for. Evening from neighbour to neighbour
    instead pulls the chest to wherever its points are dense, and leaves a peak there. Nothing moves near neck or arms."""
    points, move = rest_points(body), np.zeros((len(body.data.vertices), 3))
    names = {g.index: g.name for g in body.vertex_groups}
    top = float((rig.matrix_world @ rig.data.bones["upperarm_l"].head_local).z)
    share, trunk, area = np.zeros(len(points)), np.zeros(len(points), dtype=bool), np.zeros(len(points))
    for v in body.data.vertices:
        on = {names[g.group]: g.weight for g in v.groups if g.group in names}
        if "body" in body.vertex_groups and not on.get("body"):
            continue
        back = on.get("spine_02", 0.0) + on.get("spine_03", 0.0)
        trunk[v.index] = back + sum(on.get(n, 0.0) for n in ("spine_01", "pelvis", "clavicle_l", "clavicle_r")) > 0.5
        share[v.index] = min(1.0, 1.3 * back) * cs_smooth((top - 0.04 - points[v.index][2]) / 0.08)
    for f in body.data.polygons:
        ids = list(f.vertices)
        area[ids] += float(np.linalg.norm(np.cross(points[ids[2]] - points[ids[0]], points[ids[-1]] - points[ids[1]]))) / (2 * len(ids))
    skin = np.flatnonzero(trunk)
    for i in np.flatnonzero(share > 0.01):
        near = np.exp(-((points[skin] - points[i]) ** 2).sum(axis=1) / (2 * CHEST_EVEN ** 2)) * area[skin]
        if near.sum() > 1e-9:
            move[i] = share[i] * (near @ points[skin] / near.sum() - points[i])
    return move


def trunk_of(body, rig):
    """What a shirt can meet: trunk, arms and thighs, as ``legs_of`` gives a skirt its legs, the chest evened out."""
    solid = legs_of(body, ("pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r",
                          "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r"))
    move = plain_chest(body, rig) @ np.linalg.inv(np.array(body.matrix_world)[:3, :3]).T
    for block in [solid.data.vertices, *(k.data for k in solid.data.shape_keys.key_blocks)] if solid.data.shape_keys else [solid.data.vertices]:
        was = np.empty(3 * len(move))
        block.foreach_get("co", was)
        block.foreach_set("co", was + move.ravel())
    solid.data.update()
    return solid


def legs_of(body, parts=("pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r")):
    """The part of a body a skirt can meet, hips to feet, on a copy that never renders: the solver looks at every face it is
    given, and a head and two hands are most of a person's."""
    solid = body.copy()
    solid.name = f"{body.name}.legs"
    for collection in body.users_collection:
        collection.objects.link(solid)
    for modifier in [m for m in solid.modifiers if m.type == "MASK" and "helper" not in m.name.lower()]:
        solid.modifiers.remove(modifier)
    low = {g.index for g in body.vertex_groups if g.name in parts}
    solid.data = body.data.copy()
    group = solid.vertex_groups.new(name="under_skirt")
    group.add([v.index for v in solid.data.vertices if sum(g.weight for g in v.groups if g.group in low) > 0.3], 1.0, "REPLACE")
    mask = solid.modifiers.new("under skirt", "MASK")
    mask.vertex_group = group.name
    solid.hide_render, solid.display_type = True, "WIRE"
    return solid


def holds(poses, longest=12):
    """For a motion on twos or threes: each frame's run start, and the frames that carry the motion; or None when it is smooth
    already. ``poses``: one row a frame. A pose that lasts longer than ``longest`` frames is a person who stands still, no step,
    and stays still for as long."""
    same = np.abs(np.diff(poses, axis=0)).max(axis=1) < 1e-7
    first = [0]
    for k, held in enumerate(same):
        first.append(first[-1] if held else k + 1)
    starts, sizes = np.unique(first, return_counts=True)
    moving = sizes <= longest
    if moving.sum() < 3 or (sizes[moving] > 1).sum() <= 0.6 * moving.sum():
        return None
    return np.array(first), np.unique(np.concatenate([starts, (starts + sizes - 1)[~moving]]))


def between(starts, rows):
    """The smooth motion through the held poses: ``rows`` at the frames ``starts``, a cubic between them, one row a frame."""
    starts = np.asarray(starts)
    slope = np.gradient(rows, starts, axis=0) if len(starts) > 1 else np.zeros_like(rows)
    still = np.flatnonzero(np.abs(np.diff(rows, axis=0)).max(axis=1) < 1e-7)
    slope[still] = slope[still + 1] = 0.0           # who stands still does not drift on
    at = np.arange(starts[0], starts[-1] + 1)
    i = np.clip(np.searchsorted(starts, at, side="right") - 1, 0, max(0, len(starts) - 2))
    wide = np.maximum(starts[np.minimum(i + 1, len(starts) - 1)] - starts[i], 1)[:, None]
    t = ((at - starts[i])[:, None]) / wide
    j = np.minimum(i + 1, len(starts) - 1)
    return ((2 * t**3 - 3 * t**2 + 1) * rows[i] + (t**3 - 2 * t**2 + t) * wide * slope[i]
            + (3 * t**2 - 2 * t**3) * rows[j] + (t**3 - t**2) * wide * slope[j])


def smooth_steps(rig, start, end):
    """A figure animated on twos jumps two frames of motion at once, and a leg that jumps lands inside its skirt. The cloth is
    solved on the smooth motion through the held poses. The frame to begin at, each frame's run start and the way back to the
    steps; or None."""
    action = rig.animation_data.action if rig.animation_data else None
    if action is None:
        return None
    curves, frames, around = list(fcurves(action)), range(start, end + 1), 12
    if not curves:
        return None
    # read past both ends: a range may begin and end in the middle of a held pose
    poses = np.array([[c.evaluate(f) for c in curves] for f in range(start - around, end + around + 1)])
    found = holds(poses)
    if found is None:
        return None
    first, carry = found
    inside = around - int(first[around])            # frames of the first held pose that lie before the range
    if 0 < inside < around:                         # the solve begins with that pose, or body and cloth would differ in it
        return smooth_steps(rig, start - inside, end)
    smooth = between(carry, poses[carry])
    smooth = np.concatenate([smooth, np.repeat(poses[-1:], len(poses) - len(smooth), axis=0)])[around:around + len(frames)]
    poses, first = poses[around:around + len(frames)], np.maximum(first[around:around + len(frames)] - around, 0)

    def play(rows):
        for c, values in zip(curves, rows.T):
            for key in reversed([k for k in c.keyframe_points if start <= k.co.x <= end]):
                c.keyframe_points.remove(key, fast=True)
            for f, v in zip(frames, values):
                c.keyframe_points.insert(f, float(v), options={"FAST"}).interpolation = "LINEAR"
            c.update()
    play(smooth)
    return start, first, lambda: play(poses)


def settle_in(rig, start, frames):
    """Lets cloth begin from rest: over ``frames`` frames before ``start`` every bone but the hips goes from its rest pose into
    the motion's first pose and arrives with the motion's own speed; the hips begin to glide. Cloth that starts in the middle
    of a stride starts with legs through it, and cloth under a figure that leaves at full speed is torn along by it."""
    action = rig.animation_data.action if rig.animation_data else None
    if action is None:
        return start
    first, glide = start - frames, frames // 2
    for curve in fcurves(action):
        name = re.match(r'pose\.bones\["(.+)"\]\.(\w+)', curve.data_path)
        value, speed = curve.evaluate(start), (curve.evaluate(start + 2) - curve.evaluate(start)) / 2
        # what the clip did before this frame goes: a hip that jumps back into it would fling the cloth
        for key in reversed([k for k in curve.keyframe_points if k.co.x < start]):
            curve.keyframe_points.remove(key, fast=True)
        hips = not name or name.group(1) == "pelvis" or not rig.data.bones[name.group(1)].parent
        rest = 1.0 if name and name.group(2) == "rotation_quaternion" and curve.array_index == 0 else 0.0
        moves = name is None or name.group(2) == "location"
        for f in range(first, start):
            if hips:
                left = min(start - f, glide)        # from standing to the clip's own speed, at an even pace
                v = value - speed * (left - left * left / (2 * glide)) if moves else value
            else:
                t = min(1.0, max(0.0, (f - first - frames // 4) / (frames - frames // 4)))
                v = rest + (value - rest) * t * t * (3 - 2 * t) + (t**3 - t**2) * glide * speed
            curve.keyframe_points.insert(f, v, options={"FAST"}).interpolation = "LINEAR"
        curve.update()
    return first


def ride_in(solid, rig, scene, first, start):
    """A skirt solved before this shirt has frames from ``start`` on, and stands still before: while the figure settles and glides
    in, the skirt goes with the hips, or the shirt would meet it a metre ahead of her."""
    def hips():
        return np.array((rig.matrix_world @ rig.pose.bones["pelvis"].matrix).translation)
    scene.frame_set(start)
    home, there = hips(), np.array(solid.location)      # a sewn piece stands in the world's own axes, whatever the rig's are
    for frame in range(first, start + 1):
        scene.frame_set(frame)
        solid.location = there + hips() - home
        solid.keyframe_insert("location", frame=frame)


def overlap(points, faces, trees, clear=None):
    """How far each cloth point must move to lie ``clear`` outside the bodies (m), its way out, and how deep it is inside (m).
    A point is inside where the nearest skin looks away from it, no deeper than 6 cm (farther is the other side of the body,
    not a poke). Where another skin faces this one nearer than twice ``clear`` (an arm against the ribs), its place is the
    middle between them; where the two skins cross there is no outside, and the body, not the cloth, is what is wrong there."""
    clear = CLEAR_M if clear is None else clear
    move, out, deep = np.zeros(len(points)), np.zeros((len(points), 3)), np.zeros(len(points))
    for tree in trees:
        for i, p in enumerate(points):
            near, normal, _face, far = tree.find_nearest(Vector(p), 0.06)
            if near is None:
                continue
            gap = float((Vector(p) - near).dot(normal))
            if gap >= clear or (gap < 0 and far >= 0.06):
                continue
            to = clear
            _hit, facing, _face, width = tree.ray_cast(near + normal * 1e-4, normal, 0.6)
            if facing is not None:
                if facing.dot(normal) > 0:      # this skin is itself inside the body: seen from nowhere, and no way out
                    continue
                to = min(clear, 0.5 * width)
            if to - gap > move[i]:
                move[i], out[i] = to - gap, tuple(normal)
            deep[i] = max(deep[i], -gap)
    return move, out, deep


#: A cloth point is kept this far outside the skin after the solver, so a leg between two points does not show either.
CLEAR_M = 0.004
#: The same for a shirt, which lies on the shoulders.
CLEAR_TOP_M = 0.0025


def keep_as_keys(obj, frames, until, start):
    """The object's shape at every frame, kept in the .blend itself as shape keys played in turn: no cache file beside it to
    lose. The modifiers up to and with ``until`` are gone; what comes after (a thickness) stays."""
    while obj.modifiers[0] != until:
        obj.modifiers.remove(obj.modifiers[0])
    obj.modifiers.remove(until)
    for points in frames:
        obj.shape_key_add(name="cloth", from_mix=False).data.foreach_set("co", np.asarray(points, dtype=np.float32).ravel())
    keys = obj.data.shape_keys
    keys.use_relative = False
    for frame, block in ((start, keys.key_blocks[0]), (start + len(frames) - 1, keys.key_blocks[-1])):
        keys.eval_time = block.frame
        keys.keyframe_insert("eval_time", frame=frame)
    for curve in fcurves(keys.animation_data.action):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"


def bodies_near(colliders, world):
    """Each collider's faces near the cloth, as this frame has them."""
    trees = []
    low, high = world.min(axis=0) - 0.1, world.max(axis=0) + 0.1
    for obj in colliders:
        shaped = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        made = shaped.to_mesh()
        co = np.empty(3 * len(made.vertices))
        made.vertices.foreach_get("co", co)
        here = np.array(shaped.matrix_world)
        co = co.reshape(-1, 3) @ here[:3, :3].T + here[:3, 3]
        keep = ((co > low) & (co < high)).all(axis=1)
        polys = [tuple(p.vertices) for p in made.polygons if keep[p.vertices[0]]]
        shaped.to_mesh_clear()
        if polys:
            trees.append(BVHTree.FromPolygons(co.tolist(), polys))
    return trees


def place_of(point, frame, colliders):
    """Where a deepest point lies, in words an agent can use: the frame, the bone nearest to it and its height."""
    rig = next((m.object for o in colliders for m in o.modifiers if m.type == "ARMATURE" and m.object), None)
    near = None
    if rig is not None:
        middle = {b.name: rig.matrix_world @ ((b.head + b.tail) / 2) for b in rig.pose.bones}
        near = min(middle, key=lambda n: (middle[n] - Vector(point)).length)
    return {"frame": int(frame), "near_bone": near, "height_m": round(float(point[2]), 3)}


def read_contact(cloth_object, colliders, scene, start, end):
    """``contact`` for a drape as it was solved: how deep the cloth goes into its colliders, and where. Read on every frame up
    to 60 of them, else on 60 spread over the range, at up to 6000 points."""
    deepest, spot, inside, read = 0.0, None, 0, sorted({int(round(f)) for f in np.linspace(start, end, min(60, end - start + 1))})
    matrix = np.array(cloth_object.matrix_world)
    for frame in read:
        world = evaluated_points(cloth_object, scene, frame) @ matrix[:3, :3].T + matrix[:3, 3]
        world = world[::max(1, len(world) // 6000)]
        depth = overlap(world, None, bodies_near(colliders, world))[2]
        k = int(np.argmax(depth))
        deep = float(depth[k])
        inside += deep > 0.001
        if deep > deepest:
            deepest, spot = deep, place_of(world[k], frame, colliders)
    return {"inside_mm_most": round(1000 * deepest, 2), "deepest_at": spot, "frames_inside": int(inside), "frames_read": len(read)}


def without_teeth(points, edges, turns=4):
    """Solved cloth with its smallest creases evened out: a step in, a step a little larger out, so that nothing shrinks."""
    count = np.maximum(np.bincount(edges.ravel(), minlength=len(points)), 1)[:, None]
    for _ in range(turns):
        for step in (0.5, -0.52):
            total = np.zeros_like(points)
            np.add.at(total, edges[:, 0], points[edges[:, 1]])
            np.add.at(total, edges[:, 1], points[edges[:, 0]])
            points = points + step * (total / count - points)
    return points


def lift_clear(world, pairs, trees, clear=None, turns=24):
    """Cloth points and the middles of the legs between them moved outside the bodies, the points first, then each leg that
    crosses a fold of skin by both its ends, more gently each turn: a leg between arm and ribs would else be sent to and fro. After
    the first look only what moved is looked at again, and the best of all turns is what stays. The points, everything
    read at the end (points, then middles), and how deep each of it still is."""
    count = len(world)
    ends = np.concatenate([np.repeat(np.arange(count)[:, None], 2, axis=1), pairs])     # a point is a leg from itself to itself
    move, out, _deep = overlap(world, None, trees, clear)
    world = world + move[:, None] * out
    busy, deep, best = np.arange(len(ends)), np.zeros(len(ends)), None
    for turn in range(turns):
        _move, out, now = overlap(0.5 * (world[ends[busy, 0]] + world[ends[busy, 1]]), None, trees, clear)
        deep[busy] = now
        if best is None or deep.max() < best[1].max():
            best = world, deep.copy()
        over = now > 2e-4
        if turn == turns - 1 or not over.any():
            break
        push, times = np.zeros_like(world), np.zeros(count)
        for side in (0, 1):
            np.add.at(push, ends[busy[over], side], (max(0.5, 1.3 - 0.08 * turn) * now[over] + 3e-4 / (1 + 0.3 * turn))[:, None] * out[over])
            np.add.at(times, ends[busy[over], side], 1.0)
        world = world + push / np.maximum(times, 1.0)[:, None]
        moved = times > 0
        busy = np.flatnonzero(moved[ends[:, 0]] | moved[ends[:, 1]])
    world, deep = best
    return world, 0.5 * (world[ends[:, 0]] + world[ends[:, 1]]), deep


def clear_bodies(cloth_object, colliders, scene, start, end, cloth, held=None, clear=None):
    """Reads the solved cloth against the bodies every frame, moves what is inside out to the skin (the moves spread over the
    cloth's edges and three frames), and plays the result; ``held`` names for each frame the held pose it shows. The facts,
    before and after."""
    edges = mesh_edges(cloth_object.data)
    pairs = np.array([tuple(e.vertices) for e in cloth_object.data.edges])
    frames, before, after, moved, spots = [], [], [], [], None
    hidden = [(m, m.show_viewport) for m in cloth_object.modifiers if list(cloth_object.modifiers).index(m) > list(cloth_object.modifiers).index(cloth)]
    for m, _shown in hidden:
        m.show_viewport = False
    matrix = np.array(cloth_object.matrix_world)
    solved, all_trees = [], []
    for frame in range(start, end + 1):
        points = evaluated_points(cloth_object, scene, frame)
        world = points @ matrix[:3, :3].T + matrix[:3, 3]
        trees = bodies_near(colliders, world)
        solved.append(world)
        all_trees.append(trees)
        depth, out, deep = overlap(world, None, trees, clear)
        before.append(float(deep.max(initial=0)))
        if before[-1] > 0 and before[-1] == max(before):
            spots = place_of(world[int(np.argmax(deep))], frame, colliders)
        moved.append(depth[:, None] * out)
    steps = np.array(moved)
    spread = steps.copy()                       # a push begins and ends over its neighbours in time
    if len(steps) > 2:
        spread[1:-1] = np.where(np.abs(steps[1:-1]) > 0, steps[1:-1], 0.5 * (steps[:-2] + steps[2:]))
    left = None
    for k, (world, trees, move) in enumerate(zip(solved, all_trees, spread)):
        world = without_teeth(world + cs.smooth_moves(move, edges), pairs)
        world, read, deep = lift_clear(world, pairs, trees, clear)
        after.append(float(deep.max(initial=0)))
        if after[-1] > 0 and after[-1] == max(after):
            left = (read[int(np.argmax(deep))], start + k)
        frames.append(world)
    if left:                                    # the bones are named as that frame has them
        scene.frame_set(left[1])
        left = place_of(*left, colliders)
    for m, shown in hidden:
        m.show_viewport = shown
    inverse = np.array(cloth_object.matrix_world.inverted())
    if held is not None:
        frames = [frames[k] for k in held]
    keep_as_keys(cloth_object, np.array(frames) @ inverse[:3, :3].T + inverse[:3, 3], cloth, start)
    return {"inside_mm_most_solved": round(1000 * max(before), 2), "inside_mm_most": round(1000 * max(after), 2),
            "deepest_at_solved": spots, "deepest_at": left,
            "frames_inside_solved": sum(1 for d in before if d > 0.001)}


def named(name):
    """The object of that name; or, since a call's names carry no dots, the one whose name has a ``-`` for each other
    character (``mara-shirt`` for human.build's ``mara.shirt``)."""
    found = bpy.data.objects.get(name)
    if found is None:
        same = [o for o in bpy.data.objects if re.sub(r"[^A-Za-z0-9_-]", "-", o.name) == name]
        found = same[0] if len(same) == 1 else None
    return found


def whole_body(obj):
    """What the cloth meets. A dressed figure's mask hides the skin under each garment, and a shirt would fall through the
    hole; a copy without those masks, never rendered, stands in for it. The mask on the figure's helper points stays."""
    hiding = [m.name for m in obj.modifiers if m.type == "MASK" and "helper" not in m.name.lower()]
    if not hiding:
        return obj
    solid = obj.copy()                              # shares the mesh and its shape keys
    solid.name = f"{obj.name}.collider"
    for collection in obj.users_collection:
        collection.objects.link(solid)
    for name in hiding:
        solid.modifiers.remove(solid.modifiers[name])
    solid.hide_render, solid.display_type = True, "WIRE"
    return solid


#: ``make: hair``: guide hairs in all, frames the hair falls before the first, room (m) a guide keeps from skin and clothes.
HAIR_GUIDES, HAIR_FALLS, HAIR_ROOM = 48, 48, 0.006


def strands_follow(strands, hair, rig):
    """The drawn strands lie on the hair's own surface: each of their points is tied to the triangle beside it, by geometry nodes in
    the .blend itself, and goes where that triangle goes. Call it at rest, before the hair moves."""
    shaped = hair.evaluated_get(bpy.context.evaluated_depsgraph_get())
    made = shaped.to_mesh()
    made.calc_loop_triangles()
    here = np.array(shaped.matrix_world)
    co = np.empty(3 * len(made.vertices))
    made.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ here[:3, :3].T + here[:3, 3]
    tris = np.array([tuple(t.vertices) for t in made.loop_triangles])
    shaped.to_mesh_clear()
    # a strand on a sliver swings like a flag on a thread: only triangles of an honest shape carry strands
    sides = np.stack([co[tris[:, (k + 1) % 3]] - co[tris[:, k]] for k in range(3)], axis=1)
    area = 0.5 * np.linalg.norm(np.cross(sides[:, 0], sides[:, 1]), axis=1)
    tris = tris[4 * math.sqrt(3) * area > 0.2 * np.maximum((sides ** 2).sum(axis=(1, 2)), 1e-12)]
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist())
    data = strands.data
    points = np.empty(3 * len(data.points))
    data.points.foreach_get("position", points)
    here = np.array(strands.matrix_world)
    points = points.reshape(-1, 3) @ here[:3, :3].T + here[:3, 3]
    face = np.array([tree.find_nearest(Vector(p))[2] for p in points])
    corner = tris[face]
    a, b, c = (co[corner[:, k]] for k in range(3))
    u, v = b - a, c - a
    n = np.cross(u, v)
    size = (n * n).sum(1)
    q = points - a
    wb, wc = (np.cross(q, v) * n).sum(1) / size, (np.cross(u, q) * n).sum(1) / size
    wb, wc = np.clip(wb, -1, 2), np.clip(wc, -1, 2)
    high = np.clip((q * n).sum(1) / np.sqrt(size), -0.02, 0.02)
    strands.parent = None
    strands.matrix_world = Matrix.Identity(4)
    data.points.foreach_set("position", points.astype(np.float32).ravel())
    for name, kind, values in (("on_a", "INT", corner[:, 0]), ("on_b", "INT", corner[:, 1]), ("on_c", "INT", corner[:, 2]),
                               ("on_wb", "FLOAT", wb), ("on_wc", "FLOAT", wc), ("on_high", "FLOAT", high)):
        data.attributes.new(name, kind, "POINT").data.foreach_set("value", values.astype(np.int32 if kind == "INT" else np.float32))
    tree = bpy.data.node_groups.new("Strands on the hair", "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    new, link = tree.nodes.new, tree.links.new

    def attribute(name, kind):
        node = new("GeometryNodeInputNamedAttribute")
        node.data_type = kind
        node.inputs["Name"].default_value = name
        return next(s for s in node.outputs if s.enabled and s.name == "Attribute")

    def sums(operation, x, y):
        node = new("ShaderNodeVectorMath")
        node.operation = operation
        link(x, node.inputs[0])
        if y is not None:
            link(y, node.inputs["Scale"] if operation == "SCALE" else node.inputs[1])
        return node.outputs["Vector"]

    shell = new("GeometryNodeObjectInfo")
    shell.transform_space = "RELATIVE"
    shell.inputs["Object"].default_value = hair
    place = new("GeometryNodeInputPosition").outputs[0]
    at = []
    for name in ("on_a", "on_b", "on_c"):
        node = new("GeometryNodeSampleIndex")
        node.data_type, node.domain = "FLOAT_VECTOR", "POINT"
        link(shell.outputs["Geometry"], node.inputs["Geometry"])
        link(place, next(s for s in node.inputs if s.enabled and s.name == "Value"))
        link(attribute(name, "INT"), node.inputs["Index"])
        at.append(next(s for s in node.outputs if s.enabled))
    u, v = sums("SUBTRACT", at[1], at[0]), sums("SUBTRACT", at[2], at[0])
    up = sums("SCALE", sums("NORMALIZE", sums("CROSS_PRODUCT", u, v), None), attribute("on_high", "FLOAT"))
    whole = sums("ADD", sums("ADD", at[0], up), sums("ADD", sums("SCALE", u, attribute("on_wb", "FLOAT")),
                                                      sums("SCALE", v, attribute("on_wc", "FLOAT"))))
    move, first, last = new("GeometryNodeSetPosition"), new("NodeGroupInput"), new("NodeGroupOutput")
    link(first.outputs[0], move.inputs["Geometry"])
    link(whole, move.inputs["Position"])
    link(move.outputs[0], last.inputs[0])
    strands.modifiers.new("on the hair", "NODES").node_group = tree


def hair_work(recipe, scene, hair, body, rig, start, end, started):
    """The figure's own hair hangs from its head (hair_hang.py): what lies on the skull is held, the rest falls, swings after the
    head, rests on neck, shoulders and clothes, and is kept in the .blend frame by frame. The strands go with it."""
    bones = rig.data.bones
    if "head" not in bones:
        raise bl.Blocked("CLOTH_HAIR_BODY", "hair hangs from a figure with a bone named head (human.build's)")
    armature = next((m for m in hair.modifiers if m.type == "ARMATURE"), None)
    if armature is None:
        raise bl.Blocked("CLOTH_HAIR_BODY", f"{hair.name} is not on the figure's armature")
    head = bones["head"]
    brow = (rig.matrix_world @ head.head_local).z + 0.03
    points = rest_points(hair)
    index = body.vertex_groups["head"].index if "head" in body.vertex_groups else -1
    real = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    skull = [v.index for v in body.data.vertices if any(g.group == index and g.weight > 0.5 for g in v.groups)
             and (real is None or any(g.group == real and g.weight > 0 for g in v.groups))]
    find = KDTree(len(skull))
    for k, p in enumerate(rest_points(body)[skull]):
        find.insert(Vector(p), k)
    find.balance()
    held = np.array([p[2] > brow and find.find(Vector(p))[2] < 0.02 for p in points])
    gone, before = hh.along_hair(points, [tuple(e.vertices) for e in hair.data.edges], held)
    lines = hh.guides(points, gone, before, HAIR_GUIDES)
    if not len(lines):
        raise bl.Blocked("CLOTH_HAIR_SHORT", f"{hair.name} has no hair that hangs 5 cm free of the skull: leave it on the head bone")
    scene.frame_set(start)
    rig.data.pose_position = "REST"
    for modifier in hair.modifiers:
        if modifier.type == "SUBSURF":              # the strands are tied to these points: a render must not make others
            modifier.levels = modifier.render_levels = max(1, min(2, modifier.render_levels))
    bpy.context.view_layer.update()
    strands = bpy.data.objects.get(f"{hair.name}.strands")
    if strands is not None and strands.type == "CURVES":
        strands_follow(strands, hair, rig)
    rig.data.pose_position = "POSE"
    free = np.isfinite(gone) & (gone > 0.004)
    tied = hh.follow(points[free], lines)
    ease = np.clip(gone[free] / 0.04, 0, 1)[:, None]
    ease = ease * ease * (3 - 2 * ease)
    worn = [o for o, _heavy, _high in garments_over(body, rig, (rig.matrix_world @ bones["neck_01"].head_local).z - 0.12, hair)
            if o.type == "MESH" and o is not hair]
    colliders, trees, heads, at = [whole_body(body), *worn], [], [], []
    rest = rig.matrix_world @ head.matrix_local
    reach = float(gone[np.isfinite(gone)].max())
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        now = rig.matrix_world @ rig.pose.bones["head"].matrix
        heads.append(np.array(now @ rest.inverted()))
        middle = np.array(now.translation)
        at.append(middle)
        trees.append(bodies_near(colliders, np.array([middle - reach, middle + (0, 0, 0.2)])))
    every = np.array(hh.run_up(heads, at, HAIR_FALLS) + heads)

    def collide(f, x):
        k = max(0, f - HAIR_FALLS)
        away = heads[0][:3, 3] - every[f][:3, 3] if f < HAIR_FALLS else np.zeros(3)
        flat = x.reshape(-1, 3) + away
        for tree in trees[k]:
            for i, p in enumerate(flat):
                near, normal, _face, _far = tree.find_nearest(p, 0.02)
                if near is not None:
                    gap = (Vector(p) - near).dot(normal)
                    if gap < HAIR_ROOM:             # a step's worth: a point behind an ear is not thrown through it
                        flat[i] = p + min(HAIR_ROOM - gap, 0.003) * np.array(normal)
        return (flat - away).reshape(x.shape)

    swung = hh.swing(lines, every, scene.render.fps, collide)[HAIR_FALLS:]
    print(f"cloth.drape: hair of {len(lines)} guides solved in {time.time() - started:.0f} s", flush=True)
    edges, frames, deepest = mesh_edges(hair.data), [], 0.0
    low = gone[free] > 0.05
    for k, now in enumerate(swung):
        world = hh.place(heads[k], points)
        moved = hh.dressed(tied, now, heads[k])
        world[free] = world[free] * (1 - ease) + moved * ease
        spots = np.flatnonzero(free)[low]
        for turn in range(3):                       # hair between two guides lies over a shoulder, not in it
            depth, out, _deep = overlap(world[spots], None, trees[k])
            deepest = max(deepest, float(depth.max(initial=0))) if turn == 0 else deepest
            push = np.zeros_like(world)
            push[spots] = depth[:, None] * out
            world = world + (cs.smooth_moves(push, edges) if turn < 2 else push)
        frames.append(world)
    frames = np.array(frames)
    if hair.data.shape_keys:
        hair.shape_key_clear()
    inverse = np.array(hair.matrix_world.inverted())
    keep_as_keys(hair, frames @ inverse[:3, :3].T + inverse[:3, 3], armature, start)
    speeds = np.linalg.norm(np.diff(swung[:, :, -1], axis=0), axis=2).mean(axis=1) * scene.render.fps
    down = swung[-1][:, -1] - swung[-1][:, hh.GUIDE_POINTS // 2]
    name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or "cloth"
    bl.save(OUT, name, export_glb=False)
    grown = np.linalg.norm(np.diff(swung, axis=2), axis=3).sum(axis=2) / np.linalg.norm(np.diff(lines, axis=1), axis=2).sum(axis=1)
    return {"name": name, "solver": "hair", "cloth": hair.name, "colliders": [o.name for o in colliders], "frame_start": start,
            "frame_end": end, "vertices": len(points), "stretch_measured": True, "max_stretch": round(float(grown.max()), 4),
            "end_speed_m_s": round(float(speeds[-1]), 5) if len(speeds) else None,
            "hair": {"guides": len(lines), "longest_m": round(float(reach), 3), "free_share": round(float(free.mean()), 3),
                     "strands_follow": strands is not None, "tips_from_straight_down_deg":
                     round(float(np.degrees(np.arccos(np.clip(-down[:, 2] / np.maximum(np.linalg.norm(down, axis=1), 1e-9), -1, 1))).mean()), 1),
                     "pushed_out_mm_most": round(1000 * deepest, 1)},
            "frames": [{"frame": start + i, "mean_speed_m_s": None if i == 0 else round(float(speeds[i - 1]), 5)} for i in range(len(swung))],
            "seconds": round(time.time() - started, 2)}


def work(recipe):
    started = time.time()
    scene = bpy.context.scene
    start, end = int(recipe.get("frame_start") or scene.frame_start), int(recipe.get("frame_end") or scene.frame_end)
    extra, first, worn, made = {}, None, [], recipe.get("make") in ("skirt", "top", "hair")
    steps, back_to_steps = None, None
    if made:
        body = named(recipe.get("fit_to") or "")
        rig = next((m.object for m in body.modifiers if m.type == "ARMATURE" and m.object), None) if body is not None else None
        if rig is None:
            raise bl.Blocked("CLOTH_FIT_NO_RIG", "make needs fit_to, the name of a body with an armature")
        if recipe["make"] == "hair":
            hair = named(recipe["cloth"])
            if hair is None or hair.type != "MESH":
                raise bl.Blocked("CLOTH_OBJECT", f"the file has no hair named {recipe['cloth']}")
            return hair_work(recipe, scene, hair, body, rig, start, end, started)
        if recipe["make"] == "skirt":
            off = take_off_the_old_skirt(body, rig)
            cloth_object, extra["skirt"] = make_skirt(body, rig, recipe)
            extra["skirt"]["old_skirt_vertices_removed"] = off
            legs, grip = legs_of(body), {"pin_group": "waistband", "collider_thickness": 0.006, "collider_friction": LINING}
        else:
            cloth_object, extra["top"] = make_top(body, rig, recipe)
            worn, extra["top"]["old_top_vertices_removed"] = take_off_the_old_top(body, rig, cloth_object, extra["top"]["cut_height_m"])
            worn = [legs_of(o, ("pelvis", "spine_01", "thigh_l", "thigh_r")) for o in worn]
            legs = trunk_of(body, rig)
            soft = legs.modifiers.new("soft", "SMOOTH")     # cloth does not print the skin's fine shape
            soft.factor, soft.iterations = 0.5, 5
            grip = {"pin_group": "held", "collider_thickness": 0.003}
        recipe = {"quality": 14 if recipe["make"] == "skirt" else 9, "self_collision": recipe["make"] == "skirt", **grip, **recipe, "fit_to": None}
        stepped = smooth_steps(rig, start, end)
        if stepped:
            start, steps, back_to_steps = stepped
            extra["solved_smooth"] = {"held_poses": len(set(steps.tolist())), "frames": end - start + 1}
        first = settle_in(rig, start, SETTLE_FRAMES)
        extra["settle_from"] = first
        for solid in worn or []:
            if solid.data.shape_keys:
                ride_in(solid, rig, scene, first, start)
    cloth_object = cloth_object if made else named(recipe["cloth"])
    if cloth_object is None or cloth_object.type != "MESH":
        raise bl.Blocked("CLOTH_OBJECT", f"the file has no mesh object named {recipe['cloth']}")
    colliders = []
    for name in recipe.get("colliders") or []:
        obj = named(name)
        if obj is None or obj.type != "MESH":
            raise bl.Blocked("CLOTH_COLLIDER", f"the file has no mesh object named {name}")
        colliders.append(obj)
    if made:
        colliders = [legs, *worn, *(o for o in colliders if o is not body and o not in worn)]
    pin = recipe.get("pin_group")
    if recipe.get("pin_top"):
        heights = [(cloth_object.matrix_world @ v.co)[2] for v in cloth_object.data.vertices]
        group = cloth_object.vertex_groups.get("pin_top") or cloth_object.vertex_groups.new(name="pin_top")
        group.add(top_band(heights, float(recipe["pin_top"])), 1.0, "REPLACE")
        pin = "pin_top"
    if pin and pin not in cloth_object.vertex_groups:
        raise bl.Blocked("CLOTH_PIN_GROUP", f"{cloth_object.name} has no vertex group named {pin}")
    if recipe.get("fit_to"):
        body = named(recipe["fit_to"])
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
        smooth = next((i for i, m in enumerate(cloth_object.modifiers) if m.type == "SUBSURF"), None)
        if smooth is not None:                      # the solver takes the mesh as made; the smoothing comes after it
            cloth_object.modifiers.move(len(cloth_object.modifiers) - 1, smooth)
    settings = cloth.settings
    (areal_density, settings.tension_stiffness, settings.compression_stiffness, settings.shear_stiffness,
     settings.bending_stiffness) = PRESETS[recipe.get("preset") or "cotton"]
    area_m2 = mesh_area_m2(cloth_object.data, cloth_object.matrix_world)
    n_verts = len(cloth_object.data.vertices)
    if not made:
        settings.mass = cloth_vertex_mass(areal_density, area_m2, n_verts)
        settings.air_damping = cloth_air_damping(area_m2, n_verts)
    else:
        settings.mass = areal_density
    settings.quality = int(recipe.get("quality") or 8)
    cloth.collision_settings.use_self_collision = bool(recipe.get("self_collision", True))
    if pin:
        settings.vertex_group_mass = pin
        if recipe.get("pin_stiffness") is not None:
            settings.pin_stiffness = float(recipe["pin_stiffness"])
    colliders = [o if made and (o is legs or o in worn) else whole_body(o) for o in colliders]
    for obj in colliders:
        if not any(m.type == "COLLISION" for m in obj.modifiers):
            obj.modifiers.new("collision", "COLLISION")
        if recipe.get("collider_thickness") is not None:
            obj.collision.thickness_outer = float(recipe["collider_thickness"])
        if recipe.get("collider_friction") is not None:
            obj.collision.cloth_friction = float(recipe["collider_friction"])
    if made:                                    # a leg crosses several centimetres of cloth a frame: meet it early and often
        cloth.collision_settings.distance_min = 0.006 if recipe["make"] == "skirt" else 0.003     # the band is pinned no nearer
        cloth.collision_settings.self_distance_min = 0.003
        cloth.collision_settings.collision_quality = 6 if recipe["make"] == "skirt" else 3
        settings.air_damping = 2.0
        if recipe["make"] == "skirt":
            settings.vertex_group_bending, settings.bending_stiffness_max = "hem", HEM_BENDING
            # heavy, soft and well damped: a light skirt with a stiff hem throws one corner of it out like a flag
            settings.mass, settings.bending_stiffness, settings.air_damping = max(settings.mass, 1.2), 0.5, 2.0
            settings.tension_damping = settings.compression_damping = settings.shear_damping = 25.0
            settings.bending_damping = 5.0
            cloth.collision_settings.friction = LINING
        else:                                   # a shirt's sewn hem keeps its tail from flying up behind a walker
            settings.vertex_group_bending, settings.bending_stiffness_max = "sewn", SHIRT_HEM
            settings.mass, settings.air_damping = max(settings.mass, 0.4), 3.0
        scene.frame_start = first
    cloth.point_cache.frame_start, cloth.point_cache.frame_end = start if first is None else first, end
    with bpy.context.temp_override(scene=scene):
        bpy.ops.ptcache.bake_all(bake=True)
    print(f"cloth.drape: solved to frame {end} in {time.time() - started:.0f} s", flush=True)
    if made:
        scene.frame_start = start
    mesh = cloth_object.data
    rest = posed_lengths(cloth_object, scene, cloth, sorted({*range(start, end + 1, 4), end}))
    frames, before, worst, comparable = [], None, 0.0, True
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        shaped = cloth_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
        shape = shaped.to_mesh()
        points = [tuple(v.co) for v in shape.vertices]
        ratio = stretch(rest, points, [tuple(e.vertices) for e in shape.edges])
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
    pinned = sum(1 for v in mesh.vertices for g in v.groups if pin and g.group == cloth_object.vertex_groups[pin].index and g.weight > 0)
    quality = settings.quality
    if made:
        for modifier in [m for m in legs.modifiers if m.name == "soft"]:
            legs.modifiers.remove(modifier)
        extra["contact"] = clear_bodies(cloth_object, colliders, scene, start, end, cloth, steps,
                                        CLEAR_TOP_M if recipe["make"] == "top" else CLEAR_M)
        if back_to_steps:
            back_to_steps()
    elif colliders and not loop:
        extra["contact"] = read_contact(cloth_object, colliders, scene, start, end)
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
            "pinned_vertices": pinned, "preset": recipe.get("preset") or "cotton", "quality": quality, "frame_start": start,
            "frame_end": end, "vertices": len(mesh.vertices), "area_m2": round(area_m2, 4),
            "vertex_mass_kg": round(float(settings.mass), 7),
            "total_mass_kg": round(float(settings.mass) * n_verts, 4), "stretch_measured": comparable,
            "max_stretch": round(worst, 4) if comparable else None,
            "end_speed_m_s": frames[-1]["mean_speed_m_s"], "frames": frames, **extra,
            "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    RECIPE, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
    with open(RECIPE, encoding="utf-8") as handle:
        bl.main(lambda: work(json.load(handle)), OUT, SCHEMA)
    if os.path.isfile(os.path.join(OUT, "report.json")):
        os.replace(os.path.join(OUT, "report.json"), os.path.join(OUT, "measures.json"))
