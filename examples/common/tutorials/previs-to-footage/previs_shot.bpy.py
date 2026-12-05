# Previs for S01 on the shared roof (GPL-3.0-or-later: it imports bpy).
# Run on the shared set's saved scene:
#   blender -b set_set.blend --factory-startup --python previs_shot.bpy.py -- shot.json out
# Animates the stand-in (walk to the chair, turn, sit) and the camera (one push in), saves out/previs.blend,
# writes out/camera.json (every frame's camera and where the stand-in is in frame) and renders out/plan.png.
import sys, json, math
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
SHOT = json.load(open(argv[0]))
OUT = argv[1]
scene = bpy.context.scene
F0, F1 = SHOT["frame_start"], SHOT["frame_end"]
scene.frame_start, scene.frame_end = F0, F1
scene.render.fps = SHOT["fps"]
scene.render.resolution_x, scene.render.resolution_y = SHOT["resolution"]
scene.render.resolution_percentage = 100

J = {o.name[len("ACT_standin_"):]: o for o in bpy.data.objects
     if o.name.startswith("ACT_standin_") and o.type == "EMPTY"}
root = J["root"]
cam = bpy.data.objects["CAM_S01"]
aim = bpy.data.objects["CAM_S01_target"]


def set_interp(kind):
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = kind
    except Exception as e:  # noqa: BLE001
        print("interp pref not set:", e)


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


A = SHOT["actor"]
P0 = Vector((A["start"][0], A["start"][1], 0.0))
P1 = Vector((A["chair_front"][0], A["chair_front"][1], 0.0))
PS = Vector(A["seated"])
d = P1 - P0
TH_WALK = math.degrees(math.atan2(d.x, -d.y))  # local -Y is her front
TH_SEAT = 0.0
WALK = (8, 74)
TURN = (74, 92)
SIT = (92, 120)
CYCLES = 2.0


def pose_at(f):
    """Every joint's rotation in degrees and the root's place for frame f."""
    r = {k: [0.0, 0.0, 0.0] for k in J}
    r["shoulder_l"] = [0, -8, 0]
    r["shoulder_r"] = [0, 8, 0]
    loc = Vector(P0)
    th = TH_WALK
    if f <= WALK[0]:
        pass
    elif f <= WALK[1]:
        u = (f - WALK[0]) / (WALK[1] - WALK[0])
        s = smooth(u)
        loc = P0.lerp(P1, s)
        ph = 2 * math.pi * CYCLES * s
        amp = min(1.0, 4 * u, 4 * (1 - u)) if u < 1 else 0.0
        sw = math.sin(ph) * amp
        r["hip_l"][0], r["hip_r"][0] = -25 * sw, 25 * sw
        r["knee_l"][0] = 35 * max(0.0, math.sin(ph + math.pi / 2)) * amp
        r["knee_r"][0] = 35 * max(0.0, math.sin(ph - math.pi / 2)) * amp
        r["shoulder_l"][0], r["shoulder_r"][0] = 20 * sw, -20 * sw
        r["elbow_l"][0] = r["elbow_r"][0] = -12 * amp
        r["chest"][0] = 4 * amp
    elif f <= TURN[1]:
        u = smooth((f - TURN[0]) / (TURN[1] - TURN[0]))
        loc = Vector(P1)
        th = lerp(TH_WALK, TH_SEAT, u)
        st = math.sin(math.pi * 2 * u) * 10
        r["hip_l"][0], r["hip_r"][0] = -st, st
    else:
        th = TH_SEAT
        u = smooth((f - SIT[0]) / (SIT[1] - SIT[0]))
        loc = P1.lerp(PS, u)
        r["hip_l"][0] = r["hip_r"][0] = -90 * u
        r["knee_l"][0] = r["knee_r"][0] = 90 * u
        r["chest"][0] = 22 * math.sin(math.pi * u) + 4 * u
        r["neck"][0] = -10 * math.sin(math.pi * u)
        r["shoulder_l"] = [-38 * u, -8, 0]
        r["shoulder_r"] = [-38 * u, 8, 0]
        r["elbow_l"][0] = r["elbow_r"][0] = -45 * u
        if f > SIT[1]:
            r["chest"][0] += 1.0 * math.sin(2 * math.pi * (f - SIT[1]) / 48.0)  # breathing
    return loc, th, r


# --- the stand-in: one key a frame, linear, so every frame is exactly the planned pose
set_interp("LINEAR")
for f in range(F0, F1 + 1):
    loc, th, rots = pose_at(f)
    root.location = loc
    root.rotation_euler = (0, 0, math.radians(th))
    root.keyframe_insert("location", frame=f)
    root.keyframe_insert("rotation_euler", frame=f)
    for k, v in rots.items():
        if k == "root":
            continue
        J[k].rotation_euler = tuple(math.radians(a) for a in v)
        J[k].keyframe_insert("rotation_euler", frame=f)

# --- the camera: one push in, two keys, eased
set_interp("BEZIER")
C = SHOT["camera"]
cam.data.lens = SHOT["lens_mm"]
cam.data.sensor_fit = "HORIZONTAL"
cam.data.sensor_width = SHOT["sensor_mm"]
aim.location = C["aim"]
cam.location = C["start"]
cam.keyframe_insert("location", frame=F0)
cam.location = C["end"]
cam.keyframe_insert("location", frame=F1)
scene.camera = cam
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/previs.blend")

# --- measure every frame from the scene itself
act_meshes = [o for o in bpy.data.objects if o.name.startswith("ACT_standin_") and o.type == "MESH"]
head = bpy.data.objects["ACT_standin_head"]


def box(objs):
    xs, ys = [], []
    for o in objs:
        for c in o.bound_box:
            p = world_to_camera_view(scene, cam, o.matrix_world @ Vector(c))
            xs.append(p.x)
            ys.append(1 - p.y)
    return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


frames = []
for f in range(F0, F1 + 1):
    scene.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    mw = cam.matrix_world
    hb, bb = box([head]), box(act_meshes)
    hp = head.matrix_world.translation
    frames.append({
        "f": f, "t": round((f - F0) / SHOT["fps"], 4),
        "cam": [round(v, 4) for v in mw.translation],
        "matrix": [[round(v, 5) for v in row] for row in mw],
        "lens": cam.data.lens, "sensor": cam.data.sensor_width,
        "root": [round(v, 4) for v in root.matrix_world.translation],
        "head_box": hb, "body_box": bb,
        "head_dist_m": round((hp - mw.translation).length, 4),
        "body_h_frac": round(bb[3] - bb[1], 4),
        "body_cx": round((bb[0] + bb[2]) / 2, 4),
        "in_frame": hb[0] >= 0 and hb[1] >= 0 and hb[2] <= 1 and hb[3] <= 1,
    })

first, last = frames[0], frames[-1]
dolly = (Vector(last["cam"]) - Vector(first["cam"])).length
summary = {
    "frames": len(frames), "seconds": len(frames) / SHOT["fps"],
    "dolly_m": round(dolly, 3), "dolly_m_per_s": round(dolly / (len(frames) / SHOT["fps"]), 3),
    "dist_to_aim_start_m": round((Vector(C["aim"]) - Vector(first["cam"])).length, 3),
    "dist_to_aim_end_m": round((Vector(C["aim"]) - Vector(last["cam"])).length, 3),
    "head_in_frame_share": round(sum(fr["in_frame"] for fr in frames) / len(frames), 4),
    "body_box_first": first["body_box"], "body_box_last": last["body_box"],
    "walk_heading_deg": round(TH_WALK, 1),
}
json.dump({"schema": "t1.previs_camera.v1", "shot": SHOT["id"], "fps": SHOT["fps"], "summary": summary,
           "frames": frames}, open(f"{OUT}/camera.json", "w"), separators=(",", ":"))
print("SUMMARY", json.dumps(summary))
for f in (1, 8, 40, 74, 92, 106, 120, 144):
    fr = frames[f - F0]
    print("F", f, "cam", fr["cam"], "root", fr["root"], "body", fr["body_box"], "head", fr["head_box"])

# --- a top-down plan: her path and the camera path as small glowing beads (no words), not saved into previs.blend


def bead(loc, r, col, name):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=16, ring_count=8)
    o = bpy.context.active_object
    o.name = name
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*col, 1)
    em.inputs["Strength"].default_value = 6
    outn = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], outn.inputs[0])
    o.data.materials.append(m)


for f in range(F0, F1 + 1, 6):
    fr = frames[f - F0]
    bead((fr["cam"][0], fr["cam"][1], 3.0), 0.09 if f not in (F0,) else 0.16, (0.2, 0.8, 1.0), f"PLAN_cam_{f}")
    bead((fr["root"][0], fr["root"][1], 3.0), 0.07, (1.0, 0.7, 0.1), f"PLAN_her_{f}")
bead((last["cam"][0], last["cam"][1], 3.0), 0.16, (0.2, 0.8, 1.0), "PLAN_cam_end")
bead((C["aim"][0], C["aim"][1], 3.0), 0.06, (1.0, 1.0, 1.0), "PLAN_aim")
pd = bpy.data.cameras.new("PLAN")
pd.type = "ORTHO"
pd.ortho_scale = 20.0
pc = bpy.data.objects.new("PLAN", pd)
scene.collection.objects.link(pc)
pc.location = (0.5, -0.25, 40.0)
pc.rotation_euler = (0, 0, 0)
scene.camera = pc
scene.frame_set(F1)
scene.render.resolution_x, scene.render.resolution_y = 960, 540
scene.cycles.samples = 16
scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.2
scene.render.filepath = f"{OUT}/plan.png"
bpy.ops.render.render(write_still=True)
print("PLAN done")
