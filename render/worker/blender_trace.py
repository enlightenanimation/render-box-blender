"""``blender.render``'s object log (``trace: true``): what the scene draws, frame by frame, as ``render.trace.v1``.

Blender runs this after the scene rule (``blender_scene.py``) and before it renders, so it reads the patched frame range
and resolution: it steps every frame of the range, and for each object that renders (meshes, curves, text, surfaces,
metaballs, point clouds, volumes, grease pencil) projects its evaluated bounding box through the scene camera. An
object wholly behind the camera or outside its view is logged ``culled`` (``measure.trace`` skips it); the rest carry
their on-screen box in pixels (y down), clipped to the frame, their type, the base colour of their first material
(the Principled BSDF's Base Color, else the material's viewport colour, else the object colour), a text object's
body and its world position. The camera's position is logged each frame. A scene that sets ``scene["trace_ground"]``
(a height) or ``scene["trace_set"]`` (``[[xmin, ymin, zmin], [xmax, ymax, zmax]]``) declares them for the camera
checks. Writes ``out/trace.json``; the frame the render starts on is set back before Blender renders.

Run as ``blender -b ... --python blender_scene.py --python blender_trace.py -a``: Blender's own Python (``bpy``,
``mathutils``, ``bpy_extras``), nothing else. The pure parts (``project_box``, ``frame_doc``) take plain numbers so the
contract tests run them without Blender.
"""
from __future__ import annotations

import json
import os
from typing import Any, Iterable, Sequence

SCHEMA = "render.trace.v1"
OUT = os.path.join("out", "trace.json")
#: Object types that render something; cameras, lights, empties, armatures and probes draw nothing of their own.
DRAWN = frozenset({"MESH", "CURVE", "CURVES", "FONT", "SURFACE", "META", "POINTCLOUD", "VOLUME", "GPENCIL", "GREASEPENCIL"})
#: The most frames one call logs (an item renders at most 48).
FRAMES_MAX = 4096


def project_box(points: Iterable[Sequence[float]], width: float, height: float) -> tuple[list[float] | None, bool]:
    """A box's corners in camera view space (``world_to_camera_view``: x and y 0..1 from the bottom left, z the depth
    in front of the camera) to ``([x, y, w, h] in pixels from the top left, clipped to the frame, culled)``. Culled
    means no corner is in front of the camera or the box lies wholly outside the frame."""
    front = [(float(p[0]), float(p[1])) for p in points if float(p[2]) > 0]
    if not front:
        return None, True
    xs, ys = [p[0] for p in front], [1.0 - p[1] for p in front]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x1 < 0 or y1 < 0 or x0 > 1 or y0 > 1:
        return None, True
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)
    return [round(x0 * width, 2), round(y0 * height, 2), round((x1 - x0) * width, 2), round((y1 - y0) * height, 2)], False


def hex_colour(rgba: Sequence[float] | None) -> str | None:
    if rgba is None:
        return None
    return "#" + "".join(f"{max(0, min(255, round(float(c) * 255))):02x}" for c in list(rgba)[:3])


def frame_doc(frame: int, fps: float, camera: Sequence[float] | None, elements: list[dict[str, Any]]) -> dict[str, Any]:
    return {"t": round(frame / fps, 6), "frame": frame,
            **({"camera": {"pos": [round(float(v), 5) for v in camera]}} if camera is not None else {}),
            "elements": elements}


def trace_doc(width: int, height: int, fps: float, frames: list[dict[str, Any]], ground: Any = None,
              bounds: Any = None) -> dict[str, Any]:
    doc: dict[str, Any] = {"schema": SCHEMA, "engine": "blender", "width": width, "height": height, "fps": fps,
                           "up": "z", "frames": frames}
    if isinstance(ground, (int, float)):
        doc["ground"] = float(ground)
    if isinstance(bounds, (list, tuple)) and len(bounds) == 2 and all(len(b) == 3 for b in bounds):
        doc["set"] = {"min": [float(v) for v in bounds[0]], "max": [float(v) for v in bounds[1]]}
    return doc


def _base_colour(ob: Any) -> str | None:
    material = ob.active_material if hasattr(ob, "active_material") else None
    if material is not None:
        tree = material.node_tree if getattr(material, "use_nodes", False) else None
        for node in (tree.nodes if tree else ()):
            if node.type == "BSDF_PRINCIPLED":
                socket = node.inputs.get("Base Color")
                if socket is not None and not socket.is_linked:
                    return hex_colour(socket.default_value)
        return hex_colour(material.diffuse_color)
    return hex_colour(getattr(ob, "color", None))


def snapshot(bpy: Any, scene: Any, width: int, height: int, fps: float) -> dict[str, Any]:
    from bpy_extras.object_utils import world_to_camera_view  # noqa: PLC0415 - Blender's own module
    from mathutils import Vector  # noqa: PLC0415

    cam = scene.camera
    depsgraph = bpy.context.evaluated_depsgraph_get()
    elements = []
    for ob in scene.objects:
        if ob.type not in DRAWN or ob.hide_render:
            continue
        ev = ob.evaluated_get(depsgraph)
        corners = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
        box, culled = (project_box([world_to_camera_view(scene, cam, p) for p in corners], width, height)
                       if cam is not None else (None, True))
        row: dict[str, Any] = {"id": ob.name, "kind": "text" if ob.type == "FONT" else "box", "type": ob.type.lower(),
                               "color": _base_colour(ob),
                               "world": [round(float(v), 5) for v in ev.matrix_world.translation]}
        if ob.type == "FONT":
            row["text"] = ob.data.body
        if culled:
            row["culled"] = True
        else:
            row["box"] = box
            if ob.type == "FONT":
                row["font_px"] = box[3]
        elements.append(row)
    camera = list(cam.matrix_world.translation) if cam is not None else None
    return frame_doc(scene.frame_current, fps, camera, elements)


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module

    scene = bpy.context.scene
    render = scene.render
    scale = render.resolution_percentage / 100.0
    width, height = round(render.resolution_x * scale), round(render.resolution_y * scale)
    fps = render.fps / (render.fps_base or 1.0)
    start, end = scene.frame_start, scene.frame_end
    frames = []
    for frame in range(start, min(end, start + FRAMES_MAX - 1) + 1):
        scene.frame_set(frame)
        frames.append(snapshot(bpy, scene, width, height, fps))
    scene.frame_set(start)
    doc = trace_doc(width, height, fps, frames, scene.get("trace_ground"),
                    [list(v) for v in scene["trace_set"]] if "trace_set" in scene else None)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if os.path.exists(OUT):
        raise RuntimeError("out/trace.json is already there: an input may not claim an output's name")
    with open(OUT, "w") as handle:
        json.dump(doc, handle, sort_keys=True, separators=(",", ":"))


if __name__ == "__main__":
    main()
