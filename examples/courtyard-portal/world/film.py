# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "A Door Opens in the Courtyard": one script, fifteen shots, 640 frames at 24 a second. Runs on kit.blend (op blender.render). Metres.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
DX = PR['door_x']  # the one number: where in the wall the door is
C = Vector(PR['cat'])
COL = Vector((PR['column'][0], PR['column'][1], 0))
CR = PR['column'][2]
O = Vector((DX + 0.43, 0, 0))
HX, HL = DX + 0.918, 0.97  # the middle of the opening; the hinge and the leaf's length
BW = Vector((DX + PR['bowl'][0], PR['bowl'][1], 0.034))
BR = PR['bowl'][2]
dxy = Vector((C.x, C.y, 0)) - O
L_ = dxy.length
dxy.normalize()  # the way the light comes in: from the door to the cat
q_ = COL - O
off = abs(q_.x * dxy.y - q_.y * dxy.x)
REACHED = off > CR + 0.10  # does the column keep the light off the cat?
FC = -dxy
SD = Vector((FC.y, -FC.x, 0))
CYAW = math.atan2(FC.x, -FC.y)  # the cat faces the door; SD is its right


def cp(a, b, z):
    return C + FC * a + SD * b + Vector((0, 0, z))


STOP = math.degrees(math.atan2(BW.y, HX - BW.x) + math.asin((BR + 0.035) / math.hypot(BW.y, HX - BW.x)))  # where the leaf meets the bowl
ENDCAT = Vector((DX + 0.08, 0.75, 0.032))


def leaf(f):
    """The one leaf that moves, in degrees. Each shot has its own piece of the swing."""
    if SHOT == 1:
        return 1.3
    if SHOT == 2:
        return key([(106, 1.3), (113, 1.3), (115, 3.4), (118, 2.8), (135, 16)], f)
    if SHOT == 3:
        return key([(136, 10), (165, 25)], f)
    if SHOT == 4:
        return key([(166, 22), (204, 82), (210, 84)], f)
    if SHOT == 5:
        return key([(211, 22), (240, 47)], f)
    if SHOT == 6:
        return key([(241, 33), (266, 58), (270, 60)], f)
    if SHOT == 7:
        return key([(271, 60), (300, 82)], f)
    if SHOT == 8:
        return key([(301, 84), (308, 84), (330, 60)], f)
    if SHOT == 9:
        return key([(331, 60), (360, 33)], f)
    if SHOT == 10:
        return key([(361, 46), (390, STOP + 6)], f)
    if SHOT == 11:
        return key([(391, STOP + 16), (411, STOP + 0.8), (412, STOP), (413, STOP + 0.5), (415, STOP)], f)
    if SHOT == 15 and REACHED:
        return key([(517, STOP), (529, STOP), (566, 60), (578, 63), (640, 64)], f)  # somebody opens it again
    return STOP


def gone(f):
    return SHOT in (14, 15) and REACHED  # the cat has left its step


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
    ro = (
        g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1]
        if have
        else (t('_rough') if 'tex_' + tex + '_rough' in bpy.data.images else 0.7)
    )
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro if rough is None else rough, Normal=nm).outputs[0])
    return m


M_WALL = tmat('wall', 'rustic_stone_wall_02', 1.9, (0.92, 0.95, 1.0), 0.75, 0.9, 1.6)
M_STONE = tmat('stone', 'slate_floor_03', 1.3, (0.9, 0.92, 0.95), 0.5, 0.95, 1.2)


def snowm(name, scale=0.8):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img('snow_02' + k), 'projection': 'BOX', 'projection_blend': 0.2}, _0=mp).outputs[0]

    nm = g.n('ShaderNodeNormalMap', Strength=0.8, Color=t('_nor')).outputs[0]
    gr = g.bump(g.noise(tc, 420.0, 3.0, 0.7), 0.0016, 0.6, nm)
    sp = g.math('GREATER_THAN', g.n('ShaderNodeTexVoronoi', Vector=tc, Scale=330.0).outputs[0], 0.62)
    c = g.mixc(
        1.0,
        g.mixc(0.62, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=0.3, Value=1.15).outputs[0], (0.86, 0.87, 0.88, 1)),
        (0.96, 0.98, 1.0, 1),
        'MULTIPLY',
    )
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=c,
            Roughness=g.n('ShaderNodeMapRange', _0=sp, _3=0.75, _4=0.18).outputs[0],
            Subsurface_Weight=0.35,
            Subsurface_Radius=(0.012, 0.016, 0.02),
            Subsurface_Scale=0.6,
            Normal=gr,
        ).outputs[0]
    )
    return m


M_SNOW = snowm('snow')


def snowcap(me, sel, T, nz=0.42, it=16, cuts=0):
    """Snow lying on a mesh: its upward faces, lifted into a soft pile that is thickest away from its own edge."""
    bm = bmesh.new()
    bm.from_mesh(me)
    if cuts:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < nz - 0.5 or not sel(f.calc_center_median())], context='FACES')
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0002)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True, smooth=0.6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.normal_update()
    bmesh.ops.delete(
        bm,
        geom=[f for f in bm.faces if f.normal.z + 0.16 * noise.noise(f.calc_center_median() * 55) < nz or not sel(f.calc_center_median())],
        context='FACES',
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0004)
    for f in bm.faces:
        f.material_index = 0
    if cuts:
        for _ in range(14):
            nb = {v: [e.other_vert(v).co.copy() for e in v.link_edges if e.is_boundary] for v in bm.verts if v.is_boundary}
            for v, q in nb.items():
                if len(q) == 2:
                    v.co = v.co * 0.4 + (q[0] + q[1]) * 0.3
        bmesh.ops.smooth_vert(
            bm, verts=[v for v in bm.verts if not v.is_boundary], factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True
        )
    bm.verts.ensure_lookup_table()
    w = [0.0 if v.is_boundary or not v.link_faces else 1.0 for v in bm.verts]
    for _ in range(it):
        w = [
            0.0 if v.is_boundary or not v.link_edges else sum(w[e.other_vert(v).index] for e in v.link_edges) / len(v.link_edges)
            for v in bm.verts
        ]
    for v, k in zip(bm.verts, w):
        v.co += Vector((0, 0, 1)) * T * math.sqrt(min(1, k * 1.5)) * (0.85 + 0.5 * noise.noise(v.co * 30)) - Vector((0, 0, 0.0012)) * (
            k == 0
        )
    out = bpy.data.meshes.new('snowcap')
    bm.to_mesh(out)
    bm.free()
    out.shade_smooth()
    return out


# ------------------------------------------------------------------ the ground: one sheet of snow, fine where the lens is
def waves(x, y, s, seed):
    r = random.Random(seed)
    h = np.zeros_like(x)
    for k in range(9):
        a = r.uniform(0, math.tau)
        w = s * (1 + k * 0.45)
        h += np.sin(x * w * math.cos(a) + y * w * math.sin(a) + r.uniform(0, 7)) / (1 + k * 0.7)
    return h / 2.4


PATH = [(C + FC * 0.20), (C + FC * 0.75 + SD * 0.03), (O + Vector((-0.10, -1.15, 0))), (O + Vector((-0.34, -0.28, 0)))]


def prints():
    out, pts = [], []
    seg = list(zip(PATH, PATH[1:]))
    for a, b in seg:
        n = max(1, int((b - a).length / 0.004))
        pts += [a.lerp(b, i / n) for i in range(n)]
    for i, j in enumerate(range(0, len(pts) - 3, 17)):
        d = (pts[min(j + 8, len(pts) - 1)] - pts[j]).normalized()
        s = Vector((-d.y, d.x, 0))
        out.append((pts[j] + s * (0.030 if i % 2 else -0.030), d))
    return out


def gh(x, y, pr=False):
    h = (
        0.030
        + 0.012 * waves(x, y, 2.2, 3)
        + 0.004 * waves(x, y, 11.0, 5)
        + 0.0012 * waves(x, y, 60.0, 8) * (1 if SHOT in (5, 6, 14) else 0.6)
    )
    h += 0.16 * np.exp(-np.clip(-y - 0.17, 0, 9) / 0.26) * (0.7 + 0.3 * np.sin(x * 2.3 + 1))
    for c, r in (((C.x, C.y), 0.27), ((COL.x, COL.y), CR + 0.02)):
        h += 0.055 * np.exp(-np.clip(np.hypot(x - c[0], y - c[1]) - r, 0, 9) / 0.10)
    u = np.clip((np.hypot((x - O.x + 0.2) / 1.25, (y + 0.1) / 0.75) - 0.55) / 0.5, 0, 1)
    h = h * (u * u * (3 - 2 * u)) + 0.006  # trodden and melted at the sill
    if pr:
        for p, d in prints():
            s = Vector((-d.y, d.x, 0))
            m = np.hypot(x - p.x, y - p.y) < 0.07
            if not m.any():
                continue
            X, Y = x[m], y[m]
            a = (X - p.x) * d.x + (Y - p.y) * d.y
            b = (X - p.x) * s.x + (Y - p.y) * s.y
            dip = np.exp(-(((a / 0.0135) ** 2 + (b / 0.0165) ** 2) ** 2))
            for ta, tb in ((0.020, -0.015), (0.027, -0.0055), (0.027, 0.0055), (0.020, 0.015)):
                dip = np.maximum(dip, 0.85 * np.exp(-((((a - ta) / 0.0068) ** 2 + ((b - tb) / 0.0058) ** 2) ** 2)))
            h[m] += -0.024 * dip + 0.006 * np.exp(-(((np.hypot(a - 0.008, b) - 0.036) / 0.008) ** 2))
    return h


FINE = {
    5: (0.2, 1.7, -2.9, -1.5, 0.007),
    6: (0.9, 1.6, -2.4, -1.7, 0.006),
    14: (0.35 + DX * 0.3, 1.75, -2.55, -0.75, 0.0055),
    11: (DX - 0.8, DX + 0.7, -1.0, -0.1, 0.007),
    12: (DX - 0.5, DX + 0.5, -0.6, -0.1, 0.007),
    15: (DX - 1.0, DX + 1.0, -1.7, -0.1, 0.010),
}.get(SHOT, (-0.4, 2.0, -3.2, -0.15, 0.018))


def axis(lo, hi, a, b, st):
    return np.unique(
        np.concatenate(
            [lo + (a - lo) * (1 - (1 - np.linspace(0, 1, 46)) ** 1.6), np.arange(a, b, st), b + (hi - b) * np.linspace(0, 1, 46) ** 1.6]
        )
    )


def sheet(name, X, Y, Z, m):
    n, k = X.shape
    i = np.arange(n * k).reshape(n, k)
    fs = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.stack([X, Y, Z], -1).reshape(-1, 3).tolist(), [], fs.tolist())
    me.shade_smooth()
    return put(name, me, m=m)


def ground():
    ax, ay = axis(-9, 9, FINE[0], FINE[1], FINE[4]), axis(-12, -0.02, FINE[2], FINE[3], FINE[4])
    X, Y = np.meshgrid(ax, ay, indexing='ij')
    sheet('ground', X, Y, gh(X, Y, SHOT == 14 and REACHED), M_SNOW)


ground()
# ------------------------------------------------------------------ the wall, its arch, the door
WY0, WY1, TOP = -0.16, 0.26, 3.4


def arch(r, x0=-0.045, zc=1.73, half=1.005):
    a0 = math.acos(min(1, half / 1.205))
    return [(x0 + r * math.cos(a0 + (math.pi - 2 * a0) * k / 40), zc + r * math.sin(a0 + (math.pi - 2 * a0) * k / 40)) for k in range(41)]


def wall():
    inner = [(p[0] + DX, p[1]) for p in arch(1.205 - 0.03)]
    xr, xl = inner[0][0], inner[-1][0]
    bm = bmesh.new()
    for y in (WY0, WY1):
        for poly in ([(xr, -0.1), (9, -0.1), (9, TOP), (xr, TOP), inner[0]], [(-9, -0.1), (xl, -0.1), inner[-1], (xl, TOP), (-9, TOP)]):
            bm.faces.new([bm.verts.new((x, y, z)) for x, z in poly])
        for a, b in zip(inner, inner[1:]):
            bm.faces.new([bm.verts.new((x, y, z)) for x, z in (a, b, (b[0], TOP), (a[0], TOP))])
    rim = [(xr, -0.1)] + inner + [(xl, -0.1)]
    for a, b in zip(rim, rim[1:]):
        bm.faces.new([bm.verts.new(p) for p in ((a[0], WY0, a[1]), (b[0], WY0, b[1]), (b[0], WY1, b[1]), (a[0], WY1, a[1]))])
    bm.faces.new([bm.verts.new(p) for p in ((-9, WY0, TOP), (9, WY0, TOP), (9, WY1, TOP), (-9, WY1, TOP))])
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new('wall')
    bm.to_mesh(me)
    bm.free()
    put('wall', me, m=M_WALL)
    rr = random.Random(11)
    blocks = [rbox('vs%d' % k, (0.26, 0.16, 0.235), 0.022, 8, (0.006, 0.0025), (9, 40), k) for k in range(5)]
    for k in range(13):  # the arch, stone by stone
        a = math.pi * (0.185 + 0.63 * k / 12)
        x, z = -0.045 + DX + 1.295 * math.cos(a), 1.73 + 1.295 * math.sin(a)
        o = put('vous', blocks[k % 5], (x, WY0 - 0.015 + rr.gauss(0, 0.006), z), (0, -(a - math.pi / 2), 0), m=M_STONE)
        o.scale = (1.02, 1, 1)
    for sx in (-1, 1):
        for k in range(10):
            o = put(
                'jamb',
                blocks[(k * 2 + (sx > 0)) % 5],
                (-0.045 + DX + sx * (1.105 + (0.03 if k % 2 else 0)), WY0 - 0.012 + rr.gauss(0, 0.006), 0.11 + k * 0.238),
                (0, 0, 0),
                m=M_STONE,
            )
            o.scale = (1.0 + (0.22 if k % 2 else 0), 1, 1)
    put('sill', rbox('sill', (2.0, 0.40, 0.09), 0.02, 18, (0.004, 0.002), (6, 30), 3), (DX - 0.045, 0.02, -0.012), m=M_STONE)
    X, V = np.meshgrid(np.linspace(-9, 9, 360), np.linspace(0, 1, 15), indexing='ij')
    Y = WY0 - 0.03 + (WY1 - WY0 + 0.06) * V
    sheet('topsnow', X, Y, TOP - 0.02 + (0.10 + 0.03 * waves(X, Y, 1.7, 4)) * np.sqrt(np.clip(4 * V * (1 - V), 0, 1)), M_SNOW)


wall()
put('frame', SRC['large_castle_door__0'], (DX, 0, 0))
put('leafL', SRC['large_castle_door__1'], (DX, 0, 0))
lm = SRC['large_castle_door__2']
lc = np.array([v.co for v in lm.vertices])
ll = np.array([v.co for v in SRC['large_castle_door__1'].vertices])
LY = float(np.median(ll[:, 1]))
k1, k0 = np.polyfit(lc[:, 0], lc[:, 1], 1)  # the scan stands ajar: this closes it
lm.transform(Matrix.Rotation(-math.atan(k1), 4, 'Z') @ Matrix.Translation((-0.918, -(k0 + k1 * 0.918), 0)))
print('NOTE leaf stood', round(math.degrees(math.atan(k1)), 1), 'open', flush=True)
LEAF = put('leafR', lm)
keyed(LEAF, lambda f: (Vector((HX, LY, 0)), Quaternion((0, 0, 1), -D(leaf(f)))))
# ------------------------------------------------------------------ the garden behind it: lit by its own sun, which nothing in the courtyard gets
FARROT, FARE, GSUN, SUNE = 200, 1.25, 6.5, 26000.0
SUNV = (C + Vector((0, 0, 0.12)) - (O + Vector((0, 0, 1.25)))).normalized()  # the way the light travels: through the door, down to the cat
GARD = bpy.data.collections.new('garden')


def gl(o):
    GARD.objects.link(o)
    return o


def garden():
    M_G = tmat('gpath', 'grass_path_2', 1.6, (1, 1, 1), 1.05, 1.15)
    gl(quad('gfloor', [(-9, 0.2, 0.032), (9, 0.2, 0.032), (9, 9, 0.032), (-9, 9, 0.032)], M_G))
    rr = random.Random(4)
    parts = {
        n: [k for k in SRC if k.rsplit('__', 1)[0] == n]
        for n in ('grass_medium_01', 'celandine_01', 'dandelion_01', 'flower_heliophila', 'fern_02', 'shrub_01')
    }
    for k in sum(parts.values(), []):
        co = np.array([v.co for v in SRC[k].vertices])
        SRC[k].transform(
            Matrix.Translation(
                (-float((co[:, 0].min() + co[:, 0].max()) / 2), -float((co[:, 1].min() + co[:, 1].max()) / 2), -float(co[:, 2].min()))
            )
        )
    for m in bpy.data.materials:  # the scans' leaves are waxed and a little dry: less shine, more green
        n_ = m.name.lower()
        b = next((q for q in m.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None) if m.use_nodes else None
        if not b or not any(k in n_ for k in ('grass_medium', 'celandine', 'dandelion', 'heliophila', 'fern', 'shrub')):
            continue
        b.inputs['Specular IOR Level'].default_value = 0.12
        if b.inputs['Base Color'].links:
            l_ = b.inputs['Base Color'].links[0].from_socket
            mx = m.node_tree.nodes.new('ShaderNodeMixRGB')
            mx.blend_type = 'MULTIPLY'
            mx.inputs[0].default_value = 1.0
            mx.inputs[2].default_value = (0.72, 1.0, 0.42, 1) if 'grass' in n_ else (0.9, 1.0, 0.75, 1)
            m.node_tree.links.new(l_, mx.inputs[1])
            m.node_tree.links.new(mx.outputs[0], b.inputs['Base Color'])

    def free(x, y):
        return math.hypot(x - (HX - DX), y) > 1.26 and math.hypot(x, y - 0.36) > 0.66 and math.hypot(x - 0.08, y - 0.75) > 0.46 and y > 0.42

    def sow(n, kinds, x0, x1, y0, y1, s0, s1):
        for _ in range(n):
            x, y = rr.uniform(x0, x1), y0 + (y1 - y0) * rr.random() ** 1.3
            if not free(x, y):
                continue
            gl(
                put(
                    'g',
                    SRC[rr.choice(kinds)],
                    (DX + x, y, 0.027),
                    (rr.gauss(0, 0.06), rr.gauss(0, 0.06), rr.uniform(0, 6.3)),
                    scale=rr.uniform(s0, s1),
                )
            )

    sow(420, parts['grass_medium_01'], -2.4, 3.0, 0.45, 5.0, 0.7, 1.35)
    sow(70, parts['celandine_01'], -1.6, 2.2, 0.5, 3.0, 0.8, 1.3)
    sow(70, parts['dandelion_01'], -1.6, 2.2, 0.5, 3.4, 0.8, 1.2)
    sow(60, parts['flower_heliophila'], -1.8, 2.4, 0.9, 4.0, 0.9, 1.5)
    sow(26, parts['fern_02'], -2.4, 3.0, 1.8, 5.0, 0.7, 1.2)
    for k in range(9):
        gl(
            put(
                'sh',
                SRC[parts['shrub_01'][0]],
                (DX - 3.0 + k * 0.8 + rr.gauss(0, 0.2), 4.6 + rr.random(), 0),
                (0, 0, rr.uniform(0, 6)),
                scale=rr.uniform(1.0, 1.7),
            )
        )
    m, g = mat('far')
    geo = g.n('ShaderNodeNewGeometry').outputs['Position']
    vec = g.n('ShaderNodeVectorMath', {'operation': 'SUBTRACT'}, _0=geo, _1=(DX + 0.4, -0.6, 0.9)).outputs[0]
    vec = g.n('ShaderNodeMapping', Vector=vec, Rotation=(0, 0, D(FARROT))).outputs[0]
    g.out(
        g.n(
            'ShaderNodeEmission',
            _0=g.mixc(
                1.0,
                g.n('ShaderNodeTexEnvironment', {'image': img('sunny_rose_garden')}, _0=vec).outputs[0],
                (1.0, 0.93, 0.80, 1),
                'MULTIPLY',
            ),
            _1=FARE,
        ).outputs[0]
    )
    vs = [(DX + 0.4 + 8 * math.sin(a), 0.4 + 7.5 * math.cos(a), z) for a in np.linspace(-1.45, 1.45, 40) for z in (-0.4, 5.2)]
    me = bpy.data.meshes.new('far')
    me.from_pydata(vs, [], [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(39)])
    fo = gl(put('far', me, m=m))
    fo.visible_shadow = False
    l = bpy.data.lights.new('gsun', 'SUN')
    l.energy = GSUN
    l.color = (1.0, 0.86, 0.62)
    l.angle = D(0.6)
    o = bpy.data.objects.new('gsun', l)
    sc.collection.objects.link(o)
    o.rotation_euler = SUNV.to_track_quat('-Z', 'Y').to_euler()
    o.light_linking.receiver_collection = GARD


garden()


def beam():
    l = bpy.data.lights.new('beam', 'SPOT')
    l.energy = SUNE
    l.color = (1.0, 0.80, 0.52)
    l.shadow_soft_size = 0.075
    l.spot_size = 2 * math.atan(1.75 / 15.0)
    l.spot_blend = 0.12
    o = bpy.data.objects.new('beam', l)
    sc.collection.objects.link(o)
    o.location = O + Vector((0, 0, 1.25)) - SUNV * 15.0
    o.rotation_euler = SUNV.to_track_quat('-Z', 'Y').to_euler()
    return o


beam()


# ------------------------------------------------------------------ the courtyard
def column():
    pr = [
        (CR + 0.07, -0.05),
        (CR + 0.07, 0.10),
        (CR + 0.03, 0.15),
        (CR + 0.005, 0.19),
        (CR, 0.5),
        (CR - 0.01, 1.9),
        (CR + 0.02, 1.95),
        (CR + 0.05, 2.0),
        (CR + 0.05, 2.1),
        (CR - 0.02, 2.13),
        (0.0, 2.15),
    ]
    pts = []
    for (r0, z0), (r1, z1) in zip(pr, pr[1:]):
        n = max(2, int(math.hypot(r1 - r0, z1 - z0) / 0.04))
        pts += [(mix(r0, r1, i / n), mix(z0, z1, i / n)) for i in range(n)]
    lathe('column', pts + [pr[-1]], M_STONE, 72, 0.012, (COL.x, COL.y, 0))
    lathe(
        'colsnow',
        [(0.0, 2.27), (CR * 0.5, 2.262), (CR * 0.9, 2.225), (CR + 0.04, 2.16), (CR + 0.055, 2.11)],
        M_SNOW,
        48,
        0.05,
        (COL.x, COL.y, 0),
    )


column()


def plinth():
    put('plinth', rbox('plinth', (0.52, 0.50, 0.24), 0.02, 14, (0.004, 0.002), (8, 40), 5), (C.x, C.y, C.z - 0.12), (0, 0, CYAW), m=M_STONE)
    u = np.linspace(-1, 1, 150)
    U, V = np.meshgrid(u, u, indexing='ij')
    X, Y = U * 0.255, V * 0.245
    e = np.clip(np.minimum(0.255 - abs(X), 0.245 - abs(Y)) / 0.035, 0, 1)
    T = 0.030 * np.sqrt(e) + 0.004 * waves(X, Y, 16, 6) * e
    d_ = np.minimum(
        np.hypot(X / 0.082, (Y - 0.045) / 0.092),
        np.minimum(np.hypot((X - 0.028) / 0.040, (Y + 0.085) / 0.055), np.hypot((X + 0.030) / 0.046, (Y + 0.075) / 0.058)),
    ) + 0.06 * waves(X, Y, 30, 9)
    q = np.clip((d_ - 1.0) / 0.30, 0, 1)
    o = sheet('psnow', X, Y, 0.0016 + T * np.sqrt(q) - 0.016 * (1 - e) ** 3, M_SNOW)
    o.location = C
    o.rotation_euler = (0, 0, CYAW)


plinth()


def snowy(name, loc, yaw, scale=1.0, T=0.03, parts=None):
    r = prop(name, loc, yaw, scale, parts)
    for c in list(r.children):
        put('cap', snowcap(c.data, lambda p: True, T / scale, 0.6), parent=r, m=M_SNOW)
    return r


def whole(name):
    best = max((k for k in SRC if k.rsplit('__', 1)[0] == name), key=lambda k: np.ptp([v.co.z for v in SRC[k].vertices]))
    co = np.array([v.co for v in SRC[best].vertices])
    SRC[best].transform(
        Matrix.Translation(
            (-float((co[:, 0].min() + co[:, 0].max()) / 2), -float((co[:, 1].min() + co[:, 1].max()) / 2), -float(co[:, 2].min()))
        )
    )
    return (int(best.rsplit('__', 1)[1]),)


BAR = whole('wooden_barrels_01')
snowy('wooden_barrels_01', (2.75, -0.70, 0.02), 20, 0.9, 0.05, BAR)
snowy('wooden_barrels_01', (3.50, -0.78, 0.02), 130, 0.9, 0.05, BAR)
snowy('wooden_bucket_01', (2.15, -0.62, 0.05), 30, 1.0, 0.02)
prop('wooden_broom', (-1.62, -0.30, 0.05), 90, 1.0, None, (0, -10))
snowy('planter_box_02', (-2.35, -0.55, 0.03), 0, 1.0, 0.03)
for k, (x, y, s) in enumerate(
    ((-2.2, -0.5, 0.8), (-2.5, -0.55, 0.9), (4.2, -0.8, 1.2), (-3.6, -0.8, 1.2), (2.2, -4.6, 1.3), (3.4, -5.2, 1.4), (0.2, -5.6, 1.3))
):
    prop('dry_branches_medium_01', (x, y, 0.08), 70 * k, s)
exec(open(P('shots.py')).read())
