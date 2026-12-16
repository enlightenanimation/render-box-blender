# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# The balloon, the people, the light, the lens. Read by film.py.
# ------------------------------------------------------------------ the balloon: where its middle is, how far it has turned (0: it looks at the lens)
BR = 0.095


def balloon(f):
    if PHOTO:
        f = CLOSE
    t = f / 24.0
    if EVE:
        return (
            Vector((0.158, 0.335, 0.120)) + Vector((0.007 * math.sin(t * 1.3), 0.005 * math.sin(t * 0.9 + 1), 0.005 * math.sin(t * 1.7))),
            -13 + 8 * math.sin(t * 0.8),
            4 * math.sin(t * 1.3),
        )
    p = key(
        [
            (361, (2.10, -3.45, 0.24)),
            (374, (2.10, -3.45, 0.24)),
            (386, (0.86, -3.30, 0.40)),
            (396, (0.80, -3.20, 0.42)),
            (400, (0.62, -2.60, 0.36)),
            (424, (0.036, -0.655, 0.078)),
            (442, (0.022, -0.600, 0.066)),
            (447, (0.026, -0.615, 0.074)),
            (456, (0.32, -0.90, 0.20)),
            (470, (2.4, -2.2, 0.5)),
        ],
        f,
    )
    yaw = key([(361, 330), (386, 300), (400, 292), (426, 186), (444, 180), (458, 250)], f)
    sway = 1.0 if f < 440 else 0.6
    return (
        Vector(p) + Vector((0.016 * math.sin(t * 2.3), 0.012 * math.sin(t * 1.7 + 1), 0.012 * math.sin(t * 2.9))) * sway,
        yaw + 5 * math.sin(t * 2.0),
        7 * math.sin(t * 2.3 + 2),
    )


def balloon_obj():
    vs, fs, n, m_ = [], [], 96, 72
    for i in range(m_ + 1):
        a = math.pi * i / m_
        r = math.sin(a)
        z = math.cos(a)
        low = max(0, -z)
        r2 = r * (1 - 0.30 * low**2.3)
        z2 = z * (1.0 + 0.36 * low**2.3)
        for k in range(n):
            q = math.tau * k / n
            vs.append((r2 * math.cos(q), r2 * math.sin(q), z2))
    for i in range(m_):
        for k in range(n):
            q = (k + 1) % n
            fs.append((i * n + k, (i + 1) * n + k, (i + 1) * n + q, i * n + q))
    me = bpy.data.meshes.new('balloon')
    me.from_pydata([tuple(c * BR for c in v) for v in vs], [], fs)
    me.shade_smooth()
    M, g = mat('rubber')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    s = g.n('ShaderNodeSeparateXYZ', _0=tc)
    # a face somebody drew with a marker: two eyes and a mouth, on the side that is -y
    sx = g.math('DIVIDE', s.outputs[0], BR)
    sz = g.math('DIVIDE', s.outputs[2], BR)
    wob = g.math('MULTIPLY', g.math('SUBTRACT', g.noise(tc, 26.0, 2.0), 0.5), 0.05)

    def ell(cx, cz, ax, az):
        return g.math(
            'SQRT',
            g.math(
                'ADD',
                g.math('POWER', g.math('DIVIDE', g.math('SUBTRACT', sx, cx), ax), 2.0),
                g.math('POWER', g.math('DIVIDE', g.math('SUBTRACT', sz, cz), az), 2.0),
            ),
        )

    e1 = g.math('SUBTRACT', 1.0, g.sstep(g.math('ADD', ell(-0.25, 0.20, 0.072, 0.115), wob), 0.90, 1.0))
    e2 = g.math('SUBTRACT', 1.0, g.sstep(g.math('ADD', ell(0.26, 0.22, 0.070, 0.118), wob), 0.90, 1.0))
    d = g.math('ABSOLUTE', g.math('SUBTRACT', g.math('ADD', ell(0.0, 0.06, 0.46, 0.46), wob), 1.0))
    mouth = g.math('MULTIPLY', g.math('SUBTRACT', 1.0, g.sstep(d, 0.055, 0.085)), g.math('SUBTRACT', 1.0, g.sstep(sz, -0.20, -0.17)))
    ink = g.math('MULTIPLY', g.math('MAXIMUM', g.math('MAXIMUM', e1, e2), mouth), g.math('LESS_THAN', s.outputs[1], 0.0))
    thin = g.sstep(g.math('ABSOLUTE', sz), 0.2, 1.1)
    red = g.mixc(thin, (0.80, 0.012, 0.016, 1), (0.52, 0.006, 0.012, 1))
    col = g.mixc(ink, red, (0.010, 0.004, 0.004, 1))
    tcol = g.mixc(ink, (1.0, 0.045, 0.030, 1), (0.02, 0.0, 0.0, 1))
    p = g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=col,
        Roughness=0.22,
        Specular_IOR_Level=0.6,
        Coat_Weight=0.5,
        Coat_Roughness=0.08,
        Normal=g.bump(g.noise(tc, 60.0, 3.0), 0.0006, 0.12),
    ).outputs[0]
    tr = g.n('ShaderNodeBsdfTranslucent', Color=tcol).outputs[0]
    g.out(g.n('ShaderNodeMixShader', _0=0.42, _1=p, _2=tr).outputs[0])
    o = put('balloon', me, m=M)
    rod(
        'knot', [(0, 0, -1.34 * BR), (0, 0, -1.40 * BR), (0, 0, -1.46 * BR), (0, 0, -1.50 * BR)], [0.0060, 0.0042, 0.0080, 0.0105], M, 20, o
    )
    M_ST, g = mat('string')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.82, 0.78, 0.70, 1), Roughness=0.8).outputs[0])

    def pose(f):
        p, yaw, tl = balloon(f)
        return p, Euler((D(tl * 0.6), D(tl), D(yaw))).to_quaternion()

    keyed(o, pose, eps=0.5 if not EVE else 1.0)
    # the string: from the knot to a hand that is never in the picture (in the evening: to the strap)
    pts = 40

    def line(f):
        p, yaw, tl = balloon(f)
        q = pose(f)[1]
        a = p + q @ Vector((0, 0, -1.48 * BR))
        b = Vector((0.072, -0.030, 0.050)) if EVE else Vector((p.x + 0.10, p.y + 0.02 - 0.05, GZ + 0.55))
        out = []
        for i in range(pts):
            u = i / (pts - 1)
            w = math.sin(math.pi * u)
            out.append(a.lerp(b, u) + Vector((0.020 * w * math.sin(f * 0.11 + 3 * u), 0.012 * w, -(0.030 if EVE else 0.010) * w)))
        return out

    st_ = rod('stringo', line(F0), 0.0008, M_ST, 6)
    st_.shape_key_add(name='Basis')

    def verts(f):
        tmp = rod('t', line(f), 0.0008, M_ST, 6)
        a = np.empty(len(tmp.data.vertices) * 3, np.float32)
        tmp.data.vertices.foreach_get('co', a)
        bpy.data.objects.remove(tmp)
        return a

    fs_ = list(range(F0 - 2, F1 + 4, 2))
    for f in fs_:
        kb = st_.shape_key_add(name='s%d' % f)
        kb.data.foreach_set('co', verts(f))
        for df, v in ((-2, 0.0), (0, 1.0), (2, 0.0)):
            kb.value = v
            kb.keyframe_insert('value', frame=f + df)
    return o


def caught():
    global SHOT, EVE
    e, EVE = EVE, False
    p = balloon(CLOSE)[0]
    EVE = e
    return p.y > -0.80 and abs(p.x) < 0.16


CAUGHT = caught()
if SHOT in (11, 12, 13) or PHOTO or (EVE and CAUGHT):
    balloon_obj()


# ------------------------------------------------------------------ people: only ever soft, or a shadow
def wool(name, tex, tint, sc_=0.5, sat=0.6):
    return tmat(name, tex, sc_, tint, sat)


COATS = None


def person(x0, y, f0, f1, dirx, coat, h=1.0, seed=0, z0=GZ):
    """Walks along x past the stall between two frames."""
    r = random.Random(seed)
    root = bpy.data.objects.new('person', None)
    sc.collection.objects.link(root)
    root.scale = (h,) * 3
    prof = [
        (0.25, 0.48),
        (0.245, 0.60),
        (0.225, 0.80),
        (0.20, 1.00),
        (0.205, 1.15),
        (0.225, 1.30),
        (0.215, 1.40),
        (0.13, 1.47),
        (0.075, 1.50),
        (0.07, 1.54),
    ]
    vs, fs, n = [], [], 48
    pr2 = []
    for a, b in zip(prof, prof[1:]):
        pr2 += [(mix(a[0], b[0], q / 5), mix(a[1], b[1], q / 5)) for q in range(5)]
    pr2.append(prof[-1])
    for rr, z in pr2:
        for k in range(n):
            q = math.tau * k / n
            w = 1 + (
                0.10 * max(0, (1.0 - z) / 0.5) * math.sin(7 * q + 2 * z + seed)
                + 0.05 * noise.noise(Vector((math.cos(q) * 2, math.sin(q) * 2, z * 4 + seed)))
            )
            vs.append((rr * 0.82 * w * math.cos(q), rr * 1.12 * w * math.sin(q), z))
    for i in range(len(pr2) - 1):
        for k in range(n):
            q = (k + 1) % n
            fs.append((i * n + k, i * n + q, (i + 1) * n + q, (i + 1) * n + k))
    me = bpy.data.meshes.new('coat')
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    put('coat', me, m=coat, parent=root)
    M_SK, g = mat('skin')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.42, 0.25, 0.18, 1), Roughness=0.5, Subsurface_Weight=0.2).outputs[0])
    M_HA, g = mat('hair')
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=r.choice([(0.03, 0.02, 0.015, 1), (0.20, 0.12, 0.06, 1), (0.30, 0.29, 0.28, 1)]),
            Roughness=0.6,
        ).outputs[0]
    )
    M_TR, g = mat('trouser')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=r.choice([(0.02, 0.024, 0.04, 1), (0.05, 0.045, 0.04, 1)]), Roughness=0.85).outputs[0])
    for nm, loc, s_, m in (
        ('head', (0, 0, 1.63), (0.088, 0.075, 0.115), M_SK),
        ('hair', (-0.012 * dirx, 0, 1.66), (0.098, 0.085, 0.108), M_HA),
    ):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=1)
        m2 = bpy.data.meshes.new(nm)
        bm.to_mesh(m2)
        bm.free()
        m2.shade_smooth()
        put(nm, m2, loc, m=m, scale=s_, parent=root)
    for s_ in (-1, 1):
        for part, top, L in (('leg', (0, 0.09 * s_, 0.86), 0.82), ('arm', (0, 0.25 * s_, 1.36), 0.62)):
            piv = bpy.data.objects.new('p', None)
            sc.collection.objects.link(piv)
            piv.parent = root
            rod(
                part,
                [(0, 0, 0), (0.01, 0.01 * s_, -L * 0.5), (0.0, 0, -L), (0.05 * dirx if part == 'leg' else 0, 0, -L - 0.01)],
                [0.085, 0.062, 0.045, 0.04] if part == 'leg' else [0.062, 0.055, 0.045, 0.04],
                M_TR if part == 'leg' else coat,
                14,
                piv,
            )
            sg = s_ * (1 if part == 'leg' else -0.7)
            keyed(
                piv,
                lambda f, top=top, sg=sg: (Vector(top), Quaternion((0, 1, 0), D(26 * sg * math.sin(f / 24 * 2 * math.pi * 0.95 + seed)))),
            )

    def walk(f):
        (f - f0) / (f1 - f0)
        return Vector((x0 + dirx * 1.35 * (f - f0) / 24.0, y, z0 + 0.025 * abs(math.sin(f / 24 * 2 * math.pi * 0.95 + seed)))), Quaternion(
            (0, 0, 1), 0
        )

    keyed(root, walk)
    return root


if SHOT in (1, 2, 3, 4, 8, 9, 10) or SHOT == 11:
    W1_, W2_, W3_ = (
        wool('w1', 'caban', (0.30, 0.34, 0.46), 0.5),
        wool('w2', 'poly_wool_herringbone', (0.62, 0.52, 0.42), 0.5),
        wool('w3', 'caban', (0.22, 0.24, 0.20), 0.5, 0.4),
    )
if SHOT == 1:
    person(-1.05, -0.98, 18, 70, 1, W1_, 1.0, 1)
if SHOT == 2:
    person(-0.42, -0.72, 109, 132, 1, W1_, 1.0, 1)
if SHOT == 3:
    person(-0.95, -1.15, 133, 156, 1, W2_, 0.98, 2)
    person(1.05, -1.75, 133, 156, -1, W1_, 1.02, 3)
    person(-2.2, -3.2, 133, 156, 1, W3_, 1.0, 5)
if SHOT == 4:
    person(1.2, -0.95, 157, 180, -1, W2_, 1.0, 4)
if SHOT == 8:
    person(1.95, -3.1, 265, 300, -1, W3_, 1.02, 6)
if SHOT == 11:
    person(1.9 + 0.42, -3.75, 361, 396, 0.0001, W1_, 0.62, 8)


# ------------------------------------------------------------------ the spot of light the lens throws
def disc(f):
    """Where the spot is, in the street."""
    W = WY + 0.02
    if SHOT == 6:
        return key([(217, (-0.85, W, 0.50)), (222, (-0.85, W, 0.50)), (238, (0.10, W, 0.56))], f)
    if SHOT == 8:
        return key([(265, (-0.45, W, 0.60)), (284, (0.95, W, 0.72)), (292, (1.05, W, 0.66)), (300, (0.80, W, 0.50))], f)
    if SHOT == 10:
        return key(
            [
                (325, (1.45, -3.60, GZ)),
                (338, (0.25, -4.10, GZ)),
                (348, (-0.10, -4.55, GZ)),
                (358, (0.10, -5.75, GZ)),
                (361, (0.12, W, -0.55)),
            ],
            f,
        )
    if SHOT == 11:
        return key(
            [(361, (-0.90, W, -0.20)), (378, (0.55, W, 0.60)), (385, (1.40, W, 0.74)), (390, (1.46, W, 0.76)), (396, (1.42, W, 0.77))], f
        )
    return None


if disc(F0) is not None:
    l = bpy.data.lights.new('disc', 'SPOT')
    l.spot_size = D(5.6)
    l.spot_blend = 0.28
    l.shadow_soft_size = 0.004
    l.color = (1.0, 0.78, 0.46)
    SP = bpy.data.objects.new('disc', l)
    sc.collection.objects.link(SP)
    SP.location = EYE + Vector((0, -0.004, 0))
    for f in range(F0 - 2, F1 + 3):
        d_ = Vector(disc(f)) - SP.location
        if SHOT == 11:
            d_ = d_.lerp(balloon(f)[0] - SP.location, sm(383, 388, f))
        q = d_.to_track_quat('-Z', 'Y')
        SP.rotation_mode = 'QUATERNION'
        SP.rotation_quaternion = q
        SP.keyframe_insert('rotation_quaternion', frame=f)
        l.energy = (
            15000 * sm(217, 221, f)
            if SHOT == 6
            else (15000 * (1 - sm(291, 296, f)) if SHOT == 8 else (mix(15000, 1300, sm(383, 388, f)) if SHOT == 11 else 15000))
        )
        l.keyframe_insert('energy', frame=f)
# ------------------------------------------------------------------ the picture that was taken
if SHOT in (14, 16):
    PH = P('photo.png') or P('photo.mkv')
    M_PH, g = mat('print')
    if PH:
        im = bpy.data.images.load(PH)
        if PH.endswith('.mkv'):
            im.source = 'MOVIE'
        uv = g.n('ShaderNodeUVMap').outputs[0]
        uv = g.n('ShaderNodeMapping', Vector=uv, Location=(0.11, 0, 0), Scale=(0.78, 1, 1)).outputs[0] if SHOT == 16 else uv
        nd = g.n('ShaderNodeTexImage', {'image': im, 'extension': 'CLIP'}, _0=uv)
        if PH.endswith('.mkv'):
            nd.image_user.frame_duration = 1
            nd.image_user.frame_start = 1
            nd.image_user.use_cyclic = True
        c = nd.outputs[0]
    else:
        c = g.n('ShaderNodeRGB').outputs[0]
    if SHOT == 14:
        em = g.n('ShaderNodeEmission', Color=g.n('ShaderNodeHueSaturation', Color=c, Saturation=0.92).outputs[0], Strength=1.0).outputs[0]
        g.out(em)
    else:
        g.out(
            g.n(
                'ShaderNodeBsdfPrincipled',
                Base_Color=g.mixc(
                    1.0, g.n('ShaderNodeHueSaturation', Color=c, Saturation=0.95, Value=0.95).outputs[0], (1.0, 0.97, 0.91, 1), 'MULTIPLY'
                ),
                Roughness=0.55,
                Specular_IOR_Level=0.12,
            ).outputs[0]
        )


def plane_uv(name, w, h, m, loc, rot, curl=0.0):
    nu, nv = 40, 30
    vs, fs, _uvs = [], [], []
    for i in range(nu):
        for j in range(nv):
            u, v = i / (nu - 1), j / (nv - 1)
            vs.append(((u - 0.5) * w, curl * ((u - 0.5) ** 2) * 4 * w + 0.4 * curl * (v - 0.5) ** 2 * w, (v - 0.5) * h))
    for i in range(nu - 1):
        for j in range(nv - 1):
            fs.append((i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    l = me.uv_layers.new(name='UVMap')
    for p in me.polygons:
        for li in p.loop_indices:
            k = me.loops[li].vertex_index
            l.data[li].uv = ((k // nv) / (nu - 1), (k % nv) / (nv - 1))
    me.shade_smooth()
    return put(name, me, loc, rot, m=m)


if SHOT == 16:
    M_PAP, g = mat('paper')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.86, 0.83, 0.77, 1), Roughness=0.35).outputs[0])
    PL, PR_ = Vector((-0.117, -0.060, 0.0)), (D(-17), 0, D(-21))
    rt = Euler(PR_).to_matrix()
    plane_uv('paper', 0.118, 0.094, M_PAP, PL + rt @ Vector((0, 0.0006, 0.047)), PR_, 0.02)
    plane_uv('photo', 0.104, 0.0585 * 1.28, M_PH, PL + rt @ Vector((0, -0.0003, 0.050)), PR_, 0.02)


# ------------------------------------------------------------------ the lens we look through
def cam(f):
    u = sm(A, B, f)
    lin = (f - A) / max(1, B - A)
    if SHOT == 1:
        return (0.175, -0.430, 0.072), (0.020, 0.0, 0.052), 62, 4.0, tuple(EYE + Vector((0, 0.008, 0)))
    if SHOT == 2:
        return (-0.040, -0.168, 0.052), (0.0115, -0.056, 0.0345), 66, 9.0, tuple(EYE + Vector((0, 0.016, 0)))
    if SHOT == 3:
        return (0.01, -0.255, 0.050), (0.01 + 0.10 * lin, -1.25, 0.090), 27, 2.8, (0, -2.6 - 1.2 * u, 0)
    if SHOT == 4:
        return (-0.150, -0.290, 0.030), (0.004, -0.02, 0.040), 70, 4.0, tuple(EYE)
    if SHOT == 5:
        return (0.28, -0.62, 0.13), (0.015, 0.02, 0.060), 58, 4.5, tuple(EYE)
    if SHOT == 6:
        return (0.055, 0.250, 0.150), (-0.22, -6.0, -0.06), 33, 4.0, (0, -6, 0.5)
    if SHOT == 7:
        return (0.098, -0.150, 0.066), (0.012, -0.052, 0.034), 62, 8.0, tuple(EYE + Vector((0.004, 0.006, 0.012)))
    if SHOT == 8:
        return (0.30, -1.4, 0.18), (0.50 + 0.25 * u, -6.0, 0.46), 46, 2.4, (0, -6, 0.5)
    if SHOT == 9:
        return (-0.105, -0.270, 0.052), (0.008, -0.02, 0.037), 74, 4.0, tuple(EYE)
    if SHOT == 10:
        return (
            (-0.55, -2.75, GZ + 0.135),
            (0.20, -4.6, GZ + 0.10),
            34,
            2.8,
            key([(325, (0, -3.70, 0)), (340, (0, -4.10, 0)), (358, (0, -5.4, 0))], f),
        )
    if SHOT == 11:
        return (
            (-0.10, -1.05, 0.30),
            (0.42, -3.5, 0.44),
            52,
            2.2,
            key([(361, (0, -5.9, 0.5)), (380, (0, -5.0, 0.5)), (388, (0, -3.35, 0.4))], f),
        )
    if SHOT == 12 or PHOTO:
        p = balloon(CLOSE if PHOTO else f)[0]
        return (0.01, -0.255, 0.050), (0.018, -1.25, 0.085), 27, 3.5, tuple(p + Vector((0, 0.09, 0)))
    if SHOT == 13:
        return (-0.030, -0.172, 0.054), (0.0108, -0.056, 0.0345), 74, 9.0, tuple(EYE + Vector((0, 0.016, 0)))
    if SHOT == 14:
        return (0, -1, 0), (0, 0, 0), 50, 8, (0, 0, 0)
    if SHOT == 15:
        return (0.42, -1.05, 0.26), (-0.02, 0.10, 0.10), 45, 4.5, tuple(EYE)
    return (
        (0.085 - 0.020 * u, -0.545 + 0.07 * u, 0.112 - 0.008 * u),
        (0.004 + 0.006 * u, 0.0, 0.082 - 0.004 * u),
        49,
        5.0,
        key([(529, (-0.10, -0.075, 0.05)), (560, (-0.10, -0.075, 0.05)), (580, tuple(EYE)), (640, tuple(EYE))], f),
    )


CAM = camera(cam)
if POV:
    # the lens's own rim and blades, soft, just in front of us
    c0 = Vector(cam(F0)[0])
    d0 = (Vector(cam(F0)[1]) - c0).normalized()
    hp = bpy.data.objects.new('rim', None)
    sc.collection.objects.link(hp)
    hp.rotation_mode = 'QUATERNION'
    hp.location = c0 + d0 * 0.040
    hp.rotation_quaternion = (-d0).to_track_quat('Z', 'Y')
    inside(hp, 1.26)
    for o in list(bpy.data.objects):
        if o.name.startswith('tube'):
            bpy.data.objects.remove(o)
    quadm, g = mat('rimblack')
    g.out(g.n('ShaderNodeBsdfDiffuse', Color=(0.001, 0.001, 0.001, 1)).outputs[0])
    o = lathe('rimo', [(0.0168, 0.0), (0.09, 0.0)], quadm, 96)
    o.parent = hp
if SHOT == 14:
    for o in list(bpy.data.objects):
        if o.type == 'MESH':
            bpy.data.objects.remove(o)
    W_ = 0.72
    k = W_ * 1.0
    plane_uv('photo', 0.72, 0.405, M_PH, (0, 0, 0), (0, 0, 0))
    CAM.data.dof.use_dof = False
straight()
# ------------------------------------------------------------------ light
w_ = bpy.data.worlds.new('w')
sc.world = w_
w_.use_nodes = True
g = Gr(w_.node_tree)
env, est, ecol, rot_ = (
    ('venice_sunset', 0.75, (1.0, 0.74, 0.60), PR['sky_evening'])
    if EVE
    else ('venetian_crossroads', 1.45 if SUN else 1.85, (0.80, 0.92, 1.18), PR['sky_day'])
)
mp = g.n('ShaderNodeMapping', Vector=g.n('ShaderNodeTexCoord').outputs['Generated'], Rotation=(0, 0, D(rot_))).outputs[0]
tx = g.n('ShaderNodeTexEnvironment', {'image': img(env)}, _0=mp).outputs[0]
tx = g.n('ShaderNodeMixRGB', {'blend_type': 'DARKEN'}, _0=1.0, _1=tx, _2=(5.0, 5.0, 5.0, 1)).outputs[0]
g.n('ShaderNodeOutputWorld', Surface=g.n('ShaderNodeBackground', Color=g.mixc(1.0, tx, ecol + (1,), 'MULTIPLY'), Strength=est).outputs[0])
EXPO = 0.55
if EVE:
    l = bpy.data.lights.new('sun', 'SUN')
    l.angle = D(0.8)
    so = bpy.data.objects.new('sun', l)
    sc.collection.objects.link(so)
    so.rotation_euler = Vector((-0.86, -0.42, 0.25)).to_track_quat('Z', 'Y').to_euler()
    l.energy = 5.5
    l.color = (1.0, 0.56, 0.26)
    EXPO = 0.35
    area('fill', (0.5, -1.2, 0.9), (0, 0, 0.03), (0.9, 0.7), 4.0, (0.62, 0.66, 0.95))
    if SHOT == 16:
        for f in range(F0 - 2, F1 + 3):
            l.energy = mix(5.5, 2.6, sm(560, 640, f))
            l.keyframe_insert('energy', frame=f)
else:
    area('sky', (-0.5, -1.5, 1.8), (0, 0, 0.03), (1.6, 1.2), 13, (0.72, 0.84, 1.0))
    area('rim', (0.7, 0.55, 0.7), (0, 0, 0.03), (0.5, 0.4), 3.0, (0.80, 0.88, 1.0))
    ss = area(
        'street',
        (1.2, -2.6, 5.2),
        (1.2, -4.6, 0),
        (7.0, 3.5),
        (300 if SHOT in (8, 10, 11) else 190 if SHOT in (6, 12) or PHOTO else 95) if SUN else 190,
        (0.62, 0.76, 1.0),
    )
    ss.visible_glossy = False
    if SUN:
        l = bpy.data.lights.new('sun', 'SUN')
        l.angle = D(0.55)
        so = bpy.data.objects.new('sun', l)
        sc.collection.objects.link(so)
        sd_ = Vector((0.52, -0.62, 0.59)).normalized()
        so.rotation_euler = sd_.to_track_quat('Z', 'Y').to_euler()
        l.energy = 9.0
        l.color = (1.0, 0.83, 0.62)
        EXPO = -0.15
        if SHOT in (8, 10, 11):
            EXPO = 0.45
        if SHOT in (6, 12) or PHOTO:
            EXPO = 0.10

        # the house across the street keeps the sun off everything but the stall; as the sun climbs, the edge of its shadow comes down the table
        def up(f):
            return key([(181, 0.52), (186, 0.53), (210, 0.655), (216, 0.66)], f) if SHOT == 5 else 0.66

        for f in range(F0 - 2, F1 + 3):
            so.rotation_euler = Vector((0.52, -0.62, up(f))).to_track_quat('Z', 'Y').to_euler()
            so.keyframe_insert('rotation_euler', frame=f)
if SHOT in (12, 13) or PHOTO:
    area('bounce', (0.30, -0.30, 0.45), tuple(balloon(440)[0]), (0.3, 0.2), 2.4, (1.0, 0.90, 0.78)).visible_glossy = False
if SHOT in (1, 2, 4, 5, 7, 9, 13, 15, 16):
    area(
        'eye', tuple(EYE + Vector((-0.10, -0.42, 0.22))), tuple(EYE), (0.10, 0.14), 0.26 if not EVE else 0.15, (0.92, 0.96, 1.0)
    ).visible_glossy = False
if SHOT in (5,):
    # the glint as the sun's edge crosses the glass
    for f in range(F0 - 2, F1 + 3):
        pass
render_setup(EXPO, None, 0.5)
if SHOT == 14:
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = 0.0
