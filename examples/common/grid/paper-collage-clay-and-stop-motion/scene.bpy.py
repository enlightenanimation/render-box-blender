# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "paper-collage-clay-and-stop-motion": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Paper, collage, clay and stop-motion, first test: three paper cards, one sliding on twos.
Run with blender.render {script: "scene.py", samples: 32, resolution 512, frame_start: 1, frame_end: 8}."""
import bpy
from mathutils import Vector

# Start from an empty scene without touching what the operation set on the scene itself.
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"          # blender.render draws with Cycles only today
scene.render.resolution_x = 512         # the operation's own parameters set these too
scene.render.resolution_y = 512


def look_at(ob, target=(0.0, 0.0, 0.0)):
    """Point an object's -Z axis (a camera's view) at a world position."""
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_camera(loc, target=(0, 0, 0), lens=50.0):
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(cam)
    cam.location = loc
    cam.data.lens = lens
    look_at(cam, target)
    scene.camera = cam
    return cam


scene.cycles.samples = 32
scene.render.use_motion_blur = False       # stop-motion has no blur
scene.frame_start, scene.frame_end = 1, 8
scene.view_settings.view_transform = "Standard"


def paper_material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Specular IOR Level"].default_value = 0.1
    noise = mat.node_tree.nodes.new("ShaderNodeTexNoise")     # paper fibre in the bump
    noise.inputs["Scale"].default_value = 400.0
    bump = mat.node_tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    mat.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    mat.node_tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def card(name, size, loc, rgb):
    """A sheet of paper 2 mm thick, standing in the XZ plane."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = (size[0], 0.002, size[1])
    ob.data.materials.append(paper_material(name, rgb))
    return ob


back = card("Back", (3.0, 2.0), (0, 0.04, 1.0), (0.95, 0.9, 0.8))      # layers 2 cm apart
mid = card("Hill", (3.0, 0.9), (0, 0.02, 0.45), (0.35, 0.6, 0.4))
sun = card("Sun", (0.5, 0.5), (-0.8, 0.0, 1.4), (0.95, 0.55, 0.2))

# Animate on twos without touching the F-curve API: key every frame, change value every second frame.
# (An FModifierStepped with frame_step = 2 does the same on smooth keys; the slotted-action
#  path to F-curves in 5.3 was not confirmed, so this script avoids it.)
for f in range(1, 9):
    hold = (f - 1) // 2                    # 0,0,1,1,2,2,3,3
    sun.location.x = -0.8 + 0.25 * hold
    sun.keyframe_insert("location", frame=f)

key = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "AREA"))
scene.collection.objects.link(key)
key.location = (-2.0, -3.0, 3.5)
key.data.energy = 600.0
key.data.size = 1.5                        # soft shadows between the layers
look_at(key, (0, 0, 1.0))

cam = add_camera((0, -5.0, 1.0), target=(0, 0, 1.0), lens=50)
scene.world = bpy.data.worlds.new("World")
scene.world.color = (0.2, 0.2, 0.22)
