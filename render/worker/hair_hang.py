# SPDX-License-Identifier: GPL-3.0-or-later
"""cloth.drape ``make: hair``: the arithmetic that needs no Blender API, with NumPy only. Hair that hangs from a head.

The method is TressFX's (AMD, MIT licence; Han and Harada 2012, "Real-time hair simulation with efficient hair style
preservation"): guide hairs of a few points each, moved by Verlet steps, drawn a little to the style they had on the still
head, each segment kept at its length, and pushed out of the body. The length is kept as in Macklin and others 2019 ("Small
steps in physics simulation"): many short steps, each segment pulled from both its ends; pulling the lower end alone feeds
energy into the hair and it flies apart. The hair's own mesh then follows the guides beside it.
blender_cloth.py calls it inside Blender; the contract tests call it without.
"""
from __future__ import annotations

import heapq

import numpy as np

#: Points on one guide, and how many guides one point of the hair follows.
GUIDE_POINTS, FOLLOWS = 16, 4
#: Steps a frame, rounds of the length constraint a step, and the share of its speed hair loses where it touches.
SUBSTEPS, ROUNDS, RUB = 24, 2, 0.08
#: How fast hair loses speed against the air and its neighbours (1/s); how hard it is drawn to its style near the root and at the
#: tip, and to the guides beside it (all three 1/s2, metres a second squared for each metre). Its weight draws 30 cm of hair with
#: 33: a style as strong as that at the tip would carry the hair about with the head, and it would not hang.
DRAG, STYLE_ROOT, STYLE_TIP, TOGETHER = 2.2, 17000.0, 8.0, 3400.0
GRAVITY = 9.81


def along_hair(points, edges, held, joins=0.006):
    """How far each point is from the held ones along the hair (m), and the point before it on that way (-1 at a held one).
    A pack's hair is many loose strips: strips that lie within ``joins`` of each other count as one."""
    n = len(points)
    near = [[] for _ in range(n)]
    for a, b in edges:
        d = float(np.linalg.norm(points[a] - points[b]))
        near[a].append((int(b), d))
        near[b].append((int(a), d))
    cells = {}
    for i, c in enumerate(np.floor(points / joins).astype(int)):
        cells.setdefault(tuple(c), []).append(i)
    around = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)]
    for (x, y, z), own in cells.items():
        others = [j for dx, dy, dz in around for j in cells.get((x + dx, y + dy, z + dz), ())]
        far = np.linalg.norm(points[own][:, None] - points[others][None], axis=2)
        for r, i in enumerate(own):
            for k in np.flatnonzero(far[r] < joins)[:12]:
                if others[k] != i:
                    near[i].append((others[k], 1.5 * float(far[r, k])))
    gone, before = np.full(n, np.inf), np.full(n, -1)
    queue = [(0.0, int(i)) for i in np.flatnonzero(held)]
    gone[held] = 0.0
    while queue:
        d, i = heapq.heappop(queue)
        if d > gone[i]:
            continue
        for j, step in near[i]:
            if d + step < gone[j]:
                gone[j], before[j] = d + step, i
                heapq.heappush(queue, (d + step, j))
    return gone, before


def guides(points, gone, before, count, least=0.05):
    """Up to ``count`` guide hairs, spread over the hair: from a point far down its way back to the held part, evened out and
    cut into GUIDE_POINTS points, root first."""
    free = np.flatnonzero(np.isfinite(gone) & (gone > least))
    if not len(free):
        return np.zeros((0, GUIDE_POINTS, 3))
    tips = []
    order = free[np.argsort(-gone[free])]
    room = max(0.012, float(np.ptp(points[free], axis=0).max()) / 20)
    for i in order:                                 # the longest first; a tip beside another's way adds nothing
        if len(tips) >= count:
            break
        if all(np.linalg.norm(points[i] - points[j]) > room for j in tips):
            tips.append(int(i))
    lines = []
    for i in tips:
        way = [i]
        while before[way[-1]] >= 0:
            way.append(int(before[way[-1]]))
        line = points[way[::-1]]
        if len(line) < 3:
            continue
        run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        fine = np.stack([np.interp(np.linspace(0, run[-1], 64), run, line[:, k]) for k in range(3)], axis=1)
        for _ in range(30):
            fine[1:-1] = 0.25 * fine[:-2] + 0.5 * fine[1:-1] + 0.25 * fine[2:]
        run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))])
        lines.append(np.stack([np.interp(np.linspace(0, run[-1], GUIDE_POINTS), run, fine[:, k]) for k in range(3)], axis=1))
    return np.array(lines)


def neighbours(lines, most=0.06):
    """Pairs of guides that hang side by side, and how far apart each of their points are."""
    pairs = set()
    for g in range(len(lines)):
        far = np.linalg.norm(lines - lines[g], axis=2).mean(axis=1)
        far[g] = np.inf
        pairs.update((min(g, int(h)), max(g, int(h))) for h in np.argsort(far)[:3] if far[h] < most)
    pairs = np.array(sorted(pairs), dtype=int).reshape(-1, 2)
    return pairs, np.linalg.norm(lines[pairs[:, 0]] - lines[pairs[:, 1]], axis=2)


def place(matrix, points):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def between(a, b, t):
    """A rigid transform on the way from ``a`` to ``b``: the turn made even by an orthogonal fit."""
    m = (1 - t) * a + t * b
    u, _s, v = np.linalg.svd(m[:3, :3])
    m[:3, :3] = u @ v
    return m


def run_up(heads, at, frames):
    """Head transforms for ``frames`` frames before the first of ``heads``: the hair falls while the head stands, then the head
    glides into the shot and arrives with its speed. ``at`` [F, 3]: where the head is. A transform's own translation is no speed:
    it says where the scene's middle went, and a nod of one degree moves that by 3 cm."""
    n = min(4, len(heads) - 1)
    speed = (np.asarray(at[n], dtype=float) - np.asarray(at[0], dtype=float)) / n if n else np.zeros(3)
    out = []
    for k in range(frames, 0, -1):
        left = min(k, frames // 2)
        matrix = np.array(heads[0], dtype=float)
        matrix[:3, 3] -= speed * (left - left * left / frames)
        out.append(matrix)
    return out


def measured(x, length):
    """The guides at their exact length, root first: what is shown, never fed back into the steps."""
    x = x.copy()
    for k in range(1, x.shape[1] - 1):
        d = x[:, k + 1] - x[:, k]
        x[:, k + 1:] += (d * (length[:, k] / np.maximum(np.linalg.norm(d, axis=1), 1e-9) - 1)[:, None])[:, None]
    return x


def swing(lines, heads, fps, collide=None, *, gravity=GRAVITY, drag=DRAG, style_root=STYLE_ROOT, style_tip=STYLE_TIP,
          together=TOGETHER, substeps=SUBSTEPS):
    """The guides at every frame [F, G, N, 3]. ``lines`` as they lie on the still head; ``heads`` [F, 4, 4] carry the still head to
    each frame; ``collide(frame, points)`` gives points moved out of the body as that frame has it."""
    G, N, _ = lines.shape
    share = np.linspace(0, 1, N)
    dt = 1.0 / (fps * substeps)
    pull = style_tip + (style_root - style_tip) * np.clip(1 - share / 0.35, 0, 1) ** 2
    pull = (1 - np.exp(-pull * dt * dt))[None, :, None]
    length = np.linalg.norm(np.diff(lines, axis=1), axis=2)
    pairs, apart = neighbours(lines)
    count = np.maximum(np.bincount(pairs.ravel(), minlength=G), 1)[:, None, None]
    hold = 1 - np.exp(-together * dt * dt)
    halves = [np.arange(1, N - 1, 2), np.arange(2, N - 1, 2)]
    x = place(heads[0], lines)
    old, out = x.copy(), [x.copy()]
    for f in range(1, len(heads)):
        for s in range(1, substeps + 1):
            here = between(heads[f - 1], heads[f], s / substeps)
            goal = place(here, lines)
            new = x + (x - old) * np.exp(-drag * dt)
            new[..., 2] -= gravity * dt * dt
            old, x = x, new
            x = x + (goal - x) * pull
            if len(pairs):                          # neither apart nor into each other, half of it each
                gap = x[pairs[:, 1]] - x[pairs[:, 0]]
                now = np.linalg.norm(gap, axis=2)
                off = gap * (hold * 0.5 * (1 - apart / np.maximum(now, 1e-6)))[..., None]
                move = np.zeros_like(x)
                np.add.at(move, pairs[:, 0], off)
                np.add.at(move, pairs[:, 1], -off)
                x = x + move / count
            x[:, :2] = goal[:, :2]
            for _ in range(ROUNDS):
                for half in halves:                 # every other segment at once: none shares a point with another
                    d = x[:, half + 1] - x[:, half]
                    now = np.maximum(np.linalg.norm(d, axis=2), 1e-9)
                    d = d * ((now - length[:, half]) / now)[..., None]
                    loose = np.where(half < 2, 0.0, 0.5)[None, :, None]
                    x[:, half] += d * loose
                    x[:, half + 1] -= d * (1 - loose)
            if collide is not None:                 # the frame's own body, met where this step's head stands
                back = here @ np.linalg.inv(heads[f])
                push = place(back, collide(f, place(np.linalg.inv(back), x[:, 2:]))) - x[:, 2:]
                x[:, 2:] += push
                met = (np.abs(push).max(axis=2) > 1e-6)[..., None]        # rounding is no touch: it would brake all hair
                old[:, 2:] += push + met * RUB * (x[:, 2:] - old[:, 2:] - push)       # skin stops hair, it does not throw it
        out.append(measured(x, length))
    return np.array(out)


def turns(lines, first):
    """A frame [.., N, 3, 3] at each guide point, its third axis down the hair, carried along without twist from ``first``."""
    way = np.gradient(lines, axis=-2)
    way /= np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9)
    frames = np.empty((*lines.shape, 3))
    last = np.broadcast_to(first, (*lines.shape[:-2], 3)).copy()
    for k in range(lines.shape[-2]):
        t = way[..., k, :]
        last = last - t * (last * t).sum(-1, keepdims=True)
        last /= np.maximum(np.linalg.norm(last, axis=-1, keepdims=True), 1e-9)
        frames[..., k, :, 0], frames[..., k, :, 1], frames[..., k, :, 2] = last, np.cross(t, last), t
    return frames


def follow(points, lines):
    """Which guide points each hair point follows: for its FOLLOWS nearest guides the guide, the place along it, its offset in
    the frames of the two guide points round that place, and the share."""
    way = lines[:, 1] - lines[:, 0]
    first = np.eye(3)[np.abs(way).argmin(axis=1)]           # the axis that lies most across each root
    frames = turns(lines, first)
    G = len(lines)
    keep = min(FOLLOWS, G)
    guide, at, off, share = [], [], [], []
    for p in points:
        a, d = lines[:, :-1], np.diff(lines, axis=1)
        t = np.clip(((p - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-12), 0, 1 - 1e-9)        # 1 is the next piece's 0
        far = np.linalg.norm(a + d * t[..., None] - p, axis=2)
        k = far.argmin(axis=1)
        far = far[np.arange(G), k]
        best = np.argsort(far)[:keep]
        k, t = k[best], t[best, k[best]]
        w = 1.0 / (far[best] + 0.004) ** 4           # the nearest guide leads: between two that part, no hair hangs in the middle
        guide.append(best)
        at.append(k + t)
        off.append(np.stack([np.einsum("gji,gj->gi", frames[best, k + e], p - lines[best, k + e]) for e in (0, 1)]))
        share.append(w / w.sum())
    return np.array(guide), np.array(at), np.array(off), np.array(share), first


def dressed(binding, lines, head):
    """The hair points for guides ``lines`` [G, N, 3] as one frame has them; ``head`` turns the still head into that frame."""
    guide, at, off, share, first = binding
    frames = turns(lines, first @ head[:3, :3].T)
    k = np.minimum(at.astype(int), lines.shape[1] - 2)
    t = at - k
    out = 0.0
    for e, part in ((0, 1 - t), (1, t)):
        spot = lines[guide, k + e] + np.einsum("pgij,pgj->pgi", frames[guide, k + e], off[:, e])
        out = out + (spot * (part * share)[..., None]).sum(axis=1)
    return out
