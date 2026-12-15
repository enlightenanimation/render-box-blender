# SPDX-License-Identifier: GPL-3.0-or-later
# Shared by rig.auto, face.shapes_from_template and cloth.drape: a model file into the open Blender scene, world
# bounds, and the report every one of them leaves. Runs inside Blender, so it lives in render-box-blender.
import json
import os

import bpy
from mathutils import Vector

SUFFIXES = (".blend", ".glb", ".gltf", ".fbx", ".obj")


class Blocked(Exception):
    """The call cannot give a result: ``code`` is the failure's name and the text says what to change."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def load(path, fresh=True):
    """The objects ``path`` adds. ``fresh`` opens a .blend as the scene (or empties the scene before an import);
    otherwise the file's objects are appended beside what is already there."""
    suffix = os.path.splitext(path)[1].lower()
    if suffix not in SUFFIXES:
        raise Blocked("MODEL_FORMAT", f"{os.path.basename(path)} is not one of {', '.join(SUFFIXES)}")
    if suffix == ".blend" and fresh:
        bpy.ops.wm.open_mainfile(filepath=path)
        return list(bpy.context.scene.objects)
    if fresh:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    before = set(bpy.data.objects)
    if suffix == ".blend":
        with bpy.data.libraries.load(path) as (source, wanted):
            wanted.objects = list(source.objects)
        for obj in wanted.objects:
            if obj is not None:
                bpy.context.scene.collection.objects.link(obj)
    elif suffix in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        bpy.ops.wm.obj_import(filepath=path)
    bpy.context.view_layer.update()
    return [obj for obj in bpy.data.objects if obj not in before]


def meshes(objects):
    return [obj for obj in objects if obj.type == "MESH" and len(obj.data.vertices)]


def bounds(objects):
    """World-space (low, high) corners of the objects' bounding boxes."""
    corners = [obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box]
    low = Vector(tuple(min(c[i] for c in corners) for i in range(3)))
    high = Vector(tuple(max(c[i] for c in corners) for i in range(3)))
    return low, high


def only(objects, active):
    """Select exactly ``objects`` with ``active`` the active one."""
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = active


def save(out, name, export_glb=True):
    """``out/<name>.blend`` and, for a model, ``out/<name>.glb``."""
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
    if export_glb:
        bpy.ops.export_scene.gltf(filepath=os.path.join(out, name + ".glb"), export_format="GLB")


def report(out, doc, file="report.json"):
    with open(os.path.join(out, file), "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=1, sort_keys=True)
        handle.write("\n")


def main(work, out, schema):
    """Run ``work()`` (which returns the report's facts) and always leave ``out/report.json``: the facts, or the
    blocker that stopped the call. Blender's exit code is 0 either way; the runner reads the report."""
    os.makedirs(out, exist_ok=True)
    try:
        doc = {"schema": schema, "blocker": None, **work()}
    except Blocked as stop:
        doc = {"schema": schema, "blocker": {"code": stop.code, "reason": str(stop)}}
    report(out, doc)
