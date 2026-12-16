# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "photoreal-3d": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Photoreal 3D, first test: a bevelled cube with varied roughness under a physical sky and one key.
Run with blender.render {script: "scene.py", samples: 128, denoise: true, resolution 512}."""
import bpy, math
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



def sky_world(strength=1.0, elevation_deg=35.0, rotation_deg=140.0):
    """Physical sky as the world. In 5.3 the types are SINGLE_SCATTERING and MULTIPLE_SCATTERING."""
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    nt = world.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_elevation = math.radians(elevation_deg)
    sky.sun_rotation = math.radians(rotation_deg)
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = strength
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    scene.world = world
    return world


scene.cycles.samples = 128
scene.cycles.use_denoising = True
scene.view_settings.view_transform = "AgX"      # wide-range transform shipped with 5.3

bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 1.0))
cube = bpy.context.object
bpy.ops.object.transform_apply(scale=True)      # bevel widths are wrong on unapplied scale
bev = cube.modifiers.new("Bevel", "BEVEL")
bev.width = 0.003                               # 3 mm: catches a highlight on every edge
bev.segments = 2
bev.limit_method = "ANGLE"
bpy.ops.object.shade_smooth()

mat = bpy.data.materials.new("Painted metal")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.55, 0.08, 0.06, 1.0)
bsdf.inputs["Coat Weight"].default_value = 0.3
noise = nt.nodes.new("ShaderNodeTexNoise")      # imperfection: roughness 0.25 to 0.5
noise.inputs["Scale"].default_value = 6.0
noise.inputs["Detail"].default_value = 8.0
rng = nt.nodes.new("ShaderNodeMapRange")
rng.inputs["To Min"].default_value = 0.25
rng.inputs["To Max"].default_value = 0.5
nt.links.new(noise.outputs["Fac"], rng.inputs["Value"])
nt.links.new(rng.outputs["Result"], bsdf.inputs["Roughness"])
cube.data.materials.append(mat)

bpy.ops.mesh.primitive_plane_add(size=30)
floor = bpy.context.object
fm = bpy.data.materials.new("Floor")
fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1.0)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
floor.data.materials.append(fm)

sky_world(strength=0.6)
key = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "AREA"))
scene.collection.objects.link(key)
key.location = (3.5, -3.0, 4.0)
key.data.size = 2.0
key.data.energy = 800.0
look_at(key, (0, 0, 1.0))

cam = add_camera((5.5, -6.5, 3.2), target=(0, 0, 0.9), lens=50)
cam.data.dof.use_dof = True
cam.data.dof.focus_object = cube
cam.data.dof.aperture_fstop = 4.0
