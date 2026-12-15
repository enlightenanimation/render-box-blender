# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "architecture-and-interior-walkthrough": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Architecture and interior walkthrough, smallest useful version:
one room built from plan.json, lit through its window, a three-point camera walk.
Run with blender.render {script: "build_room.py", samples: 256, denoise: true, frame_start: 1, frame_end: 72}."""
import bpy, math
from mathutils import Vector

# Start from an empty scene without touching what the operation set on the scene itself.
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"          # blender.render draws with Cycles only today
scene.render.resolution_x = 512         # the operation's own parameters set these too
scene.render.resolution_y = 512


def look_at(ob, target=(0.0, 0.0, 0.0)):
    """Point an object's -Z axis (a camera's view) at a world position."""
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_camera(loc, target=(0, 0, 0), lens=50.0):
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(cam)
    cam.location = loc
    cam.data.lens = lens
    look_at(cam, target)
    scene.camera = cam
    return cam



def sky_world(strength=1.0, elevation_deg=35.0, rotation_deg=140.0):
    """Physical sky as the world. In 5.3 the types are SINGLE_SCATTERING and MULTIPLE_SCATTERING."""
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    nt = world.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_elevation = math.radians(elevation_deg)
    sky.sun_rotation = math.radians(rotation_deg)
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = strength
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    scene.world = world
    return world


import json, os
PLAN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "plan.json")))  # unverified: that inputs sit beside the script on the worker
H_WALL, T = PLAN["wall_height"], PLAN["wall_thickness"]
room = PLAN["rooms"][0]
W, D = room["w"], room["d"]
scene.cycles.samples = 256
scene.cycles.use_denoising = True
scene.cycles.transmission_bounces = 8
scene.view_settings.view_transform = "AgX"
scene.render.resolution_x, scene.render.resolution_y = 512, 288
scene.frame_start, scene.frame_end = 1, 72


def mat(name, rgb, rough=0.6):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m


def box(name, size, centre, material):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=centre)
    ob = bpy.context.object
    ob.name, ob.scale = name, size
    bpy.ops.object.transform_apply(scale=True)
    ob.data.materials.append(material)
    return ob


WALL, FLOOR = mat("Wall", (0.9, 0.88, 0.84)), mat("Floor", (0.45, 0.33, 0.24), 0.4)
box("Floor", (W, D, 0.1), (W / 2, D / 2, -0.05), FLOOR)
box("Ceiling", (W, D, 0.1), (W / 2, D / 2, H_WALL + 0.05), WALL)
walls = {
    "south": box("Wall_south", (W, T, H_WALL), (W / 2, -T / 2, H_WALL / 2), WALL),
    "north": box("Wall_north", (W, T, H_WALL), (W / 2, D + T / 2, H_WALL / 2), WALL),
    "west": box("Wall_west", (T, D, H_WALL), (-T / 2, D / 2, H_WALL / 2), WALL),
    "east": box("Wall_east", (T, D, H_WALL), (W + T / 2, D / 2, H_WALL / 2), WALL),
}

# Openings are real holes: a Boolean difference per opening, so daylight enters through them.
for i, o in enumerate(PLAN["openings"]):
    along_x = o["wall"] in ("south", "north")
    mid = o["offset"] + o["width"] / 2
    z = o["sill"] + o["height"] / 2
    if along_x:
        y = -T / 2 if o["wall"] == "south" else D + T / 2
        cutter = box(f"Cut{i}", (o["width"], T * 3, o["height"]), (mid, y, z), WALL)
    else:
        x = -T / 2 if o["wall"] == "west" else W + T / 2
        cutter = box(f"Cut{i}", (T * 3, o["width"], o["height"]), (x, mid, z), WALL)
    cutter.hide_render = True
    cutter.display_type = "WIRE"
    b = walls[o["wall"]].modifiers.new(f"Opening{i}", "BOOLEAN")
    b.operation, b.object = "DIFFERENCE", cutter

sky_world(strength=1.0, elevation_deg=PLAN["sun"]["elevation_deg"], rotation_deg=PLAN["sun"]["azimuth_deg"])

# Camera: level, 20 mm, walking the path at about 0.6 m per second (24 fps, 72 frames).
cam = add_camera(PLAN["camera_path"][0], target=PLAN["look_at"], lens=20)
path = [Vector(p) for p in PLAN["camera_path"]]
for f in range(1, 73):
    t = (f - 1) / 71 * (len(path) - 1)
    i = min(int(t), len(path) - 2)
    cam.location = path[i].lerp(path[i + 1], t - i)
    look_at(cam, PLAN["look_at"])
    cam.rotation_euler.y = 0.0                 # no roll: verticals stay vertical only if the camera is level
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)
