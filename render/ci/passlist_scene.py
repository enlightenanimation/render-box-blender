"""The pass list's fixture scene, built by Blender itself: 640x360, Cycles on the CPU, 8 samples, a fixed seed.

A cube moves and turns across frames 1 to N (linear keys, so every frame differs) above a plane whose material reads
the image ``//tex.png`` (the file next to the .blend), under one sun, seen by one camera. Nothing here reads the clock
or a random source, so the same Blender makes the same scene.

Two uses, one source:

- Make the fixture file (the doors workflow's ``passlist`` job, with the image's own Blender):
  ``blender -b --factory-startup -noaudio --python passlist_scene.py -- --save /tmp/fx/fixture.blend --frames 2400``
- As a ``script`` input of ``blender.render`` (no ``--save``): the scene is built in the worker and rendered there.
  ``tex.png`` is then read from the call's working folder when it is one of the call's inputs.
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default


FRAMES = int(arg("--frames", "2400"))
SAVE = arg("--save")

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 8
scene.cycles.seed = 0
scene.cycles.use_animated_seed = False
scene.cycles.use_denoising = False
scene.cycles.use_adaptive_sampling = False
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 640, 360, 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, FRAMES
if scene.world is None:
    scene.world = bpy.data.worlds.new("world")
try:
    scene.world.color = (0.3, 0.3, 0.3)
except AttributeError:
    pass


def material(name, rgba=None, image=None):
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True   # deprecated (always on) in Blender 5, required before it
    except (AttributeError, TypeError):
        pass
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    if rgba is not None:
        bsdf.inputs["Base Color"].default_value = rgba
    if image is not None:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = image
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


# The texture: //tex.png beside the saved .blend; in script mode the call's own tex.png when it has one.
image = bpy.data.images.new("tex", 8, 8)
image.source = "FILE"
image.filepath = "//tex.png" if SAVE or not os.path.exists("tex.png") else os.path.abspath("tex.png")

bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
plane = bpy.context.active_object
plane.name = "Plane"
plane.data.materials.append(material("plane", image=image))

bpy.ops.mesh.primitive_cube_add(size=1.5, location=(-3, 0, 1))
cube = bpy.context.active_object
cube.name = "Cube"
cube.data.materials.append(material("cube", rgba=(0.8, 0.8, 0.8, 1.0)))
bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
cube.location, cube.rotation_euler = (-3, 0, 1), (0, 0, 0)
cube.keyframe_insert("location", frame=1)
cube.keyframe_insert("rotation_euler", frame=1)
cube.location, cube.rotation_euler = (3, 0, 1), (0, 0, 6.2832 * max(1, FRAMES // 240))
cube.keyframe_insert("location", frame=FRAMES)
cube.keyframe_insert("rotation_euler", frame=FRAMES)

bpy.ops.object.light_add(type="SUN", location=(4, -4, 8))
bpy.context.active_object.data.energy = 3.0
bpy.ops.object.camera_add(location=(0, -9, 5))
camera = bpy.context.active_object
track = camera.constraints.new("TRACK_TO")
# Look at the plane's centre, so the cube crosses the frame and the plane fills its lower half.
track.target, track.track_axis, track.up_axis = plane, "TRACK_NEGATIVE_Z", "UP_Y"
scene.camera = camera
scene.frame_set(1)

if SAVE:
    bpy.ops.wm.save_as_mainfile(filepath=SAVE, compress=False, relative_remap=True)
    print("PASSLIST_SCENE saved", SAVE, "frames", FRAMES, flush=True)
