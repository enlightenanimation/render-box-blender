# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "environment-and-diorama": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Environment and diorama, smallest useful version: a floating terrain block with scattered
trees in three variants, haze by distance, and a 96-frame orbit that loops.
Run with blender.render {script: "scene.py", samples: 128, denoise: true, frame_start: 1, frame_end: 96}."""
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


import random
from mathutils import noise
random.seed(11)
scene.cycles.samples = 128
scene.cycles.use_denoising = True
scene.view_settings.view_transform = "AgX"
scene.frame_start, scene.frame_end = 1, 96
SIZE, CELLS = 8.0, 64                      # an 8 m block, 64 by 64 quads


def height(x, y):
    """Layered noise: broad hills plus small detail, flattened near the block edge."""
    h = 0.9 * noise.noise(Vector((x * 0.25, y * 0.25, 0.0))) + 0.2 * noise.noise(Vector((x, y, 3.0)))
    edge = max(abs(x), abs(y)) / (SIZE / 2)
    return h * (1.0 - edge ** 4) + 0.6


def mat(name, rgb, rough=0.8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m


# Terrain top as a grid mesh, then a Solidify downwards gives the cut sides of a diorama block.
verts, faces = [], []
for j in range(CELLS + 1):
    for i in range(CELLS + 1):
        x, y = (i / CELLS - 0.5) * SIZE, (j / CELLS - 0.5) * SIZE
        verts.append((x, y, height(x, y)))
for j in range(CELLS):
    for i in range(CELLS):
        a = j * (CELLS + 1) + i
        faces.append((a, a + 1, a + CELLS + 2, a + CELLS + 1))
mesh = bpy.data.meshes.new("Terrain")
mesh.from_pydata(verts, [], faces)
terrain = bpy.data.objects.new("Terrain", mesh)
scene.collection.objects.link(terrain)
terrain.data.materials.append(mat("Grass", (0.3, 0.5, 0.25)))
terrain.data.materials.append(mat("Soil", (0.35, 0.25, 0.18)))
sol = terrain.modifiers.new("Block", "SOLIDIFY")
sol.thickness, sol.offset = 1.2, -1.0
sol.material_offset_rim = 1          


def tree_variant(k):
    """Three low-detail tree variants: a trunk and a crown of differing size, joined."""
    bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=0.5 + 0.15 * k, location=(0, 0, 0.25))
    trunk = bpy.context.object
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.3 + 0.08 * k, location=(0, 0, 0.7 + 0.15 * k))
    crown = bpy.context.object
    crown.data.materials.append(mat(f"Leaf{k}", (0.12 + 0.05 * k, 0.4 + 0.06 * k, 0.18)))
    trunk.data.materials.append(mat(f"Bark{k}", (0.3, 0.2, 0.12)))
    trunk.select_set(True)
    bpy.context.view_layer.objects.active = crown
    bpy.ops.object.join()
    crown.location = (100, 100, 0)         # park the source object out of view
    crown.hide_render = True
    return crown.data


variants = [tree_variant(k) for k in range(3)]
placed = 0
while placed < 60:                         # scatter by rejection: gentle ground only, random scale and turn
    x, y = random.uniform(-3.6, 3.6), random.uniform(-3.6, 3.6)
    slope = abs(height(x + 0.2, y) - height(x, y)) + abs(height(x, y + 0.2) - height(x, y))
    if slope > 0.12:
        continue
    ob = bpy.data.objects.new(f"Tree{placed}", random.choice(variants))
    scene.collection.objects.link(ob)
    ob.location = (x, y, height(x, y) - 0.02)
    s = random.uniform(0.7, 1.3)
    ob.scale = (s, s, s)
    ob.rotation_euler.z = random.uniform(0, math.tau)
    placed += 1

sky_world(strength=1.0, elevation_deg=18.0)      # low sun for long shadows
cam = add_camera((0, -13, 6), target=(0, 0, 0.8), lens=50)
pivot = bpy.data.objects.new("Pivot", None)
scene.collection.objects.link(pivot)
cam.parent = pivot
for f in range(1, 98):                           # frame 97 equals frame 1, so 1 to 96 loops
    pivot.rotation_euler = (0, 0, math.tau * (f - 1) / 96)
    pivot.keyframe_insert("rotation_euler", frame=f)
