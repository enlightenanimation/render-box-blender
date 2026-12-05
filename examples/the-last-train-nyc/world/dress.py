# ruff: noqa: F401, F821, E501  (read into film.py with exec)
# dress.py: what makes TOLLIVER ST lived in, and what moves in it on its own. The two end walls (the stairs and the broken
# tile at the west end, the dark tunnel mouth at the east), the station clock, invented notices, litter, the drip into the
# puddle and the tube that flickers. Every notice is invented. Names here start with d or D so mouse.py cannot clash.

def dplane(name, x, ya, yb, za, zb, m, face=1):
    """A wall across the platform at x, from y = ya to yb and z = za to zb, facing +x (face 1) or -x. Built in its own
    x-z so the tile shaders lay their courses along it."""
    L = yb - ya
    vs = [(0, 0, za), (L, 0, za), (L, 0, zb), (0, 0, zb)]
    fs = [(0, 1, 2, 3)] if face > 0 else [(3, 2, 1, 0)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    return put(name, me, (x, ya, 0.0), (0, 0, D(90)), m=m)


def dend(x, face, stairs):
    """An end wall: tile over the platform (an opening for the stairs at the west), concrete round the two tunnel mouths."""
    if stairs:
        dplane('endtile', x, 0.0, DST_Y0, 0.0, 2.95, M_TILE, face)
        dplane('endtile', x, DST_Y0, WALL_Y, DST_H, 2.95, M_TILE, face)
    else:
        dplane('endtile', x, 0.0, WALL_Y, 0.0, 2.95, M_TILE, face)
    dplane('endupper', x, FAR_Y, WALL_Y, 2.95, CEIL_Z + 0.05, M_UPPER, face)
    dplane('endface', x, 0.0, 0.42, BED_Z, 0.0, M_FACE, face)
    # the portals: the near track's mouth from the platform face to the middle wall, the far track's beyond it
    dplane('portalpier', x, -3.75, -3.35, BED_Z, 2.95, M_FACE, face)
    dplane('portalpier', x, FAR_Y, FAR_Y + 0.2, BED_Z, 2.95, M_FACE, face)
    dplane('portallintel', x, FAR_Y, 0.0, 2.6, 2.95, M_FACE, face)
    # inside each mouth a little way: walls and a roof of black, sooty concrete, so the dark has a shape
    s = -face
    for ya, yb in ((-3.35, 0.0), (FAR_Y + 0.2, -3.75)):
        L = 14.0
        mesh('tunnelroof', [(x, ya, 2.6), (x + s * L, ya, 2.6), (x + s * L, yb, 2.6), (x, yb, 2.6)], [(0, 1, 2, 3)], DM_SOOT)
        for yw in (ya, yb):
            mesh('tunnelwall', [(x, yw, BED_Z), (x + s * L, yw, BED_Z), (x + s * L, yw, 2.6), (x, yw, 2.6)], [(0, 1, 2, 3)], DM_SOOT)


DM_SOOT = tmat('soot', 'dirty_concrete', 1.4, (0.10, 0.10, 0.095), 0.6, 1.0)
DST_Y0, DST_H = 2.55, 2.45            # the stair opening in the west wall: from y 2.55 to the side wall, 2.45 high
dend(WEST, 1, True)
dend(EAST, -1, False)

# ------------------------------------------------------------------ the stairs up to the street, in the west wall
DM_NOSE = simple('nosing', (0.30, 0.30, 0.29), 0.35, 1.0)
DRISE, DTREAD, DN = 0.178, 0.28, 16
for k in range(DN):
    xa = WEST - k * DTREAD
    fbox('step', (DTREAD + 0.02, WALL_Y - DST_Y0, DRISE * (k + 1)), (xa - DTREAD / 2, (WALL_Y + DST_Y0) / 2, DRISE * (k + 1) / 2), M_EDGE)
    fbox('stepnose', (0.035, WALL_Y - DST_Y0 - 0.02, 0.012), (xa - 0.0175, (WALL_Y + DST_Y0) / 2, DRISE * (k + 1) + 0.006), DM_NOSE)
dtop = WEST - DN * DTREAD
for yw, fc in ((DST_Y0, 1), (WALL_Y - 0.004, -1)):    # the stairwell's two tiled sides
    vs = [(WEST + 0.01, yw, 0.0), (dtop - 1.0, yw, 0.0), (dtop - 1.0, yw, DN * DRISE + 2.6), (WEST + 0.01, yw, DN * DRISE + 2.6)]
    o = mesh('stairside', vs if fc > 0 else vs[::-1], [(0, 1, 2, 3)], M_TILE)
mesh('stairceil', [(WEST + 0.01, DST_Y0, DST_H), (dtop - 1.0, DST_Y0, DN * DRISE + 2.3), (dtop - 1.0, WALL_Y, DN * DRISE + 2.3), (WEST + 0.01, WALL_Y, DST_H)], [(0, 1, 2, 3)], M_UPPER)
rod('handrail', [(WEST + 0.25, DST_Y0 + 0.07, 0.92), (WEST - 0.05, DST_Y0 + 0.07, 0.92), (dtop, DST_Y0 + 0.07, DN * DRISE + 0.92)], 0.021, DM_NOSE, 12)
for k in range(0, DN, 5):
    rod('railpost', [(WEST - k * DTREAD - 0.14, DST_Y0 + 0.07, DRISE * (k + 1)), (WEST - k * DTREAD - 0.14, DST_Y0 + 0.07, DRISE * (k + 1) + 0.9)], 0.014, DM_NOSE, 8)
put('tube', TUBE, (WEST - 2.2, (WALL_Y + DST_Y0) / 2, DST_H + 0.9), (0, D(-32), 0), m=M_TUBE)

# ------------------------------------------------------------------ the broken tile: Mags's nest, low in the side wall
NEST = (WEST + 1.55, WALL_Y)          # its middle on the wall's foot
DM_HOLE = simple('hole', (0.006, 0.005, 0.004), 0.95)
ang = [0.0, 0.7, 1.4, 2.3, 3.1]
hv = [(NEST[0] - 0.075, WALL_Y - 0.002, 0.0), (NEST[0] + 0.08, WALL_Y - 0.002, 0.0), (NEST[0] + 0.07, WALL_Y - 0.002, 0.065),
      (NEST[0] + 0.035, WALL_Y - 0.002, 0.098), (NEST[0] - 0.02, WALL_Y - 0.002, 0.104), (NEST[0] - 0.068, WALL_Y - 0.002, 0.07)]
# a real hole: the side wall is cut round it and a short dark burrow runs back, so Mags can come out of it
NHX0, NHX1, NHZ = NEST[0] - 0.075, NEST[0] + 0.078, 0.09
for o_ in list(sc.collection.objects):
    if o_.type == 'MESH' and o_.name.startswith('tile') and len(o_.data.vertices) == 4 and {round(v.co.y, 4) for v in o_.data.vertices} == {round(WALL_Y, 4)}:
        me_ = bpy.data.meshes.new('tilecut')
        me_.from_pydata([(WEST, WALL_Y, 0), (NHX0, WALL_Y, 0), (NHX0, WALL_Y, NHZ), (NHX1, WALL_Y, NHZ), (NHX1, WALL_Y, 0), (EAST, WALL_Y, 0), (EAST, WALL_Y, 2.95), (WEST, WALL_Y, 2.95)], [], [tuple(range(8))])
        me_.materials.append(o_.data.materials[0])
        o_.data = me_
        print('NOTE nest cut in', o_.name, flush=True)
hv = [(NHX0, WALL_Y - 0.002, NHZ - 0.002), (NHX1, WALL_Y - 0.002, NHZ - 0.002), (NEST[0] + 0.07, WALL_Y - 0.002, 0.098), (NEST[0] + 0.035, WALL_Y - 0.002, 0.108),
      (NEST[0] - 0.02, WALL_Y - 0.002, 0.113), (NEST[0] - 0.068, WALL_Y - 0.002, 0.097)]
mesh('nestchip', hv, [tuple(range(len(hv)))], DM_HOLE)
fbox('nestback', (0.24, 0.004, 0.16), (NEST[0], WALL_Y + 0.16, 0.07), DM_HOLE)
fbox('nestroof', (0.17, 0.16, 0.004), (NEST[0], WALL_Y + 0.08, NHZ + 0.002), DM_HOLE)
fbox('nestfloor', (0.17, 0.16, 0.004), (NEST[0], WALL_Y + 0.08, -0.002), DM_HOLE)
for x_ in (NHX0 - 0.002, NHX1 + 0.002):
    fbox('nestside', (0.004, 0.16, NHZ), (x_, WALL_Y + 0.08, NHZ / 2), DM_HOLE)
DM_SHARD = simple('shard', (0.055, 0.075, 0.068), 0.12)
dr = random.Random(11)
for k in range(5):
    fbox('shard', (dr.uniform(0.02, 0.06), dr.uniform(0.015, 0.04), 0.008), (NEST[0] + dr.uniform(-0.2, 0.2), WALL_Y - dr.uniform(0.04, 0.3), 0.004), DM_SHARD, rot=(0, 0, dr.uniform(0, 3)))

# ------------------------------------------------------------------ the station clock, on a bracket in front of the band
CLK = (-4.1, WALL_Y - 0.16, 2.52)     # the face's middle; it faces -y, to the platform
CLK_R = 0.19
DM_FACE = simple('clockface', (0.82, 0.81, 0.76), 0.35)
DM_HAND = simple('clockhand', (0.02, 0.02, 0.02), 0.4)
DM_RED = simple('clocksecond', (0.55, 0.03, 0.02), 0.4)
dlathe = lathe_me([(0.0, 0.0), (CLK_R, 0.0), (CLK_R, 0.06), (0.0, 0.06)], 48)
put('clockcase', dlathe, (CLK[0], CLK[1] + 0.03, CLK[2]), (D(90), 0, 0), m=M_BLACK)
dface = lathe_me([(0.0, 0.0), (CLK_R - 0.014, 0.0)], 48)
put('clockface', dface, (CLK[0], CLK[1] - 0.031, CLK[2]), (D(90), 0, 0), m=DM_FACE)
for k in range(60):
    a = math.tau * k / 60
    long_ = k % 5 == 0
    ln, wd = (0.032, 0.008) if long_ else (0.012, 0.003)
    rr = CLK_R - 0.024 - ln / 2
    fbox('tick', (wd, 0.002, ln), (CLK[0] + rr * math.sin(a), CLK[1] - 0.033, CLK[2] + rr * math.cos(a)), DM_HAND, rot=(0, -a, 0))
rod('clockarm', [(CLK[0], WALL_Y, CLK[2] + CLK_R + 0.05), (CLK[0], CLK[1] + 0.03, CLK[2] + CLK_R + 0.05), (CLK[0], CLK[1] + 0.03, CLK[2] + CLK_R - 0.01)], 0.012, M_BLACK, 8)
fbox('clockplate', (0.12, 0.012, 0.16), (CLK[0], WALL_Y - 0.006, CLK[2] + CLK_R + 0.05), M_BLACK)


def dhand(name, length, width, m, y):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-width / 2, 0, -0.03), (width / 2, 0, -0.03), (width * 0.3, 0, length), (-width * 0.3, 0, length)], [], [(0, 1, 2, 3)])
    root = bpy.data.objects.new(name + '_pivot', None)
    sc.collection.objects.link(root)
    root.location = (CLK[0], y, CLK[2])
    put(name, me, m=m, parent=root)
    return root


DH_HOUR = dhand('hourhand', 0.10, 0.016, DM_HAND, CLK[1] - 0.036)
DH_MIN = dhand('minutehand', 0.15, 0.011, DM_HAND, CLK[1] - 0.039)
DH_SEC = dhand('secondhand', 0.16, 0.003, DM_RED, CLK[1] - 0.042)
CLICK_F = 150                          # the minute hand clicks from 1:09 to 1:10 on this frame (shot 2)


def clock_angles(f):
    """Hour, minute and second hand angles at frame f: 1:10:00 at CLICK_F; the minute hand jumps a minute at a time."""
    t = 70 * 60 + (f - CLICK_F) / 24.0
    mins = math.floor(t / 60.0)
    return math.tau * (t / 3600.0) / 12.0, math.tau * (mins % 60) / 60.0, math.tau * math.floor(t % 60) / 60.0


for f in range(F0 - 2, F1 + 3):
    ah, am, as_ = clock_angles(f)
    for o, a in ((DH_HOUR, ah), (DH_MIN, am), (DH_SEC, as_)):
        o.rotation_euler = (0, a, 0)
        o.keyframe_insert('rotation_euler', frame=f)

# ------------------------------------------------------------------ notices: invented, framed, aged
DM_FRAME = simple('noticeframe', (0.45, 0.45, 0.43), 0.4, 1.0)
DM_CARD = [simple('notice%d' % i, c, 0.75) for i, c in enumerate(((0.66, 0.62, 0.50), (0.60, 0.60, 0.56), (0.70, 0.55, 0.22)))]
DM_INK = simple('noticeink', (0.03, 0.03, 0.035), 0.6)
DM_INKR = simple('noticered', (0.42, 0.04, 0.03), 0.6)
NOTICES = [(-11.2, 1.38, 0.62, 0.86, 0, ['NIGHT', 'SERVICE'], 8), (4.3, 1.42, 0.86, 0.62, 1, ['TRACK', 'WORK'], 6),
           (10.9, 1.36, 0.62, 0.86, 2, ['LOST', 'PROPERTY'], 7), (-1.6, 1.30, 0.42, 0.30, 1, ['STAND', 'BACK'], 0)]


def dtext(text, h, loc, m):
    me = text_mesh(text, 1.0, 0.01, 1.05)
    co = np.array([v.co for v in me.vertices])
    k = h / max(1e-6, co[:, 1].max() - co[:, 1].min())
    for v in me.vertices:
        v.co = Vector((loc[0] + v.co.x * k, loc[1], loc[2] + v.co.y * k))
    return put('noticetext', me, m=m)


for nx, nz, nw, nh, ci, words, nl in NOTICES:
    y = WALL_Y - 0.012
    fbox('noticeframe', (nw + 0.05, 0.02, nh + 0.05), (nx, WALL_Y - 0.01, nz), DM_FRAME, bev=0.004)
    fbox('noticecard', (nw, 0.004, nh), (nx, y - 0.0105, nz), DM_CARD[ci])
    top = nz + nh / 2 - 0.06
    for q, wd in enumerate(words):
        dtext(wd, 0.055 if nh > 0.5 else 0.045, (nx, y - 0.0135, top - q * 0.075), DM_INKR if q == 0 else DM_INK)
    for q in range(nl):
        fbox('noticeline', (nw * dr.uniform(0.55, 0.8), 0.001, 0.012), (nx - nw * 0.05, y - 0.0133, top - 0.19 - q * 0.042), DM_INK)

# ------------------------------------------------------------------ litter: what the porter sweeps and the train's wind lifts
DM_PAP = [simple('pap%d' % i, c, 0.75) for i, c in enumerate(((0.62, 0.60, 0.55), (0.50, 0.47, 0.40), (0.68, 0.66, 0.62), (0.36, 0.30, 0.22)))]
DM_CUP = simple('cup', (0.70, 0.68, 0.63), 0.5)
DM_CAN = simple('can', (0.55, 0.55, 0.56), 0.25, 1.0)
DM_BUTT = simple('butt', (0.70, 0.45, 0.20), 0.7)
dball = [rbox('ball%d' % k, (0.075, 0.065, 0.06), 0.028, 4, amps=(0.010, 0.004), freqs=(30, 90), seed=k) for k in range(4)]
dflat = rbox('flat', (0.20, 0.14, 0.002), 0.001, 4, amps=(0.008,), freqs=(25,))
dnews = rbox('news', (0.42, 0.30, 0.002), 0.001, 6, amps=(0.012,), freqs=(9,))
dcup = lathe_me([(0.0, 0.0), (0.028, 0.0), (0.036, 0.09), (0.0375, 0.092), (0.0365, 0.093)], 20)
dbutt = lathe_me([(0.0, 0.0), (0.0035, 0.0), (0.0035, 0.025), (0.0, 0.025)], 8)
dcan = rbox('can', (0.065, 0.12, 0.03), 0.012, 4, amps=(0.006,), freqs=(40,))
LITTER = []


def dput(kind, x, y, yaw, rr_):
    if kind == 'ball':
        o = put('litter', rr_.choice(dball), (x, y, 0.022), (rr_.uniform(0, 3), rr_.uniform(0, 3), yaw), m=rr_.choice(DM_PAP), scale=rr_.uniform(0.6, 1.3))
    elif kind == 'flat':
        o = put('litter', dflat, (x, y, 0.002), (0, 0, yaw), m=rr_.choice(DM_PAP), scale=rr_.uniform(0.7, 1.4))
    elif kind == 'news':
        o = put('litter', dnews, (x, y, 0.003), (0, 0, yaw), m=DM_PAP[2])
    elif kind == 'cup':
        o = put('litter', dcup, (x, y, 0.035), (D(90), 0, yaw), m=DM_CUP)
    elif kind == 'can':
        o = put('litter', dcan, (x, y, 0.015), (0, 0, yaw), m=DM_CAN)
    else:
        o = put('litter', dbutt, (x, y, 0.0035), (D(90), 0, yaw), m=DM_BUTT)
    o['kind'] = kind
    LITTER.append(o)
    return o


dr2 = random.Random(41)
for k in range(320):
    kind = dr2.choices(['ball', 'flat', 'cup', 'can', 'butt', 'news'], [5, 5, 1.2, 0.8, 6, 0.4])[0]
    zone = dr2.random()
    if zone < 0.45:     # along the foot of the wall
        x, y = dr2.uniform(WEST + 0.3, 30), WALL_Y - abs(dr2.gauss(0, 0.25)) - 0.05
    elif zone < 0.65:   # round the column bases
        cx = (dr2.randint(-3, 6) + 0.5) * CSP
        x, y = cx + dr2.gauss(0, 0.35), COL_Y + dr2.gauss(0, 0.35)
    elif zone < 0.8:    # round the bin and the bench
        cx, cy = (BIN[0], BIN[1] - 0.3) if dr2.random() < 0.6 else (BENCH_X, 3.9)
        x, y = cx + dr2.gauss(0, 0.5), min(WALL_Y - 0.05, cy + dr2.gauss(0, 0.25))
    else:               # anywhere, thinly, kept off the worn patch and the edge; more at the west end, by the stairs
        x, y = (dr2.uniform(WEST + 0.5, 30) if dr2.random() < 0.5 else dr2.uniform(WEST + 0.5, -2.0)), dr2.uniform(0.8, WALL_Y - 0.1)
    if abs(x) < 0.8 and y < 1.2:
        continue
    dput(kind, x, y, dr2.uniform(0, 6.3), dr2)
print('NOTE litter', len(LITTER), flush=True)
M_BENCH.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.6   # the varnish worn off

# ------------------------------------------------------------------ the drip from the cross beam into the first puddle
DRIP = (-9.144, 1.36, BEAM_Z - 0.01)
DRIP_LAND = [30, 72, 108, 160, 2000]   # frames a drop lands (global); it falls for about 20 frames
DM_WATER = glassm('water', (0.95, 0.97, 0.97), 0.01)
ddrop = bpy.data.meshes.new('drop')
dbm = bmesh.new()
bmesh.ops.create_uvsphere(dbm, u_segments=12, v_segments=8, radius=0.0055)
dbm.to_mesh(ddrop)
dbm.free()
ddrop.shade_smooth()
DROP = put('drop', ddrop, DRIP, m=DM_WATER)
DFALL = math.sqrt(2 * DRIP[2] / 9.81) * 24.0


def drop_at(f):
    for L in DRIP_LAND:
        if L - DFALL <= f <= L:
            t = (f - (L - DFALL)) / 24.0
            return Vector((DRIP[0], DRIP[1], max(0.0, DRIP[2] - 4.905 * t * t))), 1.0
    return Vector((DRIP[0], DRIP[1], DRIP[2] + 0.004)), 0.0001


def dage(f, k):
    """Seconds since the k-th last drop landed (k = 0 the latest), 99 if none."""
    past = [L for L in DRIP_LAND if L <= f]
    return (f - past[-1 - k]) / 24.0 if len(past) > k else 99.0


# the ripples: a water skin over the puddle, rings running out from where the drop lands
dm_rip, dg_ = mat('ripple')
dtc = dg_.n('ShaderNodeTexCoord').outputs['Object']
dd = dg_.n('ShaderNodeVectorMath', {'operation': 'LENGTH'}, _0=dtc).outputs['Value']
DAGE = []
dh, dmask = None, None
for k in range(2):
    va = dg_.n('ShaderNodeValue')
    va.outputs[0].default_value = 99.0
    DAGE.append(va)
    tau = va.outputs[0]
    front = dg_.math('SUBTRACT', dd, dg_.math('MULTIPLY', tau, 0.23))
    env = dg_.n('ShaderNodeMath', {'operation': 'EXPONENT'}, _0=dg_.math('MULTIPLY', dg_.math('MULTIPLY', front, front), -1.0 / (0.03 * 0.03))).outputs[0]
    dec = dg_.n('ShaderNodeMath', {'operation': 'EXPONENT'}, _0=dg_.math('MULTIPLY', tau, -2.2)).outputs[0]
    wav = dg_.math('SINE', dg_.math('MULTIPLY', front, math.tau / 0.014))
    hk = dg_.math('MULTIPLY', dg_.math('MULTIPLY', wav, env), dg_.math('MULTIPLY', dec, 0.0006))
    dh = hk if dh is None else dg_.math('ADD', dh, hk)
    mk = dg_.math('MULTIPLY', env, dec)
    dmask = mk if dmask is None else dg_.math('ADD', dmask, mk)
dfr = dg_.n('ShaderNodeFresnel', IOR=1.33, Normal=dg_.bump(dh, 1.0, 1.0)).outputs[0]
dgl = dg_.n('ShaderNodeBsdfGlossy', Color=(1, 1, 1, 1), Roughness=0.005, Normal=dg_.bump(dh, 1.0, 1.0)).outputs[0]
dtr = dg_.n('ShaderNodeBsdfTransparent', Color=(1, 1, 1, 1)).outputs[0]
dedge = dg_.math('SUBTRACT', 1.0, dg_.sstep(dd, 0.26, 0.38))       # only the rings reflect, and only inside the puddle
dfac = dg_.math('MULTIPLY', dg_.math('MULTIPLY', dfr, 0.9), dg_.math('MULTIPLY', dg_.math('MINIMUM', dg_.math('MULTIPLY', dmask, 1.4), 1.0), dedge))
dmix = dg_.n('ShaderNodeMixShader', Fac=dfac, _1=dtr, _2=dgl).outputs[0]
dlp = dg_.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
dg_.out(dg_.n('ShaderNodeMixShader', Fac=dlp, _1=dmix, _2=dtr).outputs[0])
drip_disc = lathe_me([(0.0, 0.0), (0.42, 0.0)], 48)
put('ripple', drip_disc, (DRIP[0], DRIP[1], 0.0012), m=dm_rip)
for f in range(F0 - 2, F1 + 3):
    p_, s_ = drop_at(f)
    DROP.location, DROP.scale = p_, (1.0, 1.0, 1.0 + 1.6 * (s_ > 0.5)) if s_ > 0.5 else (s_,) * 3
    DROP.keyframe_insert('location', frame=f)
    DROP.keyframe_insert('scale', frame=f)
    for k in range(2):
        DAGE[k].outputs[0].default_value = dage(f, k)
        DAGE[k].outputs[0].keyframe_insert('default_value', frame=f)

# ------------------------------------------------------------------ the flickering tube: it stutters all night and steadies in the last shot
STEADY_F = 1975


def flick(f):
    if f >= STEADY_F:
        return 1.0
    r = random.Random(int(f // 7) * 7919 + 13)
    if r.random() < 0.28:                    # a stutter burst lasts these seven frames
        q = random.Random(f * 31 + 5).random()
        return 0.0 if q < 0.45 else (0.25 if q < 0.7 else 1.0)
    return 0.92 + 0.08 * random.Random(f * 17).random()


for f in range(F0 - 2, F1 + 3):
    E_FL.inputs['Strength'].default_value = LK['tube'] * flick(f)
    E_FL.inputs['Strength'].keyframe_insert('default_value', frame=f)

# the porter's kit, measured once in the log: each model's bounds
for n_, me_ in SRC.items():
    if n_.startswith(('rubber_boots', 'plastic_broom', 'WetFloorSign', 'hamburger')):
        co_ = np.array([v.co for v in me_.vertices])
        print('NOTE bounds', n_, len(co_), co_.min(0).round(3).tolist(), co_.max(0).round(3).tolist(), [m.name for m in me_.materials], flush=True)
