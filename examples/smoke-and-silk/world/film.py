# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "Smoke and Silk": one script, fourteen shots, 640 frames at 24 a second. Runs on kit.blend (op blender.render). Metres.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
NIGHT, DAWN = SHOT in (12, 13), SHOT == 14


# ------------------------------------------------------------------ time: the ramp
def speed(n, r=PR['ramp']):
    """How many times slower than life the moth's clock runs at film frame n of the leap (frame 321 is 0)."""
    d = abs(n - r['centre'])
    if d <= r['hold'] / 2:
        return r['peak']
    u = (d - r['hold'] / 2) / r['ease']
    return 1.0 if u >= 1 else math.exp(math.log(r['peak']) * (1 - u * u * (3 - 2 * u)))


_T = [0.0]
for _k in range(0, 160 * 8):
    _T.append(_T[-1] + 1 / 8 / speed(_k / 8))


def tau(f):
    """The moth's own time, in frames of real time since frame 321."""
    x = (f - 321) * 8
    if x <= 0:
        return (f - 321) * 1.0
    k = min(len(_T) - 2, int(x))
    return _T[k] + (_T[k + 1] - _T[k]) * (x - k)


# the wind has its own clock: it does not slow
def blow(f):
    return key([(388, 0.0), (398, 0.18), (408, 0.33), (424, 0.40), (434, 0.46), (442, 0.62), (456, 0.92)], f)


def hem(f):
    return 0.112 - 0.24 * blow(f)  # where the silk's leading edge is, at the height of the flame


FOUT = next(f for f in range(393, 470) if hem(f) < 0.004)  # the frame the flame goes out


# ------------------------------------------------------------------ the sill, the window, what stands there
def paint(name, col, rough=0.45, scale=1.0, bump=0.4, tex='white_planks_clean'):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': 0.2}, _0=mp).outputs[0]

    d = g.n('ShaderNodeSeparateColor', _0=g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=0.0).outputs[0]).outputs[0]
    c = g.mixc(0.35, col + (1,), g.n('ShaderNodeCombineColor', _0=d, _1=d, _2=d).outputs[0], 'MULTIPLY')
    c = g.mixc(0.5, c, g.ramp(g.noise(tc, 9.0, 5.0), [(0.35, (0.86, 0.85, 0.83)), (0.65, (1.03, 1.02, 1.01))]), 'MULTIPLY')
    ro = g.math('ADD', g.math('MULTIPLY', g.noise(tc, 34.0, 4.0), 0.22), rough - 0.1)
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=t('_nor')).outputs[0]
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=c,
            Roughness=ro,
            Normal=g.bump(g.noise(tc, 260.0, 3.0), 0.0004, 0.35, nm),
            Coat_Weight=0.15,
            Coat_Roughness=0.3,
        ).outputs[0]
    )
    return m


M_SILL = paint('sill', (0.80, 0.78, 0.75))
M_FRAME = paint('frame', (0.78, 0.77, 0.75), 0.4)
M_WALL = paint('wall', (0.62, 0.58, 0.60), 0.85, 0.8, 0.6, 'painted_plaster_wall')


def box(name, c, d, m, bev=0.003):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=d, verts=bm.verts)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=3, affect='EDGES')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return put(name, me, c, m=m)


box('sill', (0, -0.03, -0.02), (1.7, 0.36, 0.04), M_SILL, 0.008)
box('foot', (0, 0.142, 0.022), (1.5, 0.05, 0.05), M_FRAME)
for x in (-0.62, -0.205, 0.205, 0.62):
    box('bar', (x, 0.142, 0.55), (0.034 if abs(x) < 0.5 else 0.06, 0.036, 1.05), M_FRAME)
for z in (0.36, 0.72):
    box('rail', (0, 0.142, z), (1.3, 0.030, 0.028), M_FRAME)
M_GLASS, g = mat('pane')
fr = g.n('ShaderNodeFresnel', IOR=1.45).outputs[0]
g.out(
    g.n(
        'ShaderNodeMixShader',
        _0=g.math('MULTIPLY', fr, 0.7),
        _1=g.n('ShaderNodeBsdfTransparent').outputs[0],
        _2=g.n(
            'ShaderNodeBsdfGlossy', Roughness=0.02, Normal=g.bump(g.noise(g.n('ShaderNodeTexCoord').outputs['Object'], 3.0, 2.0), 0.01, 0.1)
        ).outputs[0],
    ).outputs[0]
)
quad('glass', [(-0.62, 0.15, 0.04), (0.62, 0.15, 0.04), (0.62, 0.15, 1.1), (-0.62, 0.15, 1.1)], M_GLASS)
for s_ in (-1, 1):
    quad('wall', [(s_ * 0.65, 0.16, -0.5), (s_ * 3, 0.16, -0.5), (s_ * 3, 0.16, 2.2), (s_ * 0.65, 0.16, 2.2)], M_WALL)
    quad('reveal', [(s_ * 0.65, 0.16, -0.5), (s_ * 0.65, -0.05, -0.5), (s_ * 0.65, -0.05, 2.2), (s_ * 0.65, 0.16, 2.2)], M_WALL)
M_ROOM, g = mat('room')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.20, 0.17, 0.20, 1), Roughness=0.9).outputs[0])
quad('roomback', [(-3, -2.5, -1), (3, -2.5, -1), (3, -2.5, 2.4), (-3, -2.5, 2.4)], M_ROOM)
quad('roomfloor', [(-3, -2.5, -0.9), (3, -2.5, -0.9), (3, 0.16, -0.9), (-3, 0.16, -0.9)], M_ROOM)
for s_ in (-1, 1):
    quad('roomside', [(s_ * 3, -2.5, -1), (s_ * 3, 0.16, -1), (s_ * 3, 0.16, 2.4), (s_ * 3, -2.5, 2.4)], M_ROOM)
prop('tea_set_01', (-0.40 * 0.6, -0.19 * 0.6, 0.0), 0, 0.6, (4,))
prop('ceramic_vase_02', (-0.335, 0.055, 0), 20, 0.62)
prop('periwinkle_plant', (-0.335 - 0.26 * 0.55, 0.055, 0.10), 0, 0.55, (1,))
prop('periwinkle_plant', (-0.345 - 0.54 * 0.45, 0.05, 0.11), 0, 0.45, (0,))
for k, (i_, z_, yw_) in enumerate(((1, 0.0, 82), (4, 0.030, 98), (7, 0.050, 88))):
    r_ = prop('book_encyclopedia_set_01', (0, 0, 0), 0, 0.72, (i_,))
    o = [c for c in r_.children][0]
    co = np.array([v.co for v in o.data.vertices])
    c0 = (co.min(0) + co.max(0)) / 2
    o.data = o.data.copy()
    o.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Y') @ Matrix.Translation(-Vector(c0)))
    hz = (co.max(0) - co.min(0))[0] / 2 * 0.72
    r_.location = (0.40, 0.02, z_ + hz)
    r_.rotation_euler = (0, 0, D(yw_))
# the candle: wax that lets light in, a pool, a wick
CT, FB, FH = 0.0235, 0.0272, 0.0250
M_WAX, g = mat('wax')
tc = g.n('ShaderNodeTexCoord').outputs['Object']
z = g.n('ShaderNodeSeparateXYZ', _0=tc).outputs[2]
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.mixc(g.sstep(z, 0.0, 0.03), (0.93, 0.66, 0.46, 1), (0.98, 0.71, 0.52, 1)),
        Roughness=0.36,
        Subsurface_Weight=1.0,
        Subsurface_Radius=(0.011, 0.0044, 0.0018),
        Subsurface_Scale=1.0,
        Coat_Weight=0.2,
        Coat_Roughness=0.2,
        Normal=g.bump(g.math('ADD', g.noise(tc, 130.0, 3.0), g.math('MULTIPLY', g.noise(tc, 700.0), 0.1)), 0.0012, 0.5),
    ).outputs[0]
)
cnd = lathe(
    'candle',
    [
        (0.0, 0.0030),
        (0.0150, 0.0030),
        (0.0156, 0.0042),
        (0.0149, 0.0060),
        (0.0145, 0.0120),
        (0.0146, CT - 0.003),
        (0.0143, CT),
        (0.0137, CT + 0.0009),
        (0.0129, CT + 0.0006),
        (0.0118, CT - 0.0012),
        (0.0060, CT - 0.0020),
        (0.0, CT - 0.0022),
    ],
    M_WAX,
    96,
    0.035,
)
bm = bmesh.new()
bm.from_mesh(cnd.data)
for k, (a_, z0) in enumerate(((0.3, 0.0075), (1.3, 0.0125), (2.7, 0.0045), (3.5, 0.015), (4.15, 0.0085), (5.2, 0.0135))):
    pts = [
        (
            math.cos(a_ + 0.06 * math.sin(7 * q + k)) * (0.0143 + 0.0005 * math.sin(math.pi * q)),
            math.sin(a_ + 0.06 * math.sin(7 * q + k)) * (0.0143 + 0.0005 * math.sin(math.pi * q)),
            mix(CT + 0.0002, z0, q),
        )
        for q in np.linspace(0, 1, 18)
    ]
    o = rod('drip', pts, [0.0009 + 0.0008 * q**2.5 for q in np.linspace(0, 1, 18)], M_WAX, 12)
    bm.from_mesh(o.data)
    bpy.data.objects.remove(o)
me = bpy.data.meshes.new('candle2')
bm.to_mesh(me)
bm.free()
bpy.data.objects.remove(cnd)
cnd = put('candle', me, m=M_WAX)
md = cnd.modifiers.new('r', 'REMESH')
md.mode = 'VOXEL'
md.voxel_size = 0.00022
md.use_smooth_shade = True
sm_ = cnd.modifiers.new('s', 'SMOOTH')
sm_.factor = 0.6
sm_.iterations = 6
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=12, radius=1)
me = bpy.data.meshes.new('pool')
bm.to_mesh(me)
bm.free()
me.transform(Matrix.Diagonal((0.0121, 0.0121, 0.0006, 1)))
me.shade_smooth()
M_POOL, g = mat('pool')
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=(0.95, 0.88, 0.74, 1),
        Roughness=0.02,
        IOR=1.44,
        Subsurface_Weight=1.0,
        Subsurface_Radius=(0.008, 0.005, 0.003),
        Subsurface_Scale=1.0,
        Coat_Weight=1.0,
        Coat_Roughness=0.01,
    ).outputs[0]
)
put('pool', me, (0, 0, CT - 0.0015), m=M_POOL)
M_WICK, g = mat('wick')
zz = g.n('ShaderNodeSeparateXYZ', _0=g.n('ShaderNodeTexCoord').outputs['Object']).outputs[2]
EMB = g.n('ShaderNodeValue')
EMB.outputs[0].default_value = 0.0
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=(0.012, 0.010, 0.009, 1),
        Roughness=0.9,
        Emission_Color=(1.0, 0.22, 0.04, 1),
        Emission_Strength=g.math('MULTIPLY', EMB.outputs[0], g.sstep(zz, CT + 0.0040, CT + 0.0060)),
    ).outputs[0]
)
rod(
    'wick',
    [
        (0, 0, CT - 0.003),
        (0.0001, 0, CT + 0.001),
        (0.0004, 0.0001, CT + 0.0035),
        (0.0010, 0.0002, CT + 0.0055),
        (0.0017, 0.0003, CT + 0.0063),
    ],
    [0.00045, 0.00045, 0.00042, 0.00040, 0.00030],
    M_WICK,
    10,
)


def lit(f):
    return 1.0 if f < FOUT - 3 else max(0.0, (FOUT - f) / 3.0) if SHOT <= 11 else 0.0


def flick(f):
    """The flame: how tall, how bright, how far it leans (metres at its tip, x and y)."""
    t = f / 24.0
    h = 1 + 0.035 * noise.noise(Vector((t * 3.1, 0, 0))) + 0.02 * noise.noise(Vector((t * 9, 5, 0)))
    lx = 0.0012 * noise.noise(Vector((t * 2.2, 9, 0)))
    ly = 0.0010 * noise.noise(Vector((t * 2.0, 3, 7)))
    if SHOT == 5:
        d = math.exp(-(((f - 211) / 4.2) ** 2))
        h *= 1 - 0.55 * d + 0.22 * math.exp(-(((f - 219) / 3.0) ** 2))
        lx += 0.011 * d
        ly += 0.003 * math.sin(f * 1.3) * d
    if SHOT in (9, 10, 11):
        u = sm(404, FOUT, f)
        lx -= 0.020 * u**1.6
        h *= 1 - 0.50 * u**1.5
        ly -= 0.004 * u
        lx += 0.0016 * math.sin(f * 0.9) * u
    return h, lit(f), lx, ly


M_FL = bpy.data.materials.new('flame')
M_FL.use_nodes = True
g = Gr(M_FL.node_tree)
tc = g.n('ShaderNodeTexCoord').outputs['Object']
sx = g.n('ShaderNodeSeparateXYZ', _0=tc)
FV = {k: g.n('ShaderNodeValue') for k in ('lx', 'ly', 'st', 'h')}
H_ = g.math('DIVIDE', sx.outputs[2], g.math('MULTIPLY', FV['h'].outputs[0], FH))
hc = g.math('MAXIMUM', g.math('MINIMUM', H_, 1.0), 0.0)
bend = g.math('POWER', hc, 1.5)
qx = g.math('SUBTRACT', sx.outputs[0], g.math('MULTIPLY', FV['lx'].outputs[0], bend))
qy = g.math('SUBTRACT', sx.outputs[1], g.math('MULTIPLY', FV['ly'].outputs[0], bend))
rr = g.math('SQRT', g.math('ADD', g.math('MULTIPLY', qx, qx), g.math('MULTIPLY', qy, qy)))
RR = g.math(
    'MULTIPLY',
    g.math(
        'MULTIPLY',
        g.math('POWER', g.math('MAXIMUM', g.math('ADD', hc, 0.02), 0.0001), 0.55),
        g.math('POWER', g.math('MAXIMUM', g.math('SUBTRACT', 1.0, hc), 0.0001), 0.72),
    ),
    0.0098,
)
dd = g.math('DIVIDE', rr, g.math('MAXIMUM', RR, 0.00005))
body_ = g.math('SUBTRACT', 1.0, g.sstep(dd, 0.45, 1.0))
inr = g.math('MULTIPLY', body_, g.math('MULTIPLY', g.sstep(H_, 0.10, 0.36), g.math('SUBTRACT', 1.0, g.sstep(H_, 0.80, 1.0))))
core = g.math('MULTIPLY', g.math('SUBTRACT', 1.0, g.sstep(dd, 0.0, 0.55)), g.math('SUBTRACT', 1.0, g.sstep(H_, 0.16, 0.42)))
inr = g.math('MULTIPLY', inr, g.math('SUBTRACT', 1.0, g.math('MULTIPLY', core, 0.72)))
gold = g.n(
    'ShaderNodeEmission',
    Color=g.ramp(H_, [(0.15, (1.0, 0.36, 0.07)), (0.45, (1.0, 0.62, 0.24)), (0.75, (1.0, 0.50, 0.14)), (1.0, (1.0, 0.26, 0.04))]),
    Strength=g.math('MULTIPLY', inr, g.math('MULTIPLY', FV['st'].outputs[0], 3300.0)),
).outputs[0]
blue = g.n(
    'ShaderNodeEmission',
    Color=(0.08, 0.20, 1.0, 1),
    Strength=g.math(
        'MULTIPLY',
        g.math(
            'MULTIPLY',
            g.math('SUBTRACT', 1.0, g.sstep(H_, 0.04, 0.26)),
            g.math('MULTIPLY', g.sstep(H_, -0.02, 0.03), g.math('SUBTRACT', 1.0, g.sstep(dd, 0.6, 1.05))),
        ),
        g.math('MULTIPLY', FV['st'].outputs[0], 260.0),
    ),
).outputs[0]
g.n('ShaderNodeOutputMaterial', Volume=g.n('ShaderNodeAddShader', _0=gold, _1=blue).outputs[0])
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1)
bmesh.ops.scale(bm, vec=(0.052, 0.030, 0.044), verts=bm.verts)
me = bpy.data.meshes.new('flamebox')
bm.to_mesh(me)
bm.free()
me.transform(Matrix.Translation((0, 0, 0.0195)))
FLAME = put('flame', me, (0.0008, 0.0002, FB), m=M_FL)
FLAME.visible_shadow = False
FLAME.visible_diffuse = False
l = bpy.data.lights.new('candle', 'POINT')
l.shadow_soft_size = 0.0055
l.color = (1.0, 0.51, 0.20)
CL = bpy.data.objects.new('candle', l)
sc.collection.objects.link(CL)
CLE = 0.22


# ------------------------------------------------------------------ silk
def silkm(name, trans=0.42, col=(0.90, 0.80, 0.80), sheer=0.0):
    m, g = mat(name)
    uv = g.n('ShaderNodeAttribute', {'attribute_name': 'uv2'}).outputs['Vector']
    w1 = g.n(
        'ShaderNodeTexWave', {'wave_type': 'BANDS', 'bands_direction': 'X'}, Vector=uv, Scale=420.0, Distortion=0.4, Detail=1.0
    ).outputs[1]
    slub = g.noise(g.n('ShaderNodeMapping', Vector=uv, Scale=(2.0, 90.0, 1)).outputs[0], 6.0, 3.0)
    h = g.math('ADD', g.math('MULTIPLY', w1, 0.25), slub)
    nm = g.bump(h, 0.00035, 0.28)
    c = g.mixc(0.10, col + (1,), g.ramp(slub, [(0.4, (0.80, 0.70, 0.72)), (0.7, (1.0, 0.95, 0.94))]), 'MULTIPLY')
    p = g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=c,
        Roughness=0.30,
        Sheen_Weight=0.35,
        Sheen_Roughness=0.3,
        Specular_IOR_Level=0.55,
        Anisotropic=0.6,
        Normal=nm,
    ).outputs[0]
    tr = g.n('ShaderNodeBsdfTranslucent', Color=g.mixc(1.0, c, (1.0, 0.86, 0.82, 1), 'MULTIPLY'), Normal=nm).outputs[0]
    sh = g.n('ShaderNodeMixShader', _0=trans, _1=p, _2=tr).outputs[0]
    if sheer:
        sh = g.n(
            'ShaderNodeMixShader',
            _0=g.math('MULTIPLY', g.math('SUBTRACT', 1.0, g.n('ShaderNodeLayerWeight', Blend=0.35).outputs[1]), sheer),
            _1=sh,
            _2=g.n('ShaderNodeBsdfTransparent', Color=(0.96, 0.90, 0.92, 1)).outputs[0],
        ).outputs[0]
    g.out(sh)
    return m


M_SILK = silkm('silk', sheer=0.40 if SHOT <= 11 else 0.0)


def grid(name, V, m, smooth=True):
    nu, nv = V.shape[:2]
    fs = [(i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1) for i in range(nu - 1) for j in range(nv - 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.reshape(-1, 3).tolist(), [], fs)
    uu, vv = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing='ij')
    at = me.attributes.new('uv2', 'FLOAT_VECTOR', 'POINT')
    at.data.foreach_set('vector', np.stack([uu, vv * 1.6, 0 * uu], -1).astype(np.float32).ravel())
    me.shade_smooth()
    return put(name, me, m=m)


NU, NV = 340, 260


def curtain(f):
    """The hanging silk at film frame f: folds that the wind opens, its leading edge first."""
    u, v = np.meshgrid(np.linspace(0, 1, NU), np.linspace(0, 1, NV) ** 0.8, indexing='ij')
    b = blow(f) if SHOT in (9, 10, 11) else 0.0
    t = f / 24.0
    idle = 0.05 * math.sin(t * 1.1) + 0.03 * math.sin(t * 2.3)
    ph = 2 * np.pi * (6.5 * u + 0.35 * np.sin(2.6 * v + 1.2) + 0.12 * np.sin(17 * u))
    open_ = 1 - 0.34 * b * np.clip((v - 0.4) / 0.6, 0, 1)
    fold = 0.017 * (0.35 + 0.65 * v) * np.sin(ph) * open_
    fx = 0.006 * np.cos(ph) * open_
    x = 0.112 + 0.36 * u + fx
    y = 0.086 + fold
    z = 0.92 * (1 - v) + 0.0035 + 0.0012 * np.sin(ph * 0.5) * (v > 0.9)
    w = np.clip((v - 0.45) / 0.55, 0, 1)
    w = w * w * (3 - 2 * w)
    lead = 1 - 0.72 * u
    rp = np.sin(13 * v + 5 * u - t * 5.2)
    rp2 = np.sin(31 * v - 7 * u - t * 8.1 + 1.0)
    rp3 = np.sin(11 * u + 4 * v - t * 4.0)
    x = x - 0.24 * b * w * lead + w * b * (0.012 * rp + 0.004 * rp2)
    y = (
        y
        - (0.086 + 0.02 * b) * np.clip(b * 2.1, 0, 1) * w * lead * 0.98
        + w * b * (0.016 * np.sin(9 * v - t * 4.4 + 2 * u) + 0.007 * rp2 + 0.010 * rp3)
    )
    z = z + 0.050 * b * w * w * lead + w * b * (0.008 * rp3 + 0.004 * rp2)
    ru = 57.0 * u
    kz = 46.0 * v  # the silk's own small waves: a few centimetres long, travelling to the free edge
    y = y + w * np.clip(b * 2.2, 0, 1) * (
        0.0062 * np.sin(1.15 * ru + 0.8 * kz - t * 7.0)
        + 0.0034 * np.sin(2.3 * ru - 1.1 * kz - t * 10.5 + 1.7)
        + 0.0040 * np.sin(1.7 * kz + 0.35 * ru - t * 8.2 + 0.6)
        + 0.0015 * np.sin(4.6 * ru + 1.9 * kz - t * 13)
    )
    x = x + w * np.clip(b * 2.2, 0, 1) * 0.0050 * np.sin(1.9 * kz - t * 9.0 + 0.5 * ru)
    z = z + w * np.clip(b * 2.2, 0, 1) * (0.0070 * np.sin(1.3 * ru - t * 7.6 + 2.1) + 0.0030 * np.sin(3.1 * ru - t * 11)) * (v > 0.5)
    y = y + idle * 0.02 * w
    x = x + idle * 0.03 * w
    wr = 0.0016 * np.sin(44 * u + 9 * v + 3 * np.sin(6 * v)) + 0.0011 * np.sin(83 * u - 21 * v + 2.0 * np.sin(9 * u))
    y = y + wr * (0.3 + 0.7 * v)
    x = x + 0.5 * wr * v
    return np.stack([x, y, np.maximum(z, 0.0015)], -1)


def drape(f):
    """The silk that has come down on the sill: pooled folds in front, the cloth rising behind."""
    nu, nv = 320, 260
    u, v = np.meshgrid(np.linspace(-0.17, 0.26, nu), np.linspace(0, 1, nv), indexing='ij')
    s = v * 0.62
    flat = 0.16
    x = u.copy()
    t = f / 24.0
    up = np.clip((u - 0.115) / 0.10, 0, 1)
    up = up * up * (3 - 2 * up)
    q = np.clip((s - flat) / 0.10, 0, 1)
    y = np.where(s < flat, -0.085 + s, -0.085 + flat + 0.042 * np.sin(q * np.pi / 2) + 0.004 * np.clip(s - flat - 0.10, 0, 1))
    z = np.where(s < flat, 0.0, 0.050 * (1 - np.cos(q * np.pi / 2)) + np.clip(s - flat - 0.10, 0, 1)) * up
    a = 2 * np.pi * (u * 23 + 1.6 * np.sin(9 * u + 5 * s) + 0.9 * np.sin(14 * s + 3))
    rid = (0.5 + 0.5 * np.sin(a)) ** 1.7
    rid2 = (0.5 + 0.5 * np.sin(a * 0.43 + 8 * s + 1.0)) ** 2.2
    amp = 0.0078 * (0.45 + 0.55 * np.sin(np.clip(s / flat, 0, 1) * np.pi) ** 0.6) * (1 - 0.35 * q)
    br = 0.015 * math.sin(t * 0.9)
    k = rid * amp + rid2 * 0.0055
    z = z + np.where(s < flat + 0.1, k * (1 - 0.6 * q), k * 0.4)
    y = y - k * q * 1.6 + 0.006 * np.sin(u * 30 + s * 9 + t * 1.1) * q + br * 0.1 * q
    z = z + 0.0012 * np.sin(u * 160 + s * 70) * (1 - q) * rid + 0.0012
    return np.stack([x, y, z], -1)


SILK = None
if SHOT <= 11:
    SILK = grid('curtain', curtain(F0), M_SILK)
else:
    SILK = grid('drape', drape(F0), M_SILK)


def drape_top(x, y, r=0.011):
    V = drape(F0).reshape(-1, 3)
    V = V[(np.hypot(V[:, 0] - x, V[:, 1] - y) < r)]
    i = int(np.argmax(V[:, 2]))
    return tuple(float(q) for q in V[i])


def drape_z(x, y):
    V = drape(F0)
    d = np.hypot(V[..., 0] - x, V[..., 1] - y) + (V[..., 2] > 0.03) * 9
    i = np.unravel_index(np.argmin(d), d.shape)
    return float(V[i][2])


exec(open(P('moth.py')).read())
exec(open(P('shots.py')).read())
