# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "stylized-3d": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Stylized 3D, first test: chunky bevels, a leaf crown with transferred normals, constant-ramp colour.
Run with blender.render {script: "scene.py", samples: 64, resolution 512}."""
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


import random
random.seed(7)
scene.cycles.samples = 64
scene.view_settings.view_transform = "Standard"
LIGHT_DIR = Vector((0.4, -0.5, 0.75)).normalized()


def ramp_material(name, colours, stops):
    """Flat tones from dot(normal, light): the Cycles stand-in for Shader to RGB foliage."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = LIGHT_DIR
    remap = nt.nodes.new("ShaderNodeMath")
    remap.operation = "MULTIPLY_ADD"
    remap.inputs[1].default_value = 0.5
    remap.inputs[2].default_value = 0.5
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    el = ramp.color_ramp.elements
    while len(el) < len(colours):
        el.new(0.5)
    for e, c, s in zip(el, colours, stops):
        e.position, e.color = s, (*c, 1.0)
    emit = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], remap.inputs[0])
    nt.links.new(remap.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


# Trunk: a chunky cube with a bevel of about 8 % of its size.
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.6))
trunk = bpy.context.object
trunk.scale = (0.5, 0.5, 1.2)
bpy.ops.object.transform_apply(scale=True)
bev = trunk.modifiers.new("Bevel", "BEVEL")
bev.width, bev.segments = 0.08, 3
trunk.data.materials.append(ramp_material("Bark", [(0.25, 0.14, 0.1), (0.5, 0.3, 0.18)], [0.0, 0.5]))

# Normal source: a smooth blob that is not rendered.
bpy.ops.mesh.primitive_uv_sphere_add(radius=1.3, location=(0, 0, 2.2))
blob = bpy.context.object
bpy.ops.object.shade_smooth()
blob.hide_render = True

# Crown: a faceted sphere with every vertex pushed randomly, so its own normals are noisy.
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.3, location=(0, 0, 2.2))
crown = bpy.context.object
for v in crown.data.vertices:
    v.co *= 1.0 + random.uniform(-0.12, 0.12)
crown.data.materials.append(ramp_material(
    "Leaves", [(0.1, 0.3, 0.2), (0.25, 0.55, 0.25), (0.6, 0.8, 0.35)], [0.0, 0.42, 0.72]))
dt = crown.modifiers.new("BlobNormals", "DATA_TRANSFER")
dt.object = blob
dt.use_loop_data = True
dt.data_types_loops = {"CUSTOM_NORMAL"}
dt.loop_mapping = "POLYINTERP_NEAREST"

bpy.ops.mesh.primitive_plane_add(size=20)
bpy.context.object.data.materials.append(ramp_material("Ground", [(0.85, 0.8, 0.6), (0.85, 0.8, 0.6)], [0.0, 0.5]))
add_camera((6, -6, 3.5), target=(0, 0, 1.6), lens=60)
scene.world = bpy.data.worlds.new("World")
scene.world.color = (0.55, 0.75, 0.9)    # cool sky colour seen only as background
