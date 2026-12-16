# SPDX-License-Identifier: GPL-3.0-or-later
# rig.auto: a control rig for a model from one of Rigify's template metarigs (Rigify ships inside Blender), fitted
# to the model's height, generated, and bound with automatic weights. Runs inside Blender (render-box-blender).
#   blender -b --factory-startup --python blender_rig.py -- <model> <template> <bind> <out folder>
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import addon_utils  # noqa: E402
import bpy  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.rig_facts.v1"
TEMPLATES = {"human": "rigify.metarigs.human", "basic_human": "rigify.metarigs.Basic.basic_human",
             "basic_quadruped": "rigify.metarigs.Basic.basic_quadruped"}
BINDS = {"auto": "ARMATURE_AUTO", "envelope": "ARMATURE_ENVELOPE"}
#: The share of a mesh's vertices that may end with no deform weight before the call is refused.
UNWEIGHTED_MAX = 0.01


def metarig(template):
    """Rigify's template metarig as a new armature object, the way its own Add menu makes one."""
    module = importlib.import_module(TEMPLATES[template])
    obj = bpy.data.objects.new("metarig", bpy.data.armatures.new("metarig"))
    bpy.context.scene.collection.objects.link(obj)
    bl.only([obj], obj)
    bpy.ops.object.mode_set(mode="EDIT")
    module.create(obj)
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def fit(obj, low, high):
    """Scale the metarig evenly to the model's height, stand it on the model's lowest point and centre it. The
    template's proportions are kept: limbs are not moved to the model's joints."""
    points = [p for bone in obj.data.bones for p in (bone.head_local, bone.tail_local)]
    rig_low = [min(p[i] for p in points) for i in range(3)]
    rig_high = [max(p[i] for p in points) for i in range(3)]
    scale = (high[2] - low[2]) / max(rig_high[2] - rig_low[2], 1e-9)
    obj.scale = (scale, scale, scale)
    obj.location = ((low[0] + high[0]) / 2 - scale * (rig_low[0] + rig_high[0]) / 2,
                    (low[1] + high[1]) / 2 - scale * (rig_low[1] + rig_high[1]) / 2,
                    low[2] - scale * rig_low[2])
    bl.only([obj], obj)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return scale


def unweighted(mesh, deform):
    """How many of the mesh's vertices no deform bone moves."""
    groups = {group.index for group in mesh.vertex_groups if group.name in deform}
    return sum(1 for vertex in mesh.data.vertices
               if not any(g.group in groups and g.weight > 0.0 for g in vertex.groups))


def bind(models, rig, how):
    for mesh in models:
        mesh.vertex_groups.clear()
    bl.only([*models, rig], rig)
    bpy.ops.object.parent_set(type=BINDS[how])
    deform = {bone.name for bone in rig.data.bones if bone.use_deform}
    return {mesh.name: unweighted(mesh, deform) for mesh in models}, len(deform)


def work(path, template, how):
    started = time.time()
    if template not in TEMPLATES:
        raise bl.Blocked("RIG_TEMPLATE", f"template is one of {', '.join(TEMPLATES)}")
    objects = bl.load(path)
    models = bl.meshes(objects)
    if not models:
        raise bl.Blocked("RIG_NO_MESH", "the file holds no mesh to rig")
    if any(obj.type == "ARMATURE" for obj in objects):
        raise bl.Blocked("RIG_ALREADY_RIGGED", "the file already holds an armature; send the mesh alone")
    # default_set puts Rigify in this session's preferences: its register() reads them (factory startup saves nothing).
    if not addon_utils.enable("rigify", default_set=True):
        raise bl.Blocked("NOT_IN_IMAGE", "this Blender does not carry Rigify")
    from rigify import generate
    low, high = bl.bounds(models)
    if high[2] - low[2] <= 1e-6:
        raise bl.Blocked("RIG_NO_HEIGHT", "the model has no height: it must stand along Z")
    meta = metarig(template)
    scale = fit(meta, low, high)
    bl.only([meta], meta)
    generate.generate_rig(bpy.context, meta)
    rig = meta.data.rigify_target_rig
    if rig is None:
        raise bl.Blocked("RIG_GENERATE_FAILED", "Rigify generated no rig from the template")
    used, missing, deform = "none", {}, sum(1 for bone in rig.data.bones if bone.use_deform)
    if how != "none":
        used = how
        missing, deform = bind(models, rig, how)
        if how == "auto" and any(missing.values()):
            used = "envelope"
            missing, deform = bind(models, rig, "envelope")
        worst = max(missing[m.name] / len(m.data.vertices) for m in models)
        if worst > UNWEIGHTED_MAX:
            raise bl.Blocked("RIG_UNWEIGHTED", f"{worst:.1%} of a mesh's vertices follow no bone after the {used} "
                             "bind: the template does not sit inside this model (check its pose, scale and up axis)")
    name = os.path.splitext(os.path.basename(path))[0]
    bl.save(OUT, name)
    return {"name": name, "template": template, "bind": used, "bind_asked": how, "fit_scale": round(scale, 6),
            "height_m": round(high[2] - low[2], 4), "bones": len(rig.data.bones), "deform_bones": deform,
            "rig": rig.name, "metarig": meta.name, "meshes": {m.name: len(m.data.vertices) for m in models},
            "unweighted_vertices": missing, "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    MODEL, TEMPLATE, BIND, OUT = sys.argv[sys.argv.index("--") + 1:][:4]
    bl.main(lambda: work(MODEL, TEMPLATE, BIND), OUT, SCHEMA)
