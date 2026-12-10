"""The bake's check that a session render draws a changed file (Bell, 10 Dec 2026: a world writer's render loads the
head's changed files before it draws). Run in the image's Blender, ``blender -b --factory-startup --python
session_reload_check.py -- <folder>``: ``session_blender.render_one`` draws a plane textured from ``<folder>/tex.png``
red, then, after the file turns blue on disk and the call names it in ``reload``, blue, and names the image it
reloaded. Exits non-zero with the reason otherwise. Blender Python, so GPL-3.0-or-later (render-box-blender)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import session_blender  # noqa: E402

ROOT = sys.argv[sys.argv.index("--") + 1]
TEX = os.path.join(ROOT, "tex.png")


def paint(rgb):
    img = bpy.data.images.new("paint", 8, 8)
    img.pixels = [*rgb, 1.0] * 64
    img.filepath_raw, img.file_format = TEX, "PNG"
    img.save()
    bpy.data.images.remove(img)


def mean(frame):
    img = bpy.data.images.load(frame)
    px = list(img.pixels)
    bpy.data.images.remove(img)
    return [sum(px[c::4]) / (len(px) // 4) for c in range(3)]


bpy.ops.wm.read_factory_settings(use_empty=True)
paint((0.9, 0.05, 0.05))
bpy.ops.mesh.primitive_plane_add(size=2)
mat = bpy.data.materials.new("tex")
mat.use_nodes = True
nodes, links = mat.node_tree.nodes, mat.node_tree.links
nodes.clear()
tex, emit, out = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeOutputMaterial")
tex.image = bpy.data.images.load(TEX)
links.new(tex.outputs["Color"], emit.inputs["Color"])
links.new(emit.outputs["Emission"], out.inputs["Surface"])
bpy.context.object.data.materials.append(mat)
bpy.ops.object.camera_add(location=(0, 0, 3))
cam = bpy.context.object
cam.data.type, cam.data.ortho_scale = "ORTHO", 1.5
bpy.context.scene.camera = cam
session_blender.hold_render_data(bpy)   # as a session holds the scene: the reload must beat Cycles' persistent data
patch = {"engine": "CYCLES", "samples": 4, "resolution_x": 64, "resolution_y": 64, "frame_start": 1, "frame_end": 1}
red = session_blender.render_one(bpy, {"seq": 1, "patch": patch, "max_samples": 4, "out": ROOT + "/r1", "max_frames": 1}, "cpu")
paint((0.05, 0.05, 0.9))
blue = session_blender.render_one(bpy, {"seq": 2, "patch": patch, "max_samples": 4, "out": ROOT + "/r2", "max_frames": 1,
                                        "reload": [TEX]}, "cpu")
if not (red.get("ok") and blue.get("ok")):
    sys.exit(f"render_one failed: {red.get('error')} / {blue.get('error')}")
a, b = mean(ROOT + "/r1/frame_0001.png"), mean(ROOT + "/r2/frame_0001.png")
if not (a[0] > a[2] and b[2] > b[0]) or not blue.get("reloaded"):
    sys.exit(f"the session render did not draw the reloaded file: {a} -> {b}, reloaded {blue.get('reloaded')}")
print("session reload: mean rgb red", [round(v, 3) for v in a], "then blue", [round(v, 3) for v in b], "reloaded",
      blue["reloaded"], "persistent data held")
