# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "hand-painted-3d": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Comparison render for the Hand-painted 3D first test: the same cube, plane and
# camera with default materials and one sun. Runs as the `script` of blender.render.
import bpy

scene = bpy.context.scene
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
scene.view_settings.view_transform = "Standard"

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
cube = bpy.context.object
bev = cube.modifiers.new("bevel", "BEVEL")
bev.width = 0.04
bev.segments = 3
bpy.ops.mesh.primitive_plane_add(size=8.0)

bpy.ops.object.light_add(type="SUN", rotation=(0.9, 0.0, 0.6))
sun = bpy.context.object
sun.data.energy = 3.0
sun.data.angle = 0.0087  # confirmed property name; 0.5 degrees in radians

bpy.ops.object.camera_add(location=(2.6, -2.6, 1.9))
cam = bpy.context.object
target = bpy.data.objects.new("target", None)
target.location = (0, 0, 0.45)
scene.collection.objects.link(target)
cam.constraints.new("TRACK_TO").target = target
scene.camera = cam
