# SPDX-License-Identifier: GPL-3.0-or-later
"""``video.camera_solve``'s ``.blend``, inside Blender: the solved camera keyed on every frame and the points.

Run by ``worker/camera_solve.py`` (``tool_run.py video_camera_solve``), never by hand::

    blender -b --factory-startup -noaudio --python-exit-code 3 --python camera_solve_blend.py -- <spec.json>
    blender -b --factory-startup -noaudio --python-exit-code 3 --python camera_solve_blend.py -- plate <dir>

The second builds the CPU smoke's plate with a known camera (images/render_cpu.sh's fixture).

``spec.json``: ``out`` (the .blend to write), ``fps``, ``width``, ``height``, ``camera`` (``lens_mm``, ``shift_x``,
``shift_y`` on a 36 mm sensor fitted horizontally), ``keys`` (``frame`` and Blender's 4x4 ``matrix_world``) and
``points`` (positions). It uses Blender's Python API, so it is GPL-3.0-or-later (blender_repo/FILES)."""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

SENSOR_MM = 36.0


def build_blend(spec_path: str) -> None:
    spec = json.loads(Path(spec_path).read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    fps = float(spec["fps"])
    scene.render.fps, scene.render.fps_base = round(fps), round(fps) / fps if fps else 1.0
    scene.render.resolution_x, scene.render.resolution_y = int(spec["width"]), int(spec["height"])
    scene.render.resolution_percentage = 100
    data = bpy.data.cameras.new("solve_camera")
    data.sensor_fit, data.sensor_width = "HORIZONTAL", SENSOR_MM
    data.lens, data.shift_x, data.shift_y = (spec["camera"][k] for k in ("lens_mm", "shift_x", "shift_y"))
    camera = bpy.data.objects.new("solve_camera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    previous = None
    for key in spec["keys"]:
        matrix = Matrix(key["matrix_world"])
        camera.location = matrix.to_translation()
        # each frame's angles the nearest to the last frame's, so the curves never jump a whole turn between keys
        camera.rotation_euler = matrix.to_euler("XYZ", previous) if previous else matrix.to_euler("XYZ")
        previous = camera.rotation_euler.copy()
        frame = scene.frame_start + int(key["frame"])
        camera.keyframe_insert("location", frame=frame)
        camera.keyframe_insert("rotation_euler", frame=frame)
    scene.frame_end = scene.frame_start + max(int(k["frame"]) for k in spec["keys"])
    mesh = bpy.data.meshes.new("solve_points")
    mesh.from_pydata([tuple(p) for p in spec["points"]], [], [])
    scene.collection.objects.link(bpy.data.objects.new("solve_points", mesh))
    bpy.ops.wm.save_as_mainfile(filepath=spec["out"], compress=True)


def build_plate(out: str) -> None:
    """The CPU smoke's plate (images/render_cpu.sh): 48 Cycles frames, 640x360, of a 40-degree orbit around 16
    textured blocks on a 28 mm lens, as ``out/f000.png`` on, and the true camera in ``out/truth.json``."""
    rng = random.Random(7)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    def mat(name, scale, kind):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        tex = nt.nodes.new("ShaderNodeTexVoronoi" if kind else "ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (rng.random() * 0.3, rng.random() * 0.3, rng.random() * 0.3, 1)
        ramp.color_ramp.elements[1].color = (0.5 + rng.random() * 0.5, 0.5 + rng.random() * 0.5, 0.5 + rng.random() * 0.5, 1)
        nt.links.new(tex.outputs[0], ramp.inputs[0])
        nt.links.new(ramp.outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"])
        return m
    bpy.ops.mesh.primitive_plane_add(size=40)
    bpy.context.object.data.materials.append(mat("ground", 20, True))
    for i in range(16):
        a, r, s = rng.uniform(0, 2 * math.pi), rng.uniform(1.5, 7), rng.uniform(0.4, 1.1)
        bpy.ops.mesh.primitive_cube_add(size=2 * s, location=(r * math.cos(a), r * math.sin(a), s), rotation=(0, 0, rng.uniform(0, 3)))
        bpy.context.object.data.materials.append(mat(f"p{i}", rng.uniform(5, 14), i % 2))
    bpy.ops.object.light_add(type="SUN", rotation=(0.6, 0.2, 0.8))
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    scene.world = world
    data = bpy.data.cameras.new("cam")
    data.sensor_fit, data.sensor_width, data.lens = "HORIZONTAL", 36.0, 28.0
    cam = bpy.data.objects.new("cam", data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", 8, False
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 640, 360, 100
    scene.render.image_settings.file_format = "PNG"
    frames = []
    for i in range(48):
        a = -math.pi / 2 + math.radians(40) * i / 47
        eye = Vector((8 * math.cos(a), 8 * math.sin(a), 2.5))
        cam.location = eye
        cam.rotation_euler = (Vector((0, 0, 0.5)) - eye).to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        scene.render.filepath = f"{out}/f{i:03d}.png"
        bpy.ops.render.render(write_still=True)
        frames.append([list(r) for r in cam.matrix_world])
    json.dump({"fx_px": 28.0 / 36.0 * 640, "frames": frames}, open(f"{out}/truth.json", "w"))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    build_plate(args[1]) if args[:1] == ["plate"] else build_blend(args[0])
