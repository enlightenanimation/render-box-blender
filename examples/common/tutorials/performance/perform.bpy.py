# perform.bpy.py: one dance step and one big arm gesture, keyed on the shared roof stand-in (GPL: imports bpy).
# Applied to the lead's set file (shared/set: set_set.blend). 24 fps, frames 1-144 (6 s).
#   blender.preview: {blend: set_set.blend, script: perform.bpy.py} keys the move and sets the camera, then renders.
#   blender -b set_set.blend -P perform.bpy.py -- <outdir>: also saves <outdir>/performance.blend and
#   <outdir>/joints_2d.json (every joint projected through the camera, pixels, every frame).
import sys, math, json, os
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else None

scene = bpy.context.scene
J = {n[len("ACT_standin_"):]: o for n, o in bpy.data.objects.items() if n.startswith("ACT_standin_") and o.type == "EMPTY"}
ROT_JOINTS = ["chest", "neck", "shoulder_l", "shoulder_r", "elbow_l", "elbow_r", "hip_l", "hip_r", "knee_l", "knee_r"]

# Where she stands: in front of the chair, facing the camera (-Y). Her right is -X (screen left).
HOME = (-0.2, 1.8)
for n in ROT_JOINTS + ["root", "pelvis"]:
    J[n].animation_data_clear()
    J[n].rotation_euler = (0, 0, 0)
J["root"].location = (HOME[0], HOME[1], 0)
J["pelvis"].location = (0, 0, 0.95)

# The state every key writes in full: joint rotations in degrees (x, y, z), root x shift (m), pelvis height (m).
# Signs on this rig: hip/shoulder Y + swings a right limb out to her right, - a left limb out to her left;
# hip X - lifts the thigh forward; knee X + folds the shin back; elbow X - bends the forearm forward;
# neck X - tilts the head up; chest Y tilts the torso sideways.
state = {n: [0.0, 0.0, 0.0] for n in ROT_JOINTS}
state.update(shift=0.0, pelvis_z=0.95)
state["shoulder_l"] = [0, -8, 0]
state["shoulder_r"] = [0, 8, 0]

KEYS = []  # (frame, label, changes)


def key(frame, label, **changes):
    KEYS.append((frame, label, changes))


def leg_out(offset, length=0.945):
    """Hip sideways swing (degrees) that puts the sole `offset` metres to the side of the hip."""
    return -math.degrees(math.asin(max(-1.0, min(1.0, offset / length))))  # Y + moves the sole to -X


# Feet start at x = +-0.10 under the hips. The step ends with the right foot at -0.55, the left at -0.35.
key(1, "stand",)
key(10, "bounce down", hip_l=[-12, 0, 0], hip_r=[-12, 0, 0], knee_l=[24, 0, 0], knee_r=[24, 0, 0],
    pelvis_z=0.93, shoulder_l=[0, -14, 0], shoulder_r=[0, 14, 0], elbow_l=[-20, 0, 0], elbow_r=[-20, 0, 0])
key(18, "up, weight on the left foot", hip_l=[0, 0, 0], knee_l=[0, 0, 0], hip_r=[-10, 0, 0], knee_r=[15, 0, 0],
    pelvis_z=0.95, shift=0.03, chest=[0, 4, 0])
key(24, "right foot lifts and reaches out", hip_r=[-30, 18, 0], knee_r=[55, 0, 0], hip_l=[0, -2, 0], shift=-0.05,
    shoulder_l=[0, -40, 0], shoulder_r=[0, 40, 0], elbow_l=[-45, 0, 0], elbow_r=[-45, 0, 0], chest=[0, 0, -8])
key(31, "right foot plants wide", hip_r=[0, leg_out(-0.225), 0], knee_r=[0, 0, 0], hip_l=[0, leg_out(0.225), 0],
    knee_l=[0, 0, 0], shift=-0.225, pelvis_z=0.915, chest=[0, -6, -10])
key(37, "weight onto the right, left foot lifts", hip_r=[-6, leg_out(-0.05), 0], knee_r=[12, 0, 0],
    hip_l=[-28, -10, 0], knee_l=[62, 0, 0], shift=-0.40, pelvis_z=0.935, chest=[0, -8, -6],
    shoulder_l=[0, -55, 0], shoulder_r=[0, 30, 0], elbow_l=[-30, 0, 0], elbow_r=[-50, 0, 0])
key(43, "left toe taps beside the right foot", hip_r=[0, 0, 0], knee_r=[0, 0, 0], hip_l=[-10, 0, 0], knee_l=[22, 0, 0],
    shift=-0.45, pelvis_z=0.95, chest=[0, 4, 0], shoulder_l=[0, -25, 0], shoulder_r=[0, 25, 0],
    elbow_l=[-35, 0, 0], elbow_r=[-35, 0, 0])
key(50, "settle", hip_l=[0, 0, 0], knee_l=[0, 0, 0], chest=[0, 0, 0], shoulder_l=[0, -12, 0], shoulder_r=[0, 12, 0],
    elbow_l=[-10, 0, 0], elbow_r=[-10, 0, 0])
key(58, "small dip before the gesture", hip_l=[-10, 0, 0], hip_r=[-10, 0, 0], knee_l=[20, 0, 0], knee_r=[20, 0, 0],
    pelvis_z=0.935, shoulder_r=[0, 22, 0], elbow_r=[-25, 0, 0])
# The big gesture: her right arm sweeps out and up over her head, her left opens out flat, chest lifts, head up.
key(70, "right arm out to the side", hip_l=[0, 0, 0], hip_r=[0, 0, 0], knee_l=[0, 0, 0], knee_r=[0, 0, 0],
    pelvis_z=0.95, shoulder_r=[0, 85, 0], elbow_r=[0, 10, 0], shoulder_l=[0, -30, 0], elbow_l=[-15, 0, 0],
    chest=[-3, 3, 0])
key(84, "right arm high overhead, left arm open", shoulder_r=[0, 165, 0], elbow_r=[0, 15, 0], shoulder_l=[0, -85, 0],
    elbow_l=[0, -10, 0], chest=[-8, 6, 0], neck=[-14, 0, 0])
key(100, "hold the reach", shoulder_r=[0, 170, 0], elbow_r=[0, 18, 0], shoulder_l=[0, -88, 0], elbow_l=[0, -12, 0],
    chest=[-9, 6, 0], neck=[-16, 0, 0])
key(118, "arms float down", shoulder_r=[0, 40, 0], elbow_r=[-20, 0, 0], shoulder_l=[0, -35, 0], elbow_l=[-20, 0, 0],
    chest=[0, 0, 0], neck=[0, 0, 0])
key(130, "rest", shoulder_r=[0, 8, 0], elbow_r=[0, 0, 0], shoulder_l=[0, -8, 0], elbow_l=[0, 0, 0])
key(144, "still")

for frame, label, changes in KEYS:
    for k, v in changes.items():
        state[k] = list(v) if isinstance(v, list) else v
    for n in ROT_JOINTS:
        J[n].rotation_euler = tuple(math.radians(a) for a in state[n])
        J[n].keyframe_insert("rotation_euler", frame=frame)
    J["root"].location = (HOME[0] + state["shift"], HOME[1], 0)
    J["root"].keyframe_insert("location", frame=frame)
    J["pelvis"].location = (0, 0, state["pelvis_z"])
    J["pelvis"].keyframe_insert("location", frame=frame)

# Camera: 35 mm at eye level 4.7 m in front of her, still for the whole move; her whole body with arms up fits.
cam_data = bpy.data.cameras.new("CAM_T3_full")
cam_data.lens = 35
cam_data.sensor_fit = "HORIZONTAL"
cam_data.sensor_width = 36
cam = bpy.data.objects.new("CAM_T3_full", cam_data)
scene.collection.children["04_CAMERAS"].objects.link(cam)
cam.location = (HOME[0] - 0.2, HOME[1] - 4.7, 1.15)
aim = Vector((HOME[0] - 0.2, HOME[1], 1.05))
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam

# This shot only: a lighter clay on the stand-in and a soft fill from behind the camera, so the body reads against
# the parapet (the shared set's own material and sun are left as they are).
light_clay = bpy.data.materials.new("t3_standin_clay")
light_clay.use_nodes = True
lb = light_clay.node_tree.nodes["Principled BSDF"]
lb.inputs["Base Color"].default_value = (0.66, 0.63, 0.60, 1)
lb.inputs["Roughness"].default_value = 0.5
for o in bpy.data.objects:
    if o.name.startswith("ACT_standin_") and o.type == "MESH":
        o.data = o.data.copy()
        o.data.materials.clear()
        o.data.materials.append(light_clay)
fill_data = bpy.data.lights.new("LGT_t3_fill", "SUN")
fill_data.energy = 1.4
fill_data.color = (0.85, 0.9, 1.0)
fill_data.angle = math.radians(12)
fill = bpy.data.objects.new("LGT_t3_fill", fill_data)
scene.collection.children["05_LIGHTS"].objects.link(fill)
fill.rotation_euler = Vector((0.2, 1.0, -0.45)).normalized().to_track_quat("-Z", "Y").to_euler()

scene.render.engine = "CYCLES"
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1280, 720, 100
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, 144

if OUT:
    os.makedirs(OUT, exist_ok=True)
    W, H = scene.render.resolution_x, scene.render.resolution_y
    ends = {  # MediaPipe-like points: name -> (joint, offset in that joint's space)
        "nose": ("neck", (0, -0.11, 0.12)), "head": ("neck", (0, 0, 0.12)),
        "shoulder_l": ("shoulder_l", (0, 0, 0)), "shoulder_r": ("shoulder_r", (0, 0, 0)),
        "elbow_l": ("elbow_l", (0, 0, 0)), "elbow_r": ("elbow_r", (0, 0, 0)),
        "wrist_l": ("elbow_l", (0, 0, -0.28)), "wrist_r": ("elbow_r", (0, 0, -0.28)),
        "hip_l": ("hip_l", (0, 0, 0)), "hip_r": ("hip_r", (0, 0, 0)),
        "knee_l": ("knee_l", (0, 0, 0)), "knee_r": ("knee_r", (0, 0, 0)),
        "ankle_l": ("knee_l", (0, 0, -0.45)), "ankle_r": ("knee_r", (0, 0, -0.45)),
    }
    frames = []
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        pts = {}
        for name, (jn, off) in ends.items():
            co = J[jn].matrix_world @ Vector(off)
            v = world_to_camera_view(scene, cam, co)
            pts[name] = [round(v.x * W, 2), round((1 - v.y) * H, 2), [round(c, 4) for c in co]]
        frames.append({"frame": f, "t": round((f - 1) / 24, 4), "points": pts})
    json.dump({"schema": "t3.joints_2d.v1", "fps": 24, "size": [W, H], "camera": cam.name,
               "keys": [[f, label] for f, label, _ in KEYS], "frames": frames},
              open(os.path.join(OUT, "joints_2d.json"), "w"))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "performance.blend"))
    print("T3_SAVED", OUT)
