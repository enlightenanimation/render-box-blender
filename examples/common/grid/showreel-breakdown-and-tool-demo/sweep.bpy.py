# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "showreel-breakdown-and-tool-demo": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# blender.render with items: script sweep.py, one item per value of the swept setting.
# Smallest tool demo: a tiny procedural generator (a spiral tower of blocks) and one parameter,
# TWIST, swept through five values. Each item renders one still; image.sheet lays them side by side
# with the value as the label. The value arrives through an environment-free route: the item's
# script input is this file with the first line below rewritten by the caller.
TWIST_DEG = 12.0          # the swept setting: degrees of turn per block. Caller rewrites this line per item.
SEED, BLOCKS = 1, 24      # fixed for the whole sweep, printed on the sheet's caption

import bpy, math, random

# The factory startup scene holds a cube, a camera and a light: remove them first.
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete()
random.seed(SEED)
S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y = 768, 1024
S.frame_start = S.frame_end = 1

m = bpy.data.materials.new("block"); m.use_nodes = True          # 5.3: no effect (trees are always on); goes in 6.0
bsdf = m.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.92, 0.45, 0.20, 1); bsdf.inputs["Roughness"].default_value = 0.45

for i in range(BLOCKS):                                           # the generator: one rule, one parameter
    w = 1.0 - 0.02 * i + random.uniform(-0.03, 0.03)              # blocks narrow slightly as the tower rises
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.15 + 0.3 * i))
    b = bpy.context.object
    b.scale = (w, w * 0.6, 0.3)
    b.rotation_euler = (0, 0, math.radians(TWIST_DEG * i))
    b.data.materials.append(m)
    bev = b.modifiers.new("bevel", "BEVEL"); bev.width = 0.02; bev.segments = 2

bpy.ops.mesh.primitive_plane_add(size=30)
bpy.ops.object.light_add(type="AREA", location=(4, -4, 9), rotation=(math.radians(35), 0, math.radians(45)))
bpy.context.object.data.size = 6; bpy.context.object.data.energy = 1800
world = bpy.data.worlds.new("w"); S.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.9, 0.9, 0.92, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6

# Same camera for every value, so the strip compares only the setting.
bpy.ops.object.camera_add(location=(9, -9, 6.5), rotation=(math.radians(68), 0, math.radians(45)))
bpy.context.object.data.lens = 50; S.camera = bpy.context.object
