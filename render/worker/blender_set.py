# SPDX-License-Identifier: GPL-3.0-or-later
"""The set pieces of ``render.previs_scene.v1`` built out: what a box with a role is in a real room.

Used by ``previs_build.py`` inside Blender for tier ``built``. The rough set draws a counter as one box; here the same
box becomes a worktop on doors with a toe-kick, inside exactly the same outline, so that every place, height and
camera of the approved storyboard still holds. ``furnish`` returns the piece's object, centred on the piece's location
with the piece's own rotation; nothing it builds passes the box the scene names. Surfaces are plain: one colour and
one roughness a part, no picture. A piece may bring its own ``model`` (a .glb of the call's inputs), which is fitted
into the box instead, and a product its own ``image``, which wraps the front.

The front of a piece is the side that looks at the people (or, with none, at the middle of the set), with a longer side
preferred, so that doors, drawers and seats face the room without the scene saying so.

This file imports ``bpy``, so it is GPL-3.0-or-later and is exported to render-box-blender (``blender_repo/FILES``).
"""
from __future__ import annotations

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

import set_pose

#: How shiny each role's main surface is.
ROUGH = {"floor": 0.45, "wall": 0.9, "ceiling": 0.95, "table": 0.4, "counter": 0.35, "cabinet": 0.45, "appliance": 0.28,
         "seat": 0.9, "bed": 0.95, "textile": 0.95, "screen": 0.12, "phone": 0.15, "product": 0.3, "plant": 0.6}

#: Unit spheres already made, by segments: corners and each face's corner numbers.
SPHERES: dict = {}


class Kit:
    """One piece being put together from parts: a mesh whose faces remember their part's surface."""

    def __init__(self, name: str) -> None:
        self.name, self.mesh, self.surfaces = name, bmesh.new(), []

    def surface(self, color, roughness=0.5, metal=0.0, glow=0.0, glass=0.0) -> int:
        self.surfaces.append((tuple(color), roughness, metal, glow, glass))
        return len(self.surfaces) - 1

    def _finish(self, verts, surface: int, smooth: bool) -> None:
        for face in {f for v in verts for f in v.link_faces}:
            face.material_index = surface
            face.smooth = smooth

    def box(self, at, size, surface: int, bevel: float = 0.004, segments: int = 2, turn=None) -> None:
        matrix = Matrix.Translation(at) @ (turn or Matrix.Identity(4)) @ Matrix.Diagonal((*[max(s, 1e-4) for s in size], 1))
        verts = bmesh.ops.create_cube(self.mesh, size=1, matrix=matrix)["verts"]
        self._finish(verts, surface, False)
        bevel = min(bevel, min(size) * 0.45)
        if bevel > 2e-4:
            edges = list({e for v in verts for e in v.link_edges})
            made = bmesh.ops.bevel(self.mesh, geom=edges, offset=bevel, segments=segments, profile=0.5, affect="EDGES")
            for face in made["faces"]:
                face.material_index, face.smooth = surface, True

    def tube(self, a, b, ra: float, rb: float, surface: int, sides: int = 32) -> None:
        a, b = Vector(a), Vector(b)
        along = b - a
        matrix = Matrix.Translation((a + b) / 2) @ along.to_track_quat("Z", "Y").to_matrix().to_4x4()
        made = bmesh.ops.create_cone(self.mesh, cap_ends=True, segments=sides, radius1=ra, radius2=rb, depth=along.length,
                                     matrix=matrix)["verts"]
        self._finish(made, surface, False)
        for face in {f for v in made for f in v.link_faces if len(f.verts) == 4}:
            face.smooth = True

    def lathe(self, profile, surface: int, scale=(1, 1), sides: int = 64) -> None:
        """A turned body: ``profile`` is ``(radius, z)`` from the bottom's middle to the top's, round about Z."""
        rings = []
        for r, z in profile:
            rings.append([self.mesh.verts.new((r * scale[0] * math.cos(t), r * scale[1] * math.sin(t), z))
                          for t in (2 * math.pi * k / sides for k in range(sides))] if r > 1e-6
                         else [self.mesh.verts.new((0, 0, z))])
        for low, high in zip(rings, rings[1:]):
            for k in range(sides):
                a, b = low[k % len(low)], low[(k + 1) % len(low)]
                c, d = high[(k + 1) % len(high)], high[k % len(high)]
                corners = [v for i, v in enumerate((a, b, c, d)) if v not in (a, b, c, d)[:i]]
                if len(corners) >= 3:
                    face = self.mesh.faces.new(corners)
                    face.material_index, face.smooth = surface, True

    def sphere(self, across: int, high: int, matrix) -> list:
        """A sphere's corners. Blender's own maker looks through the whole piece each time (0.3 s a ball in a person of
        148, 23 Dec 2026), so one is made by itself and copied."""
        if (across, high) not in SPHERES:
            alone = bmesh.new()
            bmesh.ops.create_uvsphere(alone, u_segments=across, v_segments=high, radius=1)
            alone.verts.index_update()
            SPHERES[across, high] = ([v.co.copy() for v in alone.verts], [[v.index for v in f.verts] for f in alone.faces])
            alone.free()
        corners, faces = SPHERES[across, high]
        verts = [self.mesh.verts.new(matrix @ co) for co in corners]
        for face in faces:
            self.mesh.faces.new([verts[i] for i in face])
        return verts

    def ball(self, at, half, surface: int, detail: int = 24) -> None:
        verts = self.sphere(detail * 2, detail, Matrix.Translation(at) @ Matrix.Diagonal((*half, 1)))
        self._finish(verts, surface, True)

    def done(self) -> bpy.types.Object:
        bmesh.ops.recalc_face_normals(self.mesh, faces=self.mesh.faces)
        data = bpy.data.meshes.new(self.name)
        self.mesh.to_mesh(data)
        self.mesh.free()
        for i, (color, rough, metal, glow, glass) in enumerate(self.surfaces):
            mat = bpy.data.materials.new(f"MAT_{self.name}_{i}")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes["Principled BSDF"]
            bsdf.inputs["Base Color"].default_value = (*color, 1)
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metal
            if glow:
                bsdf.inputs["Emission Color"].default_value = (*color, 1)
                bsdf.inputs["Emission Strength"].default_value = glow
            if glass:       # daylight stands behind a window: the pane is bright to look at and no hindrance to a lamp
                nodes, links = mat.node_tree.nodes, mat.node_tree.links
                path, clear, mix = (nodes.new(n) for n in ("ShaderNodeLightPath", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader"))
                links.new(path.outputs["Is Shadow Ray"], mix.inputs["Fac"])
                links.new(bsdf.outputs["BSDF"], mix.inputs[1])
                links.new(clear.outputs["BSDF"], mix.inputs[2])
                links.new(mix.outputs["Shader"], nodes["Material Output"].inputs["Surface"])
            data.materials.append(mat)
        obj = bpy.data.objects.new(self.name, data)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def shade(color, k: float):
    """The same colour, lighter (k over 1) or darker."""
    return [min(1.0, c * k) for c in color]


STEEL, DARK, WOOD, LEAF, SOIL = (0.55, 0.55, 0.55), (0.03, 0.03, 0.03), (0.28, 0.16, 0.08), (0.06, 0.18, 0.04), (0.05, 0.03, 0.02)


# Each builder draws in a box of (w, d, h) about the origin, its front at -Y.

def _doors(kit: Kit, w, d, low, high, surface, metal, least=0.35) -> None:
    """A row of doors on the front between two heights, each with its gap and its handle."""
    count = max(1, round(w / 0.55)) if w > least else 1
    wide = w / count
    for i in range(count):
        x = -w / 2 + wide * (i + 0.5)
        kit.box((x, -d / 2 + 0.010, (low + high) / 2), (wide - 0.004, 0.019, high - low - 0.004), surface, 0.0025)
        side = 1 if i % 2 == 0 else -1
        z = high - 0.10 if low < 0 else low + 0.10
        kit.box((x + side * (wide / 2 - 0.045), -d / 2 + 0.003, z), (0.010, 0.006, min(0.14, (high - low) * 0.4)), metal, 0.002)


def counter(kit: Kit, c, w, d, h) -> None:
    body, top, metal = kit.surface(c, 0.45), kit.surface(shade((0.72, 0.70, 0.66), 1), 0.25), kit.surface(STEEL, 0.3, 1)
    kick = kit.surface(shade(c, 0.35), 0.7)
    lid, foot = min(0.04, h * 0.08), min(0.10, h * 0.12)
    kit.box((0, 0, h / 2 - lid / 2), (w, d, lid), top, 0.004)
    kit.box((0, 0.025, -h / 2 + foot / 2), (w - 0.02, d - 0.09, foot), kick, 0)
    kit.box((0, 0.012, (foot - lid) / 2), (w - 0.01, d - 0.05, h - lid - foot), body, 0.002)
    _doors(kit, w - 0.012, d - 0.026, -h / 2 + foot, h / 2 - lid - 0.006, body, metal)


def table(kit: Kit, c, w, d, h) -> None:
    top = kit.surface(c, 0.38)
    if h > 0.82 and d >= 0.5:       # as high as a worktop: an island or a bar, closed below
        side = kit.surface(shade((0.70, 0.69, 0.66), 1), 0.6)
        kit.box((0, 0, h / 2 - 0.02), (w, d, 0.04), top, 0.006)
        kit.box((0, 0, -0.02), (w - 0.10, d - 0.16, h - 0.04), side, 0.003)
        return
    slab, leg = min(0.035, h * 0.12), min(0.06, w * 0.08, d * 0.12)
    kit.box((0, 0, h / 2 - slab / 2), (w, d, slab), top, 0.006, 3)
    kit.box((0, 0, h / 2 - slab - 0.035), (w - 2.4 * leg, d - 2.4 * leg, 0.07), top, 0.002)
    for x in (-1, 1):
        for y in (-1, 1):
            kit.box((x * (w / 2 - leg), y * (d / 2 - leg), -slab / 2), (leg, leg, h - slab), top, 0.005)


def cabinet(kit: Kit, c, w, d, h) -> None:
    body, metal = kit.surface(c, 0.45), kit.surface(STEEL, 0.3, 1)
    kit.box((0, 0.011, 0), (w, d - 0.022, h), body, 0.002)
    if h > 1.6:
        _doors(kit, w, d, -h / 2 + 0.06, h * 0.05, body, metal)
        _doors(kit, w, d, h * 0.05, h / 2, body, metal)
    else:
        _doors(kit, w, d, -h / 2, h / 2, body, metal)


def appliance(kit: Kit, c, w, d, h) -> None:
    body, metal, dark = kit.surface(c, 0.28, 0.6), kit.surface(STEEL, 0.25, 1), kit.surface(DARK, 0.12)
    kit.box((0, 0.02, 0), (w, d - 0.04, h), body, 0.008, 3)
    if h > 1.3:                     # a fridge: a tall door above a freezer drawer
        cut = -h / 2 + h * 0.34
        for low, high in ((-h / 2 + 0.03, cut), (cut, h / 2)):
            kit.box((0, -d / 2 + 0.028, (low + high) / 2), (w - 0.004, 0.045, high - low - 0.008), body, 0.010, 3)
        kit.tube((w / 2 - 0.06, -d / 2 + 0.012, cut + 0.10), (w / 2 - 0.06, -d / 2 + 0.012, cut + 0.62), 0.011, 0.011, metal)
        kit.tube((-w / 2 + 0.10, -d / 2 + 0.012, cut - 0.07), (w / 2 - 0.10, -d / 2 + 0.012, cut - 0.07), 0.011, 0.011, metal)
    elif h > 0.6:                   # an oven or a dishwasher: a glass front under a panel
        kit.box((0, -d / 2 + 0.022, -h * 0.06), (w * 0.86, 0.02, h * 0.62), dark, 0.006)
        kit.tube((-w * 0.36, -d / 2 + 0.012, h * 0.30), (w * 0.36, -d / 2 + 0.012, h * 0.30), 0.010, 0.010, metal)
    else:                           # a thing on the worktop
        kit.box((0, -d / 2 + 0.022, 0), (w * 0.8, 0.012, h * 0.55), dark, 0.004)


def seat(kit: Kit, c, w, d, h) -> None:
    cloth = kit.surface(c, 0.92)
    if h < 0.55 or (w < 0.42 and d < 0.42):         # a stool or a pouffe
        leg = kit.surface(WOOD, 0.45)
        kit.box((0, 0, h / 2 - 0.035), (w, d, 0.07), cloth, 0.03, 4)
        for x in (-1, 1):
            for y in (-1, 1):
                kit.tube((x * w * 0.42, y * d * 0.42, -h / 2), (x * w * 0.34, y * d * 0.34, h / 2 - 0.06), 0.013, 0.017, leg)
        return
    if w < 0.72:                                    # a chair
        leg, sit = kit.surface(WOOD, 0.45), min(0.46, h * 0.52) - h / 2
        kit.box((0, 0, sit - 0.03), (w, d, 0.06), cloth, 0.02, 3)
        kit.box((0, d / 2 - 0.03, (sit + h / 2) / 2 + 0.05), (w * 0.92, 0.05, h / 2 - sit - 0.10), cloth, 0.02, 3)
        for x in (-1, 1):
            kit.box((x * (w / 2 - 0.025), -d / 2 + 0.03, (sit - h / 2) / 2 - 0.03), (0.035, 0.035, sit + h / 2 - 0.06), leg, 0.004)
            kit.box((x * (w / 2 - 0.025), d / 2 - 0.03, (sit - 0.05) / 2 + 0.02), (0.035, 0.035, h + 0 - (h / 2 - sit) * 0.35 - 0.05), leg, 0.004)
        return
    arm, foot = min(0.20, w * 0.13), 0.09           # a sofa or an armchair
    sit = min(0.44, h * 0.55) - h / 2
    leg = kit.surface(WOOD, 0.45)
    kit.box((0, 0, (-h / 2 + foot + sit - 0.14) / 2), (w, d, sit - 0.14 + h / 2 - foot), cloth, 0.03, 4)
    kit.box((0, d / 2 - 0.10, (h / 2 - h / 2 + foot) / 2), (w, 0.20, h - foot), cloth, 0.05, 5)
    for x in (-1, 1):
        kit.box((x * (w / 2 - arm / 2), -0.01, (-h / 2 + foot + sit + 0.17) / 2), (arm, d - 0.02, sit + 0.17 + h / 2 - foot), cloth, 0.05, 5)
    count = max(1, round((w - 2 * arm) / 0.75))
    wide = (w - 2 * arm) / count
    for i in range(count):
        x = -w / 2 + arm + wide * (i + 0.5)
        kit.box((x, -0.10, sit - 0.07), (wide - 0.008, d - 0.22, 0.17), cloth, 0.045, 5)
        kit.box((x, d / 2 - 0.25, sit + 0.02 + (h / 2 - sit) * 0.48), (wide - 0.012, 0.17, (h / 2 - sit) * 0.92), cloth, 0.06, 5,
                Matrix.Rotation(math.radians(-9), 4, "X"))
    for x in (-1, 1):
        for y in (-1, 1):
            kit.tube((x * (w / 2 - 0.08), y * (d / 2 - 0.08), -h / 2), (x * (w / 2 - 0.08), y * (d / 2 - 0.08), -h / 2 + foot + 0.02), 0.016, 0.022, leg)


def bed(kit: Kit, c, w, d, h) -> None:
    frame, sheet, cover = kit.surface(WOOD, 0.5), kit.surface((0.78, 0.77, 0.74), 0.95), kit.surface(c, 0.95)
    base = h * 0.42
    kit.box((0, 0, -h / 2 + base / 2), (w, d, base), frame, 0.01)
    kit.box((0, 0, -h / 2 + base + h * 0.22), (w - 0.06, d - 0.06, h * 0.44), sheet, 0.05, 5)
    kit.box((0, -d * 0.14, h * 0.30), (w, d * 0.70, h * 0.22), cover, 0.05, 5)
    count = 2 if w > 1.2 else 1
    for i in range(count):
        kit.box(((i - (count - 1) / 2) * w * 0.47, d * 0.36, h * 0.38), (w * (0.42 if count == 2 else 0.7), d * 0.19, h * 0.22), sheet, 0.06, 5)


def window(kit: Kit, c, w, d, h) -> None:
    frame, pane = kit.surface((0.80, 0.80, 0.78), 0.4), kit.surface(c, 0.1, 0, 2.0, 1)
    bar, deep = min(0.055, w * 0.1), max(d, 0.03)
    kit.box((0, deep * 0.30, 0), (w - bar, deep * 0.2, h - bar), pane, 0)
    for x in (-1, 0, 1) if w > 0.8 else (-1, 1):
        kit.box((x * (w / 2 - bar / 2), 0, 0), (bar if x else bar * 0.8, deep, h), frame, 0.004)
    for z in (-1, 1):
        kit.box((0, 0, z * (h / 2 - bar / 2)), (w, deep, bar), frame, 0.004)


def door(kit: Kit, c, w, d, h) -> None:
    leaf, frame, metal = kit.surface(c, 0.5), kit.surface((0.75, 0.74, 0.71), 0.5), kit.surface(STEEL, 0.25, 1)
    bar = min(0.07, w * 0.1)
    kit.box((0, 0.004, 0), (w - 2 * bar, d * 0.6, h), leaf, 0.003)
    for z, tall in ((h * 0.22, h * 0.42), (-h * 0.27, h * 0.32)):
        kit.box((0, -d * 0.28, z), (w - 2 * bar - 0.22, d * 0.2, tall), leaf, 0.008)
    for x in (-1, 1):
        kit.box((x * (w / 2 - bar / 2), 0, 0), (bar, d, h), frame, 0.004)
    kit.box((0, 0, h / 2 - bar / 2), (w, d, bar), frame, 0.004)
    kit.tube((w / 2 - bar - 0.06, -d / 2 + 0.008, 0), (w / 2 - bar - 0.17, -d / 2 + 0.008, 0), 0.008, 0.008, metal)


def screen(kit: Kit, c, w, d, h) -> None:
    shell, glass = kit.surface(DARK, 0.4), kit.surface(c, 0.08)
    thin = min(d, 0.05)
    kit.box((0, 0, 0), (w, thin, h), shell, min(0.006, thin * 0.3))
    kit.box((0, -thin / 2 + 0.0005, 0), (w - 0.02 if w > 0.3 else w * 0.94, 0.001, h - 0.02 if h > 0.3 else h * 0.94), glass, 0)


def phone(kit: Kit, c, w, d, h) -> None:
    shell, glass = kit.surface(c, 0.3), kit.surface(DARK, 0.06)
    size = [w, d, h]
    thin = size.index(min(size))
    kit.box((0, 0, 0), size, shell, max(size) * 0.05, 4)
    face, at = [s * 0.94 for s in size], [0.0, 0.0, 0.0]
    face[thin], at[thin] = 0.0006, -size[thin] / 2 - 0.0001 if thin == 1 else size[thin] / 2
    kit.box(at, face, glass, 0)


def plant(kit: Kit, c, w, d, h) -> None:
    pot, soil, leaf = kit.surface((0.62, 0.52, 0.44), 0.8), kit.surface(SOIL, 1), kit.surface(c, 0.55)
    tall, r = min(h * 0.32, 0.38), min(w, d) * 0.30
    kit.lathe([(0, -h / 2), (r * 0.74, -h / 2), (r, -h / 2 + tall), (r * 0.9, -h / 2 + tall), (r * 0.86, -h / 2 + tall * 0.9)], pot)
    kit.lathe([(r * 0.86, -h / 2 + tall * 0.9), (0, -h / 2 + tall * 0.9)], soil)
    root, count = -h / 2 + tall * 0.9, 26
    for i in range(count):          # leaves on a golden-angle turn, the inner ones steeper
        turn, out = i * 2.39996, 0.25 + 0.75 * (i / count)
        reach = [math.cos(turn) * out * (w / 2 - 0.01), math.sin(turn) * out * (d / 2 - 0.01)]
        top = root + (h / 2 - root) * (1.0 - 0.55 * (i / count))
        steps, last = 7, None
        blade = 0.10 * min(w, d) + 0.012
        side = Vector((-math.sin(turn), math.cos(turn), 0))
        for k in range(steps + 1):
            t = k / steps
            p = Vector((reach[0] * t, reach[1] * t, root + (top - root) * math.sin(min(1.0, t * 1.25) * math.pi / 2) - 0.10 * h * max(0, t - 0.75)))
            wide = blade * math.sin(math.pi * (0.06 + 0.94 * t) ** 0.8) + 0.002
            pair = (kit.mesh.verts.new(p - side * wide), kit.mesh.verts.new(p + side * wide))
            if last:
                face = kit.mesh.faces.new((last[0], last[1], pair[1], pair[0]))
                face.material_index, face.smooth = leaf, True
            last = pair


def lamp(kit: Kit, c, w, d, h) -> None:
    metal, glow = kit.surface(STEEL, 0.35, 1), kit.surface(c, 0.8, 0, 3.0)
    r, tall = min(w, d) / 2, min(h * 0.32, 0.34)
    kit.lathe([(0, -h / 2), (r * 0.62, -h / 2), (r * 0.62, -h / 2 + 0.02), (0, -h / 2 + 0.02)], metal)
    kit.tube((0, 0, -h / 2 + 0.02), (0, 0, h / 2 - tall * 0.6), 0.010, 0.010, metal)
    kit.lathe([(r, h / 2 - tall), (r * 0.72, h / 2), (r * 0.70, h / 2), (r * 0.98, h / 2 - tall)], glow)


def textile(kit: Kit, c, w, d, h) -> None:
    cloth = kit.surface(c, 0.97)
    if h < 0.03:                    # a rug
        kit.box((0, 0, 0), (w, d, h), cloth, h * 0.45, 3)
        return
    if d < 0.12 and h > 0.8:        # a curtain: folds the whole way down
        folds, n = max(4, round(w / 0.11)), max(4, round(w / 0.11)) * 10
        rows = [[kit.mesh.verts.new((-w / 2 + w * i / n, (d / 2 - 0.005) * math.sin(2 * math.pi * folds * i / n + 0.35 * j) * (0.75 + 0.05 * j),
                                     h / 2 - h * j / 4)) for i in range(n + 1)] for j in range(5)]
        for a, b in zip(rows, rows[1:]):
            for i in range(n):
                face = kit.mesh.faces.new((a[i], b[i], b[i + 1], a[i + 1]))
                face.material_index, face.smooth = cloth, True
        return
    layers = max(2, min(6, round(h / 0.035)))       # folded, one lap on the other
    for i in range(layers):
        k = 1 - 0.03 * (i % 2)
        kit.box((0.004 * (i % 3 - 1), 0, -h / 2 + h * (i + 0.5) / layers), (w * k, d * k, h / layers * 0.98), cloth, h / layers * 0.45, 4)


def dish(kit: Kit, piece, w, d, h) -> None:
    """A round thing one eats or drinks from, or keeps food in, with what is in it in the piece's second colour."""
    shape, r = piece["shape"], 0.5
    main, food = kit.surface(piece["color"], 0.28), kit.surface(piece["color_2"] or piece["color"], 0.6)
    full = bool(piece["color_2"])       # nothing is in it that the scene does not name
    if shape == "bowl":
        wall = [(0.0, -0.5), (0.26, -0.5), (0.27, -0.46), (0.40, -0.25), (0.48, 0.10), (0.5, 0.5)]
        kit.lathe([(x, z * h) for x, z in wall + [(0.47, 0.5), (0.45, 0.12), (0.37, -0.20), (0.0, -0.40)]], main, (w, d))
        if full:
            kit.lathe([(0.0, 0.0), (0.452, 0.16 * h), (0.40, 0.27 * h), (0.22, 0.38 * h), (0.0, 0.42 * h)], food, (w, d))
    elif shape == "plate":
        kit.lathe([(x, z * h) for x, z in [(0.0, -0.5), (0.28, -0.5), (0.5, 0.42), (0.5, 0.5), (0.48, 0.5), (0.31, -0.1), (0.0, -0.1)]], main, (w, d))
        if full:
            kit.lathe([(0.0, -0.1 * h), (0.27, -0.1 * h), (0.24, 0.25 * h), (0.0, 0.5 * h)], food, (w, d))
    elif shape == "cup":
        k = 0.8 if w >= d else 1.0        # room for the handle inside the size
        kit.lathe([(x * k, z * h) for x, z in [(0.0, -0.5), (0.42, -0.5), (0.5, -0.42), (0.5, 0.5), (0.45, 0.5), (0.45, -0.38), (0.0, -0.38)]], main, (w, d))
        if full:
            kit.lathe([(0.0, 0.30 * h), (0.449 * k, 0.30 * h), (0.0, 0.32 * h)], food, (w, d))
        if k < 1:
            turns = [(w * (0.39 + 0.105 * math.sin(math.pi * i / 8)), 0, h * 0.30 * math.cos(math.pi * i / 8)) for i in range(9)]
            for a, b in zip(turns, turns[1:]):
                kit.tube(a, b, h * 0.045, h * 0.045, main, 14)
    elif shape == "jar":
        cut = h * 0.36
        kit.lathe([(0, -h / 2), (r * 0.90, -h / 2), (r * 0.98, -h * 0.45), (r * 0.98, cut - 0.10 * h), (r * 0.86, cut), (0, cut)], main, (w, d))
        kit.lathe([(0, cut), (r * 0.92, cut), (r * 0.92, h / 2 - 0.002), (r * 0.89, h / 2), (0, h / 2)], food, (w, d))
    else:
        goods(kit, piece["color"], w, d, h, "cylinder", piece["color_2"])


def goods(kit: Kit, c, w, d, h, kind: str, second=None) -> None:
    """A product or a prop: a jar, tube or bottle for a cylinder, a bowl for a flat sphere, a box with soft edges."""
    main = kit.surface(c, 0.32)
    r = 0.5
    if kind == "cylinder":
        lid = kit.surface(second or (0.55, 0.54, 0.52), 0.35)
        if h > 2.2 * max(w, d):     # a bottle: shoulder, neck and cap
            kit.lathe([(0, -h / 2), (r * 0.94, -h / 2), (r, -h / 2 + 0.03 * h), (r, h * 0.18), (r * 0.42, h * 0.32), (r * 0.40, h * 0.37), (0, h * 0.37)], main, (w, d))
            kit.lathe([(0, h * 0.37), (r * 0.44, h * 0.37), (r * 0.44, h / 2 - 0.004), (r * 0.40, h / 2), (0, h / 2)], lid, (w, d))
        elif min(w, d) > 0.02:      # a jar or a tin: a lid a little wider than its neck
            cut = h / 2 - min(0.022, h * 0.22)
            kit.lathe([(0, -h / 2), (r * 0.93, -h / 2), (r * 0.99, -h / 2 + 0.05 * h), (r * 0.99, cut - 0.06 * h), (r * 0.93, cut), (0, cut)], main, (w, d))
            kit.lathe([(0, cut), (r, cut), (r, h / 2 - 0.002), (r * 0.96, h / 2), (0, h / 2)], lid, (w, d))
        else:                       # a pen, a stick, a wick
            kit.lathe([(0, -h / 2), (r, -h / 2), (r, h / 2), (0, h / 2)], main, (w, d))
    elif kind == "sphere" and h < 0.8 * min(w, d):  # a bowl, open at the top
        wall = [(0.0, -0.5), (0.26, -0.5), (0.27, -0.46), (0.40, -0.25), (0.48, 0.10), (0.5, 0.5)]
        inner = [(x * 0.94, z + 0.045 * (1 - (z + 0.5))) for x, z in reversed(wall[2:])] + [(0.0, -0.40)]
        kit.lathe([(x, z * h) for x, z in wall + inner], main, (w, d))
    elif kind == "sphere":
        kit.ball((0, 0, 0), (w / 2, d / 2, h / 2), main)
    else:
        kit.box((0, 0, 0), (w, d, h), main, min(w, d, h) * 0.06, 4)


def vehicle(kit: Kit, c, w, d, h) -> None:
    body, glass, tyre = kit.surface(c, 0.2), kit.surface(DARK, 0.05), kit.surface((0.02, 0.02, 0.02), 0.8)
    r = min(h * 0.23, w * 0.09)
    kit.box((0, 0, -h * 0.13), (w, d, h * 0.46), body, 0.09, 6)
    kit.box((-w * 0.04, 0, h * 0.27), (w * 0.52, d * 0.86, h * 0.45), glass, 0.14, 6)
    kit.box((-w * 0.04, 0, h * 0.475), (w * 0.40, d * 0.76, h * 0.05), body, 0.02, 3)
    for x in (-0.31, 0.31):
        for y in (-1, 1):
            kit.tube((x * w, y * (d / 2 - 0.20), -h / 2 + r), (x * w, y * (d / 2 - 0.01), -h / 2 + r), r, r, tyre, 40)


def building(kit: Kit, c, w, d, h) -> None:
    wall, glass = kit.surface(c, 0.9), kit.surface((0.10, 0.14, 0.18), 0.08)
    kit.box((0, 0, 0), (w, d, h), wall, 0.03)
    floors, bays = max(1, round(h / 3.1)), max(1, round(w / 2.4))
    for f in range(floors):
        for b in range(bays):
            for y in (-1, 1):
                kit.box((-w / 2 + w * (b + 0.5) / bays, y * d / 2, -h / 2 + h * (f + 0.55) / floors), (w / bays * 0.55, 0.05, h / floors * 0.52), glass, 0)


def slab(kit: Kit, c, w, d, h, role: str) -> None:
    kit.box((0, 0, 0), (w, d, max(h, 0.002)), kit.surface(c, ROUGH.get(role, 0.8)), 0)


BUILT = {"counter": counter, "table": table, "cabinet": cabinet, "appliance": appliance, "seat": seat, "bed": bed,
         "window": window, "door": door, "screen": screen, "phone": phone, "plant": plant, "lamp": lamp, "textile": textile,
         "vehicle": vehicle, "building": building}
FLAT = {"floor", "ground", "road", "wall", "ceiling", "sign"}
#: Roles whose front matters: turned so that it looks at the people.
FACING = {"counter", "cabinet", "appliance", "seat", "bed", "window", "door", "screen", "phone", "table"}


#: Shapes with a body of their own here, and shapes that are what a role already builds; the others use the rough bodies.
DISHES = {"bowl", "plate", "cup", "jar", "bottle"}
SHAPED = {"table": "table", "car": "vehicle"}


def quarter(piece, middle) -> int:
    """How many quarter turns bring the front (-Y) to the side that looks at ``middle``; a long side counts for more."""
    if piece.get("role") not in FACING or any(abs(a) > 1e-6 for a in piece["rotation_deg"][:2]):
        return 0
    turn = math.radians(piece["rotation_deg"][2])
    to = Vector((middle[0] - piece["location"][0], middle[1] - piece["location"][1]))
    if to.length < 1e-3:
        return 0
    to.normalize()
    best = []
    for k in range(4):
        a = turn - math.pi / 2 + k * math.pi / 2
        width = piece["size"][0] if k % 2 == 0 else piece["size"][1]
        other = piece["size"][1] if k % 2 == 0 else piece["size"][0]
        best.append((math.cos(a) * to.x + math.sin(a) * to.y + 0.9 * (width - other) / max(width, other), -k, k))
    return max(best)[2]


def fit_model(piece, path: str) -> bpy.types.Object:
    """A model of the call's inputs, scaled as a whole to stand in the piece's box, its foot on the box's floor."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
    made = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in made if o.type == "MESH"]
    if not meshes:
        raise ValueError(f"{path} holds no mesh")
    bpy.context.view_layer.update()
    corners = [o.matrix_world @ Vector(v) for o in meshes for v in o.bound_box]
    low, high = (Vector([f(p[i] for p in corners) for i in range(3)]) for f in (min, max))
    k = min(s / max(1e-6, high[i] - low[i]) for i, s in enumerate(piece["size"]))
    root = bpy.data.objects.new(f"MODEL_{piece['id']}", None)
    bpy.context.scene.collection.objects.link(root)
    move = Matrix.Translation((0, 0, -piece["size"][2] / 2)) @ Matrix.Scale(k, 4) @ Matrix.Translation(
        (-(low.x + high.x) / 2, -(low.y + high.y) / 2, -low.z))
    for o in made:
        if o.parent is None:
            world = o.matrix_world.copy()
            o.parent = root
            o.matrix_world = move @ world
    return root


def furnish(piece, color, middle) -> bpy.types.Object:
    """The piece as it is in a room, about its own centre; the caller names and places it."""
    if piece.get("model"):
        return fit_model(piece, piece["model"])
    role, kind = piece.get("role"), piece["kind"]
    w, d, h = piece["size"]
    kit = Kit(f"SET_{piece['id']}")
    turns = quarter(piece, middle)
    if turns % 2:
        w, d = d, w
    shape = set_pose.shape_of(piece)
    if shape in DISHES:
        dish(kit, {**piece, "shape": shape}, w, d, h)
    elif shape in SHAPED:
        BUILT[SHAPED[shape]](kit, color, w, d, h)
    elif shape:
        solids(     # the rough drawing's own bodies, for a shape nobody has built out yet
            kit, set_pose.shaped({**piece, "location": [0, 0, 0], "rotation_deg": [0, 0, 0], "size": [w, d, h]}), 0.45)
    elif role in BUILT and kind in ("box", "cylinder", "sphere"):
        BUILT[role](kit, color, w, d, h)
    elif role in FLAT or kind in ("plane", "card"):
        slab(kit, color, w, d, h, role or "")
    else:
        goods(kit, color, w, d, h, kind)
    obj = kit.done()
    if turns:
        obj.data.transform(Matrix.Rotation(turns * math.pi / 2, 4, "Z"))
    return obj


def unwrap(obj, name: str, turn_deg: float) -> None:
    """A UV map in metres: each face is laid out flat along the axis it looks to, so a picture keeps its real size and
    a normal picture knows which way is up on every side. ``turn_deg`` turns the picture on all of them."""
    mesh = obj.data
    uvs = mesh.uv_layers.get(name) or mesh.uv_layers.new(name=name)
    c, s = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
    for face in mesh.polygons:
        axis = max(range(3), key=lambda i: abs(face.normal[i]))
        across, up = ((1, 2), (0, 2), (0, 1))[axis]
        for corner in face.loop_indices:
            at = mesh.vertices[mesh.loops[corner].vertex_index].co
            uvs.data[corner].uv = (at[across] * c + at[up] * s, at[up] * c - at[across] * s)


def wear(obj, surface, part: int = 0) -> None:
    """A piece's main surface (``part`` 0) or its second made of pictures, at their real size."""
    laid = f"surface_{part}"
    space = bpy.data.materials.new(f"SURFACE_{obj.name}_{part}")
    space.use_nodes = True
    nodes, links = space.node_tree.nodes, space.node_tree.links
    bsdf, where, scale = nodes["Principled BSDF"], nodes.new("ShaderNodeUVMap"), nodes.new("ShaderNodeMapping")
    where.uv_map = laid
    scale.inputs["Scale"].default_value = [1 / surface["size_m"]] * 3
    links.new(where.outputs["UV"], scale.inputs["Vector"])

    def picture(name: str, data: bool):
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(os.path.abspath(surface[name]), check_existing=True)
        if data:
            tex.image.colorspace_settings.name = "Non-Color"
        links.new(scale.outputs["Vector"], tex.inputs["Vector"])
        return tex.outputs["Color"]
    links.new(picture("color", False), bsdf.inputs["Base Color"])
    if surface.get("roughness"):
        links.new(picture("roughness", True), bsdf.inputs["Roughness"])
    if surface.get("arm"):
        parts = nodes.new("ShaderNodeSeparateColor")
        links.new(picture("arm", True), parts.inputs["Color"])
        links.new(parts.outputs["Green"], bsdf.inputs["Roughness"])
        links.new(parts.outputs["Blue"], bsdf.inputs["Metallic"])
    if surface.get("normal"):
        lean = nodes.new("ShaderNodeNormalMap")
        lean.uv_map = laid
        links.new(picture("normal", True), lean.inputs["Color"])
        links.new(lean.outputs["Normal"], bsdf.inputs["Normal"])
    for piece in (obj, *obj.children_recursive):
        if piece.type == "MESH" and len(piece.data.materials) > part:
            unwrap(piece, laid, surface["turn_deg"])
            piece.data.materials[part] = space


def solids(kit: Kit, bodies, roughness: float = 0.7) -> None:
    """The plain bodies ``worker/set_pose.py`` describes (``set_pose.Body``), each in its own colour."""
    colors = {}
    for body in bodies:
        key = (tuple(body.color), body.glow)
        if key not in colors:
            colors[key] = kit.surface(body.color, roughness, glow=body.glow)
        if body.kind == "capsule":
            a, b, ra, rb = body.ends
            if (Vector(b) - Vector(a)).length > 1e-5:
                kit.tube(a, b, ra, rb, colors[key], 28)
            kit.ball(a, (ra, ra, ra), colors[key], 14)
            kit.ball(b, (rb, rb, rb), colors[key], 14)
            continue
        place = Matrix.Translation(body.center) @ Matrix(body.axes).transposed().to_4x4()
        half = Matrix.Diagonal((*body.half, 1))
        if body.kind == "ellipsoid":
            verts = kit.sphere(40, 24, place @ half)
        elif body.kind == "cylinder":
            verts = bmesh.ops.create_cone(kit.mesh, cap_ends=True, segments=40, radius1=1, radius2=1, depth=2, matrix=place @ half)["verts"]
        elif body.kind == "dome":       # the lower half of a ball
            verts = kit.sphere(40, 24, Matrix.Identity(4))
            bmesh.ops.delete(kit.mesh, geom=[v for v in verts if v.co.z > 1e-4], context="VERTS")
            verts = [v for v in verts if v.is_valid]
            rim = [e for e in {e for v in verts for e in v.link_edges} if all(abs(v.co.z) < 1e-4 for v in e.verts)]
            if not getattr(body, "open", False):
                bmesh.ops.contextual_create(kit.mesh, geom=rim)
            bmesh.ops.transform(kit.mesh, matrix=place @ half, verts=verts)
        else:
            verts = bmesh.ops.create_cube(kit.mesh, size=2, matrix=place @ half)["verts"]
        if getattr(body, "open", False):        # no top: one looks in
            up = Vector(body.axes[2]).normalized()
            faces = {f for v in verts for f in v.link_faces}
            rim = [f for f in faces if (f.calc_center_median() - Vector(body.center)).dot(up) > body.half[2] * 0.98]
            bmesh.ops.delete(kit.mesh, geom=rim, context="FACES_ONLY")
        kit._finish(verts, colors[key], body.kind == "ellipsoid")


def clay_body(name: str, bodies) -> bpy.types.Object:
    """A person as plain bodies, for a figure without its own file."""
    kit = Kit(name)
    solids(kit, bodies)
    return kit.done()


#: Words in a garment's name that say it is not a shirt or trousers.
SHOES = ("shoe", "boot", "sock", "sneaker", "sandal", "hat", "glass")


def dye(meshes, top, bottom) -> list[str]:
    """A dressed figure's clothes made plain, in the two colours the scene gives it: no print a script did not ask for.
    A suit of shirt and trousers in one mesh is told apart by its loose parts. Returns the garments dyed."""
    done = []
    for obj in meshes:
        kind, name = str(obj.get("MPFB_GEN_object_type", "")), obj.name.lower()
        worn = kind.lower() == "clothes" or any(w in name for w in ("suit", "shirt", "dress", "pants", "jeans", "skirt", "sweater"))
        if not worn or any(w in name for w in SHOES):
            continue
        data = obj.data
        parent = list(range(len(data.vertices)))

        def root(v: int) -> int:
            while parent[v] != v:
                parent[v] = parent[parent[v]]
                v = parent[v]
            return v
        for edge in data.edges:
            a, b = root(edge.vertices[0]), root(edge.vertices[1])
            parent[a] = b
        height: dict[int, list[float]] = {}
        for v in data.vertices:
            low_high = height.setdefault(root(v.index), [v.co.z, v.co.z])
            low_high[0], low_high[1] = min(low_high[0], v.co.z), max(low_high[1], v.co.z)
        ends = [z for pair in height.values() for z in pair]
        low, high = min(ends), max(ends)
        chest = low + (high - low) * 0.80 if low < high * 0.35 else low       # a shirt alone has no trousers under it
        if "pants" in name or "jeans" in name or "skirt" in name:
            chest = float("inf")
        slots = []
        for word, color in (("top", top), ("bottom", bottom)):
            cloth = (data.materials[0].copy() if data.materials and data.materials[0] else bpy.data.materials.new("cloth"))
            cloth.name, cloth.use_nodes = f"DYED_{obj.name}_{word}", True
            for node in cloth.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    socket = node.inputs["Base Color"]
                    for link in list(socket.links):
                        cloth.node_tree.links.remove(link)
                    socket.default_value = (*color, 1)
                    node.inputs["Roughness"].default_value = 0.85
            data.materials.append(cloth)
            slots.append(len(data.materials) - 1)
        for face in data.polygons:
            face.material_index = slots[0] if height[root(face.vertices[0])][1] >= chest else slots[1]
        done.append(obj.name)
    return done


def settle(pieces) -> dict[str, float]:
    """How far each small thing is lifted out of the table, counter or cabinet it was drawn into, in metres by id: the
    rough set places a bowl by its middle and does not mind a base 3 cm deep in the wood."""
    lifts = {}
    for small in pieces:
        if small.get("role") in FLAT or max(small["size"][:2]) > 0.6 or any(abs(a) > 1e-6 for a in small["rotation_deg"][:2]):
            continue
        foot = small["location"][2] - small["size"][2] / 2
        for under in pieces:
            if under.get("role") not in ("table", "counter", "cabinet", "bed", "seat") or under is small:
                continue
            top = under["location"][2] + under["size"][2] / 2
            over = all(abs(small["location"][i] - under["location"][i]) < under["size"][i] / 2 for i in (0, 1))
            if over and 1e-4 < top - foot < min(0.08, small["size"][2] * 0.6):
                lifts[small["id"]] = max(lifts.get(small["id"], 0.0), round(top - foot, 4))
    return lifts


def cut_openings(walls, windows) -> int:
    """A hole in each wall where a window or a door stands in it or on it, so that light comes through the wall."""
    cut = 0
    for wall, wpiece in walls:
        for opening in windows:
            size, thin = list(wpiece["size"]), min(range(3), key=lambda i: wpiece["size"][i])
            inside = all(abs(opening["location"][i] - wpiece["location"][i]) <= size[i] / 2 + (0.15 if i == thin else -0.02)
                         for i in range(3))
            if not inside or any(abs(a) > 1e-6 for a in (*wpiece["rotation_deg"], *opening["rotation_deg"])):
                continue
            hole = list(opening["size"])
            hole[thin] = size[thin] * 4 + 0.4
            bpy.ops.mesh.primitive_cube_add(size=1, location=opening["location"])
            tool = bpy.context.object
            tool.scale = [s - (0.01 if i != thin else 0) for i, s in enumerate(hole)]
            mod = wall.modifiers.new("OPENING", "BOOLEAN")
            mod.operation, mod.object, mod.solver = "DIFFERENCE", tool, "EXACT"
            bpy.context.view_layer.objects.active = wall
            bpy.context.view_layer.update()
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(tool, do_unlink=True)
            cut += 1
    return cut
