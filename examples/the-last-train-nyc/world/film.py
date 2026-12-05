# ruff: noqa: F401, F821, E501  (film.py reads lib.py and mouse.py into one script with exec, so names come from them)
# "The Last Train", New York version: 24 shots, 2,016 frames at 24 a second. Three rats and a night porter on an
# invented New York local platform at 1:09 in the morning. Runs on kit.blend (op blender.render): one item draws a
# piece of one shot (frame_start to frame_end), and the shot follows from the frame. Reads lib.py, dress.py, train.py,
# mouse.py, cast.py, shots.py (which reads porter.py) with exec.
# Metres. x along the platform; y across it: the edge is y = 0, the platform y > 0 up to the tiled wall at y = 4.5, the
# near track's middle y = -1.6, the columns between the tracks y = -3.55, the far track -5.5, the far wall -7.6.
# z up from the platform's top: the rails' tops -1.05, the track bed -1.30, the girders 3.05 to 3.45, the arches 3.75.
# Every name and sign is invented: TOLLIVER ST, car 5207, HARROW POINT.
import bpy, os, sys, json, glob


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
# the film: 24 shots, 2,016 frames at 24 fps (the table in the README). Each shot's first and last frame.
CUTS = [1, 121, 193, 289, 361, 457, 553, 649, 745, 817, 937, 1009, 1081, 1153, 1249, 1345, 1417, 1489, 1561, 1633, 1705, 1777, 1873, 1921, 2017]
SHOTS = {k + 1: (CUTS[k], CUTS[k + 1] - 1) for k in range(24)}
exec(open(P('lib.py')).read())
from mathutils.bvhtree import BVHTree

LK = dict(expo=0.25, haze=0.005, tube=260.0, tube_k=5400, car_led=60.0, bold=0.018, filter=1.2, blur=True)
if P('look.json'):
    LK.update(json.load(open(P('look.json'))))
print('NOTE look', LK, flush=True)

WALL_Y, FAR_Y = 4.5, -7.6
TRACK_Y, TRACK2_Y = -1.6, -5.5
RAIL_Z, BED_Z = -1.05, -1.30
GAUGE = 1.435
CEIL_Z, BEAM_Z, GIRD_Z = 3.75, 3.45, 3.05
COL_Y, COL2_Y = 1.9, -3.55
BAY, CSP = 1.524, 4.572
X0, X1 = -60.0, 60.0          # the station box; the platform runs from the west end wall to the east tunnel mouth
WEST, EAST = -14.2, 42.0      # the west end wall (the stairs, the broken tile) and the east portal (the train comes from it)
LX0, LX1 = -14.0, 41.2


def islands(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    seen, out = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        st, isl = [v], []
        while st:
            q = st.pop()
            if q.index in seen:
                continue
            seen.add(q.index)
            isl.append(q.index)
            st += [e.other_vert(q) for e in q.link_edges]
        out.append(isl)
    bm.free()
    return out


# ------------------------------------------------------------------ helpers
def mesh(name, vs, fs, m=None, smooth=False, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    if smooth:
        me.shade_smooth()
    return put(name, me, loc, rot, m=m, parent=parent)


def box(name, dim, loc, m, parent=None, r=0.01, sub=2, rot=(0, 0, 0)):
    return put(name, rbox(name, dim, min(r, 0.45 * min(dim)), sub), loc, rot, m=m, parent=parent)


def fbox(name, dim, loc, m, parent=None, rot=(0, 0, 0), bev=0.0):
    """A flat-faced box (no pillowing), its edges bevelled if bev."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal(tuple(dim) + (1,)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = put(name, me, loc, rot, m=m, parent=parent)
    if bev:
        bevel(o, bev, 2)
    return o


def bevel(o, w=0.004, seg=2):
    b = o.modifiers.new('bevel', 'BEVEL')
    b.width, b.segments, b.limit_method = w, seg, 'ANGLE'
    return o


def prism(name, prof, z0, z1, m, loc=(0, 0, 0)):
    """A section (x, y) pulled up from z0 to z1."""
    n = len(prof)
    vs = [(x, y, z0) for x, y in prof] + [(x, y, z1) for x, y in prof]
    fs = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    return me


def extrude_x(name, prof, x0, x1, m, loc=(0, 0, 0)):
    """A section (y, z) pulled along x from x0 to x1."""
    n = len(prof)
    vs = [(x0, y, z) for y, z in prof] + [(x1, y, z) for y, z in prof]
    fs = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    return mesh(name, vs, fs, m, loc=loc)


def tiled(name, me0, places, m=None):
    """One mesh: me0 copied to each (x, y, z, yaw, sz)."""
    V = np.array([v.co for v in me0.vertices])
    F = [tuple(p.vertices) for p in me0.polygons]
    vs, fs = [], []
    for k, pl in enumerate(places):
        x, y, z = pl[:3]
        yaw = pl[3] if len(pl) > 3 else 0.0
        sz = pl[4] if len(pl) > 4 else 1.0
        c, s = math.cos(yaw), math.sin(yaw)
        w = np.stack([V[:, 0] * c - V[:, 1] * s + x, V[:, 0] * s + V[:, 1] * c + y, V[:, 2] * sz + z], 1)
        o = len(vs)
        vs += w.tolist()
        fs += [tuple(i + o for i in f) for f in F]
    return mesh(name, vs, fs, m, smooth=True)


def lathe_me(prof, seg=16):
    vs, fs = [], []
    n = len(prof)
    for r, z in prof:
        for k in range(seg):
            a = math.tau * k / seg
            vs.append((r * math.cos(a), r * math.sin(a), z))
    for i in range(n - 1):
        for k in range(seg):
            q = (k + 1) % seg
            fs.append((i * seg + k, i * seg + q, (i + 1) * seg + q, (i + 1) * seg + k))
    me = bpy.data.meshes.new('lathe')
    me.from_pydata(vs, [], fs)
    return me


# ------------------------------------------------------------------ materials
def tc_map(g, tc, scale):
    return g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]


def teximg(g, name, vec, proj='BOX'):
    return g.n('ShaderNodeTexImage', {'image': img(name), 'projection': proj, 'projection_blend': 0.25}, _0=vec).outputs[0]


def tmat(name, tex, scale, tint=(1, 1, 1), val=1.0, bump=1.0, wet=0.0, rough_k=1.0, sat=1.0):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = tc_map(g, tc, scale)
    c = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=teximg(g, tex + '_diff', mp), Saturation=sat, Value=val * (1 - 0.45 * wet)).outputs[0], tint + (1,), 'MULTIPLY')
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=teximg(g, tex + '_nor', mp)).outputs[0]
    ro = g.n('ShaderNodeSeparateColor', _0=teximg(g, tex + '_arm', mp)).outputs[1] if 'tex_' + tex + '_arm' in bpy.data.images else 0.8
    ro = g.math('MULTIPLY', ro, rough_k * (1 - 0.7 * wet))
    soot = g.sstep(g.noise(tc, 0.8, 4.0, 0.6), 0.4, 0.75)
    c = g.mixc(g.math('MULTIPLY', soot, 0.5), c, g.mixc(1.0, c, (0.35, 0.33, 0.30, 1), 'MULTIPLY'))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm).outputs[0])
    return m


def simple(name, col, rough, metal=0.0, coat=0.0, **k):
    m, g = mat(name)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Roughness=rough, Metallic=metal, Coat_Weight=coat, **k).outputs[0])
    return m


def lampm(name, temp, strength, tint=(1, 1, 1)):
    """A fluorescent tube or an LED strip: blackbody light at temp kelvin, a little green in the tubes."""
    m, g = mat(name)
    bb = g.n('ShaderNodeBlackbody', Temperature=temp).outputs[0]
    c = g.mixc(1.0, bb, tint + (1,), 'MULTIPLY')
    em = g.n('ShaderNodeEmission', Color=c, Strength=strength)
    g.out(em.outputs[0])
    return m, em


def glassm(name, tint=(0.92, 0.95, 0.93), rough=0.03):
    """Window glass: see-through, a reflection at a glance, and no shadow."""
    m, g = mat(name)
    fr = g.n('ShaderNodeFresnel', IOR=1.52).outputs[0]
    tr = g.n('ShaderNodeBsdfTransparent', Color=tint + (1,)).outputs[0]
    gl = g.n('ShaderNodeBsdfGlossy', Color=(1, 1, 1, 1), Roughness=rough).outputs[0]
    sh = g.n('ShaderNodeMixShader', Fac=g.math('ADD', g.math('MULTIPLY', fr, 0.85), 0.05), _1=tr, _2=gl).outputs[0]
    lp = g.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    g.out(g.n('ShaderNodeMixShader', Fac=lp, _1=sh, _2=tr).outputs[0])
    return m


def grime(g, tc, z, lum_scale=1.6, foot_h=1.1, streaks=0.6):
    """How dirty a wall is at a point (0 clean, 1 black with it): worst at the foot, streaked under leaks, and blotched."""
    gl = g.n('ShaderNodeRGBToBW', Color=teximg(g, 'dirty_concrete_diff', tc_map(g, tc, lum_scale))).outputs[0]
    foot = g.math('SUBTRACT', 1.0, g.sstep(z, -0.05, foot_h))
    nz = g.noise(tc, 2.2, 4.0, 0.6)
    st = g.n('ShaderNodeMapping', Vector=tc, Scale=(34.0, 34.0, 0.45)).outputs[0]
    streak = g.math('MULTIPLY', g.sstep(g.noise(st, 1.0, 2.0, 0.5), 0.56, 0.74), g.sstep(g.noise(tc, 0.33, 2.0, 0.5), 0.5, 0.6))
    d = g.math('ADD', g.math('MULTIPLY', foot, g.math('ADD', 0.25, g.math('MULTIPLY', nz, 0.7))), g.math('MULTIPLY', streak, streaks))
    d = g.math('ADD', d, g.math('MULTIPLY', g.math('SUBTRACT', 0.62, gl), 0.6), clamp=True)
    return d


def tilem(name, base=(0.72, 0.71, 0.64), seed=0.0):
    """3 x 6 inch glazed tile in running bond: per tile a little colour and a little tilt, 3 mm grout, four rows of dark
    tile at the foot, and the dirt of a hundred years on top."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sp = g.n('ShaderNodeSeparateXYZ', Vector=tc)
    x, z = sp.outputs[0], sp.outputs[2]
    TW, TH = 0.1524, 0.0762
    zr = g.math('DIVIDE', z, TH)
    row, fz = g.math('FLOOR', zr), g.math('FRACT', zr)
    xr = g.math('ADD', g.math('DIVIDE', x, TW), g.math('MULTIPLY', g.math('FLOORED_MODULO', row, 2.0), 0.5))
    col, fx = g.math('FLOOR', xr), g.math('FRACT', xr)
    dx = g.math('MULTIPLY', g.math('MINIMUM', fx, g.math('SUBTRACT', 1.0, fx)), TW)
    dz = g.math('MULTIPLY', g.math('MINIMUM', fz, g.math('SUBTRACT', 1.0, fz)), TH)
    d = g.math('MINIMUM', dx, dz)
    rnd = g.n('ShaderNodeTexWhiteNoise', Vector=g.n('ShaderNodeCombineXYZ', X=col, Y=row, Z=seed).outputs[0]).outputs['Color']
    rs = g.n('ShaderNodeSeparateColor', _0=rnd)
    r1, r2, r3 = rs.outputs[0], rs.outputs[1], rs.outputs[2]
    grout = g.math('LESS_THAN', d, 0.0016)
    bev = g.sstep(d, 0.0014, 0.0060)
    tilt = g.math('ADD', g.math('MULTIPLY', g.math('MULTIPLY', g.math('SUBTRACT', r1, 0.5), fx), 0.0036),
                  g.math('MULTIPLY', g.math('MULTIPLY', g.math('SUBTRACT', r2, 0.5), fz), 0.0024))
    wav = g.math('MULTIPLY', g.noise(tc, 0.6, 2.0, 0.5), 0.012)
    glz = g.math('MULTIPLY', g.noise(tc, 70.0, 2.0, 0.5), 0.00010)
    h = g.math('ADD', g.math('ADD', g.math('MULTIPLY', bev, 0.0022), tilt), g.math('ADD', wav, glz))
    c = g.mixc(g.math('LESS_THAN', z, 0.3049), base + (1,), (0.055, 0.075, 0.068, 1))
    c = g.mixc(g.math('GREATER_THAN', r1, 0.988), c, (0.66, 0.69, 0.68, 1))      # tiles put back since, a cooler white
    c = g.n('ShaderNodeHueSaturation', Color=c, Value=g.math('ADD', 0.92, g.math('MULTIPLY', r3, 0.09))).outputs[0]
    dirt = grime(g, tc, z)
    c = g.mixc(dirt, c, g.mixc(1.0, c, (0.38, 0.33, 0.26, 1), 'MULTIPLY'))
    gc = g.mixc(dirt, (0.26, 0.25, 0.22, 1), (0.07, 0.065, 0.06, 1))
    gone = g.math('MULTIPLY', g.math('GREATER_THAN', r2, 0.9965), g.math('GREATER_THAN', z, 0.32))   # a tile fallen out
    grout = g.math('MAXIMUM', grout, gone)
    h = g.math('SUBTRACT', h, g.math('MULTIPLY', gone, 0.004))
    c = g.mixc(grout, c, gc)
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=grout, A=g.math('ADD', 0.06, g.math('MULTIPLY', dirt, 0.42)), B=0.85).outputs[0]
    nm = g.bump(h, 1.0, 1.0)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm).outputs[0])
    return m


def mosm(name, im, ncols, nrows, pitch=0.017, w=None, h=None, z0=0.0, flip=False, mask=None):
    """Unglazed mosaic from an image, one pixel a tessera: the grout, each tessera a little proud and tipped, and grime.
    Tablet mode (w, h): object coordinates centred on the tablet. Band mode: u along x repeating, v up from z0."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sp = g.n('ShaderNodeSeparateXYZ', Vector=tc)
    x, z = sp.outputs[0], sp.outputs[2]
    if w:
        u = g.math('ADD', g.math('DIVIDE', x, w), 0.5)
        v = g.math('ADD', g.math('DIVIDE', z, h), 0.5)
    else:
        u = g.math('DIVIDE', g.math('MULTIPLY', x, -1.0 if flip else 1.0), ncols * pitch)
        v = g.math('DIVIDE', g.math('SUBTRACT', z, z0), nrows * pitch)
    uv = g.n('ShaderNodeCombineXYZ', X=u, Y=v).outputs[0]
    col = g.n('ShaderNodeTexImage', {'image': im, 'interpolation': 'Closest', 'extension': 'EXTEND' if w else 'REPEAT'}, _0=uv).outputs[0]
    cu, cv = g.math('MULTIPLY', u, ncols), g.math('MULTIPLY', v, nrows)
    fx, fz = g.math('FRACT', cu), g.math('FRACT', cv)
    d = g.math('MULTIPLY', g.math('MINIMUM', g.math('MINIMUM', fx, g.math('SUBTRACT', 1.0, fx)), g.math('MINIMUM', fz, g.math('SUBTRACT', 1.0, fz))), pitch)
    rnd = g.n('ShaderNodeTexWhiteNoise', Vector=g.n('ShaderNodeCombineXYZ', X=g.math('FLOOR', cu), Y=g.math('FLOOR', cv), Z=7.0).outputs[0]).outputs['Color']
    rs = g.n('ShaderNodeSeparateColor', _0=rnd)
    grout = g.math('LESS_THAN', d, 0.0011)
    if mask is not None:   # the letters, cut to shape: their own colour, and a grout line round them
        mv = g.n('ShaderNodeRGBToBW', Color=g.n('ShaderNodeTexImage', {'image': mask, 'interpolation': 'Linear', 'extension': 'EXTEND'}, _0=uv).outputs[0]).outputs[0]
        let = g.sstep(mv, 0.42, 0.58)
        ink = g.n('ShaderNodeHueSaturation', Color=(0.011, 0.018, 0.04, 1), Value=g.math('ADD', 0.8, g.math('MULTIPLY', rs.outputs[2], 0.5))).outputs[0]
        col = g.mixc(let, col, ink)
        edge = g.math('LESS_THAN', g.math('ABSOLUTE', g.math('SUBTRACT', mv, 0.5)), 0.2)
        grout = g.math('MAXIMUM', grout, edge)
    hh = g.math('ADD', g.math('MULTIPLY', g.sstep(d, 0.0009, 0.0036), 0.0012),
                g.math('ADD', g.math('MULTIPLY', g.math('MULTIPLY', g.math('SUBTRACT', rs.outputs[0], 0.5), fx), 0.0013),
                       g.math('MULTIPLY', g.math('MULTIPLY', g.math('SUBTRACT', rs.outputs[1], 0.5), fz), 0.0013)))
    hh = g.math('ADD', hh, g.math('MULTIPLY', g.noise(tc, 0.6, 2.0, 0.5), 0.010))
    hh = g.math('SUBTRACT', hh, g.math('MULTIPLY', grout, 0.0008))
    dirt = grime(g, tc, g.math('ADD', z, 1.72) if w else z, foot_h=1.0, streaks=0.35)
    c = g.mixc(g.math('MULTIPLY', dirt, 0.7), col, g.mixc(1.0, col, (0.45, 0.40, 0.33, 1), 'MULTIPLY'))
    c = g.mixc(grout, c, g.mixc(dirt, (0.30, 0.29, 0.26, 1), (0.12, 0.11, 0.10, 1)))
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=grout, A=g.math('ADD', 0.36, g.math('MULTIPLY', dirt, 0.3)), B=0.85).outputs[0]
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=g.bump(hh, 1.0, 1.0)).outputs[0])
    return m


def colm(name='column'):
    """Riveted steel, painted near-black green many times over: the top coat chipped to grey primer and to rust,
    worst at the foot where the mops and the boots hit it."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    oi = g.n('ShaderNodeObjectInfo').outputs['Random']
    vec = g.n('ShaderNodeVectorMath', {'operation': 'ADD'}, _0=tc, _1=g.n('ShaderNodeCombineXYZ', X=g.math('MULTIPLY', oi, 37.0), Y=g.math('MULTIPLY', oi, 11.0)).outputs[0]).outputs[0]
    z = g.n('ShaderNodeSeparateXYZ', Vector=g.n('ShaderNodeNewGeometry').outputs['Position']).outputs[2]
    foot = g.math('SUBTRACT', 1.0, g.sstep(z, 0.0, 0.9))
    chip = g.sstep(g.math('ADD', g.noise(vec, 7.0, 8.0, 0.7), g.math('MULTIPLY', foot, 0.12)), 0.63, 0.645)
    rust = g.sstep(g.math('ADD', g.noise(vec, 3.5, 8.0, 0.68), g.math('MULTIPLY', foot, 0.22)), 0.69, 0.71)
    mp = tc_map(g, vec, 0.6)
    rc = g.mixc(1.0, teximg(g, 'rusty_metal_02_diff', mp), (0.75, 0.62, 0.52, 1), 'MULTIPLY')
    paint = g.mixc(g.math('MULTIPLY', g.noise(vec, 1.5, 3.0, 0.5), 0.5), (0.020, 0.027, 0.024, 1), (0.03, 0.034, 0.03, 1))
    c = g.mixc(chip, paint, (0.20, 0.20, 0.185, 1))
    c = g.mixc(rust, c, rc)
    c = g.mixc(g.math('MULTIPLY', foot, 0.5), c, g.mixc(1.0, c, (0.6, 0.55, 0.48, 1), 'MULTIPLY'))
    ro = g.math('ADD', g.math('MULTIPLY', chip, 0.25), g.math('ADD', 0.36, g.math('MULTIPLY', rust, 0.45)))
    nm = g.n('ShaderNodeNormalMap', Strength=0.7, Color=teximg(g, 'rusty_painted_metal_nor', mp)).outputs[0]
    hh = g.math('ADD', g.math('MULTIPLY', g.math('SUBTRACT', 1.0, chip), 0.00025), g.math('MULTIPLY', rust, 0.0002))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=g.bump(hh, 1.0, 1.0, nm)).outputs[0])
    return m


def floorm():
    """The platform: worn concrete slabs, gum trodden flat in black spots, dirt along the wall, and puddles from the leak."""
    m, g = mat('floor')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sp = g.n('ShaderNodeSeparateXYZ', Vector=tc)
    x, y = sp.outputs[0], sp.outputs[1]
    mp = tc_map(g, tc, 1.7)
    base = g.mixc(1.0, teximg(g, 'concrete_floor_worn_001_diff', mp), (0.40, 0.385, 0.36, 1), 'MULTIPLY')
    stain = g.n('ShaderNodeRGBToBW', Color=teximg(g, 'dirty_concrete_diff', tc_map(g, tc, 2.4))).outputs[0]
    base = g.mixc(g.sstep(stain, 0.55, 0.2), base, g.mixc(1.0, base, (0.45, 0.42, 0.38, 1), 'MULTIPLY'))
    blot = g.sstep(g.noise(tc, 0.9, 5.0, 0.65), 0.5, 0.72)
    base = g.mixc(g.math('MULTIPLY', blot, 0.6), base, g.mixc(1.0, base, (0.55, 0.52, 0.47, 1), 'MULTIPLY'))
    wall = g.sstep(y, 3.4, 4.5)
    base = g.mixc(g.math('MULTIPLY', wall, 0.55), base, g.mixc(1.0, base, (0.45, 0.42, 0.38, 1), 'MULTIPLY'))
    joint = g.math('LESS_THAN', g.math('ABSOLUTE', g.math('SUBTRACT', g.math('FRACT', g.math('DIVIDE', x, 3.048)), 0.5)), 0.0012)
    base = g.mixc(g.math('MULTIPLY', joint, 0.8), base, (0.03, 0.03, 0.03, 1))
    vo = g.n('ShaderNodeTexVoronoi', Vector=tc, Scale=13.0, Randomness=1.0)
    gum = g.math('MULTIPLY', g.math('LESS_THAN', vo.outputs['Distance'], 0.07), g.math('GREATER_THAN', g.n('ShaderNodeSeparateColor', _0=vo.outputs['Color']).outputs[0], 0.45))
    gum = g.math('MULTIPLY', gum, g.sstep(g.noise(tc, 40.0, 2.0, 0.5), 0.3, 0.45))
    base = g.mixc(gum, base, (0.035, 0.034, 0.032, 1))
    pud, wet = None, None
    for px_, py_, pr_ in PUDDLES:    # standing water, and round it a ring of damp concrete that fades out
        dxy = g.n('ShaderNodeVectorMath', {'operation': 'DISTANCE'}, _0=g.n('ShaderNodeCombineXYZ', X=x, Y=y).outputs[0], _1=(px_, py_, 0.0)).outputs['Value']
        dn_ = g.math('ADD', dxy, g.math('MULTIPLY', g.noise(tc, 1.8, 3.0, 0.6), 0.8 * pr_))
        p_ = g.math('SUBTRACT', 1.0, g.sstep(dn_, pr_ - 0.02, pr_ + 0.07))
        w_ = g.math('SUBTRACT', 1.0, g.sstep(g.math('ADD', dn_, g.math('MULTIPLY', g.noise(tc, 6.0, 3.0, 0.6), 0.25)), pr_, pr_ + 0.45))
        pud = p_ if pud is None else g.math('MAXIMUM', pud, p_)
        wet = w_ if wet is None else g.math('MAXIMUM', wet, w_)
    pud = g.math('MAXIMUM', pud, g.math('MULTIPLY', g.sstep(g.noise(g.n('ShaderNodeMapping', Vector=tc, Scale=(0.35, 0.6, 1)).outputs[0], 1.0, 3.0, 0.55), 0.62, 0.66), wall))
    ro = g.math('MULTIPLY', g.n('ShaderNodeSeparateColor', _0=teximg(g, 'concrete_floor_worn_001_arm', mp)).outputs[1], g.math('ADD', 0.8, g.math('MULTIPLY', g.sstep(y, 0.8, 2.6), 0.4)))
    ro = g.math('ADD', ro, g.math('MULTIPLY', blot, 0.15), clamp=True)
    # a hundred years of feet: big dark blotches, the walked middle a little paler and polished, grime at the wall
    blot2 = g.sstep(g.noise(tc, 0.22, 3.0, 0.6), 0.42, 0.72)
    base = g.mixc(g.math('MULTIPLY', blot2, 0.65), base, g.mixc(1.0, base, (0.42, 0.40, 0.37, 1), 'MULTIPLY'))
    path = g.math('MULTIPLY', g.sstep(y, 0.9, 1.6), g.math('SUBTRACT', 1.0, g.sstep(y, 2.6, 3.4)))
    ro = g.math('SUBTRACT', ro, g.math('MULTIPLY', path, 0.18))
    sp2 = g.sstep(g.noise(tc, 11.0, 2.0, 0.5), 0.62, 0.70)      # small dark spatters
    base = g.mixc(g.math('MULTIPLY', sp2, 0.5), base, (0.05, 0.048, 0.045, 1))
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=wet, A=ro, B=0.28).outputs[0]
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=pud, A=ro, B=g.math('ADD', 0.03, g.math('MULTIPLY', g.noise(tc, 4.0, 2.0, 0.5), 0.05))).outputs[0]
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=gum, A=ro, B=0.35).outputs[0]
    base = g.mixc(g.math('MULTIPLY', wet, 0.45), base, g.mixc(1.0, base, (0.55, 0.55, 0.55, 1), 'MULTIPLY'))
    base = g.mixc(g.math('MULTIPLY', pud, 0.55), base, g.mixc(1.0, base, (0.45, 0.45, 0.45, 1), 'MULTIPLY'))
    nm = g.n('ShaderNodeNormalMap', Strength=g.math('SUBTRACT', 1.0, g.math('MAXIMUM', pud, g.math('MULTIPLY', wet, 0.6))), Color=teximg(g, 'concrete_floor_worn_001_nor', mp)).outputs[0]
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=base, Roughness=ro, Normal=nm).outputs[0])
    return m


def stripm():
    """The yellow tactile strip along the edge: truncated domes on a 50 mm grid, dirt packed between them, and the patch
    by x = 0 where the rear door always stops, worn grey and smooth."""
    m, g = mat('strip')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sp = g.n('ShaderNodeSeparateXYZ', Vector=tc)
    x, y = sp.outputs[0], sp.outputs[1]
    fx = g.math('SUBTRACT', g.math('FRACT', g.math('DIVIDE', x, 0.05)), 0.5)
    fy = g.math('SUBTRACT', g.math('FRACT', g.math('DIVIDE', y, 0.05)), 0.5)
    d = g.math('MULTIPLY', g.n('ShaderNodeVectorMath', {'operation': 'LENGTH'}, _0=g.n('ShaderNodeCombineXYZ', X=fx, Y=fy).outputs[0]).outputs['Value'], 0.05)
    worn = g.math('MULTIPLY', g.n('ShaderNodeMath', {'operation': 'EXPONENT'}, _0=g.math('MULTIPLY', g.math('MULTIPLY', x, x), -0.9)).outputs[0],
                  g.sstep(g.math('ADD', g.noise(tc, 6.0, 4.0, 0.6), g.math('MULTIPLY', g.math('MULTIPLY', x, x), -0.08)), 0.25, 0.5))
    hh = g.math('MULTIPLY', g.math('SUBTRACT', 1.0, g.sstep(d, 0.0055, 0.0115)), g.math('MULTIPLY', 0.005, g.math('SUBTRACT', 1.0, g.math('MULTIPLY', worn, 0.4))))
    gap = g.sstep(d, 0.0095, 0.02)
    yel = g.mixc(g.math('MULTIPLY', g.noise(tc, 3.0, 3.0, 0.5), 0.4), (0.72, 0.40, 0.012, 1), (0.55, 0.30, 0.01, 1))
    c = g.mixc(g.math('MULTIPLY', gap, 0.7), yel, (0.13, 0.10, 0.06, 1))
    c = g.mixc(g.math('MULTIPLY', worn, 0.45), c, (0.36, 0.28, 0.12, 1))
    dn = g.sstep(g.noise(tc, 1.4, 4.0, 0.6), 0.45, 0.75)
    c = g.mixc(g.math('MULTIPLY', dn, 0.6), c, g.mixc(1.0, c, (0.35, 0.32, 0.27, 1), 'MULTIPLY'))
    vo = g.n('ShaderNodeTexVoronoi', Vector=tc, Scale=6.0, Randomness=1.0)
    gum = g.math('MULTIPLY', g.math('LESS_THAN', vo.outputs['Distance'], 0.035), g.math('GREATER_THAN', g.n('ShaderNodeSeparateColor', _0=vo.outputs['Color']).outputs[0], 0.7))
    c = g.mixc(gum, c, (0.04, 0.038, 0.035, 1))
    ro = g.math('ADD', g.math('MULTIPLY', gap, 0.25), g.math('SUBTRACT', 0.5, g.math('MULTIPLY', worn, 0.22)))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=g.bump(hh, 1.0, 1.0)).outputs[0])
    return m


def bedm():
    """The track bed: oily concrete, black under the rails, and standing water in the low places."""
    m, g = mat('bed')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = tc_map(g, tc, 1.5)
    c = g.mixc(1.0, teximg(g, 'dirty_concrete_diff', mp), (0.30, 0.28, 0.26, 1), 'MULTIPLY')
    pud = g.sstep(g.noise(g.n('ShaderNodeMapping', Vector=tc, Scale=(0.25, 0.9, 1)).outputs[0], 1.0, 3.0, 0.55), 0.57, 0.6)
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=pud, A=0.8, B=0.03).outputs[0]
    c = g.mixc(g.math('MULTIPLY', pud, 0.6), c, g.mixc(1.0, c, (0.35, 0.35, 0.35, 1), 'MULTIPLY'))
    nm = g.n('ShaderNodeNormalMap', Strength=g.math('SUBTRACT', 1.0, pud), Color=teximg(g, 'dirty_concrete_nor', mp)).outputs[0]
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm).outputs[0])
    return m


def woodm(name, col, rough=0.8, grain=(1.0, 40.0, 40.0)):
    """Wood: grain along x, creosote or varnish by its colour."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    oi = g.n('ShaderNodeObjectInfo').outputs['Random']
    v = g.n('ShaderNodeMapping', Vector=tc, Location=(0, 0, 0), Scale=grain).outputs[0]
    v = g.n('ShaderNodeVectorMath', {'operation': 'ADD'}, _0=v, _1=g.n('ShaderNodeCombineXYZ', X=g.math('MULTIPLY', oi, 50.0)).outputs[0]).outputs[0]
    n = g.noise(v, 1.0, 6.0, 0.65)
    c = g.mixc(n, tuple(k * 0.55 for k in col) + (1,), tuple(k * 1.25 for k in col) + (1,))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=rough, Normal=g.bump(n, 0.0015, 1.0)).outputs[0])
    return m


def brushed(name, col=(0.58, 0.57, 0.55), rough=0.26):
    """Stainless steel, brushed along x, finger-marked."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    st = g.noise(g.n('ShaderNodeMapping', Vector=tc, Scale=(2.0, 600.0, 600.0)).outputs[0], 1.0, 2.0, 0.5)
    sm_ = g.sstep(g.noise(tc, 3.0, 4.0, 0.6), 0.5, 0.8)
    ro = g.math('ADD', rough, g.math('ADD', g.math('MULTIPLY', st, 0.08), g.math('MULTIPLY', sm_, 0.18)))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Metallic=1.0, Roughness=ro, Normal=g.bump(st, 0.0002, 1.0)).outputs[0])
    return m


def hazem(dens):
    m, g = mat('haze')
    sc_ = g.n('ShaderNodeVolumeScatter', Color=(0.85, 0.86, 0.84, 1), Density=dens, Anisotropy=0.5).outputs[0]
    g.n('ShaderNodeOutputMaterial', Volume=sc_)
    return m


# where water stands on the platform: (x, y, radius); the drip in shot 1 falls in the first
PUDDLES = [(-9.08, 1.36, 0.5), (-6.2, 3.85, 0.7), (1.4, 3.7, 0.55), (-3.3, 1.15, 0.3), (5.2, 2.6, 0.35), (12.0, 3.9, 0.8)]
M_TILE = tilem('tile')
M_TILE2 = tilem('tile_far', (0.78, 0.78, 0.73), 3.0)
M_COL = colm()
M_FLOOR = floorm()
M_STRIP = stripm()
M_BED = bedm()
M_TIE = woodm('tie', (0.05, 0.038, 0.03), 0.85)
M_BOARD = woodm('board', (0.16, 0.14, 0.12), 0.9)
M_BENCH = woodm('bench', (0.12, 0.075, 0.045), 0.35, (1.0, 60.0, 60.0))
M_RUST = tmat('rail', 'rusty_metal_02', 0.4, (0.55, 0.45, 0.4), 0.8, 1.0)
M_TOP = simple('railtop', (0.62, 0.62, 0.64), 0.12, 1.0)
M_EDGE = tmat('edge', 'concrete', 1.2, (0.42, 0.41, 0.39), 0.8, 1.0)
M_FACE = tmat('face', 'dirty_concrete', 1.5, (0.32, 0.31, 0.29), 0.8, 1.0)
M_CEIL = tmat('ceiling', 'painted_concrete', 1.8, (0.40, 0.39, 0.36), 0.8, 1.0, sat=0.08)
M_UPPER = tmat('upper', 'painted_concrete', 1.6, (0.50, 0.49, 0.45), 0.85, 1.0, sat=0.12)
M_CAP = simple('cap', (0.26, 0.15, 0.055), 0.14)
M_PIPE = simple('pipe', (0.18, 0.18, 0.17), 0.55, 0.6)
M_BLACK = simple('enamel', (0.012, 0.012, 0.012), 0.22)
M_WHITE = simple('signwhite', (0.80, 0.80, 0.78), 0.3)
M_INSUL = simple('insulator', (0.35, 0.30, 0.25), 0.35)
M_TUBE, E_TUBE = lampm('tube', LK['tube_k'], LK['tube'], (0.88, 1.0, 0.84))
M_TUBE_DIM, E_DIM = lampm('tube_dim', 3900, LK['tube'] * 0.16, (0.78, 1.0, 0.66))
M_TUBE_FL, E_FL = lampm('tube_flicker', LK['tube_k'], LK['tube'], (0.88, 1.0, 0.84))
for m_ in (M_TUBE, M_TUBE_DIM, M_TUBE_FL):
    m_.cycles.emission_sampling = 'FRONT_BACK'

# the fluorescent battens from the kit: the body stays, its own glow off (our tubes give the light), the cover clear
for m_ in bpy.data.materials:
    n_ = m_.name.lower()
    if 'mounted_fluorescent' in n_ and m_.use_nodes:
        b_ = next((q for q in m_.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None)
        if b_ and 'glass' not in n_:
            b_.inputs['Emission Strength'].default_value = 0.0


# ------------------------------------------------------------------ the mosaics: TOLLIVER ST in tile, and the band
FONT = None
fonts = sorted(glob.glob('/usr/share/fonts/**/*.ttf', recursive=True) + glob.glob('/opt/render/blender/**/datafiles/fonts/*', recursive=True))
print('NOTE fonts', len(fonts), [os.path.basename(f) for f in fonts][:40], flush=True)
for pat in ('DejaVuSansCondensed-Bold', 'LiberationSansNarrow-Bold', 'DejaVuSans-Bold.', 'LiberationSans-Bold.', 'FreeSansBold', 'NotoSans-Bold'):
    hit = [f for f in fonts if pat in os.path.basename(f)]
    if hit:
        try:
            FONT = bpy.data.fonts.load(hit[0])
            break
        except Exception as ex:
            print('font', hit[0], ex)
print('NOTE font', FONT.filepath if FONT else 'built-in', flush=True)


def text_mesh(text, size=1.0, bold=0.0, spacing=1.0):
    cu = bpy.data.curves.new('txt', 'FONT')
    cu.body = text
    if FONT:
        cu.font = FONT
    cu.size = size
    cu.align_x, cu.align_y = 'CENTER', 'CENTER'
    cu.space_character = spacing
    cu.offset = bold
    ob = bpy.data.objects.new('txt', cu)
    sc.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob)
    return me


def text_mask(text, W, H, hfrac, wfrac, bold, spacing=1.12, samples=((0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7), (0.5, 0.5))):
    me = text_mesh(text, 1.0, bold, spacing)
    co = np.array([v.co for v in me.vertices])
    bvh = BVHTree.FromPolygons([Vector(v) for v in co], [tuple(p.vertices) for p in me.polygons])
    x0, y0 = co[:, 0].min(), co[:, 1].min()
    x1, y1 = co[:, 0].max(), co[:, 1].max()
    s = min(hfrac * H / (y1 - y0), wfrac * W / (x1 - x0))
    out = np.zeros((H, W), bool)
    for j in range(H):
        for i in range(W):
            hit = 0
            for a, b in samples:
                px = (i + a - W / 2) / s + (x0 + x1) / 2
                py = (j + b - H / 2) / s + (y0 + y1) / 2
                hit += bvh.ray_cast(Vector((px, py, 1.0)), Vector((0, 0, -1)))[0] is not None
            out[j, i] = hit * 2 > len(samples)
    print('NOTE text', text, 'tesserae', int(out.sum()), 'scale', round(s, 2), flush=True)
    return out


SLATE, OCHRE, UMBER = (0.27, 0.30, 0.35), (0.78, 0.56, 0.24), (0.40, 0.27, 0.15)
CREAM, TERRA, INK = (0.88, 0.85, 0.76), (0.64, 0.32, 0.21), (0.13, 0.16, 0.23)
RNG = np.random.default_rng(23)


def jitter(a):
    H, W, _ = a.shape
    a = a * RNG.uniform(0.9, 1.04, (H, W, 1)) * RNG.uniform(0.975, 1.025, (H, W, 3))
    odd = RNG.random((H, W)) < 0.004
    a[odd] *= 0.82
    return np.clip(a, 0, 1)


def make_image(name, a):
    H, W, _ = a.shape
    im = bpy.data.images.new(name, W, H, alpha=False)
    px = np.concatenate([a, np.ones((H, W, 1))], 2).astype(np.float32)
    im.pixels.foreach_set(px.ravel())
    im.update()
    im.pack()
    return im


def tablet_image(text):
    W, H = 160, 48
    a = np.zeros((H, W, 3))
    a[:] = CREAM
    yy, xx = np.mgrid[0:H, 0:W]
    ring = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy))
    a[ring < 2] = SLATE
    band = (ring >= 2) & (ring < 5)
    a[band] = OCHRE
    a[band & (ring == 3) & ((xx + yy) % 4 == 0)] = UMBER
    a[ring == 5] = SLATE
    F = 6
    mk = text_mask(text, (W - 12) * F, (H - 12) * F, 0.5, 0.9, LK['bold'], samples=((0.5, 0.5),))
    hr = np.zeros((H * F, W * F, 3))
    hr[6 * F:(H - 6) * F, 6 * F:(W - 6) * F][mk] = 1.0
    return make_image('tablet', jitter(a)), make_image('tablet_letters', hr), W, H


def band_image(reps=10):
    W0, H = 48, 27
    W = W0 * reps
    a = np.zeros((H, W, 3))
    a[:] = CREAM
    yy, xx = np.mgrid[0:H, 0:W]
    e = np.minimum(yy, H - 1 - yy)
    a[e < 2] = SLATE
    a[(e >= 2) & (e < 5)] = OCHRE
    a[e == 5] = SLATE
    lx = xx % W0
    cx = np.where(lx < 24, 12, 36)
    md = np.abs(lx - cx) + np.abs(yy - 13)
    a[(e > 5) & (md >= 5) & (md <= 6)] = TERRA
    a[(e > 5) & (md <= 1)] = SLATE
    a[(e > 5) & (md == 3) & ((lx == cx) | (yy == 13))] = UMBER
    a[(e > 5) & (md >= 9) & (yy == 13)] = SLATE
    return make_image('band', jitter(a)), W, H


IM_TAB, IM_LET, TW_, TH_ = tablet_image('TOLLIVER ST')
IM_BAND, BW_, BH_ = band_image()
PITCH = 0.017
TAB_W, TAB_H = TW_ * PITCH, TH_ * PITCH
M_TAB = mosm('tablet', IM_TAB, TW_, TH_, PITCH, TAB_W, TAB_H, mask=IM_LET)
BAND_Z0 = 2.286
M_BAND = mosm('band', IM_BAND, BW_, BH_, PITCH, z0=BAND_Z0)
M_BAND2 = mosm('band_far', IM_BAND, BW_, BH_, PITCH, z0=BAND_Z0, flip=True)


# ------------------------------------------------------------------ the station
def wall(name, y, z0, z1, m, face=-1, xa=X0, xb=X1):
    """A wall plane at y facing -y (face=-1) or +y."""
    if face < 0:
        vs = [(xa, y, z0), (xb, y, z0), (xb, y, z1), (xa, y, z1)]
    else:
        vs = [(xb, y, z0), (xa, y, z0), (xa, y, z1), (xb, y, z1)]
    return mesh(name, vs, [(0, 1, 2, 3)], m)


BAND_H = BH_ * PITCH
for yw, face, mt, mb in ((WALL_Y, -1, M_TILE, M_BAND), (FAR_Y, 1, M_TILE2, M_BAND2)):
    wall('tile', yw, 0.0, 2.95, mt, face, WEST, EAST)
    wall('band', yw + face * 0.002, BAND_Z0, BAND_Z0 + BAND_H, mb, face, WEST, EAST)
    wall('upper', yw, 2.95, CEIL_Z + 0.05, M_UPPER, face, WEST, EAST)
    box('cap', (EAST - WEST, 0.05, 0.09), ((EAST + WEST) / 2, yw + face * 0.02, 2.93), M_CAP, r=0.02, sub=3)
    for k, zz in enumerate((3.12, 3.2, 3.29)):    # conduits along the top of the wall
        rod('conduit', [(WEST, yw + face * (0.06 + 0.01 * k), zz), (EAST, yw + face * (0.06 + 0.01 * k), zz)], 0.018 + 0.006 * k, M_PIPE, 10)
wall('trackwall', FAR_Y, BED_Z, 0.0, M_FACE, 1)
# the name tablets: on the platform wall, and across the tracks facing it
TAB_X = (-18.288, 0.0, 18.288)
tme = bpy.data.meshes.new('tablet')
tme.from_pydata([(-TAB_W / 2, 0, -TAB_H / 2), (TAB_W / 2, 0, -TAB_H / 2), (TAB_W / 2, 0, TAB_H / 2), (-TAB_W / 2, 0, TAB_H / 2)], [], [(0, 1, 2, 3)])
for tx in TAB_X:
    put('tablet', tme, (tx, WALL_Y - 0.0015, 1.72), m=M_TAB)
    put('tablet', tme, (tx + 2.286, FAR_Y + 0.0015, 1.72), (0, 0, math.pi), m=M_TAB)

# the platform: slab, its nosing, the void under the edge, the wall down to the bed
mesh('floor', [(X0, 0.0, 0), (X1, 0.0, 0), (X1, WALL_Y, 0), (X0, WALL_Y, 0)], [(0, 1, 2, 3)], M_FLOOR)
put('nosing', rbox('nosing', (X1 - X0, 0.42, 0.24), 0.012, 2), (0, 0.21, -0.121), m=M_EDGE)
mesh('under', [(X0, 0.42, -0.24), (X1, 0.42, -0.24), (X1, 0.0, -0.24), (X0, 0.0, -0.24)], [(0, 1, 2, 3)], M_FACE)
mesh('pface', [(X0, 0.42, BED_Z), (X1, 0.42, BED_Z), (X1, 0.42, -0.24), (X0, 0.42, -0.24)], [(0, 1, 2, 3)], M_FACE)
mesh('bed', [(X0, FAR_Y, BED_Z), (X1, FAR_Y, BED_Z), (X1, 0.42, BED_Z), (X0, 0.42, BED_Z)], [(0, 1, 2, 3)], M_BED)
# the yellow strip and, near the cameras, its domes in the round
mesh('strip', [(X0, 0.015, 0.003), (X1, 0.015, 0.003), (X1, 0.625, 0.003), (X0, 0.625, 0.003)], [(0, 1, 2, 3)], M_STRIP)
DOME = lathe_me([(0.0115, 0.0), (0.0112, 0.0012), (0.0098, 0.0031), (0.0074, 0.0046), (0.0056, 0.0051), (0.0, 0.0052)], 14)
dp = []
for i in range(int(-3.0 / 0.05), int(3.0 / 0.05)):
    for j in range(1, 12):
        x_, y_ = (i + 0.5) * 0.05, (j + 0.5) * 0.05
        dp.append((x_, y_, 0.003, 0.0, 1.0 - 0.4 * math.exp(-0.9 * x_ * x_)))
tiled('domes', DOME, dp, M_STRIP)

# the track: ties every 0.6 m, two rails, a third rail under its board on the far side; and the far track
RAIL = [(-0.075, 0), (0.075, 0), (0.075, 0.012), (0.009, 0.03), (0.009, 0.12), (0.036, 0.13), (0.036, 0.172), (-0.036, 0.172),
        (-0.036, 0.13), (-0.009, 0.12), (-0.009, 0.03), (-0.075, 0.012)]
TIE = rbox('tie', (0.22, 2.55, 0.16), 0.01, 2)
INS = rbox('ins', (0.12, 0.12, 0.13), 0.02, 3)
BRK = rbox('brk', (0.05, 0.05, 0.42), 0.005, 2)
for ty in (TRACK_Y, TRACK2_Y):
    tz = RAIL_Z - 0.172 - 0.08 + 0.0
    for k in range(int(X0 / 0.6), int(X1 / 0.6)):
        put('tie', TIE, (k * 0.6 + 0.07 * math.sin(k * 1.7), ty, tz), (0, 0, 0.01 * math.sin(k * 2.3)), m=M_TIE)
    for s in (-1, 1):
        yr = ty + s * GAUGE / 2
        extrude_x('rail', [(yr + a, RAIL_Z - 0.172 + b) for a, b in RAIL], X0, X1, M_RUST)
        extrude_x('railtop', [(yr - 0.034, RAIL_Z - 0.006), (yr + 0.034, RAIL_Z - 0.006), (yr + 0.03, RAIL_Z + 0.001), (yr - 0.03, RAIL_Z + 0.001)], X0, X1, M_TOP)
    y3 = ty - GAUGE / 2 - 0.72
    fbox('thirdrail', (X1 - X0, 0.08, 0.09), (0, y3, RAIL_Z + 0.045), M_RUST, bev=0.004)
    fbox('board', (X1 - X0, 0.27, 0.035), (0, y3 + 0.02, RAIL_Z + 0.16), M_BOARD, bev=0.004)
    for k in range(int(X0 / 3.0), int(X1 / 3.0)):
        put('insulator', INS, (k * 3.0, y3, RAIL_Z - 0.06), m=M_INSUL)
        put('bracket', BRK, (k * 3.0 + 1.5, y3 - 0.16, (BED_Z + RAIL_Z + 0.17) / 2), m=M_PIPE)
# litter on the bed
rr = random.Random(5)
PAPER = rbox('paper', (0.09, 0.06, 0.003), 0.002, 3, amps=(0.004,), freqs=(40,))
M_PAPER = simple('paper', (0.62, 0.6, 0.55), 0.7)
for _ in range(140):
    put('paper', PAPER, (rr.uniform(-30, 30), rr.uniform(FAR_Y + 0.3, 0.3), BED_Z + 0.004), (0, 0, rr.uniform(0, 6.3)), m=M_PAPER, scale=rr.uniform(0.6, 1.5))

# the steel: columns on the platform and between the tracks, the girders on them, the cross beams, the arches between
b_, d_, tf, tw_ = 0.15, 0.32, 0.022, 0.014
ISEC = [(-b_, -d_ / 2), (b_, -d_ / 2), (b_, -d_ / 2 + tf), (tw_ / 2, -d_ / 2 + tf), (tw_ / 2, d_ / 2 - tf), (b_, d_ / 2 - tf), (b_, d_ / 2),
        (-b_, d_ / 2), (-b_, d_ / 2 - tf), (-tw_ / 2, d_ / 2 - tf), (-tw_ / 2, -d_ / 2 + tf), (-b_, -d_ / 2 + tf)]
cbm = bmesh.new()
cbm.from_mesh(prism('col', ISEC, 0.12, GIRD_Z, M_COL))
for s in (-1, 1):
    for xr_ in (-0.105, 0.105):
        for k in range(int((GIRD_Z - 0.3) / 0.095)):
            bmesh.ops.create_uvsphere(cbm, u_segments=8, v_segments=4, radius=0.0095,
                                      matrix=Matrix.Translation((xr_, s * d_ / 2, 0.25 + k * 0.095)) @ Matrix.Diagonal((1, 0.55, 1, 1)))
for z_ in (GIRD_Z - 0.25, 0.32):      # the cap and base plates
    bmesh.ops.create_cube(cbm, size=1.0, matrix=Matrix.Translation((0, 0, z_)) @ Matrix.Diagonal((0.36, 0.38, 0.03, 1)))
COLME = bpy.data.meshes.new('column')
cbm.to_mesh(COLME)
cbm.free()
PLINTH = rbox('plinth', (0.46, 0.48, 0.12), 0.02, 2)
COLS = []
for cy in (COL_Y, COL2_Y):
    for k in range(int(X0 / CSP) + 1, int(X1 / CSP)):
        cx = k * CSP + (CSP / 2 if cy > 0 else 0.0)
        o = bevel(put('column', COLME, (cx, cy, 0.0 if cy > 0 else BED_Z + 0.0), m=M_COL), 0.003, 1)
        if cy < 0:   # between the tracks they stand on the bed and run up 1.3 m more
            o.scale = (1, 1, (GIRD_Z - BED_Z) / GIRD_Z)
        put('plinth', PLINTH, (cx, cy, 0.06 if cy > 0 else BED_Z + 0.06), m=M_EDGE)
        COLS.append((cx, cy))
    fbox('girder', (X1 - X0, 0.36, BEAM_Z - GIRD_Z), (0, cy, (GIRD_Z + BEAM_Z) / 2), M_COL, bev=0.004)
    fbox('girderweb', (X1 - X0, 0.04, BEAM_Z - GIRD_Z - 0.06), (0, cy, (GIRD_Z + BEAM_Z) / 2), M_COL, bev=0.004)
KB = int(X1 / BAY)
KW, KE = math.ceil(WEST / BAY), math.floor(EAST / BAY)     # the beams and arches stop at the end walls
for k in range(KW, KE + 1):
    bx = k * BAY
    fbox('beam', (0.18, WALL_Y - FAR_Y, 0.03), (bx, (WALL_Y + FAR_Y) / 2, BEAM_Z + 0.015), M_COL, bev=0.004)
    fbox('beamweb', (0.014, WALL_Y - FAR_Y, 0.30), (bx, (WALL_Y + FAR_Y) / 2, BEAM_Z + 0.165), M_COL, bev=0.004)
vs, fs = [], []
NA = 10
for k in range(KW - 1, KE + 1):
    xa, xb = max(WEST, k * BAY + 0.09), min(EAST, (k + 1) * BAY - 0.09)
    o_ = len(vs)
    for i in range(NA + 1):
        u = i / NA
        zz = BEAM_Z + 0.04 + (CEIL_Z - BEAM_Z - 0.04) * math.sin(math.pi * u)
        vs += [(xa + (xb - xa) * u, FAR_Y, zz), (xa + (xb - xa) * u, WALL_Y, zz)]
    for i in range(NA):
        q = o_ + 2 * i
        fs.append((q, q + 1, q + 3, q + 2))
mesh('arches', vs, fs, M_CEIL, smooth=True)

# the lamps: battens under the arches in two rows over the platform and two dimmer over the tracks
LAMP_ROWS = [(0.85, 1), (3.30, 1), (-2.45, 2), (-4.75, 2)]
TUBE = rbox('tubeme', (0.86, 0.026, 0.026), 0.0129, 4)
DEAD = {(0.85, -4), (3.30, 9), (0.85, 14)}     # these tubes are dead; one is dim and green; one flickers all night
DIMB = {(3.30, 3), (-2.45, 6)}
FLICK = (3.30, -3)
TUBES = []
for ly, every in LAMP_ROWS:
    for k in range(int(LX0 / BAY), int(LX1 / BAY)):
        if k % every:
            continue
        lx = (k + 0.5) * BAY
        z_ = 3.32
        root = prop('mounted_fluorescent_lights', (lx, ly, z_ + 0.035), 0, 1.0, parts=[3])
        for s in (-1, 1):
            rod('hanger', [(lx + s * 0.38, ly, z_ + 0.03), (lx + s * 0.38, ly, BEAM_Z + 0.2)], 0.004, M_PIPE, 6)
        tm = M_TUBE_DIM if (ly, k) in DIMB else (M_TUBE_FL if (ly, k) == FLICK else M_TUBE)
        if (ly, k) not in DEAD:
            put('tube', TUBE, (lx, ly, z_ - 0.012), m=tm)
            TUBES.append((lx, ly))
        else:
            put('tube', TUBE, (lx, ly, z_ - 0.012), m=simple('deadtube', (0.34, 0.35, 0.33), 0.25))   # grey glass, black ends
print('NOTE tubes', len(TUBES), flush=True)
# signals far down the tunnels
for sx, col_ in ((54.0, (1.0, 0.05, 0.02)), (55.0, (0.1, 1.0, 0.3)), (-56.0, (1.0, 0.25, 0.02))):
    m_, _ = lampm('signal', 6500, 40.0, col_)
    put('signal', rbox('sig', (0.02, 0.09, 0.09), 0.044, 4), (sx, -3.3, 1.4), m=m_)

# the hanging sign over the platform, both faces, and the station's furniture
SGX, SGY, SGZ, SGL, SGH = -2 * BAY, 1.0, 2.62, 1.5, 0.30
fbox('sign', (0.05, SGL, SGH), (SGX, SGY, SGZ), M_BLACK, bev=0.004)
for s in (-1, 1):
    rod('signrod', [(SGX, SGY + s * (SGL / 2 - 0.2), SGZ + SGH / 2), (SGX, SGY + s * (SGL / 2 - 0.2), BEAM_Z)], 0.006, M_PIPE, 6)
tm_ = text_mesh('TOLLIVER ST', 1.0, 0.0, 1.05)
co = np.array([v.co for v in tm_.vertices])
k_ = min(0.16 / (co[:, 1].max() - co[:, 1].min()), (SGL - 0.2) / (co[:, 0].max() - co[:, 0].min()))
for s in (-1, 1):
    me_ = tm_.copy()
    for v in me_.vertices:
        tx_, ty_ = v.co.x * k_, v.co.y * k_
        v.co = Vector((SGX + s * 0.0262, SGY + s * tx_, SGZ + ty_))
    put('signtext', me_, m=M_WHITE)
BENCH_X = -5.6
for k in range(4):
    fbox('slat', (2.4, 0.09, 0.03), (BENCH_X, 4.0 - k * 0.1, 0.46), M_BENCH, bev=0.006)
for k in range(3):
    fbox('back', (2.4, 0.03, 0.09), (BENCH_X, 4.32, 0.62 + k * 0.12), M_BENCH, bev=0.006)
for s in (-1, 0, 1):
    box('leg', (0.05, 0.42, 0.44), (BENCH_X + s * 1.05, 4.06, 0.22), M_COL, r=0.006)
BIN = (-9.3, 3.95)
prop('metal_trash_can', (BIN[0], BIN[1], 0.0), 12, parts=[4, 5, 6, 7])
prop('trashbag', (BIN[0] + 0.62, BIN[1] + 0.12, 0.0), 40, 0.95)
prop('cardboard_box_01', (BIN[0] - 0.75, BIN[1] + 0.1, 0.0), -20, 1.1)
prop('power_box_01', (-7.2, WALL_Y - 0.05, 1.45), 0, parts=[0])
BUNM = SRC['hamburger_buns__1']


# ------------------------------------------------------------------ the car (frame 2 only): car 5207 at the platform,
# its door at x = 0 open, seen from inside. The floor at the platform's height, the platform side of it at y = -0.1.
def build_car():
    """The rear car's inside, its middle at x = 0 and the train's middle; film.py parents it all to the train."""
    CY, HW = TRACK_Y, 1.36
    WP, WF = CY + HW, CY - HW                # inner faces of the platform-side and far-side walls
    XA, XB = -9.0, 9.0
    DOORS = (-4.6, 0.0, 4.6)
    DW, DH = 1.27, 1.93
    M_CF, g = mat('carfloor')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    vo = g.n('ShaderNodeTexVoronoi', Vector=tc, Scale=260.0, Randomness=1.0)
    fl = g.n('ShaderNodeSeparateColor', _0=vo.outputs['Color'])
    c = g.mixc(g.math('GREATER_THAN', fl.outputs[0], 0.8), (0.21, 0.20, 0.19, 1), (0.42, 0.40, 0.37, 1))
    c = g.mixc(g.math('LESS_THAN', fl.outputs[1], 0.12), c, (0.06, 0.06, 0.06, 1))
    sc_ = g.sstep(g.noise(tc, 2.0, 4.0, 0.6), 0.5, 0.8)
    c = g.mixc(g.math('MULTIPLY', sc_, 0.4), c, g.mixc(1.0, c, (0.6, 0.57, 0.53, 1), 'MULTIPLY'))
    nm = g.n('ShaderNodeNormalMap', Strength=0.4, Color=teximg(g, 'rubber_tiles_nor', tc_map(g, tc, 0.5))).outputs[0]
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=g.math('ADD', 0.5, g.math('MULTIPLY', sc_, -0.15)), Normal=nm).outputs[0])
    M_SS = brushed('stainless')
    M_PANEL = simple('panel', (0.60, 0.60, 0.58), 0.32)
    M_SEAT = simple('seat', (0.11, 0.20, 0.31), 0.28, 0.0, 0.4)
    M_RUB = simple('carrubber', (0.015, 0.015, 0.015), 0.6)
    M_WIN = glassm('carglass', (0.9, 0.93, 0.92), 0.02)
    M_LED, _ = lampm('led', 4300, LK['car_led'])
    M_LED.cycles.emission_sampling = 'FRONT_BACK'
    M_ALU = simple('alu', (0.62, 0.62, 0.6), 0.32, 1.0)
    M_DARK = simple('stripdark', (0.02, 0.02, 0.022), 0.4)
    M_CARD = [simple('card%d' % i, c_, 0.6) for i, c_ in enumerate(((0.62, 0.58, 0.45), (0.35, 0.45, 0.55), (0.6, 0.5, 0.2), (0.55, 0.55, 0.52)))]
    M_INKC = simple('cardink', (0.05, 0.05, 0.06), 0.6)
    fbox('carfloor', (XB - XA, 2 * HW + 0.1, 0.06), (0, CY, -0.03), M_CF)
    # the side walls: stainless below, windows, panels above; door openings in both, the platform side's door at 0 open
    for wy, s in ((WP, 1), (WF, -1)):
        cuts = [(d - DW / 2, d + DW / 2) for d in DOORS]
        spans, a = [], XA
        for c0, c1 in cuts:
            spans.append((a, c0))
            a = c1
        spans.append((a, XB))
        for a, b in spans:
            L, xm = b - a, (a + b) / 2
            fbox('lowwall', (L, 0.06, 0.92), (xm, wy + s * 0.03, 0.46), M_SS)
            fbox('upwall', (L, 0.06, 0.32), (xm, wy + s * 0.03, 1.86), M_PANEL)
            fbox('window', (L, 0.01, 0.80), (xm, wy + s * 0.05, 1.32), M_WIN)
            n = max(1, int(round(L / 1.3)))
            for q in range(n + 1):
                fbox('mullion', (0.07, 0.07, 0.80), (a + q * L / n, wy + s * 0.03, 1.32), M_PANEL)
            # benches between the doors
            if L > 1.2:
                ns = int((L - 0.5) / 0.46)
                for q in range(ns):
                    sx = xm + (q - (ns - 1) / 2) * 0.46
                    box('seat', (0.44, 0.44, 0.05), (sx, wy - s * 0.24, 0.45), M_SEAT, r=0.02, sub=8)
                    box('seatback', (0.44, 0.05, 0.42), (sx, wy - s * 0.035, 0.70), M_SEAT, r=0.02, sub=8, rot=(D(-8 * s), 0, 0))
                fbox('seatbase', (ns * 0.46, 0.36, 0.38), (xm, wy - s * 0.2, 0.2), M_SS)
                rod('grab', [(a + 0.25, wy - s * 0.42, 1.88), (b - 0.25, wy - s * 0.42, 1.88)], 0.016, M_SS, 12)
        for d in DOORS:
            fbox('header', (DW + 0.1, 0.07, 2.12 - DH), (d, wy + s * 0.03, (DH + 2.12) / 2), M_PANEL)
            fbox('mapstrip', (0.9, 0.012, 0.09), (d, wy - s * 0.006, DH + 0.08), M_DARK)
            m_, _ = lampm('mapline', 5000, 1.5, (1.0, 0.6, 0.15))
            fbox('mapline', (0.8, 0.014, 0.008), (d, wy - s * 0.007, DH + 0.08), m_)
            for e in (-1, 1):
                fbox('jamb', (0.05, 0.08, DH), (d + e * (DW / 2 + 0.025), wy + s * 0.04, DH / 2), M_SS)
                rod('pole', [(d + e * 0.78, wy - s * 0.32, 0.0), (d + e * 0.78, wy - s * 0.32, 2.12)], 0.019, M_SS, 14)
                if s > 0:                    # the platform side: the train's own leaves slide here (train.py)
                    pass
                else:                        # a shut door: two leaves, windows, the rubber meeting in the middle
                    fbox('leaf', (DW / 2 - 0.01, 0.04, DH - 0.02), (d + e * DW / 4, wy + s * 0.05, DH / 2), M_SS)
                    fbox('leafwin', (DW / 2 - 0.2, 0.01, 0.6), (d + e * DW / 4, wy + s * 0.025, 1.35), M_WIN)
                    box('leafrub', (0.03, 0.05, DH - 0.04), (d + e * 0.012, wy + s * 0.05, DH / 2), M_RUB, r=0.012)
            fbox('threshold', (DW, 0.10, 0.012), (d, wy + s * 0.06, 0.006), M_ALU)
            rod('pole', [(d, CY, 0.0), (d, CY, 2.12)], 0.019, M_SS, 14)
    # the ceiling: the flat middle, the coves with their notice frames, the light strips between
    fbox('ceil', (XB - XA, 1.5, 0.03), (0, CY, 2.16), M_PANEL)
    rr_ = random.Random(3)
    for s in (-1, 1):
        cy_ = CY + s * 1.08
        tilt = D(-s * 22)
        fbox('cove', (XB - XA, 0.62, 0.03), (0, cy_, 2.06), M_PANEL, rot=(tilt, 0, 0))
        fbox('ledstrip', (XB - XA - 0.4, 0.05, 0.012), (0, CY + s * 0.76, 2.135), M_LED)
        x_ = XA + 0.7
        while x_ < XB - 0.7:
            if min(abs(x_ - d) for d in DOORS) > 0.75:
                rt = bpy.data.objects.new('cardroot', None)
                sc.collection.objects.link(rt)
                rt.location, rt.rotation_euler = (x_, cy_, 2.06), (tilt, 0, 0)
                fbox('frame', (0.66, 0.29, 0.012), (0, 0, -0.02), M_ALU, rt)
                fbox('card', (0.62, 0.25, 0.006), (0, 0, -0.027), rr_.choice(M_CARD), rt)
                for q in range(3):
                    fbox('cardline', (rr_.uniform(0.2, 0.5), 0.04 if q == 0 else 0.022, 0.004), (-0.05, 0.07 - q * 0.06, -0.031), M_INKC, rt)
            x_ += 0.72
    for xe in (XA, XB):
        fbox('endwall', (0.06, 2 * HW, 2.2), (xe, CY, 1.1), M_PANEL)
        e_ = 1 if xe > 0 else -1          # the end door: stainless, a dark window onto the gangway, a frame and a handle
        fbox('enddoor', (0.03, 0.72, 1.95), (xe - e_ * 0.045, CY, 0.975), M_SS, bev=0.003)
        fbox('endwinback', (0.002, 0.44, 0.66), (xe - e_ * 0.0605, CY, 1.40), M_DARK)
        fbox('endwin', (0.006, 0.44, 0.66), (xe - e_ * 0.064, CY, 1.40), M_WIN)
        for q in (-1, 1):
            fbox('endjamb', (0.05, 0.05, 2.0), (xe - e_ * 0.05, CY + q * 0.385, 1.0), M_SS, bev=0.004)
            fbox('endwinframe', (0.012, 0.47, 0.02), (xe - e_ * 0.066, CY, 1.40 + q * 0.335), M_ALU)
            fbox('endwinframe', (0.012, 0.02, 0.69), (xe - e_ * 0.066, CY + q * 0.225, 1.40), M_ALU)
        fbox('endhead', (0.05, 0.82, 0.05), (xe - e_ * 0.05, CY, 2.0), M_SS, bev=0.004)
        rod('endhandle', [(xe - e_ * 0.075, CY + 0.25, 0.95), (xe - e_ * 0.075, CY + 0.25, 1.15)], 0.012, M_SS, 10)


exec(open(P('dress.py')).read())
CAR_SHOTS = range(16, 23)
if 11 <= SHOT <= 23:
    exec(open(P('train.py')).read())
CAR_SHOTS = range(16, 23)
if SHOT in CAR_SHOTS:          # the rear car's inside, carried by the train
    before_ = set(bpy.data.objects)
    build_car()
    CARIN = bpy.data.objects.new('carinside', None)
    sc.collection.objects.link(CARIN)
    for o_ in set(bpy.data.objects) - before_:
        if o_.parent is None and o_ is not CARIN:
            o_.parent = CARIN
    CARIN.parent = TRAIN
    CARIN.location = (0.0, -TRACK_Y, 0.0)

# the dusty air of the station
HZ = None
if LK['haze'] > 0:
    HZ = box('haze', (EAST - WEST - 0.1, WALL_Y - FAR_Y - 0.03, CEIL_Z - BED_Z - 0.03), ((EAST + WEST) / 2, (WALL_Y + FAR_Y) / 2, (CEIL_Z + BED_Z) / 2), hazem(LK['haze']), r=0.01, sub=1)

w_ = bpy.data.worlds.new('dark')
sc.world = w_
w_.use_nodes = True
wg = Gr(w_.node_tree)
wg.n('ShaderNodeOutputWorld', Surface=wg.n('ShaderNodeBackground', Color=(0.0, 0.0, 0.0, 1), Strength=0.0).outputs[0])

# ------------------------------------------------------------------ the rats, the porter, the train, and each shot
exec(open(P('mouse.py')).read())
exec(open(P('cast.py')).read())
exec(open(P('shots.py')).read())      # sets cam_for(f) and moves what moves in this shot
CAM = camera(cam_for)
CAM.data.clip_end = 300
straight()
render_setup(LK['expo'], globals().get('on_frame'), 0.4, 10)
sc.render.use_motion_blur = bool(LK['blur'])
sc.cycles.filter_width = LK['filter']
sc.cycles.adaptive_threshold = LK.get('adaptive', 0.008)
