# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "simulation-study": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Smallest useful "Simulation study": a block of liquid dropped into a glass-walled tank.
# Runs as the `script` input of blender.render with `liquid: true`, which bakes every Mantaflow
# liquid domain, meshes it, and refuses the result if the volume drifts over 10 percent or liquid
# leaves the domain. Flows must be GEOMETRY (an inflow is refused). Written, not run.
import bpy, math

scene = bpy.context.scene
FRAMES = 60
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()

# Domain: a 2 m box. Resolution 64 bakes at about 1 s a frame on 16 cores (the operation's own figure).
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
domain = bpy.context.object
fmod = domain.modifiers.new("Fluid", "FLUID")
fmod.fluid_type = "DOMAIN"
d = fmod.domain_settings
d.domain_type = "LIQUID"
d.resolution_max = 64
d.cache_frame_start, d.cache_frame_end = 1, FRAMES
d.use_mesh = True                                  # name confirmed in source; the operation may also set it itself

# The liquid: a block several cells deep (a sheet 2 to 4 cells thick gains volume and stops the call).
bpy.ops.mesh.primitive_cube_add(size=0.8, location=(-0.4, 0, 1.3))
block = bpy.context.object
flow = block.modifiers.new("Fluid", "FLUID")
flow.fluid_type = "FLOW"
flow.flow_settings.flow_type = "LIQUID"
flow.flow_settings.flow_behavior = "GEOMETRY"
block.hide_render = True                           # the emitter shape itself is not drawn

# An obstacle to make the splash interesting.
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.25, location=(0.35, 0, 0.3))
ball = bpy.context.object
eff = ball.modifiers.new("Fluid", "FLUID")
eff.fluid_type = "EFFECTOR"

# Water material on the domain (the liquid mesh takes the domain's material).
water = bpy.data.materials.new("Water")
water.use_nodes = True                             # 5.3: no effect (trees are always on); goes in 6.0
w = water.node_tree.nodes["Principled BSDF"]
w.inputs["Transmission Weight"].default_value = 1.0
w.inputs["Roughness"].default_value = 0.0
w.inputs["IOR"].default_value = 1.33
w.inputs["Base Color"].default_value = (0.75, 0.9, 1.0, 1)
domain.data.materials.append(water)

# Set: dark floor, bright back light (liquid reads by what it refracts), soft key.
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, -0.001))
bpy.ops.object.light_add(type="AREA", location=(0, 4, 2.5))
back = bpy.context.object
back.data.energy, back.data.size = 1500, 4
back.rotation_euler = (math.radians(-70), 0, 0)
bpy.ops.object.light_add(type="AREA", location=(-3, -3, 4))
key = bpy.context.object
key.data.energy, key.data.size = 500, 3
key.rotation_euler = (math.radians(45), 0, math.radians(-45))

bpy.ops.object.camera_add(location=(0, -5.5, 1.3), rotation=(math.radians(88), 0, 0))
cam = bpy.context.object
cam.data.lens = 40
scene.camera = cam
scene.cycles.transmission_bounces = 12
