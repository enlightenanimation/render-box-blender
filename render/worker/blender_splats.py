"""``blender.render``'s splat sets (``params.splats``): each named Gaussian splat file as one point cloud in the scene.

Blender runs this after loading the call's ``.blend`` and before the call's own script, so the script may move, scale
or hide the splats by name. Each ``.ply`` (the 3D Gaussian splatting layout: position, ``f_dc_*`` colour, opacity,
scale and rotation per splat) is read with Blender's own ``wm.ply_import`` and each ``.spz`` with ``wm.spz_import``,
both in Blender 5.3. The object takes the file's stem as its name and sits in a ``Splats`` collection. A ``.ply``
that arrives as a mesh, not a point cloud, holds no splat attributes and is refused by name; the error ends Blender
with the scene rule's exit code (``--python-exit-code``).

What Cycles does with them (live 12-09, Blender 5.3 OptiX on an L4): splats are drawn with their own baked colour
and ignore the scene's lights; a mesh in front hides them, they hide a mesh behind them, and the depth pass carries
their depth. Import of 786,769 splats took 0.14 s.

Run as ``blender -b [file.blend] --python blender_splats.py [--python script.py] ... -- --splats '<json list>'``:
Blender's own Python, nothing else. ``splat_args`` is pure so the contract tests run it without Blender.
"""
from __future__ import annotations

import json
import os
import sys

COLLECTION = "Splats"


def splat_args(argv: list[str]) -> list[str]:
    """The list after ``--splats`` in the tail Blender leaves after ``--``; empty when there is none."""
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    for k, token in enumerate(tail):
        if token == "--splats" and k + 1 < len(tail):
            files = json.loads(tail[k + 1])
            if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
                raise SystemExit("blender_splats.py needs -- --splats <json list of files>")
            return files
    return []


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    files = splat_args(sys.argv)
    if not files:
        return
    scene = bpy.context.scene
    collection = bpy.data.collections.get(COLLECTION) or bpy.data.collections.new(COLLECTION)
    if collection.name not in scene.collection.children:
        scene.collection.children.link(collection)
    for path in files:
        before = set(bpy.data.objects)
        if path.lower().endswith(".spz"):
            bpy.ops.wm.spz_import(filepath=os.path.abspath(path))
        else:
            bpy.ops.wm.ply_import(filepath=os.path.abspath(path))
        made = [o for o in bpy.data.objects if o not in before]
        clouds = [o for o in made if o.type == "POINTCLOUD"]
        if len(clouds) != 1:
            raise RuntimeError(f"BLENDER_SPLATS refused: {path} is not a Gaussian splat file (Blender read it as "
                               f"{', '.join(sorted({o.type for o in made})) or 'nothing'}, not one point cloud)")
        cloud = clouds[0]
        cloud.name = os.path.splitext(os.path.basename(path))[0]
        for owner in list(cloud.users_collection):
            owner.objects.unlink(cloud)
        collection.objects.link(cloud)
        print(f"BLENDER_SPLATS {cloud.name} {len(cloud.data.points)} splats", flush=True)


if __name__ == "__main__":
    main()
