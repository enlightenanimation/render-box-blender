# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "Rain" : one script, fourteen shots, 600 frames at 24 a second. Runs inside blender.render on kit.blend, before the
# engine's own scene rule; the shot is read from the call's first frame.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
BOOT_F = float(PR['boots'])  # the one number: the frame the boots land
LATE = BOOT_F - 400
SAVED = LATE <= 3  # the duck is at the mouth by then: three frames later it is gone


def tl(f):
    return (f - A) / 24.0


# ------------------------------------------------------------------ kit
def part(name, rot, s):
    me = SRC[name].copy()
    me.transform(Matrix.Rotation(rot, 4, 'Z') @ Matrix.Scale(s, 4))
    co = np.array([v.co for v in me.vertices])
    lo, hi = co.min(0), co.max(0)
    me.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
    me.update()
    return me


ME_DUCK = part('rubber_duck_toy__0', math.pi / 2, 0.30)
ME_BOOTL = part('rubber_boots__2', -math.pi / 2, 0.80)
ME_BOOTR = part('rubber_boots__3', -math.pi / 2, 0.80)
ME_STEPL = part('rubber_boots__2', 0.25, 0.80)
ME_STEPR = part('rubber_boots__3', -0.1, 0.80)
ME_HUSK = part('dry_quiver_leaf__0', 0.7, 0.28)


def img(n, nc=False):
    i = bpy.data.images['tex_' + n]
    if nc:
        i.colorspace_settings.name = 'Non-Color'
    return i


def put(name, me, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, scale=None):
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if scale:
        o.scale = scale
    if mat:
        me.materials.clear()
        me.materials.append(mat)
    return o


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
            key = int(k[1:]) if k[0] == '_' else k.replace('_', ' ')
            sk = nd.inputs[key]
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
            e[i].color = c if len(c) == 4 else tuple(c) + (1,)
        return r.outputs[0]

    def mixc(s, f, a, b, mode='MIX'):
        return s.n('ShaderNodeMixRGB', {'blend_type': mode}, _0=f, _1=a, _2=b).outputs[0]

    def sstep(s, x, a, b):
        return s.n('ShaderNodeMapRange', {'interpolation_type': 'SMOOTHSTEP'}, _0=x, _1=a, _2=b, _3=0.0, _4=1.0).outputs[0]


def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, Gr(m.node_tree)


# ------------------------------------------------------------------ acts
ACT = 'noon' if SHOT == 1 else ('storm' if SHOT <= 11 else ('break' if SHOT == 12 else 'gold'))
WET = {'noon': 0.0, 'storm': 1.0, 'break': 1.0, 'gold': 0.92}[ACT]
SPOTS = []  # (x, y, frame in, frame out or None, radius)
if SHOT == 1:
    SPOTS = [(-0.122, -0.158, 24, 60, 0.016), (-0.070, -0.166, 62, None, 0.018)]
    r_ = random.Random(5)
    for k in range(26):
        SPOTS.append((r_.uniform(-0.42, 0.28), r_.uniform(-0.38, -0.03), 78 + int(30 * (k / 26.0) ** 0.75), None, r_.uniform(0.007, 0.015)))


def stone(name, dif, nor, arm, scale, tints, val=1.0, speck=0.0, wet=WET, spots=False, sat=0.5, nstr=0.8, rsep='Green', dry=0.85):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord')
    oi = g.n('ShaderNodeObjectInfo')
    off = g.n(
        'ShaderNodeVectorMath',
        {'operation': 'SCALE'},
        _0=g.n(
            'ShaderNodeCombineXYZ',
            X=oi.outputs['Random'],
            Y=g.math('FRACT', g.math('MULTIPLY', oi.outputs['Random'], 7.31)),
            Z=g.math('FRACT', g.math('MULTIPLY', oi.outputs['Random'], 13.7)),
        ).outputs[0],
        Scale=3.0,
    ).outputs[0]
    mp = g.n('ShaderNodeMapping', Vector=tc.outputs['Object'], Scale=(1 / scale,) * 3, Location=off).outputs[0]

    def tex(i, nc):
        return g.n('ShaderNodeTexImage', {'image': img(i, nc), 'projection': 'BOX', 'projection_blend': 0.25}, _0=mp).outputs[0]

    c = g.n('ShaderNodeHueSaturation', Color=tex(dif, False), Saturation=sat, Value=val).outputs[0]
    tint = g.ramp(oi.outputs['Random'], [(i / max(1, len(tints) - 1), t) for i, t in enumerate(tints)])
    c = g.mixc(1.0, c, tint, 'MULTIPLY')
    if speck:
        nz = g.n('ShaderNodeTexNoise', Vector=tc.outputs['Object'], Scale=520.0, Detail=2.0).outputs[0]
        c = g.mixc(
            speck,
            c,
            g.ramp(nz, [(0.36, (0.35, 0.34, 0.33)), (0.46, (0.95, 0.95, 0.95)), (0.58, (1.0, 1.0, 1.0)), (0.66, (1.7, 1.66, 1.6))]),
            'MULTIPLY',
        )
    big = g.n('ShaderNodeTexNoise', Vector=tc.outputs['Object'], Scale=9.0, Detail=4.0).outputs[0]
    w = (
        g.math('SUBTRACT', g.math('MULTIPLY', wet, 1.35), g.math('MULTIPLY', big, 0.45), clamp=True)
        if wet
        else g.n('ShaderNodeValue').outputs[0]
    )
    if not wet:
        w.node.outputs[0].default_value = 0.0
        if spots:
            pos = g.n('ShaderNodeNewGeometry').outputs['Position']
            wob = g.n('ShaderNodeTexNoise', Vector=pos, Scale=170.0, Detail=2.0).outputs[0]
            for i, (x, y, fi, fo, rad) in enumerate(SPOTS):
                rv = g.n('ShaderNodeValue')
                rv.name = 'spot%d' % i
                sep = g.n('ShaderNodeVectorMath', {'operation': 'MULTIPLY'}, _0=pos, _1=(1, 1, 0)).outputs[0]
                d = g.n('ShaderNodeVectorMath', {'operation': 'DISTANCE'}, _0=sep, _1=(x, y, 0)).outputs['Value']
                d = g.math('ADD', d, g.math('MULTIPLY', g.math('SUBTRACT', wob, 0.5), 0.007))
                w = g.math('MAXIMUM', w, g.sstep(d, g.math('ADD', rv.outputs[0], 0.0012), g.math('SUBTRACT', rv.outputs[0], 0.0012)))
                s = rv.outputs[0]

                def key(f, v):
                    s.default_value = v
                    s.keyframe_insert('default_value', frame=f)

                key(fi - 1, -0.05)
                key(fi, rad * 0.55)
                key(fi + 3, rad)
                if fo:
                    key(fo - 14, rad * 0.9)
                    key(fo, -0.004)
    c = g.mixc(w, c, g.mixc(1.0, c, (0.36, 0.36, 0.37, 1), 'MULTIPLY'))
    rs = g.n('ShaderNodeSeparateColor', _0=tex(arm, True)).outputs[rsep]
    ro = g.math('ADD', g.math('MULTIPLY', rs, 0.4), dry - 0.4)
    ro = g.math('ADD', g.math('MULTIPLY', ro, g.math('SUBTRACT', 1.0, w)), g.math('MULTIPLY', w, 0.42))
    nm = g.n('ShaderNodeNormalMap', Strength=nstr, Color=tex(nor, True)).outputs[0]
    fine = g.n('ShaderNodeTexNoise', Vector=tc.outputs['Object'], Scale=260.0, Detail=5.0, Roughness=0.65).outputs[0]
    bp = g.n('ShaderNodeBump', Strength=0.45, Distance=0.0012, Height=fine, Normal=nm).outputs[0]
    cn = g.n(
        'ShaderNodeBump',
        Strength=0.35,
        Distance=0.0025,
        Height=g.n('ShaderNodeTexNoise', Vector=tc.outputs['Object'], Scale=75.0, Detail=2.0).outputs[0],
    ).outputs[0]
    b = g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=c,
        Roughness=ro,
        Normal=bp,
        Coat_Weight=g.math('MULTIPLY', w, 0.85),
        Coat_Roughness=0.06,
        Coat_IOR=1.33,
        Coat_Normal=cn,
    )
    g.n('ShaderNodeOutputMaterial', Surface=b.outputs[0])
    return m


M_SETT = stone(
    'sett',
    'rock_boulder_dry_diff',
    'rock_boulder_dry_nor',
    'rock_boulder_dry_arm',
    0.30,
    [(0.62, 0.60, 0.60), (0.86, 0.82, 0.78), (0.70, 0.70, 0.74), (0.98, 0.86, 0.74), (0.58, 0.57, 0.58), (0.80, 0.78, 0.76)],
    val=1.45,
    speck=0.55,
    spots=True,
    sat=0.35,
)
M_KERB = stone(
    'kerb',
    'rock_boulder_dry_diff',
    'rock_boulder_dry_nor',
    'rock_boulder_dry_arm',
    0.45,
    [(0.95, 0.93, 0.90), (0.82, 0.81, 0.80), (1.0, 0.96, 0.90)],
    val=1.7,
    speck=0.6,
    spots=True,
    sat=0.25,
)
M_FLAG = stone(
    'flag',
    'gravel_concrete_diff',
    'gravel_concrete_nor',
    'gravel_concrete_rough',
    0.7,
    [(0.9, 0.88, 0.84), (0.75, 0.74, 0.72), (0.98, 0.94, 0.88)],
    val=1.1,
    sat=0.6,
    rsep='Red',
)
M_SAND = stone(
    'sand',
    'gravel_concrete_diff',
    'gravel_concrete_nor',
    'gravel_concrete_rough',
    0.35,
    [(0.55, 0.50, 0.44), (0.55, 0.50, 0.44)],
    val=0.9,
    rsep='Red',
    nstr=1.4,
)
M_PIT = stone(
    'pit',
    'gravel_concrete_diff',
    'gravel_concrete_nor',
    'gravel_concrete_rough',
    0.5,
    [(0.30, 0.31, 0.30), (0.30, 0.31, 0.30)],
    val=0.7,
    wet=1.0,
    rsep='Red',
    nstr=1.5,
)
M_WALL = stone(
    'wall',
    'worn_plaster_wall_diff',
    'worn_plaster_wall_nor',
    'worn_plaster_wall_arm',
    1.3,
    [(1.0, 0.95, 0.86), (1.0, 0.95, 0.86)],
    val=1.15,
    wet=WET * 0.35,
    sat=0.9,
)
M_DOOR = stone(
    'door',
    'blue_painted_planks_diff',
    'blue_painted_planks_nor',
    'blue_painted_planks_rough',
    0.95,
    [(1, 1, 1), (1, 1, 1)],
    val=1.1,
    wet=WET * 0.3,
    sat=1.15,
    rsep='Red',
    dry=0.6,
)
M_IRON = stone(
    'iron',
    'rusty_metal_02_diff',
    'rusty_metal_02_nor',
    'rusty_metal_02_rough',
    0.3,
    [(0.8, 0.75, 0.7), (0.8, 0.75, 0.7)],
    val=0.9,
    wet=WET,
    sat=0.9,
    rsep='Red',
    dry=0.7,
)


def tune(me, fn):
    for i, m0 in enumerate(list(me.materials)):
        m = m0.copy()
        me.materials[i] = m
        fn(m)


def bsdf(m):
    return [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]


def wetduck(m):
    b = bsdf(m)
    b.inputs['Coat Weight'].default_value = 0.25 if SHOT == 1 else 0.75
    b.inputs['Coat Roughness'].default_value = 0.2 if SHOT == 1 else 0.05
    b.inputs['Coat IOR'].default_value = 1.4


tune(ME_DUCK, wetduck)


def yellow(m):
    t = m.node_tree
    b = bsdf(m)
    s = b.inputs['Base Color']
    src = s.links[0].from_socket if s.links else None
    if src:
        bw = t.nodes.new('ShaderNodeRGBToBW')
        t.links.new(src, bw.inputs[0])
        mr = t.nodes.new('ShaderNodeMapRange')
        t.links.new(bw.outputs[0], mr.inputs[0])
        mr.inputs[1].default_value = 0.0
        mr.inputs[2].default_value = 0.06
        mr.inputs[3].default_value = 0.35
        mr.inputs[4].default_value = 1.0
        mx = t.nodes.new('ShaderNodeMixRGB')
        mx.blend_type = 'MULTIPLY'
        mx.inputs[0].default_value = 1
        t.links.new(mr.outputs[0], mx.inputs[1])
        mx.inputs[2].default_value = (0.92, 0.50, 0.02, 1)
        t.links.new(mx.outputs[0], s)
    for l in list(b.inputs['Roughness'].links):
        t.links.remove(l)
    b.inputs['Roughness'].default_value = 0.38
    b.inputs['Coat Weight'].default_value = 0.3 + 0.6 * WET
    b.inputs['Coat Roughness'].default_value = 0.08


for me_ in (ME_BOOTL, ME_BOOTR, ME_STEPL, ME_STEPR):
    tune(me_, yellow)


# ------------------------------------------------------------------ set
def zg(y):
    if y >= 0.16:
        return 0.095
    if y >= 0:
        return 0.10
    return -0.045 * math.exp(-(((y + 0.13) / 0.09) ** 2)) + (0.02 * (-0.3 - y) if y < -0.3 else 0)


def rbox(name, dim, r, sub=14, amps=(0, 0), freqs=(30, 110), seed=0, pillow=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=sub, use_grid_fill=True)
    h = Vector(dim) / 2
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        q = Vector((v.co.x * h.x, v.co.y * h.y, v.co.z * h.z))
        c = Vector([max(-h[i] + r, min(h[i] - r, q[i])) for i in range(3)])
        d = q - c
        if d.length > 1e-9:
            q = c + d.normalized() * r
        if pillow and q.z > 0:
            q.z -= pillow * ((q.x / h.x) ** 2 + (q.y / h.y) ** 2) * 0.5
        dr = q.normalized()
        for a, f in zip(amps, freqs):
            q += dr * a * noise.noise(q * f + off)
        v.co = q
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


R = random.Random(3)
ME_SETT = []
for k in range(8):
    me = rbox('sett%d' % k, (0.099, 0.099, 0.10), 0.017, 15, (0.0035, 0.0012), (26, 95), k + 1, 0.006)
    me.materials.append(M_SETT)
    ME_SETT.append(me)
for row in range(15):
    y = -0.056 - row * 0.108
    x = -4.2 + R.uniform(0, 0.1)
    while x < 2.44:
        ln = R.choice((0.10, 0.11, 0.125, 0.14))
        sx = ln / 0.10
        if x + ln > 2.49:
            ln = 2.49 - x
            sx = ln / 0.10
        if sx < 0.4:
            break
        xc = x + ln / 2
        sl = (zg(y + 0.04) - zg(y - 0.04)) / 0.08
        put(
            's',
            R.choice(ME_SETT),
            (xc, y + R.uniform(-0.003, 0.003), zg(y) - 0.05 + R.uniform(-0.0025, 0.0025)),
            (math.atan(sl) + R.uniform(-0.02, 0.02), R.uniform(-0.02, 0.02), R.uniform(-0.025, 0.025)),
            scale=(sx * 0.985, 1, 1),
        )
        x += ln + 0.009


def grid(name, xs, ys, fz, m):
    vs = [(x, y, fz(x, y)) for x in xs for y in ys]
    ny = len(ys)
    fs = [(i * ny + j, (i + 1) * ny + j, (i + 1) * ny + j + 1, i * ny + j + 1) for i in range(len(xs) - 1) for j in range(ny - 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    me.materials.append(m)
    return put(name, me)


grid(
    'sand',
    np.linspace(-4.2, 2.5, 160),
    np.linspace(-1.7, 0.02, 90),
    lambda x, y: zg(min(y, -1e-6)) - 0.016 + 0.004 * noise.noise(Vector((x * 22, y * 22, 0))),
    M_SAND,
)
grid('far', [-40, 40], [-40, -1.62], lambda x, y: 0.0, M_SAND)


def box(name, lo, hi, m, r=0.006, sub=6, amp=0.001, seed=0):
    lo, hi = Vector(lo), Vector(hi)
    me = rbox(name, hi - lo, r, sub, (amp,), (14,), seed)
    me.materials.append(m)
    return put(name, me, (lo + hi) / 2)


x = -4.2
k = 0
while x < 2.7:
    ln = R.choice((0.7, 0.82, 0.92))
    box('kerb', (x, 0.0, -0.2), (x + ln - 0.008, 0.155, 0.10 + R.uniform(-0.002, 0.002)), M_KERB, 0.016, 40, 0.0022, k)
    x += ln
    k += 1
for i in range(16):
    for j in range(3):
        x0 = -4.2 + i * 0.46 + (0.2 if j % 2 else 0)
        box(
            'flag',
            (x0, 0.165 + j * 0.35, 0.0),
            (x0 + 0.452, 0.165 + j * 0.35 + 0.342, 0.095 + R.uniform(-0.002, 0.002)),
            M_FLAG,
            0.005,
            8,
            0.0012,
            i * 3 + j,
        )
box('wallL', (-6, 1.2, -0.1), (0.18, 1.5, 4), M_WALL, 0.004, 4, 0)
box('wallR', (1.12, 1.2, -0.1), (6, 1.5, 4), M_WALL, 0.004, 4, 0)
box('wallT', (0.18, 1.2, 2.2), (1.12, 1.5, 4), M_WALL, 0.004, 4, 0)
box('door', (0.20, 1.27, 0.20), (1.10, 1.33, 2.2), M_DOOR, 0.003, 4, 0)
box('step', (0.08, 0.84, 0.0), (1.22, 1.27, 0.215), M_KERB, 0.012, 24, 0.003, 9)
for a_, b_ in (((0.13, 1.19, 0.2), (0.205, 1.3, 2.25)), ((1.095, 1.19, 0.2), (1.17, 1.3, 2.25))):
    box('jamb', a_, b_, M_KERB, 0.006, 6, 0.001)
box('plinth', (-6, 1.165, 0.0), (0.06, 1.2, 0.42), M_KERB, 0.006, 8, 0.002)
box('plinth', (1.24, 1.165, 0.0), (6, 1.2, 0.42), M_KERB, 0.006, 8, 0.002)
bpy.ops.mesh.primitive_cylinder_add(radius=0.042, depth=3.6, location=(1.62, 1.135, 1.9), vertices=48)
pipe = bpy.context.active_object
pipe.data.materials.append(M_IRON)
pipe.data.shade_smooth()
for z_ in (0.55, 1.5):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.052, depth=0.05, location=(1.62, 1.135, z_), vertices=48)
    bpy.context.active_object.data.materials.append(M_IRON)
# the drain at the end of the gutter
MY0, MY1, MZ0, MZ1 = -0.245, -0.035, -0.062, 0.088
box('dl', (2.5, -1.7, -0.3), (2.70, MY0, 0.165), M_KERB, 0.014, 30, 0.002, 4)
box('dr', (2.5, MY1, -0.3), (2.70, 0.16, 0.165), M_KERB, 0.014, 16, 0.002, 5)
box('dt', (2.5, MY0 - 0.001, MZ1), (2.70, MY1 + 0.001, 0.166), M_KERB, 0.010, 18, 0.002, 6)
box('db', (2.49, MY0 - 0.01, -0.3), (2.70, MY1 + 0.01, MZ0), M_KERB, 0.008, 14, 0.001, 7)
for lo_, hi_ in (
    ((2.492, MY0 - 0.012, MZ0 - 0.01), (2.512, MY0 + 0.004, MZ1 + 0.012)),
    ((2.492, MY1 - 0.004, MZ0 - 0.01), (2.512, MY1 + 0.012, MZ1 + 0.012)),
    ((2.492, MY0 - 0.012, MZ1 - 0.004), (2.512, MY1 + 0.012, MZ1 + 0.012)),
):
    box('fr', lo_, hi_, M_IRON, 0.003, 10, 0.0008)
for lo_, hi_ in (
    ((2.69, -0.6, -0.8), (3.5, -0.55, 0.06)),
    ((2.69, 0.25, -0.8), (3.5, 0.3, 0.06)),
    ((3.45, -0.6, -0.8), (3.5, 0.3, 0.06)),
    ((2.69, -0.6, 0.088), (3.5, 0.3, 0.10)),
    ((2.69, -0.6, -0.8), (3.5, 0.3, -0.75)),
    ((2.69, -0.6, -0.8), (2.74, MY0, 0.09)),
    ((2.69, MY1, -0.8), (2.74, 0.3, 0.09)),
):
    box('pit', lo_, hi_, M_PIT, 0.004, 10, 0.004)
if ACT != 'gold':
    box('endwall', (5.2, -6, -0.2), (5.5, 1.3, 4), M_WALL, 0.004, 4, 0)
box('beyond', (2.70, -1.7, -0.2), (6, -0.6, 0.1), M_FLAG, 0.005, 6, 0.001)
box('beyond', (2.70, 0.16, -0.2), (6, 1.2, 0.095), M_FLAG, 0.005, 6, 0.001)
box('beyond2', (3.5, -0.6, -0.2), (6, 0.3, 0.098), M_FLAG, 0.005, 6, 0.001)
STEP = True
if SHOT <= 10 or SHOT >= 14 or SHOT == 13:
    put('stepL', ME_STEPL, (0.46, 1.04, 0.214))
    put('stepR', ME_STEPR, (0.585, 1.05, 0.214))
if SHOT == 1:
    put('husk', ME_HUSK, (0.17, -0.20, zg(-0.2) + 0.002), (0, 0, 1.0))
    put('husk', ME_HUSK.copy(), (-0.36, -0.06, zg(-0.06) + 0.004), (0, 0.2, 2.6))


# ------------------------------------------------------------------ glass-like materials
def m_water(name, tint=(0.60, 0.66, 0.62), dens=7.0, rough=0.0, foam=0.0):
    m, g = mat(name)
    lp = g.n('ShaderNodeLightPath')
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=(1, 1, 1, 1), Roughness=rough, IOR=1.333, Transmission_Weight=1.0).outputs[0]
    f = g.math('MAXIMUM', lp.outputs['Is Shadow Ray'], lp.outputs['Is Diffuse Ray'])
    s = g.n('ShaderNodeMixShader', _0=f, _1=b, _2=g.n('ShaderNodeBsdfTransparent').outputs[0]).outputs[0]
    o = g.n('ShaderNodeOutputMaterial', Surface=s)
    if dens:
        g.t.links.new(g.n('ShaderNodeVolumeAbsorption', Color=tuple(tint) + (1,), Density=dens).outputs[0], o.inputs['Volume'])
    return m


M_WATER = m_water('water', (0.50, 0.55, 0.50) if ACT != 'gold' else (0.62, 0.60, 0.50), 9.0 if ACT != 'gold' else 5.0)
M_DROP = m_water('drop', dens=0)


def m_foam():
    """Water full of small air: clear in places, white where it is torn."""
    m, g = mat('foam')
    lp = g.n('ShaderNodeLightPath')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    w = g.n('ShaderNodeBsdfPrincipled', Base_Color=(1, 1, 1, 1), Roughness=0.02, IOR=1.333, Transmission_Weight=1.0).outputs[0]
    d = g.n(
        'ShaderNodeMixShader',
        _0=0.5,
        _1=g.n('ShaderNodeBsdfDiffuse', Color=(0.86, 0.90, 0.93, 1)).outputs[0],
        _2=g.n('ShaderNodeBsdfTranslucent', Color=(0.86, 0.90, 0.93, 1)).outputs[0],
    ).outputs[0]
    a = g.n('ShaderNodeTexNoise', Vector=tc, Scale=26.0, Detail=5.0, Roughness=0.65).outputs[0]
    b = g.n('ShaderNodeTexNoise', Vector=tc, Scale=160.0, Detail=3.0).outputs[0]
    k = g.n(
        'ShaderNodeMapRange', _0=g.math('ADD', g.math('MULTIPLY', a, 0.7), g.math('MULTIPLY', b, 0.3)), _1=0.42, _2=0.68, _3=0.05, _4=0.50
    ).outputs[0]
    v = g.n('ShaderNodeMixShader', _0=k, _1=w, _2=d).outputs[0]
    f = g.math('MULTIPLY', g.math('MAXIMUM', lp.outputs['Is Shadow Ray'], lp.outputs['Is Diffuse Ray']), 0.8)
    g.n(
        'ShaderNodeOutputMaterial',
        Surface=g.n('ShaderNodeMixShader', _0=f, _1=v, _2=g.n('ShaderNodeBsdfTransparent').outputs[0]).outputs[0],
    )
    return m


M_FOAM = m_foam()


def m_film():
    m, g = mat('bubble')
    fr = g.n('ShaderNodeFresnel', IOR=1.22).outputs[0]
    s = g.n(
        'ShaderNodeMixShader',
        _0=fr,
        _1=g.n('ShaderNodeBsdfTransparent').outputs[0],
        _2=g.n('ShaderNodeBsdfGlossy', Roughness=0.02).outputs[0],
    ).outputs[0]
    g.n('ShaderNodeOutputMaterial', Surface=s)
    return m


M_FILM = m_film()


def m_rain():
    m, g = mat('rain')
    s = g.n(
        'ShaderNodeMixShader',
        _0=0.26,
        _1=g.n('ShaderNodeBsdfTransparent').outputs[0],
        _2=g.n('ShaderNodeEmission', Color=(0.62, 0.72, 0.88, 1), Strength=0.30 if ACT == 'storm' else 0.6).outputs[0],
    ).outputs[0]
    g.n('ShaderNodeOutputMaterial', Surface=s)
    return m


M_RAIN = m_rain()


def m_cloth():
    m, g = mat('cloth')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    nz = g.n('ShaderNodeTexNoise', Vector=tc, Scale=60.0, Detail=6.0).outputs[0]
    b = g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.ramp(nz, [(0.3, (0.03, 0.045, 0.085)), (0.7, (0.075, 0.105, 0.17))]),
        Roughness=0.75,
        Normal=g.n(
            'ShaderNodeBump', Strength=0.6, Distance=0.01, Height=g.n('ShaderNodeTexNoise', Vector=tc, Scale=18.0, Detail=3.0).outputs[0]
        ).outputs[0],
    )
    g.n('ShaderNodeOutputMaterial', Surface=b.outputs[0])
    return m


M_CLOTH = m_cloth()


# ------------------------------------------------------------------ the shot: duck path, level, waves, camera, light
def lerpk(f, keys):
    if f <= keys[0][0]:
        return keys[0][1]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        if f <= b:
            u = sm(a, b, f)
            return tuple(mix(p, q, u) for p, q in zip(va, vb)) if isinstance(va, tuple) else mix(va, vb, u)
    return keys[-1][1]


def lin(f, keys):
    if f <= keys[0][0]:
        return keys[0][1]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        if f <= b:
            u = (f - a) / (b - a)
            return tuple(mix(p, q, u) for p, q in zip(va, vb)) if isinstance(va, tuple) else mix(va, vb, u)
    return keys[-1][1]


D = math.radians
GY = -0.13
C = dict(
    level=None,
    amp=0.0,
    flow=0.0,
    dip=0.0,
    rain=0,
    rate=0,
    bub=0,
    boots=None,
    duck2=None,
    fine=(0.0, GY, 0.7, 0.4, 0.004),
    rainbox=((-0.6, 0.6), (-0.5, 0.9), (0.0, 0.9)),
    draft=0.018,
    rock=1.0,
)


def cam_(p, t, lens, fstop, focus=None, roll=0.0):
    return dict(p=p, t=t, lens=lens, fstop=fstop, focus=focus, roll=roll)


if SHOT == 1:
    C['duck'] = lambda f: (0.02, GY, D(-158))
    C['cam'] = lambda f: cam_(
        lerpk(f, [(1, (-0.290, -0.730, 0.104)), (108, (-0.178, -0.500, 0.080))]),
        lerpk(f, [(1, (-0.075, -0.13, 0.066)), (108, (-0.030, -0.13, 0.050))]),
        38,
        4.0,
        (0.02, GY, 0.03),
    )
elif SHOT == 2:
    C['duck'] = lambda f: (0.02, GY, D(-158))
    C['rain'] = 150
    C['rainbox'] = ((-0.5, 0.5), (-0.15, 0.9), (0.0, 0.6))
    C['cam'] = lambda f: cam_((-0.165, -0.40, 0.058), (0.012, GY, 0.0455), 80, 5.0)
elif SHOT == 3:
    C['duck'] = lambda f: (0.03, GY, D(lerpk(f, [(133, -158), (168, -150)])))
    C.update(
        rain=420,
        rate=420,
        bub=0,
        amp=0.55,
        flow=0.25,
        fine=(0.10, -0.16, 1.5, 0.55, 0.0045),
        rainbox=((-0.9, 1.2), (-0.7, 1.1), (0.0, 1.0)),
    )
    C['level'] = lambda f: lerpk(f, [(133, -0.030), (168, -0.014)])
    C['cam'] = lambda f: cam_(
        lin(f, [(133, (-0.64, -1.00, 0.245)), (168, (-0.46, -0.80, 0.195))]), (0.10, 0.02, 0.075), 38, 5.6, (0.03, GY, 0.0)
    )
elif SHOT == 4:
    C['duck'] = lambda f: (lerpk(f, [(169, 0.03), (190, 0.035), (204, 0.075)]), GY, D(lerpk(f, [(169, -148), (184, -132), (204, -62)])))
    C.update(
        rain=160,
        rate=330,
        bub=0,
        amp=0.6,
        flow=0.28,
        fine=(0.05, -0.16, 0.6, 0.36, 0.0026),
        rock=1.6,
        rainbox=((-0.35, 0.5), (-0.3, 0.9), (0.0, 0.5)),
    )
    C['level'] = lambda f: lerpk(f, [(169, -0.018), (204, -0.008)])
    C['cam'] = lambda f: cam_(lin(f, [(169, (-0.10, -0.50, 0.040)), (204, (-0.085, -0.475, 0.042))]), (0.045, GY, 0.026), 70, 4.5)
elif SHOT == 5:
    px = lambda f: lin(f, [(204, 0.0), (252, 1.12)])
    C['duck'] = lambda f: (px(f), GY + 0.012 * math.sin(f * 0.23), D(-9 + 8 * math.sin(f * 0.12)))
    C.update(rain=220, rate=300, bub=0, amp=1.15, flow=0.55, rock=0.7)
    C['fine'] = lambda f: (px(f) + 0.02, -0.17, 0.8, 0.46, 0.0034)
    C['rainbox'] = lambda f: ((px(f) - 0.5, px(f) + 0.6), (-0.35, 0.8), (0.0, 0.5))
    C['level'] = lambda f: lerpk(f, [(205, -0.004), (252, 0.002)])
    C['cam'] = lambda f: cam_((px(f) - 0.045, -0.50, 0.062), (px(f) + 0.035, GY, 0.034), 42, 4.5)
elif SHOT == 6:
    px = lambda f: lin(f, [(252, 1.30), (276, 2.02)])
    C['duck'] = lambda f: (px(f) - 0.5, GY, 0.0)
    C.update(rain=200, rate=300, bub=0, amp=1.25, flow=0.65, dip=0.05)
    C['hide_duck'] = True
    C['fine'] = lambda f: (px(f) + 0.45, -0.16, 0.9, 0.50, 0.0038)
    C['rainbox'] = lambda f: ((px(f) + 0.3, 2.5), (-0.6, 0.6), (0.0, 0.7))
    C['level'] = lambda f: 0.002
    C['cam'] = lambda f: cam_(
        (px(f), GY + 0.010 * math.sin(f * 0.5), 0.066 + 0.006 * math.sin(f * 0.62)),
        (2.5, -0.135, 0.018),
        38,
        5.6,
        (2.5, -0.14, 0.0),
        roll=D(3.0 * math.sin(f * 0.37)),
    )
elif SHOT == 7:
    px = lambda f: lin(f, [(276, 1.62), (300, 2.02)])
    C['duck'] = lambda f: (px(f), GY + 0.01 * math.sin(f * 0.3), D(lerpk(f, [(277, 42), (290, -8), (300, -38)])))
    C.update(rain=170, rate=300, bub=0, amp=1.2, flow=0.6, rock=1.9)
    C['fine'] = lambda f: (px(f) + 0.03, -0.14, 0.62, 0.42, 0.003)
    C['rainbox'] = lambda f: ((px(f) - 1.2, px(f) + 0.1), (-0.5, 0.5), (0.0, 0.6))
    C['level'] = lambda f: 0.002
    C['cam'] = lambda f: cam_((px(f) + 0.33, -0.165, 0.048), (px(f), GY, 0.037), 58, 4.0, (px(f) + 0.028, GY, 0.05))
elif SHOT == 8:
    px = lambda f: lerpk(f, [(301, 1.70), (336, 2.12)])
    C['duck'] = lambda f: (px(f), GY + 0.008 * math.sin(f * 0.21), D(lerpk(f, [(301, -25), (336, 12)])))
    C.update(
        rain=130,
        rate=220,
        bub=0,
        amp=1.0,
        flow=0.6,
        dip=0.05,
        rock=1.4,
        fine=(2.28, -0.14, 0.66, 0.34, 0.0035),
        rainbox=((1.2, 2.45), (-0.5, 0.4), (0.0, 0.7)),
    )
    C['level'] = lambda f: 0.002
    C['cam'] = lambda f: cam_(
        lin(f, [(301, (3.02, -0.10, 0.020)), (336, (2.99, -0.105, 0.021))]), (2.3, -0.14, 0.016), 48, 4.0, (2.2, GY, 0.03)
    )
elif SHOT == 9:
    px = lambda f: lerpk(f, [(330, 1.98), (372, 2.165)])
    C['duck'] = lambda f: (px(f), GY, D(lerpk(f, [(337, 12), (372, -4)])))
    C.update(
        rain=60,
        rate=170,
        bub=0,
        amp=0.85,
        flow=0.5,
        dip=0.05,
        rock=1.2,
        fine=(2.22, -0.17, 0.7, 0.44, 0.0035),
        rainbox=((1.7, 2.6), (-0.3, 0.6), (0.0, 0.5)),
        pitch=lambda f: D(lerpk(f, [(337, 2), (372, 11)])),
    )
    C['level'] = lambda f: 0.002
    C['cam'] = lambda f: cam_(
        lin(f, [(337, (1.80, -0.54, 0.115)), (372, (1.84, -0.50, 0.110))]), (2.27, -0.13, 0.026), 44, 5.0, (2.1, GY, 0.03)
    )
elif SHOT == 10:
    px = lambda f: lerpk(f, [(373, 2.165), (396, 2.195)])
    C['duck'] = lambda f: (px(f), GY, D(-3))
    C.update(
        rain=40,
        rate=120,
        bub=0,
        amp=0.8,
        flow=0.5,
        dip=0.05,
        rock=1.2,
        fine=(2.28, -0.14, 0.55, 0.30, 0.003),
        rainbox=((1.2, 2.2), (-0.5, 0.4), (0.0, 0.6)),
        pitch=lambda f: D(8),
    )
    C['level'] = lambda f: 0.002
    C['boots'] = lambda f: lin(f, [(380 + LATE, 0.40), (391 + LATE, -0.030), (396 + LATE, -0.030)])
    C['cam'] = lambda f: cam_((2.86, -0.128, 0.020), (2.2, -0.132, 0.028), 88, 5.6, (2.232, GY, 0.04))
elif SHOT == 11:
    K = BOOT_F  # kicked back up the gutter, or through the mouth and gone
    if SAVED:
        C['duck'] = lambda f: (
            lin(f, [(K, 2.195 + 0.004 * LATE), (K + 4, 2.11), (K + 12, 1.99), (K + 20, 1.94)]),
            lin(f, [(K, GY), (K + 20, -0.155)]),
            D(lin(f, [(K, -4), (K + 20, 62)])),
        )
    else:
        C['duck'] = lambda f: (
            lin(f, [(397, 2.195), (400, 2.215), (404, 2.32), (409, 2.56), (414, 2.95), (420, 3.4)]),
            GY,
            D(lin(f, [(397, -4), (409, -40)])),
        )
    C['hop'] = lambda f: 0.056 * math.sin(math.pi * min(1.0, max(0.0, (f - K) / 8.5))) if SAVED else -0.5 * max(0.0, (f - 408) / 24.0)
    C['pitch'] = lambda f: D(
        lin(f, [(K, 8), (K + 3, -26), (K + 8, -10), (K + 12, 9), (K + 16, -4), (K + 20, 0)])
        if SAVED
        else lin(f, [(397, 8), (405, 24), (410, 48)])
    )
    C.update(
        rain=170,
        rate=240,
        amp=1.0,
        flow=0.35,
        dip=0.0,
        rock=1.3,
        fine=(2.10, -0.18, 0.95, 0.55, 0.0036),
        rainbox=((1.5, 2.6), (-0.45, 0.7), (0.0, 0.6)),
    )
    C['level'] = lambda f: 0.002
    C['boots'] = lambda f: lin(f, [(BOOT_F - 4, 0.26), (BOOT_F, -0.038), (BOOT_F + 20, -0.038)])
    C['cam'] = lambda f: cam_(
        lin(f, [(397, (1.52, -0.74, 0.150)), (420, (1.50, -0.755, 0.152))]), (2.16, -0.13, 0.072), 40, 6.3, (2.2, GY, 0.05)
    )
elif SHOT == 12:
    C['duck'] = lambda f: (
        lerpk(f, [(421, 2.000), (451, 2.196), (456, 2.188), (462, 2.193)]),
        lerpk(f, [(421, -0.15), (451, GY)]),
        D(lerpk(f, [(421, 55), (451, 4), (460, -6)])),
    )
    C.update(rain=0, rate=lambda f: 34 if f < 446 else 8, amp=0.16, flow=0.08, rock=1.8, fine=(2.14, -0.17, 0.62, 0.40, 0.003))
    C['level'] = lambda f: 0.002
    C['boots'] = lambda f: -0.038
    C['cam'] = lambda f: cam_(
        lin(f, [(421, (1.90, -0.52, 0.078)), (468, (1.925, -0.49, 0.074))]), (2.16, -0.13, 0.044), 50, 5.0, (2.18, GY, 0.04)
    )
elif SHOT == 13:
    C['duck'] = lambda f: (0.46, GY - 0.005, D(196))
    C.update(amp=0.035, rate=0, fine=(0.14, -0.15, 0.62, 0.34, 0.0024))
    C['level'] = lambda f: -0.002
    C['cam'] = lambda f: cam_((-0.34, -0.185, 0.050), (0.20, -0.140, 0.012), 70, 4.0, (0.02, -0.15, -0.002))
elif SHOT == 14:
    C['duck'] = lambda f: (
        lerpk(f, [(493, 0.13), (580, 0.10), (600, 0.103)]),
        GY - 0.01,
        D(lerpk(f, [(493, -78), (560, -128), (600, -134)])),
    )
    C.update(amp=0.05, rate=2.5, flow=0.02, rock=2.0, fine=(0.02, -0.15, 0.75, 0.34, 0.003))
    C['level'] = lambda f: -0.002
    C['duck2'] = lambda f: (
        lerpk(f, [(500, -0.36), (572, 0.018), (580, 0.012), (600, 0.016)]),
        lerpk(f, [(500, -0.115), (572, -0.165)]),
        D(lerpk(f, [(500, 12), (572, 24), (600, 33)])),
    )
    C['cam'] = lambda f: cam_(
        lin(f, [(493, (-0.40, -0.80, 0.130)), (600, (-0.31, -0.665, 0.118))]),
        lin(f, [(493, (0.135, -0.05, 0.085)), (600, (0.12, -0.06, 0.080))]),
        42,
        5.0,
        (0.10, GY, 0.03),
    )
if SHOT in (12, 13, 14) and not SAVED:
    C['hide_duck'] = True  # it is under the street


def val(k, f):
    v = C[k]
    return v(f) if callable(v) else v


LEVEL = lambda f: C['level'](f) if C['level'] else None

rw = np.random.RandomState(7)
COMP = []
for lam in np.geomspace(0.020, 0.17, 20):
    COMP.append(
        (2 * math.pi / lam, rw.normal(0, 0.62), 0.011 * lam * rw.uniform(0.7, 1.3), rw.uniform(0, 6.28), 0.10 + 0.55 * math.sqrt(lam))
    )


def waves(X, Y, f):
    t = f / 24.0
    fl = val('flow', f)
    a = val('amp', f)
    Z = np.zeros(np.broadcast(X, Y).shape)
    Xw = X + 0.008 * np.sin(31 * Y + 2.1 * t)
    Yw = Y + 0.006 * np.sin(23 * X - 1.7 * t)
    for k, th, am, ph, sp in COMP:
        Z += am * np.sin(k * (Xw * math.cos(th) + Yw * math.sin(th)) - k * (sp + fl * math.cos(th)) * t + ph)
    return Z * a


def surf(X, Y, f, lite=False):
    Z = LEVEL(f) + waves(X, Y, f)
    d = val('dip', f)
    if d:
        Z = Z - d * np.clip((X - 2.16) / 0.36, 0, 1) ** 1.6
    return Z


# impacts of rain on water
IMP = []


def make_impacts():
    r = np.random.RandomState(100 + SHOT)
    for f10 in range((A - 24) * 4, (B + 2) * 4):
        f = f10 / 4.0
        fx, fy, w, h, _ = val('fine', f)
        rt = val('rate', f)
        n = r.poisson(rt * w * 1.1 * (h + 0.35) / 96.0)
        for _ in range(n):
            x = fx + r.uniform(-0.55, 0.55) * w
            y = fy - h / 2 + r.uniform(0, h + 0.35)
            IMP.append((x, y, f, r.uniform(0.5, 1.5), r.randint(1 << 30)))
    if SHOT == 13:
        IMP.extend([(0.02, -0.15, 472.0, 2.4, 5), (0.10, -0.11, 486.5, 1.2, 6)])
    if SHOT == 12 and SAVED:
        IMP.append((2.246, -0.13, 451.0, 1.2, 9))
    if SHOT == 1:
        for x, y, fi, fo, rad in SPOTS:
            IMP.append((x, y, fi - 0.4, 1.0, int(abs(x) * 1e6)))


make_impacts()


def heights(xs, ys, f):
    X = xs[:, None]
    Y = ys[None, :]
    Z = surf(X, Y, f)
    fx, fy, w, h, dx = val('fine', f)
    for x, y, f0, am, sd in IMP:
        age = (f - f0) / 24.0
        if age <= 0 or age > 0.75 or y > 0:
            continue
        r0 = 0.23 * age
        Rm = r0 + 0.026
        i0, i1 = np.searchsorted(xs, (x - Rm, x + Rm))
        j0, j1 = np.searchsorted(ys, (y - Rm, y + Rm))
        if i1 - i0 < 3 or j1 - j0 < 3:
            continue
        rr = np.hypot(xs[i0:i1, None] - x, ys[None, j0:j1] - y)
        a = 0.0016 * am * math.exp(-age / 0.22) / (1 + r0 / 0.05)
        Z[i0:i1, j0:j1] += a * np.cos(2 * math.pi * (rr - r0) / 0.0125) * np.exp(-(((rr - r0) / 0.011) ** 2))
        if age < 0.06:
            Z[i0:i1, j0:j1] -= 0.004 * am * (1 - age / 0.06) * np.exp(-((rr / 0.006) ** 2))
    for fn in ('duck', 'duck2'):
        if C.get(fn) and not C.get('hide_duck'):
            x, y, _ = C[fn](f)
            rr = np.hypot(X - x, Y - y)
            Z += (
                0.0011
                * min(1, 0.25 + val('amp', f))
                * np.sin(2 * math.pi * rr / 0.028 - f * 0.9)
                * np.exp(-np.clip(rr - 0.04, 0, 9) / 0.05)
            )
    if SHOT in (11, 12) and f > BOOT_F:
        age = (f - BOOT_F) / 24.0
        rr = np.hypot((X - 2.385) / 1.3, Y + 0.135)
        r0 = 0.10 + 0.75 * age
        Z += 0.024 * math.exp(-age / 0.45) * np.cos(2 * math.pi * (rr - r0) / 0.11) * np.exp(-(((rr - r0) / 0.085) ** 2))
        Z -= 0.03 * math.exp(-age / 0.10) * np.exp(-((rr / 0.10) ** 2))
    return Z


# non-uniform grid, fine where the camera looks
def axis(c, w, d, lo, hi):
    a = list(np.arange(c - w / 2, c + w / 2 + d / 2, d))
    s = d
    x = a[-1]
    while x < hi:
        s = min(0.05, s * 1.14)
        x += s
        a.append(x)
    s = d
    x = a[0]
    pre = []
    while x > lo:
        s = min(0.05, s * 1.14)
        x -= s
        pre.append(x)
    return np.array(pre[::-1] + a)


WATER = None
if C['level']:
    fx, fy, w, h, d = val('fine', A)
    XS0 = axis(0.0, w, d, -4.0, 4.0)
    YS = np.unique(np.clip(axis(fy, h, d, -1.2, 0.02), -1.2, 0.02))
    nx, ny = len(XS0), len(YS)
    ii = np.arange((nx - 1) * ny).reshape(nx - 1, ny)[:, :-1].ravel()
    faces = np.stack([ii, ii + ny, ii + ny + 1, ii + 1], 1)
    me = bpy.data.meshes.new('water')
    me.vertices.add(nx * ny)
    me.loops.add(len(faces) * 4)
    me.polygons.add(len(faces))
    me.loops.foreach_set('vertex_index', faces.ravel().astype(np.int32))
    me.polygons.foreach_set('loop_start', np.arange(0, len(faces) * 4, 4, dtype=np.int32))
    me.materials.append(M_WATER)
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    WATER = put('water', me)
    WATER.cycles.use_motion_blur = False
    print('WATER', nx, ny)


def set_water(f):
    fx = val('fine', f)[0]
    q = round(fx / 0.02) * 0.02 if callable(C['fine']) else fx
    xs = np.clip(XS0 + q, -4.0, 2.62)
    Z = heights(xs, YS, f)
    fall = np.clip(xs - 2.53, 0, None)[:, None]
    if C['dip']:
        Z = Z - fall * 5.0
    XX = np.repeat(np.clip(xs, None, 2.60)[:, None], ny, 1)
    YY = np.repeat(YS[None, :], nx, 0)
    co = np.stack([XX, YY, Z], -1).astype(np.float32).ravel()
    WATER.data.vertices.foreach_set('co', co)
    WATER.data.update()


class Blob:
    def __init__(s, name, n, m, sub=1):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
        bm.verts.ensure_lookup_table()
        s.tv = np.array([v.co for v in bm.verts])
        tf = np.array([[v.index for v in f.verts] for f in bm.faces])
        bm.free()
        s.n = n
        k = len(s.tv)
        fs = (tf[None] + (np.arange(n) * k)[:, None, None]).reshape(-1, 3)
        me = bpy.data.meshes.new(name)
        me.vertices.add(n * k)
        me.loops.add(len(fs) * 3)
        me.polygons.add(len(fs))
        me.loops.foreach_set('vertex_index', fs.ravel().astype(np.int32))
        me.polygons.foreach_set('loop_start', np.arange(0, len(fs) * 3, 3, dtype=np.int32))
        me.materials.append(m)
        me.update(calc_edges=True)
        me.shade_smooth()
        s.o = put(name, me)
        s.o.cycles.use_motion_blur = False

    def set(s, P_, r, V=None, L=None):
        P_ = np.asarray(P_, float).reshape(-1, 3)[: s.n]
        k = len(P_)
        out = np.zeros((s.n, len(s.tv), 3))
        out[:, :, 2] = -0.79
        out[:, :, 0] = 3.2
        if k:
            r = np.asarray(r, float).reshape(-1)[:k]
            W = P_[:, None, :] + s.tv[None] * r[:, None, None]
            if V is not None:
                V = np.asarray(V, float).reshape(-1, 3)[:k]
                L = np.asarray(L, float).reshape(-1)[:k]
                d_ = V / np.maximum(1e-9, np.linalg.norm(V, axis=1))[:, None]
                W = W + (d_ @ s.tv.T)[:, :, None] * d_[:, None, :] * L[:, None, None]
            out[:k] = W
        s.o.data.vertices.foreach_set('co', out.astype(np.float32).ravel())
        s.o.data.update()


RAIN = Blob('rain', max(1, C['rain']), M_RAIN, 1) if C['rain'] else None
DROPS = Blob('drops', 1400, M_DROP, 2)
BUB = Blob('bub', C['bub'], M_FILM, 3) if C['bub'] else None


def set_rain(f):
    r = np.random.RandomState(9000 + f)
    (x0, x1), (y0, y1), (z0, z1) = val('rainbox', f)
    n = C['rain']
    cp = np.array(C['cam'](f)['p'])
    Pz = np.stack([r.uniform(x0, x1, n), r.uniform(y0, y1, n), r.uniform(z0, z1, n)], 1)
    keep = np.linalg.norm((Pz - cp) * (1, 1, 0.35), axis=1) > 0.24
    Pz = Pz[keep]
    n = len(Pz)
    RAIN.set(Pz, r.uniform(0.0005, 0.0011, n), np.tile([0.55, 0.1, -6.0], (n, 1)) + r.normal(0, 0.12, (n, 3)), r.uniform(0.035, 0.085, n))


def zsurf(x, y, f):
    g = zg(y)
    if LEVEL(f) is not None and y < 0:
        return max(g, LEVEL(f) - (val('dip', f) * max(0, min(1, (x - 2.16) / 0.36)) ** 1.6))
    return g + 0.002


G9 = 9.81


def set_drops(f):
    P_, R_, V_, L_ = [], [], [], []
    CP = C['cam'](f)['p']
    for x, y, f0, am, sd in IMP:
        age = (f - f0) / 24.0
        if age < 0 or age > 0.30:
            continue
        if math.dist((x, y), CP[:2]) < 0.27:
            continue
        r = np.random.RandomState(sd % (1 << 31))
        z0 = zsurf(x, y, f)
        wet_ = LEVEL(f) is not None and y < 0
        for _ in range(5):
            th = r.uniform(0, 6.28)
            v = np.array([math.cos(th), math.sin(th), 0]) * r.uniform(0.12, 0.45)
            v[2] = r.uniform(0.35, 1.05) * (0.75 + 0.25 * am)
            p = np.array([x, y, z0]) + v * age
            p[2] -= 0.5 * G9 * age * age
            vv = v.copy()
            vv[2] -= G9 * age
            if p[2] > z0 - 0.002:
                P_.append(p)
                R_.append(r.uniform(0.0005, 0.0013) * (0.8 + 0.2 * am))
                V_.append(vv)
                L_.append(np.linalg.norm(vv) / 48 * 0.10)
        if wet_ and 0.035 < age < 0.17:
            hgt = 0.013 * am * math.sin(math.pi * (age - 0.035) / 0.135)
            P_.append((x, y, z0 + hgt * 0.35))
            R_.append(0.0011 * (0.7 + 0.3 * am))
            V_.append((0, 0, 1))
            L_.append(hgt * 0.6)
    if SHOT == 1:
        for x, y, fi, fo, rad in SPOTS:
            if f in (fi - 2, fi - 1):
                P_.append((x, y, 0.012 if f == fi - 1 else 0.15))
                R_.append(0.0015)
                V_.append((0, 0, -1))
                L_.append(0.016)
    if SHOT == 2:
        burst(f, P_, R_, V_, L_)
    if SHOT == 13 and f < 472:
        P_.append((0.02, -0.15, 0.012 + (472 - f) / 24.0 * 1.6))
        R_.append(0.0017)
        V_.append((0, 0, -1))
        L_.append(0.004)
    DROPS.set(P_, R_, V_ or None, L_ or None)


HEAD = None
BURST_F = 110.0
BT = lambda f: 0.0262 * (1 - math.exp(-(f - BURST_F + 0.6) / 7.2))  # the burst runs fast, then nearly stops


def burst(f, P_, R_, V_, L_):
    if f < BURST_F:
        P_.append(HEAD + np.array((0, 0, 0.011)))
        R_.append(0.0034)
        V_.append((0, 0, -1))
        L_.append(0.0009)
        return
    t = BT(f)
    r = np.random.RandomState(44)
    for i in range(110):
        th = r.uniform(0, 6.28)
        el = r.uniform(0.25, 1.15)
        sp = r.uniform(0.35, 1.55) * (1.0 if i > 40 else 0.8)
        v = np.array([math.cos(th) * math.cos(el), math.sin(th) * math.cos(el), math.sin(el)]) * sp
        p = HEAD + v * t * np.array((1, 1, 1))
        p[2] -= 0.5 * G9 * t * t
        p += np.array([math.cos(th), math.sin(th), 0]) * 0.004
        vv = v.copy()
        vv[2] -= G9 * t
        P_.append(p)
        R_.append(r.uniform(0.0003, 0.0011) * (1 if i > 14 else 1.8))
        V_.append(vv)
        L_.append(0.0002)


SLOW = 0.80  # the water of shot 11 runs a little slower than life, so the eye can follow it


def crown_speeds():
    """How fast the water leaves the boots, all the way round: lobes, and the jets that rise from the rim."""
    r = np.random.RandomState(8)
    th = np.linspace(0, 2 * math.pi, 840, endpoint=False)
    nz = sum(r.uniform(0.3, 1.0) / k**0.4 * np.sin(k * th + r.uniform(0, 6.28)) for k in (2, 3, 5, 8, 13, 19)) / 2.6
    jet = np.zeros_like(th)
    at_ = []
    for k in range(38):
        a = k / 38 * 6.283 + r.uniform(-0.07, 0.07)
        w = r.uniform(0.014, 0.036)
        g = r.uniform(0.10, 0.55) * (1.25 if k % 6 == 0 else 1.0)
        d = (th - a + math.pi) % (2 * math.pi) - math.pi
        jet += g * np.exp(-((d / w) ** 2))
        at_.append(a % 6.283)
    return th, 0.86 * (1 + 0.36 * nz + 0.14 * np.cos(th - math.pi)), 1.80 * (1 + 0.36 * nz), jet, at_


def inside(x, y, z):
    return (z > -0.004) & ~((y > -0.004) & (z < 0.104)) & (x < 2.485)


class CrownSheet:
    """The sheet of water the boots throw up: one surface, worked out for every frame, with its own speed for the blur."""

    def __init__(s):
        s.o = put('crown', bpy.data.meshes.new('crown'))
        s.o.data.materials.append(M_FOAM)
        s.o.cycles.use_motion_blur = True
        s.sd = s.o.modifiers.new('sd', 'SOLIDIFY')
        s.sd.offset = 0.0
        s.sd.use_rim = True
        ss = s.o.modifiers.new('ss', 'SUBSURF')
        ss.levels = ss.render_levels = 1

    def set(s, t):
        me = s.o.data
        me.clear_geometry()
        s.o.hide_render = not 0 < t < 0.46
        if not 0 < t < 0.46:
            return
        th, vr0, vz0, jet, _ = crown_speeds()
        nt, nu, E_ = len(th), 46, 0.105
        te = np.linspace(0, 1, nu)[:, None] * min(t, E_)
        u = te / E_
        tp = t - te
        rim = np.clip(1 - u / 0.34, 0, 1) ** 2
        k = 1 - 0.56 * u
        vr, vz = vr0 * k * (1 + 0.30 * jet * rim), vz0 * k * (1 + 0.46 * jet * rim)
        g_ = np.clip(tp / 0.2, 0, 2)
        wob = (
            0.007
            * g_
            * (
                np.sin(9 * th + 7 * u + 1)
                + 0.7 * np.sin(17 * th - 11 * u)
                + 0.5 * np.sin(31 * th + 19 * u + 2)
                + 0.35 * np.sin(53 * th - 23 * u)
            )
        )
        c_, s_ = np.cos(th), np.sin(th)
        x = 2.375 + (0.125 + vr * tp + wob) * c_
        y = -0.135 + (0.088 + vr * tp + wob) * s_
        z = vz * tp - 0.5 * G9 * tp * tp + 0.3 * wob
        tear = (
            np.sin(11 * th + 9 * u + 4) * np.sin(7 * th - 13 * u)
            + 0.8 * np.sin(29 * th + 21 * u + 1)
            + 0.7 * np.sin(47 * th - 17 * u) * np.sin(5 * th + 2)
        ) / 1.6
        ok = inside(x, y, z) & (
            tear
            < 1.2
            - 1.75 * np.clip((t - 0.15) / 0.17, 0, 1.4) * (1 - 0.30 * u)
            + 0.9 * np.clip(jet, 0, 1) * rim * (1 - np.clip((t - 0.15) / 0.10, 0, 1))
        )
        vid = np.arange(nt * nu).reshape(nu, nt)
        q = np.stack([vid[:-1], vid[1:], np.roll(vid, -1, 1)[1:], np.roll(vid, -1, 1)[:-1]], -1).reshape(-1, 4)
        q = q[ok.ravel()[q].all(1)]
        use = np.unique(q)
        re = np.full(nt * nu, -1)
        re[use] = np.arange(len(use))
        co = np.stack([x, y, z], -1).reshape(-1, 3)[use]
        if not len(use):
            s.o.hide_render = True
            return
        me.from_pydata(co.tolist(), [], re[q].tolist())
        me.shade_smooth()
        vel = np.stack([vr * c_, vr * s_, vz - G9 * tp], -1).reshape(-1, 3)[use] * SLOW
        a = me.attributes.new('velocity', 'FLOAT_VECTOR', 'POINT')
        a.data.foreach_set('vector', vel.astype(np.float32).ravel())
        s.sd.thickness = mix(0.0046, 0.0016, min(1, t / 0.30))
        me.update()


def slam_drops():  # the drops that tear off its rim: one object each, moving, so the lens streaks them
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    me = bpy.data.meshes.new('thrown')
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.materials.append(M_FOAM)
    r = np.random.RandomState(77)
    fs = range(max(A, F0 - 2), min(B, F1 + 2) + 1)
    th_, vr0, vz0, jet, at_ = crown_speeds()
    for i in range(2400):
        a = (at_[i % len(at_)] + r.normal(0, 0.03)) if i % 10 < 7 else r.uniform(0, 6.283)
        q = int(a / 6.2832 * len(th_)) % len(th_)
        over = 1.0 + r.normal(0, 0.05) + r.exponential(0.10)
        j = jet[q]
        v = np.array([math.cos(a), math.sin(a), 0]) * vr0[q] * (1 + 0.30 * j) * over
        v[2] = vz0[q] * (1 + 0.46 * j) * over * r.uniform(0.82, 1.06)
        v += r.normal(0, 0.10, 3)
        p0 = np.array([2.375 + 0.125 * math.cos(a), -0.135 + 0.088 * math.sin(a), 0.0])
        t0 = r.uniform(0.0, 0.05)
        born = r.uniform(0.01, 0.13)
        rad = min(0.0048, float(np.exp(r.normal(math.log(0.0012), 0.60))))
        o = bpy.data.objects.new('thrown', me)
        sc.collection.objects.link(o)
        o.scale = (rad,) * 3
        dead = None
        for f in fs:
            tt = ((f - BOOT_F + 0.9) / 24.0) * SLOW - t0
            tc = max(0.0, tt)
            p = p0 + v * tc
            p[2] -= 0.5 * G9 * tc * tc
            if tt <= born:
                p = p0 - (0, 0, 0.05)
            if dead is not None:
                p = dead
            elif tt > born and not inside(*p):
                dead = p = np.array([min(p[0], 2.7), p[1], -0.05])
            o.location = p
            o.keyframe_insert('location', frame=f)
        for fc in o.animation_data.action.fcurves if hasattr(o.animation_data.action, 'fcurves') else []:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
    print('THROWN', round(time.time() - T0, 1), flush=True)


if SHOT == 11:
    slam_drops()


# a liquid sheet: particles joined into one surface (points to volume to mesh)
class Splash:
    def __init__(s, voxel):
        me = bpy.data.meshes.new('splash')
        s.o = put('splash', me)
        s.o.cycles.use_motion_blur = SHOT == 11
        ng = bpy.data.node_groups.new('ptsvol', 'GeometryNodeTree')
        ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
        ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        N, L = ng.nodes, ng.links
        gi, go = N.new('NodeGroupInput'), N.new('NodeGroupOutput')
        at = N.new('GeometryNodeInputNamedAttribute')
        at.data_type = 'FLOAT'
        at.inputs['Name'].default_value = 'rad'
        av = [x for x in at.outputs if x.enabled and x.type == 'VALUE'][0]
        m2 = N.new('GeometryNodeMeshToPoints')
        L.new(gi.outputs[0], m2.inputs['Mesh'])
        L.new(av, m2.inputs['Radius'])
        pv = N.new('GeometryNodePointsToVolume')
        L.new(m2.outputs[0], pv.inputs['Points'])
        L.new(av, pv.inputs['Radius'])

        def mode(nd, prop, label):
            if hasattr(nd, 'resolution_mode'):
                nd.resolution_mode = prop
            else:
                nd.inputs['Resolution Mode'].default_value = label

        mode(pv, 'VOXEL_SIZE', 'Size')
        pv.inputs['Voxel Size'].default_value = voxel
        pv.inputs['Density'].default_value = 1.0
        vm = N.new('GeometryNodeVolumeToMesh')
        L.new(pv.outputs[0], vm.inputs['Volume'])
        vm.inputs['Threshold'].default_value = 0.15
        ss = N.new('GeometryNodeSetShadeSmooth')
        L.new(vm.outputs[0], ss.inputs[0])
        sm_ = N.new('GeometryNodeSetMaterial')
        L.new(ss.outputs[0], sm_.inputs[0])
        sm_.inputs['Material'].default_value = M_DROP
        last = sm_.outputs[0]
        if SHOT == 11:  # the surface changes every frame, so its blur comes from the speed of the nearest particle
            va = N.new('GeometryNodeInputNamedAttribute')
            va.data_type = 'FLOAT_VECTOR'
            va.inputs['Name'].default_value = 'vel'
            vv_ = [x for x in va.outputs if x.enabled and x.type == 'VECTOR'][0]
            sn = N.new('GeometryNodeSampleNearest')
            sn.domain = 'POINT'
            L.new(m2.outputs[0], sn.inputs['Geometry'])
            si = N.new('GeometryNodeSampleIndex')
            si.data_type = 'FLOAT_VECTOR'
            si.domain = 'POINT'
            L.new(m2.outputs[0], si.inputs['Geometry'])
            L.new(vv_, [x for x in si.inputs if x.enabled and x.type == 'VECTOR'][0])
            L.new(sn.outputs['Index'], si.inputs['Index'])
            st = N.new('GeometryNodeStoreNamedAttribute')
            st.data_type = 'FLOAT_VECTOR'
            st.domain = 'POINT'
            st.inputs['Name'].default_value = 'velocity'
            L.new(last, st.inputs['Geometry'])
            L.new([x for x in si.outputs if x.enabled][0], [x for x in st.inputs if x.enabled and x.type == 'VECTOR'][0])
            last = st.outputs[0]
        L.new(last, go.inputs[0])
        md = s.o.modifiers.new('v', 'NODES')
        md.node_group = ng
        sm2 = s.o.modifiers.new('sm', 'SMOOTH')
        sm2.factor = 0.5
        sm2.iterations = 10

    def set(s, P_, r, V_=None):
        me = s.o.data
        me.clear_geometry()
        n = len(P_)
        s.o.hide_render = n == 0
        if not n:
            return
        me.vertices.add(n)
        me.vertices.foreach_set('co', P_.astype(np.float32).ravel())
        a = me.attributes.new('rad', 'FLOAT', 'POINT')
        a.data.foreach_set('value', r.astype(np.float32))
        if V_ is not None:
            a = me.attributes.new('vel', 'FLOAT_VECTOR', 'POINT')
            a.data.foreach_set('vector', V_.astype(np.float32).ravel())
        me.update()


CROWN = Splash(0.00020) if SHOT == 2 else (CrownSheet() if SHOT == 11 else None)


def sheet(t, c, nth, ns, ax, ay, vr, vz, emit, rad, seed, front, life, subs=1, dt=0.0, jitter=0.05, sigma=0.45, lobe=0.28, fing=0.0):
    r = np.random.RandomState(seed)
    th = np.linspace(0, 2 * math.pi, nth, endpoint=False)
    nz = sum(r.uniform(0.3, 1.0) / k**0.4 * np.sin(k * th + r.uniform(0, 6.28)) for k in (2, 3, 5, 8, 13, 19, 27)) / 2.6
    vrr = vr * (1 + lobe * nz + front * np.cos(th - math.pi))
    vzz = vz * (1 + (lobe + 0.04) * nz)
    nf = sum(r.uniform(0.5, 1.0) * np.sin(k_ * th + r.uniform(0, 6.28)) for k_ in (29, 37, 47, 61, 83)) / 2.2 if fing else 0.0 * th
    vrr = vrr * (1 + 0.16 * fing * nf)
    vzz = vzz * (1 + 0.22 * fing * nf)
    u = np.linspace(0, 1, ns)[:, None]
    dl = emit * u + r.uniform(0, emit / ns, (ns, nth))
    k = 1 - 0.62 * u
    jv = r.normal(0, 1, (ns, nth, 3)) * jitter * vr
    size = np.exp(r.normal(-0.5 * sigma**2, sigma, (ns, nth)))
    out, rad_, vel_ = [], [], []
    for q in range(subs):
        tt = t - dl - q * dt
        tp = np.clip(tt, 0, 9)
        x = c[0] + ax * np.cos(th) + vrr * k * np.cos(th) * tp
        y = c[1] + ay * np.sin(th) + vrr * k * np.sin(th) * tp
        z = c[2] + vzz * k * tp - 4.9 * tp * tp
        P_ = np.stack([x, y, z], -1) + jv * tp[:, :, None]
        rr = rad * size * np.clip(1.2 - t / life, 0.22, 1.0) * (1.15 - 0.3 * u) * (1 - 0.09 * q)
        ok = (tt > 0) & (nf[None, :] > fing * (-0.05 - 2.2 * u)) if fing else tt > 0
        out.append(P_[ok])
        rad_.append(rr[ok])
        vel_.append(
            (
                np.stack(
                    [np.broadcast_to(vrr * k * np.cos(th), tp.shape), np.broadcast_to(vrr * k * np.sin(th), tp.shape), vzz * k - 9.8 * tp],
                    -1,
                )
                + jv
            )[ok]
        )
    return np.concatenate(out), np.concatenate(rad_), np.concatenate(vel_)


def set_crown(f):
    if SHOT == 2:
        if f < BURST_F:
            CROWN.set(np.zeros((0, 3)), np.zeros(0))
            return
        t = BT(f)
        P_, rr, _ = sheet(
            t,
            HEAD + np.array((0, 0, -0.004)),
            560,
            44,
            0.0035,
            0.0035,
            0.46,
            0.80,
            0.016,
            0.00054,
            5,
            0.05,
            0.085,
            jitter=0.012,
            sigma=0.12,
        )
        ok = P_[:, 2] > HEAD[2] - 0.02 - 12 * np.hypot(P_[:, 0] - HEAD[0], P_[:, 1] - HEAD[1]) ** 1.2
        CROWN.set(P_[ok], rr[ok])
    else:
        CROWN.set((f - BOOT_F + 0.9) / 24.0 * SLOW)


def set_bub(f):
    r = np.random.RandomState(31)
    n = C['bub']
    fx, fy, w, h, _ = val('fine', f)
    P_, R_ = [], []
    for i in range(n):
        v = val('flow', f) * r.uniform(0.6, 1.0)
        x = r.uniform(0, 1) * w + v * f / 24.0
        x = fx - w / 2 + (x - fx + 50 * w) % w
        y = r.uniform(-0.24, -0.03)
        rad = r.uniform(0.0022, 0.0062)
        Z = float(surf(np.array([[x]]), np.array([[y]]), f)[0, 0])
        P_.append((x, y, Z + rad * 0.25))
        R_.append(rad)
    BUB.set(P_, R_)


# ------------------------------------------------------------------ duck(s), boots
def droplets(me, n, seed):
    r = random.Random(seed)
    ps = [p for p in me.polygons if p.center.z > 0.028 and p.normal.z > -0.2]
    w_ = [p.area for p in ps]
    vs, fs = [], []
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    bm.verts.ensure_lookup_table()
    tv = [v.co.copy() for v in bm.verts]
    tf = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    for p in r.choices(ps, w_, k=n):
        rad = r.choice((0.0004, 0.0005, 0.0007, 0.0009, 0.0013)) * r.uniform(0.8, 1.2)
        q = p.normal.to_track_quat('Z', 'Y')
        b0 = len(vs)
        for v in tv:
            vs.append(p.center + q @ Vector((v.x * rad, v.y * rad, v.z * rad * 0.55)) + p.normal * rad * 0.15)
        fs += [[i + b0 for i in f] for f in tf]
    m = bpy.data.meshes.new('wetdrops')
    m.from_pydata(vs, [], fs)
    m.shade_smooth()
    m.materials.append(M_DROP)
    return m


DUCK = put('duck', ME_DUCK)
HV = max(ME_DUCK.vertices, key=lambda v: v.co.z).co.copy()
if SHOT != 1:
    ME_WD = droplets(ME_DUCK, 420 if SHOT < 13 else 160, 4)
    wd = put('wetdrops', ME_WD)
    wd.parent = DUCK
DUCK2 = None
if C['duck2']:
    DUCK2 = put('duck2', ME_DUCK.copy())
    DUCK2.scale = (0.62,) * 3
BOOTS = []
if C['boots']:
    for me_, y_ in ((ME_BOOTL, -0.185), (ME_BOOTR, -0.088)):
        b_ = put('boot', me_)
        BOOTS.append((b_, y_))
        co_ = np.array([v.co for v in me_.vertices])
        zt = co_[:, 2].max()
        rim = co_[(co_[:, 2] > zt - 0.05) & (co_[:, 2] < zt - 0.012)]
        rl, rh = rim.min(0), rim.max(0)
        rx = float(min(rh[0] - rl[0], rh[1] - rl[1])) / 2
        print('RIM', zt, rl, rh, rx, flush=True)
        bpy.ops.mesh.primitive_cone_add(
            radius1=0.74 * rx,
            radius2=1.12 * rx,
            depth=0.7,
            location=((rl[0] + rh[0]) / 2, (rl[1] + rh[1]) / 2, zt - 0.09 + 0.35),
            vertices=96,
        )
        l_ = bpy.context.active_object
        l_.data.materials.append(M_CLOTH)
        l_.data.shade_smooth()
        l_.parent = b_


def pose(o, fn, f, scale=1.0, key=True):
    x, y, yaw = fn(f)
    pit = C['pitch'](f) if C.get('pitch') else 0.0
    rol = 0.0
    g = zg(y) + 0.003
    if LEVEL(f) is not None:
        dr = C['draft'] * scale
        q = np.array([-0.03, 0.0, 0.03]) * scale
        Zx = waves((x + q)[:, None], np.array([[y]]), f)[:, 0]
        Zy = waves(np.array([[x]]), (y + q)[None, :], f)[0]
        lv = LEVEL(f) - val('dip', f) * max(0.0, min(1, (x - 2.16) / 0.36)) ** 1.6
        zf = lv + float(Zx.mean() + Zy.mean()) * 0.5 - dr
        z = max(g, zf)
        k = min(1.0, max(0.0, (zf - g) / 0.004))
        rk = C['rock']
        sx = float(Zx[2] - Zx[0]) / (q[2] - q[0]) * rk
        sy = float(Zy[2] - Zy[0]) / (q[2] - q[0]) * rk
        wob = 0.02 * rk * math.sin(f * 0.43 + scale * 3) + 0.013 * rk * math.sin(f * 0.71)
        c_, s_ = math.cos(yaw), math.sin(yaw)
        pit += k * (-(sx * c_ + sy * s_) + wob * 0.7)
        rol += k * ((-sx * s_ + sy * c_) + wob)
    else:
        z = g
    if C.get('hop') and o is DUCK:
        z += C['hop'](f)
    o.location = (x, y, z)
    o.rotation_euler = (rol, pit, yaw)
    if key:
        o.keyframe_insert('location', frame=f)
        o.keyframe_insert('rotation_euler', frame=f)


for f in range(F0 - 2, F1 + 3):
    pose(DUCK, C['duck'], f)
    if DUCK2:
        pose(DUCK2, C['duck2'], f, 0.62)
    for b_, y_ in BOOTS:
        b_.location = (2.385, y_, val('boots', f) + (0.0 if y_ < -0.1 else 0.0015))
        b_.keyframe_insert('location', frame=f)
if C.get('hide_duck'):
    DUCK.hide_render = True
    wd.hide_render = True
pose(DUCK, C['duck'], F0, key=False)
HEAD = np.array(Matrix.LocRotScale(DUCK.location, DUCK.rotation_euler, None) @ HV)

# ------------------------------------------------------------------ light
ENV = {
    'noon': ('pretville_street', 1.15, (1.0, 0.97, 0.92), 40),
    'storm': ('urban_street_02', 0.92, (0.50, 0.66, 0.92), 0),
    'break': ('urban_street_02', 0.62, (0.60, 0.68, 0.86), 0),
    'gold': ('venice_sunset', 1.4, (1.0, 0.74, 0.46), 150),
}[ACT]
w_ = bpy.data.worlds.new('w')
sc.world = w_
w_.use_nodes = True
g = Gr(w_.node_tree)
GAZ = -13


def env_rot(name, az):  # turn the sky so that its own sun stands where the sun lamp does
    im = img(name)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[:, :, :3].sum(2)
    k = np.ones(9) / 9
    b = np.apply_along_axis(lambda r: np.convolve(r, k, 'same'), 1, a[:, :])
    y, x = np.unravel_index(b.argmax(), b.shape)
    phi = (0.5 - (x + 0.5) / w) * 2 * math.pi
    print('ENV', name, w, h, 'sun at', round(math.degrees(phi)), 'height', round((y + 0.5) / h * 180 - 90), flush=True)
    return phi - D(az)


ROT = env_rot(ENV[0], 205) if ACT == 'noon' else (env_rot(ENV[0], GAZ) if ACT == 'gold' else 0.0)
mp = g.n('ShaderNodeMapping', Vector=g.n('ShaderNodeTexCoord').outputs['Generated'], Rotation=(0, 0, ROT)).outputs[0]
BG = g.n(
    'ShaderNodeBackground',
    Color=g.mixc(1.0, g.n('ShaderNodeTexEnvironment', {'image': img(ENV[0])}, _0=mp).outputs[0], ENV[2] + (1,), 'MULTIPLY'),
    Strength=ENV[1],
)
g.n('ShaderNodeOutputWorld', Surface=BG.outputs[0])


def sun(name, az, el, e, col, ang):
    l = bpy.data.lights.new(name, 'SUN')
    l.energy = e
    l.color = col
    l.angle = D(ang)
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    d_ = Vector((math.cos(D(az)) * math.cos(D(el)), math.sin(D(az)) * math.cos(D(el)), math.sin(D(el))))
    o.rotation_euler = d_.to_track_quat('Z', 'Y').to_euler()
    return l


def area(name, loc, tgt, size, e, col):
    l = bpy.data.lights.new(name, 'AREA')
    l.shape = 'RECTANGLE'
    l.size, l.size_y = size
    l.energy = e
    l.color = col
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    o.visible_camera = False
    return l


EXPO = {'noon': -1.55, 'storm': 0.8, 'break': 0.30, 'gold': 0.35}[ACT]
if ACT == 'noon':
    S_ = sun('sun', 205, 62, 6.0, (1.0, 0.95, 0.86), 0.6)
    for f, e, b_ in ((58, 6.0, 1.15), (98, 0.2, 0.50), (108, 0.1, 0.42)):
        S_.energy = e
        S_.keyframe_insert('energy', frame=f)
        BG.inputs['Strength'].default_value = b_
        BG.inputs['Strength'].keyframe_insert('default_value', frame=f)
elif ACT == 'storm':
    area('rim', (2.6, 2.2, 2.6), (1.0, -0.13, 0.0), (7.0, 2.6), 150, (0.72, 0.84, 1.0))
    area('rim2', (-2.2, 1.6, 2.4), (0.4, -0.13, 0.0), (5.5, 2.4), 70, (0.70, 0.82, 1.0))
elif ACT == 'break':
    S_ = sun('sun', 203, 24, 0.0, (1.0, 0.72, 0.40), 1.0)
    for f, e, b_ in ((424, 0.0, 0.66), (458, 2.5, 0.72)):
        S_.energy = e
        S_.keyframe_insert('energy', frame=f)
        BG.inputs['Strength'].default_value = b_
        BG.inputs['Strength'].keyframe_insert('default_value', frame=f)
else:
    sun('sun', GAZ, 11, 9.0, (1.0, 0.62, 0.28), 0.8)
if SHOT in (8, 10):
    EXPO = {8: 0.9, 10: 1.15}[SHOT]
if SHOT == 13:
    EXPO = -1.25
if SHOT == 14:
    EXPO = -0.35

# ------------------------------------------------------------------ camera
cd = bpy.data.cameras.new('cam')
CAM = bpy.data.objects.new('cam', cd)
sc.collection.objects.link(CAM)
sc.camera = CAM
cd.sensor_width = 36
cd.dof.use_dof = True
cd.dof.aperture_blades = 7
cd.clip_start = 0.005
for f in range(F0 - 2, F1 + 3):
    c = C['cam'](f)
    p = Vector(c['p'])
    t_ = Vector(c['t'])
    d_ = t_ - p
    CAM.location = p
    e_ = (d_.to_track_quat('-Z', 'Y') @ Euler((0, 0, c['roll'])).to_quaternion()).to_euler('XYZ', CAM.rotation_euler)
    CAM.rotation_euler = e_
    fo = (
        Vector(c['focus'])
        if c['focus']
        else Vector(DUCK.location) * 0 + Vector(C['duck'](f)[:2] + ((LEVEL(f) if LEVEL(f) is not None else -0.04) + 0.035,))
    )
    cd.lens = c['lens']
    cd.dof.aperture_fstop = c['fstop'] * (1.8 if SHOT != 1 else 1.4)
    cd.dof.focus_distance = max(0.05, (fo - p).dot(d_.normalized()) - (0.026 if not c['focus'] else 0))
    for path in ('location', 'rotation_euler'):
        CAM.keyframe_insert(path, frame=f)
    cd.keyframe_insert('lens', frame=f)
    cd.dof.keyframe_insert('focus_distance', frame=f)


# ------------------------------------------------------------------ per frame meshes
def on_frame(s, dg=None):
    if abs(s.frame_subframe) > 1e-4:
        return
    f = s.frame_current
    if not A - 3 <= f <= B + 3:
        return
    if WATER:
        set_water(f)
    if RAIN:
        set_rain(f)
    set_drops(f)
    if BUB:
        set_bub(f)
    if CROWN:
        set_crown(f)


bpy.app.handlers.frame_change_post.append(on_frame)

# ------------------------------------------------------------------ render
sc.render.engine = 'CYCLES'
c = sc.cycles
c.use_adaptive_sampling = True
c.adaptive_threshold = 0.015
c.use_denoising = True
c.denoiser = 'OPENIMAGEDENOISE'
c.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
c.max_bounces = 10
c.diffuse_bounces = 3
c.glossy_bounces = 5
c.transmission_bounces = 8
c.transparent_max_bounces = 16
c.caustics_reflective = False
c.caustics_refractive = False
c.sample_clamp_indirect = 5.0
c.sample_clamp_direct = 30.0
sc.render.use_motion_blur = True
sc.render.motion_blur_shutter = 0.28 if SHOT == 11 else 0.42
sc.render.use_persistent_data = True
sc.render.fps = 24
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = 100
sc.view_settings.view_transform = 'AgX'
for lk in ('AgX - Medium High Contrast', 'Medium High Contrast', 'AgX - Punchy'):
    try:
        sc.view_settings.look = lk
        break
    except TypeError:
        pass
sc.view_settings.exposure = EXPO
sc.frame_set(F0)
if F0 == F1:
    os.makedirs('out', exist_ok=True)
    with open('out/scene_%04d.json' % F0, 'w') as fh:
        json.dump(scene_numbers(), fh)
TR = [time.time()]


def rpost(s, *a):
    print('FRAME', s.frame_current, 'at', round(time.time() - T0, 1), flush=True)


bpy.app.handlers.render_post.append(rpost)


def rdone(s, *a):
    fs = sorted(glob.glob('out/frame_*.png'))
    ff = shutil.which('ffmpeg')
    print('DONE', len(fs), 'frames; ffmpeg', ff, flush=True)
    if len(fs) < 6 or not ff:
        return
    enc = subprocess.run([ff, '-hide_banner', '-encoders'], capture_output=True, text=True).stdout
    a = (
        ['-c:v', 'libx264', '-preset', 'medium', '-crf', '6', '-pix_fmt', 'yuv444p']
        if 'libx264 ' in enc
        else ['-c:v', 'ffv1', '-level', '3', '-g', '1', '-slices', '16', '-pix_fmt', 'yuv422p10le']
    )
    r = subprocess.run(
        [
            ff,
            '-y',
            '-v',
            'error',
            '-framerate',
            '24',
            '-start_number',
            str(F0),
            '-i',
            'out/frame_%04d.png',
            *a,
            'out/part_%04d_%04d.mkv' % (F0, F1),
        ],
        capture_output=True,
        text=True,
    )
    print('ENCODE', a[1], r.returncode, r.stderr[-500:], flush=True)
    if r.returncode == 0:
        for p in fs:
            os.remove(p)


bpy.app.handlers.render_complete.append(rdone)
print('BUILT shot', SHOT, 'frames', F0, F1, 'objects', len(bpy.data.objects), 'in', round(time.time() - T0, 1), 's', flush=True)
