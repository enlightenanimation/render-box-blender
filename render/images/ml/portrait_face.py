"""video.portrait_animate's check face (render_ml.sh): a front head-and-shoulders camera on human.build's figure, three
area lights and a grey world, so the ML set's own check drives a synthetic face (MakeHuman's CC0 assets), never a
real person's. Run by blender.render as its script; the 10 Dec L4 bench framed its faces the same way."""
import math

import bpy
from mathutils import Vector

scene = bpy.context.scene
for o in list(bpy.data.objects):
    if o.type in ("MESH", "LIGHT", "CAMERA") and o.name.split(".")[0] in ("Cube", "Light", "Camera"):
        bpy.data.objects.remove(o)
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys
            and "jawOpen" in o.data.shape_keys.key_blocks)
world = [body.matrix_world @ v.co for v in body.data.vertices]
top = max(p.z for p in world)
head = [p for p in world if p.z > top - 0.26]
cx = sum(p.x for p in head) / len(head)
cz = sum(p.z for p in head) / len(head) - 0.02
front = min(p.y for p in head)

cam = bpy.data.objects.new("CheckCam", bpy.data.cameras.new("CheckCam"))
scene.collection.objects.link(cam)
cam.data.lens, cam.data.sensor_width = 85, 36
cam.location = (cx, front - 1.05, cz)
cam.rotation_euler = (math.radians(90), 0, 0)
scene.camera = cam
for name, loc, energy, size in (("Key", (cx - 0.6, front - 0.8, cz + 0.4), 60, 0.6),
                                ("Fill", (cx + 0.7, front - 0.7, cz + 0.1), 25, 0.8),
                                ("Rim", (cx + 0.2, front + 0.6, cz + 0.5), 30, 0.5)):
    lamp = bpy.data.lights.new(name, "AREA")
    lamp.energy, lamp.size = energy, size
    obj = bpy.data.objects.new(name, lamp)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((cx - loc[0], front + 0.1 - loc[1], cz - loc[2])).to_track_quat("-Z", "Y")
scene.world = scene.world or bpy.data.worlds.new("World")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.33, 0.35, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
