"""The image's measured proof of the ``flip_fluids_addon`` Blender extension: a block of liquid falls and keeps its volume.

Run by ``images/render_cpu.sh`` after ``blender_extensions.py`` has enabled the extension, in background Blender:
``blender -b --factory-startup --python blender_extensions.py --python blender_flip_proof.py -- --extensions
'["flip_fluids_addon"]' --cache <folder>``. It makes a 2 m domain resting on z = 0 and a 0.8 m cube of fluid inside
it near the top, saves the scene beside the cache, bakes ``FRAMES`` frames at ``RESOLUTION`` cells across through
the add-on's own command-line bake (``flip_fluid_operators.bake_fluid_simulation_cmd``) and reads the surface meshes
the engine wrote (``bakefiles/<frame>.bobj``, the engine's binary triangle mesh). The bake stops the image unless
every frame has a surface, the liquid holds its volume within ``VOLUME_TOLERANCE`` while it falls as one body (every
leading frame whose surface stays ``AIRBORNE_CLEAR_M`` above the floor, at least ``MIN_AIRBORNE`` of them), it fell
by ``MIN_DROP_M``, and it landed on the floor and spread wider than it started. It prints one ``FLIP_PROOF`` line.

The enclosed volume is measured only in the air because a FLIP surface is meshed around particles with a fixed
padding: once the liquid lands and spreads into a thin sheet and splashes up the walls, the padding over the much
larger surface inflates the mesh's volume though the particles are conserved. A farm bake (12-14) at 40 and 64 cells
gave closed surfaces in every frame, a falling volume steady within 0.5 %, then 0.637 to 1.075 after the splash.

The measures (``read_bobj``, ``surface_volume`` and ``verdict``) are plain Python with no Blender, so a contract test
checks them on meshes whose answer is known.
"""
from __future__ import annotations

import json
import os
import struct
import sys
from typing import Sequence

#: Domain cells across its longest side, and frames baked (24 fps: one second, long enough to land and spread).
RESOLUTION = 40
FRAMES = 24
#: The largest relative change of the liquid's enclosed volume from the first frame across the frames it falls in.
VOLUME_TOLERANCE = 0.05
#: A frame counts as falling while its surface's lowest point is this far above the floor (z = 0).
AIRBORNE_CLEAR_M = 0.2
#: The falling frames needed to judge the volume (the cube starts 1.05 m up and lands near frame 10 at 24 fps).
MIN_AIRBORNE = 3
#: How far, in the engine's own units along z, the liquid's mean height must fall between the first and last frame.
MIN_DROP_M = 0.1
#: The proof's exit code when a measure fails (Blender's ``--python-exit-code`` takes a script error).
EXIT_FAIL = 4

Vec = Sequence[float]


def read_bobj(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    """Vertices and triangles of one ``.bobj`` (int32 vertex count, float32 xyz each, int32 triangle count, int32
    corners each, native little-endian, as ``ffengine/trianglemesh.py`` writes it)."""
    (nv,) = struct.unpack_from("<i", data, 0)
    flat = struct.unpack_from(f"<{3 * nv}f", data, 4)
    offset = 4 + 12 * nv
    (nt,) = struct.unpack_from("<i", data, offset)
    corners = struct.unpack_from(f"<{3 * nt}i", data, offset + 4)
    if offset + 4 + 12 * nt != len(data):
        raise ValueError(f"a .bobj of {len(data)} bytes does not hold {nv} vertices and {nt} triangles")
    vertices = [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)]
    triangles = [tuple(corners[i:i + 3]) for i in range(0, len(corners), 3)]
    return vertices, triangles  # type: ignore[return-value]


def surface_volume(vertices: Sequence[Vec], triangles: Sequence[Sequence[int]]) -> float:
    """The volume a closed triangle surface encloses (divergence theorem), unsigned so either winding reads true."""
    total = 0.0
    for a_i, b_i, c_i in triangles:
        a, b, c = vertices[a_i], vertices[b_i], vertices[c_i]
        total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                  + a[2] * (b[0] * c[1] - b[1] * c[0]))
    return abs(total) / 6.0


def measure(vertices: Sequence[Vec], triangles: Sequence[Sequence[int]]) -> dict:
    """Triangle count, enclosed volume, mean and lowest vertex height and width along x of one frame's surface."""
    mean_z = sum(v[2] for v in vertices) / len(vertices) if vertices else 0.0
    zmin = min((v[2] for v in vertices), default=0.0)
    width = (max(v[0] for v in vertices) - min(v[0] for v in vertices)) if vertices else 0.0
    return {"triangles": len(triangles), "volume": surface_volume(vertices, triangles), "mean_z": mean_z,
            "zmin": zmin, "width": width}


def verdict(frames: Sequence[dict], expected_frames: int) -> list[str]:
    """What fails the proof, one plain line a failure; an empty list passes."""
    faults = []
    if len(frames) != expected_frames:
        faults.append(f"the bake wrote {len(frames)} surface frames, not {expected_frames}")
    empty = [i for i, f in enumerate(frames) if f["triangles"] == 0]
    if empty:
        faults.append(f"{len(empty)} baked frame(s) have no liquid surface, the first at index {empty[0]}")
    if not frames or empty:
        return faults
    first, last = frames[0], frames[-1]
    airborne = []
    for frame in frames:
        if frame["zmin"] <= AIRBORNE_CLEAR_M:
            break
        airborne.append(frame)
    if len(airborne) < MIN_AIRBORNE:
        faults.append(f"the liquid fell as one body for {len(airborne)} frame(s), fewer than {MIN_AIRBORNE}")
    else:
        worst = max(airborne, key=lambda f: abs(f["volume"] - first["volume"]))
        change = abs(worst["volume"] - first["volume"]) / first["volume"]
        if change > VOLUME_TOLERANCE:
            faults.append(f"the falling liquid went from {first['volume']:.4f} to {worst['volume']:.4f} in volume "
                          f"({change:.1%}, more than {VOLUME_TOLERANCE:.0%})")
    if last["zmin"] > AIRBORNE_CLEAR_M or last["width"] <= first["width"]:
        faults.append(f"the liquid did not land and spread: its lowest point ends at {last['zmin']:.3f} and its width "
                      f"goes from {first['width']:.3f} to {last['width']:.3f}")
    if first["mean_z"] - last["mean_z"] < MIN_DROP_M:
        faults.append(f"the liquid fell {first['mean_z'] - last['mean_z']:.3f}, less than {MIN_DROP_M}")
    return faults


def surface_frames(cache: str) -> list[dict]:
    """Every surface mesh the bake wrote under ``cache/bakefiles``, measured in frame order."""
    folder = os.path.join(cache, "bakefiles")
    names = sorted(n for n in os.listdir(folder) if n.endswith(".bobj") and n[:-5].isdigit())
    frames = []
    for name in names:
        with open(os.path.join(folder, name), "rb") as handle:
            frames.append(measure(*read_bobj(handle.read())))
    return frames


def _cache_arg(argv: list[str]) -> str:
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    if "--cache" not in args or args.index("--cache") + 1 >= len(args):
        raise SystemExit("blender_flip_proof.py needs -- --cache <folder>")
    return os.path.abspath(args[args.index("--cache") + 1])


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender

    cache = _cache_arg(sys.argv)
    os.makedirs(cache, exist_ok=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.render.fps = 24
    for ob in list(scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, 1.0))
    domain = bpy.context.object
    bpy.ops.flip_fluid_operators.flip_fluid_add()
    domain.flip_fluid.object_type = "TYPE_DOMAIN"
    bpy.ops.mesh.primitive_cube_add(size=0.8, location=(0.0, 0.0, 1.45))
    fluid = bpy.context.object
    bpy.ops.flip_fluid_operators.flip_fluid_add()
    fluid.flip_fluid.object_type = "TYPE_FLUID"
    dprops = scene.flip_fluid.get_domain_properties()
    dprops.simulation.resolution = RESOLUTION
    dprops.cache.cache_directory = cache
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(cache), "flip_proof.blend"))
    result = bpy.ops.flip_fluid_operators.bake_fluid_simulation_cmd()
    try:
        frames = surface_frames(cache)
    except (OSError, ValueError, struct.error) as error:
        print("FLIP_PROOF " + json.dumps({"baked": False, "result": sorted(result), "error": str(error)}), flush=True)
        os._exit(EXIT_FAIL)
    faults = verdict(frames, FRAMES)
    print("FLIP_PROOF " + json.dumps({"baked": True, "result": sorted(result), "frames": len(frames),
                                      "first": frames[0] if frames else None, "last": frames[-1] if frames else None,
                                      "faults": faults}), flush=True)
    if faults:
        print("\n".join(faults), file=sys.stderr, flush=True)
        os._exit(EXIT_FAIL)


if __name__ == "__main__":
    main()
