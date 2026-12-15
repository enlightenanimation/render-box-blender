# SPDX-License-Identifier: GPL-3.0-or-later
# rig.spring: spring bones baked onto a 3D rig. Chains of bones (a tail, hair, ears, a cape's strips, straps) follow
# their animated parent with lag, overshoot and gravity, and every frame's rotation is keyed into the armature's
# action, so the follow-through plays in any renderer and exports in the GLB. Runs inside Blender (render-box-blender).
#   blender -b --factory-startup --python blender_spring_bones.py -- <blend> <chains.json> <first> <last> <out folder>
# The method is the usual spring-bone one (as in VRM's spring bones): each joint's tip is a particle pulled back
# towards where the rigid chain would hold it, carried by its own speed, pulled down by gravity, and held at its bone's
# length from its head; the bone is then turned to point at it.
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.spring_facts.v1"
SPEC = "render.spring_bones.v1"
CHAINS_MAX, BONES_MAX, FRAMES_MAX = 64, 256, 2400
#: The share of the last frames read for ``settled``, and the tip speed (metres a frame) below which a chain is still.
SETTLE_SHARE, SETTLE_SPEED = 0.1, 0.002


def _number(chain, key, default, low, high, where):
    value = chain.get(key, default)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or not low <= value <= high:
        raise bl.Blocked("SPRING_SPEC", f"{where}.{key} is a number from {low:g} to {high:g}")
    return float(value)


def check_spec(spec, rig):
    """The chains, each a list of pose bones from root to tip where every bone's parent is the one before it, and
    their settings. Refuses SPRING_SPEC (a broken rule) or SPRING_BONE (a bone the armature lacks, or no chain)."""
    if not isinstance(spec, dict) or spec.get("schema") != SPEC:
        raise bl.Blocked("SPRING_SPEC", f"the chains file is a {SPEC} object")
    chains = spec.get("chains")
    if not isinstance(chains, list) or not 1 <= len(chains) <= CHAINS_MAX:
        raise bl.Blocked("SPRING_SPEC", f"chains is a list of 1 to {CHAINS_MAX}")
    seen, out = set(), []
    for k, chain in enumerate(chains):
        where = f"chains[{k}]"
        names = chain.get("bones") if isinstance(chain, dict) else None
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
            raise bl.Blocked("SPRING_SPEC", f"{where}.bones is a list of bone names, root first")
        bones = []
        for i, name in enumerate(names):
            pb = rig.pose.bones.get(name)
            if pb is None:
                raise bl.Blocked("SPRING_BONE", f"{where}: the armature has no bone {name!r}")
            if name in seen:
                raise bl.Blocked("SPRING_SPEC", f"{where}: bone {name!r} is in two chains")
            # By name: Blender makes a new Python wrapper on every read, so `pb.parent is bones[-1]` is never true.
            if i and (pb.parent is None or pb.parent.name != names[i - 1]):
                raise bl.Blocked("SPRING_BONE", f"{where}: {name!r} is not the child of {names[i - 1]!r}")
            seen.add(name)
            bones.append(pb)
        out.append({"bones": bones,
                    "stiffness": _number(chain, "stiffness", 0.15, 0.0, 1.0, where),
                    "damping": _number(chain, "damping", 0.1, 0.0, 1.0, where),
                    "gravity": _number(chain, "gravity", 9.81, 0.0, 100.0, where),
                    "drag": _number(chain, "drag", 0.0, 0.0, 1.0, where)})
    if len(seen) > BONES_MAX:
        raise bl.Blocked("SPRING_SPEC", f"the chains hold {len(seen)} bones; at most {BONES_MAX}")
    for chain in out:                       # a chain hangs from a bone the animation moves, never from another chain
        parent = chain["bones"][0].parent
        if parent is not None and parent.name in seen:
            raise bl.Blocked("SPRING_SPEC", f"chain {chain['bones'][0].name!r} hangs from a bone of another chain; "
                                            "write them as one chain")
    return out


def armature_of(objects, wanted):
    rigs = [o for o in objects if o.type == "ARMATURE" and (not wanted or o.name == wanted)]
    if len(rigs) != 1:
        raise bl.Blocked("SPRING_NO_ARMATURE", "the file holds no armature of that name" if wanted or not rigs
                         else "the file holds several armatures: name one in the chains file's armature")
    return rigs[0]


def rest_from_parent(pb):
    """The bone's rest matrix in its parent's space (or the armature's, for a bone with no parent)."""
    bone = pb.bone
    return bone.parent.matrix_local.inverted() @ bone.matrix_local if bone.parent else bone.matrix_local.copy()


def bake(rig, chains, first, last, fps):
    """Steps every chain from ``first`` to ``last``, keying each bone's rotation every frame; returns each chain's
    measures. The chain's parent is read from Blender's evaluated pose; the chain itself is computed here."""
    scene, world = bpy.context.scene, rig.matrix_world
    inverse = world.inverted()
    dt = 1.0 / fps
    muted = 0
    state = []
    for chain in chains:
        for pb in chain["bones"]:
            pb.rotation_mode = "QUATERNION"
            for constraint in pb.constraints:       # a constraint on a spring bone would undo the bake on playback
                if not constraint.mute:
                    constraint.mute, muted = True, muted + 1
        state.append({"tip": [None] * len(chain["bones"]), "before": [None] * len(chain["bones"]),
                      "rel": [rest_from_parent(pb) for pb in chain["bones"]], "lag": [], "speed": []})
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        for chain, st in zip(chains, state):
            root = chain["bones"][0]
            above = root.parent.matrix.copy() if root.parent else Matrix.Identity(4)
            down = Vector((0.0, 0.0, -chain["gravity"] * dt * dt))
            for i, pb in enumerate(chain["bones"]):
                rest = above @ st["rel"][i]                       # this bone unturned, under its turned parent
                head = world @ rest.translation
                rigid = world @ (rest @ Vector((0.0, pb.bone.length, 0.0)))
                length = (rigid - head).length
                p, q = st["tip"][i], st["before"][i]
                if p is None:
                    p = q = rigid.copy()
                speed = (p - q) * (1.0 - chain["damping"]) * (1.0 - chain["drag"])
                moved = p + speed + (rigid - p) * chain["stiffness"] + down
                aim = moved - head
                moved = head + (aim.normalized() * length if aim.length > 1e-9 else (rigid - head))
                st["before"][i], st["tip"][i] = p, moved
                if i == len(chain["bones"]) - 1:
                    st["lag"].append((moved - rigid).length)
                    st["speed"].append((moved - p).length)
                # The turn, in the bone's own rest space: the rest direction onto the direction to the particle.
                rest_dir = (inverse @ rigid) - (inverse @ head)
                new_dir = (inverse @ moved) - (inverse @ head)
                turn = rest_dir.rotation_difference(new_dir)
                basis = rest.to_quaternion().inverted() @ turn @ rest.to_quaternion()
                pb.rotation_quaternion = basis
                pb.keyframe_insert("rotation_quaternion", frame=frame)
                above = rest @ basis.to_matrix().to_4x4()
    measures = []
    tail = max(1, int(round((last - first + 1) * SETTLE_SHARE)))
    for chain, st in zip(chains, state):
        lag = st["lag"]
        measures.append({"root": chain["bones"][0].name, "bones": len(chain["bones"]),
                         "tip_lag_max_m": round(max(lag), 5), "tip_lag_mean_m": round(sum(lag) / len(lag), 5),
                         "tip_lag_last_m": round(lag[-1], 5),
                         "settled": max(st["speed"][-tail:]) < SETTLE_SPEED,
                         "stiffness": chain["stiffness"], "damping": chain["damping"], "gravity": chain["gravity"]})
    return measures, muted


def work(path, spec_path, first, last):
    started = time.time()
    with open(spec_path, encoding="utf-8") as handle:
        spec = json.load(handle)
    objects = bl.load(path)
    rig = armature_of(objects, spec.get("armature") if isinstance(spec, dict) else None)
    chains = check_spec(spec, rig)
    scene = bpy.context.scene
    first = scene.frame_start if first < 0 else first
    last = scene.frame_end if last < 0 else last
    if last < first or last - first + 1 > FRAMES_MAX:
        raise bl.Blocked("SPRING_SPEC", f"frames {first} to {last}: at least one and at most {FRAMES_MAX}")
    fps = scene.render.fps / (scene.render.fps_base or 1.0)
    if rig.animation_data is None:
        rig.animation_data_create()
    measures, muted = bake(rig, chains, first, last, fps)
    scene.frame_start, scene.frame_end = first, last
    name = os.path.splitext(os.path.basename(path))[0]
    bl.save(OUT, name)
    return {"name": name, "rig": rig.name, "frames": last - first + 1, "frame_start": first, "frame_end": last,
            "fps": round(fps, 3), "chains": measures, "bones_keyed": sum(m["bones"] for m in measures),
            "constraints_muted": muted, "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    BLEND, SPEC_PATH, FIRST, LAST, OUT = sys.argv[sys.argv.index("--") + 1:][:5]
    bl.main(lambda: work(BLEND, SPEC_PATH, int(FIRST), int(LAST)), OUT, SCHEMA)
