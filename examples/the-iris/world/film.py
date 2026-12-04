# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "The Iris": one script, sixteen shots, 640 frames at 24 a second. Runs on kit.blend (op blender.render). Metres.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
SHOTS[17] = (701, 703)
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
CLOSE = PR['close_frame']  # the one number: the frame the iris closes
PHOTO = SHOT == 17  # the picture it takes, drawn once
SUN = SHOT in (5, 6, 7, 8, 9, 10, 11, 12, 13) or PHOTO
EVE = SHOT in (15, 16)
LC = Vector((0.0099, -0.046, 0.0338))  # the middle of the iris; the lens looks along -y
EYE = Vector((0.0099, -0.0705, 0.0338))


# ------------------------------------------------------------------ one number for the iris: how wide it is open, in mm
def iris(f):
    if SHOT == 1:
        return key([(1, 2.2), (14, 2.2), (19, 11.6), (46, 12.4), (60, 11.8), (84, 6.0), (90, 6.6), (108, 3.4)], f) + 0.25 * math.sin(
            f * 0.21
        )
    if SHOT == 2:
        return key([(109, 3.4), (111, 3.4), (115, 13.6), (124, 12.6), (132, 13.2)], f)
    if SHOT == 3:
        return key([(133, 12.6), (156, 10.0)], f)
    if SHOT == 4:
        return key([(157, 9.6), (164, 9.6), (178, 4.0)], f)
    if SHOT == 5:
        return key([(181, 4.0), (196, 4.2), (200, 2.2), (204, 8.4), (216, 9.2)], f)
    if SHOT == 6:
        return 9.2
    if SHOT == 7:
        return key([(241, 9.2), (252, 9.2), (256, 12.4), (264, 12.0)], f)
    if SHOT == 8:
        return 12
    if SHOT == 9:
        return key([(301, 12.4), (306, 12.4), (320, 4.2)], f)
    if SHOT in (10, 11):
        return 12.6
    if SHOT == 12 or PHOTO:
        return key([(397, 11.0), (404, 13.4), (432, 13.0)], f)
    if SHOT == 13:
        if f >= CLOSE:
            return key([(CLOSE, 13.0), (CLOSE + 2, 0.15), (CLOSE + 9, 0.15), (CLOSE + 13, 10.8), (CLOSE + 22, 11.6)], f)
        return key([(433, 13.0), (CLOSE, 13.0)], f) + 0.12 * math.sin(f * 0.5)
    if SHOT == 15:
        return key([(493, 7.0), (528, 7.4)], f)
    if SHOT == 16:
        return key([(529, 7.2), (560, 7.0), (572, 10.2), (600, 9.6), (640, 8.4)], f) + 0.2 * math.sin(f * 0.10)
    return 10


def ring(f):
    """The focus ring's turn, in degrees."""
    if SHOT == 1:
        return key([(14, 0), (24, 14), (48, 26), (64, 22), (100, 0)], f)
    if SHOT == 2:
        return key([(112, 0), (124, 26), (132, 22)], f)
    if SHOT == 7:
        return key([(241, 0), (246, 0), (262, 64)], f)
    if SHOT == 9:
        return key([(301, 40), (312, 18), (324, 10)], f)
    if SHOT == 13:
        return key([(433, 30), (440, 36)], f)
    if SHOT == 16:
        return key([(566, 0), (584, -16)], f)
    return 0


# ------------------------------------------------------------------ the camera: a scanned body, its lens glass taken out and an iris put in
def cam_prop():
    src = SRC['Camera_01__0']
    nm = [m.name if m else '' for m in src.materials]

    def part(name, keep):
        me = src.copy()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[q for q in bm.faces if not keep(q)], context='FACES')
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        return o

    isglass = lambda q: nm[q.material_index] == 'Camera_01_lens' and q.calc_center_median().y < -0.02
    front = lambda q: q.calc_center_median().y < -0.0425

    def lettered(q):
        c = q.calc_center_median()
        return c.y < -0.0570 and math.hypot(c.x - LC.x, c.z - LC.z) < 0.0248  # the maker's name goes; our own ring is put there

    body = part('body', lambda q: not isglass(q) and not lettered(q) and not (front(q) and nm[q.material_index] == 'Camera_01_lens_body'))
    fr = part('ring', lambda q: front(q) and not lettered(q) and nm[q.material_index] == 'Camera_01_lens_body')
    piv = bpy.data.objects.new('ringp', None)
    sc.collection.objects.link(piv)
    piv.location = LC
    fr.parent = piv
    fr.location = -LC
    keyed(piv, lambda f: (LC, Quaternion((0, 1, 0), D(ring(f)))))
    put('strap', SRC['Camera_01__1'])
    return body


def inside(parent, k=1.0):
    """The inside of the lens: a black cone, twelve blades, the dark behind them."""
    M_BLK, g = mat('lensblack')
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=(0.006, 0.006, 0.007, 1) if not POV else (0.0005, 0.0005, 0.0005, 1),
            Specular_IOR_Level=0.5 if not POV else 0.0,
            Roughness=0.42,
            Normal=g.bump(
                g.n(
                    'ShaderNodeTexWave',
                    {'wave_type': 'BANDS', 'bands_direction': 'Z'},
                    Vector=g.n('ShaderNodeTexCoord').outputs['Object'],
                    Scale=620.0,
                ).outputs[1],
                0.0003,
                0.6,
            ),
        ).outputs[0]
    )
    c1 = lathe(
        'cone',
        [
            (0.0190 * k, 0.0150 * k),
            (0.0183 * k, 0.0125 * k),
            (0.0150 * k, 0.0030 * k),
            (0.0138 * k, 0.0012 * k),
            (0.0139 * k, -0.0005 * k),
            (0.0170 * k, -0.0010 * k),
        ],
        M_BLK,
        96,
    )
    c2 = lathe('tube', [(0.0160 * k, -0.0030 * k), (0.0142 * k, -0.0034 * k), (0.0135 * k, -0.0150 * k), (0.0, -0.0152 * k)], M_BLK, 64)
    for o in (c1, c2):
        o.parent = parent
    N, Rp, r0, w, span = 12, 0.0150 * k, 0.0140 * k, 0.0080 * k, 172
    for i in range(N):
        M_BL, g = mat('blade%d' % i)
        tc = g.n('ShaderNodeTexCoord').outputs['Object']
        v = 0.30 + 0.07 * random.Random(i).random()
        g.out(
            g.n(
                'ShaderNodeBsdfPrincipled',
                Base_Color=(v, v * 0.98, v * 0.95, 1),
                Metallic=0.92,
                Roughness=g.math('ADD', 0.30, g.math('MULTIPLY', g.noise(tc, 900.0, 3.0), 0.18)),
                Anisotropic=0.4,
                Normal=g.bump(g.noise(g.n('ShaderNodeMapping', Vector=tc, Scale=(1, 12, 1)).outputs[0], 1500.0, 2.0), 0.00004, 0.25),
            ).outputs[0]
        )
        vs, fs, m_ = [], [], 44
        for q in range(m_ + 1):
            p = q / m_
            a = D(span * p)
            ww = w * (0.55 + 0.45 * min(1, p * 5) if p < 0.2 else 1.0) * (1 - 0.35 * max(0, (p - 0.8) / 0.2))
            z = 0.0016 * k * p
            vs += [((r0 * math.cos(a) - Rp), r0 * math.sin(a), z), (((r0 + ww) * math.cos(a) - Rp), (r0 + ww) * math.sin(a), z)]
        for q in range(m_):
            fs.append((2 * q, 2 * q + 1, 2 * q + 3, 2 * q + 2))
        me = bpy.data.meshes.new('blade')
        me.from_pydata(vs, [], fs)
        me.shade_smooth()
        sd = put('blade', me, m=M_BL)
        so = sd.modifiers.new('t', 'SOLIDIFY')
        so.thickness = 0.00007 * k
        th = math.tau * i / N
        sd.parent = parent

        def turn(f, th=th):
            d = r0 - iris(f) * 0.001 * k
            return Vector((Rp * math.cos(th), Rp * math.sin(th), -0.0014 * k)), Quaternion(
                (0, 0, 1), th + 2 * math.asin(max(0, min(0.9, d / (2 * Rp))))
            )

        keyed(sd, turn, eps=0.5)


def glassm(name, f0, f1, col0, col1, rough=0.0):
    """A coated element: what it lets through, and what little of the street it gives back, in the coating's colours."""
    m, g = mat(name)
    lw = g.n('ShaderNodeLayerWeight', Blend=0.5).outputs[1]
    fac = g.math('ADD', f0, g.math('MULTIPLY', g.math('POWER', lw, 2.6), f1))
    g.out(
        g.n(
            'ShaderNodeMixShader',
            _0=fac,
            _1=g.n('ShaderNodeBsdfTransparent', Color=(0.97, 0.98, 1.0, 1)).outputs[0],
            _2=g.n('ShaderNodeBsdfGlossy', Color=g.ramp(lw, [(0.05, col0), (0.6, col1), (0.95, (1, 1, 1))]), Roughness=rough).outputs[0],
        ).outputs[0]
    )
    return m


def cap(name, r, sag, m, z0, parent, n=64, rings=20, flip=1):
    """A slice of a sphere, its middle standing sag above its rim."""
    vs, fs = [(0, 0, sag)], []
    Rc = (r * r + sag * sag) / (2 * abs(sag))
    for i in range(1, rings + 1):
        q = r * i / rings
        z = math.copysign(math.sqrt(max(0, Rc * Rc - q * q)) - (Rc - abs(sag)), sag)
        for k in range(n):
            a = math.tau * k / n
            vs.append((q * math.cos(a), q * math.sin(a), z))
    for k in range(n):
        fs.append((0, 1 + k, 1 + (k + 1) % n))
    for i in range(rings - 1):
        for k in range(n):
            a = 1 + i * n
            q = (k + 1) % n
            fs.append((a + k, a + n + k, a + n + q, a + q))
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    return put(name, me, (0, 0, z0), m=m, parent=parent)


POV = SHOT in (3, 12) or PHOTO


def front_ring(parent):
    """The ring round the front glass, with what is engraved on it."""
    M, g = mat('bezel')
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=(0.010, 0.010, 0.011, 1),
            Roughness=0.36,
            Normal=g.bump(g.noise(g.n('ShaderNodeTexCoord').outputs['Object'], 900.0, 3.0), 0.00008, 0.4),
        ).outputs[0]
    )
    o = lathe(
        'bezel',
        [(0.0183, 0.0100), (0.0186, 0.0118), (0.0190, 0.0130), (0.0246, 0.0200), (0.0250, 0.0206), (0.0256, 0.0236), (0.0260, 0.0243)],
        M,
        128,
    )
    o.parent = parent
    W, g = mat('engraved')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.72, 0.72, 0.70, 1), Roughness=0.6).outputs[0])
    slope = math.atan2(0.0070, 0.0056)
    for text, a0, st in (('THE  IRIS', 128, 1), ('50 mm   1 : 1.4', -52, 1)):
        n = len(text)
        step = 8.2
        for i, ch in enumerate(text):
            if ch == ' ':
                continue
            c = bpy.data.curves.new('t', 'FONT')
            c.body = ch
            c.size = 0.0030
            c.align_x = 'CENTER'
            c.align_y = 'CENTER'
            c.extrude = 0.00003
            c.materials.append(W)
            t = bpy.data.objects.new('t', c)
            sc.collection.objects.link(t)
            t.parent = parent
            a = D(a0 - (i - (n - 1) / 2) * step)
            r = 0.0221
            z = 0.0130 + (r - 0.0190) / 0.0056 * 0.0070 + 0.00010
            t.location = (r * math.cos(a), r * math.sin(a), z)
            t.rotation_euler = (Matrix.Rotation(a - math.pi / 2, 3, 'Z') @ Matrix.Rotation(slope, 3, 'X')).to_euler()


HEAD = bpy.data.objects.new('lens', None)
sc.collection.objects.link(HEAD)
HEAD.location = LC
HEAD.rotation_euler = (D(90), 0, 0)
if not POV and SHOT != 14:
    cam_prop()
    inside(HEAD)
    cap('front', 0.0186, 0.0072, glassm('coat1', 0.165 if SHOT == 13 else 0.060, 0.55, (0.55, 0.62, 1.0), (1.0, 0.72, 0.95)), 0.0125, HEAD)
    cap('second', 0.0150, -0.0030, glassm('coat2', 0.030, 0.25, (1.0, 0.66, 0.30), (0.5, 0.9, 1.0)), 0.0115, HEAD)
    front_ring(HEAD)
    pl = bpy.data.lights.new('inlight', 'POINT')
    pl.energy = 0.0022
    pl.shadow_soft_size = 0.002
    pl.color = (0.86, 0.93, 1.0)
    po = bpy.data.objects.new('inlight', pl)
    sc.collection.objects.link(po)
    po.parent = HEAD
    po.location = (-0.0085, 0.0105, 0.0105)
    po.visible_camera = False
    po.visible_glossy = True
    cap('rear', 0.0134, 0.0050, glassm('coat3', 0.045, 0.3, (0.35, 0.75, 0.55), (0.9, 0.6, 1.0)), -0.0100, HEAD)


# ------------------------------------------------------------------ the street: ground of setts, a wall with shutters, the stall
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


def box(name, c, d, m, bev=0.003, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=d, verts=bm.verts)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=2, affect='EDGES')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return put(name, me, c, rot, m=m)


GZ = -0.80
WY = -6.0
M_FAC = tmat('facade', 'yellow_plaster_02', 2.6, (1.0, 0.93, 0.86), 0.75)
M_FAC2 = tmat('facade2', 'worn_plaster_wall', 3.0, (0.98, 0.90, 0.86), 0.8)
M_SHUT = tmat('shut', 'wood_shutter', 1.6, (0.62, 0.82, 0.86), 0.45, 1.0)
TOP = 5.6
box('facade', (3.6, WY - 0.2, (GZ + TOP) / 2), (9.6, 0.4, TOP - GZ), M_FAC, 0.02)
box('plinth', (3.6, WY + 0.02, GZ + 0.22), (9.6, 0.1, 0.44), tmat('plinth', 'worn_plaster_wall', 1.8, (0.62, 0.60, 0.60), 0.3), 0.02)
M_DARK, g = mat('dark')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.012, 0.012, 0.014, 1), Roughness=0.3).outputs[0])
M_STONE = tmat('stone', 'worn_plaster_wall', 1.4, (0.92, 0.88, 0.82), 0.4)


def window(x, z, w, h, open_=0.0):
    box('hole', (x, WY + 0.012, z), (w, 0.03, h), M_DARK, 0.002)
    for s_ in (-1, 1):
        box('jamb', (x + s_ * (w / 2 + 0.05), WY + 0.03, z), (0.10, 0.09, h + 0.2), M_STONE, 0.008)
        a = D(open_) * s_
        box(
            'leaf',
            (x + s_ * (w / 2 - (w / 4) * math.cos(a) * 1.0), WY + 0.06 + abs(math.sin(a)) * w / 4, z),
            (w / 2 - 0.012, 0.04, h - 0.02),
            M_SHUT,
            0.006,
            (0, 0, -a),
        )
    for s_ in (-1, 1):
        box('lintel', (x, WY + 0.03, z + s_ * (h / 2 + 0.05)), (w + 0.2, 0.10, 0.10), M_STONE, 0.008)


for x, o_ in ((0.10, 0), (1.75, 24), (3.4, 0), (5.0, 10)):
    window(x, GZ + 1.75, 0.92, 1.35, o_)
for x in (0.10, 1.75, 3.4):
    window(x, GZ + 4.4, 0.92, 1.5, 0)
M_GR, g = mat('grout')
tc = g.n('ShaderNodeTexCoord').outputs['Object']
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.ramp(g.noise(tc, 30.0, 6.0), [(0.3, (0.030, 0.026, 0.022)), (0.7, (0.085, 0.075, 0.062))]),
        Roughness=0.95,
        Normal=g.bump(g.noise(tc, 120.0, 4.0), 0.004),
    ).outputs[0]
)
M_COB = tmat('cobbles', 'cobblestone_floor_08', 2.2, (0.86, 0.88, 0.92), 0.5)
quad(
    'ground',
    [(-14, -14, GZ - 0.002), (14, -14, GZ - 0.002), (14, 1.2, GZ - 0.002), (-14, 1.2, GZ - 0.002)],
    M_COB if SHOT not in (10,) else M_GR,
)


def setts():
    """The paving, stone by stone, where the lens comes down to it."""
    M, g = mat('sett')
    oi = g.n('ShaderNodeObjectInfo').outputs['Random']
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    n1 = g.noise(tc, 38.0, 6.0, 0.6)
    n2 = g.noise(tc, 210.0, 5.0, 0.6)
    c = g.mixc(
        1.0,
        g.ramp(
            oi, [(0.0, (0.070, 0.070, 0.074)), (0.4, (0.125, 0.118, 0.110)), (0.75, (0.175, 0.160, 0.145)), (1.0, (0.10, 0.104, 0.115))]
        ),
        g.ramp(
            g.math('ADD', g.math('MULTIPLY', n1, 0.6), g.math('MULTIPLY', n2, 0.4)),
            [(0.35, (0.55, 0.55, 0.57)), (0.62, (1.15, 1.12, 1.08))],
        ),
        'MULTIPLY',
    )
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=c,
            Roughness=g.math('ADD', 0.34, g.math('MULTIPLY', n2, 0.34)),
            Normal=g.bump(g.math('ADD', n1, g.math('MULTIPLY', n2, 0.35)), 0.006, 0.7),
        ).outputs[0]
    )
    ms = [rbox('sett', (0.112, 0.098, 0.09), 0.022, 10, (0.007, 0.0025), (16, 70), s) for s in range(7)]
    rr = random.Random(5)
    y = -5.9
    while y < -2.6:
        x = -2.4 + rr.uniform(0, 0.1)
        while x < 3.6:
            o = put(
                'sett',
                rr.choice(ms),
                (x, y + rr.gauss(0, 0.004), GZ - 0.041 + rr.gauss(0, 0.004)),
                (rr.gauss(0, 0.035), rr.gauss(0, 0.035), rr.gauss(0, 0.05) + rr.choice((0, math.pi))),
            )
            o.data.materials or o.data.materials.append(M)
            o.scale = (rr.uniform(0.9, 1.06), 1, 1)
            x += 0.120 * o.scale.x
        y += 0.106


if SHOT == 10:
    setts()
# the stall: a board under linen, a blue wall behind it, what nobody has bought
M_LIN, g = mat('linen')
tc = g.n('ShaderNodeTexCoord').outputs['Object']
mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / 0.42,) * 3).outputs[0]


def lt(k):
    return g.n('ShaderNodeTexImage', {'image': img('rough_linen' + k), 'projection': 'BOX', 'projection_blend': 0.1}, _0=mp).outputs[0]


g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.mixc(
            1.0,
            g.n('ShaderNodeHueSaturation', Color=lt('_diff'), Saturation=0.35, Value=1.15).outputs[0],
            (0.60, 0.62, 0.66, 1),
            'MULTIPLY',
        ),
        Roughness=0.9,
        Sheen_Weight=0.3,
        Normal=g.n('ShaderNodeNormalMap', Strength=0.9, Color=lt('_nor')).outputs[0],
    ).outputs[0]
)
nu, nv = 220, 150
U, V = np.meshgrid(np.linspace(-1.1, 1.1, nu), np.linspace(0, 1, nv), indexing='ij')
s_ = V * 1.05
top = 0.80
yy = np.where(s_ < top, 0.55 - s_, 0.55 - top - 0.010 - 0.004 * np.sin(U * 24))
zz = np.where(s_ < top, 0, -(s_ - top))
yy = yy - np.where(s_ >= top, 0.012 * np.sin(U * 17 + 1) * np.clip((s_ - top) * 6, 0, 1), 0)
wr = 0.0010 * np.sin(U * 31 + 3 * np.sin(V * 9)) * np.sin(V * 21 + U * 3) + 0.0006 * np.sin(U * 73 - V * 40)
rim = np.clip((np.hypot(U - 0.01, yy + 0.0) - 0.14) / 0.06, 0, 1)
zz = zz + wr * rim * (s_ < top) - 0.0003
me = bpy.data.meshes.new('cloth')
C_ = np.stack([U, yy, zz], -1)
me.from_pydata(
    C_.reshape(-1, 3).tolist(),
    [],
    [(i * nv + j, i * nv + j + 1, (i + 1) * nv + j + 1, (i + 1) * nv + j) for i in range(nu - 1) for j in range(nv - 1)],
)
me.shade_smooth()
put('cloth', me, m=M_LIN)
box('board', (0, 0.17, -0.03), (2.16, 0.74, 0.04), tmat('wood', 'wood_shutter', 0.9, (0.6, 0.5, 0.4), 0.6), 0.005)
quad(
    'backwall',
    [(-4, 0.86, GZ - 0.1), (4, 0.86, GZ - 0.1), (4, 0.86, 3.2), (-4, 0.86, 3.2)],
    tmat('back', 'blue_plaster_weathered', 2.0, (0.94, 0.95, 1.0), 0.85),
)
if not POV:
    prop('mantel_clock_01', (-0.235, 0.22, 0), 24, 0.9)
    prop('carved_wooden_elephant', (-0.128, 0.045, 0.0), 52, 0.95)
    prop('brass_vase_02', (0.37 if EVE else 0.245, 0.26, 0), 0, 0.62)
    prop('wooden_lantern_01', (0.43, 0.20, 0), -20, 0.72)
    prop('vintage_binocular', (0.175, 0.055, 0.0225), -28, 0.8)
    prop('brass_candleholders', (-0.40, 0.30, 0), 0, 0.75, (1,))
    prop('fancy_picture_frame_01', (0.02, 0.43, 0.21), 0, 0.9, None, (-8, 0))
    prop('antique_ceramic_vase_01', (-0.56, 0.12, 0), 0, 0.7)
    prop('marble_bust_01', (0.66, 0.30, 0.0), 120, 0.75)
    for k, (i_, z_, yw_) in enumerate(((1, 0.0, 80), (4, 0.030, 97), (7, 0.052, 84))):
        r_ = prop('book_encyclopedia_set_01', (0, 0, 0), 0, 0.80, (i_,))
        o = r_.children[0]
        co = np.array([v.co for v in o.data.vertices])
        c0 = (co.min(0) + co.max(0)) / 2
        o.data = o.data.copy()
        o.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Y') @ Matrix.Translation(-Vector(c0)))
        hz = (co.max(0) - co.min(0))[0] / 2 * 0.80
        r_.location = (-0.33, 0.02, z_ + hz)
        r_.rotation_euler = (0, 0, D(yw_))
    prop('vintage_pocket_watch', (0.305, -0.030, 0.0285), 12, 0.95, None, (-9, 0))
exec(open(P('shots.py')).read())
