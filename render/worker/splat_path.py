"""``splat.camera_path``: a camera move for a Gaussian splat scene, planned from the splats themselves and, when given,
the cameras the capture was solved from (``video.camera_solve``'s ``out/cameras.json``). A splat set draws well only
near the views it was trained on, so the plan is measured against them: how far each frame strays from the nearest
capture camera, and how far it turns from that camera's view.

The scene's centre is the opacity-weighted median of the splats that are more than 10% opaque, its radius the 80th
percentile of their distance from it. ``path``: ``orbit`` circles the centre (``distance`` radii out, ``elevation``
radii up, through ``arc_deg``; a full 360 is a seamless loop), ``dolly`` slides sideways past it, ``push_in`` moves in
toward it, ``follow`` rides the capture cameras' own path, smoothed and evenly paced. Each frame looks at the centre,
except ``follow``, which looks where the smoothed capture cameras looked.

Writes ``out/path.json`` (``render.splat_path.v1``: each frame's location, look_at and lens), ``out/camera_path.py``
(a Blender script for ``blender.render``'s ``script``, with the splat file in its ``splats``: it adds the camera
``splat_path`` keyed on every frame and sets the scene's frame range, rate and size) and ``out/report.json``. numpy.

``splat.animate`` moves a splat set over time (verb ``animate``): ``dissolve`` scatters each splat along its own seeded
direction while its opacity falls, ``reveal`` sweeps a plane along an axis (splats past it are hidden, those in its band
scattered), ``field`` carries the splats through a velocity grid a simulation wrote. It writes ``out/motion.npz``
(``positions`` frames x splats x 3, ``opacity`` frames x splats in the file's logit form) and ``out/splat_motion.py``,
a Blender script that sets the named splat cloud's points from it on every frame.

``splat.proxy`` (verb ``proxy``) fits the ground plane of a splat set or a solve's ``points.ply`` (RANSAC) and a
height field over it, and writes ``out/proxy.obj``, ``out/proxy.json`` and ``out/proxy.py``: a Blender script that
imports the mesh as a shadow catcher and, given a plate, a copy that carries the plate projected from the solved
camera, unseen by the camera but seen in reflections and refractions."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping

OUT = Path("out")
SCHEMA = "render.splat_path.v1"
SENSOR_MM = 36.0
#: The most acceleration, in scene radii per second squared, a smooth move has (a 6 s orbit two radii out: 2.2).
SMOOTH_MAX = 4.0
SPLATS_MAX = 8_000_000
PATHS = ("orbit", "dolly", "push_in", "follow")
PLY_TYPES = {"float": "f4", "float32": "f4", "double": "f8", "float64": "f8", "uchar": "u1", "uint8": "u1",
             "char": "i1", "int8": "i1", "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
             "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4"}


class Absent(Exception):
    """The image does not hold what the verb needs."""


class Refusal(Exception):
    """A call that cannot be run as asked."""


class Failure(Exception):
    """The inputs gave no result worth using."""


def read_splats(path: Path, keep_all: bool = False) -> tuple[Any, Any]:
    """Positions (n x 3) and opacities in 0..1 of a 3D Gaussian splatting PLY (binary little-endian or ASCII); a file
    without ``opacity`` counts every point fully opaque."""
    import numpy as np  # noqa: PLC0415 - the gfx interpreter's
    data = path.read_bytes()
    end = data.find(b"end_header")
    if not data.startswith(b"ply") or end < 0:
        raise Refusal(f"{path.name} is not a PLY file")
    body_at = data.index(b"\n", end) + 1
    header = data[:end].decode("ascii", "replace").splitlines()
    fmt, count, props, in_vertex = None, 0, [], False
    for line in header:
        words = line.split()
        if words[:1] == ["format"]:
            fmt = words[1]
        elif words[:1] == ["element"]:
            in_vertex = words[1] == "vertex"
            if in_vertex:
                count = int(words[2])
            elif not props:
                raise Refusal(f"{path.name} has an element before its vertices, which splat.camera_path does not read")
        elif words[:1] == ["property"] and in_vertex:
            if words[1] == "list" or words[1] not in PLY_TYPES:
                raise Refusal(f"{path.name} has a vertex property splat.camera_path cannot read: {line.strip()}")
            props.append((words[2], PLY_TYPES[words[1]]))
    names = [n for n, _ in props]
    if not {"x", "y", "z"} <= set(names) or count < 1:
        raise Refusal(f"{path.name} has no vertex positions")
    if count > SPLATS_MAX:
        raise Refusal(f"{path.name} holds {count} splats; splat.camera_path reads at most {SPLATS_MAX}")
    if fmt == "binary_little_endian":
        table = np.frombuffer(data, dtype=np.dtype([(n, "<" + t) for n, t in props]), count=count, offset=body_at)
        cols = {n: table[n].astype(np.float64) for n in names}
    elif fmt == "ascii":
        rows = np.loadtxt(data[body_at:].decode("ascii").splitlines()[:count], ndmin=2)
        cols = {n: rows[:, k].astype(np.float64) for k, n in enumerate(names)}
    else:
        raise Refusal(f"{path.name} is {fmt}: splat.camera_path reads binary little-endian or ASCII PLY")
    xyz = np.stack([cols["x"], cols["y"], cols["z"]], axis=1)
    opacity = 1 / (1 + np.exp(-cols["opacity"])) if "opacity" in cols else np.ones(count)
    if keep_all:
        return xyz, cols.get("opacity", np.full(count, 10.0))
    keep = np.isfinite(xyz).all(axis=1)
    return xyz[keep], opacity[keep]


def scene_frame(xyz: Any, opacity: Any) -> tuple[Any, float, Any]:
    """The centre, radius and kept points of the scene."""
    import numpy as np  # noqa: PLC0415
    solid = opacity > 0.1
    if solid.sum() < 8:
        raise Failure("fewer than 8 splats are more than 10% opaque: there is no scene to frame")
    pts, w = xyz[solid], opacity[solid]
    centre = np.array([_weighted_median(pts[:, k], w) for k in range(3)])
    radius = float(np.percentile(np.linalg.norm(pts - centre, axis=1), 80))
    if not radius > 0:
        raise Failure("the splats sit on one point")
    return centre, radius, pts


def _weighted_median(values: Any, weights: Any) -> float:
    import numpy as np  # noqa: PLC0415
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cum, cum[-1] / 2)])


def read_cameras(path: Path) -> tuple[Any, Any]:
    """Solved capture cameras' positions and forward directions (Blender cameras look along their -Z)."""
    import numpy as np  # noqa: PLC0415
    doc = json.loads(path.read_text())
    mats = [f["matrix_world"] for f in doc.get("frames", []) if f.get("solved") and f.get("matrix_world")]
    if len(mats) < 2:
        raise Refusal(f"{path.name} holds fewer than 2 solved cameras (video.camera_solve's out/cameras.json)")
    m = np.array(mats, dtype=np.float64)
    fwd = -m[:, :3, 2]
    return m[:, :3, 3], fwd / np.linalg.norm(fwd, axis=1, keepdims=True)


def _ease(u: Any) -> Any:
    return u * u * (3 - 2 * u)


def plan(kind: str, n: int, centre: Any, radius: float, params: Mapping[str, Any], cams: tuple[Any, Any] | None):
    """Each frame's location and look_at (n x 3 each)."""
    import numpy as np  # noqa: PLC0415
    distance, elevation = float(params.get("distance", 2.0)), float(params.get("elevation", 0.3))
    up = np.array([0.0, 0.0, 1.0])
    if cams is not None:
        mean_fwd = cams[1].mean(axis=0)
        mean_fwd = mean_fwd / (np.linalg.norm(mean_fwd) or 1)
        start_dir = (cams[0].mean(axis=0) - centre)
        start_dir[2] = 0
    else:
        mean_fwd, start_dir = np.array([0.0, 1.0, 0.0]), np.array([0.0, -1.0, 0.0])
    if np.linalg.norm(start_dir) < 1e-9:
        start_dir = np.array([0.0, -1.0, 0.0])
    start_dir = start_dir / np.linalg.norm(start_dir)
    u = np.arange(n) / max(n - 1, 1)
    look = np.repeat(centre[None, :], n, axis=0)
    if kind == "orbit":
        arc = math.radians(float(params.get("arc_deg", 360)))
        full = abs(abs(arc) - 2 * math.pi) < 1e-6
        angle = arc * np.arange(n) / n if full else arc * (_ease(u) - 0.5)
        a0 = math.atan2(start_dir[1], start_dir[0])
        loc = np.stack([centre[0] + distance * radius * np.cos(a0 + angle),
                        centre[1] + distance * radius * np.sin(a0 + angle),
                        np.full(n, centre[2] + elevation * radius)], axis=1)
    elif kind == "dolly":
        side = np.cross(up, -start_dir)
        side = side / (np.linalg.norm(side) or 1)
        base = centre + start_dir * distance * radius + up * elevation * radius
        loc = base + np.outer(_ease(u) - 0.5, side) * radius
    elif kind == "push_in":
        base = centre + start_dir * distance * radius + up * elevation * radius
        loc = base + np.outer(_ease(u) * 0.4, centre - base)
    else:
        if cams is None:
            raise Refusal("path follow rides the capture's cameras: name video.camera_solve's out/cameras.json as cameras")
        pos, fwd = cams
        sigma = max(1.0, 0.08 * len(pos))
        k = np.arange(len(pos))
        weights = np.exp(-0.5 * ((k[:, None] - k[None, :]) / sigma) ** 2)
        weights /= weights.sum(axis=1, keepdims=True)
        spos, sfwd = weights @ pos, weights @ fwd
        seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spos, axis=0), axis=1))]
        if seg[-1] <= 0:
            raise Failure("the capture cameras do not move, so there is no path to follow")
        at = _ease(u) * seg[-1]
        loc = np.stack([np.interp(at, seg, spos[:, d]) for d in range(3)], axis=1)
        look_dir = np.stack([np.interp(at, seg, sfwd[:, d]) for d in range(3)], axis=1)
        depth = np.linalg.norm(centre - spos.mean(axis=0))
        look = loc + look_dir / np.linalg.norm(look_dir, axis=1, keepdims=True) * depth
    return loc, look


def measure(loc: Any, look: Any, pts: Any, radius: float, params: Mapping[str, Any], cams: tuple[Any, Any] | None):
    import numpy as np  # noqa: PLC0415
    width, height = int(params.get("width", 1920)), int(params.get("height", 1080))
    focal = float(params.get("focal_mm", 35))
    half_w = math.atan(SENSOR_MM / 2 / focal) if width >= height else math.atan(SENSOR_MM / 2 / focal * width / height)
    half_h = math.atan(math.tan(half_w) * height / width)
    sample = pts[:: max(1, len(pts) // 20000)]
    framed, up = [], np.array([0.0, 0.0, 1.0])
    for p, q in zip(loc, look):
        f = (q - p) / (np.linalg.norm(q - p) or 1)
        r = np.cross(f, up)
        r = r / (np.linalg.norm(r) or 1)
        v = np.cross(r, f)
        d = sample - p
        z = d @ f
        ok = z > 1e-6
        x, y = np.abs(d @ r)[ok] / z[ok], np.abs(d @ v)[ok] / z[ok]
        framed.append(float(((x <= math.tan(half_w)) & (y <= math.tan(half_h))).sum()) / len(sample))
    fps = int(params.get("fps", 24))
    accel = np.linalg.norm(np.diff(loc, n=2, axis=0), axis=1).max() * fps * fps / radius if len(loc) > 2 else 0.0
    checks = [{"id": "framed", "ok": bool(min(framed) >= 0.5), "value": round(min(framed), 3), "limit": 0.5,
               "note": "the least share, over every frame, of the scene's splats inside the frame"},
              {"id": "smooth", "ok": bool(accel <= SMOOTH_MAX), "value": round(float(accel), 3), "limit": SMOOTH_MAX,
               "note": "the camera's largest acceleration, in scene radii per second squared: past it the move "
                       "lurches or whips round"}]
    if cams is not None:
        pos, fwd = cams
        gaps = np.linalg.norm(loc[:, None, :] - pos[None, :, :], axis=2)
        near = gaps.argmin(axis=1)
        stray = float(gaps.min(axis=1).max() / radius)
        f = look - loc
        f = f / np.linalg.norm(f, axis=1, keepdims=True)
        turn = float(np.degrees(np.arccos(np.clip((f * fwd[near]).sum(axis=1), -1, 1))).max())
        max_offset = float(params.get("max_offset", 0.5))
        checks += [{"id": "near_capture", "ok": bool(stray <= max_offset), "value": round(stray, 3), "limit": max_offset,
                    "note": "the farthest any frame strays from its nearest capture camera, in scene radii: splats "
                            "smear and show holes away from the views they were trained on"},
                   {"id": "facing_capture", "ok": bool(turn <= 45), "value": round(turn, 1), "limit": 45,
                    "note": "the widest angle, in degrees, between a frame's view and its nearest capture camera's"}]
    return checks, framed


def camera_script(frames: list[dict[str, Any]], fps: int, width: int, height: int, focal: float) -> str:
    return (
        '"""splat.camera_path: the camera splat_path keyed on every frame (render.splat_path.v1)."""\n'
        "import bpy\n\n"
        f"FRAMES = {json.dumps([[f['location'], f['look_at']] for f in frames])}\n"
        "scene = bpy.context.scene\n"
        "data = bpy.data.cameras.new('splat_path')\n"
        f"data.lens = {focal!r}\n"
        f"data.sensor_width = {SENSOR_MM!r}\n"
        "data.sensor_fit = 'HORIZONTAL'\n"
        "cam = bpy.data.objects.new('splat_path', data)\n"
        "target = bpy.data.objects.new('splat_path_target', None)\n"
        "scene.collection.objects.link(cam)\n"
        "scene.collection.objects.link(target)\n"
        "aim = cam.constraints.new('TRACK_TO')\n"
        "aim.target = target\n"
        "aim.track_axis = 'TRACK_NEGATIVE_Z'\n"
        "aim.up_axis = 'UP_Y'\n"
        "for i, (location, look_at) in enumerate(FRAMES):\n"
        "    cam.location = location\n"
        "    target.location = look_at\n"
        "    cam.keyframe_insert('location', frame=i + 1)\n"
        "    target.keyframe_insert('location', frame=i + 1)\n"
        "scene.camera = cam\n"
        "scene.frame_start = 1\n"
        "scene.frame_end = len(FRAMES)\n"
        f"scene.render.fps = {fps}\n"
        f"scene.render.resolution_x = {width}\n"
        f"scene.render.resolution_y = {height}\n")


def camera_path(params: Mapping[str, Any], tools: Mapping[str, str]) -> dict[str, Any]:
    kind = params.get("path", "orbit")
    if kind not in PATHS:
        raise Refusal("params.path is one of " + ", ".join(PATHS))
    fps, seconds = int(params.get("fps", 24)), float(params.get("seconds", 6))
    n = max(2, round(seconds * fps))
    xyz, opacity = read_splats(Path(params["splats"]))
    centre, radius, pts = scene_frame(xyz, opacity)
    cams = read_cameras(Path(params["cameras"])) if params.get("cameras") else None
    loc, look = plan(kind, n, centre, radius, params, cams)
    checks, framed = measure(loc, look, pts, radius, params, cams)
    width, height, focal = int(params.get("width", 1920)), int(params.get("height", 1080)), float(params.get("focal_mm", 35))
    frames = [{"frame": i + 1, "location": [round(float(v), 6) for v in loc[i]],
               "look_at": [round(float(v), 6) for v in look[i]], "framed": round(framed[i], 3)} for i in range(n)]
    doc = {"schema": SCHEMA, "path": kind, "fps": fps, "frames_count": n, "lens": {"focal_mm": focal, "sensor_mm": SENSOR_MM},
           "size": [width, height], "scene": {"centre": [round(float(v), 6) for v in centre], "radius": round(radius, 6),
                                             "splats": int(len(xyz)), "solid": int(len(pts))},
           "frames": frames}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "path.json").write_text(json.dumps(doc, indent=1) + "\n")
    (OUT / "camera_path.py").write_text(camera_script(frames, fps, width, height, focal))
    report = {"op": "splat.camera_path", "path": kind, "frames": n, "cameras": cams is not None, "checks": checks,
              "failed": [c["id"] for c in checks if not c["ok"]],
              "verdict": "pass" if all(c["ok"] for c in checks) else "fail",
              "note": None if cams is not None else "no capture cameras were given, so nothing checks that the path "
                                                    "stays near the views the splats were trained on"}
    (OUT / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return {"verdict": report["verdict"], "failed": report["failed"], "frames": n, "radius": round(radius, 4)}


ANIMATE_MODES = ("dissolve", "reveal", "field")
MOTION_VALUES_MAX = 30_000_000


def _ramp(params: Mapping[str, Any], n: int) -> Any:
    import numpy as np  # noqa: PLC0415
    u = np.arange(n) / max(n - 1, 1)
    return _ease(u)


def _trilinear(grid: Any, origin: Any, spacing: Any, pts: Any) -> Any:
    """The grid's vectors (X x Y x Z x 3) at the points, held at the grid's edge outside it."""
    import numpy as np  # noqa: PLC0415
    shape = np.array(grid.shape[:3])
    g = np.clip((pts - origin) / spacing, 0, shape - 1.000001)
    i0 = np.floor(g).astype(int)
    f = g - i0
    out = np.zeros((len(pts), 3))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out += w[:, None] * grid[np.minimum(i0[:, 0] + dx, shape[0] - 1), np.minimum(i0[:, 1] + dy, shape[1] - 1),
                                         np.minimum(i0[:, 2] + dz, shape[2] - 1)]
    return out


def motion_script(cloud: str) -> str:
    return (
        '"""splat.animate: the splat cloud\'s points set from motion.npz on every frame."""\n'
        "import bpy\nimport numpy as np\n\n"
        f"CLOUD = {cloud!r}\n"
        "MOTION = np.load(bpy.path.abspath('//motion.npz') if bpy.data.filepath else 'motion.npz')\n"
        "POS, OPA = MOTION['positions'], MOTION['opacity']\n"
        "obj = bpy.data.objects[CLOUD]\n"
        "if len(obj.data.points) != POS.shape[1]:\n"
        "    raise RuntimeError(f'SPLAT_MOTION_MISMATCH {CLOUD} has {len(obj.data.points)} points, motion.npz {POS.shape[1]}')\n"
        "\n\ndef place(scene, *_):\n"
        "    k = min(max(scene.frame_current - 1, 0), len(POS) - 1)\n"
        "    obj.data.attributes['position'].data.foreach_set('vector', POS[k].astype(np.float32).ravel())\n"
        "    if 'opacity' in obj.data.attributes:\n"
        "        obj.data.attributes['opacity'].data.foreach_set('value', OPA[k].astype(np.float32))\n"
        "    obj.data.update_tag()\n\n\n"
        "bpy.app.handlers.frame_change_pre.append(place)\n"
        "bpy.context.scene.frame_start = 1\n"
        "bpy.context.scene.frame_end = len(POS)\n"
        "place(bpy.context.scene)\n")


def animate(params: Mapping[str, Any], tools: Mapping[str, str]) -> dict[str, Any]:
    import numpy as np  # noqa: PLC0415
    mode = params.get("mode", "dissolve")
    if mode not in ANIMATE_MODES:
        raise Refusal("params.mode is one of " + ", ".join(ANIMATE_MODES))
    fps, seconds = int(params.get("fps", 24)), float(params.get("seconds", 2))
    n = max(2, round(seconds * fps))
    src = Path(params["splats"])
    xyz, logit = read_splats(src, keep_all=True)
    if n * len(xyz) * 3 > MOTION_VALUES_MAX:
        raise Refusal(f"{len(xyz)} splats over {n} frames is past {MOTION_VALUES_MAX} values: shorten it or crop the splats")
    finite = np.isfinite(xyz).all(axis=1)
    centre, radius, _ = scene_frame(xyz[finite], 1 / (1 + np.exp(-logit[finite])))
    rng = np.random.default_rng(int(params.get("seed", 0)))
    strength = float(params.get("strength", 1.0))
    ramp = _ramp(params, n)
    pos = np.repeat(xyz[None, :, :], n, axis=0)
    opa = np.repeat(logit[None, :], n, axis=0).astype(np.float64)
    if mode == "dissolve":
        d = rng.normal(size=xyz.shape)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        d[:, 2] += 0.5   # drift up, as smoke and dust do
        pos += ramp[:, None, None] * strength * radius * d[None]
        opa -= ramp[:, None] * 12.0
    elif mode == "reveal":
        axis = "xyz".index(params.get("axis", "x"))
        lo, hi = np.nanpercentile(xyz[finite][:, axis], [1, 99])
        band = 0.15 * (hi - lo)
        plane = lo - band + ramp * (hi - lo + 2 * band)
        d = rng.normal(size=xyz.shape)
        for k in range(n):
            ahead = xyz[:, axis] - plane[k]
            near = np.clip(1 - np.abs(ahead) / band, 0, 1)
            pos[k] += (near * strength * 0.2 * radius)[:, None] * d
            opa[k] = np.where(ahead > band, logit - 12.0, logit - 12.0 * np.clip(ahead / band, 0, 1))
    else:
        if not params.get("field"):
            raise Refusal("mode field carries the splats through a velocity grid: name it as params.field (.npz)")
        f = np.load(params["field"])
        if not {"origin", "spacing", "velocity"} <= set(f.files):
            raise Refusal("params.field is an .npz with origin (3), spacing and velocity (X x Y x Z x 3, or "
                          "frames x X x Y x Z x 3), in scene units per second")
        vel, origin, spacing = f["velocity"].astype(np.float64), f["origin"].astype(np.float64), f["spacing"].astype(np.float64)
        if vel.ndim not in (4, 5) or vel.shape[-1] != 3:
            raise Refusal("the field's velocity is X x Y x Z x 3 or frames x X x Y x Z x 3")
        here, sub = xyz.copy(), 4
        for k in range(1, n):
            grid = vel if vel.ndim == 4 else vel[min(k - 1, len(vel) - 1)]
            for _ in range(sub):
                here = here + _trilinear(grid, origin, spacing, here) * strength / (fps * sub)
            pos[k] = here
    jumps = np.linalg.norm(np.diff(pos[:, finite], axis=0), axis=2).max(axis=1) / radius if finite.any() else np.zeros(1)
    checks = [{"id": "count", "ok": True, "value": int(len(xyz)), "limit": int(len(xyz)),
               "note": "every frame carries every splat: none is added or dropped, only moved or faded"},
              {"id": "no_jumps", "ok": bool(jumps.max() <= 0.5), "value": round(float(jumps.max()), 4), "limit": 0.5,
               "note": "the farthest any splat moves between two frames, in scene radii"}]
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / "motion.npz", positions=pos.astype(np.float32), opacity=opa.astype(np.float16))
    (OUT / "splat_motion.py").write_text(motion_script(src.stem))
    report = {"op": "splat.animate", "mode": mode, "frames": n, "splats": int(len(xyz)), "radius": round(radius, 6),
              "checks": checks, "failed": [c["id"] for c in checks if not c["ok"]],
              "verdict": "pass" if all(c["ok"] for c in checks) else "fail"}
    (OUT / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return {"verdict": report["verdict"], "frames": n, "splats": int(len(xyz))}


def proxy_script(plate: str | None, camera: str) -> str:
    lines = ['"""splat.proxy: the stand-in mesh as a shadow catcher, and the plate projected onto a copy."""',
             "import bpy", "", "before = set(bpy.data.objects)",
             "bpy.ops.wm.obj_import(filepath=bpy.path.abspath('//proxy.obj') if bpy.data.filepath else 'proxy.obj')",
             "proxy = [o for o in bpy.data.objects if o not in before][0]", "proxy.name = 'splat_proxy'",
             "proxy.is_shadow_catcher = True", "proxy.is_holdout = False"]
    if plate:
        lines += [f"PLATE, CAMERA = {plate!r}, {camera!r}",
                  "cam = bpy.data.objects.get(CAMERA) or bpy.context.scene.camera",
                  "if cam is None:", "    raise RuntimeError('SPLAT_PROXY_NO_CAMERA ' + CAMERA)",
                  "copy = proxy.copy()", "copy.data = proxy.data.copy()", "copy.name = 'splat_proxy_plate'",
                  "bpy.context.scene.collection.objects.link(copy)", "copy.is_shadow_catcher = False",
                  "copy.visible_camera = False", "copy.visible_shadow = False",
                  "copy.data.uv_layers.new(name='plate')",
                  "mod = copy.modifiers.new('plate', 'UV_PROJECT')", "mod.uv_layer = 'plate'",
                  "mod.projectors[0].object = cam",
                  "mod.aspect_x, mod.aspect_y = bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y",
                  "mat = bpy.data.materials.new('splat_proxy_plate')", "mat.use_nodes = True",
                  "nodes, links = mat.node_tree.nodes, mat.node_tree.links", "nodes.clear()",
                  "tex = nodes.new('ShaderNodeTexImage')", "tex.image = bpy.data.images.load(bpy.path.abspath('//' + PLATE) if bpy.data.filepath else PLATE)",
                  "if tex.image.source != 'FILE':", "    tex.image.source = 'MOVIE'",
                  "tex.image_user.use_auto_refresh = True",
                  "uv = nodes.new('ShaderNodeUVMap')", "uv.uv_map = 'plate'",
                  "emit = nodes.new('ShaderNodeEmission')", "out = nodes.new('ShaderNodeOutputMaterial')",
                  "links.new(uv.outputs['UV'], tex.inputs['Vector'])", "links.new(tex.outputs['Color'], emit.inputs['Color'])",
                  "links.new(emit.outputs['Emission'], out.inputs['Surface'])", "copy.data.materials.clear()",
                  "copy.data.materials.append(mat)"]
    return "\n".join(lines) + "\n"


def proxy(params: Mapping[str, Any], tools: Mapping[str, str]) -> dict[str, Any]:
    import numpy as np  # noqa: PLC0415
    xyz, opacity = read_splats(Path(params["points"]))
    centre, radius, pts = scene_frame(xyz, opacity)
    rng = np.random.default_rng(int(params.get("seed", 0)))
    tol = 0.03 * radius
    best, best_count = None, -1
    for _ in range(300):
        a, b, c = pts[rng.choice(len(pts), 3, replace=False)]
        nrm = np.cross(b - a, c - a)
        if np.linalg.norm(nrm) < 1e-12:
            continue
        nrm = nrm / np.linalg.norm(nrm)
        if nrm[2] < 0:
            nrm = -nrm
        if nrm[2] < math.cos(math.radians(35)):   # the solve's world is +Z up: a floor faces up
            continue
        count = int((np.abs((pts - a) @ nrm) < tol).sum())
        if count > best_count:
            best, best_count = (nrm, float(a @ nrm)), count
    if best is None or best_count < 0.05 * len(pts):
        raise Failure("no ground plane facing up holds 5% of the points: give a capture that sees the floor")
    nrm, off = best
    inl = pts[np.abs(pts @ nrm - off) < tol]
    cen = inl.mean(axis=0)
    _, _, vt = np.linalg.svd(inl - cen)
    nrm = vt[2] if vt[2][2] > 0 else -vt[2]
    off = float(cen @ nrm)
    u = np.cross(nrm, [1.0, 0.0, 0.0] if abs(nrm[0]) < 0.9 else [0.0, 1.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(nrm, u)
    cells = int(params.get("cells", 32))
    pu, pv, ph = (pts - cen) @ u, (pts - cen) @ v, pts @ nrm - off
    lo_u, hi_u = np.percentile(pu, [1, 99])
    lo_v, hi_v = np.percentile(pv, [1, 99])
    iu = np.clip(((pu - lo_u) / (hi_u - lo_u) * cells).astype(int), 0, cells - 1)
    iv = np.clip(((pv - lo_v) / (hi_v - lo_v) * cells).astype(int), 0, cells - 1)
    height = np.zeros((cells, cells))
    filled = 0
    for i in range(cells):
        for j in range(cells):
            h = ph[(iu == i) & (iv == j)]
            if len(h) >= 3:
                height[i, j] = max(0.0, float(np.percentile(h, 90)))
                filled += 1
    pad = np.pad(height, 1, mode="edge")
    height = sum(pad[1 + di:1 + di + cells, 1 + dj:1 + dj + cells] for di in (-1, 0, 1) for dj in (-1, 0, 1)) / 9
    gu = np.linspace(lo_u, hi_u, cells + 1)
    gv = np.linspace(lo_v, hi_v, cells + 1)
    hv = np.pad(height, ((0, 1), (0, 1)), mode="edge")
    verts = [cen + a * u + b * v + hv[i, j] * nrm for i, a in enumerate(gu) for j, b in enumerate(gv)]
    faces = [(i * (cells + 1) + j + 1, (i + 1) * (cells + 1) + j + 1, (i + 1) * (cells + 1) + j + 2, i * (cells + 1) + j + 2)
             for i in range(cells) for j in range(cells)]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "proxy.obj").write_text("# splat.proxy: ground plane and height field\n"
                                   + "".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in verts)
                                   + "".join(f"f {a} {b} {c} {d}\n" for a, b, c, d in faces))
    share = best_count / len(pts)
    doc = {"op": "splat.proxy", "plane": {"normal": [round(float(x), 6) for x in nrm], "offset": round(off, 6)},
           "ground_share": round(share, 4), "cells": cells, "cells_filled": filled, "radius": round(radius, 6),
           "max_height": round(float(height.max()), 6), "verdict": "pass" if share >= 0.1 else "fail",
           "checks": [{"id": "ground", "ok": bool(share >= 0.1), "value": round(share, 4), "limit": 0.1,
                       "note": "the share of the solid points on the fitted ground plane"}]}
    doc["failed"] = [c["id"] for c in doc["checks"] if not c["ok"]]
    (OUT / "proxy.json").write_text(json.dumps(doc, indent=1) + "\n")
    (OUT / "proxy.py").write_text(proxy_script(params.get("plate"), params.get("camera", "solve_camera")))
    return {"verdict": doc["verdict"], "ground_share": doc["ground_share"], "cells_filled": filled}
