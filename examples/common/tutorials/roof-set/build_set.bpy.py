# Rooftop set for the Render Box tutorials: clay blocking, a 1.7 m jointed stand-in, one camera, dusk light.
# Run: blender -b --factory-startup -P build_set.bpy.py -- <variant> <outdir>
#   variant "set": stand-in waiting at the stair hut; "pose": stand-in mid dance step beside the chair.
import sys, math, random
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
VARIANT = argv[0] if argv else "set"
OUT = argv[1] if len(argv) > 1 else "out"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"

CLAY = bpy.data.materials.new("clay")
CLAY.use_nodes = True
bsdf = CLAY.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.40, 0.40, 0.40, 1)
bsdf.inputs["Roughness"].default_value = 0.6


def coll(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


C_SET, C_PROPS, C_ACT, C_CAM, C_LGT = (coll(n) for n in ("01_SET", "02_PROPS", "03_ACTORS", "04_CAMERAS", "05_LIGHTS"))


def place(obj, c, name):
    obj.name = name
    for u in obj.users_collection:
        u.objects.unlink(obj)
    c.objects.link(obj)
    if obj.type == "MESH":
        obj.data.materials.append(CLAY)
    return obj


def box(c, name, size, loc, rot_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.scale = size
    o.rotation_euler[2] = rot_z
    return place(o, c, name)


def cyl(c, name, r, h, loc):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=loc, vertices=32)
    return place(bpy.context.active_object, c, name)


# --- set: roof slab, parapet, stair hut, water tank, skyline (origin = roof centre, Z up, metres)
box(C_SET, "SET_roof", (16, 12, 0.3), (0, 0, -0.15))
box(C_SET, "SET_parapet_back", (16, 0.25, 0.9), (0, 5.0, 0.45))
box(C_SET, "SET_parapet_left", (0.25, 12, 0.9), (-8.0, -1.0, 0.45))
box(C_SET, "SET_stair_hut", (2.4, 2.0, 2.6), (5.2, 2.6, 1.3))
cyl(C_SET, "SET_tank", 1.1, 2.2, (-5.0, 3.4, 2.6))
for i, (x, y) in enumerate(((-5.7, 2.7), (-4.3, 2.7), (-5.7, 4.1), (-4.3, 4.1))):
    cyl(C_SET, f"SET_tank_leg_{i}", 0.06, 1.5, (x, y, 0.75))
rnd = random.Random(7)
for i in range(140):  # the city lies below and far off: the roof is on a tall building
    w, d = rnd.uniform(10, 30), rnd.uniform(10, 30)
    top = rnd.uniform(-45, 4)
    x = rnd.uniform(-420, 420)
    y = rnd.uniform(90, 650)
    box(C_SET, f"SET_city_{i:03d}", (w, d, 200), (x, y, top - 100))

# --- props: a plain wooden chair near the parapet, facing the camera (-Y)
CH = (0.9, 3.4)
box(C_PROPS, "PRP_chair_seat", (0.46, 0.44, 0.05), (CH[0], CH[1], 0.45))
for i, (dx, dy) in enumerate(((-0.2, -0.19), (0.2, -0.19), (-0.2, 0.19), (0.2, 0.19))):
    box(C_PROPS, f"PRP_chair_leg_{i}", (0.04, 0.04, 0.45), (CH[0] + dx, CH[1] + dy, 0.225))
box(C_PROPS, "PRP_chair_back", (0.46, 0.04, 0.45), (CH[0], CH[1] + 0.21, 0.72))

# --- the stand-in: a 1.7 m jointed mannequin; every limb hangs from an empty at its joint so it can be posed
JOINTS = {}


def joint(name, parent, loc):
    e = bpy.data.objects.new(f"ACT_standin_{name}", None)
    C_ACT.objects.link(e)
    e.empty_display_size = 0.05
    if parent is not None:
        e.parent = JOINTS[parent]
    e.location = loc
    JOINTS[name] = e
    return e


def limb(name, jname, length, r):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=length, location=(0, 0, -length / 2), vertices=16)
    o = place(bpy.context.active_object, C_ACT, f"ACT_standin_{name}")
    o.parent = JOINTS[jname]
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r * 1.1, location=(0, 0, 0), segments=16, ring_count=8)
    s = place(bpy.context.active_object, C_ACT, f"ACT_standin_{name}_joint")
    s.parent = JOINTS[jname]
    return o


root = joint("root", None, (0, 0, 0))
joint("pelvis", "root", (0, 0, 0.95))
joint("chest", "pelvis", (0, 0, 0))
bpy.ops.mesh.primitive_cylinder_add(radius=0.15, depth=0.5, location=(0, 0, 0.25), vertices=16)
torso = place(bpy.context.active_object, C_ACT, "ACT_standin_torso")
torso.parent = JOINTS["chest"]
torso.scale = (1.0, 0.65, 1.0)
joint("neck", "chest", (0, 0, 0.52))
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, location=(0, 0, 0.12), segments=24, ring_count=12)
head = place(bpy.context.active_object, C_ACT, "ACT_standin_head")
head.parent = JOINTS["neck"]
bpy.ops.mesh.primitive_cone_add(radius1=0.03, depth=0.08, location=(0, -0.12, 0.12), rotation=(math.radians(90), 0, 0))
nose = place(bpy.context.active_object, C_ACT, "ACT_standin_facing")  # a geometry arrow for facing, no text
nose.parent = JOINTS["neck"]
for side, sx in (("l", 1), ("r", -1)):
    joint(f"shoulder_{side}", "chest", (0.21 * sx, 0, 0.46))
    limb(f"upper_arm_{side}", f"shoulder_{side}", 0.30, 0.045)
    joint(f"elbow_{side}", f"shoulder_{side}", (0, 0, -0.30))
    limb(f"forearm_{side}", f"elbow_{side}", 0.28, 0.04)
    joint(f"hip_{side}", "pelvis", (0.10 * sx, 0, 0))
    limb(f"thigh_{side}", f"hip_{side}", 0.45, 0.07)
    joint(f"knee_{side}", f"hip_{side}", (0, 0, -0.45))
    limb(f"shin_{side}", f"knee_{side}", 0.45, 0.055)
    box(C_ACT, f"ACT_standin_foot_{side}", (0.09, 0.22, 0.05), (0, -0.06, -0.47)).parent = JOINTS[f"knee_{side}"]


def pose(**deg):
    """pose(shoulder_l=(x, y, z), ...): joint rotations in degrees."""
    for k, v in deg.items():
        JOINTS[k].rotation_euler = tuple(math.radians(a) for a in v)


if VARIANT == "pose":
    root.location = (-0.6, 2.6, 0)
    root.rotation_euler = (0, 0, math.radians(-15))
    pose(hip_l=(-70, 0, 0), knee_l=(85, 0, 0), hip_r=(8, 0, 0),
         shoulder_l=(0, -115, 0), elbow_l=(0, -20, 0), shoulder_r=(0, 100, 0), elbow_r=(0, 35, 0),
         chest=(0, 8, 0), neck=(0, -10, 0))
else:
    root.location = (3.3, 1.4, 0)
    root.rotation_euler = (0, 0, math.radians(-50))
    pose(shoulder_l=(0, -8, 0), shoulder_r=(0, 8, 0))

# --- camera: 35 mm, eye level, looking at the chair
cam_data = bpy.data.cameras.new("CAM_S01")
cam_data.lens = 35
cam_data.sensor_fit = "HORIZONTAL"
cam_data.sensor_width = 36
cam = bpy.data.objects.new("CAM_S01", cam_data)
C_CAM.objects.link(cam)
cam.location = (-0.4, -5.2, 1.5)
target = bpy.data.objects.new("CAM_S01_target", None)
C_CAM.objects.link(target)
target.location = (0.9, 3.2, 1.0)
tc = cam.constraints.new("TRACK_TO")
tc.target = target
scene.camera = cam

# --- light: low warm sun from the left, cool sky
sun_data = bpy.data.lights.new("LGT_sun", "SUN")
sun_data.energy = 3.0
sun_data.color = (1.0, 0.62, 0.38)
sun_data.angle = math.radians(3)
sun = bpy.data.objects.new("LGT_sun", sun_data)
C_LGT.objects.link(sun)
sun.rotation_euler = (math.radians(80), 0, math.radians(-115))
world = bpy.data.worlds.new("dusk")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.28, 0.34, 0.52, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, 144
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = f"{OUT}/look_{VARIANT}.png"
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/set_{VARIANT}.blend")
bpy.ops.render.render(write_still=True)
