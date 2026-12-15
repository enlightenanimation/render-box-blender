# SPDX-License-Identifier: GPL-3.0-or-later
# rig.build: a whole rig written as data (render.rig_spec.v1): every bone's head, tail, roll, parent and deform flag,
# the pose constraints that make controls (IK, tracking, copied rotation and location, stretch), and the weights, either computed
# by Blender (automatic or envelope) or given vertex by vertex. Runs inside Blender (render-box-blender).
#   blender -b --factory-startup --python blender_rig_build.py -- <model> <spec.json> <out folder>
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.rig_facts.v1"
SPEC = "render.rig_spec.v1"
BONES_MAX = 512
BINDS = {"auto": "ARMATURE_AUTO", "envelope": "ARMATURE_ENVELOPE"}
#: Pose constraints a spec may add, by Blender's own type name: each one aims at a target bone (Blender 5.3's
#: limit constraints have no target, so they are left to a blender.render script).
CONSTRAINTS = ("IK", "DAMPED_TRACK", "COPY_ROTATION", "COPY_LOCATION", "STRETCH_TO")
#: The share of a mesh's vertices that may end with no deform weight before the call is refused.
UNWEIGHTED_MAX = 0.01


def _point(value, where):
    if (not isinstance(value, list) or len(value) != 3
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value)):
        raise bl.Blocked("RIG_SPEC", f"{where} is three finite numbers")
    return tuple(float(v) for v in value)


def check_spec(spec):
    """The spec's bones in an order where each parent comes before its children, after every rule is checked: unique
    names, known parents and no loop, a head apart from its tail, constraints of a known type on known bones, and
    weights on known deform bones between 0 and 1. Refuses RIG_SPEC by the first broken rule."""
    if not isinstance(spec, dict) or spec.get("schema") != SPEC:
        raise bl.Blocked("RIG_SPEC", f"the spec is a {SPEC} object")
    bones = spec.get("bones")
    if not isinstance(bones, list) or not 1 <= len(bones) <= BONES_MAX:
        raise bl.Blocked("RIG_SPEC", f"bones lists 1 to {BONES_MAX} bones")
    by_name = {}
    for bone in bones:
        name = bone.get("name") if isinstance(bone, dict) else None
        if not isinstance(name, str) or not 0 < len(name) <= 63 or name in by_name:
            raise bl.Blocked("RIG_SPEC", f"every bone has a unique name of 1 to 63 characters ({name!r})")
        head, tail = _point(bone.get("head"), f"{name}.head"), _point(bone.get("tail"), f"{name}.tail")
        if math.dist(head, tail) < 1e-6:
            raise bl.Blocked("RIG_SPEC", f"{name} has its head on its tail")
        by_name[name] = bone
    ordered, placed = [], set()
    while len(ordered) < len(bones):
        ready = [b for b in bones if b["name"] not in placed and (b.get("parent") is None or b["parent"] in placed)]
        if not ready:
            stuck = [b["name"] for b in bones if b["name"] not in placed]
            missing = [b.get("parent") for b in bones if b.get("parent") is not None and b["parent"] not in by_name]
            raise bl.Blocked("RIG_SPEC", f"unknown parent {missing[0]}" if missing else f"a parent loop among {stuck}")
        for bone in ready:
            ordered.append(bone)
            placed.add(bone["name"])
    for item in spec.get("constraints") or []:
        if item.get("type") not in CONSTRAINTS:
            raise bl.Blocked("RIG_SPEC", f"constraint type is one of {', '.join(CONSTRAINTS)}")
        for key in ("bone", "target"):
            if item.get(key) not in by_name:
                raise bl.Blocked("RIG_SPEC", f"constraint {key} {item.get(key)!r} is not a bone")
    bind = spec.get("bind", "auto")
    if bind not in (*BINDS, "weights", "none"):
        raise bl.Blocked("RIG_SPEC", "bind is auto, envelope, weights or none")
    deform = {b["name"] for b in bones if b.get("deform", True)}
    for mesh, groups in (spec.get("weights") or {}).items():
        for bone, pairs in (groups or {}).items():
            if bone not in deform:
                raise bl.Blocked("RIG_SPEC", f"weights for {mesh} name {bone}, which is not a deform bone")
            for pair in pairs:
                if (not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], int) or pair[0] < 0
                        or not isinstance(pair[1], (int, float)) or not 0.0 <= pair[1] <= 1.0):
                    raise bl.Blocked("RIG_SPEC", f"a weight of {bone} on {mesh} is [vertex index, 0 to 1]")
    if bind == "weights" and not spec.get("weights"):
        raise bl.Blocked("RIG_SPEC", "bind weights needs weights")
    return ordered


def unweighted(mesh, deform):
    """How many of the mesh's vertices no deform bone moves."""
    groups = {group.index for group in mesh.vertex_groups if group.name in deform}
    return sum(1 for vertex in mesh.data.vertices
               if not any(g.group in groups and g.weight > 0.0 for g in vertex.groups))


def build_armature(ordered):
    rig = bpy.data.objects.new("rig", bpy.data.armatures.new("rig"))
    bpy.context.scene.collection.objects.link(rig)
    bl.only([rig], rig)
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    for bone in ordered:
        made = edit.new(bone["name"])
        made.head, made.tail = _point(bone["head"], "head"), _point(bone["tail"], "tail")
        made.roll = math.radians(float(bone.get("roll_deg") or 0.0))
        made.use_deform = bool(bone.get("deform", True))
        if bone.get("parent") is not None:
            made.parent = edit[bone["parent"]]
            made.use_connect = bool(bone.get("connect", False))
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def add_constraints(rig, items):
    for item in items:
        made = rig.pose.bones[item["bone"]].constraints.new(item["type"])
        made.target, made.subtarget = rig, item["target"]
        made.influence = float(item.get("influence", 1.0))
        if item["type"] == "IK":
            made.chain_count = int(item.get("chain", 2))


def bind_weights(models, rig, weights):
    by_name = {m.name: m for m in models}
    for name, groups in weights.items():
        mesh = by_name.get(name)
        if mesh is None:
            raise bl.Blocked("RIG_WEIGHTS_MESH", f"weights name {name}, which is not a mesh in the file")
        count = len(mesh.data.vertices)
        for bone, pairs in groups.items():
            group = mesh.vertex_groups.get(bone) or mesh.vertex_groups.new(name=bone)
            for index, weight in pairs:
                if index >= count:
                    raise bl.Blocked("RIG_WEIGHTS_INDEX", f"{name} has {count} vertices; a weight names vertex {index}")
                group.add([index], float(weight), "REPLACE")
    for mesh in models:
        modifier = mesh.modifiers.new("rig", "ARMATURE")
        modifier.object = rig
        mesh.parent = rig


def work(path, spec_path):
    started = time.time()
    with open(spec_path, encoding="utf-8") as handle:
        spec = json.load(handle)
    ordered = check_spec(spec)
    objects = bl.load(path)
    models = bl.meshes(objects)
    if not models:
        raise bl.Blocked("RIG_NO_MESH", "the file holds no mesh to rig")
    if any(obj.type == "ARMATURE" for obj in objects):
        raise bl.Blocked("RIG_ALREADY_RIGGED", "the file already holds an armature; send the mesh alone")
    rig = build_armature(ordered)
    add_constraints(rig, spec.get("constraints") or [])
    how = spec.get("bind", "auto")
    deform = {bone.name for bone in rig.data.bones if bone.use_deform}
    missing = {}
    if how in BINDS:
        for mesh in models:
            mesh.vertex_groups.clear()
        bl.only([*models, rig], rig)
        bpy.ops.object.parent_set(type=BINDS[how])
    elif how == "weights":
        bind_weights(models, rig, spec["weights"])
    if how != "none":
        missing = {m.name: unweighted(m, deform) for m in models}
        worst = max(missing[m.name] / max(len(m.data.vertices), 1) for m in models)
        if worst > UNWEIGHTED_MAX:
            raise bl.Blocked("RIG_UNWEIGHTED", f"{worst:.1%} of a mesh's vertices follow no bone after the {how} bind")
    name = os.path.splitext(os.path.basename(path))[0]
    bl.save(OUT, name)
    return {"name": name, "template": "spec", "bind": how, "bones": len(rig.data.bones), "deform_bones": len(deform),
            "constraints": len(spec.get("constraints") or []), "rig": rig.name,
            "meshes": {m.name: len(m.data.vertices) for m in models}, "unweighted_vertices": missing,
            "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    MODEL, SPEC_PATH, OUT = sys.argv[sys.argv.index("--") + 1:][:3]
    bl.main(lambda: work(MODEL, SPEC_PATH), OUT, SCHEMA)
