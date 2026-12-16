# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "splat-and-scanned-reality": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# First test for "Splat and scanned reality": a short camera arc through a splat scene with one mesh beside it.
# Runs as the `script` input of blender.render with `splats: ["room.ply"]`. Written, not run.
# The operation imports each splat file as a point cloud named by its file name, in a "Splats"
# collection, before this script runs (from the operation's own row).
import bpy, math
from mathutils import Vector

scene = bpy.context.scene
FRAMES = 48
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24
scene.view_settings.view_transform = "Standard"   # a film-like transform would shift captured colour

# Remove the factory cube and light, keep whatever the operation imported.
for name in ("Cube", "Light", "Camera"):
    ob = bpy.data.objects.get(name)
    if ob:
        bpy.data.objects.remove(ob, do_unlink=True)

splat = bpy.data.objects.get("room.ply")           # unverified: object name equals the input's file name
if splat is None:
    raise RuntimeError("splat object not found; names: %s" % [o.name for o in bpy.data.objects])

# Centre and size of the scan from its bounding box, in world space.
corners = [splat.matrix_world @ Vector(c) for c in splat.bound_box]
centre = sum(corners, Vector()) / 8.0
radius = max((c - centre).length for c in corners)

# A mesh beside the scan, to show that meshes and splats hide each other correctly.
bpy.ops.mesh.primitive_cube_add(size=radius * 0.15, location=centre + Vector((radius * 0.2, 0, 0)))
cube = bpy.context.object
m = bpy.data.materials.new("Marker")
m.use_nodes = True                                  # 5.3: no effect (trees are always on); goes in 6.0
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.9, 0.5, 0.1, 1)
cube.data.materials.append(m)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(30)))  # lights the cube only

# Camera on a 30-degree arc inside the captured range, always looking at the centre.
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.lens = 28
scene.camera = cam
target = bpy.data.objects.new("Target", None)
scene.collection.objects.link(target)
target.location = centre
track = cam.constraints.new("TRACK_TO")
track.target = target
track.track_axis, track.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"

dist = radius * 0.6                                  # stay well inside the scan; outside it tears
for frame in range(1, FRAMES + 1):
    a = math.radians(-15 + 30 * (frame - 1) / (FRAMES - 1))
    cam.location = centre + Vector((math.sin(a) * dist, -math.cos(a) * dist, radius * 0.1))
    cam.keyframe_insert("location", frame=frame)
