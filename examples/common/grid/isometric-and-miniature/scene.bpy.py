# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "isometric-and-miniature": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Isometric and miniature, first test: a block base and a small house under an orthographic camera.
Run with blender.render {script: "scene.py", samples: 64, resolution 512}."""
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


scene.cycles.samples = 64
scene.view_settings.view_transform = "Standard"


def flat(name, rgb, rough=0.7):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return mat


def box(name, size, loc, mat, bevel=0.03):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = size
    bpy.ops.object.transform_apply(scale=True)
    m = ob.modifiers.new("Bevel", "BEVEL")
    m.width, m.segments = bevel, 2
    ob.data.materials.append(mat)
    return ob


base = box("Base", (4.0, 4.0, 0.6), (0, 0, -0.3), flat("Soil", (0.45, 0.32, 0.22)), bevel=0.05)
grass = box("Grass", (4.0, 4.0, 0.08), (0, 0, 0.04), flat("Grass", (0.45, 0.7, 0.35)))
house = box("House", (1.4, 1.2, 1.0), (0.3, 0.2, 0.58), flat("Wall", (0.95, 0.9, 0.8)))
roof = box("Roof", (1.6, 1.4, 0.25), (0.3, 0.2, 1.2), flat("Roof", (0.8, 0.3, 0.25)))
tree = box("Tree", (0.5, 0.5, 0.9), (-1.2, -1.0, 0.53), flat("Leaf", (0.25, 0.5, 0.3)), bevel=0.1)

# True isometric: rotation X 54.736 degrees, Z 45 degrees. Use X = 60 for 2 to 1 game tiles.
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(cam)
cam.data.type = "ORTHO"
cam.data.ortho_scale = 8.0                       # scene width in metres that fills the frame
cam.rotation_euler = (math.radians(54.736), 0.0, math.radians(45.0))
# Place the camera 20 m back along its own view axis from the scene centre.
back = cam.rotation_euler.to_matrix() @ Vector((0.0, 0.0, 20.0))
cam.location = Vector((0.0, 0.0, 0.4)) + back
scene.camera = cam

# Miniature read: a narrow focus band on the house.
cam.data.dof.use_dof = True
cam.data.dof.focus_object = house
cam.data.dof.aperture_fstop = 0.4                # unverified: the f-stop that gives a visible band with an orthographic camera

sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
scene.collection.objects.link(sun)
sun.data.energy = 3.0
sun.data.angle = math.radians(8.0)               # soft-edged shadows
sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
scene.world = bpy.data.worlds.new("World")
scene.world.color = (0.75, 0.82, 0.9)
