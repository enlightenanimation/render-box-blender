# SPDX-License-Identifier: GPL-3.0-or-later
"""``pb_material()``: a Blender material from the measured table, and ``material.synth``'s maps put on it.

It uses Blender's Python API (``bpy``), so this file is GPL-3.0-or-later and lives in the render-box-blender
repository (``blender_repo/FILES``). ``material.synth`` copies it into its output beside ``material.json``, the maps
and ``pb_materials.json`` (the Physically Based table, CC0-1.0).

Two ways to use it:

- **As a script** (``blender.render``'s ``script``, or ``exec`` in a Blender session), with the synth's outputs among
  the call's inputs in the same folder: it builds the material ``material.json`` describes and puts it on every
  object the graph named in ``objects``; a named object that is not in the scene stops the script (exit 3).
- **As a helper**: ``from pb_material import pb_material`` (the script's folder on ``sys.path``) then
  ``pb_material("Brushed steel", base="Stainless Steel")``, a Principled BSDF set from the table's measured albedo,
  metalness, roughness, IOR and the metals' F82 tint (Specular Tint), with no maps; or
  ``pb_material(maps="material.json")`` for the synth's maps.

The maps tile once per UV unit; ``uv_scale`` repeats them (a 1 m UV unit over a 2 m ``tile_m`` wants 0.5).
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))


def _table(path: str | None = None) -> dict[str, Any]:
    with open(path or os.path.join(HERE, "pb_materials.json"), encoding="utf-8") as f:
        return json.load(f)["materials"]


def principled_values(name: str, table: dict[str, Any] | None = None) -> dict[str, Any]:
    """The Principled BSDF inputs the table's measured row for ``name`` sets (case and spacing ignored)."""
    rows = table if table is not None else _table()
    key = " ".join(name.split()).lower()
    row = next((r for real, r in rows.items() if real.lower() == key), None)
    if row is None:
        raise KeyError(f"no measured material {name!r} in pb_materials.json")
    out = {"Base Color": [min(1.0, float(c)) for c in row["color"]] + [1.0], "Metallic": float(row["metalness"]),
           "Roughness": float(row["roughness"])}
    if "ior" in row:
        out["IOR"] = float(row["ior"])
    if "f82" in row and row["metalness"]:
        out["Specular Tint"] = [min(1.0, float(c)) for c in row["f82"]] + [1.0]
    if row.get("transmission"):
        out["Transmission Weight"] = float(row["transmission"])
    return out


def _image(bpy: Any, nodes: Any, path: str, colour: str, x: int, y: int) -> Any:
    node = nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(path, check_existing=True)
    node.image.colorspace_settings.name = colour
    node.location = (x, y)
    return node


def pb_material(label: str | None = None, *, base: str | None = None, maps: str | None = None,
                uv_scale: float = 1.0) -> Any:
    """A new material named ``label``: the measured values of ``base`` (a table name), or, given ``maps`` (the
    synth's ``material.json``), its albedo, roughness, metallic and normal maps over its base's measured IOR."""
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    doc = None
    if maps is not None:
        with open(maps, encoding="utf-8") as f:
            doc = json.load(f)
        base = base or doc["base"]
        label = label or doc["name"]
    if base is None:
        raise ValueError("pb_material needs base (a table name) or maps (material.synth's material.json)")
    mat = bpy.data.materials.new(label or base)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    beside = os.path.join(os.path.dirname(os.path.abspath(maps)), "pb_materials.json") if maps else None
    table = _table(beside) if beside and os.path.isfile(beside) else None
    for key, value in principled_values(base, table).items():
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = value
    if doc is None:
        return mat
    folder = os.path.dirname(os.path.abspath(maps))
    coord = nodes.new("ShaderNodeTexCoord")
    coord.location = (-1100, 0)
    mapping = nodes.new("ShaderNodeMapping")
    mapping.location = (-900, 0)
    mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, 1.0)
    links.new(coord.outputs["UV"], mapping.inputs["Vector"])
    plan = (("albedo", "sRGB", "Base Color"), ("roughness", "Non-Color", "Roughness"), ("metallic", "Non-Color", "Metallic"))
    for k, (name, colour, socket) in enumerate(plan):
        tex = _image(bpy, nodes, os.path.join(folder, doc["maps"][name]), colour, -600, 300 - 280 * k)
        links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
        links.new(tex.outputs["Color"], bsdf.inputs[socket])
    tex = _image(bpy, nodes, os.path.join(folder, doc["maps"]["normal"]), "Non-Color", -600, -560)
    links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.location = (-300, -560)
    links.new(tex.outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def assign(material: Any, names: list[str]) -> None:
    """``material`` on each named object (its first slot, added if it has none); a name not in the scene raises."""
    import bpy  # noqa: PLC0415

    missing = [n for n in names if n not in bpy.data.objects]
    if missing:
        raise KeyError(f"objects not in the scene: {', '.join(missing)}")
    for name in names:
        data = bpy.data.objects[name].data
        if data.materials:
            data.materials[0] = material
        else:
            data.materials.append(material)


def main() -> None:
    doc_path = os.path.join(os.getcwd(), "material.json")
    if not os.path.isfile(doc_path):
        doc_path = os.path.join(HERE, "material.json")
    with open(doc_path, encoding="utf-8") as f:
        objects = json.load(f).get("objects") or []
    assign(pb_material(maps=doc_path), objects)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # Blender's --python-exit-code turns this into the script's failure
        print(f"pb_material: {error}", file=sys.stderr)
        raise
