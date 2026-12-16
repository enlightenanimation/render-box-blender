# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "character-showcase-and-turnaround": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Smallest showcase: a stand-in character (a snowman of three spheres with a nose, so the turn is visible)
# on a looping 48-frame turntable under a fixed three-point light. Runs as blender.render's `script`.
# Replace build_character() with an import of the real model: bpy.ops.import_scene.gltf(filepath="in/model.glb").
import math
import bpy

FRAMES = 48           # 2 s at 24 frames per second
scene = bpy.context.scene
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, FRAMES

def build_character():
    parts = []
    for z, r in ((0.6, 0.6), (1.5, 0.42), (2.15, 0.3)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(0, 0, z), segments=32, ring_count=16)
        bpy.ops.object.shade_smooth()
        parts.append(bpy.context.active_object)
    bpy.ops.mesh.primitive_cone_add(radius1=0.06, depth=0.3, location=(0, -0.42, 2.15), rotation=(math.radians(90), 0, 0))
    parts.append(bpy.context.active_object)
    return parts

parts = build_character()
mat = bpy.data.materials.new("Body")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.8, 0.82, 0.9, 1)
bsdf.inputs["Roughness"].default_value = 0.6
for p in parts:
    p.data.materials.append(mat)

# The character turns; lights and camera stay fixed, so form reads the same on every frame.
pivot = bpy.data.objects.new("Turntable", None)
scene.collection.objects.link(pivot)
for p in parts:
    p.parent = pivot
pivot.rotation_euler = (0, 0, 0)
pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (0, 0, math.radians(360))
pivot.keyframe_insert("rotation_euler", frame=FRAMES + 1)  # frame FRAMES+1 equals frame 1, and is not rendered
# Linear interpolation so the speed is constant across the loop seam.
# Layered actions (5.x): curves live in the channelbag of the assigned slot; helper read in bpy_extras/anim_utils.py (5.3).
from bpy_extras import anim_utils
ad = pivot.animation_data
curves = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves
for fc in curves:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

# Floor disc and backdrop colour.
bpy.ops.mesh.primitive_cylinder_add(radius=1.6, depth=0.05, location=(0, 0, -0.025))
world = bpy.data.worlds.new("Backdrop")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.2, 0.25, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.3
scene.world = world

def area(name, loc, power, size):
    d = bpy.data.lights.new(name, "AREA")
    d.energy, d.size = power, size
    o = bpy.data.objects.new(name, d)
    o.location = loc
    scene.collection.objects.link(o)
    c = o.constraints.new("TRACK_TO")   # aim at the chest
    c.target = target
    return o

target = bpy.data.objects.new("Aim", None)
target.location = (0, 0, 1.4)
scene.collection.objects.link(target)
area("Key", (3.0, -3.0, 3.5), 600, 2.0)    # key
area("Fill", (-3.5, -2.0, 2.0), 200, 3.0)  # fill at one third of the key
area("Rim", (0.5, 3.5, 3.5), 1200, 1.0)    # rim at twice the key

cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 70
cam = bpy.data.objects.new("Cam", cam_data)
cam.location = (0, -8.5, 1.6)
scene.collection.objects.link(cam)
c = cam.constraints.new("TRACK_TO")
c.target = target
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 512, 512
