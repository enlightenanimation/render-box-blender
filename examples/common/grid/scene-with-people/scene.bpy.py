# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "scene-with-people": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Two figures facing each other, two cameras on one side of the line, one cut at the second line.
import bpy, json, math

scene = bpy.context.scene
scene.render.fps = 24
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.engine = "CYCLES"                       # "BLENDER_EEVEE" once offered on GPU machines

# human.build writes one .blend a figure; append both here first (bpy.data.libraries.load)
a = bpy.data.objects["FigureA"]                      # unverified: object names inside the built file
b = bpy.data.objects["FigureB"]
a.location, b.location = (-0.6, 0.0, 0.0), (0.6, 0.0, 0.0)
a.rotation_euler[2], b.rotation_euler[2] = math.radians(-90), math.radians(90)   # face each other

timing = json.load(open("timing.json"))              # studio.timing.v1 from audio.dialogue_time; unverified: exact key names inside it
# assumed: {"lines": [{"speaker": "A", "start": 0.4, "end": 1.5}, {"speaker": "B", "start": 1.9, "end": 4.0}]}
fps = scene.render.fps
scene.frame_end = int(timing["lines"][-1]["end"] * fps) + 12

def camera(name, loc, target):
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(cam)
    cam.location = loc
    cam.data.lens = 50
    track = cam.constraints.new("TRACK_TO")           # aim at the listener's head height
    track.target = target
    track.track_axis, track.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
    return cam

# both cameras stay at negative Y, so the eyelines never cross the line
cam_a = camera("OverB_onA", (0.9, -1.6, 1.6), a)
cam_b = camera("OverA_onB", (-0.9, -1.6, 1.6), b)

# one cut: camera markers switch the active camera
m0 = scene.timeline_markers.new("onA", frame=1)
m0.camera = cam_a
cut = int(timing["lines"][1]["start"] * fps) - 2      # cut two frames before B speaks
m1 = scene.timeline_markers.new("onB", frame=cut)
m1.camera = cam_b
scene.camera = cam_a

def apply_curves(head_name, path, start_s):
    keys = bpy.data.objects[head_name].data.shape_keys.key_blocks
    c = json.load(open(path))                         # unverified: curve file layout
    step = fps / c["fps"]
    for i, row in enumerate(c["frames"]):
        f = int(start_s * fps + i * step) + 1
        for name, v in zip(c["names"], row):
            if name in keys:
                keys[name].value = v
                keys[name].keyframe_insert("value", frame=f)

apply_curves("FigureA_Head", "curves_a.json", timing["lines"][0]["start"])
apply_curves("FigureB_Head", "curves_b.json", timing["lines"][1]["start"])

sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(50), 0.0, math.radians(30))
sun.data.energy = 3.0
