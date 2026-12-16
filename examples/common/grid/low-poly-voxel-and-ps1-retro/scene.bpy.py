# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "low-poly-voxel-and-ps1-retro": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Low poly, voxel and PS1 retro, first test: flat shading, nearest-neighbour texture,
camera-space vertex snap, 320 by 240, 48-frame orbit.
Run with blender.render {script: "scene.py", samples: 4, denoise: false, resolution_x: 320, resolution_y: 240, frame_start: 1, frame_end: 48}."""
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


scene.render.resolution_x, scene.render.resolution_y = 320, 240
scene.cycles.samples = 4
scene.cycles.use_denoising = False
scene.cycles.filter_width = 0.01          # near-box pixel filter: crisp pixels
scene.view_settings.view_transform = "Standard"
scene.frame_start, scene.frame_end = 1, 48


def checker_image(n=64, cell=8):
    """A 64 px two-colour checker made in memory, so the test needs no input file."""
    img = bpy.data.images.new("Checker", n, n)
    px = []
    for y in range(n):
        for x in range(n):
            on = ((x // cell) + (y // cell)) % 2
            px += [0.85, 0.3, 0.2, 1.0] if on else [0.95, 0.85, 0.4, 1.0]
    img.pixels = px
    return img


def unlit_texture_material(img):
    mat = bpy.data.materials.new("PS1")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"         # square texels
    emit = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tex.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def snap_group(step=0.04):
    """Geometry Nodes: object space -> camera space, snap, and back (the PS1 wobble)."""
    ng = bpy.data.node_groups.new("CameraSnap", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = ng.nodes
    gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    pos = n.new("GeometryNodeInputPosition")
    cam = n.new("GeometryNodeInputActiveCamera")
    info = n.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"     # camera transform in this object's space
    inv = n.new("FunctionNodeInvertMatrix")
    to_cam = n.new("FunctionNodeTransformPoint")
    snap = n.new("ShaderNodeVectorMath")
    snap.operation = "SNAP"
    snap.inputs[1].default_value = (step, step, step)
    back = n.new("FunctionNodeTransformPoint")
    setp = n.new("GeometryNodeSetPosition")
    L = ng.links.new
    L(cam.outputs[0], info.inputs[0])                      # Active Camera -> Object
    L(info.outputs["Transform"], inv.inputs[0])
    L(pos.outputs[0], to_cam.inputs["Vector"])
    L(inv.outputs[0], to_cam.inputs["Transform"])
    L(to_cam.outputs[0], snap.inputs[0])
    L(snap.outputs[0], back.inputs["Vector"])
    L(info.outputs["Transform"], back.inputs["Transform"])
    L(gin.outputs[0], setp.inputs["Geometry"])
    L(back.outputs[0], setp.inputs["Position"])
    L(setp.outputs[0], gout.inputs[0])
    return ng


mat = unlit_texture_material(checker_image())
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(0, 0, 1.0))  # 320 triangles
prop = bpy.context.object
bpy.ops.object.shade_flat()               # object-mode operator; mesh.shade_flat does not exist
prop.data.materials.append(mat)
bpy.ops.mesh.primitive_plane_add(size=6)
floor = bpy.context.object
floor.data.materials.append(mat)

cam = add_camera((0, -5, 2.2), target=(0, 0, 0.9), lens=35)
group = snap_group()
for ob in (prop, floor):                  # the snap goes last in each stack
    mod = ob.modifiers.new("Snap", "NODES")
    mod.node_group = group

# Orbit: parent the camera to an empty and key one full turn. Frame 49 would equal frame 1.
pivot = bpy.data.objects.new("Pivot", None)
scene.collection.objects.link(pivot)
cam.parent = pivot
for f in range(1, 50):                    # one key per frame avoids any F-curve API
    pivot.rotation_euler = (0, 0, math.tau * (f - 1) / 48)
    pivot.keyframe_insert("rotation_euler", frame=f)

scene.world = bpy.data.worlds.new("World")
scene.world.color = (0.05, 0.05, 0.08)
