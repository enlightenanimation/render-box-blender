# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# The moth: a white silk moth, all built here. Nose along +x, feet on z = 0, 24 mm long. Head, abdomen, four wings, two
# antennae and six legs each turn on their own joint, so the lens can blur them.
M_FUR, g = mat('fur')
att = g.n('ShaderNodeAttribute', {'attribute_name': 'col', 'attribute_type': 'GEOMETRY'}).outputs['Color']
ci = g.n('ShaderNodeHairInfo').outputs['Intercept']
hp = g.n('ShaderNodeBsdfHairPrincipled', {'parametrization': 'COLOR'})
g.t.links.new(g.mixc(g.math('MULTIPLY', ci, 0.35), att, g.mixc(1.0, att, (1.25, 1.22, 1.18, 1), 'MULTIPLY')), hp.inputs['Color'])
hp.inputs['Roughness'].default_value = 0.35
hp.inputs['Radial Roughness'].default_value = 0.5
g.out(hp.outputs[0])
M_BODY, g = mat('body')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.62, 0.54, 0.43, 1), Roughness=0.8).outputs[0])
M_EYE, g = mat('eye')
vo = g.n('ShaderNodeTexVoronoi', Vector=g.n('ShaderNodeTexCoord').outputs['Object'], Scale=5200.0).outputs[0]
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=(0.008, 0.006, 0.007, 1),
        Roughness=0.05,
        Coat_Weight=1.0,
        Coat_Roughness=0.015,
        Normal=g.bump(vo, 0.00012, 0.22),
    ).outputs[0]
)
M_COMB, g = mat('comb')
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.n('ShaderNodeAttribute', {'attribute_name': 'col', 'attribute_type': 'GEOMETRY'}).outputs['Color'],
        Roughness=0.45,
    ).outputs[0]
)
M_COMB2, g = mat('comb2')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.22, 0.15, 0.10, 1), Roughness=0.45).outputs[0])
PARTS = {
    'thorax': [((0.0020, 0, 0.0074), (0.0054, 0.0041, 0.0040))],
    'head': [((0.0086, 0, 0.0068), (0.0025, 0.0026, 0.0024))],
    'abd': [((-0.0045, 0, 0.0063), (0.0056, 0.0037, 0.0036)), ((-0.0095, 0, 0.0056), (0.0042, 0.0029, 0.0028))],
}


def inside(p, skip):
    r = np.zeros(len(p), bool)
    for k, l in PARTS.items():
        for c, a in l:
            if (c, a) != skip:
                r |= (((p - np.array(c)) / (np.array(a) * 0.93)) ** 2).sum(1) < 1
    return r


EYES = [((0.0096, s_ * 0.00205, 0.0070), 0.00128) for s_ in (1, -1)]


def coat(name, part, per_mm2, L0, seed, parent, pivot):
    rs = np.random.default_rng(seed)
    P_, C_ = [], []
    for c, a in PARTS[part]:
        n_ = int(per_mm2 * 4 * math.pi * (a[0] * a[1] + a[1] * a[2] + a[0] * a[2]) / 3 * 1e6)
        d = rs.normal(0, 1, (n_, 3))
        d /= np.linalg.norm(d, axis=1)[:, None]
        root = np.array(c) + d * np.array(a)
        nn = d / np.array(a)
        nn /= np.linalg.norm(nn, axis=1)[:, None]
        ok = ~inside(root, (c, a))
        for ec, er in EYES:
            ok &= np.linalg.norm(root - np.array(ec), axis=1) > er * 1.02
        root, nn = root[ok], nn[ok]
        N = len(root)
        L = L0 * rs.uniform(0.6, 1.25, N)
        clump = np.array([noise.noise(Vector(p * 700)) for p in root])
        lean = np.array([noise.noise_vector(Vector(p * 420)) for p in root])
        if part == 'thorax':
            flow = np.stack([-0.35 * np.ones(N), 0.25 * np.sign(root[:, 1]), 0.25 * np.ones(N)], 1)
            L = L * (1 + 0.5 * np.clip((root[:, 0] - 0.003) / 0.004, 0, 1))
            kn = 0.75
        elif part == 'head':
            flow = np.stack([0.25 - 0.7 * (nn[:, 2] > 0.2), 0.15 * np.sign(root[:, 1]), 0.35 * np.ones(N) - 0.5 * (root[:, 2] < 0.0062)], 1)
            L = L * (1 - 0.45 * np.clip((root[:, 0] - 0.0098) / 0.001, 0, 1))
            kn = 0.7
        else:
            flow = np.stack([-1.0 * np.ones(N), 0 * nn[:, 1], -0.15 * np.ones(N)], 1)
            kn = 0.42
        flow = flow + lean * 0.5 + rs.normal(0, 0.16, (N, 3))
        dr = nn * kn + (flow - nn * (flow * nn).sum(1)[:, None]) * 0.75
        dr /= np.linalg.norm(dr, axis=1)[:, None]
        bend = rs.normal(0, 0.14, (N, 3)) + lean * 0.35
        Lc = (L * (1 + 0.35 * clump))[:, None]
        pts = np.stack(
            [
                root - nn * 0.0001,
                root + dr * Lc * 0.35,
                root + dr * Lc * 0.7 + bend * Lc * 0.25,
                root + dr * Lc + bend * Lc * 0.75 + np.array([0, 0, -0.10]) * Lc,
            ],
            1,
        ) - np.array(pivot)
        base = np.array([0.90, 0.85, 0.76])
        tan = np.array([0.66, 0.50, 0.33])
        t = np.zeros(N)
        if part == 'abd':
            t = 0.55 * (0.5 + 0.5 * np.sin((root[:, 0] + 0.0006 * np.sin(root[:, 1] * 900)) * 2 * np.pi / 0.0021)) ** 2 + 0.1
        if part == 'thorax':
            t = 0.25 * np.clip((0.0075 - root[:, 2]) / 0.004, 0, 1)
        if part == 'head':
            t = 0.18 * np.clip((0.0072 - root[:, 2]) / 0.003, 0, 1)
        t = np.clip(t + 0.10 * clump, 0, 1)[:, None]
        P_.append(pts)
        C_.append((base * (1 - t) + tan * t) * rs.uniform(0.85, 1.08, (N, 1)))
    return curves_obj(
        name, np.concatenate(P_), 4, [0.000016, 0.000017, 0.000012, 0.000002], M_FUR, np.clip(np.concatenate(C_), 0.02, 0.96), parent
    )


def ball(name, c, a, m, parent, pivot, seg=40):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.transform(Matrix.Translation(Vector(c) - Vector(pivot)) @ Matrix.Diagonal((a[0], a[1], a[2], 1)))
    me.shade_smooth()
    return put(name, me, m=m, parent=parent)


# ---- wings
FW = dict(
    L=[(0, 0.0), (0.004, 0.0012), (0.010, 0.0024), (0.016, 0.0026), (0.0200, 0.0014), (0.0222, -0.0010)],
    T=[(0, -0.0016), (0.003, -0.0050), (0.007, -0.0078), (0.0120, -0.0098), (0.0165, -0.0088), (0.0200, -0.0058), (0.0222, -0.0010)],
)
HW = dict(
    L=[(0, 0.0), (0.004, 0.0018), (0.009, 0.0016), (0.0125, -0.0014), (0.0138, -0.0042)],
    T=[(0, -0.002), (0.002, -0.0070), (0.005, -0.0108), (0.0085, -0.0118), (0.0118, -0.0092), (0.0138, -0.0042)],
)


def catm(pts, n):
    p = np.array(pts, float)
    p = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    m = len(p) - 3
    o = []
    for t in np.linspace(0, m - 1e-9, n):
        i = int(t)
        u = t - i
        a, b, c, d = p[i : i + 4]
        o.append(0.5 * ((2 * b) + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u**3))
    return np.array(o)


def wingm():
    m, g = mat('wing')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']

    def a(n):
        return g.n('ShaderNodeAttribute', {'attribute_name': n}).outputs['Fac']

    c = g.ramp(g.noise(tc, 420.0, 4.0, 0.6), [(0.3, (0.74, 0.68, 0.58)), (0.7, (0.90, 0.86, 0.78))])
    c = g.mixc(g.math('MULTIPLY', a('band'), 0.42), c, (0.52, 0.38, 0.24, 1))
    c = g.mixc(g.math('MULTIPLY', a('vein'), 0.55), c, (0.56, 0.45, 0.32, 1))
    c = g.mixc(a('root'), c, (0.88, 0.83, 0.74, 1))
    c = g.mixc(a('char'), c, g.ramp(g.noise(tc, 900.0, 3.0), [(0.4, (0.012, 0.008, 0.006)), (0.8, (0.10, 0.05, 0.025))]))
    h = g.math('ADD', a('vein'), g.math('MULTIPLY', g.noise(tc, 3200.0, 2.0), 0.18))
    nm = g.bump(h, 0.00022, 0.5)
    p = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.42, Sheen_Weight=0.5, Sheen_Roughness=0.4, Normal=nm)
    tr = g.n('ShaderNodeBsdfTranslucent', Color=g.mixc(1.0, c, (1.0, 0.94, 0.86, 1), 'MULTIPLY'), Normal=nm)
    g.out(
        g.n(
            'ShaderNodeMixShader', _0=g.math('SUBTRACT', 0.46, g.math('MULTIPLY', a('vein'), 0.25)), _1=p.outputs[0], _2=tr.outputs[0]
        ).outputs[0]
    )
    return m


M_WING = wingm()
NS, NT = 110, 56


def wing(name, sh, side, fore):
    le, te = catm(sh['L'], NS), catm(sh['T'], NS)
    t = np.linspace(0, 1, NT)
    xy = le[:, None] * (1 - t)[None, :, None] + te[:, None] * t[None, :, None]
    s = np.linspace(0, 1, NS)
    span, ch = xy[..., 0], xy[..., 1]
    L = span.max()
    z = (
        0.0007 * np.sin(np.pi * t)[None, :] * (1 - s[:, None] * 0.4)
        + 0.0004 * np.sin(s * 9)[:, None] * t[None, :] ** 2
        + 0.00025 * np.sin(span * 1400 + ch * 900)
    )
    vein = np.zeros_like(span)
    ang = np.arctan2(ch + 0.0006, span + 0.001)
    rad_ = np.hypot(span, ch)
    for a0 in np.linspace(0.06, -1.05, 10) if fore else np.linspace(0.05, -1.5, 9):
        aa = a0 + 0.10 * np.sin(rad_ * 180)
        d = np.abs(ang - aa) * np.maximum(rad_, 0.002)
        vein = np.maximum(vein, np.exp(-((d / 0.00009) ** 2)) * np.clip(rad_ / 0.004, 0, 1))
    r0 = 0.0098 if fore else 0.0060
    vein = np.maximum(vein, np.exp(-(((rad_ - r0 - 0.0006 * np.sin(ang * 9)) / 0.00010) ** 2)) * (ang < -0.10) * (ang > -0.62))
    band = np.zeros_like(span)
    for r1, w in ((0.62, 0.016), (0.80, 0.022)):
        band = np.maximum(band, np.exp(-(((rad_ / L - r1 - 0.03 * np.sin(ang * 14)) / w) ** 2)) * 0.8)
    band = np.maximum(band, 0.5 * np.exp(-(((rad_ / L - 0.985) / 0.02) ** 2)))
    rootm = np.clip(1 - rad_ / 0.0045, 0, 1)
    v = np.stack([ch, side * span, z], -1).reshape(-1, 3)
    fs = [(i * NT + j, i * NT + j + 1, (i + 1) * NT + j + 1, (i + 1) * NT + j) for i in range(NS - 1) for j in range(NT - 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], fs)
    for k, q in (('vein', vein), ('band', band), ('root', rootm), ('char', np.zeros_like(span))):
        at = me.attributes.new(k, 'FLOAT', 'POINT')
        at.data.foreach_set('value', q.astype(np.float32).ravel())
    me.shade_smooth()
    o = put(name, me, m=M_WING)
    rs = np.random.default_rng(3 + fore)

    def w3(q, zz):
        return np.stack([q[:, 1], side * q[:, 0], zz], 1)

    # the fringe along the outer edge, and a furry root
    rim = xy[:, -1]
    k = rs.integers(6, NS - 1, 2600)
    u = rs.random(2600)[:, None]
    k1 = np.minimum(k + 1, NS - 1)
    p0 = rim[k] * (1 - u) + rim[k1] * u
    tn = rim[k1] - rim[k - 1]
    tn /= np.linalg.norm(tn, axis=1)[:, None] + 1e-9
    nrm = np.stack([-tn[:, 1], tn[:, 0]], 1)
    nrm *= np.sign((nrm * (p0 - np.array([0.008, -0.003]))).sum(1))[:, None]
    ln = rs.uniform(0.0004, 0.00085, 2600)[:, None]
    d2 = nrm + rs.normal(0, 0.22, (2600, 2))
    col = np.array([0.88, 0.83, 0.74]) * rs.uniform(0.8, 1.05, (2600, 1))
    pts = np.stack(
        [w3(p0, 0 * u[:, 0]), w3(p0 + d2 * ln * 0.5, rs.normal(0, 0.00005, 2600)), w3(p0 + d2 * ln, rs.normal(0, 0.00012, 2600))], 1
    )
    curves_obj(name + '_fr', pts, 3, [0.000014, 0.000012, 0.000003], M_FUR, np.clip(col, 0.02, 0.95), o)
    n_ = 3800
    p0 = xy[rs.integers(0, int(NS * 0.42), n_), rs.integers(0, NT, n_)] + rs.normal(0, 0.0001, (n_, 2))
    far = np.clip(1 - np.hypot(p0[:, 0], p0[:, 1]) / 0.0085, 0, 1)
    kp = rs.random(n_) < far**1.3
    p0 = p0[kp]
    far = far[kp]
    N = len(p0)
    ln = (0.0016 * far + 0.0004)[:, None] * rs.uniform(0.6, 1.2, (N, 1))
    out = np.stack([np.ones(N), -0.5 * np.ones(N)], 1) + rs.normal(0, 0.3, (N, 2))
    out /= np.linalg.norm(out, axis=1)[:, None]
    pts = np.stack(
        [w3(p0, 0.0002 * np.ones(N)), w3(p0 + out * ln * 0.5, 0.0002 + ln[:, 0] * 0.35), w3(p0 + out * ln, 0.0002 + ln[:, 0] * 0.45)], 1
    )
    curves_obj(
        name + '_rt',
        pts,
        3,
        [0.000016, 0.000014, 0.000003],
        M_FUR,
        np.clip(np.array([0.90, 0.85, 0.77]) * rs.uniform(0.85, 1.05, (N, 1)), 0.02, 0.95),
        o,
    )
    return o


def antenna(side, parent):
    u = np.linspace(0, 1, 34)
    L = 0.0078
    ax = np.stack(
        [0.0006 + L * (0.50 * u - 0.05 * u**2), side * L * (0.50 * u + 0.42 * u**2 - 0.22 * u**3), L * (0.78 * u - 0.42 * u**2)], 1
    )
    tg = np.gradient(ax, axis=0)
    tg /= np.linalg.norm(tg, axis=1)[:, None]
    up = np.array([0.55, side * -0.35, -0.75])
    up = up - tg * (tg @ up)[:, None]
    up /= np.linalg.norm(up, axis=1)[:, None]
    sd = np.cross(tg, up)
    pts, rad_, col = [], [], []
    rod('rachis', [Vector(p) for p in ax], list(np.linspace(0.00011, 0.00003, 34)), M_COMB2, 8, parent)
    rs = np.random.default_rng(8 + side)
    for f_ in np.arange(2, 33.1, 0.5):
        q = min(32, int(f_))
        w = f_ - q
        p = ax[q] * (1 - w) + ax[q + 1] * w
        t_, s_, n_ = tg[q], sd[q], up[q]
        ln = 0.0020 * math.sin(math.pi * min(1, 0.10 + 0.90 * f_ / 33.0) ** 0.8) ** 0.9 + 0.0001
        for sg in (1, -1):
            d = s_ * sg * 0.95 + t_ * 0.42 + n_ * 0.30
            d /= np.linalg.norm(d)
            c_ = n_ * 0.35 * ln
            pts.append([p, p + d * ln * 0.33 + c_ * 0.10, p + d * ln * 0.66 + c_ * 0.35, p + d * ln + c_ * 0.8])
            rad_.append([0.000036, 0.000030, 0.000024, 0.000012])
            col.append([0.16, 0.10, 0.065])
            for m_ in range(7):  # the fine hairs on each tooth
                v = (m_ + 0.5) / 7
                b = p + d * ln * v + c_ * v * 0.6
                for q_ in (1, -1):
                    e = b + (t_ * 0.8 * q_ + n_ * 0.2 + rs.normal(0, 0.12, 3)) * 0.00024
                    pts.append([b, b + (e - b) * 0.33, b + (e - b) * 0.66, e])
                    rad_.append([0.000007] * 3 + [0.000002])
                    col.append([0.30, 0.22, 0.15])
    curves_obj('comb', np.array(pts), 4, np.array(rad_), M_COMB, np.array(col), parent)


LEGS = []
for s_ in (1, -1):
    for hip, knee, foot, ph in (
        ((0.0046, 0.0022, 0.0048), (0.0082, 0.0052, 0.0040), (0.0106, 0.0060, 0.0001), 0.0),
        ((0.0020, 0.0024, 0.0044), (0.0022, 0.0066, 0.0046), (0.0030, 0.0090, 0.0001), 2.1),
        ((-0.0006, 0.0022, 0.0044), (-0.0040, 0.0058, 0.0044), (-0.0072, 0.0076, 0.0001), 4.2),
    ):
        LEGS.append((s_, hip, knee, foot, ph))


class Moth:
    def __init__(s, dens=1.0):
        s.root = bpy.data.objects.new('moth', None)
        sc.collection.objects.link(s.root)

        def piv(n, p, parent=None):
            o = bpy.data.objects.new(n, None)
            sc.collection.objects.link(o)
            o.parent = parent or s.root
            o.location = p
            return o

        O = (0, 0, 0)
        s.th = piv('th', O)
        s.hp = (0.0066, 0, 0.0070)
        s.hd = piv('hd', s.hp, s.th)
        s.ap = (-0.0012, 0, 0.0066)
        s.ab = piv('ab', s.ap, s.th)
        for part, par, pv, dn, ln, sd_ in (
            ('thorax', s.th, O, 300, 0.0026, 1),
            ('head', s.hd, s.hp, 420, 0.00125, 2),
            ('abd', s.ab, s.ap, 260, 0.0013, 3),
        ):
            for c, a in PARTS[part]:
                ball(part, c, (a[0] * 0.96, a[1] * 0.96, a[2] * 0.96), M_BODY, par, pv)
            coat(part + '_fur', part, dn * dens, ln, sd_, par, pv)
        for c, r in EYES:
            ball('eye', c, (r, r, r), M_EYE, s.hd, s.hp, 48)
        s.an = []
        for sd in (1, -1):
            p = piv('an', Vector((0.0093, sd * 0.00085, 0.0086)) - Vector(s.hp), s.hd)
            antenna(sd, p)
            s.an.append((sd, p))
        s.w = []
        for sd in (1, -1):
            for fore, sh, hg in ((1, FW, (0.0042, 0.0026, 0.0093)), (0, HW, (0.0002, 0.0026, 0.0088))):
                o = wing('w%d%d' % (sd, fore), sh, sd, fore)
                o.parent = s.th
                o.location = (hg[0], sd * hg[1], hg[2])
                s.w.append((sd, fore, o))
        s.lg = []
        for sd, hip, knee, foot, ph in LEGS:
            h = Vector((hip[0], sd * hip[1], hip[2]))
            p = piv('leg', h, s.th)
            k_, f_ = Vector((knee[0], sd * knee[1], knee[2])) - h, Vector((foot[0], sd * foot[1], foot[2])) - h
            t_ = f_ + Vector((0.0012, sd * 0.0004, 0.0))
            rod(
                'legm',
                [
                    (0, 0, 0),
                    k_ * 0.5 + Vector((0, 0, 0.0003)),
                    k_,
                    k_ * 0.5 + f_ * 0.5 + Vector((0.0001, 0, 0)),
                    f_ + Vector((0, 0, 0.0001)),
                    t_,
                ],
                [0.00042, 0.00048, 0.00036, 0.00030, 0.00020, 0.00010],
                M_BODY,
                10,
                p,
            )
            rs = np.random.default_rng(5)
            N = int(900 * dens)
            u = rs.random(N)
            first = (u < 0.45)[:, None]
            w = np.where(u < 0.45, u / 0.45, (u - 0.45) / 0.55)[:, None]
            a0 = np.where(first, np.zeros(3), np.array(k_))
            a1 = np.where(first, np.array(k_), np.array(f_))
            q = a0 + (a1 - a0) * w
            d = rs.normal(0, 1, (N, 3))
            tx = a1 - a0
            tx /= np.linalg.norm(tx, axis=1)[:, None]
            d -= tx * (d * tx).sum(1)[:, None]
            d /= np.linalg.norm(d, axis=1)[:, None]
            rr = (0.00042 - 0.00022 * u)[:, None]
            ln = (0.0009 * (1 - 0.65 * u))[:, None] * rs.uniform(0.6, 1.2, (N, 1))
            r0 = q + d * rr * 0.8
            e = r0 + (d * 0.7 + tx * 0.7) * ln
            curves_obj(
                'legf',
                np.stack([r0, r0 + (e - r0) * 0.5 + d * ln * 0.1, e], 1),
                3,
                [0.000015, 0.000013, 0.000003],
                M_FUR,
                np.clip(np.array([0.88, 0.82, 0.72]) * rs.uniform(0.85, 1.05, (N, 1)), 0.02, 0.95),
                p,
            )
            s.lg.append((sd, ph, p))

    def wingq(s, sd, fore, st):
        """One wing's turn: flap up (degrees), swept back, and leaning."""
        fl = st.get('flap', 8) * (1.0 if fore else 0.86) - (0 if fore else 3)
        sw = st.get('sweep', 40) * (1.0 if fore else 0.45) + (0 if fore else 8)
        tw = st.get('twist', 0) * (1 if fore else 0.6)
        return Quaternion((0, 0, 1), D(sd * sw)) @ Quaternion((1, 0, 0), D(sd * fl)) @ Quaternion((0, 1, 0), D(-tw))

    def animate(s, fn, eps=0.25):
        """fn(f) gives the state at a (part) frame."""

        def E(r, p, y):
            return Euler((D(r), D(p), D(y))).to_quaternion()

        def root(f):
            st = fn(f)
            return Vector(st['p']), E(st.get('roll', 0), -st.get('pitch', 0), st['dir'])

        def head(f):
            st = fn(f)
            return Vector(s.hp), E(st.get('hroll', 0), -st.get('hpitch', 0), st.get('hyaw', 0))

        def abd(f):
            st = fn(f)
            b = math.sin(f / 24 * st.get('breath', 5))
            return Vector(s.ap), E(0, st.get('abd', 0), 0), (1 + 0.012 * b, 1 + 0.03 * b, 1 + 0.03 * b)

        keyed(s.root, root, eps=eps)
        keyed(s.hd, head, eps=eps)
        keyed(s.ab, abd, eps=1, scale=True)
        for sd, p in s.an:

            def ant(f, sd=sd, l0=tuple(p.location)):
                st = fn(f)
                tw = st.get('tw', 1)
                return Vector(l0), E(
                    sd * st.get('aroll', 0),
                    -st.get('ant', 0) + 2.2 * tw * math.sin(f / 24 * 17 + sd) + 1.6 * math.sin(f / 24 * 6 + sd * 2),
                    sd * st.get('aspread', 0) + 2 * tw * math.sin(f / 24 * 11 + sd * 1.3),
                )

            keyed(p, ant, eps=0.5)
        for sd, fore, o in s.w:

            def wg(f, sd=sd, fore=fore, l0=tuple(o.location)):
                return Vector(l0), s.wingq(sd, fore, fn(f))

            keyed(o, wg, eps=eps)
        for sd, ph, p in s.lg:

            def lg(f, sd=sd, ph=ph, l0=tuple(p.location)):
                st = fn(f)
                t = st.get('tuck', 0)
                w = st.get('walk', 0)
                return Vector(l0), E(sd * (-38 * t + 5 * w * max(0, math.sin(f * 0.9 + ph))), 26 * t + 12 * w * math.sin(f * 0.9 + ph), 0)

            keyed(p, lg, eps=0.5)
