# SPDX-License-Identifier: GPL-3.0-or-later
# model.bake: a high model's detail baked onto a low one (given, or made here by QuadriFlow retopology and a smart UV
# project) in Cycles on the CPU: a tangent-space normal map, ambient occlusion and the base colour, each checked
# before it is written. Runs inside Blender (render-box-blender).
#   blender -b --factory-startup --python blender_bake.py -- <recipe.json> <out folder>
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.bake_facts.v1"
#: The maps a call may ask for and Cycles' bake type for each.
MAPS = {"normal": "NORMAL", "ao": "AO", "diffuse": "DIFFUSE"}
#: The share of the low model's UV area a bake may leave unwritten before the call is refused.
MISSED_MAX = 0.05
#: A tangent-space normal map's mean blue below this means the cage missed or the normals face inward.
NORMAL_BLUE_MIN = 0.7
#: A UV layout whose islands cover more than this share of the square overlaps itself.
UV_AREA_MAX = 1.0


def uv_area(mesh):
    """The share of the unit UV square the mesh's UV faces cover, summed (more than 1 means they overlap)."""
    uv = mesh.uv_layers.active.data
    total = 0.0
    for poly in mesh.polygons:
        pts = [uv[i].uv for i in poly.loop_indices]
        total += abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))) / 2
    return total


def make_low(high, target_faces):
    """A copy of ``high`` remeshed by QuadriFlow to about ``target_faces`` quads and unwrapped by Smart UV Project."""
    low = high.copy()
    low.data = high.data.copy()
    low.name = high.name + "_low"
    bpy.context.scene.collection.objects.link(low)
    bl.only([low], low)
    for mod in list(low.modifiers):
        low.modifiers.remove(mod)
    result = bpy.ops.object.quadriflow_remesh(target_faces=int(target_faces), use_preserve_sharp=True,
                                              use_preserve_boundary=True, use_mesh_symmetry=False)
    if "FINISHED" not in result or not len(low.data.polygons):
        raise bl.Blocked("RETOPO_FAILED", "QuadriFlow made no mesh: the high model must be closed (check it with "
                         "blender.check) or give the low model yourself")
    unwrap(low)
    return low


def unwrap(obj):
    bl.only([obj], obj)
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")


def target_image(low, name, size, colour):
    """A new image the bake writes, as the active texture node of every material on ``low``."""
    image = bpy.data.images.new(name, size, size, alpha=True, float_buffer=False)
    image.generated_color = (0, 0, 0, 0)
    image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    if not low.data.materials:
        low.data.materials.append(bpy.data.materials.new("baked"))
    for mat in low.data.materials:
        mat.use_nodes = True
        node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        mat.node_tree.nodes.active = node
    return image


def pixels(image):
    data = np.empty(image.size[0] * image.size[1] * 4, dtype=np.float32)
    image.pixels.foreach_get(data)
    return data.reshape(-1, 4)


def work(recipe_path, out):
    started = time.time()
    with open(recipe_path, encoding="utf-8") as handle:
        recipe = json.load(handle)
    highs = bl.meshes(bl.load(recipe["high"]))
    if len(highs) != 1:
        raise bl.Blocked("BAKE_ONE_HIGH", f"the high model holds {len(highs)} meshes; join them into one first")
    high = highs[0]
    if recipe.get("low"):
        lows = bl.meshes(bl.load(recipe["low"], fresh=False))
        if len(lows) != 1:
            raise bl.Blocked("BAKE_ONE_LOW", f"the low model holds {len(lows)} meshes; join them into one first")
        low, made = lows[0], False
        if not low.data.uv_layers:
            unwrap(low)
    else:
        low, made = make_low(high, recipe.get("target_faces") or 4000), True
    area = uv_area(low.data)
    if area > UV_AREA_MAX + 1e-3:
        raise bl.Blocked("UV_OVERLAP", f"the low model's UV faces cover {area:.2f} of the square: they overlap, "
                         "and a bake writes overlapping texels twice")
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(recipe.get("samples") or 64)
    bake = scene.render.bake
    bake.use_selected_to_active = True
    bake.cage_extrusion = float(recipe.get("cage_extrusion") or 0.02)
    bake.margin = int(recipe.get("margin") or 8)
    size = int(recipe.get("size") or 2048)
    maps, high_faces = {}, len(high.data.polygons)
    for name in recipe["maps"]:
        image = target_image(low, name, size, colour=(name == "diffuse"))
        bl.only([high, low], low)
        kwargs = {"type": MAPS[name]}
        if name == "diffuse":
            kwargs["pass_filter"] = {"COLOR"}
        bpy.ops.object.bake(**kwargs)
        px = pixels(image)
        written = float((px[:, 3] > 0).mean())
        missed = max(0.0, 1.0 - written / max(area, 1e-9)) if area else 1.0
        if missed > MISSED_MAX:                                  # margin texels count as written
            raise bl.Blocked("BAKE_MISSED", f"the {name} bake left {missed:.1%} of the UV area unwritten: raise "
                             "cage_extrusion, or check that the low model lies inside the high one")
        fact = {"file": f"{name}.png", "written_share": round(written, 4), "missed_share": round(missed, 4)}
        if name == "normal":
            blue = float(px[px[:, 3] > 0][:, 2].mean())
            fact["mean_blue"] = round(blue, 4)
            if blue < NORMAL_BLUE_MIN:
                raise bl.Blocked("BAKE_NORMALS", f"the normal map's mean blue is {blue:.2f}, under "
                                 f"{NORMAL_BLUE_MIN}: normals face inward or the cage crosses the surface")
        image.filepath_raw = os.path.join(out, f"{name}.png")
        image.file_format = "PNG"
        image.save()
        maps[name] = fact
    for obj in list(scene.objects):
        if obj is not low:
            bpy.data.objects.remove(obj)
    name = os.path.splitext(os.path.basename(recipe.get("low") or recipe["high"]))[0] + "_baked"
    bl.save(out, name)
    return {"name": name, "low_made": made, "low_faces": len(low.data.polygons), "high_faces": high_faces,
            "uv_area": round(area, 4), "size": size,
            "cage_extrusion": bake.cage_extrusion, "maps": maps, "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    RECIPE, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
    bl.main(lambda: work(RECIPE, OUT), OUT, SCHEMA)
