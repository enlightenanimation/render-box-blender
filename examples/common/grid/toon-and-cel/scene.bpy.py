# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "toon-and-cel": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
"""Toon and cel, first test: Route A cel material and an inverted-hull outline in Cycles.
Run with blender.render {script: "scene.py", samples: 16, denoise: false, resolution 512}."""
import bpy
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


LIGHT_DIR = Vector((0.5, -0.6, 0.65)).normalized()   # fixed "sun" the tones are computed against


def cel_material(name, lit, shade, step=0.5):
    """Route A: dot(normal, light) -> constant ramp -> emission. No lamp is needed."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")           # world-space Normal
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = LIGHT_DIR
    remap = nt.nodes.new("ShaderNodeMath")                # -1..1 -> 0..1
    remap.operation = "MULTIPLY_ADD"
    remap.inputs[1].default_value = 0.5
    remap.inputs[2].default_value = 0.5
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"            # the hard tone edge
    ramp.color_ramp.elements[0].color = (*shade, 1.0)
    ramp.color_ramp.elements[1].color = (*lit, 1.0)
    ramp.color_ramp.elements[1].position = step
    emit = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Normal"], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], remap.inputs[0])
    nt.links.new(remap.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def outline_material():
    """Black where the flipped hull faces the camera, transparent elsewhere."""
    mat = bpy.data.materials.new("Outline")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    black = nt.nodes.new("ShaderNodeEmission")
    black.inputs["Color"].default_value = (0, 0, 0, 1)
    clear = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Backfacing"], mix.inputs["Fac"])
    nt.links.new(black.outputs["Emission"], mix.inputs[1])
    nt.links.new(clear.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def add_hull(ob, width=0.03):
    """Inverted hull: a Solidify shell with flipped normals that uses material slot 1."""
    ob.data.materials.append(outline_material())
    mod = ob.modifiers.new("Outline", "SOLIDIFY")
    mod.thickness = width
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = 1
    mod.use_rim = False
    return mod


bpy.ops.mesh.primitive_cube_add(size=1.6, location=(-1.2, 0, 0.8))
cube = bpy.context.object
cube.data.materials.append(cel_material("CelRed", (0.9, 0.25, 0.2), (0.45, 0.1, 0.2)))
add_hull(cube)

bpy.ops.mesh.primitive_uv_sphere_add(radius=0.9, location=(1.2, 0, 0.9), segments=48, ring_count=24)
ball = bpy.context.object
bpy.ops.object.shade_smooth()
ball.data.materials.append(cel_material("CelBlue", (0.3, 0.6, 0.95), (0.12, 0.25, 0.55)))
add_hull(ball)

bpy.ops.mesh.primitive_plane_add(size=20)
bpy.context.object.data.materials.append(cel_material("Ground", (0.95, 0.93, 0.88), (0.95, 0.93, 0.88)))

add_camera((0, -7, 3), target=(0, 0, 0.8), lens=50)

scene.cycles.samples = 16
scene.cycles.max_bounces = 0                    # flat tones need no bounce light
scene.cycles.transparent_max_bounces = 8        # the hull needs transparency
scene.cycles.use_denoising = False
scene.view_settings.view_transform = "Standard" # AgX or Filmic would wash the chosen colours out
scene.world = bpy.data.worlds.new("World")      # black world: emission carries the picture
scene.world.color = (0, 0, 0)
