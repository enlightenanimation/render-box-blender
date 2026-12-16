# SPDX-License-Identifier: GPL-3.0-or-later
# blender.lineart_svg: a scene's visible lines (silhouettes, creases, material borders, intersections) drawn by
# Blender's Line Art from the scene camera into Grease Pencil, baked, and exported as SVG paths, for plotters, vector
# drawings and engraving looks. Runs inside Blender (render-box-blender); needs no extension.
#   blender -b <scene.blend> --python blender_lineart.py -- <frame> <crease_deg> <out folder>
import math
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.lineart_facts.v1"


def count_paths(svg_text):
    """The drawn paths and polylines in an SVG's text."""
    return len(re.findall(r"<(?:path|polyline|polygon)\b", svg_text))


def drawn_frame(frame, current):
    """The frame Line Art draws: the one asked for, or the scene's current frame when none was (-1). 14 Dec 2026:
    the default -1 was set as the frame itself, the bake wrote the scene's range and the export of frame -1 was empty."""
    return int(current) if int(frame) < 0 else int(frame)


def work(frame, crease_deg, out):
    started = time.time()
    scene = bpy.context.scene
    if scene.camera is None:
        raise bl.Blocked("NO_CAMERA", "the scene has no camera: Line Art draws what the scene camera sees")
    if not bl.meshes(list(scene.objects)):
        raise bl.Blocked("NO_MESHES", "the scene has no meshes to draw lines from")
    frame = drawn_frame(frame, scene.frame_current)
    # The bake writes every frame of the scene's range: the range is this one frame (in memory only), so one is baked.
    scene.frame_end = max(scene.frame_end, frame)
    scene.frame_start = frame
    scene.frame_end = frame
    scene.frame_set(frame)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.object.grease_pencil_add(type="LINEART_SCENE")
    art = bpy.context.active_object
    for mod in art.modifiers:
        if mod.type == "LINEART":
            mod.use_crease = True
            mod.crease_threshold = math.radians(float(crease_deg))
    bpy.ops.object.lineart_bake_strokes()
    path = os.path.join(out, "lines.svg")
    bpy.ops.wm.grease_pencil_export_svg(filepath=path, selected_object_type="ACTIVE", use_fill=False,
                                        use_uniform_width=True, frame_mode="ACTIVE")
    if not os.path.isfile(path):
        raise bl.Blocked("LINEART_EXPORT", "Blender wrote no SVG")
    with open(path, encoding="utf-8") as handle:
        paths = count_paths(handle.read())
    if not paths:
        raise bl.Blocked("LINEART_EMPTY", "Line Art drew no lines: is anything in front of the camera?")
    return {"frame": int(frame), "crease_deg": float(crease_deg), "paths": paths, "camera": scene.camera.name,
            "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    FRAME, CREASE, OUT = sys.argv[sys.argv.index("--") + 1:][:3]
    bl.main(lambda: work(FRAME, CREASE, OUT), OUT, SCHEMA)
