# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "The Chain Reaction": one script, eighteen shots, 642 frames at 24 a second. Runs on kit.blend with bake.npz and
# bake.json beside it (op blender.render). The shot is read from the call's first frame. Units are metres.
import bpy, bmesh, os, sys, json, math, random, time, glob, shutil, subprocess
import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion, noise

T0 = time.time()
pat = json.loads(sys.argv[sys.argv.index('--patch') + 1]) if '--patch' in sys.argv else {}
F0 = pat.get('frame_start', 1)
F1 = pat.get('frame_end', F0)


def P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
SHOT = [n for n, (a, b) in SHOTS.items() if a <= F0 <= b][0]
A, B = SHOTS[SHOT]
MORN = SHOT >= 17


def sm(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def mix(a, b, u):
    return a + (b - a) * u


def D(d):
    return math.radians(d)


def key(pts, f):
    """Smooth keys: [(frame, value), ...]; a value may be a tuple."""
    if f <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if f <= b:
            u = sm(a, b, f)
            return tuple(mix(x, y, u) for x, y in zip(va, vb)) if isinstance(va, tuple) else mix(va, vb, u)
    return pts[-1][1]


sc = bpy.context.scene
R = random.Random(7)

# ------------------------------------------------------------------ the physics
BK = json.load(open(P('bake.json')))
Z = np.load(P('bake.npz'))
BP, BQ = Z['P'].astype(float), Z['Q'].astype(float)
PR, NM = BK['params'], BK['names']
IX = {n: i for i, n in enumerate(NM)}
NST = len(BP)
FALL, SPRUNG, SNAP = BK['fall'], BK['snap'] is not None, BK['snap'] or 1665
# a wave that does not come this way (the one edit) leaves the cut on the times it would have passed
PLAN = np.interp(range(85), [0, 10, 20, 28, 30, 40, 50, 61, 70, 84], [624, 706, 769, 816, 828, 889, 951, 1018, 1077, 1161])
for i in range(85):
    FALL['a%03d' % i] = int(PLAN[i]) if FALL['a%03d' % i] is None else FALL['a%03d' % i]
K0 = next(
    (
        k
        for k in range(PR['nudge']['f0'], SNAP)
        if 2 * math.degrees(math.asin(min(1, math.hypot(BQ[k, IX['end'], 1], BQ[k, IX['end'], 2])))) > 11
    ),
    SNAP - 60,
)
# where on the bake's clock a shot starts, and how many of its steps a film frame takes (10 is real time)
CLOCK = {
    1: (0, 0),
    2: (0, 0),
    3: (0, 0),
    4: (0, 0),
    5: (0, 10),
    6: (480, 7.0),
    7: (FALL['a000'] + 6, 5.6),
    8: (FALL['a028'], 8),
    9: (FALL['a030'] - 4, 6.4),
    10: (FALL['a061'], (FALL['a084'] + 12 - FALL['a061']) / 23.0),
    11: (FALL['a084'] + 12, 3.2),
    12: (PR['nudge']['f0'] - 100, 0),
    13: (K0 - 8, (SNAP - 2 - K0 + 8) / 23.0),
    14: (SNAP - 3, 2.0),
    15: (SNAP + 20, 3),
    16: (SNAP + 62, 9.0),
    17: (NST - 2, 0),
    18: (NST - 2, 0),
}
CLOCK[12] = (PR['nudge']['f0'] - 110, (K0 - 8 - PR['nudge']['f0'] + 110) / 36.0)


def simt(f):
    s, v = CLOCK[SHOT]
    return min(NST - 1.001, max(0.0, s + (f - A) * v))


def pose(i, t):
    k = int(t)
    u = t - k
    p = BP[k, i] * (1 - u) + BP[k + 1, i] * u
    q = BQ[k, i] * (1 - u) + BQ[k + 1, i] * u
    return p, q / np.linalg.norm(q)


# ------------------------------------------------------------------ node helper
class Gr:
    def __init__(s, tree):
        s.t = tree
        s.t.nodes.clear()

    def n(s, typ, props=None, **ins):
        nd = s.t.nodes.new(typ)
        for k, v in (props or {}).items():
            setattr(nd, k, v)
        for k, v in ins.items():
            sk = nd.inputs[int(k[1:]) if k[0] == '_' else k.replace('_', ' ')]
            if hasattr(v, 'is_output'):
                s.t.links.new(v, sk)
            else:
                sk.default_value = v
        return nd

    def math(s, op, a, b=0.0, c=0.0, clamp=False):
        return s.n('ShaderNodeMath', {'operation': op, 'use_clamp': clamp}, _0=a, _1=b, _2=c).outputs[0]

    def ramp(s, f, pts):
        r = s.n('ShaderNodeValToRGB', _0=f)
        e = r.color_ramp.elements
        while len(e) < len(pts):
            e.new(0.5)
        for i, (p, c) in enumerate(pts):
            e[i].position = p
            e[i].color = tuple(c) + (1,)
        return r.outputs[0]

    def mixc(s, f, a, b, mode='MIX'):
        return s.n('ShaderNodeMixRGB', {'blend_type': mode}, _0=f, _1=a, _2=b).outputs[0]

    def noise(s, vec, scale, detail=3.0, rough=0.5):
        return s.n('ShaderNodeTexNoise', Vector=vec, Scale=scale, Detail=detail, Roughness=rough).outputs[0]

    def bump(s, h, dist, st=1.0, nm=None):
        b = s.n('ShaderNodeBump', Strength=st, Distance=dist, Height=h)
        if nm:
            s.t.links.new(nm, b.inputs['Normal'])
        return b.outputs[0]

    def sstep(s, x, a, b):
        return s.n('ShaderNodeMapRange', {'interpolation_type': 'SMOOTHSTEP'}, _0=x, _1=a, _2=b, _3=0.0, _4=1.0).outputs[0]

    def out(s, sh):
        s.n('ShaderNodeOutputMaterial', Surface=sh)


def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, Gr(m.node_tree)


def img(n):
    return bpy.data.images['tex_' + n]


def put(name, me, loc=(0, 0, 0), rot=(0, 0, 0), m=None, scale=None, parent=None):
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if scale:
        o.scale = scale if isinstance(scale, tuple) else (scale,) * 3
    if m:
        me.materials.clear()
        me.materials.append(m)
    if parent:
        o.parent = parent
    return o


SRC = {o.name: o.data.copy() for o in bpy.data.objects if o.type == 'MESH'}
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)


def prop(name, loc, yaw=0.0, scale=1.0, parts=None, tilt=(0, 0)):
    root = bpy.data.objects.new('p_' + name, None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (D(tilt[0]), D(tilt[1]), D(yaw))
    root.scale = (scale,) * 3
    for n, me in SRC.items():
        if n.rsplit('__', 1)[0] == name and (parts is None or int(n.rsplit('__', 1)[1]) in parts):
            put(n, me, parent=root)
    return root


def rbox(name, dim, r, sub=14, amps=(), freqs=(30, 110), seed=0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=sub, use_grid_fill=True)
    h = Vector(dim) / 2
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        # crowd the rows into the rounded edge, so a small radius is round
        q = Vector(
            [
                math.copysign(h[i] - (h[i] - 0) * (1 - abs(v.co[i])) ** 1.7 if False else abs(v.co[i]) ** 0.55 * h[i], v.co[i])
                for i in range(3)
            ]
        )
        c = Vector([max(-h[i] + r, min(h[i] - r, q[i])) for i in range(3)])
        d = q - c
        if d.length > 1e-9:
            q = c + d.normalized() * r
        for a, f in zip(amps, freqs):
            q += q.normalized() * a * noise.noise(q * f + off)
        v.co = q
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


# ------------------------------------------------------------------ the kitchen
def wood(name, tex, sc_, val, sat, rough, stretch=(1, 1, 1), glaze=0.0):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord')
    mp = g.n('ShaderNodeMapping', Vector=tc.outputs['Object'], Scale=tuple(s / sc_ for s in stretch)).outputs[0]

    def t(k, nc):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': 0.2}, _0=mp).outputs[0]

    c = g.n('ShaderNodeHueSaturation', Color=t('_diff', 0), Saturation=sat, Value=val).outputs[0]
    big = g.noise(tc.outputs['Object'], 5.0, 4.0)
    c = g.mixc(0.35, c, g.ramp(big, [(0.35, (0.72, 0.70, 0.66)), (0.65, (1.08, 1.05, 1.0))]), 'MULTIPLY')
    rs = g.n('ShaderNodeSeparateColor', _0=t('_rough', 1)).outputs[0]
    ro = g.math('ADD', g.math('MULTIPLY', rs, 0.45), rough - 0.2)
    smear = g.noise(tc.outputs['Object'], 18.0, 3.0)
    ro = g.math('ADD', ro, g.math('MULTIPLY', g.math('SUBTRACT', smear, 0.5), 0.25))
    nm = g.n('ShaderNodeNormalMap', Strength=0.6, Color=t('_nor', 1)).outputs[0]
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm, Coat_Weight=glaze, Coat_Roughness=0.25)
    g.out(b.outputs[0])
    return m


M_TOP = wood('top', 'wood_table_worn', 0.85, 1.25, 0.9, 0.52, glaze=0.15)
M_SHELF = wood('shelf', 'kitchen_wood', 0.6, 1.0, 0.9, 0.5)


def tilem(i):
    m, g = mat('tile%d' % i)
    tc = g.n('ShaderNodeTexCoord')
    oi = g.n('ShaderNodeObjectInfo').outputs['Random']
    c = g.ramp(
        oi,
        [
            (0.0, (0.60, 0.60, 0.54)),
            (0.25, (0.74, 0.71, 0.62)),
            (0.5, (0.66, 0.66, 0.60)),
            (0.75, (0.80, 0.77, 0.68)),
            (1.0, (0.70, 0.67, 0.57)),
        ],
    )
    off = g.n(
        'ShaderNodeVectorMath',
        {'operation': 'ADD'},
        _0=tc.outputs['Object'],
        _1=g.n('ShaderNodeCombineXYZ', X=g.math('MULTIPLY', oi, 37.0), Y=g.math('MULTIPLY', oi, 11.0)).outputs[0],
    ).outputs[0]
    c = g.mixc(0.5, c, g.ramp(g.noise(off, 22.0, 5.0, 0.6), [(0.3, (0.80, 0.79, 0.74)), (0.7, (1.08, 1.07, 1.05))]), 'MULTIPLY')
    cr = g.n('ShaderNodeTexVoronoi', {'feature': 'DISTANCE_TO_EDGE'}, Vector=off, Scale=70.0).outputs[0]
    c = g.mixc(0.16, c, g.ramp(cr, [(0.0, (0.35, 0.33, 0.28)), (0.03, (1, 1, 1))]), 'MULTIPLY')
    h = g.math('ADD', g.noise(off, 9.0, 2.0), g.math('MULTIPLY', g.noise(off, 60.0, 3.0), 0.12))
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.11, Coat_Weight=0.6, Coat_Roughness=0.04, Normal=g.bump(h, 0.004, 0.55))
    g.out(b.outputs[0])
    return m


M_GROUT, g = mat('grout')
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=(0.42, 0.40, 0.35, 1),
        Roughness=0.95,
        Normal=g.bump(g.noise(g.n('ShaderNodeTexCoord').outputs['Object'], 600.0), 0.001),
    ).outputs[0]
)
ME_T = [rbox('tile%d' % k, (0.1, 0.009, 0.1), 0.0022, 12, (0.0005,), (40,), k) for k in range(4)]
MT = tilem(0)
for me in ME_T:
    me.materials.append(MT)
YW = 0.36
for ix in range(-16, 18):
    for iz in range(0, 9):
        if abs(ix * 0.1035) > 1.8:
            continue
        put(
            'tile',
            R.choice(ME_T),
            (ix * 0.1035 + R.uniform(-0.0008, 0.0008), YW + 0.002 + R.uniform(-0.0006, 0.0006), 0.055 + iz * 0.1035),
            (D(R.uniform(-1.1, 1.1)), D(R.choice((0, 90, 180, 270)) + R.uniform(-0.4, 0.4)), D(R.uniform(-1.1, 1.1))),
        )


def quad(name, co, m):
    me = bpy.data.meshes.new(name)
    me.from_pydata(co, [], [(0, 1, 2, 3)])
    me.materials.append(m)
    return put(name, me)


quad('grout', [(-3, YW + 0.004, -0.1), (3, YW + 0.004, -0.1), (3, YW + 0.004, 1.05), (-3, YW + 0.004, 1.05)], M_GROUT)
M_PL, g = mat('plaster')
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=(0.66, 0.62, 0.55, 1),
        Roughness=0.9,
        Normal=g.bump(g.noise(g.n('ShaderNodeTexCoord').outputs['Object'], 40.0, 6.0), 0.002),
    ).outputs[0]
)
quad('plaster', [(-4, YW - 0.004, 1.0), (4, YW - 0.004, 1.0), (4, YW - 0.004, 3.0), (-4, YW - 0.004, 3.0)], M_PL)
M_RM, g = mat('room')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.52, 0.47, 0.40, 1) if MORN else (0.15, 0.105, 0.075, 1), Roughness=0.9).outputs[0])
for s_, x_ in ((-1, -2.6), (1, 2.6)):
    quad('side', [(x_, YW, -1), (x_, -4, -1), (x_, -4, 3), (x_, YW, 3)], M_RM)
quad('back', [(-2.6, -4, -1), (2.6, -4, -1), (2.6, -4, 3), (-2.6, -4, 3)], M_RM)
quad('ceil', [(-2.6, -4, 2.6), (2.6, -4, 2.6), (2.6, YW, 2.6), (-2.6, YW, 2.6)], M_PL)
M_DK, g = mat('floor')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.16, 0.10, 0.07, 1), Roughness=0.5).outputs[0])
quad('floor', [(-2.6, -4, -0.9), (2.6, -4, -0.9), (2.6, YW, -0.9), (-2.6, YW, -0.9)], M_DK)
if not MORN:  # the far side of the room in the evening: small warm lamps, which the lens turns into discs
    M_LP, g = mat('lamps')
    oi = g.n('ShaderNodeObjectInfo').outputs['Random']
    g.out(
        g.n(
            'ShaderNodeEmission',
            Color=g.ramp(oi, [(0.0, (1.0, 0.42, 0.12)), (0.5, (1.0, 0.62, 0.26)), (1.0, (1.0, 0.78, 0.48))]),
            Strength=g.math('ADD', 1.6, g.math('MULTIPLY', oi, 3.4)),
        ).outputs[0]
    )
    ml = bpy.data.meshes.new('lamp')
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1)
    bm.to_mesh(ml)
    bm.free()
    ml.materials.append(M_LP)
    RL = random.Random(11)
    for k in range(62):
        if k < 20:
            p = (2.45, RL.uniform(-1.5, 0.28), RL.uniform(-0.05, 0.75))
        elif k < 42:
            p = (RL.uniform(-2.2, 2.4), -3.7, RL.uniform(-0.1, 1.3))
        else:
            p = (-2.45, RL.uniform(-1.3, 0.28), RL.uniform(-0.05, 0.75))
        o = put('lamp', ml, p, scale=RL.uniform(0.010, 0.024))
        o.visible_shadow = False
        o.visible_diffuse = False
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(3.2, 0.86, 0.045), verts=bm.verts)
bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.006, segments=5, affect='EDGES')
me = bpy.data.meshes.new('top')
bm.to_mesh(me)
bm.free()
me.shade_smooth()
put('top', me, (0, -0.07, -0.0225), m=M_TOP)
for m_ in bpy.data.materials:
    if 'glass' in m_.name.lower() and 'wine' not in m_.name.lower():
        m_.use_nodes = True
        g = Gr(m_.node_tree)
        fr = g.n('ShaderNodeFresnel', IOR=1.45).outputs[0]
        ms = g.n(
            'ShaderNodeMixShader',
            _0=g.math('MULTIPLY', fr, 0.8),
            _1=g.n('ShaderNodeBsdfTransparent', Color=(0.96, 0.98, 0.97, 1)).outputs[0],
            _2=g.n('ShaderNodeBsdfGlossy', Roughness=0.03).outputs[0],
        )
        g.out(ms.outputs[0])
print('MATERIALS', sorted(m_.name for m_ in bpy.data.materials), flush=True)
# what stands about
prop('CheeseBox_01', (-0.905, 0.15, 0), 90)
prop('wine_bottles_01', (0.80, 0.28, 0), 0, 1.0, (0,))
prop('brass_pot_01', (0.64, 0.19, 0), 20, 0.62)
prop('pot_enamel_01', (1.02, 0.17, 0), 25)
prop('ceramic_vase_01', (0.25, 0.30, 0), 0, 0.55)
prop('alarm_clock_01', (PR['clock']['pos'][0], PR['clock']['pos'][1], 0.0012), PR['clock']['yaw'])
prop('food_apple_01', (0.375, 0.30, 0), 40, 0.80)
prop('russian_food_cans_01', (-0.60, 0.30, 0), 160, 1.15)
prop('vintage_oil_lamp', (-1.14, 0.24, 0), 0, 0.8)
prop('wicker_basket_01', (-1.42, 0.10, 0), 70)
prop('lemon', (-0.70, 0.315, 0.034), 30, 1.0, None, (90, 0))
prop('jug_01', (-1.02, 0.30, 0), 190, 0.8)
root = bpy.data.objects.new('board', None)
sc.collection.objects.link(root)
yaw, tilt = D(PR['board_yaw_deg']), math.asin(PR['board']['lift'] / PR['board']['length'])
BL, BT = PR['board']['length'], PR['board']['thick']


def board_pt(s, up=0.0, side=0.0):
    c = math.cos(tilt)
    d = s * c + up * math.sin(tilt)
    bx, by = PR['board']['head']
    return Vector(
        (
            bx + math.cos(yaw) * d - math.sin(yaw) * side,
            by + math.sin(yaw) * d + math.cos(yaw) * side,
            PR['board']['lift'] + BT - s * math.sin(tilt) + up * c,
        )
    )


me = SRC['wooden_cutting_board__0']
co = np.array([v.co for v in me.vertices])
lo, hi = co.min(0), co.max(0)
me.transform(
    Matrix.Diagonal((BL / (hi[0] - lo[0]), PR['board']['width'] / (hi[1] - lo[1]), 1, 1))
    @ Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, 0))
)
co = np.array([v.co for v in me.vertices])
ztop = np.percentile(co[:, 2], 90)
me.transform(Matrix.Translation((0, 0, -ztop)) @ Matrix.Diagonal((1, 1, BT / 0.022, 1)))
put('board', me, board_pt(BL / 2), (0, tilt, yaw))

# ------------------------------------------------------------------ dominoes, lime, cheese, trap
SZ = PR['domino']['size']


def dominom():
    m, g = mat('domino')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    oi = g.n('ShaderNodeObjectInfo').outputs['Random']
    x = g.n('ShaderNodeSeparateXYZ', _0=tc).outputs[0]
    off = g.n(
        'ShaderNodeVectorMath',
        {'operation': 'ADD'},
        _0=tc,
        _1=g.n('ShaderNodeCombineXYZ', X=g.math('MULTIPLY', oi, 9.0), Z=g.math('MULTIPLY', oi, 5.0)).outputs[0],
    ).outputs[0]
    iv = g.mixc(oi, (0.86, 0.78, 0.62, 1), (0.78, 0.68, 0.50, 1))
    iv = g.mixc(0.55, iv, g.ramp(g.noise(off, 60.0, 5.0, 0.65), [(0.32, (0.72, 0.62, 0.48)), (0.62, (1.03, 1.02, 1.0))]), 'MULTIPLY')
    bk = g.mixc(0.5, (0.018, 0.015, 0.014, 1), g.ramp(g.noise(off, 130.0, 4.0), [(0.4, (0.01, 0.009, 0.009)), (0.75, (0.06, 0.05, 0.045))]))
    f = g.sstep(x, 0.0006, 0.0008)
    c = g.mixc(f, iv, bk)
    at = g.n('ShaderNodeAttribute', {'attribute_name': 'pip'}).outputs['Fac']
    c = g.mixc(at, c, (0.012, 0.010, 0.010, 1))
    sc_ = g.noise(g.n('ShaderNodeMapping', Vector=off, Scale=(1, 6, 1)).outputs[0], 300.0, 2.0)
    ro = g.math('ADD', 0.22, g.math('MULTIPLY', sc_, 0.22))
    b = g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=c,
        Roughness=ro,
        Subsurface_Weight=0.0,
        Coat_Weight=0.15,
        Coat_Roughness=0.15,
        Normal=g.bump(g.noise(off, 420.0, 3.0), 0.0002, 0.5),
    )
    g.out(b.outputs[0])
    return m


M_DOM = dominom()
PIP = {
    1: [(0, 0)],
    2: [(-1, 1), (1, -1)],
    3: [(-1, 1), (0, 0), (1, -1)],
    4: [(-1, 1), (1, 1), (-1, -1), (1, -1)],
    5: [(-1, 1), (1, 1), (0, 0), (-1, -1), (1, -1)],
    6: [(-1, 1), (1, 1), (-1, 0), (1, 0), (-1, -1), (1, -1)],
}


def domino(a, b, k):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=SZ, verts=bm.verts)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.0009, segments=4, affect='EDGES')
    me = bpy.data.meshes.new('dom%d' % k)
    bm.to_mesh(me)
    bm.free()
    vs = [tuple(v.co) for v in me.vertices]
    fs = [tuple(p.vertices) for p in me.polygons]
    n0 = len(vs)
    pip = [0.0] * n0

    def disc(y, z, r, d=0.00025):
        b0 = len(vs)
        xx = -SZ[0] / 2
        for rr, dx in ((r * 1.04, -0.00002), (r * 0.9, -0.00005)):
            for j in range(18):
                an = j * math.tau / 18
                vs.append((xx + dx, y + math.cos(an) * rr, z + math.sin(an) * rr))
                pip.append(1.0)
        vs.append((xx - 0.00005, y, z))
        pip.append(1.0)
        for j in range(18):
            q = (j + 1) % 18
            fs.append((b0 + j, b0 + 18 + j, b0 + 18 + q, b0 + q))
            fs.append((b0 + 18 + j, b0 + 36, b0 + 18 + q))

    def bar():
        b0 = len(vs)
        xx = -SZ[0] / 2 - 0.00003
        for y, z in ((-0.0098, -0.0004), (0.0098, -0.0004), (0.0098, 0.0004), (-0.0098, 0.0004)):
            vs.append((xx, y, z))
            pip.append(1.0)
        fs.append((b0, b0 + 3, b0 + 2, b0 + 1))

    bar()
    for n, zc in ((a, 0.0118), (b, -0.0118)):
        for u, v in PIP.get(n, []):
            disc(u * 0.0058, zc + v * 0.0064, 0.0017)
    me2 = bpy.data.meshes.new('domino%d' % k)
    me2.from_pydata(vs, [], fs)
    at = me2.attributes.new('pip', 'FLOAT', 'POINT')
    at.data.foreach_set('value', pip)
    me2.shade_smooth()
    me2.materials.append(M_DOM)
    try:
        me2.set_sharp_from_angle(angle=D(40))
    except Exception:
        pass
    return me2


ME_D = [domino(a, b, k) for k, (a, b) in enumerate(((6, 4), (2, 5), (1, 3), (6, 6), (4, 0), (3, 2), (5, 5), (1, 6)))]
M_CH, g = mat('cheese')
tc = g.n('ShaderNodeTexCoord').outputs['Object']
c = g.ramp(g.noise(tc, 120.0, 4.0), [(0.3, (0.86, 0.46, 0.05)), (0.7, (0.95, 0.62, 0.12))])
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=c,
        Roughness=0.42,
        Subsurface_Weight=0.35,
        Subsurface_Radius=(0.003, 0.0016, 0.0005),
        Subsurface_Scale=1.0,
        Normal=g.bump(g.math('ADD', g.noise(tc, 900.0, 3.0), g.math('MULTIPLY', g.noise(tc, 180.0, 3.0), 2.0)), 0.0006, 0.6),
    ).outputs[0]
)


def cheese(seed):
    me = rbox('cheese%d' % seed, PR['cheese']['size'], 0.0016, 44, (0.0007, 0.0003), (190, 600), seed + 2)
    r_ = random.Random(seed + 40)
    h = Vector(PR['cheese']['size']) / 2
    holes = []
    for _ in range(5):
        ax = r_.randrange(3)
        p = Vector([r_.uniform(-0.75, 0.75) * h[i] for i in range(3)])
        p[ax] = math.copysign(h[ax] * 1.02, r_.uniform(-1, 1))
        holes.append((p, r_.uniform(0.0015, 0.0034)))
    for v in me.vertices:
        for p, rad in holes:
            d = v.co - p
            if d.length < rad:
                v.co = (
                    p + (d.normalized() if d.length > 1e-6 else Vector((0, 0, 1))) * rad
                    if d.dot(-p) > 0
                    else v.co - p.normalized() * (rad - d.length)
                )
    me.shade_smooth()
    me.materials.append(M_CH)
    return me


OB = {}
for i, n in enumerate(NM):
    k = BK['kinds'][i]
    if k == 'domino':
        OB[n] = put(n, ME_D[(i * 5 + i // 3) % 8])
    elif k == 'cheese':
        OB[n] = put(n, cheese(int(n[-1])))
    else:
        me = SRC['food_lime_01__0'].copy()
        co = np.array([v.co for v in me.vertices])
        lo, hi = co.min(0), co.max(0)
        s = 2 * PR['lime']['radius'] / (hi[0] - lo[0])
        me.transform(Matrix.Rotation(math.pi / 2, 4, 'X') @ Matrix.Scale(s, 4) @ Matrix.Translation(-Vector((lo + hi) / 2)))
        OB[n] = put(n, me)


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


tm = SRC['mousetrap__0']
tco = np.array([v.co for v in tm.vertices])
grp = np.zeros(len(tco), int)  # 0 base, 1 bar, 2 rod, 3 the painted cheese
for isl in islands(tm):
    c = tco[isl]
    lo, hi = c.min(0), c.max(0)
    if lo[1] > 0.005 and hi[2] > 0.0102:
        grp[isl] = 3
    elif (
        lo[1] < -0.0395
        and lo[2] > 0.0045
        and hi[1] < 0.0035
        and (hi[1] - lo[1] > 0.03 or hi[0] - lo[0] > 0.015)
        and abs(c[:, 0]).max() > 0.01
        and abs(c[:, 0]).max() < 0.0225
    ):
        grp[isl] = 1
    elif (
        lo[1] < -0.0395 and lo[2] > 0.0045 and hi[1] < -0.04 and (hi - lo).max() < 0.0035 and abs(c[:, 0]).max() < 0.001 and hi[2] < 0.0068
    ):
        grp[isl] = 1
    elif abs(c[:, 0]).max() < 0.0012 and lo[1] < -0.044:
        grp[isl] = 2


def sub(me, keep, name):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if grp[v.index] != keep], context='VERTS')
    m2 = me.copy()
    bm.to_mesh(m2)
    bm.free()
    m2.name = name
    return m2


TRAP = bpy.data.objects.new('trap', None)
sc.collection.objects.link(TRAP)
put('t_base', sub(tm, 0, 'tb'), parent=TRAP)
M_TIN, g = mat('tin')
tc = g.n('ShaderNodeTexCoord').outputs['Object']
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.ramp(g.noise(tc, 260.0, 4.0), [(0.4, (0.46, 0.40, 0.33)), (0.7, (0.20, 0.13, 0.09))]),
        Metallic=0.9,
        Roughness=0.38,
        Normal=g.bump(g.noise(tc, 500.0), 0.0003, 0.4),
    ).outputs[0]
)


def pan(w, l, z0, z1):
    prof = [
        (-w / 2 - 0.0016, z0),
        (-w / 2 - 0.0008, (z0 + z1) / 2),
        (-w / 2 + 0.0002, z1 - 0.0005),
        (-w / 2 + 0.0012, z1),
        (w / 2 - 0.0012, z1),
        (w / 2 - 0.0002, z1 - 0.0005),
        (w / 2 + 0.0008, (z0 + z1) / 2),
        (w / 2 + 0.0016, z0),
    ]
    vs, fs = [], []
    for y in (-l / 2, l / 2):
        vs += [(x, y, z) for x, z in prof]
    n = len(prof)
    fs = [(k, k + 1, k + 1 + n, k + n) for k in range(n - 1)]
    me = bpy.data.meshes.new('pan')
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    o = put('pan', me, (0, PR['cheese']['y'], 0), m=M_TIN, parent=TRAP)
    md = o.modifiers.new('s', 'SOLIDIFY')
    md.thickness = 0.0005
    md.offset = -1


pan(0.0235, 0.0215, 0.0048, PR['cheese']['z'])
AX = Vector((0, 0.0022, 0.0064))
mb = sub(tm, 1, 'tbar')
mb.transform(Matrix.Translation(-AX))
BAR = put('t_bar', mb, AX, parent=TRAP)
RX = Vector((0, -0.0466, 0.0062))
mr = sub(tm, 2, 'trod')
mr.transform(Matrix.Translation(-RX))
ROD = put('t_rod', mr, RX, parent=TRAP)


def trap_pose(f):
    """The spring: the bar swings over in 24 thousandths of a second, the whole trap jumps and comes down."""
    t = (simt(f) - SNAP) / BK['rate']
    tx, ty = PR['trap']['pos']
    z = r = 0.0
    a = 0.0
    rod = 0.0
    if SHOT < 14 or not SPRUNG:
        t = -1
    if t > 0:
        a = min(1.0, (t / 0.024) ** 2) * D(172 if not MORN else 172)
        rod = min(1.0, t / 0.05) * D(-118)
        if t > 0.02:
            u = t - 0.02
            a = D(172) - D(16) * math.exp(-u * 26) * abs(math.sin(u * 95))
            v0 = 0.62
            z = max(0.0, v0 * u - 4.905 * u * u)
            r = D(13) * math.sin(min(math.pi, u / 0.126 * math.pi))
    TRAP.location = (tx + 0.0, ty, z)
    TRAP.rotation_euler = (r * 0.8, r * 0.35, D(PR['trap']['yaw']) + r * 0.2)
    BAR.rotation_euler = (-a, 0, 0)
    ROD.rotation_euler = (-rod, 0, 0)
    for o in (TRAP, BAR, ROD):
        o.keyframe_insert('location', frame=f)
        o.keyframe_insert('rotation_euler', frame=f)


exec(open(P('mouse.py')).read())
exec(open(P('shots.py')).read())
