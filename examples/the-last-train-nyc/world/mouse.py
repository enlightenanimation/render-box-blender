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


MX0, MY0, MZ0 = V0[:, 0], V0[:, 1], V0[:, 2]  # own names: a film's script may have its own X0 (the Train's platform ends)
W_HEAD = S_(MX0, 0.004, 0.0215)
W_NOSE = S_(MX0, 0.031, 0.040)
W_TAIL = S_(-MX0, 0.030, 0.042)
W_EAR = S_(MZ0, 0.0235, 0.0265) * (np.abs(MY0) > 0.0045) * S_(MX0, 0.011, 0.013) * (1 - S_(MX0, 0.0245, 0.0265))
W_UP = S_(MX0, -0.030, 0.006)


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


# ---- the legs: Each leg turns about its shoulder or hip inside the body and its paw stays level on the ground, so a paw set down
# stays where it was set while the body goes on over it. A key fl/fr/hl/hr is (dx, dy, dz[, flex]): where that paw is
# from its place in the scan, in millimetres of the model, and how far its toes curl (degrees) while it is lifted.
LEGS = {  # pivot, ankle, the paw's middle on the ground (metres of the model, left side; the right is the mirror)
    'f': ((0.0080, 0.0060, 0.0150), (0.0100, 0.0068, 0.0035), (0.0155, 0.0062)),
    'h': ((-0.0190, 0.0085, 0.0160), (-0.0212, 0.0087, 0.0035), (-0.0160, 0.0090)),
}
COL = {'f': (0.0095, 0.0067), 'h': (-0.0212, 0.0086)}     # the leg's column: where it leaves the body (x, y)
PAWX = {'f': (0.0055, 0.0230), 'h': (-0.0250, -0.0090)}  # the paw, heel to claws


def _leg_weights(kind):
    cx, cy = COL[kind]
    ay = np.abs(MY0)
    rxy = np.hypot(MX0 - cx, ay - cy)
    col = S_(-MZ0, -0.0115, -0.0045) * (1 - S_(rxy, 0.0055, 0.0105))
    a, b = PAWX[kind]
    paw = S_(-MZ0, -0.0048, -0.0032) * S_(MX0, a - 0.002, a) * (1 - S_(MX0, b, b + 0.002)) * (1 - S_(np.abs(ay - cy), 0.0045, 0.0060))
    return np.maximum(col, paw), paw


W_LEG, W_PAW = {}, {}
for _k in ('f', 'h'):
    W_LEG[_k], W_PAW[_k] = _leg_weights(_k)
W_SIDE = {1: S_(MY0, 0.0005, 0.0035), -1: S_(-MY0, 0.0005, 0.0035)}
PAWS = {k[0] + s: (LEGS[k[0]][2][0], LEGS[k[0]][2][1] * (1 if s == 'l' else -1)) for k in ('f', 'h') for s in ('l', 'r')}


def leg(v, kind, side, dx, dy, dz, flex):
    """Move one paw by (dx, dy, dz) metres of the model: the leg turns about its pivot and stretches, the paw stays level."""
    piv, ank, _ = LEGS[kind]
    P = np.array([piv[0], piv[1] * side, piv[2]])
    A0 = np.array([ank[0], ank[1] * side, ank[2]])
    a = A0 - P
    b = a + np.array([dx, min(0.005, max(-0.005, dy)), dz])
    th = math.atan2(b[0], -b[2]) - math.atan2(a[0], -a[2])     # forward, about y
    ps = math.atan2(b[1], -b[2]) - math.atan2(a[1], -a[2])     # out to the side, about x
    r = min(1.35, max(0.7, float(np.linalg.norm(b) / np.linalg.norm(a))))
    w = W_LEG[kind] * W_SIDE[side]
    if not (abs(th) > 1e-5 or abs(ps) > 1e-5 or abs(r - 1) > 1e-5 or abs(flex) > 1e-5):
        return v
    ax = a / np.linalg.norm(a)
    q = v - P
    along = np.clip(q @ ax, 0, float(np.linalg.norm(a)))
    v = v + ax[None] * (along * (r - 1) * w)[:, None]
    v = rot(v, P, 'y', -th, w)
    v = rot(v, P, 'x', ps, w)
    # where the ankle went, by the same turns at full weight
    A = P + ax * np.linalg.norm(a) * r
    A = rot(A[None], P, 'y', -th, np.ones(1))[0]
    A = rot(A[None], P, 'x', ps, np.ones(1))[0]
    wp = W_PAW[kind] * W_SIDE[side]
    v = rot(v, A, 'x', -ps, wp)
    v = rot(v, A, 'y', th + flex, wp)
    return v


def legs(v, g):
    for k in ('fl', 'fr', 'hl', 'hr'):
        f = g(k, None)
        if not f:
            continue
        f = tuple(f) + (0, 0)
        if len(f) == 4:                         # (dx, dz) from an older key
            f = (f[0], 0, f[1], 0)
        dx, dy, dz, fl_ = f[:4]
        v = leg(v, k[0], 1 if k[1] == 'l' else -1, dx * 1e-3, dy * 1e-3, dz * 1e-3, D(fl_))
    return v


def body(st):
    """The mouse's points for one state: every value is in degrees or millimetres."""
    g = st.get
    v = V0.copy()
    t = g('t', 0.0)
    br = math.sin(t * g('breath', 9.0))
    v[:, 1] *= 1 + 0.028 * br * S_(MX0, -0.034, -0.012) * (1 - S_(MX0, 0.004, 0.012))
    v[:, 2] += 0.0004 * br * S_(MZ0, 0.012, 0.03) * (1 - W_HEAD)
    v = legs(v, g)
    v[:, 2] -= g('crouch', 0) * 1e-3 * S_(MZ0, 0.006, 0.02)
    v[:, 0] += g('stretch', 0) * 1e-3 * S_(MX0, -0.02, 0.02)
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
    d = np.clip(-MX0 - 0.034, 0, None)
    sw = g('tail', (14.0, 2.0, 0.0))
    wv = np.sin(d * 46 - t * sw[1]) * np.minimum(d / 0.05, 1.0) * sw[0] * 1e-3
    v[:, 1] += W_TAIL * wv
    tb = g('tail_bend', 0.0)
    if tb:  # swung out against a turn, more towards its tip
        v[:, 1] += W_TAIL * D(tb) * d * np.minimum(d / 0.04, 1.0)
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
            e = V0[EYE & (MY0 * side > 0)]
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
BARE = np.clip(1.0 - fur_weight(V0), 0, 1) * (1 - 0.35 * S_(-MX0, 0.036, 0.06))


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
        v = body(st)[int(np.argmax(MX0))] * s.scale
        m = Matrix.Translation(Vector(st['p'])) @ Euler((D(st.get('lean', 0)), D(st.get('slope', 0)), D(st['dir']))).to_matrix().to_4x4()
        return m @ Vector(v)


GAITS = {  # the share of a stride each paw is down, and where in the stride each one is set down
    'trot': (0.5, {'fl': 0.0, 'hr': 0.04, 'fr': 0.5, 'hl': 0.54}),
    'bound': (0.24, {'hl': 0.0, 'hr': 0.06, 'fl': 0.42, 'fr': 0.56}),
}


class Steps:
    """Where each paw is on every frame of one shot, worked out once from where the body goes.

    pose(f) -> (x, y, heading in degrees, on the ground) for frames f0..f1. The stride is paced by the distance the
    paws are carried (turning on the spot counts), so a paw that is down stays where it was set; it is lifted in its
    turn of the stride and set down where the body will be over it halfway through its time on the ground. Between
    bouts of going, a paw left far from under the body takes one small step back under it.
    """

    def __init__(s, pose, f0, f1, scale, vref, fast=0.55, fmax=6.0, reach=0.0085, lift=3.2, sub=4, tail=1.0):
        s.f0, s.sub, s.scale = f0, sub, scale
        n = int(round((f1 - f0) * sub)) + 1
        T = f0 + np.arange(n) / sub
        ps = [pose(t) for t in T]
        X = np.array([[p[0], p[1]] for p in ps])
        H = np.unwrap(np.radians(np.array([p[2] for p in ps])))
        G = np.array([bool(p[3]) for p in ps])
        c, sn = np.cos(H), np.sin(H)
        HL = {k: np.array(v_) for k, v_ in PAWS.items()}

        def world(l, i):
            return X[i] + scale * np.array([c[i] * l[0] - sn[i] * l[1], sn[i] * l[0] + c[i] * l[1]])

        def local(p, i):
            q = (p - X[i]) / scale
            return np.array([c[i] * q[0] + sn[i] * q[1], -sn[i] * q[0] + c[i] * q[1]])

        home = {k: np.array([world(HL[k], i) for i in range(n)]) for k in HL}
        d = np.zeros(n)
        for k in home:
            d[1:] += np.linalg.norm(np.diff(home[k], axis=0), axis=1) / 4
        v = d * sub * 24                                   # metres a second, at the paws
        vs = np.convolve(v, np.ones(4 * sub + 1) / (4 * sub + 1), 'same')
        vr = vref * scale / 2.4
        on = (v > 0.009 * scale) & G
        kind = np.array([''] * n, dtype=object)
        i = 0
        while i < n:                                       # bouts of going; a pause under two frames does not end one
            if on[i]:
                j = i
                while j < n and (on[j] or on[j:j + 2 * sub].any()):
                    j += 1
                hi = [m for m in range(i, j) if vs[m] > fast * vr]
                lo = [m for m in range(i, j) if vs[m] > 0.7 * fast * vr]
                for m in range(i, j):                      # a bound from when it goes fast until it last slows
                    kind[m] = 'bound' if hi and hi[0] <= m <= lo[-1] else 'trot'
                i = j
            else:
                i += 1
        phase = np.zeros(n)
        ph = 0.0
        for i in range(n):
            if kind[i]:
                duty = GAITS[kind[i]][0]
                f = max(fmax * math.sqrt(min(1.0, v[i] / vr)), v[i] * duty / (2 * reach * scale))
                ph += min(f, 7.5) / (24 * sub)
            phase[i] = ph
        feet = {k: np.zeros((n, 4)) for k in HL}           # dx, dy, dz (mm of the model), flex (degrees)
        down = {k: home[k][0].copy() for k in HL}           # where a paw that is down stands
        up = {}                                             # a lifted paw: i0, from, to (offsets from home), j, u0, w
        for i in range(n):
            g_ = kind[i]
            if not G[i]:                                    # in the air: the shot keys the legs itself
                up.clear()
                for k in HL:
                    down[k] = home[k][i].copy()
                continue
            for k in HL:
                if k in up:
                    continue
                err = np.linalg.norm(down[k] - home[k][i]) / scale
                lift_it = None
                if g_:
                    duty, off = GAITS[g_]
                    u = (phase[i] + off[k]) % 1.0
                    u_ = (phase[i - 1] + off[k]) % 1.0 if i else u
                    if (u_ < duty <= u) or (u >= duty and err > 0.6 * reach) or err > 1.3 * reach:
                        want_land = phase[i] + (1.0 - u)
                        want_mid = want_land + duty / 2
                        j = i
                        while j < n - 1 and phase[j] < want_land and kind[j]:
                            j += 1
                        m = j
                        while m < n - 1 and phase[m] < want_mid and kind[m]:
                            m += 1
                        to = local(home[k][m], j) - HL[k]
                        lift_it = (u, j, to)
                elif err > 0.0035 and not up:
                    lift_it = (None, min(i + 3 * sub, n - 1), np.zeros(2))
                if lift_it:
                    u0, j, to = lift_it
                    up[k] = dict(i0=i, fr=local(down[k], i) - HL[k], to=to, j=j, u0=u0, w=0.0)
            for k in HL:
                if k in up:
                    sw = up[k]
                    if sw['u0'] is not None and g_:
                        duty, off = GAITS[g_]
                        u = (phase[i] + off[k]) % 1.0
                        w = 1.0 if u < sw['u0'] - 1e-9 else (u - sw['u0']) / max(1e-6, 1.0 - sw['u0'])
                    else:
                        w = (i - sw['i0']) / max(1, sw['j'] - sw['i0'])
                    w = max(sw['w'], min(w, sw['w'] + 0.5), (i - sw['i0']) / (6 * sub))
                    w = min(1.0, w)
                    sw['w'] = w
                    e = w * w * (3 - 2 * w)
                    rel = sw['fr'] + (sw['to'] - sw['fr']) * e
                    pw = world(HL[k] + rel, i)
                    size = min(1.0, max(0.35, float(np.linalg.norm(sw['to'] - sw['fr'])) / 0.010))
                    hgt = math.sin(math.pi * w) ** 0.8 * lift * size
                    flex = size * (20 * (1 - w) - 10 * w) * math.sin(math.pi * w)
                    if w >= 1.0:
                        down[k] = pw
                        del up[k]
                        hgt = flex = 0.0
                    l_ = rel
                else:
                    l_ = local(down[k], i) - HL[k]
                    hgt = flex = 0.0
                feet[k][i] = (l_[0] * 1e3, l_[1] * 1e3, hgt, flex)
        s.n, s.T, s.X, s.H, s.v, s.G = n, T, X, H, v, G
        s.feet, s.phase, s.kind = feet, phase, kind
        # the body with the stride: it rises and dips, flexes its back in a bound, and its tail lags the turns
        amp = np.clip(vs / vr, 0, 1)
        turn = np.zeros(n)
        turn[1:] = np.degrees(np.diff(H)) * sub * 24       # degrees a second
        lag = np.zeros(n)
        for i in range(1, n):
            lag[i] = lag[i - 1] + (turn[i] - lag[i - 1]) / (5 * sub)
        s.extra = []
        for i in range(n):
            e = {}
            p_ = phase[i]
            if kind[i] == 'bound':
                e['stretch'] = 2.4 * amp[i] * math.sin(2 * math.pi * (p_ - 0.10))
                e['slope'] = -4.0 * amp[i] * math.sin(2 * math.pi * (p_ - 0.05))
                e['crouch'] = 1.0 * amp[i] * math.cos(4 * math.pi * (p_ - 0.12))
            elif kind[i] == 'trot':
                e['crouch'] = 0.6 * min(1.0, 2 * amp[i]) * math.cos(4 * math.pi * (p_ - 0.25))
            e['tail_bend'] = float(np.clip(-lag[i] * 0.06 * tail, -20, 20))
            e['go'] = float(amp[i])
            s.extra.append(e)

    def at(s, f):
        """The paws and the body's stride at frame f (the nearest worked sample)."""
        i = min(max(int(round((f - s.f0) * s.sub)), 0), s.n - 1)
        o = {k: tuple(float(x) for x in s.feet[k][i]) for k in PAWS}
        o.update(s.extra[i])
        return o


def stepping(s, st):
    """A state with the paws and the stride of Steps.at(f) laid onto it."""
    s = dict(s)
    for k in ('fl', 'fr', 'hl', 'hr'):
        s[k] = st[k]
    for k in ('crouch', 'stretch', 'slope', 'tail_bend'):
        if st.get(k):
            s[k] = s.get(k, 0) + st[k]
    go = st.get('go', 0.0)
    if go > 0.05:  # going, it holds its tail out stiffer and higher
        a, fq, lf = s.get('tail', (14.0, 2.0, 0.0))
        s['tail'] = (a * (1 - 0.5 * go), fq, lf + 2.5 * go)
    return s
