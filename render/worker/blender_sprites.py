# SPDX-License-Identifier: GPL-3.0-or-later
# model.sprite_sheet and kit.isometric: sprites at one fixed scale (pixels per metre) from an orthographic camera, so
# every sheet a project makes lines up on the same grid. model.sprite_sheet turns a model around (and through its
# frames); kit.isometric builds a modular building kit on a square grid and draws each piece from the same camera.
# Runs inside Blender (render-box-blender); the sheet is packed and measured with the numpy Blender ships.
#   blender -b --factory-startup --python blender_sprites.py -- <recipe.json> <out folder>
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.sprite_sheet.v1"
#: Camera tilt from straight down (degrees) per projection: true isometric looks down 35.264 degrees, the 2:1 game
#: projection (dimetric) 30 degrees, a side view 0 and a top view 90.
TILT = {"side": 90.0, "isometric": 90.0 - math.degrees(math.atan(1 / math.sqrt(2))), "dimetric": 60.0, "top": 0.0}
#: Projections drawn with the first view turned 45 degrees, so a square tile's diagonal lies across the picture.
TURNED = ("isometric", "dimetric")
#: The kit's pieces, each made on one tile of the grid with its corner at the origin.
PIECES = ("floor", "wall", "wall_door", "wall_window", "corner", "roof", "stairs")
COLOURS = {"floor": (0.55, 0.5, 0.45, 1), "roof": (0.6, 0.22, 0.18, 1), "stairs": (0.5, 0.5, 0.52, 1)}
WALL = (0.82, 0.78, 0.7, 1)
#: A measured scale may differ from the asked one by this many pixels (edge pixels and anti-aliasing).
SCALE_TOLERANCE_PX = 2
CELLS_MAX = 256


def cell_px(radius_m, ppm, padding):
    """The square cell's side in pixels: the bounding sphere's diameter at ``ppm``, plus padding on each side. A
    sphere holds the model at every turn and frame, so the scale never changes between cells."""
    return int(math.ceil(2 * radius_m * ppm)) + 2 * padding


def views(projection, angles):
    """(tilt, turn) in degrees for each view: ``angles`` turns evenly around the vertical axis."""
    first = 45.0 if projection in TURNED else 0.0
    return [(TILT[projection], first + 360.0 * k / angles) for k in range(angles)]


def layout(rows, cols, cell):
    """Each cell's top-left pixel in a sheet of ``rows`` by ``cols`` cells, row by row from the top."""
    return {(r, c): (c * cell, r * cell) for r in range(rows) for c in range(cols)}


def alpha_box(alpha, width, height, threshold=0.5):
    """(left, top, right, bottom) of the pixels at least ``threshold`` opaque, rows given top first, or None."""
    rows = [y for y in range(height) if any(alpha[y * width + x] >= threshold for x in range(width))]
    cols = [x for x in range(width) if any(alpha[y * width + x] >= threshold for y in range(height))]
    if not rows:
        return None
    return (min(cols), min(rows), max(cols) + 1, max(rows) + 1)


def expected_px(kind, projection, ppm, size_m):
    """The extent a known shape should cover, or None where no single number holds: a model's height in a side view,
    a floor tile's diagonal across an isometric or dimetric view, its side in a top view."""
    if kind == "model" and projection == "side":
        return size_m * ppm
    if kind == "floor" and projection in TURNED:
        return size_m * math.sqrt(2) * ppm
    if kind == "floor" and projection == "top":
        return size_m * ppm
    return None


def boxes(parts):
    """One mesh's vertices and faces from axis-aligned boxes ``(x0, y0, z0, x1, y1, z1)``."""
    verts, faces = [], []
    for x0, y0, z0, x1, y1, z1 in parts:
        base = len(verts)
        verts += [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        faces += [tuple(base + i for i in face) for face in
                  ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))]
    return verts, faces


def piece(kind, unit, height):
    """The kit piece ``kind`` as (vertices, faces) on the tile [0, unit] x [0, unit], walls along the tile's back
    edge (y = unit), 0.1 of a unit thick."""
    t, floor = 0.1 * unit, 0.05 * unit
    back = unit - t
    if kind == "floor":
        return boxes([(0, 0, 0, unit, unit, floor)])
    if kind == "wall":
        return boxes([(0, back, 0, unit, unit, height)])
    if kind == "wall_door":
        door_w, door_h = 0.4 * unit, min(0.8 * height, 2.1)
        a, b = (unit - door_w) / 2, (unit + door_w) / 2
        return boxes([(0, back, 0, a, unit, height), (b, back, 0, unit, unit, height), (a, back, door_h, b, unit, height)])
    if kind == "wall_window":
        a, b, low, high = 0.3 * unit, 0.7 * unit, 0.35 * height, 0.75 * height
        return boxes([(0, back, 0, a, unit, height), (b, back, 0, unit, unit, height), (a, back, 0, b, unit, low),
                      (a, back, high, b, unit, height)])
    if kind == "corner":
        return boxes([(0, back, 0, unit, unit, height), (0, 0, 0, t, back, height)])
    if kind == "stairs":
        steps = max(2, int(round(height / 0.2)))
        rise, run = height / steps, unit / steps
        return boxes([(0, i * run, 0, unit, (i + 1) * run, (i + 1) * rise) for i in range(steps)])
    if kind == "roof":
        ridge = 0.5 * unit
        verts = [(0, 0, 0), (unit, 0, 0), (unit, unit, 0), (0, unit, 0), (0, unit / 2, ridge), (unit, unit / 2, ridge)]
        return verts, [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]
    raise bl.Blocked("SPRITE_PIECE", f"no kit piece named {kind}")


def mesh_object(name, verts, faces, colour):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    material = bpy.data.materials.new(name)
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = colour
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def world_bounds(objects, frames):
    """The smallest and largest corner over every frame, from each evaluated object's bounding box."""
    from mathutils import Vector
    scene, low, high = bpy.context.scene, [math.inf] * 3, [-math.inf] * 3
    for frame in frames:
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        for obj in objects:
            shaped = obj.evaluated_get(graph)
            for corner in shaped.bound_box:
                point = shaped.matrix_world @ Vector(corner)
                low = [min(a, b) for a, b in zip(low, point)]
                high = [max(a, b) for a, b in zip(high, point)]
    return low, high


def camera_rig(scene, ppm, cell, samples):
    data = bpy.data.cameras.new("sprite_camera")
    data.type = "ORTHO"
    data.ortho_scale = cell / ppm
    camera = bpy.data.objects.new("sprite_camera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    if not any(obj.type == "LIGHT" for obj in scene.objects):
        sun = bpy.data.objects.new("sprite_sun", bpy.data.lights.new("sprite_sun", type="SUN"))
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(50), 0.0, math.radians(30))
        scene.collection.objects.link(sun)
    render = scene.render
    render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    render.film_transparent = True
    render.resolution_x = render.resolution_y = cell
    render.resolution_percentage = 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    return camera


def aim(camera, target, radius, tilt, turn):
    """Point the camera at ``target`` from ``tilt`` degrees off straight down, turned ``turn`` degrees, far enough
    back that the bounding sphere sits between the clip planes."""
    from mathutils import Euler, Vector
    camera.rotation_euler = Euler((math.radians(tilt), 0.0, math.radians(turn)), "XYZ")
    facing = camera.rotation_euler.to_matrix() @ Vector((0.0, 0.0, -1.0))
    camera.location = Vector(target) - facing * (radius + 1.0)
    camera.data.clip_start, camera.data.clip_end = 0.01, 2 * radius + 2.0


def shoot(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path)
    width, height = image.size
    import numpy as np
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(height, width, 4)[::-1]          # Blender stores the bottom row first


def pack(cells, rows, cols, cell, path):
    """One sheet from the cells, saved as ``path``; cells is {(row, col): top-first pixel array}."""
    import numpy as np
    sheet = np.zeros((rows * cell, cols * cell, 4), dtype=np.float32)
    for (r, c), (x, y) in layout(rows, cols, cell).items():
        if (r, c) in cells:
            sheet[y:y + cell, x:x + cell] = cells[(r, c)]
    image = bpy.data.images.new("sheet", cols * cell, rows * cell, alpha=True)
    image.pixels.foreach_set(sheet[::-1].ravel())
    image.filepath_raw, image.file_format = path, "PNG"
    image.save()


def work(recipe):
    started = time.time()
    scene = bpy.context.scene
    ppm, projection = int(recipe.get("ppm") or 64), recipe.get("projection") or "isometric"
    padding, samples = int(recipe.get("padding") or 2), int(recipe.get("samples") or 16)
    if projection not in TILT:
        raise bl.Blocked("SPRITE_PROJECTION", f"projection is one of {', '.join(TILT)}")
    if recipe["mode"] == "kit":
        # An empty file first: the startup scene's cube, camera and light would be drawn into every piece's cell.
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        unit, height = float(recipe.get("unit") or 2.0), float(recipe.get("wall_height") or 2.5)
        objects = [mesh_object(k, *piece(k, unit, height), COLOURS.get(k, WALL)) for k in PIECES]
        frames, low, high = [scene.frame_current], [0.0, 0.0, 0.0], [unit, unit, max(height, 0.5 * unit)]
        target, rows, names = (unit / 2, unit / 2, 0.0), len(PIECES), list(PIECES)
        turns = views(projection, 1)
        size = unit
    else:
        objects = bl.meshes(bl.load(recipe["mesh"]))
        scene = bpy.context.scene   # the load empties the file first, which removes the scene read above
        if not objects:
            raise bl.Blocked("SPRITE_NO_MESH", "the file holds no mesh to draw")
        scene = bpy.context.scene   # bl.load may open a new file, which frees the scene read before it
        start = int(recipe.get("frame_start") or scene.frame_current)
        end = int(recipe.get("frame_end") or start)
        frames = list(range(start, end + 1, int(recipe.get("frame_step") or 1)))
        low, high = world_bounds(objects, frames)
        target, rows, names = [(a + b) / 2 for a, b in zip(low, high)], int(recipe.get("angles") or 8), ["model"]
        turns = views(projection, rows)
        size = high[2] - low[2]
        if size <= 1e-6:
            raise bl.Blocked("SPRITE_NO_HEIGHT", "the model has no height: it must stand along Z")
    radius = math.dist(low, high) / 2 if recipe["mode"] != "kit" else math.dist(target, high)
    cell = cell_px(radius, ppm, padding)
    cols = len(frames)
    if rows * cols > CELLS_MAX or cell > 2048:
        raise bl.Blocked("SPRITE_TOO_BIG", f"{rows * cols} cells of {cell} px: at most {CELLS_MAX} cells of 2048 px")
    camera = camera_rig(scene, ppm, cell, samples)
    os.makedirs(os.path.join(OUT, "cells"), exist_ok=True)
    pictures, cells, worst = {}, [], 0.0
    for r in range(rows):
        kind = names[r] if recipe["mode"] == "kit" else "model"
        tilt, turn = turns[0] if recipe["mode"] == "kit" else turns[r]
        if recipe["mode"] == "kit":
            for obj in objects:
                obj.hide_render = obj.name != kind
        aim(camera, target, radius, tilt, turn)
        for c, frame in enumerate(frames):
            scene.frame_set(frame)
            name = f"{kind}_a{round(turn) % 360:03d}_f{frame:04d}.png"
            pixels = shoot(scene, os.path.join(OUT, "cells", name))
            pictures[(r, c)] = pixels
            box = alpha_box(pixels[:, :, 3].ravel().tolist(), cell, cell)
            want = expected_px(kind, projection, ppm, size)
            got = None if box is None else (box[3] - box[1] if projection == "side" else box[2] - box[0])
            if want is not None and got is not None:
                worst = max(worst, abs(got - want))
            x, y = layout(rows, cols, cell)[(r, c)]
            cells.append({"file": f"cells/{name}", "piece": kind, "row": r, "col": c, "frame": frame,
                          "turn_deg": round(turn, 3), "x": x, "y": y, "alpha_box": box,
                          "expected_px": None if want is None else round(want, 2), "measured_px": got})
    if worst > SCALE_TOLERANCE_PX:
        raise bl.Blocked("SPRITE_SCALE", f"a drawn size missed its {ppm} pixels a metre by {worst:.1f} px")
    pack(pictures, rows, cols, cell, os.path.join(OUT, "sheet.png"))
    if recipe["mode"] == "kit":
        for obj in objects:
            obj.hide_render = False
        bpy.data.objects.remove(camera)
        bl.save(OUT, "kit")
    return {"mode": recipe["mode"], "projection": projection, "ppm": ppm, "metres_per_px": round(1 / ppm, 6),
            "cell_px": cell, "rows": rows, "cols": cols, "anchor_px": [cell / 2, cell / 2],
            "anchor": "the tile's centre on the floor" if recipe["mode"] == "kit" else "the model's bounds centre",
            "radius_m": round(radius, 4), "size_m": round(size, 4), "scale_error_px": round(worst, 2),
            "cells": cells, "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    RECIPE, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
    with open(RECIPE, encoding="utf-8") as handle:
        bl.main(lambda: work(json.load(handle)), OUT, SCHEMA)
