"""The image's measured proof of the ``h_style_rbd_nodes`` Blender extension: fracture, bake and keep the volume.

Run by ``images/render_cpu.sh`` after ``blender_extensions.py`` has enabled the extension, in background Blender:
``blender -b --factory-startup --python blender_extensions.py --python blender_rbd_proof.py -- --extensions
'["h_style_rbd_nodes"]'``. It makes a 2 m cube, wires the extension's fracture network onto it (``hrbd.setup``),
bakes it (``hrbd.bake``) and reads the evaluated mesh on the first and last frames. The bake stops the image unless
the cube broke into at least ``MIN_PIECES`` pieces whose summed volume stays within ``VOLUME_TOLERANCE`` of the
cube's, and the pieces fell under gravity by the last frame. It prints one ``RBD_PROOF`` line of JSON.

The measures (``shell_volume``, ``loose_parts`` and ``verdict``) are plain Python with no Blender, so a contract test
checks them on meshes whose answer is known.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Sequence

#: The fewest pieces a fractured 2 m cube may come out as.
MIN_PIECES = 2
#: The largest relative difference between the pieces' summed volume and the cube's.
VOLUME_TOLERANCE = 0.05
#: How far, in metres, the pieces' mean height must fall between the first and last frame.
MIN_DROP_M = 0.05
#: The proof's exit code when a measure fails (Blender's ``--python-exit-code`` takes a script error).
EXIT_FAIL = 4

Vec = Sequence[float]


def shell_volume(vertices: Sequence[Vec], polygons: Sequence[Sequence[int]]) -> float:
    """The signed volume a polygon mesh encloses (divergence theorem, polygons fanned into triangles from their
    first corner). Outward-facing closed shells give a positive volume; an open shell gives a meaningless one."""
    total = 0.0
    for poly in polygons:
        a = vertices[poly[0]]
        for i in range(1, len(poly) - 1):
            b, c = vertices[poly[i]], vertices[poly[i + 1]]
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return total / 6.0


def loose_parts(vertex_count: int, polygons: Sequence[Sequence[int]]) -> list[list[int]]:
    """The mesh's polygons grouped by the vertices they share: one list of polygon indices a loose part."""
    parent = list(range(vertex_count))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for poly in polygons:
        first = root(poly[0])
        for v in poly[1:]:
            other = root(v)
            if other != first:
                parent[other] = first
    parts: dict[int, list[int]] = {}
    for index, poly in enumerate(polygons):
        parts.setdefault(root(poly[0]), []).append(index)
    return list(parts.values())


def open_edges(polygons: Sequence[Sequence[int]]) -> int:
    """How many edges are used by exactly one polygon: zero for closed shells."""
    count: dict[tuple[int, int], int] = {}
    for poly in polygons:
        for i, a in enumerate(poly):
            b = poly[(i + 1) % len(poly)]
            key = (a, b) if a < b else (b, a)
            count[key] = count.get(key, 0) + 1
    return sum(1 for n in count.values() if n == 1)


def measure(vertices: Sequence[Vec], polygons: Sequence[Sequence[int]]) -> dict:
    """Pieces, open edges, summed piece volume and mean height of one evaluated mesh. Open edges are reported, not
    judged: an open piece already shows as a wrong summed volume."""
    parts = loose_parts(len(vertices), polygons)
    volume = sum(abs(shell_volume(vertices, [polygons[i] for i in part])) for part in parts)
    mean_z = sum(v[2] for v in vertices) / len(vertices) if vertices else 0.0
    return {"pieces": len(parts), "open_edges": open_edges(polygons), "volume_m3": volume, "mean_z_m": mean_z}


def verdict(original_m3: float, first: dict, last: dict) -> list[str]:
    """What fails the proof, one plain line a failure; an empty list passes."""
    faults = []
    if first["pieces"] < MIN_PIECES:
        faults.append(f"the cube came out as {first['pieces']} piece(s), fewer than {MIN_PIECES}")
    error = abs(first["volume_m3"] - original_m3) / original_m3
    if error > VOLUME_TOLERANCE:
        faults.append(f"the pieces hold {first['volume_m3']:.4f} m3 against the cube's {original_m3:.4f} m3 "
                      f"({error:.1%}, more than {VOLUME_TOLERANCE:.0%})")
    if first["mean_z_m"] - last["mean_z_m"] < MIN_DROP_M:
        faults.append(f"the pieces fell {first['mean_z_m'] - last['mean_z_m']:.3f} m, less than {MIN_DROP_M} m")
    return faults


def _evaluated(bpy, ob) -> tuple[list[tuple[float, float, float]], list[list[int]]]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = ob.evaluated_get(depsgraph).to_mesh()
    try:
        world = ob.matrix_world
        vertices = [tuple(world @ v.co) for v in mesh.vertices]
        polygons = [list(p.vertices) for p in mesh.polygons]
    finally:
        ob.evaluated_get(depsgraph).to_mesh_clear()
    return vertices, polygons


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 24
    for ob in list(scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, 3.0))
    cube = bpy.context.object
    original = abs(shell_volume([tuple(cube.matrix_world @ v.co) for v in cube.data.vertices],
                                [list(p.vertices) for p in cube.data.polygons]))
    bpy.ops.hrbd.setup(template="FRACTURE")
    result = bpy.ops.hrbd.bake()
    if result != {"FINISHED"}:
        print(f"RBD_PROOF {json.dumps({'baked': False, 'result': sorted(result)})}", flush=True)
        os._exit(EXIT_FAIL)
    scene.frame_set(scene.frame_start)
    first = measure(*_evaluated(bpy, cube))
    scene.frame_set(scene.frame_end)
    last = measure(*_evaluated(bpy, cube))
    faults = verdict(original, first, last)
    print("RBD_PROOF " + json.dumps({"baked": True, "original_m3": original, "first": first, "last": last,
                                     "faults": faults}), flush=True)
    if faults:
        print("\n".join(faults), file=sys.stderr, flush=True)
        os._exit(EXIT_FAIL)


if __name__ == "__main__":
    main()
