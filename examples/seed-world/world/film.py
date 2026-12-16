# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "A World from a Seed": one script, eleven shots, 624 frames at 24 a second. Runs on kit.blend (op blender.render).
# Metres; x runs east (down the breeze), y north to the sunny wall, z up. Where the seed flies and lands, the film's
# two clocks (days for what grows, the hour for the light) and the drying puddle come from bake.py through bake.json;
# this file draws what it says. Everything that grows is a function of the day number, so any frame draws alone.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
BK = json.load(open(P('bake.json')))  # the flight and the clocks, as bake.py worked them out
NB = BK['frames']
LAND = BK['landed'] or 9999
WHERE = BK['where']
GROW = WHERE == 'soil'
LATE = SHOT >= 5          # what differs between the versions is only built for the shots the edit can reach
print('NOTE landed', LAND, 'on', WHERE, 'highest', BK['high'], flush=True)
GA = math.radians(137.50776)  # the golden angle: leaves, florets and seeds


def bk(k, f):
    a = BK[k]
    f = min(max(f - 1, 0.0), NB - 1.001)
    i = int(f)
    return a[i] + (a[i + 1] - a[i]) * (f - i)


def path(f):
    a = BK['path']
    f = min(max(f - 1, 0.0), NB - 1.001)
    i = int(f)
    u = f - i
    return Vector([a[i][k] + (a[i + 1][k] - a[i][k]) * u for k in range(3)])


def days(f):
    return bk('days', f)


def wet(f):
    return bk('wet', f)


def logi(x, a, b):
    """0 before day a, 1 after day b, an S between: how far an organ has grown."""
    return sm(a, b, x)


def puddle(x, y, w=1.0):
    c = PR['puddle']
    dx, dy = (x - c['x']) / c['rx'], (y - c['y']) / c['ry']
    a = math.atan2(dy, dx)
    r = 1.0 + 0.16 * math.sin(3 * a + 0.7) + 0.09 * math.sin(5 * a + 2.1) + 0.05 * math.sin(9 * a)
    return w * r - math.hypot(dx, dy)


# ------------------------------------------------------------------ materials
def tmat(name, tex, scale, tint=(1, 1, 1), sat=1.0, val=1.0, bump=1.0, rough=None, proj=0.15, wetness=False, vary=0.0):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': proj}, _0=mp).outputs[0]

    c = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=sat, Value=val).outputs[0], tint + (1,), 'MULTIPLY')
    if vary:  # each slab a little different
        oi = g.n('ShaderNodeObjectInfo').outputs['Random']
        c = g.n('ShaderNodeHueSaturation', Color=c, Hue=g.math('ADD', 0.5, g.math('MULTIPLY', g.math('SUBTRACT', oi, 0.5), 0.03)),
                Value=g.math('ADD', 1.0 - vary, g.math('MULTIPLY', oi, 2 * vary))).outputs[0]
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=t('_nor')).outputs[0]
    have = 'tex_' + tex + '_arm' in bpy.data.images
    ro = g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1] if have else 0.8
    ro = ro if rough is None else rough
    if wetness:  # the point attribute 'wet' (set every frame): darker and glossier where the rain still lies
        w = g.n('ShaderNodeAttribute', {'attribute_name': 'wet', 'attribute_type': 'GEOMETRY'}).outputs['Fac']
        c = g.mixc(g.math('MULTIPLY', w, 0.55), c, (0.0, 0.0, 0.0, 1), 'MULTIPLY')
        c = g.mixc(g.math('MULTIPLY', w, 0.5), c, g.n('ShaderNodeHueSaturation', Color=c, Saturation=1.25, Value=0.55).outputs[0])
        ro = g.math('ADD', g.math('MULTIPLY', ro, g.math('SUBTRACT', 1.0, g.math('MULTIPLY', w, 0.8))), 0.0)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm).outputs[0])
    return m


def simple(name, col, rough, metal=0.0, **k):
    m, g = mat(name)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Roughness=rough, Metallic=metal, **k).outputs[0])
    return m


def plantm(name, col, rough=0.5, trans=0.35, sss=0.0):
    """Thin living tissue: a surface that lets some light through, as leaves and petals do against the sun."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    v = g.noise(tc, 900.0, 3.0)
    cc = g.mixc(g.math('MULTIPLY', v, 0.35), col + (1,), tuple(c * 0.75 for c in col) + (1,))
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=cc, Roughness=rough, Subsurface_Weight=sss,
            Subsurface_Radius=(0.002, 0.002, 0.001)).outputs[0]
    tr = g.n('ShaderNodeBsdfTranslucent', Color=cc).outputs[0]
    g.out(g.n('ShaderNodeMixShader', Fac=trans, _1=b, _2=tr).outputs[0])
    return m


def bristlem():
    """The parachute's hairs: fine, white, half clear; bright where the sun comes through them."""
    m, g = mat('bristle')
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.93, 0.93, 0.9, 1), Roughness=0.32, Transmission_Weight=0.35, IOR=1.4).outputs[0]
    tr = g.n('ShaderNodeBsdfTranslucent', Color=(0.95, 0.95, 0.9, 1)).outputs[0]
    g.out(g.n('ShaderNodeMixShader', Fac=0.3, _1=b, _2=tr).outputs[0])
    return m


def waterm():
    """The puddle: clear, still, rings where something touches it; its edge fades into the wet stone."""
    m, g = mat('water')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    tw = g.n('ShaderNodeValue')
    tw.label = 'time'
    n4 = g.n('ShaderNodeTexNoise', {'noise_dimensions': '4D'}, Vector=tc, W=tw.outputs[0], Scale=9.0, Detail=4.0).outputs[0]
    # the rings: radius from the touch point grows at 0.12 m/s, fading as they spread
    rt = g.n('ShaderNodeValue')
    rt.label = 'rings'
    tp = Vector(BK['path'][min(LAND, NB) - 1]) if WHERE == 'water' and LATE else Vector((99, 99, 0))
    d = g.n('ShaderNodeVectorMath', {'operation': 'DISTANCE'}, _0=tc, _1=(tp.x, tp.y, PR['water_z'])).outputs['Value']
    ph = g.math('SUBTRACT', g.math('MULTIPLY', d, 260.0), g.math('MULTIPLY', rt.outputs[0], 31.0))
    ring = g.math('MULTIPLY', g.math('SINE', ph), g.math('MULTIPLY', g.math('POWER', g.math('MAXIMUM', g.math('SUBTRACT', 1.0, g.math('MULTIPLY', d, 6.0)), 0.0), 2.0),
                                                       g.math('SUBTRACT', 1.0, g.sstep(g.math('SUBTRACT', g.math('MULTIPLY', d, 8.5), rt.outputs[0]), -0.1, 0.5))))
    ring = g.math('MULTIPLY', ring, g.math('MULTIPLY', g.n('ShaderNodeMath', {'operation': 'EXPONENT'}, _0=g.math('MULTIPLY', rt.outputs[0], -0.8)).outputs[0],
                                           g.math('LESS_THAN', 0.0, rt.outputs[0])))
    nm = g.bump(g.math('ADD', g.math('MULTIPLY', n4, 0.25), ring), 0.0012, 0.8)
    dd = g.n('ShaderNodeAttribute', {'attribute_name': 'd', 'attribute_type': 'GEOMETRY'}).outputs['Fac']
    a = g.sstep(dd, 0.0, 0.05)
    gl = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.9, 0.92, 0.9, 1), Roughness=0.02, IOR=1.333, Transmission_Weight=1.0, Normal=nm).outputs[0]
    tr = g.n('ShaderNodeBsdfTransparent', Color=(1, 1, 1, 1)).outputs[0]
    sh = g.n('ShaderNodeMixShader', Fac=a, _1=tr, _2=gl).outputs[0]
    lp = g.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    sh = g.n('ShaderNodeMixShader', Fac=lp, _1=sh, _2=tr).outputs[0]
    g.n('ShaderNodeOutputMaterial', Surface=sh)
    return m, tw, rt


M_SLAB = tmat('slab', 'worn_rock_natural_01', 0.85, (0.92, 0.9, 0.86), 0.75, 0.95, 1.2, wetness=True, vary=0.12)
M_SOIL = tmat('soil', 'forest_ground_04', 0.3, (0.8, 0.78, 0.74), 0.9, 0.8, 1.0)
M_MSOIL = tmat('mossysoil', 'brown_mud_leaves_01', 0.35, (0.85, 0.95, 0.75), 1.0, 0.85, 1.0)
M_WALL = tmat('wall', 'mossy_stone_wall', 1.3, (0.95, 0.93, 0.9), 0.85, 0.95, 1.2)
M_BRISTLE = bristlem()
M_BEAK = plantm('beak', (0.82, 0.8, 0.7), 0.45, 0.4)
M_ACHENE = simple('achene', (0.30, 0.2, 0.1), 0.5)
M_STALK = plantm('stalk', (0.32, 0.42, 0.16), 0.45, 0.25)
M_GREEN = plantm('green', (0.16, 0.36, 0.06), 0.42, 0.35, 0.1)
M_COT = plantm('cotyledon', (0.30, 0.46, 0.13), 0.4, 0.4, 0.1)
M_YELLOW = plantm('yellow', (1.0, 0.66, 0.02), 0.5, 0.3, 0.25)
M_RECEPT = simple('receptacle', (0.55, 0.5, 0.36), 0.6)
M_WATER, WTIME, RTIME = waterm()
for f in range(F0 - 2, F1 + 3):
    WTIME.outputs[0].default_value = f / 24.0 * 0.25
    WTIME.outputs[0].keyframe_insert('default_value', frame=f)
    RTIME.outputs[0].default_value = (f - LAND) / 24.0 if (WHERE == 'water' and f >= LAND) else -1.0
    RTIME.outputs[0].keyframe_insert('default_value', frame=f)

# ------------------------------------------------------------------ the courtyard: crazy paving in columns, soil and
# moss in the joints, the sunny wall to the north, a puddle from the night's rain
rr = random.Random(1729)
J = PR['joint']
JX = J['a'][0]
gl_ = put('soilbed', bpy.data.meshes.new('soilbed'), m=None)
me = gl_.data
me.from_pydata([(-6, -9, -0.013), (16, -9, -0.013), (16, 0.42, -0.013), (-6, 0.42, -0.013)], [], [(0, 1, 2, 3)])
me.materials.append(M_SOIL)
cols, x = [], -5.6
while x < 15:
    w = rr.uniform(0.42, 0.72)
    if x < JX < x + w + 0.2:
        w = JX - x
    cols.append((x, x + w))
    x += w
SLABS = []
for ci, (x0, x1) in enumerate(cols):
    y = 0.42 - rr.uniform(0.0, 0.5)
    first = True
    while y > -8.6:
        l = rr.uniform(0.36, 0.82)
        ya, yb = y - l, y
        y = ya
        hx0 = J['w'] / 2 if abs(x0 - JX) < 1e-6 and J['a'][1] < (ya + yb) / 2 < J['b'][1] else 0.0085
        hx1 = J['w'] / 2 if abs(x1 - JX) < 1e-6 and J['a'][1] < (ya + yb) / 2 < J['b'][1] else 0.0085
        hy = 0.008
        w_, l_ = (x1 - x0) - hx0 - hx1, l - 2 * hy - (0.0 if not first else 0.0)
        if w_ < 0.1 or l_ < 0.1:
            continue
        cx, cy = x0 + hx0 + w_ / 2, ya + hy + l_ / 2
        far = abs(cx - 3.0) > 4.5 or cy < -4.5
        mesh = rbox('slab', (w_, l_, 0.05), 0.006, 6 if far else 12, amps=(0.0012, 0.0004), freqs=(14, 70), seed=len(SLABS))
        sink = -0.008 if puddle(cx, cy) > 0.4 else 0.0
        o = put('slab', mesh, (cx, cy, -0.025 + rr.uniform(-0.0018, 0.0018) + sink),
                (rr.uniform(-0.004, 0.004), rr.uniform(-0.004, 0.004), rr.uniform(-0.006, 0.006)), m=M_SLAB)
        o.data.attributes.new('wet', 'FLOAT', 'POINT')
        SLABS.append(o)
        first = False
print('NOTE slabs', len(SLABS), flush=True)


def slab_top(x, y):
    """The height of the stone at a point: the slabs under the puddle sit a little lower."""
    for o in SLABS:
        d = o.dimensions
        if abs(x - o.location.x) < d.x / 2 and abs(y - o.location.y) < d.y / 2:
            return o.location.z + d.z / 2
    return 0.0
NEAR = []  # the slabs the puddle can wet: their points, to set 'wet' on each frame
for o in SLABS:
    if abs(o.location.x - PR['puddle']['x']) < 1.3 and abs(o.location.y - PR['puddle']['y']) < 1.1:
        co = np.array([(o.matrix_world @ v.co)[:2] for v in o.data.vertices])
        NEAR.append((o, co))


def wet_slabs(f):
    w = wet(f)
    for o, co in NEAR:
        d = np.array([puddle(x, y, max(w, 1e-3)) for x, y in co]) if w > 0 else np.full(len(co), -9.0)
        v = np.clip((d + 0.22) / 0.26, 0, 1) * min(1.0, w * 3.0) if w > 0 else np.zeros(len(co))
        o.data.attributes['wet'].data.foreach_set('value', v.astype(np.float32))
        o.data.update()


# the wall, and a strip of earth at its foot
wall = put('wall', rbox('wall', (22.0, 0.5, 2.8), 0.02, 4), (5.0, 0.42 + 0.25, 1.4), m=M_WALL)
put('foot', rbox('foot', (22.0, 0.14, 0.03), 0.01, 3), (5.0, 0.36, -0.012), m=M_MSOIL)

# moss and grass in the joints: thick in the joint where the seed lands and near the old plant, sparse elsewhere
MOSS = [n for n in SRC if n.startswith('moss_01__')]
GRASS = [n for n in SRC if n.startswith('grass_medium_01__')]
for k in MOSS + GRASS + [n for n in SRC if n.startswith('dandelion_01__')]:
    co = np.array([v.co for v in SRC[k].vertices])
    SRC[k].transform(Matrix.Translation((-float((co[:, 0].min() + co[:, 0].max()) / 2), -float((co[:, 1].min() + co[:, 1].max()) / 2), -float(co[:, 2].min()))))
for m_ in bpy.data.materials:
    n_ = m_.name.lower()
    b_ = next((q for q in m_.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None) if m_.use_nodes else None
    if b_ and any(k in n_ for k in ('grass', 'moss', 'dandelion')):
        b_.inputs['Specular IOR Level'].default_value = 0.15
        # these glTFs name a colour jpg as their cut-out, and a jpg has no alpha: wire in the model's own alpha map
        dn = next((q for q in m_.node_tree.nodes if q.type == 'TEX_IMAGE' and q.image and 'diff' in q.image.name), None)
        kind = next((k for k in ('grass_medium_01', 'moss_01', 'dandelion_01') if k in n_), None)
        if dn and kind:
            an = m_.node_tree.nodes.new('ShaderNodeTexImage')
            an.image = img(kind + '_alpha')
            if dn.inputs['Vector'].links:  # the same UVs as the colour
                m_.node_tree.links.new(dn.inputs['Vector'].links[0].from_socket, an.inputs['Vector'])
            m_.node_tree.links.new(an.outputs['Color'], b_.inputs['Alpha'])
            print('NOTE alpha', m_.name, flush=True)


def tuft(kinds, x, y, s0, s1, z=-0.004):
    return put('tuft', SRC[rr.choice(kinds)], (x, y, z), (rr.gauss(0, 0.08), rr.gauss(0, 0.08), rr.uniform(0, 6.28)), scale=rr.uniform(s0, s1))


for (x0, x1) in cols:  # along the joints between columns
    for x_ in (x0,):
        dense = abs(x_ - JX) < 1e-6
        n = 260 if dense else 70
        for _ in range(n):
            y_ = rr.uniform(-2.6, -0.1) if dense else rr.uniform(-5.0, 0.3)
            o_ = tuft(MOSS, x_ + rr.gauss(0, 0.004), y_, 0.6, 1.4, -0.006)
            if dense and abs(y_ - BK['path'][-1][1]) < 0.02 and GROW and LATE:  # room for the new plant
                o_.hide_render = True
for _ in range(90):  # grass and moss at the wall's foot
    tuft(GRASS, rr.uniform(-4.0, 9.0), rr.uniform(0.31, 0.41), 0.6, 1.2, -0.01)
    tuft(MOSS, rr.uniform(-4.0, 9.0), rr.uniform(0.3, 0.42), 1.0, 2.0, -0.01)
for x_, y_, k, s in ((-0.9, 0.33, 0, 1.0), (1.3, 0.36, 1, 0.9), (2.6, 0.34, 2, 1.1), (5.6, 0.33, 0, 0.85), (-2.2, 0.35, 1, 1.0),
                     (6.4, -2.9, 2, 0.8), (-1.6, -3.4, 1, 0.9)):  # flowering dandelions about the yard
    put('dand', SRC['dandelion_01__%d' % k], (x_, y_, -0.008), (0, 0, rr.uniform(0, 6.28)), scale=s)
prop('planter_pot_clay', (-1.55, 0.12, 0.0), 20, 1.1)
prop('watering_can_metal_01', (5.25, 0.02, 0.0), -70, 1.0)

# the puddle: the same outline as bake.py, drying with the days
c_ = PR['puddle']
NXW, NYW = 300, 210
xs = np.linspace(c_['x'] - c_['rx'] * 1.35, c_['x'] + c_['rx'] * 1.35, NXW)
ys = np.linspace(c_['y'] - c_['ry'] * 1.35, c_['y'] + c_['ry'] * 1.35, NYW)
WX, WY = np.meshgrid(xs, ys)
WX, WY = WX.ravel(), WY.ravel()
wme = bpy.data.meshes.new('puddle')
wme.from_pydata([(x, y, PR['water_z']) for x, y in zip(WX, WY)], [],
                [(j * NXW + i, j * NXW + i + 1, (j + 1) * NXW + i + 1, (j + 1) * NXW + i) for j in range(NYW - 1) for i in range(NXW - 1)])
wme.attributes.new('d', 'FLOAT', 'POINT')
WATER = put('puddle', wme, m=M_WATER)


def water_set(f):
    w = wet(f)
    d = np.array([puddle(x, y, max(w, 1e-3)) for x, y in zip(WX, WY)]) if w > 0.002 else np.full(len(WX), -1.0)
    wme.attributes['d'].data.foreach_set('value', d.astype(np.float32))
    wme.update()
    WATER.hide_render = w <= 0.002


# ------------------------------------------------------------------ the seed: an achene, a beak and a parachute of
# fine hairs, built in code. A seed is drawn in its own frame (achene at the origin, beak up +z); open is how far the
# parachute is spread (0 folded up, 1 flat)
NBR, PER = 64, 5
BR_L, BEAK_Z, ACH_L = 0.0056, 0.0125, 0.0036


def seed_pts(R, t, open_):
    """The hairs of one seed, (NBR, PER, 3), the beak (1, 4, 3) and the achene (1, 4, 3), moved by rotation R and
    translation t."""
    el0 = mix(1.2, 0.12, open_)  # the hairs' angle up from flat
    br = []
    for k in range(NBR):
        a = k * math.tau / NBR + 0.37 * math.sin(k * 2.3)
        ln = BR_L * (0.92 + 0.08 * math.sin(k * 1.7))
        pts = []
        for j in range(PER):
            s = j / (PER - 1)
            el = el0 + 0.32 * s * s
            r = ln * s * math.cos(el)
            pts.append((r * math.cos(a), r * math.sin(a), BEAK_Z + ln * s * math.sin(el)))
        br.append(pts)
    br = np.array(br) @ np.array(R).T + np.array(t)
    bk_ = np.array([[(0, 0, ACH_L), (0, 0, ACH_L + 0.3 * (BEAK_Z - ACH_L)), (0, 0, ACH_L + 0.7 * (BEAK_Z - ACH_L)), (0, 0, BEAK_Z)]]) @ np.array(R).T + np.array(t)
    ac = np.array([[(0, 0, -0.0003), (0, 0, 0.0009), (0, 0, 0.0024), (0, 0, ACH_L)]]) @ np.array(R).T + np.array(t)
    return br, bk_, ac


BR_RAD = [0.000016, 0.000013, 0.00001, 0.000008, 0.000005]
BK_RAD = [0.00009, 0.00006, 0.00005, 0.00004]
AC_RAD = [0.00012, 0.00042, 0.00042, 0.00014]


class SeedSet:
    """Many seeds as three hair objects (hairs, beaks, achenes), their points rewritten on each frame."""

    def __init__(s, name, n, parent=None):
        s.n = n
        z = np.zeros((n * NBR, PER, 3))
        s.br = curves_obj(name + '_hair', z, PER, BR_RAD, M_BRISTLE, parent=parent)
        s.bk = curves_obj(name + '_beak', np.zeros((n, 4, 3)), 4, BK_RAD, M_BEAK, parent=parent)
        s.ac = curves_obj(name + '_achene', np.zeros((n, 4, 3)), 4, AC_RAD, M_ACHENE, parent=parent)

    def set(s, poses):
        """poses: (R, t, open) for each seed; a seed with t None is hidden far below."""
        brs, bks, acs = [], [], []
        for R, t, o in poses:
            if t is None:
                R, t, o = Matrix.Identity(3), (0, 0, -50), 1.0
            b, k, a = seed_pts(R, t, o)
            brs.append(b)
            bks.append(k)
            acs.append(a)
        for obj, arr in ((s.br, brs), (s.bk, bks), (s.ac, acs)):
            obj.data.position_data.foreach_set('vector', np.concatenate(arr).astype(np.float32).ravel())
            obj.data.update_tag()


def fib_dirs(n, zmin=-0.5):
    """Directions spread evenly over a sphere (a Fibonacci lattice), the bottom cap left for the stalk."""
    out, k = [], 0
    m = int(n / (1 - (zmin + 1) / 2)) + 2
    while len(out) < n and k < m:
        z = 1 - 2 * (k + 0.5) / m
        r = math.sqrt(max(0.0, 1 - z * z))
        a = k * GA
        if z > zmin:
            out.append(Vector((r * math.cos(a), r * math.sin(a), z)))
        k += 1
    return out


def axis_to(d):
    """The rotation that turns +z onto d."""
    return Vector((0, 0, 1)).rotation_difference(Vector(d).normalized()).to_matrix()


CLOCK_N, CLOCK_R0 = 128, 0.0032  # seeds on a clock; the receptacle they stand on
HEAD = Vector(PR['clock'])
HDIRS = fib_dirs(CLOCK_N + 1)
HERO_DIR = Vector(PR['seed']['off']).normalized()
hi_ = max(range(len(HDIRS)), key=lambda i: HDIRS[i].dot(HERO_DIR))
HERO_SLOT = HDIRS.pop(hi_)


def clock_poses(center, tilt, dirs, open_=0.42, gone=()):
    """The seeds of a clock head: each achene on the receptacle, its beak pointing out."""
    out = []
    for i, d in enumerate(dirs):
        if i in gone:
            out.append((None, None, None))
            continue
        dd = tilt @ d
        out.append((axis_to(dd), center + dd * CLOCK_R0, open_))
    return out


def sway(f, amp=1.0, ph=0.0):
    """The breeze leaning a stalk: a small rotation that grows when the wind does."""
    t = f / 24.0
    g = 0.4 + 0.6 * sm(PR['seed']['seed_detach_frame'] - 30, PR['seed']['seed_detach_frame'], f)
    ax = amp * g * (0.05 * math.sin(1.9 * t + ph) + 0.025 * math.sin(4.7 * t + 1.3 + ph))
    ay = amp * g * (0.035 * math.sin(1.3 * t + 2.0 + ph))
    return Matrix.Rotation(ay, 3, 'X') @ Matrix.Rotation(ax, 3, 'Y')


# the old plant by the wall: a leaf rosette, a stalk and its clock
OLD = Vector((HEAD.x - 0.012, HEAD.y + 0.028, -0.008))
put('oldrosette', SRC['dandelion_01__4'], OLD, (0, 0, 1.1), scale=1.15)
OLD_STALK = None
CLOCK = SeedSet('clock', CLOCK_N)
RECEPT = lathe('recept', [(0.0001, -0.0032), (0.0024, -0.0026), (0.0033, -0.0004), (0.0029, 0.0018), (0.0001, 0.0031)], M_RECEPT, 24)


def old_head(f):
    """Where the old clock's head is and how it leans on frame f."""
    R = sway(f)
    base = OLD + Vector((0, 0, 0.008))
    return base + R @ (HEAD - base), R


def old_stalk(f):
    c, R = old_head(f)
    base = OLD + Vector((0, 0, 0.006))
    pts = []
    for k in range(12):
        s = k / 11
        p = base.lerp(c - (R @ Vector((0, 0, 0.003))), s)
        bow = math.sin(math.pi * s) * 0.006
        pts.append(p + Vector((bow, -bow * 0.4, 0)))
    return pts


# the seed we follow
HERO = SeedSet('hero', 1)

# ------------------------------------------------------------------ the new plant (only where the seed landed in soil)
L = Vector(BK['path'][-1])


def leaf_mesh(name, length, width, teeth, n=26, m=9):
    """A dandelion leaf: long, narrow at the base, its edge cut into teeth that point back to the stem."""
    vs, fs = [], []
    for i in range(n):
        u = i / (n - 1)
        w = width * math.sin(math.pi * min(1.0, u ** 0.75)) ** 0.7
        if teeth:
            saw = (u * teeth) % 1.0
            w *= 1.0 + 0.55 * max(0.0, saw - 0.35) / 0.65 * (1 - u) * (u > 0.15)
        for j in range(m):
            v = (j / (m - 1)) * 2 - 1
            z = 0.12 * width * (1 - v * v) * 0.6 + 0.25 * length * math.sin(math.pi * u * 0.7) * 0.12
            vs.append((u * length, v * w, z - 0.18 * length * u * u * 0.3))
    for i in range(n - 1):
        for j in range(m - 1):
            fs.append((i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j))
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    return me


NEW = {}
if LATE and GROW:
    root = bpy.data.objects.new('newplant', None)
    sc.collection.objects.link(root)
    root.location = (L.x, L.y, -0.004)
    NEW['root'] = root
    NEW['cot'] = [put('cotyledon', leaf_mesh('cot', 0.009, 0.0032, 0), parent=root, m=M_COT) for _ in range(2)]
    NEW['ros'] = put('rosette', SRC['dandelion_01__4'], (0, 0, -0.004), (0, 0, 0.4), parent=root)
    NEW['stalk'] = None
    NEW['clock'] = SeedSet('newclock', CLOCK_N)
    NEW['recept'] = lathe('newrecept', [(0.0001, -0.0032), (0.0024, -0.0026), (0.0033, -0.0004), (0.0029, 0.0018), (0.0001, 0.0031)], M_RECEPT, 24)
    # the flower head: ray florets on the golden angle, their straps rewritten as they open and close
    NFL = 150
    fvs, ffs = [], []
    for i in range(NFL):
        for j in range(6):
            for k in range(3):
                fvs.append((0, 0, 0))
        b = i * 18
        for j in range(5):
            for k in range(2):
                ffs.append((b + j * 3 + k, b + j * 3 + k + 1, b + (j + 1) * 3 + k + 1, b + (j + 1) * 3 + k))
    fme = bpy.data.meshes.new('flower')
    fme.from_pydata(fvs, [], ffs)
    fme.shade_smooth()
    NEW['flower'] = put('flower', fme, m=M_YELLOW)
    NEW['bracts'] = put('bracts', bpy.data.meshes.new('bracts'), m=M_GREEN)


def flower_pts(center, R, open_, size):
    """Each ray floret a strap: rooted on a ring by the golden angle, the outer ones longer; open_ tilts them out."""
    out = []
    for i in range(150):
        q = i / 149
        a = i * GA
        r0 = 0.0012 + 0.0062 * math.sqrt(q)
        ln = (0.0065 + 0.0105 * q) * size
        wd = 0.0016 * size
        tilt = mix(0.1, mix(1.15, 1.42, q), open_)  # angle from vertical: closed straps stand up, open ones lie out
        ca, sa = math.cos(a), math.sin(a)
        rad = Vector((ca, sa, 0))
        side = Vector((-sa, ca, 0))
        for j in range(6):
            s = j / 5
            el = tilt + 0.25 * s * open_
            p = rad * (r0 + ln * s * math.sin(el)) + Vector((0, 0, ln * s * math.cos(el) * (1 - 0.15 * open_) + 0.0015 * (1 - q)))
            ww = wd * (0.55 + 0.45 * math.sin(math.pi * min(1.0, s * 1.15 + 0.08)))
            for k in range(3):
                v = (k - 1) * ww / 2
                dz = 0.00025 if k == 1 else 0.0
                out.append(center + R @ (p + side * v + Vector((0, 0, dz))))
    return out


def bract_mesh(center, R, closed, size):
    """The green bracts: inner ones cup the bud, outer ones turn down."""
    vs, fs = [], []
    nb = 22
    for i in range(nb):
        a = i * math.tau / nb + (0.14 if i % 2 else 0)
        inner = i % 2 == 0
        ln = (0.011 if inner else 0.008) * size
        el0 = mix(0.35, 2.3, 1 - closed) if inner else 2.5
        ca, sa = math.cos(a), math.sin(a)
        b0 = len(vs)
        for j in range(5):
            s = j / 4
            el = el0 + (0.15 * s if inner else 0.4 * s)
            p = Vector((ca, sa, 0)) * (0.0033 + ln * s * math.sin(el)) + Vector((0, 0, -0.002 + ln * s * math.cos(el)))
            w = 0.0012 * size * (1 - s * 0.85)
            for k in (-1, 1):
                vs.append(center + R @ (p + Vector((-sa, ca, 0)) * w * k))
        for j in range(4):
            fs.append((b0 + j * 2, b0 + j * 2 + 1, b0 + j * 2 + 3, b0 + j * 2 + 2))
    return vs, fs


exec(open(P('shots.py')).read())
