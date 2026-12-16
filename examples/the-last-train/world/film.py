# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "The Last Train": one script, nine shots, 624 frames at 24 a second. Runs on kit.blend (op blender.render).
# Metres; x runs along the platform (the train comes in from +x and runs towards -x), y across it (the platform edge
# is y = 0, the platform is y > 0, the track y < 0), z up from the platform's top. Where the train is on every frame,
# its doors and the rat come from bake.py through bake.json; this file builds the station and the train in code and
# draws what the bake says.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
BK = json.load(open(P('bake.json')))  # the train, its doors and the rat, as bake.py worked them out
NB = BK['frames']
TR = PR['train']
LEN = TR['length']
ABOARD = BK['aboard']
print('NOTE grip', BK['grip'], 'stops at', BK['x_stop'], 'door', BK['near_door'], 'aboard', ABOARD, flush=True)

TRACK_Y = -1.5     # the middle of the track; the carriage is 2.8 m wide, its side 0.1 m off the platform edge
HALF = 1.4
RAIL_Z = -1.0      # the top of the rails, a metre under the platform
GAUGE = 1.435


def bk(k, f):
    a = BK[k]
    f = min(max(f - 1, 0.0), NB - 1.001)
    i = int(f)
    return a[i] + (a[i + 1] - a[i]) * (f - i)


def front(f):
    return bk('front', f)


def door(f):
    return bk('door', f)


def ratp(f):
    """The rat on frame f: x, y, z and what it is doing (bun, walk, wait, dash, stop, jump, aboard)."""
    a = BK['rat']
    f = min(max(f - 1, 0.0), NB - 1.001)
    i = int(f)
    u = f - i
    return [a[i][k] + (a[i + 1][k] - a[i][k]) * u for k in range(3)] + [a[min(i + 1, NB - 1)][3] if u > 0.5 else a[i][3]]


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


# ------------------------------------------------------------------ materials
def tmat(name, tex, scale, tint=(1, 1, 1), val=1.0, bump=1.0, wet=0.5, proj=0.2):
    """A scanned texture, box-projected in object space; wet darkens it and makes it glossy."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': proj}, _0=mp).outputs[0]

    c = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Value=val * (1 - 0.45 * wet)).outputs[0], tint + (1,), 'MULTIPLY')
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=t('_nor')).outputs[0]
    ro = g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1] if 'tex_' + tex + '_arm' in bpy.data.images else 0.8
    ro = g.math('MULTIPLY', ro, 1 - 0.7 * wet)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm).outputs[0])
    return m


def simple(name, col, rough, metal=0.0, coat=0.0, **k):
    m, g = mat(name)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Roughness=rough, Metallic=metal, Coat_Weight=coat, **k).outputs[0])
    return m


def glow(name, col, strength):
    m, g = mat(name)
    em = g.n('ShaderNodeEmission', Color=col + (1,), Strength=strength)
    g.out(em.outputs[0])
    return m, em


def platm():
    """The platform: worn concrete soaked by the rain, puddles that shiver, a yellow line along the edge, and the
    stretch where the line is worn away: where the rear door always stops and people have stood for years."""
    m, g = mat('platform')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sep = g.n('ShaderNodeSeparateXYZ', Vector=tc)
    x, y = sep.outputs[0], sep.outputs[1]
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / 1.4,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img('concrete_floor_worn_001' + k), 'projection': 'BOX', 'projection_blend': 0.2}, _0=mp).outputs[0]

    base = g.mixc(1.0, t('_diff'), (0.62, 0.6, 0.58, 1), 'MULTIPLY')
    # the coping stones along the edge: paler, in slabs
    cop = g.math('LESS_THAN', y, 0.46)
    joint = g.math('LESS_THAN', g.math('PINGPONG', x, 0.45), 0.006)
    base = g.mixc(g.math('MULTIPLY', cop, 0.55), base, g.mixc(1.0, base, (1.35, 1.32, 1.25, 1), 'MULTIPLY'))
    base = g.mixc(g.math('MULTIPLY', g.math('MULTIPLY', cop, joint), 0.7), base, (0.02, 0.02, 0.02, 1))
    # the yellow line, worn through where the doors stop
    line = g.math('MULTIPLY', g.sstep(y, 0.545, 0.556), g.math('SUBTRACT', 1.0, g.sstep(y, 0.644, 0.655)))
    wn = g.noise(tc, 9.0, 4.0, 0.6)
    worn = g.math('MULTIPLY', g.n('ShaderNodeMath', {'operation': 'EXPONENT'}, _0=g.math('MULTIPLY', g.math('MULTIPLY', x, x), -1.6)).outputs[0], 1.25)
    keep = g.sstep(g.math('SUBTRACT', wn, g.math('MULTIPLY', worn, 0.5)), 0.28, 0.36)
    lum = g.n('ShaderNodeRGBToBW', Color=t('_diff')).outputs[0]
    yel = g.mixc(1.0, (0.95, 0.66, 0.04, 1), g.mixc(1.0, (1, 1, 1, 1), g.n('ShaderNodeCombineColor', Red=lum, Green=lum, Blue=lum).outputs[0], 'MULTIPLY'), 'MULTIPLY')
    base = g.mixc(g.math('MULTIPLY', line, keep), base, yel)
    # the scuffed patch where the feet stand by the door: darker, polished smooth
    scuff = g.math('MULTIPLY', g.math('MINIMUM', worn, 1.0), g.math('SUBTRACT', 1.0, g.sstep(y, 0.5, 1.2)))
    base = g.mixc(g.math('MULTIPLY', scuff, 0.35), base, g.mixc(1.0, base, (0.55, 0.53, 0.5, 1), 'MULTIPLY'))
    # puddles in the hollows; rain shivers their surface
    pn = g.noise(g.n('ShaderNodeMapping', Vector=tc, Scale=(0.32, 0.55, 1)).outputs[0], 1.0, 3.0, 0.55)
    pud = g.math('MAXIMUM', g.sstep(pn, 0.56, 0.6), g.math('MULTIPLY', scuff, 0.6))
    rt = g.n('ShaderNodeValue')
    rt.label = 'time'
    rip = g.n('ShaderNodeTexNoise', {'noise_dimensions': '4D'}, Vector=tc, W=rt.outputs[0], Scale=55.0, Detail=1.0).outputs[0]
    ro = g.math('MULTIPLY', g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1], 0.42)
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=pud, A=ro, B=0.03).outputs[0]
    base = g.mixc(g.math('MULTIPLY', pud, 0.6), base, g.mixc(1.0, base, (0.45, 0.45, 0.47, 1), 'MULTIPLY'))
    nm = g.n('ShaderNodeNormalMap', Strength=g.math('SUBTRACT', 1.0, pud), Color=t('_nor')).outputs[0]
    nm = g.bump(g.math('MULTIPLY', rip, pud), 0.0015, 0.5, nm)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=base, Roughness=ro, Normal=nm).outputs[0])
    return m, rt


def paintm(name, col, rough=0.22):
    """Train paint, wet: a clear coat full of the station's lights."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    dirt = g.noise(tc, 3.0, 4.0, 0.6)
    c = g.mixc(g.math('MULTIPLY', g.sstep(dirt, 0.45, 0.75), 0.4), col + (1,), tuple(v * 0.55 for v in col) + (1,))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=rough, Metallic=0.15, Coat_Weight=1.0, Coat_Roughness=0.05).outputs[0])
    return m


def glassm(name, tint=(0.92, 0.95, 0.93)):
    """Window glass: see-through, a reflection at a glance, and no shadow, so the carriage's light falls out of it."""
    m, g = mat(name)
    fr = g.n('ShaderNodeFresnel', IOR=1.52).outputs[0]
    tr = g.n('ShaderNodeBsdfTransparent', Color=tint + (1,)).outputs[0]
    gl = g.n('ShaderNodeBsdfGlossy', Color=(1, 1, 1, 1), Roughness=0.03).outputs[0]
    sh = g.n('ShaderNodeMixShader', Fac=g.math('ADD', g.math('MULTIPLY', fr, 0.85), 0.05), _1=tr, _2=gl).outputs[0]
    lp = g.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    g.out(g.n('ShaderNodeMixShader', Fac=lp, _1=sh, _2=tr).outputs[0])
    return m


def rainm():
    """A falling drop, drawn as the streak it makes in a 1/50 s exposure: mostly clear, it catches the lamps."""
    m, g = mat('rain')
    tr = g.n('ShaderNodeBsdfTransparent', Color=(1, 1, 1, 1)).outputs[0]
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.85, 0.88, 0.92, 1), Roughness=0.2, IOR=1.33, Transmission_Weight=0.5).outputs[0]
    sh = g.n('ShaderNodeMixShader', Fac=0.42, _1=tr, _2=b).outputs[0]
    lp = g.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    g.out(g.n('ShaderNodeMixShader', Fac=lp, _1=sh, _2=tr).outputs[0])
    return m


def hazem(dens):
    """The wet air: a thin scatter that shows the lamps' and the headlamps' light falling through the rain."""
    m, g = mat('haze')
    sc_ = g.n('ShaderNodeVolumeScatter', Color=(0.8, 0.84, 0.9, 1), Density=dens, Anisotropy=0.45).outputs[0]
    g.n('ShaderNodeOutputMaterial', Volume=sc_)
    return m


M_PLAT, PTIME = platm()
M_FACE = tmat('face', 'concrete', 1.2, (0.55, 0.55, 0.55), 0.8, 1.0, 0.7)
M_BALLAST = tmat('ballast', 'rocky_gravel', 0.45, (0.5, 0.5, 0.5), 0.7, 1.4, 0.6)
M_SLEEPER = tmat('sleeper', 'concrete', 0.7, (0.6, 0.58, 0.56), 0.8, 1.0, 0.6)
M_RUST = tmat('rail', 'rusty_metal_02', 0.4, (0.7, 0.6, 0.55), 0.9, 1.0, 0.5)
M_LEAF = tmat('leaves', 'dry_decay_leaves', 0.8, (0.7, 0.65, 0.55), 0.9, 1.0, 0.8)
M_TOP = simple('railtop', (0.62, 0.62, 0.64), 0.12, 1.0)
M_GREEN = paintm('paint', (0.03, 0.17, 0.12))
M_CREAM = paintm('cream', (0.78, 0.72, 0.56))
M_DOOR = paintm('door', (0.92, 0.48, 0.04), 0.25)
M_BLACK = simple('rubber', (0.012, 0.012, 0.012), 0.45)
M_UNDER = simple('under', (0.03, 0.028, 0.026), 0.6, 0.3)
M_STEEL = simple('steel', (0.45, 0.44, 0.42), 0.3, 1.0)
M_GLASS = glassm('glass')
M_FLOOR = simple('floor', (0.06, 0.065, 0.07), 0.75)
M_CEIL = simple('ceiling', (0.82, 0.8, 0.74), 0.6)
M_WALLIN = simple('wallin', (0.72, 0.7, 0.64), 0.5)
M_SEAT = simple('seat', (0.32, 0.05, 0.06), 0.8)
M_POLE = simple('pole', (0.9, 0.62, 0.05), 0.25, 0.6)
M_STRIP, E_STRIP = glow('lightstrip', (1.0, 0.86, 0.66), 7.0)
M_HEAD, E_HEAD = glow('headlamp', (1.0, 0.97, 0.9), 60.0)
M_TAIL, E_TAIL = glow('taillamp', (1.0, 0.04, 0.02), 25.0)
M_DEST, E_DEST = glow('destination', (1.0, 0.55, 0.08), 4.0)
M_SIGNAL, E_SIGNAL = glow('signal', (0.1, 1.0, 0.35), 30.0)
M_RAIN = rainm()

for f in range(F0 - 2, F1 + 3):
    PTIME.outputs[0].default_value = f / 24.0 * 1.6
    PTIME.outputs[0].keyframe_insert('default_value', frame=f)


def box(name, dim, loc, m, parent=None, r=0.01, sub=2):
    return put(name, rbox(name, dim, min(r, 0.45 * min(dim)), sub), loc, m=m, parent=parent)


# ------------------------------------------------------------------ the station: a platform on an open line at night
X0, X1 = -46.0, 28.0    # the platform's ends
pl = bpy.data.meshes.new('platform')
pl.from_pydata([(X0, 0, 0), (X1, 0, 0), (X1, 4.4, 0), (X0, 4.4, 0)], [], [(0, 1, 2, 3)])
pl.materials.append(M_PLAT)
put('platform', pl)
fc = bpy.data.meshes.new('face')   # the platform's wall down to the track bed, and its lip
fc.from_pydata([(X0, 0, 0), (X1, 0, 0), (X1, 0, -1.15), (X0, 0, -1.15)], [], [(3, 2, 1, 0)])
fc.materials.append(M_FACE)
put('face', fc)
box('lip', (X1 - X0, 0.08, 0.06), ((X0 + X1) / 2, -0.02, -0.035), M_FACE, r=0.012)
bl = bpy.data.meshes.new('ballast')
bl.from_pydata([(-90, -6.5, -1.2), (90, -6.5, -1.2), (90, 0, -1.2), (-90, 0, -1.2)], [], [(0, 1, 2, 3)])
bl.materials.append(M_BALLAST)
put('ballast', bl)
# the track: sleepers every 0.65 m, two rails, their running tops polished bright by the wheels
SLP = rbox('sleeper', (0.26, 2.5, 0.16), 0.01, 2)
for k in range(-130, 140):
    put('sleeper', SLP, (k * 0.65, TRACK_Y, -1.2 + 0.06), m=M_SLEEPER)


def extrude(name, prof, x0, x1, m, loc=(0, 0, 0), parent=None):
    """A section (y, z) pulled along x from x0 to x1."""
    n = len(prof)
    vs = [(x0, y, z) for y, z in prof] + [(x1, y, z) for y, z in prof]
    fs = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    return put(name, me, loc, m=m, parent=parent)


RAIL = [(-0.075, 0), (0.075, 0), (0.075, 0.012), (0.009, 0.03), (0.009, 0.12), (0.036, 0.13), (0.036, 0.172), (-0.036, 0.172),
        (-0.036, 0.13), (-0.009, 0.12), (-0.009, 0.03), (-0.075, 0.012)]
for s in (-1, 1):
    yr = TRACK_Y + s * GAUGE / 2
    extrude('rail', [(yr + a, RAIL_Z - 0.172 + b) for a, b in RAIL], -90, 90, M_RUST)
    extrude('railtop', [(yr - 0.034, RAIL_Z - 0.006), (yr + 0.034, RAIL_Z - 0.006), (yr + 0.03, RAIL_Z + 0.001), (yr - 0.03, RAIL_Z + 0.001)], -90, 90, M_TOP)
# wet leaves on the line and on the platform's foot (why the rail is slippery in autumn)
rr = random.Random(11)
LEAFM = rbox('leaf', (0.07, 0.05, 0.004), 0.01, 2)
for _ in range(260):
    x_ = rr.uniform(-40, 40)
    y_ = TRACK_Y + rr.choice((-1, 1)) * GAUGE / 2 + rr.gauss(0, 0.25)
    put('leaf', LEAFM, (x_, y_, -1.19 if abs(abs(y_ - TRACK_Y) - GAUGE / 2) > 0.05 else RAIL_Z + 0.002), (0, 0, rr.uniform(0, 6.3)), m=M_LEAF)
for _ in range(70):
    put('leaf', LEAFM, (rr.uniform(X0, X1), rr.uniform(3.2, 4.3), 0.002), (0, 0, rr.uniform(0, 6.3)), m=M_LEAF)

# fences: behind the platform and beyond the line
FN = {}
for k in (10, 13):
    me = SRC['modular_chainlink_fence__%d' % k].copy()
    co = np.array([v.co for v in me.vertices])
    me.transform(Matrix.Translation((-float((co[:, 0].min() + co[:, 0].max()) / 2), -float((co[:, 1].min() + co[:, 1].max()) / 2), 0)))
    FN[k] = me
for y_, rot in ((4.45, 0.0), (-6.2, math.pi)):
    x_ = X0 - 2
    while x_ < X1 + 8:
        put('fence', FN[10], (x_ + 1.0, y_, 0.0 if y_ > 0 else -1.2), (0, 0, rot))
        put('post', FN[13], (x_, y_, 0.0 if y_ > 0 else -1.2))
        x_ += 2.0

# the lamps along the platform: post lanterns, warm, each with its light (they go out at midnight, lamps_off)
LAMP_X = [-26.5, -14.5, -2.6, 9.5, 21.5]
LAMPS = []
for lx in LAMP_X:
    prop('street_lamp_01', (lx, 2.45, 0.0), 90)
    lt = bpy.data.lights.new('lamp', 'POINT')
    lt.energy = 160
    lt.color = (1.0, 0.72, 0.42)
    lt.shadow_soft_size = 0.09
    o = bpy.data.objects.new('lamp', lt)
    sc.collection.objects.link(o)
    o.location = (lx, 2.45, 3.45)
    LAMPS.append(lt)
BULB = []
for m_ in bpy.data.materials:
    n_ = m_.name.lower()
    if 'street_lamp' in n_ and 'bulb' in n_ and m_.use_nodes:
        b_ = next((q for q in m_.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None)
        if b_:
            b_.inputs['Emission Color'].default_value = (1.0, 0.7, 0.4, 1)
            b_.inputs['Emission Strength'].default_value = 40.0
            BULB.append(b_.inputs['Emission Strength'])
    if 'street_lamp' in n_ and 'glass' in n_ and m_.use_nodes:
        b_ = next((q for q in m_.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None)
        if b_:
            b_.inputs['Roughness'].default_value = 0.25
print('NOTE bulbs', len(BULB), flush=True)

# the bench, the bin, and under the bench the rat's bit of bun
BX, BY = PR['rat']['bench_x'], PR['rat']['bench_y']
prop('painted_wooden_bench', (BX, BY + 0.12, 0.0), 180)
prop('metal_trash_can', (BX + 2.3, 3.0, 0.0), 10, parts=[4, 5, 6, 7])
BUN = put('bun', SRC['hamburger_buns__1'], (BX + 0.06, BY + 0.03, 0.0), (0, 0, 0.6), scale=0.32)
# a signal at the end of the platform, green for the last train; and the braking board where the driver brakes
put('sigpost', rbox('sigpost', (0.12, 0.12, 4.2), 0.02, 2), (X1 + 6, -3.4, -1.2 + 2.1), m=M_UNDER)
put('sighead', rbox('sighead', (0.3, 0.25, 0.7), 0.04, 3), (X1 + 6, -3.4, 2.75), m=M_BLACK)
put('siglamp', rbox('siglamp', (0.02, 0.11, 0.11), 0.05, 4), (X1 + 5.84, -3.4, 2.92), m=M_SIGNAL)
sl = bpy.data.lights.new('siglight', 'POINT')
sl.energy, sl.color, sl.shadow_soft_size = 6, (0.1, 1.0, 0.4), 0.05
so = bpy.data.objects.new('siglight', sl)
sc.collection.objects.link(so)
so.location = (X1 + 5.7, -3.4, 2.92)
BXB = TR['board_x']
put('boardpost', rbox('boardpost', (0.08, 0.08, 2.2), 0.01, 2), (BXB, -3.2, -1.2 + 1.1), m=M_STEEL)
M_BOARD, g_ = mat('board')
ck = g_.n('ShaderNodeTexChecker', Scale=2.0, Color1=(0.85, 0.85, 0.82, 1), Color2=(0.02, 0.02, 0.02, 1)).outputs[0]
g_.out(g_.n('ShaderNodeBsdfPrincipled', Base_Color=ck, Roughness=0.4).outputs[0])
put('board', rbox('board', (0.03, 0.5, 0.5), 0.01, 2), (BXB - 0.06, -3.2, 0.8), m=M_BOARD)

# the wet air over the line
HZ = put('haze', rbox('haze', (150, 14, 8), 0.1, 1), (-5, -1.0, 2.6), m=hazem(PR.get('haze', 0.006)))

# ------------------------------------------------------------------ the train: one carriage, built in code. Its frame
# has the front at local x 0 and the rear at x LEN, the platform side at local y +HALF, the floor at z floor_z.
TRAIN = bpy.data.objects.new('train', None)
sc.collection.objects.link(TRAIN)
FZ = TR['floor_z']
WIN = (0.95, 1.82)      # the window band
DOOR_W, DOOR_H = 1.3, 2.0
DOORS = TR['doors']


def side(ys, doors):
    """One side wall (outer face at local y ys): panels round the windows and the door openings."""
    s = 1 if ys > 0 else -1
    yc = ys - s * 0.03
    cuts = sorted([(d - DOOR_W / 2, d + DOOR_W / 2) for d in doors])
    spans, a = [], 0.4
    for c0, c1 in cuts:
        spans.append((a, c0))
        a = c1
    spans.append((a, LEN - 0.12))
    for a, b in spans:
        L = b - a
        box('lower', (L, 0.06, WIN[0] - FZ), ((a + b) / 2, yc, (FZ + WIN[0]) / 2), M_GREEN, TRAIN)
        box('stripe', (L, 0.064, 0.09), ((a + b) / 2, yc, WIN[0] - 0.16), M_CREAM, TRAIN)
        box('upper', (L, 0.06, 2.12 - WIN[1]), ((a + b) / 2, yc, (WIN[1] + 2.12) / 2), M_GREEN, TRAIN)
        n = max(1, int(round(L / 1.55)))
        w = L / n
        for k in range(n + 1):  # the pillars between the windows
            px = a + k * w
            box('pillar', (0.16, 0.065, WIN[1] - WIN[0]), (min(max(px, a + 0.08), b - 0.08), yc, sum(WIN) / 2), M_BLACK, TRAIN)
        box('window', (L, 0.01, WIN[1] - WIN[0]), ((a + b) / 2, yc, sum(WIN) / 2), M_GLASS, TRAIN)
    for c0, c1 in cuts:     # over each door
        box('overdoor', (c1 - c0, 0.06, 2.12 - DOOR_H - FZ), ((c0 + c1) / 2, yc, (DOOR_H + FZ + 2.12) / 2), M_GREEN, TRAIN)
    box('skirt', (LEN - 0.4, 0.05, 0.57), (LEN / 2, ys - s * 0.08, FZ - 0.285), M_UNDER, TRAIN)


side(HALF, DOORS)
side(-HALF, [])
box('roof', (LEN - 0.1, 2.86, 0.42), (LEN / 2, 0, 2.27), M_GREEN, TRAIN, r=0.2, sub=4)
box('roofvent', (LEN * 0.6, 0.9, 0.12), (LEN / 2, 0, 2.5), M_UNDER, TRAIN, r=0.05)
# the cab at the front and the end at the rear
box('cablow', (0.4, 2.8, 1.6), (0.2, 0, 0.25), M_GREEN, TRAIN, r=0.08, sub=3)
box('cabtop', (0.4, 2.8, 0.3), (0.2, 0, 1.97), M_GREEN, TRAIN, r=0.08, sub=3)
for s in (-1, 1):
    box('cabside', (0.4, 0.2, 0.82), (0.2, s * 1.3, 1.45), M_GREEN, TRAIN, r=0.03)
box('screen', (0.03, 2.4, 0.8), (0.03, 0, 1.45), M_GLASS, TRAIN)
box('cabin', (0.05, 2.6, 1.0), (0.65, 0, 1.4), M_BLACK, TRAIN)
box('nose', (0.06, 2.82, 0.3), (-0.01, 0, 0.5), M_DOOR, TRAIN, r=0.02)
box('dest', (0.03, 1.1, 0.18), (0.0, 0, 1.97), M_DEST, TRAIN, r=0.01)
box('rearend', (0.12, 2.8, 2.65), (LEN - 0.06, 0, 0.78), M_GREEN, TRAIN, r=0.06)
box('rearwin', (0.03, 0.9, 0.7), (LEN + 0.005, 0, 1.4), M_GLASS, TRAIN)
box('coupler', (0.5, 0.25, 0.22), (LEN + 0.2, 0, -0.25), M_UNDER, TRAIN)
HEAD = []
for s in (-1, 1):
    for nm_, prof, m_, loc, ry in (('headlamp', [(0.0, 0.0), (0.09, 0.0), (0.1, 0.03), (0.0, 0.035)], M_HEAD, (-0.03, s * 0.95, 0.45), -math.pi / 2),
                                   ('taillamp', [(0.0, 0.0), (0.06, 0.0), (0.065, 0.02), (0.0, 0.024)], M_TAIL, (LEN + 0.02, s * 0.95, 0.45), math.pi / 2)):
        o_ = lathe(nm_, prof, m_, 24)
        o_.parent = TRAIN
        o_.location = loc
        o_.rotation_euler = (0, ry, 0)
    sp = bpy.data.lights.new('head', 'SPOT')
    sp.energy, sp.color, sp.spot_size, sp.spot_blend, sp.shadow_soft_size = 2500, (1.0, 0.95, 0.85), D(34), 0.6, 0.06
    so = bpy.data.objects.new('head', sp)
    sc.collection.objects.link(so)
    so.parent = TRAIN
    so.location = (-0.12, s * 0.95, 0.45)
    so.rotation_euler = (0, D(86), 0)   # forward along -x, a little down
    HEAD.append(sp)
    tl = bpy.data.lights.new('tail', 'POINT')
    tl.energy, tl.color, tl.shadow_soft_size = 4, (1.0, 0.05, 0.02), 0.05
    to = bpy.data.objects.new('tail', tl)
    sc.collection.objects.link(to)
    to.parent = TRAIN
    to.location = (LEN + 0.12, s * 0.95, 0.45)
# underneath: bogies and wheels on the rails
WHEELS = []
for bx in (3.4, LEN - 3.4):
    box('bogie', (2.7, 2.1, 0.38), (bx, 0, RAIL_Z + 0.42), M_UNDER, TRAIN, r=0.05)
    for wx in (bx - 1.2, bx + 1.2):
        for s in (-1, 1):
            w_ = lathe('wheel', [(0.0, -0.06), (0.4, -0.06), (0.42, -0.04), (0.42, 0.06), (0.0, 0.06)], M_STEEL, 32)
            w_.parent = TRAIN
            w_.location = (wx, s * GAUGE / 2 - s * 0.03, RAIL_Z + 0.42)
            w_.rotation_mode = 'XYZ'
            WHEELS.append(w_)
box('tank', (8.0, 1.6, 0.5), (LEN / 2, 0, -0.45), M_UNDER, TRAIN, r=0.05)
# inside: floor, ceiling and its light strips, the inner walls, seats along the walls, yellow poles by the doors
box('floor', (LEN - 0.8, 2.66, 0.06), (LEN / 2, 0, FZ - 0.03), M_FLOOR, TRAIN)
box('ceiling', (LEN - 0.8, 2.66, 0.04), (LEN / 2, 0, 2.08), M_CEIL, TRAIN)
for s in (-0.55, 0.55):
    box('strip', (LEN - 1.6, 0.16, 0.02), (LEN / 2, s, 2.055), M_STRIP, TRAIN)
for s in (-1, 1):
    if s < 0:
        box('wallin', (LEN - 1.0, 0.02, WIN[0] - FZ), (LEN / 2, s * (HALF - 0.08), (FZ + WIN[0]) / 2), M_WALLIN, TRAIN)
    for a, b in ((1.0, DOORS[0] - 0.9), (DOORS[0] + 0.9, DOORS[1] - 0.9), (DOORS[1] + 0.9, LEN - 0.8)):
        box('seat', (b - a, 0.46, 0.12), ((a + b) / 2, s * (HALF - 0.33), 0.46), M_SEAT, TRAIN, r=0.04)
        box('seatback', (b - a, 0.1, 0.5), ((a + b) / 2, s * (HALF - 0.13), 0.78), M_SEAT, TRAIN, r=0.04)
        box('seatbase', (b - a, 0.4, 0.4), ((a + b) / 2, s * (HALF - 0.3), 0.22), M_UNDER, TRAIN, r=0.02)
for d in DOORS:
    for e in (-1, 1):
        rod('pole', [(d + e * 0.75, HALF - 0.3, FZ), (d + e * 0.75, HALF - 0.3, 2.06)], 0.018, M_POLE, 12, parent=TRAIN)
    rod('pole', [(d, 0, FZ), (d, 0, 2.06)], 0.018, M_POLE, 12, parent=TRAIN)
LIN = []
for k in range(4):   # the carriage's lights: they fall on the seats and out of the windows and the doors
    lo = area('inlight', (2.5 + k * 5.0, 0, 2.0), (2.5 + k * 5.0, 0, 0), (4.2, 1.6), 260, (1.0, 0.84, 0.62))
    lo.parent = TRAIN
    LIN.append(lo)
# the doors: two leaves each, sliding apart along the side; a window in each leaf
LEAVES = []
for d in DOORS:
    for e in (-1, 1):
        lf = bpy.data.objects.new('leaf', None)
        sc.collection.objects.link(lf)
        lf.parent = TRAIN
        lf.location = (d + e * DOOR_W / 4, HALF + 0.005, 0)
        box('leafpanel', (DOOR_W / 2 - 0.01, 0.05, 0.98), (0, 0, FZ + 0.49), M_DOOR, lf)
        box('leaftop', (DOOR_W / 2 - 0.01, 0.05, 0.16), (0, 0, DOOR_H - 0.08), M_DOOR, lf)
        box('leafpost', (0.07, 0.05, 0.86), (e * (DOOR_W / 4 - 0.04), 0, 1.43), M_DOOR, lf)
        box('leafpost', (0.07, 0.05, 0.86), (-e * (DOOR_W / 4 - 0.04), 0, 1.43), M_DOOR, lf)
        box('leafglass', (DOOR_W / 2 - 0.12, 0.01, 0.86), (0, 0, 1.43), M_GLASS, lf)
        box('leafseal', (0.03, 0.06, DOOR_H - FZ), (-e * (DOOR_W / 4 - 0.01), 0.004, FZ + (DOOR_H - FZ) / 2), M_BLACK, lf)
        LEAVES.append((lf, d, e))


def train_at(f):
    """The carriage on frame f: where it stands, its doors, its wheels turning with the distance run."""
    x = front(f)
    TRAIN.location = (x, TRACK_Y, 0.0)
    TRAIN.keyframe_insert('location', frame=f)
    u = door(f)
    for lf, d, e in LEAVES:
        lf.location = (d + e * (DOOR_W / 4 + u * (DOOR_W / 2 - 0.02)), HALF + 0.005 + 0.05 * min(1.0, u * 4), 0)
        lf.keyframe_insert('location', frame=f)
    for w_ in WHEELS:
        w_.rotation_euler = (math.pi / 2, (BK['front'][0] - x) / 0.42, 0)
        w_.keyframe_insert('rotation_euler', frame=f)


# ------------------------------------------------------------------ rain: streaks that fall at 7 m/s with a little wind,
# drawn round each shot's camera; a drop stops at what is under it (platform, track, or the carriage's roof)
RAIN_N = 1


def rain_mesh(n):
    me = bpy.data.meshes.new('rain')
    me.from_pydata([(0, 0, -50)] * (4 * n), [], [(4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3) for i in range(n)])
    me.materials.append(M_RAIN)
    return put('rain', me)


exec(open(P('mouse.py')).read())
exec(open(P('shots.py')).read())
