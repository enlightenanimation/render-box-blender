"""``blender.render``'s passes (``passes: true``): each frame's depth and object ids beside its colour, and the camera.

Blender runs this after the scene rule (``blender_scene.py``) and before it renders, so it reads the patched frame
range, resolution and engine (always Cycles). It turns on the view layer's Z and Object Index passes, numbers the
objects, wires the compositor to write two files a frame beside ``out/frame_NNNN``, and writes ``out/passes.json``
(``render.passes.v1``) before the first frame renders:

* ``out/depth_NNNN.exr``: one float32 channel, Cycles' Z pass: the distance from the camera's plane along its view
  axis (OpenCV's camera z), in scene units (metres at the default unit scale), not the distance along the ray. Where
  no surface is hit Cycles writes ``DEPTH_BACKGROUND`` (1e10): a reader treats any value at or above ``DEPTH_NONE``
  (1e9) as no depth.
* ``out/object_id_NNNN.png``: 16-bit grey, each pixel the index of the frontmost object (0 where nothing is hit).
  Every object that renders (``blender_trace.DRAWN``'s types, not hidden from render) is numbered 1..N in the order
  of its name (Python's string order); the file's own ``pass_index`` values are replaced, and every other object gets
  0. Instances drawn by an object (collection instances, particles, geometry-node instances) carry its index.
* ``out/passes.json``: the size, the depth convention, the objects, and per frame its three file names, the camera's
  intrinsics (fx, fy, cx, cy in pixels, OpenCV's pixel-centre convention: the centre of the top-left pixel is (0, 0)),
  ``w2c`` (OpenCV's 3x4 world-to-camera: x right, y down, z forward, as ``video.camera_solve`` writes it) and Blender's
  ``matrix_world`` (4x4; the camera looks along its -Z with +Y up). Only a perspective camera is described; any other
  stops the call.

Neither pass is blended like the colour: an edge pixel holds one object's id and that object's depth. On the bench
(live 12-10, Blender 5.3 on 16 vCPU, 640x480 at 16 samples) every pixel the wall's id covered back-projected through
the pixel's centre ray onto the wall's plane within 1e-5 m, also with the camera turned 4 degrees to it, and every
pixel of a 0.3 m sphere onto its surface within 0.7 mm (its tessellation). Motion blur and depth of field are the
colour's alone.

The compositor (Blender 5.3): a scene without a compositing node group, or with compositing off, gets one that passes
the render layer's image to its output unchanged (the colour frame is what it was) plus two File Output nodes; a scene
whose own compositor is on keeps it, and the two nodes are added to it.

Run as ``blender -b ... --python blender_scene.py --python blender_passes.py -a``: Blender's own Python, nothing else.
The pure parts (``intrinsics``, ``w2c_from_matrix_world``, ``object_indices``, ``frame_doc``, ``passes_doc``) take
plain numbers so the contract tests run them without Blender.
"""
from __future__ import annotations

import json
import math
import os
from typing import Any, Iterable, Sequence

SCHEMA = "render.passes.v1"
OUT = os.path.join("out", "passes.json")
#: What Cycles writes in the Z pass where no surface is hit (live 12-10, Blender 5.3).
DEPTH_BACKGROUND = 1e10
#: A depth at or above this is no depth.
DEPTH_NONE = 1e9
#: The depth file's convention: distance along the camera's view axis (OpenCV z), in scene units (metres).
DEPTH_CONVENTION = "z_along_view_m"
#: Object types that render something (``blender_trace.DRAWN``; kept here so Blender loads one file).
DRAWN = frozenset({"MESH", "CURVE", "CURVES", "FONT", "SURFACE", "META", "POINTCLOUD", "VOLUME", "GPENCIL", "GREASEPENCIL"})
#: The most objects a 16-bit id holds.
MAX_OBJECTS = 65535
#: The most frames one call describes (an item renders at most 48).
FRAMES_MAX = 4096
DEPTH_PREFIX, ID_PREFIX = "depth_", "object_id_"


def intrinsics(lens: float, sensor_width: float, sensor_height: float, sensor_fit: str, shift_x: float,
               shift_y: float, width: int, height: int, aspect_x: float = 1.0, aspect_y: float = 1.0) -> dict[str, float]:
    """A Blender perspective camera's pinhole in pixels, as Cycles projects it (``BKE_camera_params_compute_viewplane``).

    ``width`` and ``height`` are the rendered size (after ``resolution_percentage``); ``aspect_x``/``aspect_y`` the
    pixel aspect. AUTO fits the sensor width to the image's longer side (by its displayed size); HORIZONTAL fits the
    sensor width to the image width, VERTICAL the sensor height to the image height. The shifts are in units of the
    fitted side. The principal point is in OpenCV's pixel-centre convention: the top-left pixel's centre is (0, 0), so
    an unshifted camera has ``cx = width / 2 - 0.5``."""
    fit = sensor_fit.upper()
    if fit == "AUTO":
        fit = "HORIZONTAL" if aspect_x * width >= aspect_y * height else "VERTICAL"
        sensor = sensor_width
    else:
        sensor = sensor_height if fit == "VERTICAL" else sensor_width
    ycor = aspect_y / aspect_x
    view = width if fit == "HORIZONTAL" else ycor * height   # the fitted side, in x pixels
    fx = lens / sensor * view
    return {"fx": fx, "fy": fx / ycor, "cx": width / 2.0 - shift_x * view - 0.5,
            "cy": height / 2.0 + shift_y * view / ycor - 0.5}


def w2c_from_matrix_world(matrix_world: Sequence[Sequence[float]]) -> list[list[float]]:
    """OpenCV's 3x4 world-to-camera (x right, y down, z forward) from a Blender camera's 4x4 ``matrix_world`` (it looks
    along its -Z with +Y up). A scale on the camera does not change what it sees, so each axis is normalised."""
    m = [[float(v) for v in row] for row in matrix_world]
    centre = [m[r][3] for r in range(3)]
    rows = []   # the camera's OpenCV axes in world coordinates: x = Blender x, y = -Blender y, z = -Blender z
    for c, sign in ((0, 1.0), (1, -1.0), (2, -1.0)):
        col = [m[r][c] for r in range(3)]
        norm = math.sqrt(sum(v * v for v in col))
        if norm == 0:
            raise ValueError("the camera's matrix_world has a zero axis")
        rows.append([sign * v / norm for v in col])
    t = [-sum(rows[r][k] * centre[k] for k in range(3)) for r in range(3)]
    return [[*rows[r], t[r]] for r in range(3)]


def object_indices(objects: Iterable[tuple[str, str, bool]]) -> list[dict[str, Any]]:
    """``(name, type, hide_render)`` rows to ``[{index, name}]``: the objects that render, by name, numbered from 1."""
    names = sorted(name for name, kind, hidden in objects if kind in DRAWN and not hidden)
    if len(names) > MAX_OBJECTS:
        raise RuntimeError(f"BLENDER_PASSES refused: {len(names)} objects render; an object id holds {MAX_OBJECTS}")
    return [{"index": k, "name": name} for k, name in enumerate(names, start=1)]


def frame_doc(frame: int, rgb_extension: str, k: dict[str, float], matrix_world: Sequence[Sequence[float]]
              ) -> dict[str, Any]:
    number = f"{frame:04d}"
    return {"frame": frame, "rgb": f"frame_{number}{rgb_extension}", "depth": f"{DEPTH_PREFIX}{number}.exr",
            "object_id": f"{ID_PREFIX}{number}.png", **{key: round(float(k[key]), 6) for key in ("fx", "fy", "cx", "cy")},
            "w2c": [[round(v, 9) for v in row] for row in w2c_from_matrix_world(matrix_world)],
            "matrix_world": [[round(float(v), 9) for v in row] for row in matrix_world]}


def passes_doc(width: int, height: int, frames: list[dict[str, Any]], objects: list[dict[str, Any]]) -> dict[str, Any]:
    return {"schema": SCHEMA, "engine": "blender", "width": width, "height": height, "camera": "opencv",
            "pixel_centre": "the top-left pixel's centre is (0, 0)", "depth": DEPTH_CONVENTION,
            "depth_background": DEPTH_BACKGROUND, "depth_none_at_or_above": DEPTH_NONE,
            "object_id": "uint16, 0 = background", "objects": objects, "frames": frames}


def _camera_k(scene: Any, cam: Any, width: int, height: int) -> dict[str, float]:
    data = cam.data
    if data.type != "PERSP":
        raise RuntimeError(f"BLENDER_PASSES refused: the scene camera {cam.name!r} is {data.type}; passes describe a "
                           "perspective camera")
    render = scene.render
    return intrinsics(data.lens, data.sensor_width, data.sensor_height, data.sensor_fit, data.shift_x, data.shift_y,
                      width, height, render.pixel_aspect_x, render.pixel_aspect_y)


def _file_output(tree: Any, socket: Any, directory: str, prefix: str, fmt: str, depth: str, location: tuple) -> Any:
    node = tree.nodes.new("CompositorNodeOutputFile")
    node.location = location
    node.directory = directory
    node.file_name = prefix
    node.format.media_type = "IMAGE"
    node.format.file_format = fmt
    node.format.color_mode = "BW"
    node.format.color_depth = depth
    if fmt == "OPEN_EXR":
        node.format.exr_codec = "ZIP"
    node.file_output_items.new("FLOAT", "")
    tree.links.new(socket, node.inputs[0])
    return node


def wire(bpy: Any, scene: Any, directory: str) -> None:
    """The compositor writes ``depth_NNNN.exr`` and ``object_id_NNNN.png`` into ``directory`` each frame."""
    layer = bpy.context.view_layer
    layer.use_pass_z = True
    layer.use_pass_object_index = True
    tree = scene.compositing_node_group if scene.render.use_compositing else None
    layers = None
    if tree is None:
        tree = bpy.data.node_groups.new("Render Box passes", "CompositorNodeTree")
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        out = tree.nodes.new("NodeGroupOutput")
        out.location = (400, 200)
        scene.compositing_node_group = tree
        scene.render.use_compositing = True
        layers = tree.nodes.new("CompositorNodeRLayers")
        tree.links.new(layers.outputs["Image"], out.inputs[0])
    else:
        layers = tree.nodes.new("CompositorNodeRLayers")
    layers.scene, layers.layer = scene, layer.name
    _file_output(tree, layers.outputs["Depth"], directory, DEPTH_PREFIX, "OPEN_EXR", "32", (400, -100))
    scale = tree.nodes.new("ShaderNodeMath")   # the PNG holds 0..1 as 0..65535: write index / 65535
    scale.operation, scale.location = "DIVIDE", (200, -300)
    tree.links.new(layers.outputs["Object Index"] if "Object Index" in layers.outputs else layers.outputs["IndexOB"],
                   scale.inputs[0])
    scale.inputs[1].default_value = 65535.0
    _file_output(tree, scale.outputs[0], directory, ID_PREFIX, "PNG", "16", (400, -300))


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module

    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("BLENDER_PASSES refused: the scene has no camera")
    if scene.render.engine != "CYCLES":
        raise RuntimeError(f"BLENDER_PASSES refused: passes come from Cycles, not {scene.render.engine}")
    render = scene.render
    scale = render.resolution_percentage / 100.0
    width, height = round(render.resolution_x * scale), round(render.resolution_y * scale)
    objects = object_indices((ob.name, ob.type, ob.hide_render) for ob in scene.objects)
    numbered = {row["name"]: row["index"] for row in objects}
    for ob in scene.objects:
        ob.pass_index = numbered.get(ob.name, 0)
    extension = ".exr" if render.image_settings.file_format == "OPEN_EXR" else ".png"
    start, end = scene.frame_start, scene.frame_end
    frames = []
    for frame in range(start, min(end, start + FRAMES_MAX - 1) + 1):
        scene.frame_set(frame)
        cam = scene.camera
        frames.append(frame_doc(frame, extension, _camera_k(scene, cam, width, height),
                                [list(row) for row in cam.matrix_world]))
    scene.frame_set(start)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if os.path.exists(OUT):
        raise RuntimeError("out/passes.json is already there: an input may not claim an output's name")
    wire(bpy, scene, os.path.abspath(os.path.dirname(OUT)))
    with open(OUT, "w") as handle:
        json.dump(passes_doc(width, height, frames, objects), handle, sort_keys=True, separators=(",", ":"))


if __name__ == "__main__":
    main()
