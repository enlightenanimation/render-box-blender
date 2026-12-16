# ruff: noqa: F401, F821, E501  (read into film.py with exec, after cast.py)
# shots.py: who is in each shot, where they go, what the porter does, and each shot's camera
# (position, aim, lens, f-stop, focus point). The geography: the stairs and Mags's nest at the west end (x -14.2,
# -12.65), the bin at -9.3, the bench at -5.6 with Grey under it, the clock at -4.1, and the worn patch of the yellow
# strip at x 0, where the rear door stops. The edge is y 0, the wall y 4.5.

exec(open(P('porter.py')).read())

RB = {'pip': dict(breath=13.0, tail=(6.0, 1.4, 0.6), ear=0.3, sniff=0.4),
      'mags': dict(breath=9.0, tail=(10.0, 1.5, 0.4), ear=0.1, sniff=0.5),
      'grey': dict(breath=7.5, tail=(8.0, 1.0, 0.2), ear=0.15, sniff=0.3)}


def gz(x, y):
    """The ground under a paw: the yellow strip stands 6 mm proud of the platform."""
    return 0.0062 if 0.015 < y < 0.625 else 0.0


def s_tangents(fr, X):
    n = len(fr)
    M = np.zeros_like(X)
    for i in range(1, n - 1):
        if np.allclose(X[i, :2], X[i - 1, :2], atol=1e-4) or np.allclose(X[i, :2], X[i + 1, :2], atol=1e-4):
            M[i, :2] = 0.0
        else:
            M[i, :2] = (X[i + 1, :2] - X[i - 1, :2]) / (fr[i + 1] - fr[i - 1])
        if abs(X[i, 2] - X[i - 1, 2]) > 1e-3 and abs(X[i, 2] - X[i + 1, 2]) > 1e-3:
            M[i, 2] = (X[i + 1, 2] - X[i - 1, 2]) / (fr[i + 1] - fr[i - 1])
    return M


def s_herm(fr, X, M, f):
    if f <= fr[0]:
        return X[0]
    if f >= fr[-1]:
        return X[-1]
    i = int(np.searchsorted(fr, f)) - 1
    h = fr[i + 1] - fr[i]
    t = (f - fr[i]) / h
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    return h00 * X[i] + h10 * h * M[i] + h01 * X[i + 1] + h11 * h * M[i + 1]


def rpath(who, keys):
    """keys: (frame, x, y, heading, {pose}); the body glides between them (holds where two keys share a place) and each
    pose value eases from the key that sets it to the next that does."""
    fr = np.array([k[0] for k in keys], float)
    X = np.array([[k[1], k[2], k[3]] for k in keys], float)
    X[:, 2] = np.degrees(np.unwrap(np.radians(X[:, 2])))
    M = s_tangents(fr, X)
    props = {}
    for k in keys:
        for n_, v in (k[4] if len(k) > 4 else {}).items():
            props.setdefault(n_, []).append((k[0], v))
    scl = CSPEC[who]['scale']

    def st(f):
        x, y, h = s_herm(fr, X, M, f)
        d = dict(RB[who])
        for n_, pts in props.items():
            d[n_] = key(pts, f)
        hop = d.pop('hop', 0.0)
        d['t'] = f / 24.0
        d['p'] = (float(x), float(y), gz(x, y) + 0.002 * scl + hop)
        d['dir'] = float(h)
        return d
    st.keys = keys
    return st


def lagged(path, lag, dx=0.0, dy=0.0):
    """Another rat on the same line, lag frames behind."""
    def st(f):
        d = dict(path(f - lag))
        d['p'] = (d['p'][0] + dx, d['p'][1] + dy, d['p'][2])
        d['t'] = f / 24.0
        return d
    return st


# ------------------------------------------------------------------ the crust: the heel of a bun, cut, its crumb showing
def crust_me():
    cm = BUNM.copy()
    bm_ = bmesh.new()
    bm_.from_mesh(cm)
    zc = 0.55 * max(v.co.z for v in cm.vertices)
    bmesh.ops.bisect_plane(bm_, geom=bm_.verts[:] + bm_.edges[:] + bm_.faces[:], plane_co=(0, 0, zc), plane_no=(0, 0, 1), clear_inner=True)
    bmesh.ops.holes_fill(bm_, edges=[e for e in bm_.edges if e.is_boundary])
    bmesh.ops.translate(bm_, verts=bm_.verts, vec=(0, 0, -zc))
    bm_.to_mesh(cm)
    bm_.free()
    return cm


CRUST = None
CRUMB_M = simple('crumbm', (0.55, 0.36, 0.17), 0.7)


def crust_obj():
    global CRUST
    CRUST = put('crust', crust_me(), (0, 0, 0), scale=0.52)
    return CRUST


def crumbs(x, y, n=4, seed=1):
    cr = random.Random(seed)
    for k in range(n):
        put('crumb', rbox('crumb', (0.006, 0.005, 0.004), 0.002, 2, amps=(0.0008,), freqs=(300,), seed=k), (x + cr.uniform(-0.12, 0.12), y + cr.uniform(-0.1, 0.1), gz(x, y) + 0.002), (0, 0, cr.uniform(0, 6)), m=CRUMB_M)


def mouth(cast, f, st=None):
    """Where a rat's teeth are at frame f, and its heading."""
    st = st or cast.mst(f)
    nz = cast.rat.nose(st)
    s_ = CSPEC[cast.who]['scale']
    h = D(st['dir'])
    return (nz.x - math.cos(h) * 0.004 * s_, nz.y - math.sin(h) * 0.004 * s_, nz.z - 0.0055 * s_ - 0.006), st['dir']


def crust_keys(fn):
    """Key the crust from fn(f) -> (location, rotation in degrees) on every frame."""
    for f in range(F0 - 2, F1 + 3):
        loc, rot = fn(f)
        CRUST.location = loc
        CRUST.rotation_euler = tuple(D(a) for a in rot)
        CRUST.keyframe_insert('location', frame=f)
        CRUST.keyframe_insert('rotation_euler', frame=f)


def crust_in(cast):
    def fn(f):
        loc, h = mouth(cast, f)
        return loc, (6.0, 0.0, h + 90.0)
    return fn


def crust_ground(x, y, yaw):
    return lambda f: ((x, y, gz(x, y)), (0.0, 0.0, yaw))


def crust_seq(parts):
    """parts: [(f_from, fn), ...] the crust follows each fn from its frame on."""
    def fn(f):
        cur = parts[0][1]
        for f0, g in parts:
            if f >= f0:
                cur = g
        return cur(f)
    return fn


def crust_fly(f0, f1, p0, p1, h, spin, yaw0=0.0):
    """Knocked through the air from p0 at f0 to p1 at f1, a hop of h, turning spin degrees."""
    def fn(f):
        u = min(1.0, max(0.0, (f - f0) / (f1 - f0)))
        x, y = p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u
        z = p0[2] + (gz(p1[0], p1[1]) - p0[2]) * u + 4 * h * u * (1 - u)
        return (x, y, z), (spin * u * 0.4, spin * u * 0.7, yaw0 + spin * u)
    return fn


# ------------------------------------------------------------------ litter the broom sweeps along
def sweep_litter(path_fn, f0, f1, width=0.24, seed=3):
    """Every piece of litter the broom head passes over is shoved ahead and skitters on."""
    sr = random.Random(seed)
    for o in LITTER:
        x0, y0, z0 = o.location
        hit = None
        for f in range(f0, f1 + 1):
            hx, hy = path_fn(f)
            if abs(hx - x0) < 0.12 and abs(hy - y0) < width:
                hit = f
                break
        if hit is None:
            continue
        hx1, hy1 = path_fn(f1)
        far = sr.uniform(0.3, 1.1)
        ang = math.atan2(hy1 - path_fn(f0)[1], hx1 - path_fn(f0)[0]) + sr.uniform(-0.5, 0.5)
        r0 = tuple(o.rotation_euler)
        for f in (hit - 1, hit + 3, hit + 8, hit + 16, hit + 24):
            u = min(1.0, max(0.0, (f - hit) / 24.0)) ** 0.5
            o.location = (x0 + math.cos(ang) * far * u, y0 + math.sin(ang) * far * u, z0 + 0.06 * sr.random() * math.sin(math.pi * u))
            o.rotation_euler = (r0[0] + u * sr.uniform(-3, 3), r0[1] + u * sr.uniform(-3, 3), r0[2] + u * sr.uniform(-4, 4))
            o.keyframe_insert('location', frame=f)
            o.keyframe_insert('rotation_euler', frame=f)


# ------------------------------------------------------------------ the story, shot by shot
CASTS = {}
POR = None
HAIR = {'close': 110000, 'mid': 60000, 'far': 30000}


def cast(who, keys_or_fn, hairs='mid', ground=None, off=None):
    fn = keys_or_fn if callable(keys_or_fn) else rpath(who, keys_or_fn)
    c = Cast(who, HAIR[hairs], fn, ground=ground, off=off)
    c.key()
    CASTS[who] = c
    return c


def eye(who, f, up=0.008):
    """A point just behind a rat's nose, for focus."""
    c = CASTS[who]
    st = c.mst(f)
    nz = c.rat.nose(st)
    h = D(st['dir'])
    s_ = CSPEC[who]['scale']
    return (nz.x - math.cos(h) * 0.016 * s_, nz.y - math.sin(h) * 0.016 * s_, nz.z + up)


def body_at(who, f):
    return CASTS[who].mst(f)['p']


# fixed places
P_STAIR = (-13.45, 3.38)
P_GAP = (-9.70, 4.22)          # behind the bin, between it and the cardboard box
CR_FIND = (-9.70, 4.08)        # where Mags finds the crust
CR_LAND = (-7.62, 3.08)        # where the broom knocks it
P_GREY = (-0.25, 0.42)         # where Grey stops on the worn patch
CR_DROP = (-0.16, 0.32)
P_PIP0 = (1.35, 0.32)          # Pip's clean stretch of yellow
P_PIP1 = (0.22, 0.24)          # on the worn patch, at the door
P_MAGS = (-0.98, 0.82)

if SHOT == 3:      # Pip comes out at the foot of the stairs and looks both ways
    cast('pip', [(193, -14.15, 3.45, -10, dict(crouch=1.5, ear=0.5, sniff=0.6)),
                 (214, -13.85, 3.42, -8, {}),
                 (234, P_STAIR[0], P_STAIR[1], -12, dict(crouch=0.6, up=0.0, yaw=0.0, pitch=0.0)),
                 (244, P_STAIR[0], P_STAIR[1], -12, dict(up=0.0, yaw=0.0)),
                 (254, P_STAIR[0], P_STAIR[1], -12, dict(up=14.0, yaw=36.0, pitch=6.0)),
                 (266, P_STAIR[0], P_STAIR[1], -12, dict(up=14.0, yaw=34.0)),
                 (276, P_STAIR[0], P_STAIR[1], -12, dict(up=12.0, yaw=-42.0, pitch=4.0)),
                 (288, P_STAIR[0], P_STAIR[1], -12, dict(up=4.0, yaw=-30.0, crouch=1.0))], 'close')

if SHOT == 4:      # under the bench in the dark, Grey's head comes up: he has seen Pip
    G4 = (-5.95, 4.10)            # west of the bench's middle leg, so nothing stands between him and the lens
    cast('grey', [(289, G4[0], G4[1], 176, dict(crouch=3.5, pitch=-18.0, ear=0.0, sniff=0.0, breath=6.0)),
                  (318, G4[0], G4[1], 176, dict(crouch=3.5, pitch=-18.0, ear=0.0)),
                  (334, G4[0], G4[1], 176, dict(crouch=2.5, pitch=4.0, yaw=-6.0, ear=0.45, sniff=0.25)),
                  (360, G4[0], G4[1], 176, dict(pitch=2.0, yaw=-10.0))], 'close')
    # a faint light low by the lens: just enough to find his face and put a point in each eye
    area('eyelight', (-6.22, 3.95, 0.09), (-5.98, 4.10, 0.03), (0.04, 0.04), 0.2, (1.0, 0.93, 0.84))

if SHOT == 5:      # Mags squeezes out of the broken tile, nose up, following a scent
    NX = NEST[0]
    cast('mags', [(361, NX, 4.78, -90, dict(crouch=3.0, stretch=2.0, sniff=0.8, ear=0.4)),
                  (396, NX, 4.30, -90, dict(crouch=2.6, stretch=1.6)),
                  (406, NX + 0.02, 4.18, -82, dict(crouch=1.0, stretch=0.0, up=0.0, pitch=0.0)),
                  (420, NX + 0.02, 4.18, -64, dict(up=16.0, pitch=18.0, sniff=1.0, yaw=0.0)),
                  (436, NX + 0.02, 4.18, -44, dict(up=12.0, pitch=14.0, yaw=14.0, sniff=1.0)),
                  (456, NX + 0.36, 4.06, -18, dict(up=0.0, pitch=2.0, yaw=0.0, sniff=0.7))], 'close')

if SHOT == 6:      # behind the bin Mags finds the crust and takes it in her teeth
    m6 = cast('mags', [(457, -10.48, 4.36, 0, dict(sniff=0.9)),
                       (485, -9.88, 4.36, -8, {}),
                       (500, -9.72, 4.30, -58, dict(pitch=-10.0)),
                       (512, P_GAP[0], P_GAP[1], -86, dict(pitch=-22.0, crouch=2.0, stretch=1.5, sniff=1.0)),
                       (522, P_GAP[0], P_GAP[1], -86, dict(pitch=-28.0, crouch=2.2)),
                       (533, P_GAP[0], P_GAP[1], -86, dict(pitch=6.0, crouch=1.0, stretch=0.0, sniff=0.3)),
                       (552, P_GAP[0] + 0.02, P_GAP[1] + 0.02, -150, dict(pitch=2.0))], 'close')
    crust_obj()
    crust_keys(crust_seq([(0, crust_ground(CR_FIND[0], CR_FIND[1], 30.0)), (523, crust_in(m6))]))
    crumbs(CR_FIND[0], CR_FIND[1], 3, 6)

if SHOT == 7:      # rubber boots step into frame; a gloved hand sets the wet-floor sign down with a clack
    POR = Porter([(540, -13.2, 3.30, 0.0), (606, -10.75, 3.30, 0.0), (660, -10.75, 3.30, 0.0)])
    SIGN = q_sign((0, 0, 0))
    GLV = q_glove()
    SG_DOWN = (-10.22, 3.06, 0.0)
    for f in range(F0 - 2, F1 + 3):
        hx, hy, hz = q_hands(POR, f, side=1, fwd=0.18, z=0.80)
        u = sm(606, 622, f)
        sx, sy = mix(hx, SG_DOWN[0], u), mix(hy, SG_DOWN[1], u)
        sz = mix(hz - 0.66, 0.0, u) + (0.006 * math.sin((f - 622) * 2.2) * math.exp(-(f - 622) / 3.0) if f >= 622 else 0.0)
        SIGN.location = (sx, sy, sz)
        SIGN.rotation_euler = (D(1.8 * math.sin(f * 0.6) * (1 - u) + (1.2 * math.exp(-(f - 622) / 3.0) * math.sin((f - 622) * 2.6) if f >= 622 else 0.0)), 0, D(90 + 8 * (1 - u)))
        SIGN.keyframe_insert('location', frame=f)
        SIGN.keyframe_insert('rotation_euler', frame=f)
        lift = sm(628, 644, f)
        GLV.location = (sx + 0.01, sy, sz + 0.70 + lift * 0.5)
        GLV.rotation_euler = (D(-8 * lift), D(10), D(90))
        GLV.keyframe_insert('location', frame=f)
        GLV.keyframe_insert('rotation_euler', frame=f)

if SHOT == 8:      # the broom sweeps through at rat height; the crust is knocked from Mags's mouth into the open
    m8 = cast('mags', [(649, -9.68, 4.18, -100, dict(crouch=2.0, ear=0.5)),
                       (668, -9.68, 3.98, -95, dict(crouch=1.5)),
                       (684, -9.50, 3.56, -60, dict(crouch=0.5)),
                       (697, -9.32, 3.44, -22, {}),
                       (701, -9.20, 3.53, 28, dict(crouch=3.0, lean=26.0, ear=0.9)),
                       (712, -9.12, 3.57, 58, dict(crouch=2.6, lean=0.0)),
                       (744, -9.12, 3.57, 18, dict(crouch=1.6, pitch=4.0, ear=0.5))], 'mid')
    crust_obj()
    hit_at = mouth(m8, 698)[0]
    crust_keys(crust_seq([(0, crust_in(m8)),
                          (699, crust_fly(699, 714, hit_at, (CR_LAND[0] - 0.13, CR_LAND[1] + 0.04, 0.0), 0.26, 540.0, -84.0)),
                          (714, crust_fly(714, 722, (CR_LAND[0] - 0.13, CR_LAND[1] + 0.04, 0.0), (CR_LAND[0], CR_LAND[1], 0.0), 0.03, 120.0, 456.0)),
                          (722, crust_ground(CR_LAND[0], CR_LAND[1], 576.0 - 360.0))]))
    POR = Porter([(640, -11.0, 3.58, 0.0), (700, -10.35, 3.55, 0.0), (744, -10.1, 3.52, 0.0)], stride=0.5)
    BROOM = q_broom((0, 0, 0))
    strokes = [(649, (-10.62, 3.42)), (672, (-10.00, 3.40)), (684, (-10.20, 3.44)), (702, (-9.02, 3.38)), (716, (-9.85, 3.50)), (740, (-9.20, 3.46))]
    lifted = {(672, 684), (702, 716)}

    def bhead(f):
        for (fa, pa), (fb, pb) in zip(strokes, strokes[1:]):
            if fa <= f <= fb:
                u = sm(fa, fb, f) if (fa, fb) in lifted else ((f - fa) / (fb - fa)) ** 1.15
                return pa[0] + (pb[0] - pa[0]) * u, pa[1] + (pb[1] - pa[1]) * u, (0.045 * math.sin(math.pi * (f - fa) / (fb - fa)) if (fa, fb) in lifted else 0.0)
        return strokes[0][1] + (0.0,) if f < strokes[0][0] else strokes[-1][1] + (0.0,)
    for f in range(F0 - 2, F1 + 3):
        hx, hy, hz = bhead(f)
        q_aim_broom(BROOM, (hx, hy, hz), q_hands(POR, f, side=-1, fwd=0.42, z=1.02), f)
    sweep_litter(lambda f: bhead(f)[:2], 649, 744)

if SHOT == 9:      # Grey darts from under the bench and snatches it; Mags comes too late
    g9 = cast('grey', [(745, -5.95, 4.12, 207, dict(crouch=2.0)),
                       (758, -5.95, 4.12, 207, dict(crouch=2.6, ear=0.5)),
                       (784, -7.48, 3.15, 207, dict(crouch=0.5)),
                       (788, CR_LAND[0] + 0.1, CR_LAND[1] + 0.05, 207, dict(pitch=-24.0, crouch=2.0)),
                       (792, CR_LAND[0] + 0.1, CR_LAND[1] + 0.05, 200, dict(pitch=-20.0)),
                       (798, CR_LAND[0] + 0.12, CR_LAND[1] + 0.08, 150, dict(pitch=2.0, crouch=0.5)),
                       (806, -7.20, 3.00, 40, {}),
                       (816, -6.70, 2.96, 10, {}),
                       (826, -6.25, 2.98, 5, {})], 'mid')
    cast('mags', [(745, -9.12, 3.57, 18, dict(crouch=1.6, pitch=4.0)),
                  (770, -9.12, 3.57, -14, dict(crouch=1.0)),
                  (778, -9.05, 3.52, -16, {}),
                  (800, -7.92, 3.16, -14, dict(crouch=0.5)),
                  (808, -7.62, 3.06, -4, dict(ear=0.6)),
                  (816, -7.30, 3.00, 2, {}),
                  (826, -6.90, 2.98, 4, {})], 'mid')
    crust_obj()
    crust_keys(crust_seq([(0, crust_ground(CR_LAND[0], CR_LAND[1], 216.0)), (790, crust_in(g9))]))
    crumbs(CR_LAND[0], CR_LAND[1], 4, 9)

G10 = [(800, -7.20, 3.00, 40), (817, -6.25, 2.98, 5), (845, -5.00, 3.15, 25), (868, -4.05, 4.02, 45), (884, -3.45, 4.28, 5),
       (905, -2.55, 4.28, -20), (925, -2.00, 3.20, -68), (936, -1.85, 2.70, -72), (950, -1.55, 2.0, -66)]
if SHOT == 10:     # the chase, low and tracking: along the foot of the wall, past the column bases, Mags behind Grey
    g10 = cast('grey', [k + ({},) for k in G10], 'mid')
    cast('mags', lagged(rpath('mags', [(f + 15, x, y, h, {}) for f, x, y, h in G10]), 0, 0.0, -0.04), 'mid')
    crust_obj()
    crust_keys(crust_in(g10))

if SHOT == 11:     # Pip at the edge on a clean stretch of yellow, peering into the tunnel; light grows on the rails
    cast('pip', [(937, P_PIP0[0], P_PIP0[1], -16, dict(up=4.0, pitch=-6.0, ear=0.5, stretch=1.0)),
                 (965, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, -20, dict(up=8.0, pitch=2.0, stretch=2.0)),
                 (990, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, -10, dict(pitch=-10.0, yaw=-12.0)),
                 (1008, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, -6, dict(pitch=-4.0, yaw=0.0, ear=0.7))], 'mid')

if SHOT == 12:     # Grey stops on the worn patch, drops the crust and turns on Mags; Pip right beside them
    g12 = cast('grey', [(1000, -1.40, 1.55, -60, {}), (1009, -1.10, 1.20, -55, {}), (1030, P_GREY[0], P_GREY[1], -40, dict(crouch=0.5)),
                        (1036, P_GREY[0], P_GREY[1], -40, dict(pitch=-18.0, crouch=1.5)),
                        (1042, P_GREY[0], P_GREY[1], -30, dict(pitch=0.0)),
                        (1054, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 140, dict(up=10.0, crouch=2.0, ear=0.7, tail=(3.0, 0.8, 1.2))),
                        (1080, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 145, dict(up=8.0, crouch=2.2, ear=0.7))], 'mid')
    cast('mags', [(1009, -1.90, 2.30, -55, {}), (1030, -1.30, 1.40, -50, {}), (1046, P_MAGS[0], P_MAGS[1], -35, dict(crouch=1.0)),
                  (1060, P_MAGS[0], P_MAGS[1], -30, dict(crouch=2.4, ear=0.5, pitch=-4.0)),
                  (1080, P_MAGS[0], P_MAGS[1], -30, dict(crouch=2.0))], 'mid')
    cast('pip', [(1009, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, -6, dict(ear=0.6)),
                 (1032, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, -6, {}),
                 (1046, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, 150, dict(up=6.0, ear=0.8, crouch=1.5)),
                 (1080, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, 160, dict(up=4.0, crouch=1.5))], 'mid')
    crust_obj()
    crust_keys(crust_seq([(0, crust_in(g12)), (1038, crust_fly(1038, 1043, mouth(g12, 1038)[0], (CR_DROP[0], CR_DROP[1], 0.0), 0.0, 25.0, 50.0)),
                          (1043, crust_ground(CR_DROP[0], CR_DROP[1], 75.0))]))

if SHOT == 13:     # close on Grey: he looks at Pip, then jerks his head at the worn patch; Pip shuffles onto it
    cast('grey', [(1081, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 145, dict(up=6.0, crouch=1.8)),
                  (1096, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 12, dict(up=2.0, crouch=1.0, ear=0.3)),
                  (1110, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 10, dict(pitch=2.0, yaw=0.0)),
                  (1114, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 10, dict(pitch=-22.0, yaw=-30.0)),
                  (1118, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 10, dict(pitch=4.0, yaw=-8.0)),
                  (1122, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 10, dict(pitch=-16.0, yaw=-26.0)),
                  (1130, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 10, dict(pitch=0.0, yaw=0.0)),
                  (1152, P_GREY[0] + 0.02, P_GREY[1] + 0.02, 40, dict(pitch=0.0))], 'close')
    cast('pip', [(1081, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, 160, dict(up=4.0, crouch=1.5)),
                 (1120, P_PIP0[0] + 0.01, P_PIP0[1] - 0.01, 175, dict(up=0.0, crouch=1.0, ear=0.6)),
                 (1146, P_PIP1[0], P_PIP1[1], 182, dict(crouch=1.2)),
                 (1152, P_PIP1[0], P_PIP1[1], -100, dict(crouch=1.0))], 'mid')
    crust_obj()
    crust_keys(crust_ground(CR_DROP[0], CR_DROP[1], 75.0))
    crumbs(CR_DROP[0], CR_DROP[1], 3, 13)

if SHOT in (16, 23):   # the three rats on the patch: Pip at the door, Grey by the crust, Mags behind
    if SHOT == 16:     # the doors open on them; warm light falls across
        cast('pip', [(1345, P_PIP1[0], P_PIP1[1], -100, dict(crouch=1.0)), (1356, P_PIP1[0], P_PIP1[1], -100, dict(crouch=2.5, ear=0.8, up=0.0)),
                     (1380, P_PIP1[0], P_PIP1[1], -95, dict(crouch=1.0, up=10.0, ear=0.4, pitch=6.0)), (1416, P_PIP1[0], P_PIP1[1], -92, dict(up=8.0, pitch=4.0))], 'mid')
        cast('grey', [(1345, P_GREY[0], P_GREY[1], 30, {}), (1360, P_GREY[0], P_GREY[1], -60, dict(crouch=1.5)), (1416, P_GREY[0], P_GREY[1], -70, dict(crouch=1.0))], 'mid')
        cast('mags', [(1345, P_MAGS[0], P_MAGS[1], -30, dict(crouch=2.0)), (1370, P_MAGS[0], P_MAGS[1], -55, dict(crouch=1.6, up=6.0)), (1416, P_MAGS[0], P_MAGS[1], -60, {})], 'far')
    else:              # the tail lights go; Grey alone with the crust; Mags watches him
        cast('grey', [(1873, P_GREY[0], P_GREY[1], 160, dict(pitch=-6.0)), (1890, P_GREY[0], P_GREY[1], 200, dict(pitch=-20.0, yaw=0.0)),
                      (1906, P_GREY[0], P_GREY[1], 200, dict(pitch=0.0, yaw=28.0)), (1920, P_GREY[0], P_GREY[1], 196, dict(yaw=22.0))], 'mid')
        cast('mags', [(1873, P_MAGS[0], P_MAGS[1], -40, dict(crouch=1.5)), (1920, P_MAGS[0], P_MAGS[1], -46, dict(crouch=1.8, ear=0.3))], 'mid')
    crust_obj()
    crust_keys(crust_ground(CR_DROP[0], CR_DROP[1], 75.0))
    crumbs(CR_DROP[0], CR_DROP[1], 3, 13)

# the porter going aboard (17) and inside, by the door (18 to 22)
if 17 <= SHOT <= 21:
    crust_obj()
    crust_keys(crust_ground(CR_DROP[0], CR_DROP[1], 75.0))
    crumbs(CR_DROP[0], CR_DROP[1], 3, 13)
P_IN = (0.48, -0.92)           # where he stands inside, by the door, facing out
if SHOT == 17:     # the boots hurry past the rats and he steps aboard with broom and sign
    POR = Porter([(1395, -4.6, 1.32, -3.0), (1446, -0.30, 1.10, -30.0), (1462, 0.42, 0.36, -80.0), (1476, 0.44, -0.62, -90.0), (1490, P_IN[0], P_IN[1], 90.0), (1504, P_IN[0], P_IN[1], 90.0)], stride=0.82)
    BROOM = q_broom((0, 0, 0))
    SIGN = q_sign((0, 0, 0))
    for f in range(F0 - 2, F1 + 3):
        hx, hy, hz = q_hands(POR, f, side=-1, fwd=0.12, z=0.70)
        (x, y, h), d = POR.at(f)
        bx, by = hx + math.cos(D(h)) * 0.35, hy + math.sin(D(h)) * 0.35
        q_aim_broom(BROOM, (bx, by, 0.10 + 0.02 * math.sin(f * 0.9)), (hx, hy, hz + 0.4), f)
        sx, sy, sz = q_hands(POR, f, side=1, fwd=0.05, z=0.12)
        SIGN.location = (sx, sy, sz + 0.01 * math.sin(f * 0.8))
        SIGN.rotation_euler = (D(3 * math.sin(f * 0.8)), 0, D(h + 90))
        SIGN.keyframe_insert('location', frame=f)
        SIGN.keyframe_insert('rotation_euler', frame=f)
    cast('pip', [(1417, P_PIP1[0], P_PIP1[1], -92, dict(up=6.0)), (1448, P_PIP1[0], P_PIP1[1], -92, dict(up=0.0, crouch=3.5, ear=0.9)),
                 (1456, P_PIP1[0] - 0.08, P_PIP1[1] + 0.05, -120, dict(crouch=3.5, ear=0.9)), (1488, P_PIP1[0] - 0.08, P_PIP1[1] + 0.05, -95, dict(crouch=2.0, ear=0.6))], 'mid')
    cast('grey', [(1417, P_GREY[0], P_GREY[1], -70, dict(crouch=1.0)), (1440, P_GREY[0] - 0.05, P_GREY[1] + 0.08, 120, dict(crouch=2.5)), (1488, P_GREY[0] - 0.05, P_GREY[1] + 0.08, -40, dict(crouch=1.5))], 'far')
    cast('mags', [(1417, P_MAGS[0], P_MAGS[1], -60, {}), (1436, P_MAGS[0], P_MAGS[1], 80, dict(crouch=3.0, ear=0.8)), (1488, P_MAGS[0], P_MAGS[1], -30, dict(crouch=1.5))], 'far')

if 18 <= SHOT <= 22:
    POR = Porter([(F0 - 20, P_IN[0], P_IN[1], 90.0), (F1 + 20, P_IN[0], P_IN[1], 90.0)],
                 off=(lambda f: (anchor(f), 0.0, brake_shake(f))) if SHOT == 22 else None)

if SHOT == 18:     # from inside, low: Pip on the threshold, frozen, looking into the bright car
    cast('pip', [(1489, 0.05, 0.10, -90, dict(up=8.0, ear=0.6, crouch=1.0, pitch=4.0, sniff=0.2)),
                 (1530, 0.05, 0.10, -90, dict(up=10.0, ear=0.5, pitch=8.0, yaw=-6.0)),
                 (1560, 0.05, 0.10, -90, dict(up=8.0, pitch=2.0, yaw=4.0))], 'close')
    cast('grey', [(1489, P_GREY[0], P_GREY[1], -70, dict(crouch=1.5)), (1560, P_GREY[0], P_GREY[1], -75, dict(crouch=1.5))], 'far')
    cast('mags', [(1489, P_MAGS[0], P_MAGS[1], -60, {}), (1560, P_MAGS[0], P_MAGS[1], -60, {})], 'far')

if SHOT in (19, 20):
    cast('grey', [(F0, P_GREY[0], P_GREY[1], -75, dict(crouch=1.5)), (F1, P_GREY[0], P_GREY[1], -80, dict(crouch=1.2))], 'far')

if SHOT == 19:     # the two-note chime; the doors begin to close; Pip still frozen
    cast('pip', [(1561, 0.05, 0.10, -90, dict(up=8.0, pitch=2.0)), (1576, 0.05, 0.10, -90, dict(up=4.0, ear=0.9, crouch=2.0)),
                 (1610, 0.05, 0.12, -88, dict(up=0.0, crouch=3.0, ear=0.8)), (1632, 0.05, 0.12, -88, dict(crouch=3.2))], 'close')

if SHOT in (20, 21):   # the broom handle, held from inside, between the doors
    BROOM = q_broom((0, 0, 0))
    GLV = q_glove()
    for f in range(F0 - 2, F1 + 3):
        push = sm(1636, 1648, f) * (1 - sm(1704, 1716, f))
        hy = mix(-1.40, -1.22, push)
        q_aim_broom(BROOM, (0.0, hy, 0.86), (0.0, hy + 1.0, 0.90), f, roll=0.0)
        GLV.location = (0.03, hy + 0.62, 0.95)
        GLV.rotation_euler = (D(70), 0, D(-90))
        GLV.keyframe_insert('location', frame=f)
        GLV.keyframe_insert('rotation_euler', frame=f)

if SHOT == 20:
    cast('pip', [(1633, 0.05, 0.12, -88, dict(crouch=3.0)), (1652, 0.05, 0.12, -88, dict(crouch=4.0, ear=1.0)), (1672, 0.05, 0.12, -90, dict(crouch=1.0, up=6.0, ear=0.3)), (1704, 0.05, 0.12, -90, dict(crouch=2.0, stretch=1.5))], 'mid')

if SHOT == 21:     # Pip runs and leaps through, and the doors close behind him
    LEAP0, LEAP1 = 1722, 1731
    keys21 = [(1705, 0.05, 0.12, -90, dict(crouch=2.0)), (1712, 0.05, 0.14, -90, dict(crouch=3.0, stretch=2.0)),
              (1722, 0.03, 0.02, -90, dict(crouch=0.0, stretch=2.5)), (1731, 0.02, -0.46, -91, dict(stretch=1.0)),
              (1744, 0.06, -0.72, -96, dict(crouch=1.0, stretch=0.0)), (1776, 0.10, -0.76, 70, dict(up=4.0, ear=0.5))]
    p21 = rpath('pip', keys21)

    def pip21(f):
        d = p21(f)
        if LEAP0 <= f <= LEAP1:
            u = (f - LEAP0) / (LEAP1 - LEAP0)
            d['p'] = (d['p'][0], d['p'][1], d['p'][2] + 0.09 * 4 * u * (1 - u))
            d['up'] = 14.0 * (1 - u) - 10.0 * u
        return d
    cast('pip', pip21, 'close', ground=lambda f: (p21(f)['p'][0], p21(f)['p'][1], p21(f)['dir'], not (LEAP0 <= f <= LEAP1)))
    cast('grey', [(1705, P_GREY[0], P_GREY[1], -70, dict(crouch=1.5)), (1776, P_GREY[0], P_GREY[1], -80, dict(crouch=1.0, up=4.0))], 'far')
    cast('mags', [(1705, P_MAGS[0], P_MAGS[1], -60, {}), (1776, P_MAGS[0], P_MAGS[1], -60, dict(up=6.0))], 'far')

if SHOT == 22:     # inside: Pip on the speckled floor by the porter's boots, the station sliding away
    RIDE = lambda f: (anchor(f), 0.0, brake_shake(f))
    cast('pip', [(1777, 0.10, -0.76, 70, dict(up=4.0, ear=0.5)), (1800, 0.10, -0.76, 75, dict(crouch=2.4, ear=0.6)),
                 (1830, 0.12, -0.78, 40, dict(crouch=1.6, up=6.0, pitch=14.0, yaw=10.0)), (1872, 0.12, -0.78, 30, dict(up=10.0, pitch=22.0, yaw=8.0))], 'close', off=RIDE)

if SHOT == 24:     # Grey pushes the crust to the broken tile; squeaks answer; he goes back towards his bench
    NX = NEST[0]
    g24 = cast('grey', [(1921, NX + 0.42, 4.02, 128, dict(pitch=-20.0, crouch=2.0, stretch=1.0)),
                        (1958, NX + 0.08, 4.30, 102, dict(pitch=-20.0, crouch=2.0)),
                        (1966, NX + 0.08, 4.30, 100, dict(pitch=0.0, crouch=1.0, stretch=0.0, ear=0.6)),
                        (1984, NX + 0.08, 4.30, 96, dict(up=6.0, ear=0.7)),
                        (1994, NX + 0.12, 4.22, -20, dict(up=0.0)),
                        (2016, NX + 0.95, 4.05, -6, {})], 'mid')
    cast('mags', [(1921, NX + 1.6, 3.92, 168, {}), (1960, NX + 0.75, 4.12, 160, dict(crouch=1.0)), (1990, NX + 0.70, 4.12, 150, dict(up=6.0)),
                  (2004, NX + 0.10, 4.34, 95, {}), (2016, NX + 0.02, 4.62, 90, dict(crouch=2.6, stretch=1.6))], 'mid')
    crust_obj()

    def push24(f):
        if f < 1962:
            loc, h = mouth(g24, f)
            hh = D(h)
            return (loc[0] + math.cos(hh) * 0.05, loc[1] + math.sin(hh) * 0.05, gz(loc[0], loc[1])), (0.0, 0.0, h + 60.0)
        tug = sum(sm(a, a + 3, f) for a in (1968, 1974, 1979))
        return (NX + 0.02, 4.44 + tug * 0.06, 0.0), (0.0, 0.0, 165.0)
    crust_keys(push24)


# ------------------------------------------------------------------ cameras
def cam_shot1(f):
    """The platform wide at platform level, a slow creep forward: TOLLIVER ST at 1:09, empty; the tube flickers; the drip."""
    u = (f - A) / max(1, B - A)
    p = (mix(-11.15, -10.70, u), 1.12, mix(0.50, 0.53, u))
    return p, (6.0, 2.35, 0.97), 24, 5.6, (p[0] + 3.4, 1.4, 0.6)


def cam_shot2(f):
    """The station clock in front of the band, from below; the minute hand clicks to 1:10 at frame 150."""
    u = (f - A) / max(1, B - A)
    p = (mix(-4.72, -4.62, u), mix(3.02, 3.10, u), mix(1.93, 1.96, u))
    return p, (CLK[0] + 0.02, CLK[1], CLK[2] - 0.02), 58, 2.8, (CLK[0], CLK[1] - 0.04, CLK[2])


def cam_shot3(f):
    """Rat height in front of the stairs: Pip comes out of the dark at their foot and looks both ways."""
    u = (f - A) / max(1, B - A)
    return (mix(-12.55, -12.65, u), 3.02, 0.055), (-13.75, 3.42, 0.07), 45, 2.8, eye('pip', f)


def cam_shot4(f):
    """Under the bench, in the dark, low and close on Grey's face (the middle leg dark behind him)."""
    return (-6.31, 4.00, 0.032), (-5.98, 4.10, 0.028), 50, 2.4, eye('grey', f)


def cam_shot5(f):
    """At the foot of the wall: the broken tile, and Mags squeezing out of it."""
    return (NEST[0] + 0.52, 3.86, 0.05), (NEST[0] - 0.02, 4.42, 0.05), 40, 3.2, eye('mags', f)


def cam_shot6(f):
    """From the east along the wall, past the bin's back: Mags comes round the box to the crust behind the bin."""
    return (-9.10, 4.02, 0.07), (-9.72, 4.20, 0.04), 40, 2.8, eye('mags', f)


def cam_shot7(f):
    """Low past the bin's edge: the boots come down the platform and the sign comes down."""
    return (-9.30, 3.45, 0.06), (-10.9, 3.2, 0.22), 30, 4.0, (-10.3, 3.2, 0.15)


def cam_shot8(f):
    """Rat height out in the platform, looking back at the bin: the broom comes through at us."""
    return (-8.30, 2.98, 0.055), (-9.60, 3.50, 0.07), 28, 4.0, (-9.25, 3.45, 0.05)


def cam_shot9(f):
    """Low by the crust, looking up the platform to the bench: Grey comes out of the dark at it."""
    return (-8.30, 2.80, 0.05), (-6.3, 3.75, 0.06), 35, 3.2, (CR_LAND[0], CR_LAND[1], 0.04)


def cam_shot10(f):
    """Tracking alongside, low: Grey with the crust, Mags at his tail."""
    xs, ys = [], []
    for k in range(-8, 9):
        p = body_at('grey', f + k)
        xs.append(p[0])
        ys.append(p[1])
    gx, gy = sum(xs) / len(xs), sum(ys) / len(ys)
    return (gx + 0.15, gy - 0.95, 0.09), (gx - 0.25, gy, 0.05), 35, 2.8, body_at('grey', f)


def cam_shot11(f):
    """Behind Pip on the strip, looking up the line into the tunnel, where a light is growing."""
    return (P_PIP0[0] - 0.62, 0.50, 0.06), (8.0, -0.85, 0.05), 35, 2.8, eye('pip', f)


def cam_shot12(f):
    """Along the edge from the east: Pip near, Grey on the worn patch with the crust, Mags coming."""
    return (2.10, 0.62, 0.05), (-0.30, 0.35, 0.06), 30, 4.0, body_at('grey', f)


def cam_shot13(f):
    """On Grey from the wall side; Pip comes in from the left, across in front of him, to the worn patch."""
    u = sm(1128, 1146, f)
    return (0.05, 1.05, 0.06), (mix(-0.06, 0.04, u), mix(0.36, 0.33, u), 0.04), 30, 4.5, eye('grey', f)


def cam_shot14(f):
    """Low beside the rails by a column between the tracks, looking up the line: headlights out of the tunnel."""
    return (7.6, -3.28, -0.86), (42.0, -1.75, -0.35), 32, 4.0, (30.0, -1.6, -0.4)


def cam_shot15(f):
    """Rat height on the edge west of the patch: the stainless cars slide past, slowing, the tile in the steel."""
    u = (f - A) / max(1, B - A)
    return (mix(-3.40, -3.50, u), 0.34, 0.055), (-9.0, -0.25, 0.42), 28, 4.0, (-5.0, -0.1, 0.4)


def cam_shot16(f):
    """From inside the car, low: the doors open on the three rats and the warm light falls across them."""
    return (-0.05, -1.32, 0.11), (-0.25, 0.5, 0.06), 28, 4.0, body_at('pip', f)


def cam_shot17(f):
    """Beside Pip on the patch: the boots hurry past and step aboard."""
    return (0.85, 0.42, 0.05), (-1.0, 0.45, 0.18), 24, 4.0, (0.0, 0.5, 0.15)


def cam_shot18(f):
    """Inside, low, at the open door: Pip on the threshold, the platform and TOLLIVER ST behind."""
    return (0.10, -1.55, 0.12), (0.0, 1.2, 0.46), 35, 2.8, eye('pip', f)


def cam_shot19(f):
    """On the platform low behind Pip: the chime, and the doors start to close in front of him."""
    return (0.12, 0.85, 0.065), (0.0, -0.8, 0.40), 28, 4.0, body_at('pip', f)


def cam_shot20(f):
    """Rat height at the door: the broom handle comes through, the doors bite on it and spring back."""
    return (0.42, 0.30, 0.06), (0.0, -0.08, 0.70), 24, 4.0, (0.0, -0.08, 0.85)


def cam_shot21(f):
    """Inside, low: Pip leaps through at us, and the doors close behind him on the platform."""
    return (0.08, -1.62, 0.09), (0.0, 0.3, 0.12), 32, 3.2, body_at('pip', f)


def cam_shot22(f):
    """Inside, low by the porter's boots: Pip on the speckled floor; the station slides away in the door windows."""
    o = anchor(f)
    pp = body_at('pip', f)
    return (-0.62 + o, -1.28, 0.10 + brake_shake(f)), (0.25 + o, -0.10, 0.62 + brake_shake(f)), 20, 4.0, pp


def cam_shot23(f):
    """Low on the platform, looking west along the edge: Grey with the crust, Mags beyond, the tail lights going."""
    return (0.95, 0.30, 0.055), (-14.0, -1.4, 0.10), 35, 4.0, body_at('grey', f)


def cam_shot24(f):
    """By the nest, a slow pull back: the crust goes in, Mags follows it, Grey goes home; the tube steadies."""
    u = sm(A, B, f)
    return (mix(NEST[0] + 0.85, NEST[0] + 1.6, u), mix(3.55, 3.05, u), mix(0.09, 0.32, u)), (NEST[0] + 0.15, 4.30, mix(0.05, 0.12, u)), 35, 4.0, (NEST[0] + 0.2, 4.3, 0.05)


def cam_default(f):
    return (-11.8, 0.95, 1.58), (4.0, 2.55, 1.40), 24, 5.6, (0.0, 3.4, 1.6)


CAMS = {k: globals()['cam_shot%d' % k] for k in range(1, 25)}


def cam_for(f):
    return CAMS.get(SHOT, cam_default)(f)


def on_frame(f):
    for c in CASTS.values():
        c.pose(f)
    if POR is not None:
        POR.pose(f)


if CASTS or POR is not None:
    on_frame(F0)
print('NOTE shot', SHOT, 'cast', sorted(CASTS), 'porter', POR is not None, flush=True)

# ------------------------------------------------------------------ the train's wind: papers on the bed and the edge lift and fly west
if SHOT in (14, 15):
    wr = random.Random(77)
    wind = []
    for k in range(26):
        if SHOT == 14:
            x0, y0, z0 = wr.uniform(9.0, 16.0), wr.uniform(-2.9, -0.6), BED_Z + 0.004
        else:
            x0, y0, z0 = wr.uniform(-9.0, -4.0), wr.uniform(0.05, 0.9), 0.003
        o = put('windpaper', dflat if wr.random() < 0.6 else dball[k % 4], (x0, y0, z0), (0, 0, wr.uniform(0, 6)), m=wr.choice(DM_PAP), scale=wr.uniform(0.6, 1.1))
        wind.append((o, x0, y0, z0, wr.uniform(0.6, 1.4), wr.uniform(0, 6)))
    for f in range(F0 - 2, F1 + 3):
        fr = anchor(f) - 45.75                       # the train's front
        for o, x0, y0, z0, k_, ph in wind:
            near = math.exp(-max(0.0, fr - x0) / 9.0) if fr > x0 - 30 else 0.0
            dx = -k_ * 2.2 * max(0.0, near - 0.25) ** 1.5 * max(0, (f - A)) / 24.0
            dz = 0.25 * k_ * max(0.0, near - 0.35) * (1 + math.sin(f * 0.4 + ph))
            o.location = (x0 + dx * 3.0, y0 + 0.15 * math.sin(ph + f * 0.2) * near, z0 + dz)
            o.rotation_euler = (near * math.sin(f * 0.5 + ph) * 2.0, near * math.cos(f * 0.37 + ph) * 2.0, ph + near * f * 0.1)
            o.keyframe_insert('location', frame=f)
            o.keyframe_insert('rotation_euler', frame=f)
