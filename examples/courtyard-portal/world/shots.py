# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# shots.py: what happens in each shot: the cat, its snow, the butterfly, the bowl, the shadow, the falling snow, the camera, the light
CAT = SRC['concrete_cat_statue__0']
cc = np.array([v.co for v in CAT.vertices])
CAT.transform(
    Matrix.Translation(
        (-float((cc[:, 0].min() + cc[:, 0].max()) / 2), -float((cc[:, 1].min() + cc[:, 1].max()) / 2), -float(cc[:, 2].min()))
    )
)
cc = np.array([v.co for v in CAT.vertices])


def top(sel):
    i = np.where(sel)[0]
    return Vector(cc[i[np.argmax(cc[i, 2])]])


EAR = top(cc[:, 0] < -0.02)
EAR2 = top(cc[:, 0] > 0.02)
HEAD = Vector((0, float(cc[cc[:, 2] > 0.2][:, 1].mean()), 0.215))
FRONT = float(cc[:, 1].min())
print(
    'NOTE cat',
    len(CAT.vertices),
    'ears',
    [round(v, 3) for v in EAR],
    [round(v, 3) for v in EAR2],
    'head',
    round(HEAD.y, 3),
    'front',
    round(FRONT, 3),
    'stop',
    round(STOP, 1),
    'light reaches',
    REACHED,
    round(off, 3),
    'cat yaw',
    round(math.degrees(CYAW), 1),
    'sun down',
    round(math.degrees(math.asin(-SUNV.z)), 1),
    flush=True,
)
IN = SHOT == 15 and REACHED
CPOS = ENDCAT if IN else C
CY = math.radians(8) if IN else CYAW
CATO = put('cat', CAT, CPOS, (0, 0, CY))
CATO.hide_render = gone(F0) and not IN
if IN:
    gl(CATO)
M4 = Matrix.Translation(CPOS) @ Matrix.Rotation(CY, 4, 'Z')


def hp(v):
    return M4 @ Vector(v)  # a point on the cat, in the courtyard


HEADP = hp(HEAD)
MUZ = float(cc[(abs(cc[:, 0] - 0.005) < 0.03) & (cc[:, 2] > 0.19) & (cc[:, 2] < 0.235)][:, 1].min())
FACE = hp((0, MUZ + 0.014, 0.215))
PAWS = hp((0, FRONT + 0.03, 0.025))
EARP = hp(EAR + Vector((0, 0, 0.002)))


# ------------------------------------------------------------------ the snow on it
def capfall(f):
    """How far the snow on its head has gone: it creeps, then it goes."""
    if SHOT != 13:
        return Vector((0, 0, 0)), 0.0
    t = max(0, f - 470) / 24.0
    s = 0.006 * sm(462, 470, f) + min(0.10, 1.3 * t * t)
    fall = max(0, t - 0.20)
    return Vector((0.02 * s, -s, -0.35 * max(0, s - 0.03) - 4.9 * fall * fall)), D(50) * sm(470, 480, f)


if not CATO.hide_render and not IN:
    cap = put('headsnow', snowcap(CAT, lambda p: p.z > 0.19, 0.020, 0.40, 60, 3), C, m=M_SNOW)
    body = put('backsnow', snowcap(CAT, lambda p: p.z <= 0.19 and p.y > -0.02, 0.018, 0.45, 40, 2), C, (0, 0, CYAW), m=M_SNOW)
    if SHOT in (14, 15):
        cap.hide_render = True
    piv = Vector((0, FRONT + 0.06, 0.25))
    q0 = Quaternion((0, 0, 1), CYAW)

    def cf(f):
        d, a = capfall(f)
        q = Quaternion((1, 0, 0), a)
        return C + q0 @ (piv + d - q @ piv), q0 @ q

    keyed(cap, cf)
    if SHOT == 13:
        rr = random.Random(6)
        me = bpy.data.meshes.new('crumb')
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1)
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.materials.append(M_SNOW)
        for k in range(150):
            p0 = Vector((rr.gauss(0, 0.035), FRONT + 0.05 + rr.uniform(-0.03, 0.05), rr.uniform(0.225, 0.27)))
            v = Vector((rr.gauss(0, 0.12), rr.uniform(-0.40, -0.05), rr.uniform(-0.1, 0.18)))
            t0 = 470 + rr.uniform(0, 12)
            r_ = rr.uniform(0.0006, 0.0026) * (1 if k % 9 else 1.8)
            o = put('crumb', me)

            def cr(f, p0=p0, v=v, t0=t0, r_=r_):
                t = (f - t0) / 24.0
                if t < 0:
                    return C + q0 @ p0, Quaternion(), 0.0
                p = p0 + v * t + Vector((0, 0, -4.9 * t * t))
                return C + q0 @ Vector((p.x, p.y, max(p.z, 0.02 if p.y > -0.2 else -0.12))), Quaternion(), r_

            keyed(o, cr, scale=True)


# ------------------------------------------------------------------ the bowl and the milk
def bowl_at(f):
    if SHOT == 11:
        u = key([(394, 1.0), (404, 0.10), (408, 0.0)], f)
        return Vector((BW.x - 0.015 * u, BW.y + 0.62 * u, BW.z + 0.001 * math.sin(f * 2.1) * (u > 0.05)))
    return BW


def ripple(f):
    if SHOT == 11:
        return 0.0016 * math.exp(-max(0, f - 404) / 9.0) * (f > 394)
    if SHOT == 12:
        return 0.0013 * math.exp(-(f - 427) / 14.0)
    return 0.0


if SHOT in (11, 12, 13, 14, 15):
    r = BR
    M_EN, g = mat('enamel')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    z_ = g.n('ShaderNodeSeparateXYZ', _0=tc).outputs[2]
    chip = g.math('GREATER_THAN', g.noise(tc, 62.0, 5.0), 0.66)
    rim = g.sstep(z_, 0.0535, 0.0545)
    c = g.mixc(rim, (0.86, 0.85, 0.80, 1), (0.035, 0.06, 0.16, 1))
    c = g.mixc(g.math('MULTIPLY', chip, 0.9), c, (0.045, 0.028, 0.022, 1))
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.16, Coat_Weight=0.5, Normal=g.bump(g.noise(tc, 35.0, 3.0), 0.0006, 0.4)
        ).outputs[0]
    )
    pr = [
        (0.0, 0.004),
        (r * 0.50, 0.004),
        (r * 0.55, 0.0),
        (r * 0.60, 0.0),
        (r * 0.63, 0.006),
        (r * 0.80, 0.028),
        (r * 0.94, 0.050),
        (r * 0.985, 0.0555),
        (r * 1.0, 0.0570),
        (r * 0.995, 0.0585),
        (r * 0.975, 0.0580),
        (r * 0.91, 0.0500),
        (r * 0.77, 0.029),
        (r * 0.58, 0.010),
        (0.0, 0.0085),
    ]
    pp = []
    for (a, b), (a2, b2) in zip(pr, pr[1:]):
        pp += [(mix(a, a2, i / 4), mix(b, b2, i / 4)) for i in range(4)]
    BOWL = lathe('bowl', pp + [pr[-1]], M_EN, 96)
    M_MILK, g = mat('milk')
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=(0.93, 0.90, 0.83, 1),
            Roughness=0.12,
            Subsurface_Weight=1.0,
            Subsurface_Radius=(0.02, 0.016, 0.012),
            Subsurface_Scale=0.35,
            IOR=1.35,
        ).outputs[0]
    )
    nr, na = 60, 96
    R_ = np.linspace(0, r * 0.895, nr)
    A_ = np.linspace(0, math.tau, na, endpoint=False)
    RR, AA = np.meshgrid(R_, A_, indexing='ij')
    mb = np.stack([RR * np.cos(AA), RR * np.sin(AA), np.full_like(RR, 0.0475)], -1)
    idx = np.arange(nr * na).reshape(nr, na)
    fs = np.stack([idx[:-1], idx[1:], np.roll(idx, -1, 1)[1:], np.roll(idx, -1, 1)[:-1]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new('milk')
    me.from_pydata(mb.reshape(-1, 3).tolist(), [], fs.tolist())
    me.shade_smooth()
    MILK = put('milk', me, m=M_MILK)
    for o in (BOWL, MILK):
        keyed(o, lambda f: (bowl_at(f), Quaternion((0, 0, 1), 0.4)))
    if SHOT in (11, 12):
        MILK.shape_key_add(name='Basis')
        for f in range(F0 - 2, F1 + 3):
            a = ripple(f)
            z = (
                a * (np.sin(RR * 260 - (f - 400) * 0.95) * np.exp(-RR * 12) + 0.5 * np.sin(RR * np.cos(AA) * 120 - f * 1.1))
                + 0.0475
                + 0.006 * a / 0.0016 * (RR * np.sin(AA) / r) * math.cos((f - 404) * 0.75)
            )
            co = mb.copy()
            co[..., 2] = z
            k = MILK.shape_key_add(name='m%d' % f, from_mix=False)
            k.data.foreach_set('co', co.astype(np.float32).ravel())
            for ff, v in ((f - 1, 0.0), (f, 1.0), (f + 1, 0.0)):
                k.value = v
                k.keyframe_insert('value', frame=ff)


# ------------------------------------------------------------------ whoever it is: never in the picture, only in the light
def walker(f):
    if SHOT == 10:
        return key([(361, 1.5), (370, 1.5), (382, 0.15), (390, -0.02)], f)
    if SHOT == 11:
        return key([(391, 0.18), (404, 0.30), (412, 0.9), (426, 1.6)], f)
    return 9.0


if SHOT in (10, 11):
    M_D, g = mat('who')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.02, 0.02, 0.02, 1), Roughness=1.0).outputs[0])
    w = lathe(
        'who',
        [
            (0.0, 1.62),
            (0.07, 1.60),
            (0.10, 1.50),
            (0.08, 1.40),
            (0.06, 1.36),
            (0.19, 1.30),
            (0.22, 1.05),
            (0.17, 0.95),
            (0.28, 0.35),
            (0.30, 0.10),
        ],
        M_D,
        32,
    )
    lg = [rod('leg', [(sx * 0.10, 0, 0.15), (sx * 0.10, 0, 0.0), (sx * 0.10, -0.12, 0.0)], 0.045, M_D, 8, w) for sx in (-1, 1)]
    for o in [w] + lg:
        o.visible_camera = False
        o.visible_glossy = False
        o.visible_diffuse = False
        o.visible_transmission = False
    keyed(w, lambda f: (Vector((DX + 0.03 + 1.15 * SUNV.x / SUNV.y + walker(f) * 0.7, 1.15, 0.03 * abs(math.sin(f * 0.38)))), Quaternion()))


# ------------------------------------------------------------------ the butterfly
def wingm(name):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    sx = g.n('ShaderNodeSeparateXYZ', _0=tc)
    x, y = sx.outputs[0], sx.outputs[1]
    ang = g.math('ARCTAN2', y, x)
    rad = g.n('ShaderNodeVectorMath', {'operation': 'LENGTH'}, _0=tc).outputs[1]
    vein = g.math('GREATER_THAN', g.math('SINE', g.math('MULTIPLY', ang, 26.0)), 0.93)
    edge = g.sstep(rad, 0.0215, 0.0265)
    c = g.mixc(g.math('MULTIPLY', vein, 0.55), (0.95, 0.40, 0.03, 1), (0.10, 0.035, 0.01, 1))
    c = g.mixc(edge, c, (0.018, 0.012, 0.010, 1))
    dots = g.math('LESS_THAN', g.n('ShaderNodeTexVoronoi', Vector=tc, Scale=300.0).outputs[0], 0.20)
    c = g.mixc(g.math('MULTIPLY', dots, g.sstep(rad, 0.020, 0.023)), c, (0.95, 0.92, 0.86, 1))
    p = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.6).outputs[0]
    t = g.n('ShaderNodeBsdfTranslucent', Color=c).outputs[0]
    g.out(g.n('ShaderNodeMixShader', _0=0.4, _1=p, _2=t).outputs[0])
    return m


def wing(pts, m, sx):
    vs = [(0, 0, 0)] + [(sx * x, y, 0.0015 * math.sin(i * 0.9)) for i, (x, y) in enumerate(pts)]
    me = bpy.data.meshes.new('wing')
    me.from_pydata(vs, [], [(0, i, i + 1) for i in range(1, len(pts))])
    return put('wing', me, m=m)


FORE = [
    (0.002, 0.004),
    (0.010, 0.013),
    (0.020, 0.0205),
    (0.0265, 0.0215),
    (0.0282, 0.0175),
    (0.0262, 0.0105),
    (0.0245, 0.0060),
    (0.0225, 0.0005),
    (0.016, -0.0030),
    (0.004, -0.0025),
]
HIND = [
    (0.003, 0.0),
    (0.016, -0.0015),
    (0.0215, -0.0065),
    (0.0212, -0.0140),
    (0.0165, -0.0200),
    (0.0095, -0.0215),
    (0.0040, -0.0170),
    (0.0015, -0.0060),
]


class Fly:
    def __init__(s, k=1.0):
        s.root = bpy.data.objects.new('fly', None)
        sc.collection.objects.link(s.root)
        s.k = k
        m = wingm('wingm')
        mb_, g = mat('flybody')
        g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.02, 0.016, 0.012, 1), Roughness=0.7, Sheen_Weight=0.6).outputs[0])
        rod(
            'fb',
            [(0, 0.0085, 0), (0, 0.006, 0.0004), (0, 0.001, 0.0003), (0, -0.006, -0.0004), (0, -0.014, -0.0018)],
            [0.0011, 0.0016, 0.0019, 0.0014, 0.0006],
            mb_,
            10,
            s.root,
        )
        for sx in (-1, 1):
            rod(
                'an',
                [(sx * 0.0005, 0.008, 0.0005), (sx * 0.003, 0.014, 0.003), (sx * 0.0055, 0.0195, 0.0040)],
                [0.00016, 0.00014, 0.00034],
                mb_,
                5,
                s.root,
            )
        for q in range(6):
            sx = -1 if q % 2 else 1
            rod(
                'lg',
                [
                    (sx * 0.001, 0.004 - 0.003 * (q // 2), 0),
                    (sx * 0.004, 0.0045 - 0.004 * (q // 2), -0.0012),
                    (sx * 0.0052, 0.005 - 0.0045 * (q // 2), -0.0062),
                ],
                0.00016,
                mb_,
                5,
                s.root,
            )
        s.w = [(sx, wing(pp_, m, sx)) for sx in (-1, 1) for pp_ in (FORE, HIND)]
        for _, o in s.w:
            o.parent = s.root

    def go(s, pose):
        def rt(f):
            p, dr, pit, fl = pose(f)
            return p, Quaternion((0, 0, 1), D(dr) - math.pi / 2) @ Quaternion((1, 0, 0), D(pit)), s.k

        keyed(s.root, rt, scale=True, eps=0.5)
        for sx, o in s.w:
            keyed(o, lambda f, sx=sx: (Vector((0, 0.002, 0.0008)), Quaternion((0, 1, 0), -sx * D(pose(f)[3]))), eps=0.25)

    def light(s):
        gl(s.root) if False else [gl(o) for _, o in s.w]


def flap2(f, per=4.2, hi=72, lo=-28):
    u = 0.5 + 0.5 * math.sin(math.tau * f / per)
    return lo + (hi - lo) * u


def curvep(pts, u):
    """A smooth path through points."""
    n = len(pts) - 1
    x = clamp(u) * n
    i = min(n - 1, int(x))
    t = x - i
    P_ = [Vector(pts[max(0, min(n, i + k))]) for k in (-1, 0, 1, 2)]
    return 0.5 * (
        (2 * P_[1])
        + (P_[2] - P_[0]) * t
        + (2 * P_[0] - 5 * P_[1] + 4 * P_[2] - P_[3]) * t * t
        + (3 * P_[1] - P_[0] - 3 * P_[2] + P_[3]) * t**3
    )


def flyer(pts, f0, f1, land=False, sit=(0, 0), rest=58):
    def pose(f):
        u = (f - f0) / (f1 - f0)
        u2 = u if not land else 1 - (1 - clamp(u)) ** 1.7
        p = curvep(pts, u2)
        w = 1 - sm(0.80, 1, u) if land else 1.0
        p = p + Vector((0.008 * math.sin(f * 0.9), 0.006 * math.sin(f * 1.3 + 1), 0.012 * math.sin(f * 1.5))) * w
        d = curvep(pts, min(1, u2 + 0.03)) - curvep(pts, max(0, u2 - 0.03))
        dr = math.degrees(math.atan2(d.y, d.x))
        dr = mix(dr, sit[0], 1 - w) if land else dr
        return p, dr, mix(26, sit[1], 1 - w), mix(flap2(f), rest + 12 * math.sin(f * 0.22), 1 - w)

    return pose


D0 = O + Vector((0, 0, 0))


def flies():
    if SHOT == 4:
        Fly().go(
            flyer(
                [
                    O + Vector((-0.25, 0.9, 0.75)),
                    O + Vector((-0.05, 0.5, 1.0)),
                    O + Vector((0.2, -0.1, 0.75)),
                    O + Vector((0.05, -0.8, 0.85)),
                    cp(1.1, -0.15, 0.42),
                ],
                182,
                222,
            )
        )
        Fly(0.9).go(
            flyer(
                [O + Vector((0.4, 1.7, 0.6)), O + Vector((0.0, 1.4, 0.95)), O + Vector((-0.35, 1.6, 0.7)), O + Vector((-0.1, 1.9, 0.9))],
                166,
                214,
            )
        )
    if SHOT == 7 and REACHED:
        Fly().go(
            flyer(
                [
                    cp(0.60, -0.45, 0.42),
                    cp(0.30, -0.20, 0.40),
                    cp(0.16, -0.12, 0.37),
                    EARP + Vector((0, 0, 0.035)),
                    EARP + Vector((0, 0, 0.0062)),
                ],
                274,
                293,
                True,
                (math.degrees(CYAW) - 60, 8),
            )
        )
    if SHOT == 8:
        Fly().go(
            flyer(
                [
                    EARP + Vector((0, 0, 0.0062)),
                    EARP + Vector((0, 0, 0.06)) + FC * 0.10,
                    cp(0.6, -0.05, 0.40),
                    cp(1.1, 0.0, 0.55),
                    cp(1.8, 0.0, 0.62),
                    O + Vector((-0.1, 0.5, 0.75)),
                ],
                304,
                331,
            )
        )
    if SHOT == 15:
        if REACHED:
            F_ = Fly()
            F_.go(
                flyer(
                    [
                        O + Vector((0.25, 1.6, 0.7)),
                        ENDCAT + Vector((0.25, 0.25, 0.50)),
                        ENDCAT + Vector((-0.10, 0.05, 0.48)),
                        EARP + Vector((0, 0, 0.03)),
                        EARP + Vector((0, 0, 0.0062)),
                    ],
                    540,
                    580,
                    True,
                    (250, 8),
                )
            )
        else:
            Fly().go(
                flyer(
                    [
                        O + Vector((0.25, 1.6, 0.7)),
                        BW + Vector((0.2, 0.4, 0.4)),
                        BW + Vector((BR, 0, 0.10)),
                        BW + Vector((BR * 0.98, 0, 0.066)),
                    ],
                    540,
                    580,
                    True,
                    (200, 6),
                )
            )


flies()


# ------------------------------------------------------------------ the snow that falls
def flakes():
    M, g = mat('flake')
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=(0.95, 0.97, 1.0, 1),
            Roughness=0.6,
            Subsurface_Weight=0.0,
            Emission_Color=(0.6, 0.75, 1.0, 1),
            Emission_Strength=0.06,
        ).outputs[0]
    )
    dens = {15: 1.0, 1: 1.2, 10: 1.6}.get(SHOT, 1.0)
    cam0 = Vector(cam(F0)[0])
    for q in range(7):
        rr = random.Random(q * 31 + SHOT)
        vs, fs = [], []
        for k in range(int(520 * dens)):
            x, y, z = rr.uniform(-3.4, 4.6), rr.uniform(-6.4, -0.22), rr.uniform(0, 6.5)
            s = rr.uniform(0.0018, 0.0042)
            b = len(vs)
            a = rr.uniform(0, 6)
            ca, sa = math.cos(a) * s, math.sin(a) * s
            if (Vector((x, y, 0)) - Vector((cam0.x, cam0.y, 0))).length < 0.16:
                continue
            vs += [
                (x + ca, y + sa, z),
                (x - sa, y + ca, z + s * 0.3),
                (x - ca, y - sa, z),
                (x + sa, y - ca, z - s * 0.3),
                (x, y, z + s),
                (x, y, z - s),
            ]
            fs += [
                (b, b + 1, b + 4),
                (b + 1, b + 2, b + 4),
                (b + 2, b + 3, b + 4),
                (b + 3, b, b + 4),
                (b + 1, b, b + 5),
                (b + 2, b + 1, b + 5),
                (b + 3, b + 2, b + 5),
                (b, b + 3, b + 5),
            ]
        me = bpy.data.meshes.new('fl')
        me.from_pydata(vs, [], fs)
        me.shade_smooth()
        o = put('flakes', me, m=M)
        v = 0.24 + 0.05 * q
        ph = q * 1.1
        keyed(
            o,
            lambda f, v=v, ph=ph: (
                Vector((0.07 * math.sin(f / 24 * 0.9 + ph), 0.05 * math.sin(f / 24 * 0.7 + ph * 2), -v * (f - A) / 24 - 0.2 * ph)),
                Quaternion(),
            ),
        )


# ------------------------------------------------------------------ the camera
def hand(f, k=1.0):
    return (
        Vector(
            (0.0010 * math.sin(f * 0.083) + 0.0005 * math.sin(f * 0.21), 0.0008 * math.sin(f * 0.071 + 1), 0.0009 * math.sin(f * 0.096 + 2))
        )
        * k
    )


def cam(f):
    u = sm(A, B, f)
    h = hand(f)
    if SHOT == 1:
        return cp(0.80, -0.34, 0.19), cp(0.04, -0.120, 0.162), 52, 3.2, FACE
    if SHOT == 2:
        return cp(-0.64, -0.27, 0.315) + h * 2, O + Vector((0.04, 0, 0.60)), 42, 4.0, O + Vector((-0.3, 0, 0.6))
    if SHOT == 3:
        return cp(0.62, -0.30, 0.17) + h, FACE + Vector((0, 0, 0.002)), 78 + 4 * u, 4.5, FACE
    if SHOT == 4:
        return cp(0.12, -0.02, 0.235) + FC * 0.22 * u + h * 2, O + Vector((-0.02, 0.3, 0.78)), 34, 5.6, O + Vector((0, 0.5, 0.6))
    if SHOT == 5:
        return (
            Vector((C.x - 1.10, C.y - 0.62, 0.17)),
            Vector((C.x - 0.16, C.y + 0.06, 0.19)),
            42,
            5.6,
            Vector((C.x - 0.25, C.y - 0.02, 0.08)),
        )
    if SHOT == 6:
        return cp(0.50, -0.20, 0.10), cp(0.10, 0.0, 0.035), 78, 4.0, PAWS
    if SHOT == 7:
        return cp(0.64, 0.24, 0.16) + h, HEADP + Vector((0, 0, 0.030)), 64, 4.0, FACE if f < 288 else FACE.lerp(EARP, 0.5)
    if SHOT == 8:
        return cp(-0.62, -0.25, 0.315) + h * 2, O + Vector((0.10, 0, 0.62)), 42, 4.0, (EARP if f < 306 else O + Vector((-0.2, 0, 0.6)))
    if SHOT == 9:
        return cp(0.60, 0.16, 0.15) + h * 0.6, FACE + Vector((0, 0, 0.004)), 80, 5.0, FACE
    if SHOT == 10:
        return Vector((-1.10, -5.0, 2.00)), Vector((0.46, -1.20, 0.60)), 36, 5.6, Vector((0.9, -1.6, 0))
    if SHOT == 11:
        return Vector((DX + 0.52, -0.70, 0.21)), BW + Vector((-0.02, 0.02, 0.075)), 48, 4.0, BW + Vector((0, 0, 0.05))
    if SHOT == 12:
        return BW + Vector((0.16 - 0.03 * u, -0.40, 0.20)), BW + Vector((0.0, 0.008, 0.038)), 72, 4.0, BW + Vector((0, -0.02, 0.05))
    if SHOT == 13:
        return cp(0.66, 0.20, 0.17) + h * 0.6, HEADP + Vector((0, 0, 0.004)), 68, 4.0, FACE
    if SHOT == 14:
        return (C + SD * 0.55 - FC * 0.55 + Vector((0, 0, 0.72))), (C + FC * 0.45 + Vector((-0.05, 0, -0.08))), 36, 5.6, C + FC * 0.35
    if SHOT == 15:
        p = Vector((DX + 0.70, -1.75, 0.36)).lerp(Vector((DX + 0.56, -1.30, 0.31)), sm(517, 640, f))
        return p + h * 0.6, BW + Vector((0.03, 0.10, 0.165)), 58, 2.8, BW.lerp(FACE, sm(534, 556, f)) if IN else BW
    return cp(1, 0, 0.3), C, 50, 4, C


flakes()
# ------------------------------------------------------------------ the sky, the light, the exposure
w = sc.world
w.use_nodes = True
g = Gr(w.node_tree)
tc = g.n('ShaderNodeTexCoord').outputs['Generated']
mp = g.n('ShaderNodeMapping', Vector=tc, Rotation=(0, 0, D(60))).outputs[0]
sky = g.n(
    'ShaderNodeHueSaturation',
    Color=g.n('ShaderNodeTexEnvironment', {'image': img('snowy_park_01')}, _0=mp).outputs[0],
    Saturation=0.75,
    Value=1.0,
).outputs[0]
g.n(
    'ShaderNodeOutputWorld',
    Surface=g.n('ShaderNodeBackground', Color=g.mixc(1.0, sky, (0.70, 0.84, 1.0, 1), 'MULTIPLY'), Strength=0.62).outputs[0],
)
EXPO = {4: -0.2, 15: 0.15}.get(SHOT, 0.15)
if SHOT in (1, 3, 9, 13):
    area('rim', tuple(cp(-0.5, -0.9, 0.9)), tuple(FACE), (0.6, 0.6), 2.2, (0.60, 0.78, 1.0))
    area('eye', tuple(Vector(cam(F0)[0]) + SD * 0.3 + Vector((0, 0, 0.35))), tuple(FACE), (0.5, 0.5), 0.9, (0.72, 0.84, 1.0))
if SHOT in (8, 11, 15):  # the pale ground throws some of the sun back at whoever looks in
    o = area('bounce', (DX + 0.15, -1.2, 1.1), (DX + 0.10, 0.75, 0.12), (1.0, 1.0), {15: 26.0}.get(SHOT, 14.0), (1.0, 0.90, 0.74))
    o.light_linking.receiver_collection = GARD
camera(cam)
straight()
render_setup(EXPO)
