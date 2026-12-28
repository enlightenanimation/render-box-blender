"""The shot of a walking, waving person: the face curves keyed, the head turned to the camera, a
floor, a wall, a sun and a camera that walks back with the figure. Run by blender.render on motion.retarget's .blend,
with face.json (face.expression's) and shot.json beside it."""
import json
import math

import bpy
from mathutils import Quaternion, Vector

SHOT, FACE = json.load(open("in/shot.json")), json.load(open("in/face.json"))["skin"]
scene = bpy.context.scene
rig = next(o for o in scene.objects if o.type == "ARMATURE")
POSE, REST = rig.pose.bones, rig.data.bones
SPAN = range(SHOT["start"], SHOT["end"] + 1)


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


# Tiles on the floor: a sliding foot shows against their joints.
floor, shader = material("floor", (0.4, 0.37, 0.33), 0.75)
tiles, place = (floor.node_tree.nodes.new(n) for n in ("ShaderNodeTexBrick", "ShaderNodeNewGeometry"))
tiles.offset = 0
for key, value in {"Scale": 1, "Brick Width": 0.8, "Row Height": 0.8, "Mortar Size": 0.006,
                   "Color1": (0.42, 0.39, 0.35, 1), "Color2": (0.36, 0.335, 0.30, 1), "Mortar": (0.16, 0.15, 0.14, 1)}.items():
    tiles.inputs[key].default_value = value
floor.node_tree.links.new(place.outputs["Position"], tiles.inputs["Vector"])
floor.node_tree.links.new(tiles.outputs["Color"], shader.inputs["Base Color"])
bpy.ops.mesh.primitive_plane_add(size=60)
bpy.context.object.data.materials.append(floor)
wall, _ = material("wall", (0.42, 0.20, 0.12), 0.9)
for at, size in [((0, 5.5, 2), (40, 0.2, 7))] + [((x + 0.7, 5.36, 2), (0.28, 0.12, 7)) for x in range(-12, 13, 3)]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    bpy.context.object.scale = size
    bpy.context.object.data.materials.append(wall)

world = scene.world or bpy.data.worlds.new("world")
scene.world, world.use_nodes = world, True
sky = world.node_tree.nodes["Background"]
sky.inputs[0].default_value, sky.inputs[1].default_value = (0.62, 0.75, 1, 1), 0.55
light = bpy.data.lights.new("sun", "SUN")
light.energy, light.angle, light.color = 3.6, math.radians(3), (1, 0.86, 0.68)
sun = bpy.data.objects.new("sun", light)
sun.rotation_euler = (math.radians(50), 0, math.radians(38))
scene.collection.objects.link(sun)

# The camera keeps an even pace from the figure's first place to its last, so the body's own sway stays in the picture.
place = []
for f in (SPAN[0], SPAN[-1]):
    scene.frame_set(f)
    place.append(rig.matrix_world @ POSE["pelvis"].head)
lens = bpy.data.cameras.new("camera")
lens.sensor_fit, lens.sensor_height, lens.lens = "VERTICAL", 36, SHOT["lens"]
camera = bpy.data.objects.new("camera", lens)
scene.collection.objects.link(camera)
scene.camera, camera.rotation_mode = camera, "QUATERNION"
for i, f in enumerate(SPAN):
    at = place[0].lerp(place[1], i / max(1, len(SPAN) - 1))
    camera.location = (at.x + SHOT["off"][0], at.y + SHOT["off"][1], SHOT["off"][2])
    camera.rotation_quaternion = (Vector((at.x, at.y, SHOT["aimz"])) - camera.location).to_track_quat("-Z", "Y")
    camera.keyframe_insert("location", frame=f)
    camera.keyframe_insert("rotation_quaternion", frame=f)

# The head follows the eyes to the camera: face.json's gaze goes first, then the neck a third and the head the rest.
turned = []
for f in SPAN:
    scene.frame_set(f)
    w = SHOT["look"][2] * ease(f, *SHOT["look"][:2])
    for name, share in (("neck_01", 0.35 * w), ("head", 0.65 * w / (1 - 0.35 * w))):
        head = rig.matrix_world @ POSE["head"].matrix
        front = head.to_3x3() @ REST["head"].matrix_local.to_3x3().inverted() @ Vector((0, -1, 0))
        turn = Quaternion().slerp(front.rotation_difference(camera.matrix_world.translation - head.translation), share)
        own = (rig.matrix_world @ POSE[name].matrix).to_quaternion()
        POSE[name].rotation_quaternion = POSE[name].rotation_quaternion @ (own.inverted() @ turn @ own)
        turned.append((f, name, POSE[name].rotation_quaternion.copy()))
        bpy.context.view_layer.update()
for f, name, q in turned:
    POSE[name].rotation_quaternion = q
    POSE[name].keyframe_insert("rotation_quaternion", frame=f)
scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
