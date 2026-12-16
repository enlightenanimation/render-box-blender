# ruff: noqa: F821  (shots.py is read into film.py with exec; every name not here is film.py's or lib.py's)
# The nine shots of "Storm Front": the cameras, the grass and the rain round each one, the sky with the front coming
# over it, the lightning, and what moves on every frame.


def cam_for(f):
    s = SHOT
    if s == 1:  # the farm at evening from the north-east, low in the grass; the storm a dark wall low behind the barn
        u = (f - 1) / 71
        return (mix(25.0, 23.4, u), mix(29.0, 27.0, u), mix(1.1, 1.3, u)), (0.0, 0.0, mix(5.4, 6.0, u)), 35, 5.6, (0, 0, 4)
    if s == 2:  # the cock in profile, pointing east as it has for years; the rusted collar on the spindle
        u = (f - 73) / 65
        return (mix(-2.6, -1.9, u), mix(-5.9, -6.1, u), ZP - 0.35), (0.0, 0.0, ZP + 0.25), 85, 4.0, (0, 0, ZP + 0.2)
    if s == 3:  # the windsock lifts and swings as the wind veers; the front climbs the sky behind it
        u = (f - 139) / 71
        return (mix(-9.4, -9.9, u), mix(12.6, 12.0, u), mix(1.35, 1.5, u)), (WS.x, WS.y, 3.6), 28, 5.6, (WS.x, WS.y, 5.8)
    if s == 4:  # the gust front runs across the field towards the barn
        u = (f - 211) / 71
        return (mix(16.0, 15.0, u), mix(-20.0, -19.0, u), mix(1.8, 1.9, u)), (-1.0, 0.0, 5.0), 32, 8.0, (0, 0, 4)
    if s == 5:  # close: the cock strains against the rust
        u = sm(283, 342, f)
        return (mix(1.6, 1.3, u), mix(-4.3, -3.65, u), ZP + mix(0.45, 0.4, u)), (0.0, 0.0, ZP + 0.2), 70, 4.0, (0, 0, ZP + 0.2)
    if s == 6:  # the barn from the south-east, the windsock far off beyond it, as the rain comes
        u = (f - 343) / 71
        return (mix(18.0, 17.2, u), mix(-22.0, -21.2, u), mix(3.0, 3.1, u)), (-4.0, 0.0, 6.5), 35, 8.0, (0, 0, 6)
    if s == 7:  # from the north-west, low: the barn black against the storm, lightning beyond it
        u = (f - 415) / 71
        return (mix(-14.0, -13.4, u), mix(16.0, 15.3, u), mix(1.5, 1.55, u)), (0.0, 0.0, 7.5), 45, 6.0, (0, 0, 6)
    if s == 8:  # down in the wet grass by the barn door, the barrels, the ladder, the cock high above
        u = (f - 487) / 65
        return (mix(9.0, 8.3, u), mix(-12.0, -11.3, u), mix(0.8, 0.85, u)), (0.0, -3.0, 4.6), 30, 5.6, (1.5, -7.5, 2)
    u = sm(564, 620, f)  # the last strike lights the cock up close; then back: the cock and the far windsock agree, or not
    return ((mix(0.88, -5.0, u), mix(-3.28, -24.0, u), mix(ZP - 0.3, 3.2, u)), (mix(0.0, -2.8, u), 0.0, mix(ZP + 0.15, 4.9, u)),
            mix(40, 28, u), mix(4.0, 6.0, u), mix(Vector((0, 0, ZP)), Vector((-3, 0, 5)), u))


CAM = camera(cam_for)
CAM.data.clip_end = 6000
for o in LETTERS:   # cut-out letters read right way round from where this shot looks at them
    c_ = Vector(cam_for((A + B) // 2)[0])
    o.rotation_euler = (D(90), 0, math.atan2(c_.y - o.location.y, c_.x - o.location.x) - math.pi / 2 + math.pi)


WIDE = B if SHOT == 9 else A         # the frame whose camera sees the most ground


def wedge(n, d0, d1, seed, extra=12.0):
    """n points on the ground in front of this shot's camera, crowding near it as far points crowd on the screen."""
    rg = np.random.default_rng(seed)
    p0, t0, lens = cam_for(WIDE)[:3]
    lens = min(lens, cam_for(B)[2])
    b0 = math.atan2(t0[0] - p0[0], t0[1] - p0[1])
    h = math.atan(18.0 / lens) + math.radians(extra)
    ang = b0 + rg.uniform(-h, h, n)
    d = d0 * (d1 / d0) ** rg.random(n)
    return np.stack([p0[0] + d * np.sin(ang), p0[1] + d * np.cos(ang)], 1), d, rg


# ------------------------------------------------------------------ the grass: blades that lean with the wind they feel
GRASS = {1: (160000, 0.3, 60), 2: (120000, 10, 90), 3: (160000, 0.3, 50), 4: (160000, 0.5, 60), 5: (120000, 10, 90),
         6: (170000, 0.8, 80), 7: (150000, 0.4, 60), 8: (160000, 0.3, 45), 9: (150000, 6, 90)}[SHOT]
XY, GD, RG = wedge(GRASS[0], GRASS[1], GRASS[2], 300 + SHOT)
keep = ~((np.abs(XY[:, 0]) < BW + 0.2) & (np.abs(XY[:, 1]) < BL + 0.2))
XY, GD = XY[keep], GD[keep]
NG = len(XY)
GH = RG.uniform(0.35, 0.8, NG) * (0.8 + 0.4 * RG.random(NG))
STIFF = RG.uniform(0.7, 1.3, NG)
FQ = RG.uniform(1.2, 2.6, NG)
PH = RG.uniform(0, math.tau, NG)
SPREAD = RG.normal(0, 12, NG)
LAGS = lag(XY)
pal = np.array([(0.16, 0.24, 0.06), (0.3, 0.32, 0.09), (0.5, 0.42, 0.2)])
COLS = pal[RG.choice(3, NG, p=[0.45, 0.35, 0.2])] * RG.uniform(0.8, 1.15, (NG, 1))
GRAD = np.array([0.0045, 0.004, 0.0032, 0.002, 0.0006]) * (1 + GD / 25.0)[:, None]


def grass_pts(f):
    fl = f - LAGS
    v = np.interp(fl, FRS, WR[:, 0])
    to = np.radians(np.interp(fl, FRS, FROM) + 180.0 + SPREAD)
    dx, dy = np.sin(to), np.cos(to)
    t = f / 24.0
    # cat's paws: bands of harder wind that run downwind across the field at the wind's own speed
    along = XY @ U_FRONT
    paw = np.maximum(0.0, np.sin(math.tau * (along / 7.0 - (v * t) / 7.0))) ** 2 * (v / 10.0)
    th = (np.clip(0.03 * v ** 1.35, 0, 1.15) + 0.28 * paw + (0.04 + 0.018 * v) * np.sin(math.tau * FQ * t + PH)) * STIFF
    th = np.clip(th, -0.3, 1.35)
    pts = np.empty((NG, 5, 3))
    pts[:, 0, 0], pts[:, 0, 1], pts[:, 0, 2] = XY[:, 0], XY[:, 1], 0.0
    L = GH / 4.0
    for k in range(4):
        ph_ = th * ((k + 0.5) / 4.0) ** 1.6
        sp = np.sin(ph_) * L
        pts[:, k + 1, 0] = pts[:, k, 0] + sp * dx
        pts[:, k + 1, 1] = pts[:, k, 1] + sp * dy
        pts[:, k + 1, 2] = pts[:, k, 2] + np.cos(ph_) * L
    return pts


GRASSO = curves_obj('grass', grass_pts(F0), 5, GRAD, M_GRASS, col=COLS)


def grass_set(f):
    GRASSO.data.position_data.foreach_set('vector', grass_pts(f).astype(np.float32).ravel())
    GRASSO.data.update_tag()


# ------------------------------------------------------------------ the rain: streaks in a wedge before the camera
RXY, RD, RR = wedge(20000, 1.0, 32, 500 + SHOT, 16)
NR = len(RXY)
ZT = max(cam_for(A)[0][2], cam_for(B)[0][2]) + 7.0
RTOP = ZT + RR.uniform(0, 0.6, NR)
RBOT = roof_z(RXY[:, 0], RXY[:, 1])
RPH = RR.random(NR)
RSP = RR.uniform(7.0, 9.0, NR)
RORD = RR.random(NR)            # which drops fall first as the rain thickens
RLEN = 0.2
me = bpy.data.meshes.new('rain')
me.from_pydata([(0, 0, -50)] * (4 * NR), [], [(4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3) for i in range(NR)])
me.materials.append(M_RAIN)
RAIN = put('rain', me)


def rain_set(f):
    r = rain(f)
    v = float(speed(f))
    to = math.radians(float(wfrom(f)) + 180.0)
    dx, dy = math.sin(to), math.cos(to)
    k = 0.6 * v / 8.0                                 # metres the wind carries a drop for each metre it falls
    S = np.array([-k * dx, -k * dy, 1.0])
    S /= np.linalg.norm(S)
    H = np.maximum(RTOP - RBOT, 0.05)
    d = np.mod(f / 24.0 * RSP + RPH * 9.0, H)
    pb = np.stack([RXY[:, 0] + k * dx * d, RXY[:, 1] + k * dy * d, RTOP - d], 1)
    pt = pb + S * RLEN
    cam = np.array(CAM.matrix_world.translation)
    vv = pb - cam
    sd = np.cross(S, vv)
    sd /= np.maximum(np.linalg.norm(sd, axis=1), 1e-9)[:, None]
    w = (0.0018 + 0.0008 * np.linalg.norm(vv, axis=1) / 10)[:, None] * sd
    q = np.stack([pb - w, pb + w, pt + w, pt - w], 1)
    q[RORD >= r] = (0.0, 0.0, -50.0)
    RAIN.data.vertices.foreach_set('co', q.astype(np.float32).ravel())
    RAIN.data.update()


# ------------------------------------------------------------------ the sky: the evening, and the front coming over it
w_ = bpy.data.worlds.new('sky')
sc.world = w_
w_.use_nodes = True
wg = Gr(w_.node_tree)
gen = wg.n('ShaderNodeTexCoord').outputs['Generated']
e1 = wg.n('ShaderNodeTexEnvironment', {'image': img('evening_field')},
          Vector=wg.n('ShaderNodeMapping', Vector=gen, Rotation=(0, 0, D(LK['sky_turn']))).outputs[0]).outputs[0]
e2 = wg.n('ShaderNodeTexEnvironment', {'image': img('farmland_overcast')},
          Vector=wg.n('ShaderNodeMapping', Vector=gen, Rotation=(0, 0, D(LK['sky_turn2']))).outputs[0]).outputs[0]
fv = bear(PR['wind']['after_from'])
dt = wg.n('ShaderNodeVectorMath', {'operation': 'DOT_PRODUCT'}, _0=gen, _1=(fv.x, fv.y, 0.0)).outputs['Value']
zz = wg.n('ShaderNodeSeparateXYZ', Vector=gen).outputs[2]
dt = wg.math('ADD', dt, wg.math('SUBTRACT', 0.25, wg.math('MULTIPLY', zz, 1.5)))   # a wall on the horizon that climbs the sky
EDGE = wg.n('ShaderNodeValue')
EDGE.label = 'edge'
dt = wg.math('ADD', dt, wg.math('MULTIPLY', wg.math('SUBTRACT', wg.noise(gen, 3.0, 5.0, 0.6), 0.5), 0.7))   # a ragged, billowing edge
mask = wg.sstep(dt, wg.math('SUBTRACT', EDGE.outputs[0], 0.2), wg.math('ADD', EDGE.outputs[0], 0.2))
DARK = wg.n('ShaderNodeValue')
DARK.label = 'dark'
sun = wg.mixc(1.0, e1, (LK['sun'],) * 3 + (1,), 'MULTIPLY')
storm = wg.mixc(1.0, e2, (0.56 * LK['storm'], 0.6 * LK['storm'], 0.68 * LK['storm'], 1), 'MULTIPLY')
storm = wg.mixc(1.0, storm, wg.n('ShaderNodeCombineColor', Red=DARK.outputs[0], Green=DARK.outputs[0], Blue=DARK.outputs[0]).outputs[0], 'MULTIPLY')
col = wg.mixc(mask, sun, storm)
FLASH = wg.n('ShaderNodeValue')
FLASH.label = 'flash'
fl_ = wg.mixc(1.0, e2, wg.n('ShaderNodeCombineColor', Red=FLASH.outputs[0], Green=FLASH.outputs[0], Blue=FLASH.outputs[0]).outputs[0], 'MULTIPLY')
col = wg.mixc(1.0, col, wg.mixc(1.0, fl_, (2.6, 2.75, 3.2, 1), 'MULTIPLY'), 'ADD')
wg.n('ShaderNodeOutputWorld', Surface=wg.n('ShaderNodeBackground', Color=col, Strength=1.0).outputs[0])
EDGE_KEYS = [(1, 1.12), (140, 0.8), (230, 0.0), (268, -0.5), (300, -1.2), (340, -2.0), (380, -2.6)]


# ------------------------------------------------------------------ the lightning: a bolt, the sky lit, a hard light
def flash(f):
    out = []
    for fl, km, _, b in BK['thunder']:
        a = {0: 1.0, 1: 0.3, 2: 0.85, 3: 0.2, 5: 0.08}.get(int(round(f - fl)), 0.0)
        out.append(a / (0.5 + km))
    return out


BOLTS = []
for i, (fl, km, _, b) in enumerate(BK['thunder']):
    rg = random.Random(70 + i)
    dist = km * 1000.0
    g0 = bear(b) * dist
    top = bear(b + rg.uniform(-4, 4)) * dist + Vector((0, 0, 1500))
    pts = [top, Vector((g0.x, g0.y, 0.0))]
    amp = 0.12 * 1500
    for lev in range(7):     # midpoint displacement: the jagged path
        nxt = [pts[0]]
        for a_, b_ in zip(pts, pts[1:]):
            m_ = (a_ + b_) / 2 + Vector((rg.uniform(-1, 1), rg.uniform(-1, 1), rg.uniform(-0.3, 0.3))) * amp
            nxt += [m_, b_]
        pts = nxt
        amp *= 0.55
    bo = rod('bolt', pts, max(0.25, dist * 0.0012), M_BOLT, 6)
    bo.visible_shadow = False
    lt = bpy.data.lights.new('flash', 'SUN')
    lt.color = (0.82, 0.86, 1.0)
    lt.angle = D(4)
    lo = bpy.data.objects.new('flash', lt)
    sc.collection.objects.link(lo)
    lo.rotation_euler = (-(bear(b) + Vector((0, 0, 0.4)))).to_track_quat('-Z', 'Y').to_euler()
    BOLTS.append((fl, bo, lt))


# ------------------------------------------------------------------ what moves, keyed on every frame of the shot
def jitter(f):
    """A stuck vane shudders as the wind leans on it; a free one only swings."""
    if abs(float(np.interp(f, FRS, WR[:, 4]))) > 1e-6:
        return 0.0, 0.0
    a = 1.6 * min(1.0, abs(torque(f)) / 3.0) ** 2
    return a * (math.sin(f * 2.9) + 0.6 * math.sin(f * 5.7 + 1.3)) / 1.6, a * 0.25 * math.sin(f * 4.3 + 0.5)


VANE.rotation_mode = 'XYZ'
for f in range(F0 - 2, F1 + 3):
    jy, jt = jitter(f)
    VANE.rotation_euler = (D(jt), 0, -D(heading(f) + jy))
    VANE.keyframe_insert('rotation_euler', frame=f)
    # the windsock: its tail downwind, drooping in a breeze and straight out in a gale, flapping as it goes
    fw = f - float(lag(np.array(WS[:2])))
    v = float(speed(fw))
    t = f / 24.0
    fy = (1.5 + 0.35 * v) * math.sin(math.tau * 1.9 * t + 0.4) + 0.6 * v * 0.1 * math.sin(math.tau * 4.7 * t)
    fp = (1.0 + 0.2 * v) * math.sin(math.tau * 2.3 * t + 1.1)
    SOCK.rotation_euler = (-D(85.0 * math.exp(-v / 4.0) + fp), 0, -D(float(wfrom(fw)) + 180.0 + fy))
    SOCK.keyframe_insert('rotation_euler', frame=f)
    for piv, yaw, s_, i in SHRUBS:
        fw = f - float(lag(np.array(piv.location[:2])))
        v = float(speed(fw))
        to = math.radians(float(wfrom(fw)) + 180.0 + yaw)   # the lean, in the shrub's own turned frame
        th = D(0.35 * v + (0.4 + 0.12 * v) * math.sin(math.tau * 0.8 * t + i)) / s_
        piv.rotation_euler = (-th * math.cos(to), th * math.sin(to), D(yaw))
        piv.keyframe_insert('rotation_euler', frame=f)
    EDGE.outputs[0].default_value = key(EDGE_KEYS, f)
    EDGE.outputs[0].keyframe_insert('default_value', frame=f)
    DARK.outputs[0].default_value = 1.0 - 0.45 * rain(f)
    DARK.outputs[0].keyframe_insert('default_value', frame=f)
    fls = flash(f)
    FLASH.outputs[0].default_value = sum(fls)
    FLASH.outputs[0].keyframe_insert('default_value', frame=f)
    E_BOLT.inputs['Strength'].default_value = 60.0 * max(fls) if fls else 0.0
    E_BOLT.inputs['Strength'].keyframe_insert('default_value', frame=f)
    for (fl, bo, lt), a in zip(BOLTS, fls):
        bo.hide_render = a < 0.15
        bo.keyframe_insert('hide_render', frame=f)
        lt.energy = 9.0 * a
        lt.keyframe_insert('energy', frame=f)
    wet = min(1.0, 1.4 * rain(f - 30))
    for wv_ in WETS:
        wv_.outputs[0].default_value = wet
        wv_.outputs[0].keyframe_insert('default_value', frame=f)
straight()


def on_frame(f):
    grass_set(f)
    rain_set(f)


render_setup(LK['exposure'], on_frame, 0.45, 8)
