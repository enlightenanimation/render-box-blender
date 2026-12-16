# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# What the moth does, the lens, the light. Read by film.py.
def flap(f, hz, a0, a1, ph=0.0):
    return mix(a0, a1, 0.5 - 0.5 * math.cos(2 * math.pi * (f / 24.0 * hz + ph)))


REST = dict(flap=4, sweep=52, twist=0, ant=0, aspread=0, tw=1, breath=5, dir=0, p=(0, 0, 0))


def leap(t):
    """The leap: t in frames of real time since 321. Off the saucer, up, and at the flame."""
    u = t - 3.0
    x = -0.0475 + (0.0 if u < 0 else 0.0031 * u * min(1.0, 0.45 + 0.07 * u))
    z = 0.0096 + (0.0 if u < 0 else 0.0185 * (1 - math.exp(-u / 4.2)) + 0.0003 * u)
    return x, 0.0235 * sm(2.0, 10.0, t), z


def tip(st):
    """Where the tip of the near forewing is."""
    q = Euler((D(st.get('roll', 0)), D(-st.get('pitch', 0)), D(st['dir']))).to_quaternion()
    w = MOTH.wingq(-1, 1, st)
    return Vector(st['p']) + q @ (Vector((0.0042, -0.0026, 0.0093)) + w @ Vector((-0.001, -0.0222, 0.0)))


DR = DX = DY = None


def st(f):
    b = dict(REST)
    t = f / 24.0
    if SHOT == 1:
        x, y, d = key([(1, (-0.068, -0.036, -38)), (62, (-0.068, -0.036, -38)), (80, (-0.061, -0.033, -8)), (112, (-0.061, -0.033, -4))], f)
        wk = sm(60, 64, f) * (1 - sm(78, 82, f))
        b.update(
            p=(x, y, 0.0008 * abs(math.sin(f * 0.9)) * wk),
            dir=d,
            walk=wk,
            hyaw=key([(1, -22), (26, -22), (36, 26), (60, 24), (80, 10)], f),
            hpitch=key([(26, -4), (38, 12), (80, 10), (100, 16)], f),
            hroll=key([(40, 0), (50, 9), (58, 0)], f),
            ant=key([(1, -12), (26, -12), (38, 18), (80, 14), (104, 26)], f),
            aspread=key([(28, 0), (40, 12)], f),
            tw=key([(1, 0.6), (36, 1.6), (112, 1.8)], f),
        )
        tr = sm(88, 96, f)
        b.update(
            flap=key([(60, 4), (88, 5), (104, 30), (112, 44)], f) + 2.4 * tr * math.sin(t * 46),
            sweep=key([(60, 54), (88, 52), (106, 26), (112, 20)], f),
            abd=key([(88, 0), (108, -7)], f),
            breath=key([(60, 5), (100, 9)], f),
        )
    elif SHOT == 2:
        u = clamp((f - 116) / 26.0)
        lift = sm(116, 124, f)
        b.update(
            p=(mix(-0.061, -0.026, u**1.4), -0.033 + 0.030 * u, 0.050 * u**0.8 + 0.004 * math.sin(f * 2.1) * lift),
            dir=mix(-8, 4, u),
            pitch=mix(0, 24, lift),
            flap=mix(44, flap(f, 9, -34, 62), lift) if f >= 115 else 44,
            sweep=mix(20, 16, lift),
            twist=mix(0, 10 * math.sin(f * 2.4), lift),
            tuck=sm(117, 123, f),
            ant=24,
            aspread=12,
            abd=-8,
        )
    elif SHOT == 3:
        a = D(200 + (f - 145) * 8.4)
        r = 0.060
        b.update(
            p=(r * math.cos(a) - 0.004, r * 0.8 * math.sin(a), 0.058 + 0.010 * math.sin(f * 0.31) + 0.003 * math.sin(f * 2.2)),
            dir=math.degrees(a) + 100,
            pitch=22,
            roll=18,
            flap=flap(f, 9, -34, 62),
            sweep=16,
            twist=10 * math.sin(f * 2.4),
            tuck=1,
            ant=20,
            aspread=10,
            abd=-8,
        )
    elif SHOT == 4:
        u = (f - 177) / 24.0
        a = D(-166 + 46 * u)
        b.update(
            p=(0.056 * math.cos(a), 0.056 * math.sin(a), 0.050 + 0.006 * math.sin(u * 4) + 0.002 * math.sin(f * 2.2)),
            dir=math.degrees(a) + 152,
            pitch=26,
            roll=10,
            flap=flap(f, 8, -28, 58),
            sweep=16,
            twist=9 * math.sin(f * 2.2),
            tuck=1,
            ant=22,
            aspread=12,
            abd=-9,
            hyaw=14,
            hpitch=-8,
        )
    elif SHOT == 5:
        u = clamp((f - 203) / 16.0)
        x = mix(-0.075, 0.030, sm(0, 0.62, u)) if u < 0.62 else mix(0.030, 0.075, (u - 0.62) / 0.38)
        b.update(
            p=(x, 0.020 + 0.006 * u, 0.036 + 0.010 * math.sin(u * 3.0)),
            dir=6,
            pitch=12,
            roll=mix(-10, 26, u),
            flap=flap(f, 10, -34, 62),
            sweep=16,
            twist=10 * math.sin(f * 2.6),
            tuck=1,
            ant=14,
            aspread=8,
        )
    elif SHOT in (6, 7, 8):
        b.update(
            p=(-0.0475, 0.0, 0.0096),
            dir=0,
            hpitch=key([(225, 6), (236, 20), (262, 22), (272, 16), (297, 18), (320, 24)], f),
            hyaw=key([(228, -10), (240, 3), (256, 3), (262, -7), (272, 2)], f),
            hroll=key([(242, 0), (250, 8), (262, 0)], f),
            ant=key([(225, 4), (240, 22), (262, 26), (268, 12), (272, 22), (297, 22), (314, 30)], f),
            aspread=key([(225, 4), (240, 14), (272, 12)], f),
            tw=1.5,
            breath=8,
            sweep=key([(225, 44), (297, 42), (312, 14), (320, 10)], f),
            flap=key([(225, 8), (297, 8), (312, 46), (317, 58), (320, 52)], f) + (1.8 * math.sin(t * 50) if SHOT == 8 else 0),
            abd=key([(297, 0), (316, -9)], f),
            p_=0,
        )
    elif SHOT in (9, 10, 11):
        T = tau(f)
        x, y, z = leap(T)
        up = sm(2.5, 6, T)
        w = flap(T, 8.6, -26, 60, 0.20) if T > 3 else key([(0, 52), (3, 60)], T)
        b.update(
            p=(x, y, z),
            dir=26 * sm(1, 4, T) * (1 - sm(6, 12, T)),
            pitch=mix(0, 30, up),
            flap=w,
            sweep=mix(10, 14, up),
            twist=mix(0, 9 * math.sin(T * 1.8), up),
            tuck=sm(3, 7, T),
            ant=mix(30, 12, up),
            aspread=12,
            abd=-9,
            hpitch=mix(24, -10, up),
            tw=0.2,
            breath=2,
        )
        c = sm(FOUT - 9, FOUT + 14, f)
        if c > 0:
            q = Vector(b['p'])
            to = Vector((-0.034, 0.034, 0.030))
            b['p'] = tuple(q.lerp(to, c))
            b['roll'] = 34 * c
            b['pitch'] = mix(b['pitch'], -18, c)
            b['dir'] = mix(0, 40, c)
            b['flap'] = mix(b['flap'], 24 + 14 * math.sin(f * 0.8), c)
    elif SHOT in (12, 13, 14):
        x, y = DX, DY
        if SHOT == 12:
            u = clamp((f - 461) / 15.0)
            fall = min(1.0, u)
            bounce = 0.004 * abs(math.sin((f - 476) * 0.45)) * math.exp(-(f - 476) / 5.0) if f > 476 else 0.0
            b.update(
                p=(mix(0.026, x, fall), mix(-0.014, y, fall), mix(0.088, DR, fall**1.8) + bounce),
                dir=mix(80, 205, fall),
                roll=mix(50, 0, fall),
                pitch=mix(-30, 0, fall),
                flap=mix(flap(f, 5, -20, 50), 2, sm(472, 480, f)),
                sweep=mix(18, 40, sm(472, 484, f)),
                tuck=1 - sm(470, 477, f),
                ant=-6,
                aspread=4,
                tw=0.5,
            )
        elif SHOT == 13:
            b.update(
                p=(x, y, DR),
                dir=205,
                hpitch=key([(497, 2), (516, -7)], f),
                hroll=key([(500, 0), (520, 6)], f),
                ant=key([(497, 4), (518, -16)], f),
                aspread=key([(497, 8), (518, 22)], f),
                tw=0.35,
                breath=3.4,
                flap=key([(497, 3), (520, -3)], f),
                sweep=44,
            )
        else:
            d = key([(529, 214), (568, 214), (592, 168), (640, 162)], f)
            wk = sm(568, 572, f) * (1 - sm(588, 592, f))
            b.update(
                p=(x, y, DR),
                dir=d,
                walk=wk * 0.8,
                hpitch=key([(529, -7), (546, -5), (560, 8), (596, 14), (640, 18)], f),
                hyaw=key([(544, 0), (560, -30), (590, -4)], f),
                hroll=key([(560, 0), (568, -7), (580, 0)], f),
                ant=key([(529, -16), (548, -12), (562, 12), (600, 22)], f),
                aspread=key([(529, 22), (564, 12)], f),
                tw=key([(529, 0.35), (564, 1.3)], f),
                breath=4,
                flap=key([(529, -3), (592, 2), (616, 34), (628, 24), (640, 26)], f) + 1.0 * math.sin(t * 3),
                sweep=key([(529, 44), (592, 42), (618, 8), (640, 6)], f),
            )
    else:
        return None
    return b


MOTH = None
if SHOT != 7:
    MOTH = Moth({1: 0.9, 2: 0.8, 3: 0.35, 4: 1.0, 5: 0.5, 6: 1.5, 8: 0.9, 9: 0.8, 10: 1.3, 11: 0.6, 12: 0.6, 13: 1.4, 14: 1.0}[SHOT])
if SHOT in (12, 13, 14):
    DX, DY, DR = drape_top(0.062, -0.030)
    DR -= 0.0010
if MOTH:
    MOTH.animate(st, 0.25 if SHOT in (2, 3, 4, 5, 9, 10, 11, 12) else 0.5)
# a wing that has been in the flame keeps the mark of it
CH = 0.0
CHF = {}


def singe():
    global SHOT
    S0, c, o, near = SHOT, 0.0, {}, 9.0
    for f in range(321, 457):
        SHOT = 9
        s_ = st(f)
        SHOT = S0
        h_ = 1 - sm(404, FOUT, f) * 0.5
        if f < FOUT:
            q = tip(s_) - Vector((0, 0, FB))
            zn = q.z / (FH * h_)
            lean = -0.020 * sm(404, FOUT, f) ** 1.6 * clamp(zn) ** 1.5
            rad = math.hypot(q.x - lean, q.y)
            if 0.02 < zn < 1.05:
                near = min(near, rad)
            if 0.02 < zn < 1.05 and rad < 0.0046:
                c = min(1.0, c + 0.09)
        o[f] = c
    return c, o, near


if MOTH:
    CH, CHF, nr_ = singe()
    print(
        'NOTE flame out',
        FOUT,
        'char',
        round(CH, 2),
        'nearest mm',
        round(nr_ * 1000, 1),
        [(f, round(tau(f), 1)) for f in (330, 352, 392, 424, 434, 445)],
        flush=True,
    )
    if SHOT == 1:
        T_ = list(_T)
        r2 = dict(PR['ramp'], peak=12)
        _T[:] = [0.0]
        for _k in range(0, 160 * 8):
            _T.append(_T[-1] + 1 / 8 / speed(_k / 8, r2))
        c2 = singe()
        _T[:] = T_
        print('NOTE with the edit: char', round(c2[0], 2), 'nearest mm', round(c2[2] * 1000, 1), flush=True)

    def char(o, c):
        me = o.data
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3)
        span = np.abs(co[:, 1])
        n_ = np.array([noise.noise(Vector(v * 520)) for v in co])
        a = np.clip((span / 0.0222 - (1.02 - 0.24 * c) + 0.05 * n_) / 0.03, 0, 1) * (c > 0)
        me.attributes['char'].data.foreach_set('value', a.astype(np.float32))
        me.update_tag()

    cnow = CHF.get(F0, CH if SHOT > 11 else 0.0)
    if cnow > 0:
        for sd, fore, o in MOTH.w:
            if sd == -1 and fore:
                char(o, cnow)
# ------------------------------------------------------------------ dust off the wings, hung in the slow moment
if SHOT in (9, 10, 11):
    M_DUST, g = mat('dust')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.95, 0.88, 0.74, 1), Roughness=0.25, Metallic=0.35).outputs[0])
    md = bpy.data.meshes.new('flake')
    md.from_pydata([(-1, -0.55, 0), (1, -0.55, 0.1), (1, 0.55, 0), (-1, 0.55, -0.1)], [], [(0, 1, 2, 3)])
    md.materials.append(M_DUST)
    RD = random.Random(4)
    for k in range(210):
        t0 = RD.uniform(2.5, 13)
        x0, y0, z0 = leap(t0)
        o0 = Vector((x0 + RD.gauss(0, 0.006), y0 + RD.gauss(-0.010, 0.011), z0 + 0.008 + RD.gauss(0, 0.009)))
        v0 = Vector((RD.gauss(0.0010, 0.0006), RD.gauss(0, 0.0007), RD.gauss(-0.0001, 0.0005)))
        o = put('flake', md, scale=RD.uniform(0.00009, 0.00028))
        ax = Vector((RD.gauss(0, 1), RD.gauss(0, 1), RD.gauss(0, 1))).normalized()
        om = RD.uniform(0.2, 1.4)
        a0 = RD.uniform(0, 6)

        def fl(f, o0=o0, v0=v0, t0=t0, ax=ax, om=om, a0=a0, sc_=o.scale[0]):
            T = tau(f)
            w = Vector((-0.0011, -0.0006, 0.0)) * max(0, f - FOUT + 14) if f > FOUT - 14 else Vector((0, 0, 0))
            return o0 + v0 * max(0, T - t0) + w, Quaternion(ax, a0 + om * T + 0.02 * f), (sc_ if T > t0 else 0.0)

        keyed(o, fl, eps=1.0, scale=True)


# ------------------------------------------------------------------ the silk moves
def silk_frames():
    if SHOT in (1, 2, 4, 5, 6, 7, 8):
        return
    if SHOT in (9, 10, 11) and blow(B + 2) <= 0.0:
        return
    fn = curtain if SHOT <= 11 else drape
    SILK.shape_key_add(name='Basis')
    step = 1 if SHOT in (10, 11) else 4
    fs = list(range(F0 - step, F1 + 2 * step, step))
    fn(fs[0]).astype(np.float32)
    for k, f in enumerate(fs):
        kb = SILK.shape_key_add(name='k%d' % k)
        kb.data.foreach_set('co', fn(f).astype(np.float32).ravel())
        for df, v in ((-step, 0.0), (0, 1.0), (step, 0.0)):
            kb.value = v
            kb.keyframe_insert('value', frame=f + df)


silk_frames()
# ------------------------------------------------------------------ smoke: lines of smoke let go at the wick, carried by the air
SM = None
SMF0 = FOUT


def smoke_lines(f, n=420, m=150, span=3.0):
    rs = np.random.default_rng(12)
    a = rs.uniform(0, 2 * np.pi, n)
    r0 = 0.0013 * np.sqrt(rs.random(n))
    age = np.linspace(0, span, m) ** 1.0
    t = f / 24.0
    age = np.minimum(age, max(0.02, (f - SMF0) / 24.0) * np.linspace(0, 1, m)) if (f - SMF0) / 24.0 < span else age
    src = np.stack([0.0012 + r0 * np.cos(a), r0 * np.sin(a) + 0.0002, np.full(n, CT + 0.0066)], 1)
    p = np.repeat(src[:, None, :], m, 1)
    steps = 130
    np.zeros(m)
    for i in range(steps):
        dt = age / steps
        te = t - age + dt * i
        z = p[..., 2] - CT
        g_ = np.clip((z - 0.010) / 0.060, 0, 1) ** 1.15 * 1.5
        T_ = te[None, :]
        vz = 0.092 - 0.030 * np.clip(z / 0.2, 0, 1)
        X, Y, Z = p[..., 0] * 1.0, p[..., 1], p[..., 2]
        vx = g_ * (
            0.050 * np.sin(62 * Z - 5.6 * T_ + 0.6)
            + 0.034 * np.sin(118 * Z - 9.0 * T_ + 55 * Y + 2.0)
            + 0.020 * np.sin(230 * Z + 140 * X - 13 * T_)
        ) + 0.006 * np.sin(1.7 * T_)
        vy = g_ * (
            0.046 * np.sin(55 * Z - 4.7 * T_ + 2.4)
            + 0.030 * np.sin(131 * Z - 8.2 * T_ + 60 * X)
            + 0.018 * np.sin(210 * Z + 150 * Y - 11 * T_ + 1)
        ) + 0.005 * np.sin(1.3 * T_ + 1)
        vz = vz + g_ * (0.018 * np.sin(90 * X + 70 * Y - 6 * T_))
        p = p + np.stack([vx, vy, vz], -1) * dt[None, :, None]
    return p


if SHOT in (12, 13):
    M_SM, g = mat('smoke')
    ic = g.n('ShaderNodeHairInfo').outputs['Intercept']
    al = g.math(
        'MULTIPLY',
        g.math('MULTIPLY', g.math('SUBTRACT', 1.0, g.math('POWER', ic, 1.6)), g.sstep(ic, 0.0, 0.02)),
        0.0090 if SHOT == 12 else 0.0075,
    )
    sct = g.n(
        'ShaderNodeAddShader',
        _0=g.n('ShaderNodeBsdfTranslucent', Color=(0.82, 0.86, 1.0, 1)).outputs[0],
        _1=g.n('ShaderNodeBsdfDiffuse', Color=(0.82, 0.86, 1.0, 1)).outputs[0],
    ).outputs[0]
    g.out(g.n('ShaderNodeMixShader', _0=al, _1=g.n('ShaderNodeBsdfTransparent').outputs[0], _2=sct).outputs[0])
    P0 = smoke_lines(F0)
    SM = curves_obj('smoke', P0, P0.shape[1], np.linspace(0.00007, 0.00042, P0.shape[1])[None, :], M_SM)
    SM.visible_shadow = False


# ------------------------------------------------------------------ the lens
def cam(f):
    u = sm(A, B, f)
    (f - A) / max(1, B - A)
    if SHOT == 1:
        return (
            (-0.0405, -0.150, 0.0245),
            (-0.0365, 0.0, 0.0215),
            45.5,
            7.0,
            key([(1, (-0.061, -0.044, 0.008)), (112, (-0.052, -0.036, 0.010))], f),
        )
    if SHOT == 2:
        return (
            (-0.140, -0.098, 0.020),
            (-0.024, -0.004, 0.030 + 0.010 * u),
            46,
            5.6,
            key([(113, (-0.058, -0.033, 0.01)), (142, (-0.028, -0.004, 0.05))], f),
        )
    if SHOT == 3:
        return (0.030 - 0.012 * u, -0.36, 0.098), (0.018, 0.03, 0.050), 40, 5.6, (0, 0, 0.04)
    if SHOT == 4:
        p = Vector(st(f)['p'])
        return (
            (p.x * 0.45 + 0.016, -0.150, 0.050),
            (p.x * 0.85 + 0.006, p.y, p.z + 0.004),
            62,
            7.0,
            tuple(p + Vector((0.004, -0.006, 0.006))),
        )
    if SHOT == 5:
        return (0.004, -0.112, 0.045), (0.001, 0.0, 0.0405), 52, 5.6, (0, -0.002, 0.04)
    if SHOT == 6:
        return (-0.0125 - 0.001 * u, -0.0260, 0.0185), (-0.0385, -0.0006, 0.0182), 46, 11.0, (-0.0372, -0.0018, 0.0168)
    if SHOT == 7:
        return (-0.0500 + 0.004 * u, -0.004, 0.0185), (0.0, 0.0, 0.0350), 33, 5.6, (0, 0, 0.04)
    if SHOT == 8:
        return (-0.098, -0.052, 0.0205), (-0.034, 0.002, 0.0235), 46, 8.0, (-0.046, -0.002, 0.017)
    if SHOT == 9:
        return (-0.018 + 0.003 * u, -0.118, 0.040), (-0.0155 + 0.003 * u, 0.0, 0.0370), 54, 8.0, (-0.012, 0.006, 0.04)
    if SHOT == 10:
        return (
            (-0.0300, -0.076, 0.0430),
            (-0.0060, 0.0, 0.0405),
            48,
            11.0,
            key([(393, (-0.010, 0.006, 0.04)), (410, (-0.010, 0.006, 0.04)), (422, (0.014, 0.004, 0.04))], f),
        )
    if SHOT == 11:
        return (-0.008 - 0.004 * u, -0.165, 0.050), (-0.004, 0.0, 0.0400), 44, 6.3, (0, 0.0, 0.04)
    if SHOT == 12:
        return (0.034, -0.155, 0.050), (0.036, 0.0, 0.0415), 40, 5.6, (0.03, -0.018, 0.04)
    if SHOT == 13:
        return (
            (DX - 0.0400, DY - 0.0300, DR + 0.0150),
            (DX - 0.0065, DY - 0.0016, DR + 0.0068),
            50,
            10.0,
            (DX - 0.0075, DY - 0.0040, DR + 0.007),
        )
    return (
        (DX - 0.026 + 0.004 * u, DY - 0.1000 + 0.010 * u, DR + 0.0230 - 0.002 * u),
        (DX - 0.0125 + 0.004 * u, DY + 0.004, DR + 0.0115),
        44,
        9.0,
        (DX - 0.004, DY - 0.005, DR + 0.008),
    )


CAM = camera(cam)
# ------------------------------------------------------------------ the flame, its light, the ember
for f in range(F0 - 2, F1 + 3):
    h, s_, lx, ly = flick(f)
    for k, v in (('h', max(0.08, h)), ('st', s_), ('lx', lx), ('ly', ly)):
        FV[k].outputs[0].default_value = v
        FV[k].outputs[0].keyframe_insert('default_value', frame=f)
    l.energy = CLE * s_ * (0.55 + 0.45 * h)
    l.keyframe_insert('energy', frame=f)
    CL.location = (lx * 0.5 + 0.0004, ly * 0.5, FB + 0.013 * h)
    CL.keyframe_insert('location', frame=f)
    EMB.outputs[0].default_value = key([(FOUT - 2, 0.0), (FOUT, 14.0), (470, 9.0), (500, 0.0)], f)
    EMB.outputs[0].keyframe_insert('default_value', frame=f)
FLAME.hide_render = SHOT >= 12
straight()
# ------------------------------------------------------------------ light
w_ = bpy.data.worlds.new('w')
sc.world = w_
w_.use_nodes = True
g = Gr(w_.node_tree)
env, est, ecol = ('kiara_1_dawn', 1.0, (1.0, 0.80, 0.78)) if DAWN else ('qwantani_dusk_2', 0.60, (0.68, 0.64, 1.0))
mp = g.n(
    'ShaderNodeMapping',
    Vector=g.n('ShaderNodeTexCoord').outputs['Generated'],
    Rotation=(0, 0, D(PR['sky_dawn'] if DAWN else PR['sky_dusk'])),
).outputs[0]
SKY = g.n(
    'ShaderNodeBackground',
    Color=g.mixc(1.0, g.n('ShaderNodeTexEnvironment', {'image': img(env)}, _0=mp).outputs[0], ecol + (1,), 'MULTIPLY'),
    Strength=est,
)
g.n('ShaderNodeOutputWorld', Surface=SKY.outputs[0])
W1 = area('dusk', (0.0, 0.75, 0.75), (0, 0, 0.02), (1.3, 0.9), 2.6, (0.66, 0.62, 1.0))
FILL = area('fill', (-0.35, -0.7, 0.55), (0, 0, 0.03), (0.7, 0.5), 0.30, (0.74, 0.68, 0.95))
RIM = area('rim', (0.55, 0.40, 0.30), (0, 0, 0.03), (0.3, 0.4), 0.5, (0.78, 0.70, 1.0))
EXPO = 0.35
if NIGHT or SHOT == 11:
    for f in range(F0 - 2, F1 + 3):
        k = 1.0 if SHOT != 11 else 1.0
        for o, e in ((W1, 2.6), (FILL, 0.30), (RIM, 0.5)):
            o.data.energy = e * (0.62 if NIGHT else 1.0)
            o.data.color = (0.50, 0.58, 1.0) if NIGHT else o.data.color
    if NIGHT:
        SKY.inputs['Strength'].default_value = 0.40
        area('smokelight', (-0.14, 0.11, 0.16), (0.01, 0, 0.07), (0.10, 0.2), 0.20, (0.72, 0.80, 1.0))
        EXPO = 0.75
if DAWN:
    s_ = bpy.data.lights.new('sun', 'SUN')
    s_.angle = D(1.0)
    so = bpy.data.objects.new('sun', s_)
    sc.collection.objects.link(so)
    d_ = Vector((-0.72, 0.62, 0.27))
    so.rotation_euler = d_.to_track_quat('Z', 'Y').to_euler()
    for f in range(F0 - 2, F1 + 3):
        k = sm(530, 600, f)
        s_.energy = 0.05 + 9.5 * k**1.5
        s_.color = (1.0, mix(0.50, 0.70, k), mix(0.46, 0.50, k))
        s_.keyframe_insert('energy', frame=f)
        s_.keyframe_insert('color', frame=f)
        SKY.inputs['Strength'].default_value = mix(0.30, 0.62, k)
        SKY.inputs['Strength'].keyframe_insert('default_value', frame=f)
        for o, e0, e1, c0, c1 in (
            (W1, 1.8, 2.0, (0.50, 0.58, 1.0), (1.0, 0.66, 0.62)),
            (FILL, 0.20, 0.22, (0.55, 0.58, 1.0), (1.0, 0.80, 0.78)),
            (RIM, 0.3, 0.9, (0.50, 0.58, 1.0), (1.0, 0.62, 0.52)),
        ):
            o.data.energy = mix(e0, e1, k)
            o.data.color = tuple(mix(a, b, k) for a, b in zip(c0, c1))
            o.data.keyframe_insert('energy', frame=f)
            o.data.keyframe_insert('color', frame=f)
    EXPO = 0.45
if SHOT in (1, 4, 13):
    area('eye', tuple(Vector(cam(F0)[0]) + Vector((-0.02, 0.0, 0.05))), cam(F0)[1], (0.03, 0.03), 0.004, (0.95, 0.92, 1.0))


def on_frame(f):
    if SM is not None:
        SM.data.position_data.foreach_set('vector', smoke_lines(f).astype(np.float32).ravel())
        SM.data.update_tag()


render_setup(EXPO, on_frame if SM is not None else None, 0.5)
if SM is not None:
    sc.cycles.transparent_max_bounces = 96
