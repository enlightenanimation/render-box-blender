# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "Hover Rally": one script, fifteen shots, 624 frames at 24 a second. Runs on kit.blend (op blender.render). Metres; the
# two craft are toys, 27 cm long, racing across a real desert floor at sundown. Where each craft is on every frame is
# decided by the game (bake.py, run once into bake.json) from the input log in params.json; this file draws what it says.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
BK = json.load(open(P('bake.json')))  # the race, as the game played it (bake.py)
EVENTS = [tuple(e) for e in BK['events']]
TK = BK['ticks']
ONE = BK['q16']
NAMES = ('seven', 'one')
print('NOTE events', EVENTS, flush=True)
# ------------------------------------------------------------------ the line the race follows, and the ground
XS = np.linspace(-40, 60, 100001)


def ypath(x):
    return 0.5 * np.sin(0.55 * x) * (1 - np.clip((x - 7.5) / 3.0, 0, 1) ** 2 * (3 - 2 * np.clip((x - 7.5) / 3.0, 0, 1)))


YS = ypath(XS)
DY = np.gradient(YS, XS)
DS = np.concatenate([[0], np.cumsum(np.sqrt(1 + DY[1:] ** 2) * np.diff(XS))])
DS -= np.interp(0.0, XS, DS)


def path(d):
    """(x, y) of the line d metres from the start, its way forward and its left."""
    x = float(np.interp(d, DS, XS))
    y = float(np.interp(x, XS, YS))
    t = Vector((1.0, float(np.interp(x, XS, DY)), 0)).normalized()
    return Vector((x, y, 0)), t, Vector((-t.y, t.x, 0))


DA, DL, DH = PR['dune'][0] / 1000, PR['dune'][1] / 1000, PR['dune'][2] / 1000
XD0 = path(DA)[0].x  # where the dune's face starts, on the straight


def ss(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def H(x, y, fine=True):
    """The ground: the dune (the same face the game climbs), long low swells, and wind ripples in the sand."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    bend = 0.30 * (1 - np.cos(np.clip(y, -9, 9) * 0.33))
    h = DH * ss((x - XD0 - bend) / DL) - DH * 0.8 * ss((x - XD0 - DL - 3.2 - bend) / 3.0)
    away = np.clip(np.abs(y - ypath(x)) - 0.6, 0, 9)
    h += 0.010 * np.sin(0.61 * x + 1.0) * np.sin(0.47 * y + 0.3) * (1 - ss((x - XD0 + 1) / 1)) + 0.05 * ss(away / 6) * np.sin(
        0.21 * x + 0.13 * y
    )
    if fine:
        ph = 112.0 * (0.94 * x + 0.34 * y) + 2.6 * np.sin(0.9 * y + 0.3 * x) + 1.4 * np.sin(2.3 * x - 1.7 * y)
        rip = 0.0019 * (np.sin(ph) + 0.35 * np.sin(2 * ph + 0.8)) * (0.6 + 0.4 * np.sin(0.8 * x + 1.9 * y))
        h += rip * (1 - 0.6 * ss((x - XD0) / DL) * (1 - ss((x - XD0 - DL) / 0.6)))  # the steep face is smoother
    return h


def Hs(v):
    return float(H(v.x, v.y))


def normal_at(v, r=0.07):
    hx = (Hs(v + Vector((r, 0, 0))) - Hs(v - Vector((r, 0, 0)))) / (2 * r)
    hy = (Hs(v + Vector((0, r, 0))) - Hs(v - Vector((0, r, 0)))) / (2 * r)
    return Vector((-hx, -hy, 1)).normalized()


# ------------------------------------------------------------------ the game, as positions: one row a tick
NT = len(TK['seven']['d'])
POS = {c: np.zeros((NT, 3)) for c in NAMES}
FWD = {c: np.zeros((NT, 3)) for c in NAMES}
UP = {c: np.zeros((NT, 3)) for c in NAMES}
FAN = {c: np.array(TK[c]['fan']) / ONE * np.array(TK[c]['alive']) for c in NAMES}
VEL = {c: np.array(TK[c]['v']) / ONE for c in NAMES}
DROP = {c: np.array(TK[c]['drop']) / ONE for c in NAMES}
for c in NAMES:
    for t in range(NT):
        p, tg, lf = path(TK[c]['d'][t] / ONE)
        p = p + lf * (TK[c]['n'][t] / ONE)
        p.z = Hs(p)
        POS[c][t] = p
    for t in range(NT):
        a, b = max(0, t - 2), min(NT - 1, t + 2)
        dn = (TK[c]['n'][b] - TK[c]['n'][a]) / ONE
        dd = (TK[c]['d'][b] - TK[c]['d'][a]) / ONE
        yw = TK[c]['yaw'][t]
        p, tg, lf = path(TK[c]['d'][t] / ONE)
        steer = math.atan2(dn, abs(dd)) if abs(dd) > 0.004 else 0.0
        yaw = yw / ONE * math.tau + max(-0.5, min(0.5, steer)) * (1 if yw < 1000 else 0)
        f = (tg * math.cos(yaw) + lf * math.sin(yaw)).normalized()
        u = normal_at(Vector(POS[c][t]))
        FWD[c][t] = f
        UP[c][t] = u
    for k in range(3):  # a little smoothing: a toy on sand does not twitch
        UP[c][1:-1] = (UP[c][:-2] + 2 * UP[c][1:-1] + UP[c][2:]) / 4


def at_(arr, f):
    f = min(max(f, 0.0), NT - 1.001)
    i = int(f)
    u = f - i
    return arr[i] * (1 - u) + arr[i + 1] * u


def cpos(c, f):
    return Vector(at_(POS[c], f))


def cfwd(c, f):
    return Vector(at_(FWD[c], f)).normalized()


def cup(c, f):
    return Vector(at_(UP[c], f)).normalized()


def cleft(c, f):
    return cup(c, f).cross(cfwd(c, f)).normalized()


def smooth(fn, f, w=4):
    return sum((fn(f + k) for k in range(-w, w + 1)), Vector()) / (2 * w + 1)


# ------------------------------------------------------------------ materials
def tmat(name, tex, scale, tint=(1, 1, 1), sat=1.0, val=1.0, bump=1.0, rough=None, proj=0.15):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': proj}, _0=mp).outputs[0]

    c = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=sat, Value=val).outputs[0], tint + (1,), 'MULTIPLY')
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=t('_nor')).outputs[0]
    have = 'tex_' + tex + '_arm' in bpy.data.images
    ro = g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1] if have else 0.8
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro if rough is None else rough, Normal=nm).outputs[0])
    return m


def sandm():
    m, g = mat('sand')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']

    def t(tex, k, sc_):
        mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / sc_,) * 3).outputs[0]
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': 0.2}, _0=mp).outputs[0]

    big = g.noise(tc, 0.35, 3.0, 0.5)
    w = g.sstep(big, 0.42, 0.62)
    c = g.mixc(w, t('red_sand', '_diff', 0.55), t('aerial_sand', '_diff', 1.7))
    c = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=c, Saturation=0.85, Value=1.0).outputs[0], (1.0, 0.86, 0.74, 1), 'MULTIPLY')
    grain = g.n('ShaderNodeTexVoronoi', Vector=tc, Scale=2600.0).outputs[0]
    spark = g.math('LESS_THAN', grain, 0.035)
    nm = g.n('ShaderNodeNormalMap', Strength=1.1, Color=t('red_sand', '_nor', 0.55)).outputs[0]
    nm = g.bump(g.noise(tc, 900.0, 2.0, 0.6), 0.0004, 0.5, nm)
    ro = g.math('SUBTRACT', 0.92, g.math('MULTIPLY', spark, 0.55))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm, Specular_IOR_Level=0.45).outputs[0])
    return m


M_SAND = sandm()


def paint(name, base, worn, stripe=None):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    z = g.n('ShaderNodeSeparateXYZ', _0=tc).outputs[2]
    chip = g.math('GREATER_THAN', g.noise(tc, 38.0, 6.0, 0.7), 0.72 - 0.10 * worn)
    scr = g.math(
        'GREATER_THAN',
        g.n('ShaderNodeTexWave', {'wave_type': 'BANDS'}, Vector=tc, Scale=60.0, Distortion=18.0, Detail=4.0).outputs[1],
        0.985,
    )
    dirt = g.math('MULTIPLY', g.sstep(z, 0.075, 0.02), g.sstep(g.noise(tc, 22.0, 4.0), 0.3, 0.7))
    c = base + (1,)
    if stripe:
        c = g.mixc(g.math('LESS_THAN', g.math('ABSOLUTE', g.n('ShaderNodeSeparateXYZ', _0=tc).outputs[1]), 0.012), c, stripe + (1,))
    c = g.mixc(g.math('MULTIPLY', chip, worn), c, (0.42, 0.42, 0.40, 1))
    c = g.mixc(g.math('MULTIPLY', scr, worn), c, (0.6, 0.6, 0.58, 1))
    c = g.mixc(g.math('MULTIPLY', dirt, 0.25 + 0.6 * worn), c, (0.42, 0.30, 0.20, 1))
    ro = g.math('ADD', 0.28 + 0.25 * worn, g.math('MULTIPLY', dirt, 0.4))
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=c,
            Roughness=ro,
            Coat_Weight=0.6 * (1 - worn),
            Coat_Roughness=0.05,
            Normal=g.bump(g.math('MULTIPLY', chip, worn), 0.0002, 0.6),
        ).outputs[0]
    )
    return m


def simple(name, col, rough, metal=0.0, **k):
    m, g = mat(name)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Roughness=rough, Metallic=metal, **k).outputs[0])
    return m


def rubber(name):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    wr = g.n(
        'ShaderNodeTexWave', {'wave_type': 'BANDS', 'bands_direction': 'Z'}, Vector=tc, Scale=26.0, Distortion=4.0, Detail=3.0
    ).outputs[1]
    dust = g.sstep(g.n('ShaderNodeSeparateXYZ', _0=tc).outputs[2], 0.03, 0.0)
    c = g.mixc(g.math('MULTIPLY', dust, 0.7), (0.025, 0.024, 0.023, 1), (0.36, 0.26, 0.18, 1))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.72, Normal=g.bump(wr, 0.0012, 0.5)).outputs[0])
    return m


M_RUB = rubber('rubber')
M_CHR = simple('chrome', (0.9, 0.9, 0.88), 0.18, 1.0)
M_BLK = simple('black', (0.03, 0.03, 0.03), 0.45)
M_GLASS = simple('lens', (1, 1, 1), 0.02, Transmission_Weight=1.0, IOR=1.5)
M_CAB = simple('cabin', (0.012, 0.014, 0.018), 0.06, Coat_Weight=1.0)
M_WHITE = simple('decal', (0.85, 0.84, 0.80), 0.4)
M_INK = simple('ink', (0.02, 0.02, 0.02), 0.5)
# ------------------------------------------------------------------ the scanned rocks and plants, each set taken apart and stood on its own feet
for k in list(SRC):
    if k.rsplit('__', 1)[0] in (
        'namaqualand_stones_01',
        'namaqualand_rocks_01',
        'cheiridopsis_succulent',
        'crystalline_iceplant',
        'leipoldtia_schultzei',
        'dry_branches_medium_01',
        'namaqualand_boulder_02',
        'namaqualand_boulder_04',
    ):
        co = np.array([v.co for v in SRC[k].vertices])
        SRC[k].transform(
            Matrix.Translation(
                (-float((co[:, 0].min() + co[:, 0].max()) / 2), -float((co[:, 1].min() + co[:, 1].max()) / 2), -float(co[:, 2].min()))
            )
        )
KIND = {
    n: sorted(k for k in SRC if k.rsplit('__', 1)[0] == n)
    for n in (
        'namaqualand_stones_01',
        'namaqualand_rocks_01',
        'cheiridopsis_succulent',
        'crystalline_iceplant',
        'leipoldtia_schultzei',
        'dry_branches_medium_01',
        'namaqualand_boulder_02',
        'namaqualand_boulder_04',
    )
}
print('NOTE parts', {k: len(v) for k, v in KIND.items()}, flush=True)


def stand(k, x, y, yaw, s, sink=0.004):
    v = Vector((x, y, 0))
    return put('s', SRC[k], (x, y, Hs(v) - sink * s), (0, 0, yaw), scale=s)


def lane_gap(x, y):
    return abs(y - float(ypath(x)))


rr = random.Random(PR['scenery_seed'])
for k_, (d, side, s) in enumerate(
    (
        (4.2, 0.62, 0.16),
        (7.95, 0.50, 0.13),
        (7.95, -0.52, 0.15),
        (10.9, -0.75, 0.20),
        (12.0, 0.95, 0.24),
        (2.0, 1.25, 0.22),
        (13.2, -1.6, 0.18),
    )
):
    p, tg, lf = path(d)
    q = p + lf * side
    stand(KIND['namaqualand_boulder_02' if k_ % 2 else 'namaqualand_boulder_04'][0], q.x, q.y, rr.uniform(0, 6.3), s, 0.08)


def scatter(n, kinds, smin, smax, gap, d0=-2.0, d1=13.0, spread=3.0, sink=0.006):
    for _ in range(n):
        d = rr.uniform(d0, d1)
        side = rr.choice((-1, 1)) * (gap + spread * rr.random() ** 1.8)
        p, tg, lf = path(d)
        q = p + lf * side
        if lane_gap(q.x, q.y) < gap:
            continue
        stand(rr.choice(kinds), q.x, q.y, rr.uniform(0, 6.3), rr.uniform(smin, smax), sink)


scatter(140, KIND['namaqualand_stones_01'], 0.35, 0.8, 0.30)
scatter(60, KIND['namaqualand_rocks_01'], 0.3, 0.6, 0.35)
scatter(55, KIND['cheiridopsis_succulent'] + KIND['leipoldtia_schultzei'], 0.45, 0.85, 0.42, -1.5, 12.0, 2.5)
scatter(30, KIND['crystalline_iceplant'], 0.5, 0.9, 0.38, -1.5, 12.5, 2.0)
scatter(10, KIND['dry_branches_medium_01'], 0.25, 0.45, 0.5, 0, 12, 2.5)
# ------------------------------------------------------------------ the two craft: hull, cabin, two lamps for eyes, a bumper, the skirt, the fan
LEN, WID = 0.27, 0.16


def craft(name, base, worn, number, stripe=None):
    root = bpy.data.objects.new(name, None)
    sc.collection.objects.link(root)
    M_P = paint('paint_' + name, base, worn, stripe)
    parts = {}
    hull = rbox('hull_' + name, (0.235, 0.145, 0.036), 0.012, 12, (0.0009 * worn, 0.0004), (14, 60), len(name))
    put('hull', hull, (0.0, 0, 0.046), m=M_P, parent=root)
    deck = rbox('deck_' + name, (0.10, 0.12, 0.012), 0.005, 8)
    put('deck', deck, (-0.065, 0, 0.068), m=M_P, parent=root)
    cab = rbox('cab_' + name, (0.085, 0.088, 0.036), 0.016, 10)
    put('cabin', cab, (0.03, 0, 0.078), m=M_CAB, parent=root)
    rod(
        'bumper',
        [(0.118, -0.06, 0.03), (0.130, -0.03, 0.028), (0.133, 0, 0.028), (0.130, 0.03, 0.028), (0.118, 0.06, 0.03)],
        0.0045,
        M_CHR,
        10,
        root,
    )
    em, g = mat('lamp_' + name)
    bulb = g.n('ShaderNodeEmission', Color=(1.0, 0.86, 0.62, 1), Strength=0.0)
    g.out(bulb.outputs[0])
    parts['lamp'] = bulb
    for sy in (-1, 1):  # the eyes: a chrome cup, a bulb, a glass
        cup = lathe(
            'cup', [(0.0, 0.0), (0.012, 0.0), (0.0135, 0.004), (0.0135, 0.008), (0.0115, 0.0085), (0.009, 0.003), (0.0, 0.003)], M_CHR, 32
        )
        cup.parent = root
        cup.location = (0.113, sy * 0.043, 0.056)
        cup.rotation_euler = (0, D(90), 0)
        b = put('bulb', bpy.data.meshes.new('b'), parent=root)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.0062)
        bm.to_mesh(b.data)
        bm.free()
        b.data.materials.append(em)
        b.location = (0.119, sy * 0.043, 0.056)
        gl_ = put('glass', bpy.data.meshes.new('g'), parent=root)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.0115)
        bm.to_mesh(gl_.data)
        bm.free()
        gl_.data.materials.append(M_GLASS)
        gl_.location = (0.1215, sy * 0.043, 0.056)
        gl_.scale = (0.45, 1, 1)
    skirt = []
    for i in range(49):  # the skirt: a soft black tube round the hull, a little loose
        a = math.tau * i / 48
        cx, cy = math.cos(a), math.sin(a)
        r_ = 1 / (abs(cx / 0.122) ** 4 + abs(cy / 0.075) ** 4) ** 0.25
        skirt.append((cx * r_, cy * r_, 0.024 + 0.0012 * math.sin(i * 2.7)))
    sk = rod('skirt', skirt, [0.019 + 0.0015 * math.sin(i * 1.9) for i in range(49)], M_RUB, 14, root)
    parts['skirt'] = sk
    duct = lathe(
        'duct',
        [(0.050, -0.016), (0.054, -0.016), (0.056, -0.010), (0.056, 0.014), (0.052, 0.018), (0.049, 0.016), (0.0485, -0.012)],
        M_P,
        64,
    )
    duct.parent = root
    duct.location = (-0.098, 0, 0.112)
    duct.rotation_euler = (0, D(90), 0)
    hub = put('blades', bpy.data.meshes.new('fan'), parent=root)
    bm = bmesh.new()
    for k in range(5):
        r_ = bmesh.ops.create_cube(bm, size=1.0)['verts']
        bmesh.ops.scale(bm, vec=(0.004, 0.044, 0.012), verts=r_)
        bmesh.ops.translate(bm, vec=(0, 0.024, 0), verts=r_)
        bmesh.ops.rotate(bm, verts=r_, cent=(0, 0, 0), matrix=Matrix.Rotation(math.tau * k / 5, 3, 'X') @ Matrix.Rotation(D(22), 3, 'Y'))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.009, radius2=0.006, depth=0.012)
    bm.to_mesh(hub.data)
    bm.free()
    hub.data.materials.append(M_BLK)
    hub.location = (-0.098, 0, 0.112)
    parts['blades'] = hub
    for r_ in (0.051, 0.034, 0.017):
        rod('guard', [(-0.115, r_ * math.cos(a), 0.112 + r_ * math.sin(a)) for a in np.linspace(0, math.tau, 33)], 0.0011, M_CHR, 6, root)
    for k in range(4):
        a = math.tau * k / 4 + 0.4
        rod('spoke', [(-0.115, 0, 0.112), (-0.115, 0.051 * math.cos(a), 0.112 + 0.051 * math.sin(a))], 0.001, M_CHR, 6, root)
    for sy in (-1, 1):
        r_ = rbox('rud', (0.026, 0.003, 0.05), 0.0012, 4)
        put('rudder', r_, (-0.132, sy * 0.022, 0.11), m=M_P, parent=root)
    for sy in (-1, 1):  # the number, on a white disc on each flank
        dsk = lathe('disc', [(0.0, 0.0), (0.017, 0.0), (0.017, 0.0008), (0.0, 0.0008)], M_WHITE, 32)
        dsk.parent = root
        dsk.location = (-0.01, sy * 0.0735, 0.047)
        dsk.rotation_euler = (D(-90 * sy), 0, 0)
        cu = bpy.data.curves.new('n', 'FONT')
        cu.body = number
        cu.size = 0.024
        cu.extrude = 0.0003
        cu.align_x = 'CENTER'
        cu.align_y = 'CENTER'
        t_ = bpy.data.objects.new('num', cu)
        sc.collection.objects.link(t_)
        t_.data.materials.append(M_INK)
        t_.parent = root
        t_.location = (-0.01, sy * 0.0745, 0.047)
        t_.rotation_euler = (D(90), 0, D(180 if sy > 0 else 0))
    parts['root'] = root
    return parts


CR = {'seven': craft('seven', (0.85, 0.30, 0.05), 1.0, '7'), 'one': craft('one', (0.04, 0.16, 0.50), 0.12, '1', (0.85, 0.85, 0.82))}


def lift(c, f):
    i = int(min(max(f, 0), NT - 1))
    return FAN[c][i] * (1 - DROP[c][i])


for c, pt in CR.items():

    def tr(f, c=c):
        p = cpos(c, f)
        u = cup(c, f)
        fw = cfwd(c, f)
        fw = (fw - u * fw.dot(u)).normalized()
        lf_ = u.cross(fw)
        acc = (at_(VEL[c], f + 1) - at_(VEL[c], f - 1)) * 12.0
        pitch = max(-0.12, min(0.12, -acc * 0.025))
        m3 = Matrix((fw, lf_, u)).transposed() @ Matrix.Rotation(pitch, 3, 'Y')
        gap = 0.0065 * lift(c, f) + 0.0012 * lift(c, f) * math.sin(f * 0.9 + len(c)) - 0.006 * at_(DROP[c], f)
        return p + u * gap, m3.to_quaternion()

    keyed(pt['root'], tr)
    sk = pt['skirt']
    for f in range(F0 - 2, F1 + 3):
        sk.scale = (1, 1, 1 - 0.35 * at_(DROP[c], f) - 0.15 * (1 - lift(c, f)))
        sk.location = (0, 0, 0.012 * (1 - sk.scale[2]))
        sk.keyframe_insert('scale', frame=f)
        sk.keyframe_insert('location', frame=f)
    ang = 0.0
    bl = pt['blades']
    spin = np.concatenate([[0], np.cumsum(FAN[c] * 2.3 * math.tau)])
    for f in range(F0 - 2, F1 + 3):
        bl.rotation_euler = (float(at_(spin, f)), 0, 0)
        bl.keyframe_insert('rotation_euler', frame=f)
    st = pt['lamp'].inputs['Strength']
    for f in range(F0 - 2, F1 + 3):
        if c == 'seven':
            v = (
                (0.0 if f < 34 else (1.0 if f > 40 or f % 3 else 0.2))
                * (0.15 + 0.85 * (1 - at_(DROP[c], f)))
                * (0.4 + 0.6 * min(1, FAN[c][min(NT - 1, max(0, f))] + (0 if f > 104 else 1)))
            )
        else:
            v = 1.0
        if c == 'seven' and at_(DROP[c], f) > 0.02 and int(f) % 5 == 0 and at_(DROP[c], f) < 0.5:
            v *= 0.3
        st.default_value = 40.0 * v
        st.keyframe_insert('default_value', frame=f)
# ------------------------------------------------------------------ the finish: two little chequered flags on the crest
FLAG = PR['flag_d'] / ONE
M_FLAG, g = mat('flag')
tc = g.n('ShaderNodeTexCoord').outputs['UV']
ck = g.n('ShaderNodeTexChecker', Vector=tc, Scale=5.0, Color1=(0.85, 0.84, 0.80, 1), Color2=(0.02, 0.02, 0.02, 1)).outputs[0]
g.out(
    g.n(
        'ShaderNodeMixShader',
        _0=0.25,
        _1=g.n('ShaderNodeBsdfPrincipled', Base_Color=ck, Roughness=0.8).outputs[0],
        _2=g.n('ShaderNodeBsdfTranslucent', Color=ck).outputs[0],
    ).outputs[0]
)
M_POLE = simple('pole', (0.55, 0.42, 0.28), 0.6)
FLAGS = []
for side in (-0.30, 0.30):
    p, tg, lf = path(FLAG)
    q = p + lf * side
    q.z = Hs(q) - 0.01
    rod('pole', [q, q + Vector((0, 0, 0.36))], 0.0028, M_POLE, 8)
    nx, ny = 14, 9
    X, Y = np.meshgrid(np.linspace(0, 1, nx), np.linspace(0, 1, ny), indexing='ij')
    me = bpy.data.meshes.new('flag')
    idx = np.arange(nx * ny).reshape(nx, ny)
    fs = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
    base = np.stack([X * 0.11, np.zeros_like(X), 0.36 - Y * 0.07], -1).reshape(-1, 3)
    me.from_pydata(base.tolist(), [], fs.tolist())
    uv = me.uv_layers.new()
    uv.data.foreach_set('uv', np.stack([X, Y], -1).reshape(-1, 2)[np.array([l.vertex_index for l in me.loops])].ravel())
    me.shade_smooth()
    o = put('flag', me, q, (0, 0, math.atan2(-tg.y, -tg.x) + 0.5), m=M_FLAG)
    o.shape_key_add(name='Basis')
    FLAGS.append((o, base, X, Y))
    for f in range(F0 - 2, F1 + 3):
        w = base.copy()
        ph = f * 0.55 + side * 7
        w[:, 1] = (0.012 * np.sin(X * 7 - ph) + 0.004 * np.sin(Y * 9 + X * 5 - ph * 1.3)).ravel() * X.ravel() ** 0.7
        w[:, 0] = (X * 0.11 - 0.006 * X**2 * (1 + 0.5 * np.sin(ph))).ravel()
        k = o.shape_key_add(name='f%d' % f, from_mix=False)
        k.data.foreach_set('co', w.astype(np.float32).ravel())
        for ff, v in ((f - 1, 0.0), (f, 1.0), (f + 1, 0.0)):
            k.value = v
            k.keyframe_insert('value', frame=ff)
exec(open(P('shots.py')).read())
