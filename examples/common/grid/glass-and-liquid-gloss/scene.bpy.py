# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "glass-and-liquid-gloss": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# First test for "Glass and liquid gloss": a thick glass cube with shadow caustics on the floor.
# Runs as the `script` input of blender.render (Cycles only: EEVEE has no caustics). Written, not run.
import bpy, math

scene = bpy.context.scene
CAUSTICS = True          # render once True and once False; the second check compares the two

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
scene.frame_start = scene.frame_end = 1

# Floor that receives the caustic patch.
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, 0))
floor = bpy.context.object
fm = bpy.data.materials.new("Floor")
fm.use_nodes = True                                   # 5.3: no effect (trees are always on); goes in 6.0
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.08, 0.08, 0.09, 1)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.5
floor.data.materials.append(fm)
floor.cycles.is_caustics_receiver = CAUSTICS          # confirmed in Cycles add-on source

# The glass: a solid cube with a bevel, so it has real thickness and catches highlights on its edges.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5))
cube = bpy.context.object
bev = cube.modifiers.new("Bevel", "BEVEL")
bev.width, bev.segments = 0.04, 4
bpy.ops.object.shade_smooth()
gm = bpy.data.materials.new("Glass")
gm.use_nodes = True
g = gm.node_tree.nodes["Principled BSDF"]
g.inputs["Transmission Weight"].default_value = 1.0   # setting under test
g.inputs["Roughness"].default_value = 0.0             # setting under test
g.inputs["IOR"].default_value = 1.45                  # setting under test
cube.data.materials.append(gm)
cube.cycles.is_caustics_caster = CAUSTICS             # confirmed in Cycles add-on source

# A small bright light makes a sharp caustic; a large soft one from behind shapes the edges.
bpy.ops.object.light_add(type="SPOT", location=(2.5, -1.5, 4))
spot = bpy.context.object
spot.data.energy = 3000
spot.data.shadow_soft_size = 0.02
spot.data.spot_size = math.radians(30)
spot.rotation_euler = (math.radians(35), math.radians(25), math.radians(20))
spot.data.cycles.is_caustics_light = CAUSTICS         # confirmed in Cycles add-on source
bpy.ops.object.light_add(type="AREA", location=(0, 4, 2.5))
back = bpy.context.object
back.data.energy, back.data.size = 400, 4
back.rotation_euler = (math.radians(-65), 0, 0)

# Dark gradient world so the glass has something dark to refract.
world = bpy.data.worlds.new("Dark")
world.use_nodes = True                                # 5.3: no effect (trees are always on); goes in 6.0
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.01, 0.015, 1)
scene.world = world

# Enough light bounces for glass.
scene.cycles.max_bounces = 16
scene.cycles.transmission_bounces = 12

bpy.ops.object.camera_add(location=(2.2, -4.2, 2.0), rotation=(math.radians(70), 0, math.radians(27)))
cam = bpy.context.object
cam.data.lens = 60
scene.camera = cam
