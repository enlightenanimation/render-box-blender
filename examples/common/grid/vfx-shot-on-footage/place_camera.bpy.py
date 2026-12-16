# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "vfx-shot-on-footage": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Smallest useful "VFX shot on footage": put a rendered object into a solved handheld shot.
# Send to blender.render with `blend: camera.blend` (written by video.camera_solve) and this file
# as `script`: the script is applied to the .blend. Written, not run.
# From video.camera_solve's own row: camera.blend holds the camera `solve_camera`, keyed every frame
# from frame 1 at the plate's rate and size, and the mesh `solve_points`. The world has the first
# solved camera at the origin looking along +Y, up +Z, with the points it sees at a median depth of
# depth_m (default 5 m). Pictures never give true scale: set depth_m to the real distance.
import bpy, math
import numpy as np

scene = bpy.context.scene
cam = bpy.data.objects["solve_camera"]
pts = bpy.data.objects["solve_points"]
scene.camera = cam
scene.render.film_transparent = True              # the plate goes underneath in comp.py
pts.hide_render = True                            # the point cloud is a guide, not part of the picture

# Find the floor: the height below which only 5 percent of the solved points lie.
# Assumes the first camera was held level; a tilted first frame tilts the whole world.  # unverified: check on a preview
co = np.array([pts.matrix_world @ v.co for v in pts.data.vertices])
floor_z = float(np.percentile(co[:, 2], 5))

# Where to stand the object: under the median of the points, on the floor.
centre = np.median(co, axis=0)
spot = (float(centre[0]), float(centre[1]), floor_z)

bpy.ops.mesh.primitive_plane_add(size=20, location=spot)
ground = bpy.context.object
ground.is_shadow_catcher = True                   # confirmed on the 5.3 branch

# The element, 30 cm across in the solve's metres.
R = 0.15
bpy.ops.mesh.primitive_uv_sphere_add(radius=R, location=(spot[0], spot[1], floor_z + R))
ball = bpy.context.object
bpy.ops.object.shade_smooth()
m = bpy.data.materials.new("Element")
m.use_nodes = True                                # 5.3: no effect (trees are always on); goes in 6.0
b = m.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.1, 0.4, 0.8, 1)
b.inputs["Roughness"].default_value = 0.35
ball.data.materials.append(m)

# Light: one sun from the plate's shadow direction, plus a dim sky for fill.
# Replace with real2sim.fit_light's result when one exists.
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(55), 0, math.radians(40)))
bpy.context.object.data.energy = 4.0
bpy.context.object.data.angle = math.radians(2)
world = bpy.data.worlds.new("Sky")
world.use_nodes = True                            # 5.3: no effect (trees are always on); goes in 6.0
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.4
scene.world = world

scene.render.use_motion_blur = True               # handheld plates have motion blur; match it
# The solve is a pinhole with one radial term k1: when |k1| is not small, undistort the plate
# first (the row says so) or the object will drift at the frame edges.
