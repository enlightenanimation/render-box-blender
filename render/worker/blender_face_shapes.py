# SPDX-License-Identifier: GPL-3.0-or-later
# face.shapes_from_template: the shape keys of a template head carried onto another head by nearest point, after the
# two heads' bounding boxes are laid over each other. Runs inside Blender (render-box-blender).
#   blender -b --factory-startup --python blender_face_shapes.py -- <target> <template> <strength> <out folder>
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector, kdtree  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.face_shapes.v1"
KEYS_MAX = 128
#: A template key moves when a vertex moves more than this share of the head's height (the report's count).
MOVE_MIN = 0.005
#: A key counts as carried when the target's furthest move is at least this share of the template's own.
CARRY_MIN = 0.5


def keyed(mesh):
    return len(mesh.data.shape_keys.key_blocks) - 1 if mesh.data.shape_keys else 0


def carried(delta, ratio, strength, to_local):
    """A template vertex's world-space move as the target vertex's local move."""
    return to_local @ Vector((delta[0] * ratio[0], delta[1] * ratio[1], delta[2] * ratio[2])) * strength


def template_reach(deltas, ratio, strength):
    """The furthest a key moves any template vertex, in world space at the target head's size: what it can carry."""
    return max((Vector((d[0] * ratio[0], d[1] * ratio[1], d[2] * ratio[2])).length * strength for d in deltas),
               default=0.0)


def carried_enough(furthest, reach):
    """Whether the target took a key: its furthest move is at least ``CARRY_MIN`` of the key's own reach. Two heads
    that do not lie over each other carry next to nothing; a key just past the floor (mouthPucker's 8.8 mm on a
    1.7 m figure, carried 8.2 mm, the farm, 14 Dec 2026) is carried though no vertex clears the floor."""
    return furthest >= CARRY_MIN * reach


def work(target_path, template_path, strength):
    started = time.time()
    targets = bl.meshes(bl.load(target_path))
    if not targets:
        raise bl.Blocked("FACE_NO_MESH", "target holds no mesh")
    target = max(targets, key=lambda m: len(m.data.vertices))
    added = bl.load(template_path, fresh=False)
    sources = [m for m in bl.meshes(added) if keyed(m)]
    if not sources:
        raise bl.Blocked("FACE_TEMPLATE_NO_KEYS", "template holds no mesh with shape keys")
    source = max(sources, key=keyed)
    blocks = source.data.shape_keys.key_blocks
    if len(blocks) - 1 > KEYS_MAX:
        raise bl.Blocked("FACE_TOO_MANY_KEYS", f"template has {len(blocks) - 1} shape keys; at most {KEYS_MAX}")
    s_low, s_high = bl.bounds([source])
    t_low, t_high = bl.bounds([target])
    s_size = [max(s_high[i] - s_low[i], 1e-9) for i in range(3)]
    t_size = [max(t_high[i] - t_low[i], 1e-9) for i in range(3)]
    ratio = [t_size[i] / s_size[i] for i in range(3)]
    world, rest = source.matrix_world, blocks[0].data
    tree = kdtree.KDTree(len(rest))
    for index, point in enumerate(rest):
        tree.insert(world @ point.co, index)
    tree.balance()
    nearest = []
    for vertex in target.data.vertices:
        p = target.matrix_world @ vertex.co
        q = Vector(tuple(s_low[i] + (p[i] - t_low[i]) / t_size[i] * s_size[i] for i in range(3)))
        nearest.append(tree.find(q)[1])
    if not target.data.shape_keys:
        target.shape_key_add(name="Basis", from_mix=False)
    had = {block.name for block in target.data.shape_keys.key_blocks}
    spin, to_local = world.to_3x3(), target.matrix_world.to_3x3().inverted()
    floor, facts, empty, still = MOVE_MIN * t_size[2], {}, [], []
    for block in list(blocks)[1:]:
        if block.name in had:
            raise bl.Blocked("FACE_KEY_EXISTS", f"target already has a shape key named {block.name}")
        # A key that moves no template vertex past the floor (a key that drives another mesh, the eyes' own, or a
        # macro left at rest) has nothing to carry: it is named, not added, and is no sign of two heads apart.
        reach = template_reach((spin @ (block.data[i].co - rest[i].co) for i in range(len(rest))), ratio, strength)
        if reach <= floor:
            still.append(block.name)
            facts[block.name] = {"moved_vertices": 0, "max_move_m": 0.0, "template_max_move_m": round(reach, 6)}
            continue
        new = target.shape_key_add(name=block.name, from_mix=False)
        moved, furthest = 0, 0.0
        for index, vertex in enumerate(target.data.vertices):
            near = nearest[index]
            delta = spin @ (block.data[near].co - rest[near].co)
            if delta.length_squared == 0.0:
                continue
            step = carried(delta, ratio, strength, to_local)
            new.data[index].co = vertex.co + step
            size = (target.matrix_world.to_3x3() @ step).length
            furthest = max(furthest, size)
            moved += size > floor
        facts[block.name] = {"moved_vertices": moved, "max_move_m": round(furthest, 6),
                             "template_max_move_m": round(reach, 6)}
        if not carried_enough(furthest, reach):
            empty.append(block.name)
    # read before the template's objects are removed: a removed object has no name
    template_name, template_vertices, template_keys = source.name, len(rest), len(blocks) - 1
    for obj in added:
        bpy.data.objects.remove(obj, do_unlink=True)
    if len(still) == template_keys:
        raise bl.Blocked("FACE_KEYS_EMPTY", f"none of the template's {len(still)} keys moves a vertex of its mesh "
                         f"({template_name}) past {round(floor, 4)} m: nothing to carry")
    if empty:
        raise bl.Blocked("FACE_KEYS_EMPTY", f"the target takes under half the move of {len(empty)} keys ({', '.join(empty[:8])}): "
                         "the two heads do not lie over each other (same pose, same up and forward axes)")
    name = os.path.splitext(os.path.basename(target_path))[0]
    bl.save(OUT, name)
    return {"name": name, "target": target.name, "template": template_name, "strength": strength, "keys": facts,
            "still_in_template": still, "target_vertices": len(target.data.vertices), "template_vertices": template_vertices,
            "head_height_m": round(t_size[2], 4), "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    TARGET, TEMPLATE, STRENGTH, OUT = sys.argv[sys.argv.index("--") + 1:][:4]
    bl.main(lambda: work(TARGET, TEMPLATE, float(STRENGTH)), OUT, SCHEMA)
