# SPDX-License-Identifier: GPL-3.0-or-later
"""A ``human.build`` figure in the pose the rough set drew: ``worker/set_pose.py``'s joints put on the figure's bones.

Used by ``previs_build.py`` inside Blender for tier ``built``. The rough person and this one differ in build, so the
joints are not copied: the feet and the palms go to the same places in the world, and the figure's own arm and leg
lengths decide where its elbows and knees come, bent to the same side. The trunk, the head and both hands take the
rough person's directions (where the face looks, where the palm looks, where the fingers point). The eyes and the mouth
move on the figure's 52 ARKit shape keys.

Every bone's rotation is worked out here from the rest pose, parent before child, and written once: Blender evaluates
the figure one time a pose, not once a bone.

This file imports ``bpy``, so it is GPL-3.0-or-later and is exported to render-box-blender (``blender_repo/FILES``).
"""
from __future__ import annotations

import math

import previs
from mathutils import Matrix, Vector

#: human.build's game_engine rig.
SPINE = ("spine_01", "spine_02", "spine_03")
FINGERS = ("index", "middle", "ring", "pinky")
#: How far each finger joint bends for what a hand does, radians: knuckle, middle, last; the first finger's own when it differs.
CURL = {"rest": (0.30, 0.42, 0.25), "open": (0.06, 0.10, 0.05), "hold": (0.62, 0.78, 0.45), "fist": (1.35, 1.65, 1.0),
        "point": (1.30, 1.60, 1.0)}
THUMB = {"rest": 0.12, "open": -0.10, "hold": 0.42, "fist": 0.70, "point": 0.60}
NEEDED = ("pelvis", *SPINE, "neck_01", "head", "upperarm_l", "lowerarm_l", "hand_l", "thigh_l", "calf_l", "foot_l")


def frame(main, second) -> Matrix:
    """The turn whose first axis is ``main`` and whose second lies towards ``second``."""
    x = Vector(main).normalized()
    y = Vector(second) - x * Vector(second).dot(x)
    if y.length < 1e-6:
        y = x.orthogonal()
    y.normalize()
    z = x.cross(y)
    return Matrix((x, y, z)).transposed()


def between(rest_main, rest_second, main, second) -> Matrix:
    """The turn that takes two directions of the rest pose to two in the world."""
    return frame(main, second) @ frame(rest_main, rest_second).transposed()


def bend(a: Vector, target: Vector, l1: float, l2: float, pole: Vector) -> tuple[Vector, Vector]:
    """The middle and the end of a two-bone limb from ``a`` towards ``target``, bent towards ``pole``."""
    way = target - a
    n = min(max(way.length, abs(l1 - l2) + 0.01), (l1 + l2) * 0.998)
    way = way.normalized() if way.length > 1e-6 else Vector((0, 0, -1))
    x = (l1 * l1 - l2 * l2 + n * n) / (2 * n)
    side = pole - way * pole.dot(way)
    side = side.normalized() if side.length > 1e-6 else way.orthogonal().normalized()
    return a + way * x + side * math.sqrt(max(0.0, l1 * l1 - x * x)), a + way * n


class Rig:
    """The bones' rest places and the pose being worked out, all in the armature's own space."""

    def __init__(self, armature) -> None:
        self.arm = armature
        bones = armature.data.bones
        self.missing = [n for n in NEEDED if n not in bones]
        self.rest = {b.name: b.matrix_local.copy() for b in bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in bones}
        self.order = [b.name for b in bones]        # Blender lists a parent before its children
        self.turn: dict[str, Matrix] = {}           # each bone's turn from its rest, in armature space
        self.at: dict[str, Vector] = {}

    def place(self, name: str) -> Vector:
        return self.rest[name].translation

    def settle(self, name: str) -> None:
        """Where a bone's head is, once its parents have turned."""
        up = self.parent[name]
        if name in self.at:
            return
        if up is None:
            self.at[name] = self.place(name).copy()
            self.turn.setdefault(name, Matrix.Identity(3))
            return
        self.settle(up)
        self.at[name] = self.at[up] + self.turn[up] @ (self.place(name) - self.place(up))
        self.turn.setdefault(name, self.turn[up].copy())

    def set(self, name: str, turn: Matrix) -> None:
        if name in self.rest:
            self.turn[name] = turn

    def write(self, f: int) -> None:
        for name in self.order:
            self.settle(name)
            bone, up = self.arm.pose.bones[name], self.parent[name]
            whole = (self.turn[name] @ self.rest[name].to_3x3()).to_4x4()
            whole.translation = self.at[name]
            if up is None:
                basis = self.rest[name].inverted() @ whole
            else:
                over = (self.turn[up] @ self.rest[up].to_3x3()).to_4x4()
                over.translation = self.at[up]
                basis = (over @ self.rest[up].inverted() @ self.rest[name]).inverted() @ whole
            bone.rotation_mode = "QUATERNION"
            bone.location, bone.rotation_quaternion = basis.translation, basis.to_quaternion()
            bone.keyframe_insert("location", frame=f)
            bone.keyframe_insert("rotation_quaternion", frame=f)


FRONT, LEFT, UP = Vector((0, -1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))     # how a human.build figure rests


def pose(figure, person, f: int) -> dict:
    """``person`` (``set_pose.Person``) put on ``figure`` (``previs_build.Figure``) at frame ``f``. The figure's root
    stands on the world's origin while its bones take world places. Returns how far each palm and foot stayed off."""
    rig = Rig(figure.armature)
    if rig.missing:
        raise ValueError(f"the figure's rig has no bone {rig.missing[0]}: build it with human.build's rig game_engine")
    inverse = figure.armature.matrix_world.inverted()
    size = inverse.to_scale()[0]
    turn_in = inverse.to_3x3().normalized()

    def pt(p) -> Vector:
        return inverse @ Vector(p)

    def way(v) -> Vector:
        return turn_in @ Vector(v)

    s, joints = person.s, person.joints
    standing = person.posture in ("stand", "walk", "lean")
    rest_hip = rig.place("pelvis").z / size
    lift = rest_hip - 0.925 * s - 0.012 if standing else 0.0
    hips = pt([person.hips[0], person.hips[1], person.hips[2] + lift])
    bf, bl, bu = way(person.bf), way(person.bl), way(person.bu)
    ground = between(LEFT, FRONT, way(person.l), way(person.f))
    trunk = between(LEFT, FRONT, bl, bf)
    share = lambda k: ground.to_quaternion().slerp(trunk.to_quaternion(), k).to_matrix()  # noqa: E731
    root = rig.order[0]
    if root != "pelvis":
        rig.at[root], rig.turn[root] = rig.place(root).copy(), Matrix.Identity(3)
    rig.set("pelvis", share(0.30))
    rig.at["pelvis"] = hips
    for name, k in zip(SPINE, (0.55, 0.80, 1.0)):
        rig.set(name, share(k))
    head = between(FRONT, UP, way(person.hf), way(person.hu))
    rig.set("neck_01", trunk.to_quaternion().slerp(head.to_quaternion(), 0.45).to_matrix())
    rig.set("head", head)
    off = {}
    for k, side in ((1, "l"), (-1, "r")):
        # the leg: the foot stands where the rough one does, on this figure's own sole
        for name in (f"thigh_{side}", f"calf_{side}", f"foot_{side}"):
            rig.at.pop(name, None)
        rig.settle(f"thigh_{side}")
        a = rig.at[f"thigh_{side}"]
        ankle = joints[f"ankle_{side}"]
        up = rig.place(f"foot_{side}").z / size - 0.08 * s
        target = pt([ankle[0], ankle[1], ankle[2] + up])
        l1 = (rig.place(f"calf_{side}") - rig.place(f"thigh_{side}")).length
        l2 = (rig.place(f"foot_{side}") - rig.place(f"calf_{side}")).length
        pole = pt(joints[f"knee_{side}"]) - a
        pole = pole if (pole - (target - a) * (pole.dot(target - a) / max(1e-9, (target - a).length_squared))).length > 0.03 * size else way(person.f)
        knee, end = bend(a, target, l1, l2, pole)
        fore = way(person.f)
        # the kneecap looks ahead on a straight leg and up on a folded one
        cap = fore + UP * (1.0 if person.posture in ("sit", "crouch") else 0.0)
        rig.set(f"thigh_{side}", between(rig.place(f"calf_{side}") - rig.place(f"thigh_{side}"), FRONT, knee - a, cap))
        rig.set(f"calf_{side}", between(rig.place(f"foot_{side}") - rig.place(f"calf_{side}"), FRONT, end - knee, cap - UP * 0.8 if person.posture in ("sit", "crouch") else cap))
        heel_up = ankle[2] - (person.foot[2] + 0.10 * s) if person.posture != "sit" else 0.0
        toes = way(person.f) + way(person.l) * 0.13 * k + (way((0, 0, -1)) * min(1.0, heel_up / 0.10) if heel_up > 0.02 else Vector((0, 0, 0)))
        rig.set(f"foot_{side}", between(FRONT, UP, toes, UP))
        off[f"foot_{side}"] = round((end - target).length / size, 4)
        # the arm: the palm goes to the rough palm's place
        hand = person.hands[side]
        d, n = way(hand["fingers"]), way(hand["normal"])
        knuckle, wrist0 = rig.place(f"middle_01_{side}"), rig.place(f"hand_{side}")
        length = (knuckle - wrist0).length
        thumb0 = rig.place(f"index_01_{side}") - rig.place(f"pinky_01_{side}")
        n0 = (knuckle - wrist0).cross(thumb0) * k
        palm = pt(hand["palm"])
        wrist = palm - d.normalized() * length * 0.55 - n.normalized() * 0.012 * size
        rig.settle(f"upperarm_{side}")
        a = rig.at[f"upperarm_{side}"]
        far = (wrist - a).length
        l1 = (rig.place(f"lowerarm_{side}") - rig.place(f"upperarm_{side}")).length
        l2 = (wrist0 - rig.place(f"lowerarm_{side}")).length
        collar = f"clavicle_{side}"
        if collar in rig.rest and (far > (l1 + l2) * 0.95 or (wrist - a).normalized().dot(bu) > 0.35):   # the shoulder goes with a far or a high hand
            rest_way = rig.place(f"upperarm_{side}") - rig.place(collar)
            now = trunk @ rest_way
            rig.at.pop(f"upperarm_{side}")
            rig.set(collar, between(now, bu, now + (wrist - a).normalized() * now.length * 0.35, bu) @ trunk)
            rig.settle(f"upperarm_{side}")
            a = rig.at[f"upperarm_{side}"]
        pole = pt(joints[f"elbow_{side}"]) - pt(joints[f"shoulder_{side}"])
        straight = (wrist - a).normalized()
        if (pole - straight * pole.dot(straight)).length < 0.02 * size:
            pole = -UP * 1.0 + bl * 0.45 * k - bf * 0.35
        elbow, end = bend(a, wrist, l1, l2, pole)
        crease = end - a        # the inside of the elbow looks to where the forearm folds
        rest_upper = rig.place(f"lowerarm_{side}") - rig.place(f"upperarm_{side}")
        rest_lower = wrist0 - rig.place(f"lowerarm_{side}")
        rig.set(f"upperarm_{side}", between(rest_upper, FRONT, elbow - a, crease))
        plain = between(rest_lower, FRONT, end - elbow, a - elbow)
        whole = between(knuckle - wrist0, n0, d, n)
        # the forearm carries most of the hand's turn about its own length, as two bones do
        axis = (end - elbow).normalized()
        twist = _turn_about(whole @ plain.transposed(), axis)
        rig.set(f"lowerarm_{side}", Matrix.Rotation(twist * 0.62, 3, axis) @ plain)
        rig.set(f"hand_{side}", whole)
        off[f"hand_{side}"] = round((end - wrist).length / size, 4)
        hinge = d.cross(n).normalized()
        do = hand["do"]
        item = person.row.get("left" if side == "l" else "right", {}).get("item")
        solid = _solid(person, item, pt) if do == "hold" and item in person.held else None
        goal = _aimed(person, side) if do == "point" else None
        for finger in FINGERS:
            total = 0.0
            if do == "point" and finger == "index" and goal is not None:
                off[f"point_{side}"] = _aim(rig, side, whole, pt(goal), size)
                continue
            if solid is not None:       # the finger closes until it meets the thing
                angles = _closing(rig, finger, side, whole, hinge, size, solid)
                for joint, angle in enumerate(angles, start=1):
                    rig.set(f"{finger}_{joint:02d}_{side}", Matrix.Rotation(angle, 3, hinge) @ whole)
                continue
            for joint, angle in enumerate(CURL["open" if do == "point" and finger == "index" else do], start=1):
                total += angle * (1.0 if finger != "pinky" else 1.08)
                rig.set(f"{finger}_{joint:02d}_{side}", Matrix.Rotation(total, 3, hinge) @ whole)
        if solid is not None:           # the thumb goes round to the thing's other side
            round_it = _thumb(rig, side, whole, d, n, hinge, size, solid)
            for joint in (1, 2, 3):
                rig.set(f"thumb_{joint:02d}_{side}", round_it @ whole)
            continue
        close = THUMB[do]
        for joint in (1, 2, 3):
            rig.set(f"thumb_{joint:02d}_{side}", Matrix.Rotation(close * (0.5 + 0.45 * joint), 3, (d * 0.75 + n * 0.25 * k).normalized() * -k) @ whole)
    rig.write(f)
    face(figure, person, f)
    return off


def _aimed(person, side: str):
    """The point a hand points at; None for one that points nowhere in particular."""
    to = person.row.get("left" if side == "l" else "right", {}).get("to")
    if to is None or isinstance(to, str) and to != "camera" and to in previs.HAND_PLACES:
        return None
    return person._place(to, person.joints[f"wrist_{side}"])


def _aim(rig, side: str, whole: Matrix, goal: Vector, size: float) -> float:
    """The first finger straight from its own knuckle to ``goal``, at most 35 degrees off the hand: how far past the goal
    its line goes, in metres. A finger only parallel to the hand passes a near thing by its own distance from the palm."""
    names = [f"index_{joint:02d}_{side}" for joint in (1, 2, 3)]
    rig.settle(f"hand_{side}")
    root = rig.at[f"hand_{side}"] + whole @ (rig.place(names[0]) - rig.place(f"hand_{side}"))
    ahead = (whole @ (rig.place(names[1]) - rig.place(names[0]))).normalized()
    straight = (whole @ (rig.place(f"middle_01_{side}") - rig.place(f"hand_{side}"))).normalized()
    want = (goal - root).normalized()
    if (far := straight.angle(want)) > math.radians(35):
        want = Matrix.Rotation(math.radians(35), 3, straight.cross(want)) @ straight if far < math.pi - 0.01 else straight
    for joint, name in enumerate(names):
        if joint < 2:
            ahead = (whole @ (rig.place(names[joint + 1]) - rig.place(name))).normalized()
        rig.set(name, ahead.rotation_difference(want).to_matrix() @ whole)
    along = max(0.0, (goal - root).dot(want))
    return round((goal - root - want * along).length / size, 4)


def _solid(person, item: str, pt):
    """How far a point of the armature's space is from a held thing's surface, in the armature's units."""
    piece, (centre, axes) = person.pieces[item], person.held[item]
    zero, unit = pt((0, 0, 0)), []
    for axis, wide in zip(axes, piece["size"]):
        way = pt(axis) - zero
        unit.append((way.normalized(), way.length * wide / 2))
    middle, round_ = pt(centre), piece["kind"] in ("cylinder", "sphere")

    def far(p) -> float:
        x, y, z = ((p - middle).dot(way) for way, _ in unit)
        (_, a), (_, b), (_, c) = unit
        if round_:
            side = (math.hypot(x / a, y / b) - 1) * min(a, b)
        else:
            side = max(abs(x) - a, abs(y) - b)
        return max(side, abs(z) - c)
    return far


def _closing(rig, finger: str, side: str, whole: Matrix, hinge: Vector, size: float, solid) -> list[float]:
    """Each joint's turn when a finger closes from open as far as the thing lets it, joint by joint."""
    names = [f"{finger}_{j:02d}_{side}" for j in (1, 2, 3)]
    hand = f"hand_{side}"
    rig.settle(hand)
    at = rig.at[hand] + whole @ (rig.place(names[0]) - rig.place(hand))
    ways = [rig.place(names[1]) - rig.place(names[0]), rig.place(names[2]) - rig.place(names[1])]
    ways.append(ways[1] * 0.85)
    flesh, total, turns = 0.008 * size, 0.0, []
    for way, most in zip(ways, (1.35, 1.55, 0.95)):
        best = total - 0.12 if not turns else total
        for step in range(28):
            angle = total + most * step / 27
            reach = Matrix.Rotation(angle, 3, hinge) @ whole @ way
            if min(solid(at + reach * k) for k in (0.5, 1.0)) < flesh:
                break
            best = angle
        turns.append(best)
        at, total = at + Matrix.Rotation(best, 3, hinge) @ whole @ way, best
    return turns


def _thumb(rig, side: str, whole: Matrix, d: Vector, n: Vector, hinge: Vector, size: float, solid) -> Matrix:
    """The turn that lays the thumb on a held thing: touching it, not in it, as far round from the palm as it reaches."""
    hand, names = f"hand_{side}", [f"thumb_{j:02d}_{side}" for j in (1, 2, 3)]
    base = rig.at[hand] + whole @ (rig.place(names[0]) - rig.place(hand))
    bones = [rig.place(names[1]) - rig.place(names[0]), rig.place(names[2]) - rig.place(names[1])]
    bones.append(bones[1] * 0.85)
    flesh, best, least = 0.010 * size, Matrix.Identity(3), None
    for a in range(-7, 8):
        for b in range(-4, 5):
            for c in range(-4, 5):
                turn = Matrix.Rotation(a * 0.2, 3, d) @ Matrix.Rotation(b * 0.2, 3, n) @ Matrix.Rotation(c * 0.2, 3, hinge)
                at, inside, far = base, 0.0, 0.0
                for bone in bones:
                    step = turn @ whole @ bone
                    for k in (0.5, 1.0):
                        far = solid(at + step * k)
                        inside += max(0.0, flesh - far)
                    at = at + step
                cost = 4 * inside + abs(far - flesh) - 0.25 * (at - base).dot(n) + 0.004 * size * (a * a + b * b + c * c) * 0.04
                if least is None or cost < least:
                    best, least = turn, cost
    return best


def _turn_about(turn: Matrix, axis: Vector) -> float:
    q = turn.to_quaternion()
    angle = 2 * math.atan2(Vector((q.x, q.y, q.z)).dot(axis), q.w)
    return (angle + math.pi) % (2 * math.pi) - math.pi


#: What a mouth word is on the ARKit keys.
MOUTH = {"closed": {}, "open": {"jawOpen": 0.34, "mouthLowerDownLeft": 0.25, "mouthLowerDownRight": 0.25, "mouthUpperUpLeft": 0.12, "mouthUpperUpRight": 0.12},
         "smile": {"mouthSmileLeft": 0.62, "mouthSmileRight": 0.62, "cheekSquintLeft": 0.35, "cheekSquintRight": 0.35,
                   "eyeSquintLeft": 0.22, "eyeSquintRight": 0.22, "mouthDimpleLeft": 0.15, "mouthDimpleRight": 0.15}}


def face(figure, person, f: int) -> None:
    """The eyes the rest of the way to what they look at, and the mouth's word, keyed at ``f``."""
    left, up, ahead = (Vector(v) for v in (person.hl, person.hu, person.hf))
    look = Vector(person.eyes)
    yaw = math.atan2(look.dot(left), max(1e-6, look.dot(ahead)))
    pitch = math.asin(max(-1.0, min(1.0, look.dot(up))))
    wide = lambda v, most: max(0.0, min(1.0, v / most))  # noqa: E731
    mouth = person.row.get("mouth", "closed")
    want = dict(MOUTH[mouth]) if isinstance(mouth, str) else {k: v * mouth / 0.7 for k, v in MOUTH["open"].items()}
    want.update({"eyeLookOutLeft": wide(yaw, 0.6), "eyeLookInRight": wide(yaw, 0.6), "eyeLookInLeft": wide(-yaw, 0.6),
                 "eyeLookOutRight": wide(-yaw, 0.6), "eyeLookUpLeft": wide(pitch, 0.45), "eyeLookUpRight": wide(pitch, 0.45),
                 "eyeLookDownLeft": wide(-pitch, 0.45), "eyeLookDownRight": wide(-pitch, 0.45)})
    names = {n for word in MOUTH.values() for n in word} | set(want)
    for mesh in figure.meshes:
        keys = mesh.data.shape_keys
        for name in names if keys else ():
            block = keys.key_blocks.get(name)
            if block is not None:
                block.value = want.get(name, 0.0)
                block.keyframe_insert("value", frame=f)
