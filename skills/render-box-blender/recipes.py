# SPDX-License-Identifier: GPL-3.0-or-later
# Script recipes for blender.preview and blender.render (render-box-blender/recipes.md): a turnaround, a sprite
# camera, a cloth bake and a point mesh for particle results.
# It runs inside Blender and uses its Python API, so it lives in render-box-blender.
#
# Send this file (and looks.py, for the looks) as inputs beside your script and import them:
#     import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
#     import looks, recipes
#     scene = bpy.context.scene
#     hero = bpy.data.objects["Hero"]
#     hero.data.materials.clear()
#     hero.data.materials.append(looks.cel_material("skin", (1.0, 0.8, 0.7), (0.55, 0.35, 0.4), engine="CYCLES"))
#     looks.cel_scene(scene, engine="CYCLES")          # pass the same engine the call names
#     looks.hull_outline(hero, thickness=0.005, engine="CYCLES")
#     recipes.turnaround(scene, frames=48)             # then send frame_start 1, frame_end 48
# Property names were checked against the Blender 5.3 source. No function here has been run in Blender yet.
import math

import bpy


def turnaround(scene, frames=48, centre=(0.0, 0.0, 0.0)):
    """One even turn of the scene camera around ``centre`` over frames 1 to ``frames``: a pivot empty the camera is
    parented to, keyed linearly. The last key sits at ``frames + 1``, so frame ``frames`` stops one step short of
    frame 1 and the range loops. With 8 frames it gives a sprite's 8 directions."""
    if frames < 2:
        raise ValueError("a turnaround needs at least 2 frames")
    pivot = bpy.data.objects.new("turnaround_pivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = centre
    scene.camera.parent = pivot
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    for frame, turn in ((1, 0.0), (frames + 1, 2.0 * math.pi)):
        pivot.rotation_euler[2] = turn
        pivot.keyframe_insert("rotation_euler", index=2, frame=frame)
    return pivot


def sprite_cell(pixels_per_unit, size_units):
    """The square frame, in pixels, that shows ``size_units`` scene units at ``pixels_per_unit``."""
    cell = int(round(pixels_per_unit * size_units))
    if cell < 16:
        raise ValueError("the sprite cell is under 16 pixels: raise pixels_per_unit or size_units")
    return cell


def sprite_camera(scene, pixels_per_unit=32, size_units=4.0):
    """Sprite frames at a fixed scale: the scene camera made orthographic over ``size_units`` scene units, a square
    frame of that many units times ``pixels_per_unit``, a transparent background and the narrowest pixel filter
    (``filter_size`` is what EEVEE reads, ``cycles.filter_width`` what Cycles reads). The same pixels per unit in
    every direction and action, so a sprite never changes size between frames."""
    cell = sprite_cell(pixels_per_unit, size_units)
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = size_units
    scene.render.resolution_x = scene.render.resolution_y = cell
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.filter_size = 0.01
    scene.cycles.filter_width = 0.01
    return cell


def bake_cloth(scene, cloth_object, colliders=(), start=1, end=96, quality=8, pin_group=None):
    """Cloth with Blender's own solver, simulated now: a Cloth modifier on ``cloth_object`` (``quality`` steps a
    frame, self collision on, pinned by the vertex group ``pin_group`` when named), a Collision modifier on each
    of ``colliders``, and every point cache baked from ``start`` to ``end`` before any frame renders. A range
    longer than 24 frames is split across machines and each runs the script again, so without the bake an item
    that starts mid-shot would render unsimulated cloth."""
    cloth = cloth_object.modifiers.new("cloth", "CLOTH")
    cloth.settings.quality = quality
    cloth.collision_settings.use_self_collision = True
    if pin_group:
        cloth.settings.vertex_group_mass = pin_group
    for collider in colliders:
        collider.modifiers.new("collision", "COLLISION")
    cloth.point_cache.frame_start, cloth.point_cache.frame_end = start, end
    with bpy.context.temp_override(scene=scene):
        bpy.ops.ptcache.bake_all(bake=True)
    return cloth


def points_mesh(scene, name, points):
    """A mesh object of vertices only at ``points`` (a list of xyz triples, such as one frame of a particle
    result), for a Geometry Nodes surface or voxel look (recipes.md)."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(p) for p in points], [], [])
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj
