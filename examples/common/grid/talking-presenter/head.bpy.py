# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "talking-presenter": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Applies face.from_audio curves to a head with ARKit-named shape keys, sets a camera and renders.
import bpy, json

scene = bpy.context.scene
scene.render.fps = 30
scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
scene.render.engine = "CYCLES"                      # works today; EEVEE is "BLENDER_EEVEE" once offered

head = bpy.data.objects["Head"]                     # the supplied figure's head mesh
keys = head.data.shape_keys.key_blocks              # must carry the 52 ARKit names

curves = json.load(open("curves.json"))             # unverified: field layout of the curve file
# assumed layout: {"fps": 30, "names": [...], "frames": [[v0, v1, ...], ...]}
for f, row in enumerate(curves["frames"], start=1):
    for name, value in zip(curves["names"], row):
        if name in keys:
            keys[name].value = value
            keys[name].keyframe_insert("value", frame=f)
scene.frame_end = len(curves["frames"])

cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
scene.collection.objects.link(cam)
cam.location = (0.0, -1.1, 1.62)                    # chest-up framing for a 1.7 m figure
cam.rotation_euler = (1.5708, 0.0, 0.0)
cam.data.lens = 85
scene.camera = cam

key = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "AREA"))
scene.collection.objects.link(key)
key.location = (0.8, -1.0, 2.0)
key.data.energy = 300
key.data.size = 1.0

# blender.render writes out/frame_NNNN.png itself; frames are encoded with ffmpeg.run
