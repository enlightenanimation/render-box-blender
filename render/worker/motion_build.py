"""``motion.retarget`` inside Blender: a source's motion (BVH, FBX, glTF, or library strips) on a figure, cleaned up.

Run by ``tool_run.py motion_retarget``, never by hand::

    blender -b --factory-startup -noaudio --python-exit-code 3 --python motion_build.py -- <spec.json>

The spec (written by the verb) names the figure ``.blend`` (a ``human.build`` figure, or any file with one armature),
the source (``source``: a ``.bvh``, ``.fbx`` or ``.glb``; or ``strips``: a ``render.motion_strips.v1`` file and the
image's motion library), the options file's contents (``render.motion_retarget.v1``: ``bone_map``, ``cleanup``), the
animation to take from a many-animation source, the frame rate, the output name and the out folder.

The arithmetic is ``motion_core.py`` (numpy, beside this file): the source is read as world rotations (BVH and glTF in
numpy, FBX through Blender's importer, sampled every frame), retargeted onto the armature's rest by bone direction,
cleaned up pass by pass, and each bone's pose basis is keyed every frame into one action named after the output.

Writes ``<out>/<name>.blend`` (the figure with the action on its armature, the scene's frame range and rate set),
``<out>/<name>.glb`` (the figure with modifiers applied, skinned, with that one animation), ``<out>/<name>.curves.jsonl``
(the same keys as ``previs.render``'s body layer: each bone's pose quaternion and the root's location), ``<out>/motion.json``
(``render.motion.v1`` for ``measure.motion``: each bone's head every frame, the balls as feet, limited bones' Euler
curves with their limits) and ``<out>/report.json`` (``render.motion_facts.v1``: the bone map, the scale, how
faithfully each limb carried over, and every cleanup pass's jerk, skate and penetration before and after).

This file imports ``bpy``, so it is GPL-3.0-or-later and is exported to render-box-blender (``blender_repo/FILES``).
"""
from __future__ import annotations

import json
import os
import sys
import time

import bpy  # noqa: E402 - Blender's own module
import numpy as np
from mathutils import Matrix  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion_core as mc  # noqa: E402

FACTS_SCHEMA = "render.motion_facts.v1"
OPTIONS_SCHEMA = "render.motion_retarget.v1"


def stop(code: str, reason: str) -> None:
    print(f"{code}: {reason}", flush=True)
    sys.exit(3)


def armature_in(objects) -> bpy.types.Object:
    rigs = [o for o in objects if o.type == "ARMATURE"]
    if not rigs:
        stop("NO_ARMATURE", "the file holds no armature")
    # A figure's armature carries meshes; prefer the one with the most deforming bones.
    return max(rigs, key=lambda o: (sum(1 for c in o.children if c.type == "MESH"), len(o.data.bones), o.name))


def skeleton(rig: bpy.types.Object) -> mc.Skeleton:
    bones = list(rig.data.bones)
    index = {b.name: k for k, b in enumerate(bones)}
    rest = np.array([np.array(rig.matrix_world @ b.matrix_local) for b in bones])
    tails = np.array([np.array(rig.matrix_world @ b.tail_local) for b in bones])
    parents = [index[b.parent.name] if b.parent else -1 for b in bones]
    return mc.Skeleton(names=[b.name for b in bones], parents=parents, rest=rest, tails=tails)


def soles_of(rig: bpy.types.Object, skel: mc.Skeleton) -> dict:
    """What each foot stands on: the shoe, sock and skin the picture shows below the ankle, at rest, with its bone weights. A
    heel can hang more on the calf than on the foot, so a vertex counts from a tenth of its weight on the foot."""
    graph = bpy.context.evaluated_depsgraph_get()
    under = {}
    for side in ("l", "r"):
        if f"foot_{side}" in skel.names and f"thigh_{side}" in skel.names and f"calf_{side}" in skel.names:
            queue, mine = [skel.index(f"foot_{side}")], []
            while queue:
                mine.append(queue.pop())
                queue += skel.children(mine[-1])
            under[side] = mine
    found = {side: [] for side in under}
    ankle = {side: float(skel.rest[skel.index(f"foot_{side}")][2, 3]) for side in under}
    for obj in rig.children_recursive:
        if obj.type != "MESH" or obj.hide_render or not any(m.type == "ARMATURE" for m in obj.modifiers):
            continue
        groups = {g.index: skel.names.index(g.name) for g in obj.vertex_groups if g.name in skel.names}
        shaped = obj.evaluated_get(graph)
        mesh = shaped.to_mesh()
        for v in mesh.vertices:
            row = {groups[g.group]: g.weight for g in v.groups if g.group in groups and g.weight > 0}
            total = sum(row.values())
            for side, mine in under.items():
                if total > 0 and sum(row.get(b, 0.0) for b in mine) > 0.1 * total:
                    at = shaped.matrix_world @ v.co
                    if at.z < ankle[side]:
                        found[side].append((tuple(at), row))
        shaped.to_mesh_clear()
    out = {}
    for side, rows in found.items():
        bones = sorted({b for _p, row in rows for b in row})
        sole = mc.sole_from(np.array([p for p, _row in rows]).reshape(-1, 3),
                            np.array([[row.get(b, 0.0) for b in bones] for _p, row in rows]).reshape(len(rows), len(bones)), bones)
        if sole is not None:
            out[side] = sole
    return out if len(out) == 2 else {}


def fbx_motion(path: str, animation: str | None, fps: float | None) -> mc.Motion:
    """An FBX file's armature, sampled every frame of its action (``animation`` names one when it has several)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False)
    except RuntimeError as error:
        stop("SOURCE_UNREADABLE", f"Blender could not import the FBX: {str(error)[:300]}")
    rig = armature_in(bpy.context.scene.objects)
    actions = list(bpy.data.actions)
    if not actions:
        stop("SOURCE_HAS_NO_MOTION", "the FBX has no animation")
    if animation is not None:
        named = [a for a in actions if a.name == animation or a.name.split("|")[-1] == animation]
        if not named:
            stop("ANIMATION_NOT_FOUND", f"the FBX has no animation {animation} (it has "
                                        f"{', '.join(a.name for a in actions[:20])})")
        action = named[0]
    else:
        action = actions[0]
    rig.animation_data_create()
    rig.animation_data.action = action
    scene = bpy.context.scene
    rate = fps or (scene.render.fps / scene.render.fps_base)
    start, end = (int(round(v)) for v in action.frame_range)
    count = end - start + 1
    if count > mc.MOST_FRAMES:
        stop("SOURCE_TOO_LONG", f"the animation is longer than {mc.MOST_FRAMES} frames")
    skel = skeleton(rig)
    world = np.empty((count, len(skel.names), 4, 4))
    for i in range(count):
        scene.frame_set(start + i)
        for k, name in enumerate(skel.names):
            world[i, k] = np.array(rig.matrix_world @ rig.pose.bones[name].matrix)
    return mc.from_world(skel.names, skel.parents, rate, skel.rest, world, skel.tails)


def read_source(spec: dict) -> tuple[mc.Motion, str]:
    """The source motion and the naming its bones follow (``game_engine`` for library strips)."""
    if spec.get("strips"):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import motion_library as ml  # noqa: PLC0415

        try:
            with open(spec["strips"], encoding="utf-8") as handle:
                doc = json.load(handle)
            return ml.assemble(ml.Library(spec["library"]), doc), "game_engine"
        except (OSError, ValueError) as error:
            stop("STRIPS_INVALID", str(error))
    path = spec["source"]
    kind = os.path.splitext(path)[1].lower()
    try:
        if kind == ".bvh":
            with open(path, encoding="ascii", errors="replace") as handle:
                m = mc.bvh_motion(handle.read())
            return (mc.resample(m, spec["fps"]) if spec.get("fps") else m), "auto"
        if kind == ".glb":
            with open(path, "rb") as handle:
                data = handle.read()
            return mc.glb_motion(data, spec.get("animation") or 0, spec.get("fps") or 30.0), "auto"
    except mc.MotionError as error:
        stop("SOURCE_UNREADABLE", str(error))
    if kind == ".fbx":
        m = fbx_motion(path, spec.get("animation"), spec.get("fps"))
        return (mc.resample(m, spec["fps"]) if spec.get("fps") else m), "auto"
    stop("SOURCE_KIND", "a source is a .bvh, .fbx or .glb file")


def key(rig: bpy.types.Object, posed: mc.Posed, name: str) -> None:
    """Every bone's pose basis keyed every frame into one action, the root's location too."""
    rig.animation_data_create()
    action = bpy.data.actions.new(name)
    rig.animation_data.action = action
    root = posed.skel.names[posed.root]
    bones = [rig.pose.bones[n] for n in posed.skel.names]
    for pb in bones:
        pb.rotation_mode = "QUATERNION"
    for f in range(posed.frames):
        for k, pb in enumerate(bones):
            pb.matrix_basis = Matrix(posed.basis[f, k].tolist())
            pb.keyframe_insert("rotation_quaternion", frame=f + 1, group=pb.name)
            if pb.name == root or posed.skel.parents[k] < 0:
                pb.keyframe_insert("location", frame=f + 1, group=pb.name)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, posed.frames
    scene.render.fps, scene.render.fps_base = int(round(posed.fps)), round(posed.fps) / posed.fps


def export_glb(rig: bpy.types.Object, path: str) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for child in rig.children_recursive:
        if child.type == "MESH" and not child.hide_render:
            child.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(path), export_format="GLB", use_selection=True,
                              export_skins=True, export_animations=True, export_animation_mode="ACTIVE_ACTIONS",
                              export_apply=True, export_morph=False, export_yup=True)


def main() -> None:
    started = time.monotonic()
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 1:
        stop("BAD_ARGS", "motion_build.py -- <spec.json>")
    with open(args[0], encoding="utf-8") as handle:
        spec = json.load(handle)
    options = spec.get("options") or {}
    if options.get("schema", OPTIONS_SCHEMA) != OPTIONS_SCHEMA or set(options) - {"schema", "bone_map", "cleanup"}:
        stop("OPTIONS_INVALID", f"the options file is {OPTIONS_SCHEMA}: {{bone_map?, cleanup?}}")
    try:
        cleanup_opts = mc.check_cleanup(options.get("cleanup", {}))
    except mc.MotionError as error:
        stop("OPTIONS_INVALID", str(error))
    src, naming = read_source(spec)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(spec["figure"]))
    rig = armature_in(bpy.context.scene.objects)
    if rig.animation_data and rig.animation_data.action:
        rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    skel = skeleton(rig)
    wanted = options.get("bone_map", naming)
    try:
        bone_map = mc.resolve_map(skel.names, src.names, wanted)
        posed = mc.retarget(src, skel, bone_map)
        posed.soles = soles_of(rig, skel)
        fidelity = mc.effector_error(src, posed)
        cleaned = mc.cleanup(posed, cleanup_opts)
    except mc.MotionError as error:
        stop("RETARGET_FAILED", str(error))
    name, out = spec["name"], spec["out"]
    os.makedirs(out, exist_ok=True)
    key(rig, posed, name)
    blend = os.path.join(out, f"{name}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend), compress=True, copy=True)
    export_glb(rig, os.path.join(out, f"{name}.glb"))
    limits = mc.check_limits(skel.names, cleanup_opts["limits"])
    with open(os.path.join(out, f"{name}.curves.jsonl"), "w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(row, separators=(",", ":")) + "\n" for row in mc.curve_rows(posed))
    with open(os.path.join(out, "motion.json"), "w", encoding="utf-8") as handle:
        json.dump(mc.motion_doc(posed, limits), handle)
    facts = {"schema": FACTS_SCHEMA, "name": name, "figure": os.path.basename(spec["figure"]),
             "source": os.path.basename(spec.get("source") or spec.get("strips") or ""),
             "source_kind": "strips" if spec.get("strips") else os.path.splitext(spec["source"])[1].lower()[1:],
             "frames": posed.frames, "fps": posed.fps, "seconds": round(posed.frames / posed.fps, 3),
             "armature": rig.name, "root_bone": skel.names[posed.root], "bone_map": posed.mapped,
             "unmapped_bones": len(skel.names) - len(posed.mapped), "scale": round(posed.scale, 6),
             "fidelity": fidelity, "cleanup": cleaned, "final": mc.motion_scores(posed),
             "soles": mc.sole_facts({s: mc.sole_world(posed, s) for s in posed.soles}, posed.fps) if posed.soles else None,
             "outputs": [f"{name}.blend", f"{name}.glb", f"{name}.curves.jsonl", "motion.json", "report.json"],
             "blender": bpy.app.version_string, "total_s": round(time.monotonic() - started, 2)}
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as handle:
        json.dump(facts, handle, indent=1, sort_keys=True)
    print(f"motion.retarget: {name} {posed.frames} frames at {posed.fps:g} fps onto {rig.name}, "
          f"{len(posed.mapped)} bones mapped, {facts['total_s']} s", flush=True)


if __name__ == "__main__":
    main()
