"""How a ``human.build`` figure takes light: skin, eyes and hair for a render, made from the figure itself.

Used by ``human_build.py`` inside Blender: ``dress(body, rig, slots, seed)`` after the figure is built and before its
``.blend`` is saved. The ``.glb`` keeps the plain materials, which glTF can carry.

- **Skin.** The pack's painted skin is one even, light colour with no light going in. The body gets rest-position,
  redness, oil and scalp attributes (a value a vertex, from where the bones sit, so any body has them), and a material
  that reads them: light scatters under the surface, cheeks, nose, ears, knuckles and palms are redder, the forehead and
  nose shine more, the colour is mottled at two sizes, and pores break the highlight.
- **Eyes.** The painted ball with its iris lifted, and the pack's clear dome over it as a wet surface that only reflects.
- **Teeth.** Each is widened to meet its neighbour down to the biting edge, and the shade painted between them is taken out.
- **Hair.** The pack's hair is a painted shell. Strands are drawn along the shell's own surface in the direction its
  picture runs, rooted at the scalp along the hairline, with loose ones; the shell stays below as the dark mass. The scalp
  is tinted under it, so the hairline has no edge. The strands follow the head bone.

Everything is drawn from the figure's own meshes and pictures (MakeHuman's CC0 pack) and written noise: no scan, no body
model, no other material. This file imports ``bpy``, so it is GPL-3.0-or-later and is exported to render-box-blender
(``blender_repo/FILES``).
"""
from __future__ import annotations

import math

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

LOOK_SCHEMA = "render.person_look.v1"
#: Strands drawn along the shell, copies beside each, points a strand, and the step along it (m).
GUIDES, BESIDE, POINTS, STEP_M = 5200, 9, 26, 0.0075
#: Guides that start on the hairline itself, spread evenly along it.
FRONT = 1500
#: The short hairs in front of the hairline.
SHORT = 5000
#: Strand radius at the root and tip (m). A hair is 0.04 mm; drawn at 0.07 so a video frame does not lose it.
RADIUS_M, TIP_SHARE = 0.00007, 0.35


def _smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _coords(obj) -> np.ndarray:
    out = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", out)
    m = np.array(obj.matrix_world)
    return out.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def _normals(obj) -> np.ndarray:
    out = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("normal", out)
    n = out.reshape(-1, 3) @ np.array(obj.matrix_world)[:3, :3].T
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def _heads(rig) -> dict[str, np.ndarray]:
    return {b.name: np.array(rig.matrix_world @ b.head_local) for b in rig.data.bones}


def _near(co: np.ndarray, at, radius: float) -> np.ndarray:
    return _smooth(1.0 - np.linalg.norm(co - np.asarray(at), axis=1) / radius)


def _attribute(mesh, name: str, values: np.ndarray, kind: str = "FLOAT") -> None:
    old = mesh.attributes.get(name)
    if old is not None:
        mesh.attributes.remove(old)
    a = mesh.attributes.new(name, kind, "POINT")
    a.data.foreach_set("vector" if kind == "FLOAT_VECTOR" else "value", np.asarray(values, np.float32).ravel())


# -- skin ------------------------------------------------------------------------------------------------------------------

def _enclosed(body, co, no, where: np.ndarray, rays: int = 24, reach: float = 0.05) -> np.ndarray:
    """0 for skin in the open, 1 for skin shut in at rest (the mouth, the nostrils): the share of rays that meet skin."""
    faces = [tuple(f.vertices) for f in body.data.polygons if all(where[i] for i in f.vertices)]
    if not faces:
        return np.zeros(len(co))
    tree, rng, shut = BVHTree.FromPolygons([tuple(c) for c in co], faces), np.random.default_rng(0), np.zeros(len(co))
    ways = rng.normal(size=(rays, 3))
    ways /= np.linalg.norm(ways, axis=1, keepdims=True)
    for i in np.nonzero(where)[0]:
        out = ways * np.sign(ways @ no[i])[:, None] + no[i] * 0.3
        start = Vector(co[i] + no[i] * 0.0006)
        shut[i] = sum(tree.ray_cast(start, Vector(d), reach)[0] is not None for d in out) / rays
    return _smooth((shut - 0.60) / 0.30)


def paint_body(body, rig, hair, skin_only: np.ndarray) -> dict:
    """The body's attributes: where it was at rest, how red, how oily, and how much hair grows on it."""
    co, no, bone = _coords(body), _normals(body), _heads(rig)
    red, oil = np.zeros(len(co)), np.zeros(len(co))
    head = bone.get("head")
    if head is not None:
        face = skin_only & (co[:, 2] > head[2] - 0.02)
        if face.any():
            ids = np.nonzero(face)[0]
            nose = co[ids[np.argmin(co[ids, 1])]]                     # the figure faces -Y
            wide = np.abs(co[ids, 0]).max()
            red += 0.75 * _near(co, nose, 0.022)
            for s in (-1, 1):
                red += 0.55 * _near(co, nose + [s * 0.038, 0.030, -0.004], 0.034)      # cheeks
                red += 0.70 * _near(co, [s * wide, head[1] + 0.01, nose[2] + 0.012], 0.032)      # ears
                oil += 0.25 * _near(co, nose + [s * 0.034, 0.028, 0.012], 0.024)
            oil += 0.8 * _near(co, nose + [0, 0.012, 0.012], 0.024) + 0.6 * _near(co, nose + [0, 0.02, 0.070], 0.05)
            red += 0.20 * _near(co, nose + [0, 0.016, -0.066], 0.028)                                # chin
    for side in ("l", "r"):
        names = [f"{f}_0{n}_{side}" for f in ("index", "middle", "ring", "pinky") for n in (1, 2, 3)]
        for n in names:
            if n in bone:                                             # knuckles, on the back of the hand
                red += 0.5 * _near(co, bone[n], 0.013) * np.clip(no[:, 2], 0, 1)
        if f"hand_{side}" in bone and f"middle_01_{side}" in bone:
            wrist, mid = bone[f"hand_{side}"], bone[f"middle_01_{side}"]
            along = (mid - wrist) / np.linalg.norm(mid - wrist)
            past = (co - wrist) @ along
            hand = _smooth(past / 0.02) * (np.linalg.norm(co - wrist, axis=1) < 0.24)
            palm = hand * _smooth(-no[:, 2] * 1.6)                    # palms face down at rest
            red += 0.42 * palm + 0.25 * hand * _smooth((past - 0.12) / 0.05)                          # and the fingertips
            oil -= 0.5 * palm
        if f"lowerarm_{side}" in bone:
            red += 0.35 * _near(co, bone[f"lowerarm_{side}"], 0.045) * np.clip(no[:, 1], 0, 1)          # elbows
    inside = _enclosed(body, co, no, skin_only & (co[:, 2] > (head[2] - 0.03 if head is not None else 1e9)))
    scalp = np.zeros(len(co))
    if hair is not None:
        shell = _tree(hair)[0]
        for i in np.nonzero(skin_only & (co[:, 2] > (head[2] if head is not None else 1e9)))[0]:
            hit = shell.find_nearest(Vector(co[i]), 0.03)
            if hit[0] is not None:
                scalp[i] = 1.0 - _smooth((hit[3] - 0.005) / 0.009)
    _attribute(body.data, "rest_at", co, "FLOAT_VECTOR")
    _attribute(body.data, "redness", np.clip(red, 0, 1))
    _attribute(body.data, "oil", np.clip(oil, -1, 1))
    _attribute(body.data, "scalp", scalp)
    _attribute(body.data, "inside", inside)
    return {"red_vertices": int((red > 0.1).sum()), "scalp_vertices": int((scalp > 0.5).sum()),
            "inside_vertices": int((inside > 0.5).sum())}


class _Nodes:
    """A material's node tree, with the few node shapes the look uses."""

    def __init__(self, material) -> None:
        self.tree = material.node_tree
        self.new, self.link = self.tree.nodes.new, self.tree.links.new

    def attribute(self, name: str, socket: str = "Fac"):
        n = self.new("ShaderNodeAttribute")
        n.attribute_name = name
        return n.outputs[socket]

    def noise(self, at, scale: float, detail: float = 2.0, rough: float = 0.55):
        n = self.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, detail
        n.inputs["Roughness"].default_value = rough
        self.link(at, n.inputs["Vector"])
        return n.outputs["Fac"] if "Fac" in n.outputs else n.outputs[0]

    def math(self, op: str, a, b=0.0, clamp: bool = False):
        n = self.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                self.link(v, n.inputs[i])
        return n.outputs[0]

    def span(self, x, lo: float, hi: float, to_lo: float, to_hi: float):
        n = self.new("ShaderNodeMapRange")
        for name, v in (("From Min", lo), ("From Max", hi), ("To Min", to_lo), ("To Max", to_hi)):
            n.inputs[name].default_value = v
        self.link(x, n.inputs["Value"])
        return n.outputs[0]

    def mix(self, kind: str, fac, a, b):
        n = self.new("ShaderNodeMix")
        n.data_type, n.blend_type, n.clamp_factor = "RGBA", kind, True
        for i, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            elif isinstance(v, tuple):
                n.inputs[i].default_value = (*v, 1.0)
            else:
                self.link(v, n.inputs[i])
        return n.outputs[2]

    def tone(self, colour, hue: float = 0.5, saturation: float = 1.0, value: float = 1.0):
        n = self.new("ShaderNodeHueSaturation")
        n.inputs["Hue"].default_value, n.inputs["Saturation"].default_value = hue, saturation
        n.inputs["Value"].default_value = value
        self.link(colour, n.inputs["Color"])
        return n.outputs[0]

    def bsdf(self):
        return next((n for n in self.tree.nodes if n.type == "BSDF_PRINCIPLED"), None)

    def colour_of(self, bsdf):
        links = bsdf.inputs["Base Color"].links
        if links:
            return links[0].from_socket
        n = self.new("ShaderNodeRGB")
        n.outputs[0].default_value = bsdf.inputs["Base Color"].default_value
        return n.outputs[0]


def skin(material, hair_colour: tuple[float, float, float]) -> bool:
    t = _Nodes(material)
    b = t.bsdf()
    if b is None:
        return False
    at, red, oil, scalp = t.attribute("rest_at", "Vector"), t.attribute("redness"), t.attribute("oil"), t.attribute("scalp")
    inside = t.attribute("inside")
    colour = t.mix("MULTIPLY", 1.0, t.tone(t.colour_of(b), saturation=1.02, value=0.86), (1.0, 0.955, 0.925))
    # patches of a few centimetres go redder or yellower, a finer mottle goes lighter or darker, and there are a few spots
    large, fine = t.noise(at, 26.0, 3.0), t.noise(at, 210.0, 3.0, 0.65)
    colour = t.mix("MULTIPLY", t.span(large, 0.42, 0.75, 0.0, 0.7), colour, (1.0, 0.89, 0.86))
    colour = t.mix("MULTIPLY", t.span(large, 0.50, 0.25, 0.0, 0.6), colour, (1.0, 0.965, 0.925))
    colour = t.mix("MULTIPLY", t.span(fine, 0.40, 0.70, 0.0, 0.5), colour, (0.90, 0.82, 0.78))
    spots = t.span(t.noise(at, 330.0, 1.0), 0.70, 0.76, 0.0, 0.45)
    colour = t.mix("MULTIPLY", spots, colour, (0.66, 0.46, 0.36))
    colour = t.mix("MULTIPLY", red, colour, (1.0, 0.76, 0.72))
    colour = t.mix("MIX", t.math("MULTIPLY", scalp, t.span(fine, 0.35, 0.65, 0.35, 0.75)), colour, tuple(0.55 * c for c in hair_colour))
    colour = t.mix("MULTIPLY", inside, colour, (0.42, 0.24, 0.23))
    t.link(colour, b.inputs["Base Color"])
    rough = t.math("ADD", t.span(fine, 0.3, 0.7, 0.43, 0.60), t.math("MULTIPLY", oil, -0.17))
    t.link(rough, b.inputs["Roughness"])
    b.inputs["Specular IOR Level"].default_value = 0.42
    # no light through the lips into the mouth: it came out red over the teeth
    t.link(t.math("SUBTRACT", 1.0, inside, clamp=True), b.inputs["Subsurface Weight"])
    b.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.30)
    b.inputs["Subsurface Scale"].default_value = 0.0024
    b.inputs["Sheen Weight"].default_value, b.inputs["Sheen Roughness"].default_value = 0.06, 0.45
    # pores and fine lines, 0.6 to 2 mm across
    pores = t.new("ShaderNodeTexVoronoi")
    pores.inputs["Scale"].default_value = 1150.0
    t.link(at, pores.inputs["Vector"])
    height = t.math("ADD", t.math("MULTIPLY", pores.outputs["Distance"], 0.55), t.noise(at, 520.0, 4.0, 0.6))
    bump = t.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.32, 0.0004
    t.link(height, bump.inputs["Height"])
    if b.inputs["Normal"].links:
        t.link(b.inputs["Normal"].links[0].from_socket, bump.inputs["Normal"])
    t.link(bump.outputs[0], b.inputs["Normal"])
    return True


def eyes(material) -> bool:
    """The ball as painted, its iris lifted; over it the pack's clear dome (the part its picture cuts out) as a wet surface
    that only reflects. The ball lets no light in: light leaving through the dome takes the dome's own paint, which is blue."""
    t = _Nodes(material)
    b = t.bsdf()
    if b is None:
        return False
    colour = t.colour_of(b)
    parts = t.new("ShaderNodeSeparateColor")
    parts.mode = "HSV"
    t.link(colour, parts.inputs[0])
    iris = t.span(parts.outputs[1], 0.45, 0.75, 0.0, 1.0)
    colour = t.mix("MIX", iris, t.tone(colour, saturation=1.15, value=0.80), t.tone(colour, hue=0.525, saturation=0.80, value=2.2))
    t.link(colour, b.inputs["Base Color"])
    cut = b.inputs["Alpha"].links[0].from_socket if b.inputs["Alpha"].links else None
    for name, v in (("Roughness", 0.35), ("Specular IOR Level", 0.3), ("Alpha", 1.0), ("Subsurface Weight", 0.0),
                    ("Coat Weight", 0.0 if cut else 1.0), ("Coat Roughness", 0.02), ("Coat IOR", 1.376)):
        for link in list(b.inputs[name].links):
            t.tree.links.remove(link)
        b.inputs[name].default_value = v
    if cut is None:
        return True
    clear, wet, by, dome, whole = (t.new(f"ShaderNode{n}") for n in (
        "BsdfTransparent", "BsdfAnisotropic", "Fresnel", "MixShader", "MixShader"))
    wet.inputs["Roughness"].default_value, by.inputs["IOR"].default_value = 0.02, 1.376
    t.link(by.outputs[0], dome.inputs[0])
    t.link(clear.outputs[0], dome.inputs[1])
    t.link(wet.outputs[0], dome.inputs[2])
    out = next(n for n in t.tree.nodes if n.type == "OUTPUT_MATERIAL")
    t.link(cut, whole.inputs[0])
    t.link(dome.outputs[0], whole.inputs[1])
    t.link(b.outputs[0], whole.inputs[2])
    t.link(whole.outputs[0], out.inputs["Surface"])
    return True


# -- teeth -----------------------------------------------------------------------------------------------------------------

#: A tooth's width towards its tip, as a share of its widest: the pack's narrow to points, and a close-up reads the dark
#: between them as gaps. Past 1 because the smoothing modifier draws every tooth in. No part is widened over WIDEN_MOST.
TOOTH_FULL, TOOTH_TIP, WIDEN_MOST = 1.10, 0.98, 1.9
#: How much longer the upper front teeth are made (m). A speaking mouth shows a little of its upper teeth; the pack's end
#: behind the lip, and a figure that shows only its lower ones looks odd before one can say why.
UPPER_LONGER_M = 0.0024


def _parts(mesh) -> np.ndarray:
    """The connected part each point belongs to, named by one of its points."""
    parent = list(range(len(mesh.vertices)))

    def top(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for f in mesh.polygons:
        for i in f.vertices[1:]:
            parent[top(i)] = top(f.vertices[0])
    return np.array([top(i) for i in range(len(parent))])


def close_teeth(obj) -> int:
    """Each tooth made as wide at its tip as at its middle, along the row, in every face shape; how many were teeth."""
    co, part = _coords(obj), _parts(obj.data)
    names, sizes = np.unique(part, return_counts=True)
    teeth = [np.nonzero(part == n)[0] for n, size in zip(names, sizes) if 12 <= size < 0.1 * len(co)]     # the rest is gum
    if len(teeth) < 8:
        return 0
    mid = np.array([(co[t].min(axis=0) + co[t].max(axis=0)) / 2 for t in teeth])
    level = np.sort(mid[:, 2])
    split = level[np.argmax(np.diff(level))] + np.diff(level).max() / 2
    move = np.zeros_like(co)
    for upper in (True, False):
        row = np.nonzero((mid[:, 2] > split) == upper)[0]
        if len(row) < 4:
            continue
        back = mid[row, 1].max()                                      # the figure faces -Y
        row = row[np.argsort(np.arctan2(mid[row, 0], back + 0.004 - mid[row, 1]))]
        for k, t in enumerate(row):
            way = mid[row[min(k + 1, len(row) - 1)]] - mid[row[max(k - 1, 0)]]
            way = np.array([way[0], way[1], 0.0]) / max(np.linalg.norm(way[:2]), 1e-9)
            at = co[teeth[t]]
            along = (at - mid[t]) @ way
            up = (at[:, 2] - at[:, 2].min()) / max(np.ptp(at[:, 2]), 1e-9)
            tip = 1 - up if upper else up                             # 0 at the gum, 1 at the biting edge
            half = np.abs(along).max()
            if upper:
                front = float(_smooth((0.026 - (mid[t, 1] - mid[row, 1].min())) / 0.012))       # the back ones as they were
                move[teeth[t], 2] -= UPPER_LONGER_M * front * _smooth(tip / 0.8)
            for side in (-1, 1):
                mine = np.nonzero(along * side > 1e-6)[0]
                for i in mine:
                    here = mine[np.abs(tip[mine] - tip[i]) < 0.14]
                    want = half * (TOOTH_FULL + (TOOTH_TIP - TOOTH_FULL) * float(_smooth((tip[i] - 0.8) / 0.2)))
                    grow = min(WIDEN_MOST, max(1.0, want / max(np.abs(along[here]).max(), 1e-6)))
                    move[teeth[t][i]] += way * along[i] * (grow - 1) * float(_smooth((tip[i] + 0.1) / 0.3))
    local = move @ np.linalg.inv(np.array(obj.matrix_world)[:3, :3]).T
    keys = obj.data.shape_keys.key_blocks if obj.data.shape_keys else ()
    for data in (obj.data.vertices, *(k.data for k in keys)):
        x = np.empty(len(co) * 3, np.float32)
        data.foreach_get("co", x)
        data.foreach_set("co", (x.reshape(-1, 3) + local).astype(np.float32).ravel())
    obj.data.update()
    return len(teeth)


def enamel(material) -> bool:
    """Teeth and gums: the shade the pack paints on the sides of each tooth is taken out (real shadow falls there), the
    teeth are a warm white that lets a little light in, and both are wet."""
    t = _Nodes(material)
    b = t.bsdf()
    if b is None:
        return False
    colour = t.colour_of(b)
    parts = t.new("ShaderNodeSeparateColor")
    parts.mode = "HSV"
    t.link(colour, parts.inputs[0])
    gum = t.span(parts.outputs[1], 0.30, 0.50, 0.0, 1.0)
    white = t.mix("MIX", t.span(parts.outputs[2], 0.05, 0.55, 0.0, 1.0), (0.47, 0.40, 0.32), (0.68, 0.62, 0.53))
    t.link(t.mix("MIX", gum, white, t.tone(colour, saturation=0.85, value=0.9)), b.inputs["Base Color"])
    for name, v in (("Roughness", 0.24), ("Specular IOR Level", 0.5), ("Subsurface Weight", 0.25), ("Subsurface Scale", 0.0012)):
        for link in list(b.inputs[name].links):
            t.tree.links.remove(link)
        b.inputs[name].default_value = v
    b.inputs["Subsurface Radius"].default_value = (1.0, 0.8, 0.6)
    return True


# -- hair ------------------------------------------------------------------------------------------------------------------

def _picture(obj):
    for m in obj.data.materials:
        for n in (m.node_tree.nodes if m and m.use_nodes else ()):
            if n.type == "TEX_IMAGE" and n.image and n.image.size[0]:
                w, h = n.image.size
                px = np.empty(w * h * 4, np.float32)
                n.image.pixels.foreach_get(px)
                return px.reshape(h, w, 4)                            # row 0 is v = 0
    return None


def picture_flow(px: np.ndarray, reach: int = 10) -> np.ndarray:
    """The direction the painted hairs run at each point of the picture (H x W x 2, in u and v): across the strongest
    change of brightness, averaged over ``reach`` points."""
    grey = px[..., :3].mean(axis=2) * (px[..., 3] > 0.5)
    gv, gu = np.gradient(grey)
    solid = px[..., 3] > 0.5                                         # the cut-out's own edge is no hair
    paint = grey[solid]
    solid &= grey < (max(0.56, float(np.median(paint)) + 0.25) if len(paint) else 1.0)     # nor is the skin painted round it
    for step in (3, 6, 6):
        for shift in ((step, 0), (-step, 0), (0, step), (0, -step)):
            solid = solid & np.roll(solid, shift, (0, 1))
    gu, gv = gu * solid, gv * solid

    def spread(x):
        for axis in (0, 1):
            c = np.cumsum(np.pad(x, [(reach + 1, reach) if k == axis else (0, 0) for k in (0, 1)], mode="edge"), axis=axis)
            lo, hi = [slice(None)] * 2, [slice(None)] * 2
            lo[axis], hi[axis] = slice(0, -2 * reach - 1), slice(2 * reach + 1, None)
            x = c[tuple(hi)] - c[tuple(lo)]
        return x

    uu, vv, uv = spread(gu * gu), spread(gv * gv), spread(gu * gv)
    turn = 0.5 * np.arctan2(2 * uv, uu - vv) + math.pi / 2
    return np.stack([np.cos(turn), np.sin(turn)], axis=2)


def _tree(obj, px: np.ndarray | None = None, only: np.ndarray | None = None):
    """The object's rest surface: a BVH of its triangles, its points, the triangles and, from a picture, the direction the
    painted hairs run on each. ``only`` marks the points that count (a MakeHuman body carries unseen helper shapes, one of them
    round the head)."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    co, tris = _coords(obj), np.empty(len(mesh.loop_triangles) * 3, int)
    loops = np.empty_like(tris)
    mesh.loop_triangles.foreach_get("vertices", tris)
    mesh.loop_triangles.foreach_get("loops", loops)
    tris, loops = tris.reshape(-1, 3), loops.reshape(-1, 3)
    along = None
    if px is not None and mesh.uv_layers.active:
        uv = np.empty(len(mesh.loops) * 2)
        mesh.uv_layers.active.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)[loops]
        e1, e2 = co[tris[:, 1]] - co[tris[:, 0]], co[tris[:, 2]] - co[tris[:, 0]]
        d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
        det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
        det = np.where(np.abs(det) < 1e-12, 1e-12, det)
        du = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]
        dv = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det[:, None]
        h, w = px.shape[:2]
        mid = uv.mean(axis=1) % 1.0
        run = picture_flow(px)[(mid[:, 1] * (h - 1)).astype(int), (mid[:, 0] * (w - 1)).astype(int)]
        along = du * run[:, :1] * h / w + dv * run[:, 1:]
        along /= np.maximum(np.linalg.norm(along, axis=1, keepdims=True), 1e-9)
    faces = tris if only is None else tris[only[tris].all(axis=1)]
    return BVHTree.FromPolygons([tuple(c) for c in co], [tuple(int(i) for i in f) for f in faces]), co, tris, along


def picture_colour(px) -> tuple[float, float, float]:
    """The middle colour of a picture, its clear parts left out."""
    if px is not None:
        solid = px.reshape(-1, 4)
        solid = solid[solid[:, 3] > 0.5]
        if len(solid):
            c = np.median(solid[:, :3], axis=0)
            return tuple(float(v) for v in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4))
    return (0.05, 0.028, 0.016)


def _hairline(hair, skull) -> tuple[KDTree, list, np.ndarray]:
    """The open edge of the shell where it meets the skin: where strands are rooted. Edges are told by place, so a seam
    between two halves is closed, and the small locks lying on the shell, open all round, are left out (the third value marks
    their points)."""
    co = _coords(hair)
    mesh = hair.data
    part = _parts(mesh)
    large = np.isin(part, [p for p, n in zip(*np.unique(part, return_counts=True)) if n >= 0.05 * len(co)])
    place = [tuple(np.round(c / 0.0005).astype(int)) for c in co]
    count: dict[tuple, int] = {}
    for f in mesh.polygons:
        if large[f.vertices[0]]:
            for a, b in f.edge_keys:
                k = tuple(sorted((place[a], place[b])))
                count[k] = count.get(k, 0) + 1
    open_at = {p for k, n in count.items() if n == 1 for p in k}
    edge = [i for i in range(len(co)) if large[i] and place[i] in open_at]
    near = [i for i in edge if skull.find_nearest(Vector(co[i]), 0.030)[0] is not None]      # it stands off a forehead by 2 cm
    tree = KDTree(len(near))
    for n, i in enumerate(near):
        tree.insert(co[i], n)
    tree.balance()
    return tree, [Vector(co[i]) for i in near], ~large


def _edge_field(hair, line: list, co: np.ndarray, tris: np.ndarray, flow: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far each triangle's middle is from the hairline, and ``flow`` turned to run away from it near it: the shell's
    edge is the one place the picture says nothing sure. In place; the distances, and the way in at each hairline point."""
    mid = co[tris].mean(axis=1)
    pts = np.array([tuple(p) for p in line])
    tree = KDTree(len(pts))
    for i, p in enumerate(pts):
        tree.insert(p, i)
    tree.balance()
    far, inward = np.empty(len(mid)), np.zeros_like(pts)
    for t, m in enumerate(mid):
        near = tree.find_n(m, 5)
        far[t] = near[0][2]
        if far[t] > 0.05:
            continue
        # square to the edge: the mean way from its nearest points runs along it wherever they lie more to one side
        row = np.array([tuple(p) for p, _i, _d in near])
        along = np.linalg.svd(row - row.mean(axis=0))[2][0]
        away = m - row[0]
        away = away - along * (away @ along)
        away /= max(np.linalg.norm(away), 1e-9)
        for _p, i, d in near[:3]:
            inward[i] += away / (d + 0.002)
        n = np.cross(co[tris[t, 1]] - co[tris[t, 0]], co[tris[t, 2]] - co[tris[t, 0]])
        n /= max(np.linalg.norm(n), 1e-12)
        away = away - n * (away @ n)
        away /= max(np.linalg.norm(away), 1e-9)
        run = flow[t] if flow[t] @ away >= 0 else -flow[t]
        # 10 mm was too little: behind it patches of strands still ran along the edge, light tabs with dark slots between
        w = 0.95 * (1 - _smooth((far[t] - 0.024) / 0.024))
        flow[t] = run * (1 - w) + away * w
        flow[t] /= max(np.linalg.norm(flow[t]), 1e-9)
    inward /= np.maximum(np.linalg.norm(inward, axis=1, keepdims=True), 1e-9)
    return pts, inward


def _short(rng, line: np.ndarray, inward: np.ndarray, skull, points: int) -> np.ndarray:
    """The short hairs in front of the hairline: rooted in the skin up to 14 mm out, fewer the farther, lying back over
    the edge, 8 to 30 mm long. They are what makes a hairline uneven."""
    pick = rng.integers(0, len(line), SHORT)
    out = rng.gamma(1.6, 0.0030, SHORT).clip(0, 0.014)
    aside = rng.normal(0, 0.004, (SHORT, 3))
    size, bend = rng.uniform(0.008, 0.030, SHORT), rng.normal(0, 0.35, (SHORT, 3))
    rows = []
    for k in range(SHORT):
        d = inward[pick[k]]
        hit, n, _i, _d = skull.find_nearest(Vector(line[pick[k]] - d * out[k] + aside[k]), 0.035)
        if hit is None:
            continue
        n, p, way, row = np.array(n), np.array(hit), d + bend[k], []
        for j in range(points):
            row.append(p + n * (-0.0006 + 0.0032 * math.sin(math.pi * 0.62 * j / (points - 1))))
            way = way * 0.97 + d * 0.03
            way = way - n * (way @ n)
            p = p + way / max(np.linalg.norm(way), 1e-9) * size[k] / (points - 1)
            on = skull.find_nearest(Vector(p), 0.02)
            if on[0] is not None:
                p, n = np.array(on[0]), np.array(on[1])
        rows.append(row)
    return np.array(rows).reshape(-1, points, 3)


def _agree(guides: list) -> list[int]:
    """The guides that run as their neighbours do: where two locks of the picture meet, a lone one runs across them."""
    mid = [g[len(g) // 2] for g in guides]
    way = np.array([(g[min(len(g) - 1, len(g) // 2 + 2)] - g[max(0, len(g) // 2 - 2)]).normalized() for g in guides])
    tree = KDTree(len(mid))
    for i, p in enumerate(mid):
        tree.insert(p, i)
    tree.balance()
    return [i for i, p in enumerate(mid)
            if np.median([abs(float(way[i] @ way[n])) for _c, n, _d in tree.find_n(p, 60)]) > 0.75]


def strands(hair, body, rig, colour, px, seed: int, skin_only: np.ndarray):
    """The strands as one Curves object on the head bone; what was grown."""
    rng = np.random.default_rng(seed)
    tree, co, tris, flow = _tree(hair, px)
    if flow is None:
        return None, {"strands": 0}
    skull = _tree(body, only=skin_only)[0]
    line_of_hair, edge, lock = _hairline(hair, skull)
    _attribute(hair.data, "lock", lock.astype(float))
    if len(edge) >= 5:
        edge, inward = _edge_field(hair, edge, co, tris, flow)
        _attribute(hair.data, "from_edge", np.array([line_of_hair.find(p)[2] for p in co]))
    a, b, c = (co[tris[:, i]] for i in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    pick = rng.choice(len(tris), GUIDES, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(GUIDES)), rng.random(GUIDES)
    at = a[pick] * (1 - r1)[:, None] + b[pick] * (r1 * (1 - r2))[:, None] + c[pick] * (r1 * r2)[:, None]
    head = Vector(_heads(rig).get("head", co.mean(axis=0)))
    guides, normals = [], []

    def trace(start, sign: float):
        p, line, up, way = Vector(start), [], [], None
        for _ in range(POINTS):
            hit, n, i, _d = tree.find_nearest(p, 0.009)
            if hit is None:
                break
            d = Vector(flow[i])
            if way is None:
                way = d * sign
            elif d.dot(way) < 0:
                d = -d
            if d.dot(way) < 0.5:                                     # a sharp turn is another lock's picture
                d = way
            if n.dot(hit - head) < 0:
                n = -n
            way = (way * 0.5 + d * 0.5)
            way = (way - n * way.dot(n)).normalized()
            line.append(hit)
            up.append(n)
            p = hit + way * STEP_M
        return line, up

    for g in range(GUIDES):                                          # both ways from a point: a hair passes through it
        on, up = trace(at[g], 1.0)
        back, down = trace(at[g], -1.0)
        line, up = back[:0:-1] + on, down[:0:-1] + up
        gone = sum((b - a).length for a, b in zip(line, line[1:]))
        if len(line) < 6 or (line[-1] - line[0]).length < 0.55 * gone:       # too short, or wound up on itself
            continue
        first, last = (line_of_hair.find(e)[2] for e in (line[0], line[-1]))
        if (last or 0) < (first or 0):                               # the root is the end nearer the hairline
            line, up = line[::-1], up[::-1]
        guides.append(line)
        normals.append(up)
    keep = _agree(guides)
    guides, normals = [guides[i] for i in keep], [normals[i] for i in keep]
    if len(edge) >= 5:                    # an even row from the hairline back: where two painted locks meet no other guide starts
        for g in rng.integers(0, len(edge), FRONT):
            start = edge[g] + inward[g] * rng.uniform(0.001, 0.010) + rng.normal(0, 0.0015, 3)
            hit, _n, i, _d = tree.find_nearest(Vector(start), 0.012)
            if hit is None:
                continue
            line, up = trace(hit, 1.0 if flow[i] @ inward[g] >= 0 else -1.0)
            if len(line) >= 6:
                guides.append(line)
                normals.append(up)
    # every guide resampled to the same number of points, then its neighbours beside it
    N = POINTS
    P, U = np.empty((len(guides), N, 3)), np.empty((len(guides), N, 3))
    for g, (line, up) in enumerate(zip(guides, normals)):
        x = np.linspace(0, len(line) - 1, N)
        L, V = np.array(line), np.array(up)
        for k in range(3):
            P[g, :, k] = np.interp(x, np.arange(len(L)), L[:, k])
            U[g, :, k] = np.interp(x, np.arange(len(L)), V[:, k])
    U /= np.maximum(np.linalg.norm(U, axis=2, keepdims=True), 1e-9)
    T = np.gradient(P, axis=1)
    T /= np.maximum(np.linalg.norm(T, axis=2, keepdims=True), 1e-9)
    S = np.cross(T, U)
    G = len(P)
    t = np.linspace(0, 1, N)[None, None, :, None]
    side = rng.normal(0, 0.0032, (G, BESIDE, 1, 1)) * (0.55 + 0.45 * np.sin(math.pi * t))
    lift = rng.gamma(2.0, 0.0011, (G, BESIDE, 1, 1)) * np.sqrt(t + 0.02)
    phase, rate = rng.random((G, BESIDE, 1, 2)) * 2 * math.pi, rng.uniform(1.5, 4.0, (G, BESIDE, 1, 1))
    wave = 0.0009 * np.sin(rate * 2 * math.pi * t + phase[..., :1])
    loose = (rng.random((G, BESIDE, 1, 1)) < 0.035) * rng.uniform(0.004, 0.018, (G, BESIDE, 1, 1)) * t ** 1.5
    X = (P[:, None] + S[:, None] * (side + wave + loose * np.sin(phase[..., 1:])) + U[:, None] * (lift + loose))
    X = X.reshape(-1, N, 3)
    start = rng.gamma(1.3, 0.018, len(X)).clip(0, 0.12)              # no two begin on the same line
    for i in range(len(X)):
        at_k = np.linspace(start[i], 1, N) * (N - 1)
        X[i] = np.stack([np.interp(at_k, np.arange(N), X[i, :, k]) for k in range(3)], axis=1)
    for i in range(len(X)):                                          # rooted in the scalp, never inside it
        hit = skull.find_nearest(Vector(X[i, 0]), 0.025)
        if hit[0] is not None:
            root = np.array(hit[0]) - 0.0008 * np.array(hit[1])
            X[i] += (root - X[i, 0]) * (1 - _smooth(np.linspace(0, 1, N) / 0.22))[:, None]
    long_ones = len(X)
    if len(edge) >= 5:
        X = np.concatenate([X, _short(rng, edge, inward, skull, N)])
    data = bpy.data.hair_curves.new(f"{hair.name}.strands")
    data.add_curves([N] * len(X))
    data.points.foreach_set("position", X.astype(np.float32).ravel())
    radius = np.tile(RADIUS_M * (1 - (1 - TIP_SHARE) * np.linspace(0, 1, N) ** 2), len(X))
    radius[long_ones * N:] *= 0.75
    data.points.foreach_set("radius", radius.astype(np.float32))
    obj = bpy.data.objects.new(f"{hair.name}.strands", data)
    hair.users_collection[0].objects.link(obj)
    if "head" in rig.data.bones:
        obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "head"
        bone = rig.data.bones["head"]
        rest = rig.matrix_world @ bone.matrix_local
        rest = rest @ Matrix.Translation((0, bone.length, 0))      # a bone parent is its tail
        obj.matrix_parent_inverse = rest.inverted()
    m = bpy.data.materials.new(f"{hair.name}.strands")
    m.use_nodes = True
    m.node_tree.nodes.clear()
    out, bs = m.node_tree.nodes.new("ShaderNodeOutputMaterial"), m.node_tree.nodes.new("ShaderNodeBsdfHairPrincipled")
    bs.parametrization = "MELANIN"
    dark = max(0.05, float(np.dot(colour, (0.3, 0.55, 0.15))))
    bs.inputs["Melanin"].default_value = float(np.clip(1.08 - 1.9 * math.sqrt(dark), 0.12, 0.97))
    bs.inputs["Melanin Redness"].default_value = float(np.clip((colour[0] - colour[2]) / (colour[0] + 1e-6), 0.1, 0.8))
    bs.inputs["Roughness"].default_value, bs.inputs["Radial Roughness"].default_value = 0.30, 0.42
    bs.inputs["Random Color"].default_value, bs.inputs["Random Roughness"].default_value = 0.35, 0.3
    info = m.node_tree.nodes.new("ShaderNodeHairInfo")
    m.node_tree.links.new(info.outputs["Random"], bs.inputs["Random"])
    m.node_tree.links.new(bs.outputs[0], out.inputs["Surface"])
    data.materials.append(m)
    box = [[round(float(v), 3) for v in f(edge, axis=0)] for f in (np.min, np.max)] if len(edge) else []
    return obj, {"strands": len(X), "short": len(X) - long_ones, "hairline_points": len(edge), "hairline_box": box}


def shell(hair, colour) -> None:
    """The painted hair becomes the dark mass under the strands: drawn in by 3 mm, without shine."""
    for m in hair.data.materials:
        t = _Nodes(m)
        b = t.bsdf()
        if b is None:
            continue
        for name in ("Base Color", "Roughness"):
            for link in list(b.inputs[name].links):
                t.tree.links.remove(link)
        b.inputs["Base Color"].default_value = (*(0.8 * c for c in colour), 1.0)
        b.inputs["Roughness"].default_value, b.inputs["Specular IOR Level"].default_value = 0.9, 0.1
        if "from_edge" in hair.data.attributes:                       # gone at the hairline, whole 6 to 16 mm behind it
            at = t.new("ShaderNodeNewGeometry").outputs["Position"]
            ragged = t.math("ADD", t.attribute("from_edge"), t.math("MULTIPLY", t.math("SUBTRACT", t.noise(at, 190.0), 0.5), 0.012))
            keep = t.span(ragged, 0.006, 0.016, 0.0, 1.0)
            # the pack's small flat locks lie over the edge as light tabs with dark slots between them: the strands are the locks
            keep = t.math("MULTIPLY", keep, t.math("SUBTRACT", 1.0, t.attribute("lock"), clamp=True))
            links = b.inputs["Alpha"].links
            t.link(t.math("MULTIPLY", links[0].from_socket, keep) if links else keep, b.inputs["Alpha"])
    inner = hair.modifiers.new("Under the strands", "DISPLACE")
    inner.strength, inner.mid_level = -0.003, 0.0


# -- the whole figure ----------------------------------------------------------------------------------------------------------

def dress(body, rig, slots: dict, seed: int = 0) -> dict:
    """Skin, eyes and hair for one figure, its materials copied first (``slots`` names its ``hair``, ``eyes``
    and ``teeth`` objects); what was done, and each object's plain materials, which ``undress`` puts back for the ``.glb``."""
    own = [o for o in rig.children_recursive if o.type == "MESH"] + [body]
    hair, balls, bite = (next((o for o in own if o.name == slots.get(k)), None) for k in ("hair", "eyes", "teeth"))
    plain = {}
    for o in {o.name: o for o in own}.values():
        plain[o.name] = [s.material for s in o.material_slots]
        for s in o.material_slots:
            if s.material:
                s.material = s.material.copy()
    group = body.vertex_groups.get("body")
    skin_only = np.ones(len(body.data.vertices), bool)
    if group is not None:
        skin_only = np.array([any(g.group == group.index and g.weight > 0 for g in v.groups) for v in body.data.vertices])
    px = _picture(hair) if hair else None
    colour = picture_colour(px)
    facts = {"schema": LOOK_SCHEMA, "hair_colour": [round(c, 4) for c in colour], **paint_body(body, rig, hair, skin_only)}
    facts["skin"] = sum(skin(s.material, colour) for s in body.material_slots if s.material)
    facts["eyes"] = sum(eyes(s.material) for s in (balls.material_slots if balls else ()) if s.material)
    if bite is not None:
        facts["teeth"] = close_teeth(bite)
        facts["enamel"] = sum(enamel(s.material) for s in bite.material_slots if s.material)
    facts["strands"] = 0
    if hair is not None:
        grown, grew = strands(hair, body, rig, colour, px, seed, skin_only)
        facts.update(grew)
        if grown is not None:
            shell(hair, colour)
            plain["strands"] = grown.name
    return {"facts": facts, "plain": plain}


def undress(plain: dict) -> None:
    """The plain materials back and the strands gone, for a file that cannot carry them."""
    grown = bpy.data.objects.get(plain.pop("strands", ""))
    if grown is not None:
        bpy.data.objects.remove(grown, do_unlink=True)
    for name, materials in plain.items():
        o = bpy.data.objects[name]
        for slot, material in zip(o.material_slots, materials):
            slot.material = material
        under = o.modifiers.get("Under the strands")
        if under is not None:
            o.modifiers.remove(under)
