"""``human.build`` inside Blender: one open human figure from a cast file, with MPFB2 and the MakeHuman CC0 assets.

Run by ``tool_run.py human_build``, never by hand::

    blender -b --factory-startup -noaudio --python-exit-code 3 --python human_build.py -- <cast.json> <assets> <out>

``BLENDER_USER_RESOURCES`` is the call's own scratch folder, where the verb linked the image's MPFB2 in as the
``user_default`` extension ``mpfb``; ``<assets>`` is the MakeHuman system assets pack with the faceunits01 targets in
it (``targets/faceunits``), read as MPFB's second data root. The cast is checked by ``human_cast.validate``.

Writes ``<out>/<name>.blend`` (the working figure: base mesh with its modifiers, proxies, rig), ``<out>/<name>.glb``
(a copy with its helpers and masks baked away, skinned, with the 52 ARKit morph targets) and ``<out>/report.json``
(``render.human_facts.v1``: height, joint count, which ARKit shape keys the body carries, the assets used, seconds).
A body without all 52 keys stops the call with ``FACE_KEYS_MISSING`` after the report is written.

``--factory-startup`` opens Blender's default scene (a 2 m cube, a camera and a light). They are removed before the
figure is built, and the saved scene must hold only the figure: the base mesh, its rig and the rig's children. Any
other object stops the call with ``SCENE_STRAY_OBJECT`` (the report lists them under ``stray_objects``), because
``previs.render`` appends every object of the file and a stray cube renders over the figure.

This file imports ``bpy``, so it is GPL-3.0-or-later and is exported to render-box-blender (``blender_repo/FILES``).
"""
from __future__ import annotations

import importlib
import json
import os
import sys
import time
import zlib

import addon_utils  # noqa: E402 - Blender's own module
import bpy  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

import human_cast  # noqa: E402
import person_look  # noqa: E402

PACKAGE = "bl_ext.user_default.mpfb"


def stop(code: str, reason: str) -> None:
    print(f"{code}: {reason}", flush=True)
    sys.exit(3)


def service(module: str, name: str):
    return getattr(importlib.import_module(f"{PACKAGE}.services.{module}"), name)


def enable_mpfb(assets: str):
    def raise_error(error: BaseException) -> None:
        raise error

    addon_utils.enable(PACKAGE, default_set=True, handle_error=raise_error)
    mpfb = sys.modules.get(PACKAGE)
    if mpfb is None:
        stop("NOT_IN_IMAGE", "Blender did not load MPFB2 from the call's user_default extensions")
    mpfb.set_preference("mpfb_second_root", assets)
    service("locationservice", "LocationService").update_second_root()
    return mpfb


def find(asset_service, name: str, folder: str) -> str:
    path = asset_service.find_asset_absolute_path(name, asset_subdir=folder)
    if not path:
        stop("ASSET_NOT_FOUND", f"{folder}/{name} is not in the MakeHuman assets pack")
    return path


def clear_startup_scene() -> None:
    """Remove the factory startup scene's objects and their data, so the saved file holds only the figure."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for blocks in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights, bpy.data.materials):
        for block in list(blocks):
            if block.users == 0:
                blocks.remove(block)


def stray_objects(basemesh, rig, ObjectService) -> list[str]:
    """The scene's objects that are not the figure: neither the base mesh, nor the rig, nor one of the rig's."""
    figure = {basemesh.name, rig.name} | {c.name for c in ObjectService.get_list_of_children(rig)}
    figure |= {c.name for c in ObjectService.get_list_of_children(basemesh)}
    return sorted(obj.name for obj in bpy.context.scene.objects if obj.name not in figure)


#: ``tuck_footwear``: how near a garment's surface a shoe or sock vertex counts as under it, and how far from the
#: garment's own open edge (the hem) it must be, in metres.
UNDER_M, HEM_M = 0.03, 0.015


#: ``tuck_socks``: how far the sock's row just under a shoe's opening goes in (m), where the shoe bends at the toes and ankle.
SOCK_IN_M = 0.008


def tuck_socks(shoe) -> int:
    """Hides the part of a sock its own shoe covers, and draws the row beside what shows inwards: a walking foot bends the two
    apart, and white cloth came through the laces. A shoe's sewn pieces are one object; a sock is the piece that stands
    higher than the piece round it. How many vertices are hidden."""
    from mathutils.bvhtree import BVHTree  # noqa: PLC0415

    mesh, piece = shoe.data, list(range(len(shoe.data.vertices)))

    def of(i: int) -> int:
        while piece[i] != i:
            piece[i] = piece[piece[i]]
            i = piece[i]
        return i

    for e in mesh.edges:
        piece[of(e.vertices[0])] = of(e.vertices[1])
    points = [v.co.copy() for v in mesh.vertices]
    top = {}
    for i, co in enumerate(points):
        top[of(i)] = max(top.get(of(i), -1.0), (shoe.matrix_world @ co).z)
    faces, under = {}, set()
    for f in mesh.polygons:
        faces.setdefault(of(f.vertices[0]), []).append(tuple(f.vertices))
    trees = {k: BVHTree.FromPolygons(points, rows) for k, rows in faces.items()}
    for v in mesh.vertices:
        for k, tree in trees.items():
            if top[k] < top[of(v.index)] - 0.02 and tree.ray_cast(v.co, v.normal, UNDER_M)[0] is not None:
                under.add(v.index)
    beside = {i: set() for i in under}
    for e in mesh.edges:
        a, b = e.vertices
        if a in under:
            beside[a].add(b)
        if b in under:
            beside[b].add(a)
    gone = [i for i in under if beside[i] <= under]
    moves = {i: -SOCK_IN_M * mesh.vertices[i].normal for i in under}
    for block in [mesh.vertices, *(k.data for k in (mesh.shape_keys.key_blocks if mesh.shape_keys else ()))]:
        for i, move in moves.items():
            block[i].co = block[i].co + move
    if gone:
        group = shoe.vertex_groups.new(name="in_the_shoe")
        group.add(gone, 1.0, "REPLACE")
        mask = shoe.modifiers.new("In the shoe", "MASK")
        mask.vertex_group, mask.invert_vertex_group = group.name, True
        shoe.modifiers.move(len(shoe.modifiers) - 1, 0)
    return len(gone)


def tuck_footwear(pieces: list, height: float) -> int:
    """Hides the part of each shoe (the pack's come with socks) that another garment covers, with a Mask modifier; how
    many vertices. The body's own masks hide skin under cloth, but nothing hid a sock under a trouser leg, and it came
    through at the ankle. A vertex beside one that shows is kept, so no gap opens at the hem."""
    import bmesh  # noqa: PLC0415
    from mathutils.bvhtree import BVHTree  # noqa: PLC0415
    from mathutils.kdtree import KDTree  # noqa: PLC0415

    def low(o) -> bool:
        return max((o.matrix_world @ v.co).z for v in o.data.vertices) < 0.25 * height

    hidden = 0
    shoes = [o for o in pieces if low(o)]
    for shoe in shoes:
        hidden += tuck_socks(shoe)
        under = set()
        for cloth in pieces:
            if cloth in shoes:
                continue
            bm = bmesh.new()
            bm.from_mesh(cloth.data)
            bm.transform(cloth.matrix_world)
            tree = BVHTree.FromBMesh(bm)
            hem = [v.co.copy() for v in bm.verts if v.is_boundary]
            edge = KDTree(len(hem))
            for i, co in enumerate(hem):
                edge.insert(co, i)
            edge.balance()
            for v in shoe.data.vertices:
                near = tree.find_nearest(shoe.matrix_world @ v.co, UNDER_M)
                if near[0] is not None and (not hem or edge.find(near[0])[2] > HEM_M):
                    under.add(v.index)
            bm.free()
        beside = {i: set() for i in under}
        for e in shoe.data.edges:
            a, b = e.vertices
            if a in under:
                beside[a].add(b)
            if b in under:
                beside[b].add(a)
        gone = [i for i in under if beside[i] <= under]
        if not gone:
            continue
        group = shoe.vertex_groups.new(name="under_garment")
        group.add(gone, 1.0, "REPLACE")
        mask = shoe.modifiers.new("Under garment", "MASK")
        mask.vertex_group, mask.invert_vertex_group = group.name, True
        shoe.modifiers.move(len(shoe.modifiers) - 1, 0)
        hidden += len(gone)
    return hidden


def build(cast: dict, out: str) -> dict:
    HumanService = service("humanservice", "HumanService")
    AssetService = service("assetservice", "AssetService")
    FaceService = service("faceservice", "FaceService")
    ExportService = service("exportservice", "ExportService")
    ObjectService = service("objectservice", "ObjectService")
    if not FaceService.is_faceunits01_installed(force_recheck=True):
        stop("NOT_IN_IMAGE", "the faceunits01 targets (the 52 ARKit face units) are not in the assets pack")
    started = time.monotonic()
    clear_startup_scene()
    macros = {**cast["body"], "race": dict(cast["ancestry"])}
    basemesh = HumanService.create_human(scale=0.1, feet_on_ground=True, macro_detail_dict=macros)
    basemesh.name = cast["name"]
    if cast["proxy"]:
        HumanService.add_mhclo_asset(find(AssetService, cast["proxy"], "proxymeshes"), basemesh, asset_type="Proxymeshes",
                                     material_type="GAMEENGINE")
    HumanService.set_character_skin(find(AssetService, cast["skin"], "skins"), basemesh, skin_type="GAMEENGINE")
    rig = HumanService.add_builtin_rig(basemesh, cast["rig"])
    if rig is None:
        stop("RIG_NOT_FOUND", f"MPFB2 has no built-in rig {cast['rig']}")
    for slot, kind in (("eyes", "Eyes"), ("eyebrows", "Eyebrows"), ("eyelashes", "Eyelashes"), ("teeth", "Teeth"),
                       ("tongue", "Tongue"), ("hair", "Hair")):
        if cast[slot]:
            folder = human_cast.SLOTS[slot][0]
            HumanService.add_mhclo_asset(find(AssetService, cast[slot], folder), basemesh, asset_type=kind,
                                         material_type="GAMEENGINE")
    for piece in cast["clothes"]:
        HumanService.add_mhclo_asset(find(AssetService, piece, "clothes"), basemesh, asset_type="Clothes",
                                     material_type="GAMEENGINE")
    FaceService.load_targets(basemesh, load_microsoft_visemes=False, load_meta_visemes=False, load_arkit_faceunits=True)
    FaceService.interpolate_targets(basemesh)
    hair_name = str(cast["hair"] or "").rsplit(".", 1)[0]
    for obj in [basemesh, *(c for c in rig.children_recursive if c.type == "MESH" and c != basemesh)]:
        keys = obj.data.shape_keys
        if not keys or "browInnerUp" not in keys.key_blocks:
            continue
        blocks = {}
        for block in keys.key_blocks:
            co = np.empty(3 * len(block.data), dtype=np.float32)
            block.data.foreach_get("co", co)
            blocks["Basis" if block == keys.reference_key else block.name] = co
        lively = human_cast.lively_face(blocks, bool(hair_name) and obj.name.endswith("." + hair_name))
        for name, co in lively.items():
            (keys.reference_key if name == "Basis" else keys.key_blocks[name]).data.foreach_set("co", co)
        obj.data.vertices.foreach_set("co", lively["Basis"])
        obj.data.update()
    built_s = time.monotonic() - started

    keys = [block.name for block in basemesh.data.shape_keys.key_blocks] if basemesh.data.shape_keys else []
    corners = [basemesh.matrix_world @ v.co for v in basemesh.data.vertices]
    body_group = basemesh.vertex_groups.get("body")
    if body_group is not None:
        index = body_group.index
        corners = [basemesh.matrix_world @ v.co for v in basemesh.data.vertices
                   if any(g.group == index and g.weight > 0 for g in v.groups)]
    height = max(c.z for c in corners) - min(c.z for c in corners) if corners else 0.0
    bones = list(rig.data.bones)
    children = [c for c in ObjectService.get_list_of_children(rig) if c.type == "MESH"]

    worn = {name.rsplit(".", 1)[0] for name in cast["clothes"]}
    tucked = tuck_footwear([c for c in children if c.name.split(".", 1)[-1] in worn], height)
    strays = stray_objects(basemesh, rig, ObjectService)
    slots = {k: f"{cast['name']}.{str(cast[k]).rsplit('.', 1)[0]}" for k in ("hair", "eyes", "teeth") if cast[k]}
    look = person_look.dress(basemesh, rig, slots, seed=zlib.crc32(cast["name"].encode()) % 1000)
    blend = os.path.join(out, f"{cast['name']}.blend")
    bpy.ops.file.pack_all()         # the next call opens this file elsewhere: a linked skin renders magenta there
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend), compress=True)

    person_look.undress(look["plain"])          # glTF carries the plain materials and no strands
    export_root = ExportService.create_character_copy(basemesh, name_suffix="_export")
    export_basemesh = ObjectService.find_object_of_type_amongst_nearest_relatives(export_root, "Basemesh")
    ExportService.bake_modifiers_remove_helpers(export_basemesh, bake_masks=True, bake_subdiv=False, remove_helpers=True,
                                                also_proxy=True)
    bpy.ops.object.select_all(action="DESELECT")
    export_root.select_set(True)
    for child in ObjectService.get_list_of_children(export_root):
        child.select_set(True)
    bpy.context.view_layer.objects.active = export_root
    glb = os.path.join(out, f"{cast['name']}.glb")
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(glb), export_format="GLB", use_selection=True,
                              export_skins=True, export_morph=True, export_morph_normal=False, export_animations=False,
                              export_apply=False, export_yup=True)
    export_keys = ([block.name for block in export_basemesh.data.shape_keys.key_blocks]
                   if export_basemesh.data.shape_keys else [])
    return {"schema": human_cast.FACTS_SCHEMA, "name": cast["name"], "cast": cast,
            "height_m": round(height, 4), "joints": len(bones), "deform_joints": sum(1 for b in bones if b.use_deform),
            "rig": cast["rig"], "stray_objects": strays, "footwear_under_garments": tucked, "look": look["facts"],
            "body_vertices": len(basemesh.data.vertices), "meshes": len(children) + 1,
            "face": human_cast.face_facts(keys), "glb_face": human_cast.face_facts(export_keys),
            "outputs": [os.path.basename(blend), os.path.basename(glb), "report.json"],
            "blender": bpy.app.version_string, "built_s": round(built_s, 2),
            "total_s": round(time.monotonic() - started, 2)}


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 3:
        stop("BAD_ARGS", "human_build.py -- <cast.json> <assets> <out>")
    cast_path, assets, out = args
    try:
        with open(cast_path, encoding="utf-8") as handle:
            cast = human_cast.validate(json.load(handle))
    except (OSError, ValueError) as error:
        stop("CAST_INVALID", str(error))
    os.makedirs(out, exist_ok=True)
    enable_mpfb(assets)
    facts = build(cast, out)
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as handle:
        json.dump(facts, handle, indent=1, sort_keys=True)
    if facts["stray_objects"]:
        stop("SCENE_STRAY_OBJECT", f"the figure's file holds {len(facts['stray_objects'])} objects that are not the "
                                   f"figure, first {facts['stray_objects'][0]}")
    missing = facts["face"]["arkit_missing"] or facts["glb_face"]["arkit_missing"]
    if missing:
        stop("FACE_KEYS_MISSING", f"{len(missing)} of the 52 ARKit shape keys are missing, first {missing[0]}")
    print(f"human.build: {cast['name']} {facts['height_m']} m, {facts['joints']} joints, 52 ARKit keys, "
          f"{facts['total_s']} s", flush=True)


if __name__ == "__main__":
    main()
