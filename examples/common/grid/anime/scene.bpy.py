# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "anime": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Anime first test: a two-tone cube with ink lines, Cycles, one still at 512 px.
# Runs as blender.render's `script` on Blender's empty startup scene.
import math
import bpy
from mathutils import Vector

scene = bpy.context.scene
LIT = (0.95, 0.62, 0.50, 1.0)    # lit tone
SHADE = (0.55, 0.30, 0.38, 1.0)  # shade tone: darker and shifted toward purple
LIGHT_DIR = Vector((-0.5, -0.6, 0.62)).normalized()  # points from surface toward the light

# Subject: a default cube with one level of bevel so crease lines have something to find.
bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 1))
cube = bpy.context.active_object
bev = cube.modifiers.new("Bevel", "BEVEL")
bev.width = 0.08
bev.segments = 2

# Two-tone material without any lamp: tone = step(normal . light).
mat = bpy.data.materials.new("TwoTone")
mat.use_nodes = True  # 5.3: no effect (trees are always on); goes in 6.0
nt = mat.node_tree
nt.nodes.clear()
geo = nt.nodes.new("ShaderNodeNewGeometry")
light = nt.nodes.new("ShaderNodeCombineXYZ")
light.inputs[0].default_value, light.inputs[1].default_value, light.inputs[2].default_value = LIGHT_DIR
dot = nt.nodes.new("ShaderNodeVectorMath")
dot.operation = "DOT_PRODUCT"
step = nt.nodes.new("ShaderNodeMath")
step.operation = "GREATER_THAN"
step.inputs[1].default_value = 0.0  # threshold: raise to shrink the lit area
mix = nt.nodes.new("ShaderNodeMix")
mix.data_type = "RGBA"
# Socket order read in node_shader_mix.cc (5.3): 0 Factor, 6 colour A, 7 colour B; output 2 is the colour result.
mix.inputs[6].default_value = SHADE
mix.inputs[7].default_value = LIT
emit = nt.nodes.new("ShaderNodeEmission")
out = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(geo.outputs["Normal"], dot.inputs[0])
nt.links.new(light.outputs[0], dot.inputs[1])
nt.links.new(dot.outputs["Value"], step.inputs[0])
nt.links.new(step.outputs[0], mix.inputs[0])       # Factor
nt.links.new(mix.outputs[2], emit.inputs["Color"])
nt.links.new(emit.outputs[0], out.inputs["Surface"])
cube.data.materials.append(mat)

# White world, so the picture is tone plus line on white.
world = bpy.data.worlds.new("White")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
scene.world = world

# Camera: three-quarter view, 50 mm.
cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
cam.location = (5.0, -5.0, 4.0)
cam.rotation_euler = (math.radians(63), 0, math.radians(45))
scene.camera = cam

# Lines: Freestyle works with Cycles. Silhouette, border and crease, 2 px, black.
scene.render.use_freestyle = True
scene.render.line_thickness = 2.0
vl = bpy.context.view_layer
vl.use_freestyle = True
fs = vl.freestyle_settings
fs.crease_angle = math.radians(140)
ls = fs.linesets.new("ink")
ls.select_silhouette = True
ls.select_border = True
ls.select_crease = True
ls.select_material_boundary = True
ls.linestyle.thickness = 2.0
ls.linestyle.color = (0.05, 0.03, 0.06)

# Flat colour needs the Standard view transform; Filmic or AgX would grey the tones.
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x = 512
scene.render.resolution_y = 512
scene.frame_set(1)
