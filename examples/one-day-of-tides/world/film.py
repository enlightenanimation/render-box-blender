# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "One Day of Tides": one script, eleven shots, 624 frames at 24 a second. Runs on kit.blend (op blender.render). Metres
# above the datum of station 9414290 (mean lower low water); x runs west from the boat out to the channel, y south, z up.
# The water's height on every frame, the sun, the ship, the wake and the boat are decided by bake.py from the real
# readings of 24 November 2026 and params.json; this file draws what bake.json says.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
BK = json.load(open(P('bake.json')))  # the day, as bake.py read it
NB = len(BK['level'])
AFLOAT = BK['afloat'] or 9999
print('NOTE afloat', BK['afloat'], 'high', BK['high'], 'best', BK['best'], 'needs', BK['needs'], flush=True)


def bk(k, f, sub=None):
    """A baked number at a frame that may have a fraction: straight between frames."""
    a = BK[k] if sub is None else BK[k][sub]
    f = min(max(f - 1, 0.0), NB - 1.001)
    i = int(f)
    return a[i] + (a[i + 1] - a[i]) * (f - i)


def level(f):
    return bk('level', f)


# ------------------------------------------------------------------ the ground: the bake's profile on the boat's line,
# a shore that wanders, drainage runnels across the flat, ripples, the land behind and the deep bay beyond
PX = [-400.0, -150.0] + [p[0] for p in PR['profile']] + [PR['profile'][-1][0] + 6.0, 140.0, 3000.0]
PZ = [14.0, 8.0] + [p[1] for p in PR['profile']] + [PR['profile'][-1][1] - 1.2, -4.0, -5.0]


def ss(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def H(x, y, fine=True):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    xb = x + 3.0 * np.sin(0.05 * y) + 1.4 * np.sin(0.13 * y)  # the shore is not straight; on y = 0 it is the bake's
    h = np.interp(xb, PX, PZ)
    flat = ss((xb - 4.0) / 6.0) * (1 - ss((xb - 78.0) / 4.0))
    for y0, a, w, ph in ((9.0, 2.5, 0.11, 0.0), (-15.0, 3.5, 0.08, 1.3), (27.0, 4.0, 0.06, 2.1)):  # runnels to the channel
        yc = y0 + a * np.sin(w * xb + ph) + 0.8 * np.sin(2.7 * w * xb + ph)
        h -= 0.13 * np.exp(-(((y - yc) / (0.45 + 0.012 * xb.clip(0, 80))) ** 2)) * flat
    bed = 1 - np.exp(-((x / 2.3) ** 2 + (y / 1.4) ** 2) ** 2)  # the boat's own hollow stays smooth
    h += (0.025 * np.sin(0.31 * x + 0.7) * np.sin(0.23 * y + 0.2) + 0.018 * np.sin(0.71 * x - 0.4 * y)) * ss((xb + 1) / 3) * bed
    land = ss((-xb - 6.0) / 6.0)
    h += land * (0.35 * np.sin(0.09 * y + 0.3 * x) + 0.2 * np.sin(0.21 * x - 0.17 * y) + 0.6 * ss((-xb - 20) / 30))
    if fine:
        ph = 23.0 * (0.92 * x + 0.39 * y) + 2.1 * np.sin(0.6 * y + 0.21 * x) + 1.3 * np.sin(1.7 * x - 1.1 * y)
        rip = 0.0055 * (np.sin(ph) + 0.3 * np.sin(2 * ph + 0.9)) * (0.6 + 0.4 * np.sin(0.4 * x + 1.3 * y))
        h += rip * flat * bed
    return h


def Hs(x, y):
    return float(H(x, y))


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


def simple(name, col, rough, metal=0.0, **k):
    m, g = mat(name)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Roughness=rough, Metallic=metal, **k).outputs[0])
    return m


def groundm():
    """Mud on the flat, damp sand up the bank; dark and glossy below the highest water of the day so far (keyed), with
    standing water in the hollows."""
    m, g = mat('ground')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sep = g.n('ShaderNodeSeparateXYZ', _0=tc)
    z = sep.outputs[2]

    def t(tex, k, sc_):
        mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / sc_,) * 3).outputs[0]
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': 0.2}, _0=mp).outputs[0]

    wz = g.n('ShaderNodeValue')
    wz.label = 'wet'
    sand = g.sstep(g.math('ADD', z, g.math('MULTIPLY', g.noise(tc, 0.4, 3.0), 0.25)), 2.45, 2.75)
    cm = g.mixc(1.0, t('brown_mud_02', '_diff', 1.6), (0.82, 0.76, 0.66, 1), 'MULTIPLY')
    cs = g.mixc(1.0, t('damp_beach_sand', '_diff', 1.1), (0.95, 0.9, 0.82, 1), 'MULTIPLY')
    c = g.mixc(sand, cm, cs)
    dry = g.sstep(g.math('SUBTRACT', z, wz.outputs[0]), 0.0, 0.10)       # above the day's water: paler, matte
    c = g.mixc(g.math('MULTIPLY', dry, 0.55), g.mixc(1.0, c, (0.62, 0.6, 0.58, 1), 'MULTIPLY'), c)
    hol = g.n('ShaderNodeTexNoise', Vector=tc, Scale=2.6, Detail=5.0, Roughness=0.6).outputs[0]
    pud = g.math('MULTIPLY', g.sstep(hol, 0.62, 0.66), g.math('SUBTRACT', 1.0, dry))
    pud = g.math('MULTIPLY', pud, g.sstep(z, 2.25, 2.05))
    pud = g.math('MULTIPLY', pud, g.math('SUBTRACT', 1.0, sand))
    rm = g.n('ShaderNodeSeparateColor', _0=t('brown_mud_02', '_arm', 1.6)).outputs[1]
    ro = g.math('ADD', g.math('MULTIPLY', rm, 0.35), g.math('MULTIPLY', dry, 0.55))
    ro = g.math('ADD', g.math('MULTIPLY', ro, g.math('SUBTRACT', 1.0, pud)), g.math('MULTIPLY', pud, 0.06))
    c = g.mixc(g.math('MULTIPLY', pud, 0.8), c, (0.06, 0.055, 0.05, 1))
    nm = g.n('ShaderNodeNormalMap', Strength=0.9, Color=g.mixc(sand, t('brown_mud_02', '_nor', 1.6), t('damp_beach_sand', '_nor', 1.1))).outputs[0]
    nm = g.mixc(pud, nm, g.n('ShaderNodeNewGeometry').outputs['Normal'])
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm, Specular_IOR_Level=0.55).outputs[0])
    return m, wz


M_GROUND, WETZ = groundm()
for f in range(F0 - 2, F1 + 3):
    WETZ.outputs[0].default_value = max(1.95, bk('wet', f))
    WETZ.outputs[0].keyframe_insert('default_value', frame=f)


def waterm():
    """Bay water: a surface that bends and reflects, a body that turns the light brown-green as it deepens, foam where a
    wave breaks in the shallows (the point attribute 'foam', set every frame), and clear to shadow rays, so the mud
    under it is lit."""
    m, g = mat('water')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    tw = g.n('ShaderNodeValue')
    tw.label = 'time'
    n4 = g.n('ShaderNodeTexNoise', {'noise_dimensions': '4D'}, Vector=tc, W=tw.outputs[0], Scale=2.2, Detail=6.0, Roughness=0.6).outputs[0]
    n5 = g.n('ShaderNodeTexNoise', {'noise_dimensions': '4D'}, Vector=tc, W=g.math('MULTIPLY', tw.outputs[0], 1.7), Scale=0.35, Detail=3.0).outputs[0]
    nm = g.bump(g.math('ADD', n4, g.math('MULTIPLY', n5, 3.0)), 0.012, 0.35)
    fo = g.n('ShaderNodeAttribute', {'attribute_name': 'foam', 'attribute_type': 'GEOMETRY'}).outputs['Fac']
    st = g.n('ShaderNodeMapping', Vector=tc, Scale=(1.0, 0.3, 1.0)).outputs[0]  # streaks along the crest
    fo = g.math('MULTIPLY', fo, g.math('MULTIPLY', g.sstep(g.noise(st, 9.0, 5.0, 0.7), 0.5, 0.66), 0.7))
    gl = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.8, 0.82, 0.78, 1), Roughness=0.035, IOR=1.333, Transmission_Weight=1.0, Normal=nm).outputs[0]
    fw = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.78, 0.76, 0.7, 1), Roughness=0.7, Normal=nm).outputs[0]
    sh = g.n('ShaderNodeMixShader', _0=fo, _1=gl, _2=fw).outputs[0]
    lp = g.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    sh = g.n('ShaderNodeMixShader', _0=lp, _1=sh, _2=g.n('ShaderNodeBsdfTransparent', Color=(1, 1, 1, 1)).outputs[0]).outputs[0]
    vol = g.n('ShaderNodeVolumeAbsorption', Color=(0.62, 0.64, 0.5, 1), Density=2.2).outputs[0]
    g.n('ShaderNodeOutputMaterial', Surface=sh, Volume=vol)
    return m, tw


M_WATER, WTIME = waterm()
for f in range(F0 - 2, F1 + 3):
    WTIME.outputs[0].default_value = f / 24.0 * 0.35
    WTIME.outputs[0].keyframe_insert('default_value', frame=f)


def paint():
    """The hull outside: old blue paint over white primer, worn through at the strakes' edges; red-brown below the
    waterline with a white boot stripe; mud on the bottom where it has lain."""
    m, g = mat('paint')
    tc = g.n('ShaderNodeTexCoord')
    ob, uv = tc.outputs['Object'], tc.outputs['UV']
    s = g.n('ShaderNodeSeparateXYZ', _0=uv).outputs[1]
    mp = g.n('ShaderNodeMapping', Vector=ob, Scale=(1 / 0.9,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img('wood_peeling_paint_weathered' + k), 'projection': 'BOX', 'projection_blend': 0.25}, _0=mp).outputs[0]

    top = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=0.8).outputs[0], (0.55, 0.78, 0.95, 1), 'MULTIPLY')
    bot = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=0.3, Value=0.6).outputs[0], (0.55, 0.2, 0.13, 1), 'MULTIPLY')
    c = g.mixc(g.sstep(s, 0.30, 0.295), top, bot)
    c = g.mixc(g.math('MULTIPLY', g.sstep(s, 0.296, 0.300), g.sstep(s, 0.332, 0.328)), c, (0.82, 0.8, 0.74, 1))
    k = g.math('FRACT', g.math('MULTIPLY', s, 7.0))
    edge_ = g.sstep(k, 0.86, 0.98)
    c = g.mixc(g.math('MULTIPLY', edge_, 0.5), c, (0.33, 0.25, 0.18, 1))
    mud = g.math('MULTIPLY', g.sstep(s, 0.22, 0.05), g.sstep(g.noise(ob, 3.0, 4.0), 0.35, 0.6))
    c = g.mixc(g.math('MULTIPLY', mud, 0.85), c, (0.16, 0.12, 0.08, 1))
    ro = g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1]
    nm = g.n('ShaderNodeNormalMap', Strength=0.8, Color=t('_nor')).outputs[0]
    nm = g.bump(g.math('MULTIPLY', k, k), 0.006, 1.0, nm)              # each strake laps over the one below
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=g.math('ADD', g.math('MULTIPLY', ro, 0.6), 0.25), Normal=nm).outputs[0])
    return m


M_PAINT = paint()
M_PLANK = tmat('planks', 'weathered_planks', 0.7, (0.92, 0.84, 0.72), 0.8, 0.95, 0.8)
M_OAR = tmat('oarwood', 'weathered_planks', 0.5, (1.0, 0.82, 0.6), 0.9, 1.1, 0.6)
M_METAL = simple('bronze', (0.42, 0.33, 0.22), 0.45, 1.0)
M_ROPE = simple('rope', (0.55, 0.48, 0.36), 0.85)
# ------------------------------------------------------------------ the boat: a clinker rowing boat, 3.1 m, built in code
HL, HB = 1.55, 0.65


def hb(u):
    """Half the beam at the gunwale, u from -1 (transom) to 1 (stem)."""
    return HB * math.cos(min(1.0, u) * math.pi / 2) ** 0.75 if u >= 0 else HB * (1 - 0.45 * (-u) ** 2.2)


def zk(u):
    return 0.34 * max(0.0, u) ** 2.2 + 0.14 * max(0.0, -u) ** 2.6


def zs(u):
    return 0.48 + 0.16 * u * u + 0.04 * u


def sec(u, t):
    """A point on the hull at station u and girth t (-1 port gunwale, 0 keel, 1 starboard gunwale)."""
    a = t * math.pi / 2
    n = 1.55 - 0.75 * max(0.0, u) ** 1.5
    return (u * HL, max(hb(u), 0.006) * math.sin(a), zk(u) + (zs(u) - zk(u)) * (1 - math.cos(a)) ** n)


BOAT = bpy.data.objects.new('boat', None)
sc.collection.objects.link(BOAT)
NS, NT = 72, 41
US = [-1 + 2 * (i / (NS - 1)) ** 1.0 for i in range(NS)]
TS = np.linspace(-1, 1, NT)
vs = [sec(u, t) for u in US for t in TS]
fs = [(i * NT + j, i * NT + j + 1, (i + 1) * NT + j + 1, (i + 1) * NT + j) for i in range(NS - 1) for j in range(NT - 1)]
tr = list(range(NT))[::-1]  # the transom, closed straight across the top
me = bpy.data.meshes.new('hull')
me.from_pydata(vs, [], fs + [tuple(tr)])
uvl = me.uv_layers.new()
uvl.data.foreach_set('uv', np.array([((vs[l.vertex_index][0] / HL + 1) / 2, abs(TS[l.vertex_index % NT])) for l in me.loops]).ravel())
for li in me.polygons[len(fs)].loop_indices:  # the transom is painted flat: one v, or the n-gon smears the stripe
    uvl.data[li].uv = (0.0, 0.9)
me.shade_smooth()
hull = put('hull', me, parent=BOAT)
me.materials.append(M_PAINT)
me.materials.append(M_PLANK)
me.update()
bot = [p for p in me.polygons if abs(p.center.y) < 0.05 and abs(p.center.x) < 0.3][0]
if bot.normal.z > 0:
    for p in me.polygons:
        p.flip()
    me.update()
so = hull.modifiers.new('wood', 'SOLIDIFY')
so.thickness = 0.016
so.offset = -1.0
so.material_offset = 1
so.material_offset_rim = 1
so.use_even_offset = True
for u in np.linspace(-0.92, 0.86, 13):  # the ribs inside
    pts = [Vector(sec(u, t)) for t in np.linspace(-0.93, 0.93, 23)]
    pts = [Vector((p.x, p.y * 0.965, p.z + 0.018 * (1 - abs(p.y) / HB))) for p in pts]
    rod('rib', pts, 0.011, M_PLANK, 6, BOAT)
for sy in (-1, 1):  # the gunwales
    rod('gunwale', [Vector((u * HL, sy * (hb(u) + 0.008), zs(u) + 0.005)) for u in np.linspace(-1, 0.995, 40)], 0.021, M_PLANK, 8, BOAT)
rod('stem', [Vector(sec(1.0, 0)) + Vector((0.012, 0, -0.01)), Vector((HL + 0.015, 0, zs(1.0) + 0.03))], 0.028, M_PLANK, 8, BOAT)
rod('keel', [Vector((u * HL, 0, zk(u) - 0.014)) for u in np.linspace(-1, 0.98, 40)], 0.021, M_PLANK, 8, BOAT)


def inner_y(u, z):
    """Half the width inside the hull at station u and height z."""
    for t in np.linspace(0, 1, 200):
        p = sec(u, t)
        if p[2] >= z:
            return p[1] - 0.02
    return hb(u) - 0.02


for u, w in ((0.13, 0.22), (-0.40, 0.22), (-0.80, 0.30)):  # two thwarts and the stern bench
    z = zs(u) - 0.17
    y = inner_y(u, z)
    bx = rbox('thwart', (w, 2 * y, 0.03), 0.006, 4)
    put('thwart', bx, (u * HL, 0, z), m=M_PLANK, parent=BOAT)
for sy in (-1, 1):  # the oars, lying on the thwarts, and the rowlocks
    y = 0.17 * sy
    z = zs(0.13) - 0.135
    rod('loom', [(-1.32, y, z + 0.004), (0.86, y, z - 0.012)], 0.021, M_OAR, 10, BOAT)
    bl = rbox('blade', (0.50, 0.12, 0.012), 0.004, 4)
    put('blade', bl, (1.08, y * 0.8, z - 0.016), (0, D(-0.4), 0), m=M_OAR, parent=BOAT)
    rod('grip', [(-1.44, y, z + 0.006), (-1.32, y, z + 0.004)], 0.017, M_ROPE, 8, BOAT)
    x = 0.02 * HL
    rod('rowlock', [(x - 0.035, sy * (hb(0.0) + 0.01), zs(0.0) + 0.065), (x - 0.04, sy * (hb(0.0) + 0.01), zs(0.0) + 0.02),
                    (x, sy * (hb(0.0) + 0.01), zs(0.0) + 0.005), (x + 0.04, sy * (hb(0.0) + 0.01), zs(0.0) + 0.02),
                    (x + 0.035, sy * (hb(0.0) + 0.01), zs(0.0) + 0.065)], 0.006, M_METAL, 6, BOAT)
coil = [(1.05 + 0.10 * math.cos(a) * (1 - a / 30), 0.05 * math.sin(a * 0.5) + 0.10 * math.sin(a) * (1 - a / 30), zk(0.68) + 0.05 + 0.012 * a / math.tau)
        for a in np.linspace(0, 3 * math.tau, 90)]
rod('painter', coil + [(1.42, 0.0, zs(0.95) - 0.01)], 0.009, M_ROPE, 6, BOAT)
eye = lathe('eye', [(0.02, -0.004), (0.026, 0), (0.02, 0.004), (0.014, 0)], M_METAL, 16)
eye.parent = BOAT
eye.location = (HL + 0.03, 0, zs(1.0) - 0.04)
eye.rotation_euler = (D(90), 0, 0)
HULLPTS = np.array(vs + [(u * HL, 0, zk(u) - 0.035) for u in np.linspace(-1, 0.98, 40)])


def boat_rot(f):
    a = 0.0 if f < AFLOAT else min(1.0, (f - AFLOAT) / 40.0)
    heel = bk_b('heel', f) + a * (1.1 * math.sin(0.19 * f) + 0.5 * math.sin(0.43 * f + 1))
    pitch = bk_b('pitch', f) + a * 0.6 * math.sin(0.13 * f + 1.0)
    return Matrix.Rotation(D(pitch), 3, 'Y') @ Matrix.Rotation(D(-heel), 3, 'X')


def bk_b(k, f):
    a = BK['boat'][k]
    f = min(max(f - 1, 0.0), NB - 1.001)
    i = int(f)
    return a[i] + (a[i + 1] - a[i]) * (f - i)


def boat_tr(f):
    """Where the boat is: its lowest point at the baked height, turned by its heel and pitch, bobbing once it floats."""
    r = boat_rot(f)
    low = float((np.array(r) @ HULLPTS.T)[2].min())
    a = 0.0 if f < AFLOAT else min(1.0, (f - AFLOAT) / 40.0)
    z = bk_b('z', f) + a * 0.008 * math.sin(0.23 * f)
    return Vector((bk_b('x', f), 0.0, z - low)), r.to_quaternion()


keyed(BOAT, boat_tr)
# ------------------------------------------------------------------ the scans: the shore, stones on the bank, a bucket, the marker
co = np.array([v.co for v in SRC['coast_land_rocks_03__0'].vertices])
SRC['coast_land_rocks_03__0'].transform(Matrix.Translation((-float(co[:, 0].mean()), -float(co[:, 1].mean()), -float(co[:, 2].min()))))
rr = random.Random(3)


def standrock(k, x, y, yaw, s, sink):
    return put('rock', SRC[k], (x, y, Hs(x, y) - sink * s), (0, 0, yaw), scale=s)


standrock('coast_rocks_02__0', -41.0, 6.0, 0.6, 1.0, 1.5)
standrock('coast_land_rocks_03__0', -9.5, 8.5, 1.9, 0.75, 0.25)
standrock('coast_land_rocks_03__0', -12.0, -10.0, 4.0, 0.9, 0.25)
standrock('coast_land_rocks_03__0', -7.0, -4.5, 2.6, 0.32, 0.3)
for _ in range(40):  # stones up the bank, none in the boat's hollow
    x, y = rr.uniform(-8.0, -1.2), rr.uniform(-14, 14)
    if abs(y) < 1.8 and x > -3.5:
        continue
    standrock('coast_land_rocks_03__0', x, y, rr.uniform(0, 6.3), rr.uniform(0.025, 0.09), 0.35)
bucket = prop('wooden_bucket_02', (-1.05, 1.35, Hs(-1.05, 1.35) - 0.03), 35.0, 1.0, tilt=(4, -3))
MARK = (PR['profile'][-1][0] + 6.0, -14.0)
marker = prop('lateral_sea_marker', (MARK[0], MARK[1], 0), 20.0, 0.75)


def mark_tr(f):
    return (Vector((MARK[0], MARK[1], level(f) - 0.32 + 0.03 * math.sin(0.15 * f))),
            Euler((D(1.5 * math.sin(0.11 * f)), D(1.2 * math.sin(0.09 * f + 2)), D(20))).to_quaternion())


keyed(marker, mark_tr)
SHIP = None
exec(open(P('shots.py')).read())
