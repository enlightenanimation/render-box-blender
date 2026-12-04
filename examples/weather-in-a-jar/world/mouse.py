# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# The mouse: a scanned-quality CC0 rat, re-skinned, with fur, whiskers and a body that can act. Read by film.py.
# Rest pose, nose along +x: tail tip x=-0.107, tail root -0.034, hind feet about -0.02, fore feet 0.012, nose 0.041.
def rest_mesh():
    me = SRC['street_rat__0'].copy()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(me)
    bm.free()
    me.transform(Matrix.Rotation(math.pi / 2, 4, 'Z'))
    return me


MM = rest_mesh()
V0 = np.empty(len(MM.vertices) * 3)
MM.vertices.foreach_get('co', V0)
V0 = V0.reshape(-1, 3)
BIG = max(V0[:, 2])
ISL = sorted(islands(MM), key=len, reverse=True)
print('MOUSE islands', [(len(i), V0[i].min(0).round(4).tolist(), V0[i].max(0).round(4).tolist()) for i in ISL[:8]], flush=True)
EYE = np.zeros(len(V0), bool)
CLAW = np.zeros(len(V0), bool)
for i in ISL[1:]:
    c = V0[i].mean(0)
    if c[0] > 0.022 and c[2] > 0.012 and len(i) < 3000 and np.ptp(V0[i], axis=0).max() < 0.008:
        EYE[i] = True
    elif c[2] < 0.006:
        CLAW[i] = True
# the small lump between the hind legs is smoothed away under the fur
lump = (np.abs(V0[:, 1]) < 0.0028) & (V0[:, 0] > -0.03) & (V0[:, 0] < -0.008) & (V0[:, 2] < 0.0095)
V0[lump, 2] = np.maximum(V0[lump, 2], 0.0088)


def S_(x, a, b):
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


X0, Y0, Z0 = V0[:, 0], V0[:, 1], V0[:, 2]
W_HEAD = S_(X0, 0.004, 0.0215)
W_NOSE = S_(X0, 0.031, 0.040)
W_TAIL = S_(-X0, 0.030, 0.042)
W_EAR = S_(Z0, 0.0235, 0.0265) * (np.abs(Y0) > 0.0045) * S_(X0, 0.011, 0.013) * (1 - S_(X0, 0.0245, 0.0265))
FORE = S_(-Z0, -0.0125, -0.004) * S_(X0, -0.002, 0.003) * (1 - S_(X0, 0.0225, 0.0245))
HIND = S_(-Z0, -0.0115, -0.004) * S_(-X0, 0.003, 0.008) * (1 - S_(-X0, 0.029, 0.033))
W_UP = S_(X0, -0.030, 0.006)


def rot(v, piv, ax, ang, w):
    """Turn points about an axis through piv; ang is scaled per point by w."""
    a = ang * w
    c, s = np.cos(a), np.sin(a)
    q = v - piv
    o = q.copy()
    i, j = {'x': (1, 2), 'y': (2, 0), 'z': (0, 1)}[ax]
    o[:, i] = q[:, i] * c - q[:, j] * s
    o[:, j] = q[:, i] * s + q[:, j] * c
    return o + piv


def body(st):
    """The mouse's points for one state: every value is in degrees or millimetres."""
    g = st.get
    v = V0.copy()
    t = g('t', 0.0)
    br = math.sin(t * g('breath', 9.0))
    v[:, 1] *= 1 + 0.028 * br * S_(X0, -0.034, -0.012) * (1 - S_(X0, 0.004, 0.012))
    v[:, 2] += 0.0004 * br * S_(Z0, 0.012, 0.03) * (1 - W_HEAD)
    for side, w_, k in ((1, FORE, 'fl'), (-1, FORE, 'fr'), (1, HIND, 'hl'), (-1, HIND, 'hr')):
        w = w_ * (Y0 * side > 0)
        dx, dz = g(k, (0, 0))
        v[:, 0] += w * dx * 1e-3
        v[:, 2] += w * dz * 1e-3
    v[:, 2] -= g('crouch', 0) * 1e-3 * S_(Z0, 0.006, 0.02)
    v[:, 0] += g('stretch', 0) * 1e-3 * S_(X0, -0.02, 0.02)
    if g('up', 0):
        v = rot(v, np.array([-0.022, 0, 0.010]), 'y', -D(g('up')), W_UP)
    n = np.array([0.006, 0, 0.0165])
    n = rot(n[None], np.array([-0.022, 0, 0.010]), 'y', -D(g('up', 0)), np.array([0.85]))[0]
    v = rot(v, n, 'y', -D(g('pitch', 0)), W_HEAD)
    v = rot(v, n, 'x', D(g('roll', 0)), W_HEAD)
    v = rot(v, n, 'z', D(g('yaw', 0)), W_HEAD)
    nz = g('sniff', 0.0)
    if nz:
        tw = nz * math.sin(t * 42)
        v[:, 2] += W_NOSE * tw * 0.00045
        v[:, 0] += W_NOSE * abs(tw) * 0.0002
    ear = g('ear', 0.0)
    v[:, 0] -= W_EAR * ear * 0.0035
    v[:, 2] -= W_EAR * ear * 0.0028
    d = np.clip(-X0 - 0.034, 0, None)
    sw = g('tail', (14.0, 2.0, 0.0))
    wv = np.sin(d * 46 - t * sw[1]) * np.minimum(d / 0.05, 1.0) * sw[0] * 1e-3
    v[:, 1] += W_TAIL * wv
    v[:, 2] += W_TAIL * (sw[2] * 1e-3 * (d / 0.07) ** 1.4 + 0.0016)
    return v


# ---- what the fur grows from: roots on the skin, coloured from the scan, combed back
tri = np.array([p.vertices[:] if len(p.vertices) == 3 else p.vertices[:3] for p in MM.polygons if True])
poly4 = [p for p in MM.polygons if len(p.vertices) == 4]
if poly4:
    tri = np.concatenate([tri, np.array([[p.vertices[0], p.vertices[2], p.vertices[3]] for p in poly4])])


def fur_weight(c):
    x, y, z = c[:, 0], c[:, 1], c[:, 2]
    w = np.ones(len(c))
    w *= 1 - 0.9 * S_(-x, 0.033, 0.040)
    w *= 1 - S_(x, 0.0390, 0.0403)
    w *= 1 - 0.93 * S_(z, 0.0245, 0.0262) * (np.abs(y) > 0.005) * (x > 0.011) * (x < 0.0255)
    w *= 1 - 0.97 * S_(-z, -0.0055, -0.0025)
    return w


def make_fur(count, seed=1):
    rs = np.random.default_rng(seed)
    a, b, c = V0[tri[:, 0]], V0[tri[:, 1]], V0[tri[:, 2]]
    cen = (a + b + c) / 3
    nn = np.cross(b - a, c - a)
    area = np.linalg.norm(nn, axis=1) / 2
    ok = ~(EYE[tri].any(1) | CLAW[tri].any(1))
    w = area * fur_weight(cen) * ok * (1 + 1.2 * S_(cen[:, 0], 0.015, 0.03))
    w /= w.sum()
    k = rs.choice(len(tri), count, p=w)
    u, v = rs.random(count), rs.random(count)
    f = u + v > 1
    u[f], v[f] = 1 - u[f], 1 - v[f]
    n = nn[k] / np.maximum(np.linalg.norm(nn[k], axis=1), 1e-12)[:, None]
    root = a[k] * (1 - u - v)[:, None] + b[k] * u[:, None] + c[k] * v[:, None]
    if EYE.any():
        for side in (1, -1):
            e = V0[EYE & (Y0 * side > 0)]
            if len(e):
                ec = e.mean(0)
                far = np.linalg.norm(root - ec, axis=1) > np.ptp(e, axis=0).max() * 0.56
                k, u, v, n, root = k[far], u[far], v[far], n[far], root[far]
    N = len(k)
    x = root[:, 0]
    face = S_(x, 0.016, 0.036)
    comb = np.stack([-np.ones(N), 0.25 * np.sign(root[:, 1]), -0.35 - 0.5 * (root[:, 2] < 0.014)], 1)
    comb[:, 2] *= 1 - 0.7 * face
    comb += rs.normal(0, 0.22, (N, 3))
    comb -= n * (comb * n).sum(1)[:, None]
    comb /= np.linalg.norm(comb, axis=1)[:, None]
    L = 0.0042 * (1 - 0.70 * face) * (1 - 0.35 * S_(-x, 0.0, -0.0)) * rs.uniform(0.65, 1.2, N)
    L *= 1 - 0.75 * S_(-root[:, 2], -0.009, -0.003)
    L *= 1 - 0.75 * S_(-x, 0.032, 0.040)
    guard = rs.random(N) < 0.06
    L[guard] *= 1.45
    d = n * (0.30 + 0.16 * rs.random(N))[:, None] + comb * 0.95
    d /= np.linalg.norm(d, axis=1)[:, None]
    # in the triangle's own frame, so the fur follows the skin
    e1 = b[k] - a[k]
    e1 /= np.maximum(np.linalg.norm(e1, axis=1), 1e-12)[:, None]
    e2 = np.cross(n, e1)
    dl = np.stack([(d * e1).sum(1), (d * e2).sum(1), (d * n).sum(1)], 1)
    # the scan's colour at the root
    im = next(i for i in bpy.data.images if i.name.startswith('street_rat_diff'))
    w_, h_ = im.size
    px = np.empty(w_ * h_ * 4, np.float32)
    im.pixels.foreach_get(px)
    px = px.reshape(h_, w_, 4)
    uvl = MM.uv_layers.active.data
    uvs = np.empty(len(uvl) * 2)
    uvl.foreach_get('uv', uvs)
    uvs = uvs.reshape(-1, 2)
    first = np.zeros(len(V0), int)
    lv = np.empty(len(MM.loops), int)
    MM.loops.foreach_get('vertex_index', lv)
    first[lv] = np.arange(len(lv))
    uv = uvs[first[tri[k, 0]]]
    col = px[(np.clip(uv[:, 1], 0, 0.999) * h_).astype(int), (np.clip(uv[:, 0], 0, 0.999) * w_).astype(int), :3]
    lum = col.mean(1, keepdims=True)
    back = np.array([0.150, 0.090, 0.047])
    pale = np.array([0.52, 0.40, 0.28])
    bel = (S_(-root[:, 2], -0.0165, -0.0095) * (0.55 + 0.45 * S_(x, 0.0, 0.03)))[:, None]
    col = (
        (back * (1 - bel) + pale * bel)
        * (0.55 + 0.45 * np.clip(lum / max(1e-4, np.median(lum)), 0.3, 1.8))
        * rs.uniform(0.72, 1.25, (N, 1))
    )
    col[guard] *= 0.45
    return dict(k=k, u=u, v=v, dl=dl, L=L, col=np.clip(col, 0.01, 0.9), bend=rs.normal(0, 0.16, (N, 3)), N=N)


M_FUR, g = mat('fur')
att = g.n('ShaderNodeAttribute', {'attribute_name': 'col', 'attribute_type': 'GEOMETRY'}).outputs['Color']
ci = g.n('ShaderNodeHairInfo').outputs['Intercept']
fc_ = g.mixc(g.math('MULTIPLY', ci, 0.55), att, g.mixc(1.0, att, (1.9, 1.75, 1.5, 1), 'MULTIPLY'))
hp = g.n('ShaderNodeBsdfHairPrincipled', {'parametrization': 'COLOR'})
g.t.links.new(fc_, hp.inputs['Color'])
hp.inputs['Roughness'].default_value = 0.42
hp.inputs['Radial Roughness'].default_value = 0.6
hp.inputs['Coat'].default_value = 0.1
g.out(hp.outputs[0])
M_WH, g = mat('whisker')
g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.60, 0.55, 0.48, 1), Roughness=0.35, Transmission_Weight=0.2).outputs[0])
M_SKIN, g = mat('skin')
im_ = next(i for i in bpy.data.images if i.name.startswith('street_rat_diff'))
nr_ = next(i for i in bpy.data.images if i.name.startswith('street_rat_nor'))
tc = g.n('ShaderNodeTexCoord')
t_ = g.n('ShaderNodeTexImage', {'image': im_}, _0=tc.outputs['UV']).outputs[0]
bare = g.n('ShaderNodeAttribute', {'attribute_name': 'bare'}).outputs['Fac']
fur_c = g.mixc(1.0, t_, (0.95, 0.68, 0.45, 1), 'MULTIPLY')
pink = g.mixc(0.80, g.mixc(1.0, t_, (3.6, 2.5, 2.1, 1), 'MULTIPLY'), (0.64, 0.39, 0.34, 1))
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled',
        Base_Color=g.mixc(bare, fur_c, pink),
        Roughness=0.48,
        Subsurface_Weight=g.math('MULTIPLY', bare, 0.35),
        Subsurface_Radius=(0.0022, 0.0010, 0.0006),
        Subsurface_Scale=1.0,
        Normal=g.n(
            'ShaderNodeNormalMap', Strength=0.7, Color=g.n('ShaderNodeTexImage', {'image': nr_}, _0=tc.outputs['UV']).outputs[0]
        ).outputs[0],
    ).outputs[0]
)
M_EYE, g = mat('eye')
g.out(
    g.n(
        'ShaderNodeBsdfPrincipled', Base_Color=(0.006, 0.004, 0.003, 1), Roughness=0.03, IOR=1.45, Coat_Weight=1.0, Coat_Roughness=0.01
    ).outputs[0]
)
BARE = np.clip(1.0 - fur_weight(V0), 0, 1) * (1 - 0.35 * S_(-X0, 0.036, 0.06))


class Mouse:
    def __init__(s, name, scale=1.0, hairs=90000, seed=1, tone=(1, 1, 1)):
        s.me = MM.copy()
        s.me.materials.clear()
        s.me.materials.append(M_SKIN)
        s.me.materials.append(M_EYE)
        s.scale = scale
        at = s.me.attributes.new('bare', 'FLOAT', 'POINT')
        at.data.foreach_set('value', BARE.astype(np.float32))
        idx = np.array([1 if EYE[p.vertices[0]] else 0 for p in s.me.polygons], np.int32)
        s.me.polygons.foreach_set('material_index', idx)
        s.me.shade_smooth()
        s.o = put(name, s.me)
        s.o.scale = (scale,) * 3
        s.f = make_fur(hairs, seed)
        N = s.f['N']
        rs = np.random.default_rng(seed + 9)
        wh = []
        for side in (1, -1):
            for j in range(11):
                a = rs.uniform(-0.75, 0.75)
                wh.append((side, 0.0352 - 0.0022 * (j % 4), 0.0150 + a * 0.0016, a, rs.uniform(0.013, 0.023), rs.uniform(-0.3, 0.5)))
        s.wh = wh
        s.hc = bpy.data.hair_curves.new(name + '_fur')
        s.hc.add_curves([4] * N + [6] * len(wh))
        s.np_ = N * 4 + 6 * len(wh)
        rad = np.tile(np.array([0.000030, 0.000032, 0.000022, 0.000003]), N)
        rad = np.concatenate([rad, np.tile(np.array([0.00006, 0.000052, 0.000042, 0.00003, 0.000018, 0.000004]), len(wh))])
        at = s.hc.attributes.get('radius') or s.hc.attributes.new('radius', 'FLOAT', 'POINT')
        at.data.foreach_set('value', rad.astype(np.float32))
        c = np.concatenate([s.f['col'] * np.array(tone), np.tile(np.array([[0.75, 0.68, 0.58]]), (len(wh), 1))])
        c = np.concatenate([c, np.ones((len(c), 1))], 1)
        at = s.hc.attributes.new('col', 'FLOAT_COLOR', 'CURVE')
        at.data.foreach_set('color', c.astype(np.float32).ravel())
        s.hc.materials.append(M_FUR)
        s.ho = bpy.data.objects.new(name + '_fur', s.hc)
        sc.collection.objects.link(s.ho)
        s.ho.parent = s.o
        s.fn = None

    def set(s, st):
        v = body(st)
        s.me.vertices.foreach_set('co', v.astype(np.float32).ravel())
        s.me.update()
        f = s.f
        k = f['k']
        a, b, c = v[tri[k, 0]], v[tri[k, 1]], v[tri[k, 2]]
        e1 = b - a
        n = np.cross(e1, c - a)
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        e1 /= np.maximum(np.linalg.norm(e1, axis=1), 1e-12)[:, None]
        e2 = np.cross(n, e1)
        r = a * (1 - f['u'] - f['v'])[:, None] + b * f['u'][:, None] + c * f['v'][:, None]
        dl = f['dl']
        d = e1 * dl[:, :1] + e2 * dl[:, 1:2] + n * dl[:, 2:]
        L = f['L'][:, None]
        bd = f['bend'] * L
        dn = -n * L * 0.16
        pts = np.stack([r - n * 0.0001, r + d * L * 0.36, r + d * L * 0.70 + bd * 0.35 + dn * 0.4, r + d * L + bd + dn], 1).reshape(-1, 3)
        # whiskers: from the snout, swept back, trembling with the nose
        n0 = np.array([0.006, 0, 0.0165])
        out = []
        t = st.get('t', 0)
        tw = st.get('sniff', 0) * math.sin(t * 42 + 1) * 0.10
        Matrix.Identity(3)
        for side, x, z, a_, ln, cv in s.wh:
            base = np.array([x, side * 0.0030, z])
            dr = np.array([-0.20 - 0.35 * st.get('ear', 0) + 0.25 * cv, side * 1.0, a_ * 0.55 + tw])
            dr /= np.linalg.norm(dr)
            for q in range(6):
                u = q / 5
                out.append(base + dr * ln * u + np.array([-0.35 * u * u * ln * (0.6 + 0.4 * cv), 0, (-0.20 + 0.15 * a_) * u * u * ln]))
        w = np.array(out)
        one = np.ones(len(w))
        w[:, 0] += st.get('stretch', 0) * 1e-3
        if st.get('up', 0):
            w = rot(w, np.array([-0.022, 0, 0.010]), 'y', -D(st['up']), one)
        n_ = rot(n0[None], np.array([-0.022, 0, 0.010]), 'y', -D(st.get('up', 0)), np.array([0.85]))[0]
        w[:, 2] -= st.get('crouch', 0) * 1e-3
        w = rot(w, n_, 'y', -D(st.get('pitch', 0)), one)
        w = rot(w, n_, 'x', D(st.get('roll', 0)), one)
        w = rot(w, n_, 'z', D(st.get('yaw', 0)), one)
        s.hc.position_data.foreach_set('vector', np.concatenate([pts, w]).astype(np.float32).ravel())
        s.hc.update_tag()

    def place(s, st, f):
        s.o.location = st['p']
        s.o.rotation_euler = Euler((D(st.get('lean', 0)), D(st.get('slope', 0)), D(st['dir'])))
        s.o.keyframe_insert('location', frame=f)
        s.o.keyframe_insert('rotation_euler', frame=f)

    def nose(s, st):
        v = body(st)[int(np.argmax(X0))] * s.scale
        m = Matrix.Translation(Vector(st['p'])) @ Euler((D(st.get('lean', 0)), D(st.get('slope', 0)), D(st['dir']))).to_matrix().to_4x4()
        return m @ Vector(v)


def gait(t, speed, amp=7.0, lift=4.0):
    """Feet for a run or a creep: diagonal pairs."""
    o = {}
    for k, ph in (('fl', 0), ('hr', 0.35), ('fr', math.pi), ('hl', math.pi + 0.35)):
        a = t * speed + ph
        o[k] = (amp * math.cos(a), max(0.0, lift * math.sin(a)))
    return o
