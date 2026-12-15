# SPDX-License-Identifier: GPL-3.0-or-later
"""cloth.drape's arithmetic that needs no Blender API, with NumPy only: a thin-shell solver for paper and card, the
seam blend that makes one cycle of cloth or hair loop, and the signed gap a fitted suit keeps from a body.

blender_cloth.py imports it inside Blender (so it ships beside it in render-box-blender); the contract tests import it
without Blender.

The shell is position-based (Mueller et al. 2007, "Position based dynamics"): every edge keeps its rest length, and
every pair of triangles that share an edge keeps its signed dihedral angle, with the gradients of Bridson et al. 2003
("Simulation of clothing with folds and wrinkles"). A fold past the material's yield angle moves the pair's rest angle
by a share of the excess, so a crease stays after the force is gone: paper remembers its folds, cloth does not.
"""
from __future__ import annotations

import numpy as np

#: Thin-shell materials: bending stiffness a projection (0 to 1), the fold in radians past which a crease stays, the
#: share of the excess the rest angle keeps, and the share of velocity lost a step.
SHELLS = {"paper": (0.5, 0.2, 0.6, 0.02), "card": (0.9, 0.5, 0.25, 0.03)}
#: The densest mesh the shell solver takes: its projections are NumPy over every edge, once an iteration.
SHELL_VERTICES_MAX = 6000


def stencils(triangles):
    """The unique edges (sorted pairs) of a triangle mesh and its bending stencils: (a, b) the shared edge, c and d the
    opposite corners of its two triangles. An edge with more than two triangles keeps only its first pair."""
    seen, edges, bends = {}, [], []
    for tri in np.asarray(triangles, dtype=np.int64).reshape(-1, 3):
        for k in range(3):
            a, b, c = int(tri[k]), int(tri[(k + 1) % 3]), int(tri[(k + 2) % 3])
            key = (a, b) if a < b else (b, a)
            if key not in seen:
                seen[key] = c
                edges.append(key)
            elif seen[key] is not None:
                bends.append((key[0], key[1], seen[key], c))
                seen[key] = None
    return np.array(edges, dtype=np.int64).reshape(-1, 2), np.array(bends, dtype=np.int64).reshape(-1, 4)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def dihedral(x, bends):
    """Each stencil's signed fold angle (0 flat, up to +-pi) and its gradient for the four corners, [m, 4, 3]."""
    a, b, c, d = (x[bends[:, i]] for i in range(4))
    e = b - a
    n1, n2 = np.cross(c - a, c - b), np.cross(d - b, d - a)
    len_e = np.maximum(np.linalg.norm(e, axis=1), 1e-12)
    sq1, sq2 = np.maximum((n1 * n1).sum(1), 1e-24), np.maximum((n2 * n2).sum(1), 1e-24)
    u1, u2 = _unit(n1), _unit(n2)
    angle = np.arctan2((np.cross(u2, u1) * (e / len_e[:, None])).sum(1), np.clip((u1 * u2).sum(1), -1.0, 1.0))
    g1, g2 = n1 / sq1[:, None], n2 / sq2[:, None]
    gc = len_e[:, None] * g1
    gd = len_e[:, None] * g2
    ga = (((c - b) * e).sum(1) / len_e)[:, None] * g1 + (((d - b) * e).sum(1) / len_e)[:, None] * g2
    gb = -(((c - a) * e).sum(1) / len_e)[:, None] * g1 - (((d - a) * e).sum(1) / len_e)[:, None] * g2
    return angle, np.stack((ga, gb, gc, gd), axis=1)


def _apply(x, delta, count):
    hit = count > 0
    x[hit] += delta[hit] / count[hit, None]


def project_edges(x, inv_mass, edges, rest):
    """One Jacobi pass that pulls every edge back to its rest length, corrections averaged a vertex."""
    pa, pb = x[edges[:, 0]], x[edges[:, 1]]
    span = pb - pa
    length = np.maximum(np.linalg.norm(span, axis=1), 1e-12)
    wa, wb = inv_mass[edges[:, 0]], inv_mass[edges[:, 1]]
    total = wa + wb
    share = np.where(total > 0, (length - rest) / np.where(total > 0, total, 1.0), 0.0)
    step = (share / length)[:, None] * span
    delta, count = np.zeros_like(x), np.zeros(len(x))
    np.add.at(delta, edges[:, 0], wa[:, None] * step)
    np.add.at(delta, edges[:, 1], -wb[:, None] * step)
    np.add.at(count, edges.ravel(), 1)
    _apply(x, delta, count)


def project_bends(x, inv_mass, bends, rest_angle, stiffness):
    """One Jacobi pass that turns every stencil toward its rest angle; returns the angles it measured."""
    angle, grad = dihedral(x, bends)
    w = inv_mass[bends]
    denom = (w * (grad * grad).sum(2)).sum(1)
    gap = np.angle(np.exp(1j * (angle - rest_angle)))
    lam = np.where(denom > 1e-12, stiffness * gap / np.where(denom > 1e-12, denom, 1.0), 0.0)
    delta, count = np.zeros_like(x), np.zeros(len(x))
    for i in range(4):
        np.add.at(delta, bends[:, i], -(w[:, i] * lam)[:, None] * grad[:, i])
        np.add.at(count, bends[:, i], 1)
    _apply(x, delta, count)
    return angle


def keep_creases(angle, rest_angle, yield_angle, keep):
    """The rest angles after plastic folding: a fold past the yield keeps ``keep`` of the excess. Returns the new rest
    angles and how many stencils moved."""
    gap = np.angle(np.exp(1j * (angle - rest_angle)))
    excess = np.sign(gap) * np.maximum(np.abs(gap) - yield_angle, 0.0)
    return rest_angle + keep * excess, int(np.count_nonzero(excess))


def shell(points, triangles, *, frames, fps, material="paper", pinned=(), substeps=8, iterations=20,
          gravity=(0.0, 0.0, -9.81), collide=None, start_velocity=None):
    """Steps a thin shell for ``frames`` frames at ``fps``. points [n, 3] in metres (world space), triangles [t, 3],
    pinned the vertex indices that stay where they are, collide an optional function that takes the positions and
    returns them pushed out of every collider. Returns positions [frames, n, 3] (the first is the start) and a report
    of the creases that stayed and the worst edge stretch."""
    stiffness, yield_angle, keep, damping = SHELLS[material]
    x = np.array(points, dtype=np.float64).reshape(-1, 3)
    if len(x) > SHELL_VERTICES_MAX:
        raise ValueError(f"the shell has {len(x)} vertices, more than {SHELL_VERTICES_MAX}")
    edges, bends = stencils(triangles)
    rest = np.linalg.norm(x[edges[:, 1]] - x[edges[:, 0]], axis=1)
    rest_angle = dihedral(x, bends)[0] if len(bends) else np.zeros(0)
    inv_mass = np.ones(len(x))
    inv_mass[np.asarray(list(pinned), dtype=np.int64)] = 0.0
    v = np.zeros_like(x) if start_velocity is None else np.array(start_velocity, dtype=np.float64).reshape(x.shape)
    g = np.asarray(gravity, dtype=np.float64)
    dt = 1.0 / (float(fps) * int(substeps))
    out, creased, worst = [x.copy()], 0, 1.0
    for _frame in range(1, int(frames)):
        for _step in range(int(substeps)):
            before = x.copy()
            v = v * (1.0 - damping) + dt * g * (inv_mass > 0)[:, None]
            x = x + dt * v
            for _ in range(int(iterations)):
                project_edges(x, inv_mass, edges, rest)
                if len(bends):
                    project_bends(x, inv_mass, bends, rest_angle, stiffness)
            if collide is not None:
                x = np.where((inv_mass > 0)[:, None], np.asarray(collide(x), dtype=np.float64), x)
            if len(bends):
                rest_angle, moved = keep_creases(dihedral(x, bends)[0], rest_angle, yield_angle, keep)
                creased = max(creased, moved)
            v = (x - before) / dt
        if not np.isfinite(x).all():
            raise FloatingPointError("a shell vertex is not finite")
        worst = max(worst, float((np.linalg.norm(x[edges[:, 1]] - x[edges[:, 0]], axis=1) /
                                  np.maximum(rest, 1e-12)).max(initial=1.0)))
        out.append(x.copy())
    return np.stack(out), {"material": material, "edges": int(len(edges)), "bends": int(len(bends)),
                           "creased_stencils": creased, "max_stretch": round(worst, 4)}


def loop_seam(cycle, blend):
    """One cycle of cloth or hair made to loop. ``cycle`` is [frames + blend, n, 3]: the cycle simulated after warm
    cycles, then ``blend`` frames more. The first ``blend`` frames ease from the frames after the cycle's end into the
    cycle's own start, so the last frame leads into the first as the simulation itself would. Returns [frames, n, 3]
    and the seam's jump over the mean step between frames (near 1 when the seam is invisible)."""
    cycle = np.asarray(cycle, dtype=np.float64)
    frames = len(cycle) - int(blend)
    if frames < 2 or blend < 0:
        raise ValueError("a loop needs at least two frames after the blend")
    out = cycle[:frames].copy()
    for i in range(int(blend)):
        t = (i + 0.5) / blend
        s = t * t * (3.0 - 2.0 * t)
        out[i] = (1.0 - s) * cycle[frames + i] + s * cycle[i]
    steps = np.linalg.norm(np.diff(out, axis=0), axis=2).mean()
    jump = np.linalg.norm(out[0] - out[-1], axis=1).mean()
    return out, (float(jump / steps) if steps > 1e-12 else 0.0)


def signed_gaps(points, nearest, normals):
    """Each vertex's distance outside the body along the body's normal at the nearest point (negative inside)."""
    return ((np.asarray(points, dtype=np.float64) - np.asarray(nearest, dtype=np.float64)) *
            np.asarray(normals, dtype=np.float64)).sum(1)


def push_out(points, nearest, normals, offset):
    """Moves every vertex that sits inside the body or nearer than ``offset`` to the offset along the body's normal.
    Returns the moved points and how far each moved."""
    points = np.asarray(points, dtype=np.float64)
    gaps = signed_gaps(points, nearest, normals)
    move = np.maximum(offset - gaps, 0.0)
    return points + move[:, None] * np.asarray(normals, dtype=np.float64), move


def smooth_moves(moves, edges, passes=3):
    """Averages each vertex's move with its neighbours' so a push-out does not crumple the piece: [n, 3] moves."""
    moves = np.asarray(moves, dtype=np.float64)
    edges = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    for _ in range(int(passes)):
        total, count = moves.copy(), np.ones(len(moves))
        np.add.at(total, edges[:, 0], moves[edges[:, 1]])
        np.add.at(total, edges[:, 1], moves[edges[:, 0]])
        np.add.at(count, edges.ravel(), 1)
        moves = total / count[:, None]
    return moves
