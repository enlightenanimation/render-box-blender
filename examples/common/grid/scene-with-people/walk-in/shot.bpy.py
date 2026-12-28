"""The shot of a person who walks in, stops, turns and speaks: the face curves keyed, the head turned to the lens, a room, a
window and a camera that settles closer. Run by blender.render on motion.retarget's .blend, with face.json (face.expression's)
and shot.json beside it."""
import json
import math

import bpy
from mathutils import Quaternion, Vector

SHOT, FACE = json.load(open("in/shot.json")), json.load(open("in/face.json"))["skin"]
scene = bpy.context.scene
rig = next(o for o in scene.objects if o.type == "ARMATURE")
POSE, REST = rig.pose.bones, rig.data.bones
SPAN = range(SHOT["start"], SHOT["end"] + 1)
scene.frame_start, scene.frame_end, scene.render.fps = SPAN[0], SPAN[-1], 24


def ease(f, a, b):
    x = min(1.0, max(0.0, (f - a) / max(1, b - a)))
    return x * x * (3 - 2 * x)


# Every mesh that carries a key follows the same curves: the body, the lashes, the brows, the teeth.
for o in scene.objects:
    if o.type == "MESH" and o.data.shape_keys:
        for name, values in FACE.items():
            block = o.data.shape_keys.key_blocks.get(name)
            for i, v in enumerate(values if block else ()):
                if i in (0, len(values) - 1) or v != values[i - 1] or v != values[i + 1]:
                    block.value = v
                    block.keyframe_insert("value", frame=i + 1)


def material(name, colour, roughness):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    shader = m.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value, shader.inputs["Roughness"].default_value = (*colour, 1), roughness
    return m, shader


def box(at, size, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new("edge", "BEVEL")
        b.width, b.segments = bevel, 3
    o.data.materials.append(m)
    return o


# Boards on the floor: a sliding foot shows against their joints.
floor, shader = material("floor", (0.3, 0.2, 0.12), 0.42)
boards, place = (floor.node_tree.nodes.new(n) for n in ("ShaderNodeTexBrick", "ShaderNodeNewGeometry"))
for key, value in {"Scale": 1, "Brick Width": 1.6, "Row Height": 0.14, "Mortar Size": 0.0022, "Bias": 0.0,
                   "Color1": (0.34, 0.22, 0.13, 1), "Color2": (0.25, 0.155, 0.09, 1), "Mortar": (0.05, 0.03, 0.02, 1)}.items():
    boards.inputs[key].default_value = value
floor.node_tree.links.new(place.outputs["Position"], boards.inputs["Vector"])
floor.node_tree.links.new(boards.outputs["Color"], shader.inputs["Base Color"])
bpy.ops.mesh.primitive_plane_add(size=30)
bpy.context.object.data.materials.append(floor)
wall, white, wood, green, clay, art = (material(n, c, r)[0] for n, c, r in (
    ("wall", (0.36, 0.43, 0.40), 0.9), ("white", (0.75, 0.72, 0.66), 0.5), ("wood", (0.33, 0.19, 0.10), 0.5),
    ("green", (0.06, 0.16, 0.05), 0.6), ("clay", (0.55, 0.26, 0.15), 0.8), ("art", (0.72, 0.42, 0.16), 0.8)))
BACK = 1.75
box((0, BACK + 0.1, 1.6), (14, 0.2, 3.2), wall)
box((0, BACK - 0.015, 0.06), (14, 0.03, 0.12), white, 0.005)
for x, w, h, z in ((1.25, 0.62, 0.86, 1.62), (2.05, 0.5, 0.5, 1.72)):      # two pictures
    box((x, BACK - 0.02, z), (w, 0.04, h), white, 0.004)
    box((x, BACK - 0.043, z), (w - 0.14, 0.01, h - 0.14), art if w > 0.6 else wall)
box((1.75, BACK - 0.24, 0.70), (1.7, 0.42, 0.045), wood, 0.008)              # a side table with a plant
for x in (1.0, 2.5):
    box((x, BACK - 0.24, 0.34), (0.05, 0.36, 0.68), wood, 0.006)
bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.075, radius2=0.105, depth=0.18, location=(2.28, BACK - 0.24, 0.815))
bpy.context.object.data.materials.append(clay)
bpy.ops.object.shade_smooth()
for k in range(26):                                                            # leaves
    a, lean, long = k * 2.4, 0.25 + 0.75 * ((k * 7) % 26) / 26, 0.20 + 0.16 * ((k * 11) % 26) / 26
    mesh = bpy.data.meshes.new("leaf")
    points, side = [], Vector((-math.sin(a), math.cos(a), 0))
    for j in range(7):
        t = j / 6
        at = Vector((math.cos(a) * long * lean * t, math.sin(a) * long * lean * t, long * (t - 0.55 * lean * t * t)))
        points += [at + side * 0.021 * math.sin(math.pi * min(1, t * 0.93 + 0.07)), at - side * 0.021 * math.sin(math.pi * min(1, t * 0.93 + 0.07))]
    mesh.from_pydata([tuple(p) for p in points], [], [(2 * j, 2 * j + 1, 2 * j + 3, 2 * j + 2) for j in range(6)])
    mesh.materials.append(green)
    leaf = bpy.data.objects.new("leaf", mesh)
    leaf.location = (2.28, BACK - 0.24, 0.90)
    scene.collection.objects.link(leaf)
box((-1.9, BACK - 0.02, 1.05), (0.98, 0.06, 2.12), white, 0.006)              # a door behind the way in
box((-1.9, BACK - 0.045, 1.03), (0.82, 0.05, 2.0), wood, 0.01)

world = scene.world or bpy.data.worlds.new("world")
scene.world, world.use_nodes = world, True
sky = world.node_tree.nodes["Background"]
sky.inputs[0].default_value, sky.inputs[1].default_value = (0.72, 0.82, 1, 1), 0.2


def lamp(name, at, to, size, power, colour):
    d = bpy.data.lights.new(name, "AREA")
    d.energy, d.color, d.size = power, colour, size
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.location, o.rotation_mode = at, "QUATERNION"
    o.rotation_quaternion = (Vector(at) - Vector(to)).to_track_quat("Z", "Y")


scene.frame_set(SPAN[-1])
mark = rig.matrix_world @ POSE["pelvis"].head
mark.z = 0
lamp("window", mark + Vector((2.6, -2.6, 2.5)), mark + Vector((-0.2, 0, 1.1)), 1.3, 260, (1, 0.88, 0.74))
lamp("bounce", mark + Vector((-3.0, -2.4, 1.6)), mark + Vector((-0.4, 0, 1.0)), 2.4, 32, (0.80, 0.88, 1))
lamp("rim", mark + Vector((-1.6, 1.35, 2.5)), mark + Vector((0, 0, 1.3)), 0.6, 60, (1, 0.86, 0.68))
lamp("eye", mark + Vector((0.35, -3.6, 2.1)), mark + Vector((0, 0, 1.5)), 0.7, 14, (1, 0.96, 0.9))

# The camera stands where the figure will stop, sees it come in, and settles closer while it speaks; the feet stay in.
lens = bpy.data.cameras.new("camera")
lens.sensor_fit, lens.sensor_height, lens.lens = "VERTICAL", 24, SHOT["lens"]
camera = bpy.data.objects.new("camera", lens)
scene.collection.objects.link(camera)
scene.camera, camera.rotation_mode = camera, "QUATERNION"
for f in SPAN:
    near = ease(f, *SHOT["settle"])
    away = SHOT["far"] + (SHOT["near"] - SHOT["far"]) * near
    look = mark + Vector((-0.42 * (1 - near) + 0.10, 0, 0.90 - 0.02 * near))
    camera.location = look + Vector((0.25, -away, 0.42))
    camera.rotation_quaternion = (look - camera.location).to_track_quat("-Z", "Y")
    camera.keyframe_insert("location", frame=f)
    camera.keyframe_insert("rotation_quaternion", frame=f)
    lens.dof.focus_distance = away
    lens.dof.keyframe_insert("focus_distance", frame=f)
lens.dof.use_dof, lens.dof.aperture_fstop = True, 2.8

# The head goes to the lens before the feet have turned: the eyes first (face.json), then the neck a third, the head the rest.
turned = []
for f in SPAN:
    scene.frame_set(f)
    w = SHOT["look"][2] * ease(f, *SHOT["look"][:2])
    nod = sum(d * ease(f, a - 3, a) * (1 - ease(f, a + 1, a + 8)) for a, d in SHOT["nods"])
    for name, share in (("neck_01", 0.35 * w), ("head", 0.65 * w / (1 - 0.35 * w))):
        head = rig.matrix_world @ POSE["head"].matrix
        front = head.to_3x3() @ REST["head"].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))
        way = front.rotation_difference(camera.matrix_world.translation - head.translation)
        if way.angle > math.radians(SHOT["neck_most"]):                       # a neck turns only so far: the body brings the rest
            way = Quaternion(way.axis, math.radians(SHOT["neck_most"]))
        turn = Quaternion().slerp(way, share)
        if name == "head" and nod:
            turn = Quaternion(head.to_3x3() @ REST["head"].matrix_local.to_3x3().inverted() @ Vector((1, 0, 0)), math.radians(nod)) @ turn
        own = (rig.matrix_world @ POSE[name].matrix).to_quaternion()
        POSE[name].rotation_quaternion = POSE[name].rotation_quaternion @ (own.inverted() @ turn @ own)
        turned.append((f, name, POSE[name].rotation_quaternion.copy()))
        bpy.context.view_layer.update()
for f, name, q in turned:
    POSE[name].rotation_quaternion = q
    POSE[name].keyframe_insert("rotation_quaternion", frame=f)
scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
