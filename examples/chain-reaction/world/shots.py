# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# Who does what in each shot, the light and the lens. Read by film.py.
RT = BK['rate']
EX, EY = BP[0, IX['end'], 0], BP[0, IX['end'], 1]
C0, C1 = Vector(BP[-1, IX['cheese0']]), Vector(BP[-1, IX['cheese1']])
if not SPRUNG:
    C0, C1 = Vector((0.315, -0.150, 0.0)), Vector((0.262, -0.152, 0.0))  # the trap is still set: in the morning they sit before it, hungry
CM = (C0 + C1) / 2


def S(f):
    return (f - A) / 24.0


def lime_s(f):
    p, _ = pose(IX['lime'], simt(f))
    h = Vector(PR['board']['head'] + [0])
    return float((p[0] - h.x) * math.cos(yaw) + (p[1] - h.y) * math.sin(yaw)) / math.cos(tilt)


def big0(f):
    """The big mouse, before its paws."""
    t = f / 24.0
    b = dict(t=t, sniff=0.5, tail=(13, 2.0, 1.0))
    if SHOT == 1:
        path = [
            (1, (0.490, 0.300, 262)),
            (6, (0.490, 0.300, 262)),
            (16, (0.462, 0.215, 258)),
            (34, (0.462, 0.215, 258)),
            (42, (0.428, 0.105, 252)),
            (56, (0.428, 0.105, 252)),
            (74, (0.386, 0.046, 218)),
            (86, (0.379, 0.034, 214)),
            (96, (0.3775, 0.0325, 214)),
        ]
        x, y, d = key(path, f)
        x2, y2, _ = key(path, f + 1)
        sp = math.hypot(x2 - x, y2 - y)
        b.update(p=(x, y, 0), dir=d)
        b.update(
            sniff=1.0 if sp < 0.002 else 0.2,
            pitch=key([(16, 0), (22, 16), (33, 10), (41, -2), (47, 18), (55, 8), (72, -6), (88, 4), (94, 8)], f),
            yaw=key([(16, 0), (24, 22), (34, -6), (42, 0), (50, -24), (57, 0), (74, 8)], f),
            stretch=key([(70, 0), (92, 5)], f),
            crouch=key([(54, 0), (72, 4), (96, 5)], f),
            ear=key([(84, 0), (95, 0.35)], f),
        )
    elif SHOT == 2:
        u = min(1.0, max(0, (f - 98) / 6.0))
        b.update(
            p=(mix(0.3775, 0.482, u), mix(0.0325, 0.030, u), 0.030 * math.sin(math.pi * u)),
            dir=mix(214, 190, u),
            slope=-16 * math.sin(math.pi * u),
            ear=1.0,
            stretch=mix(5, -3, u),
            crouch=0 if u < 1 else key([(104, 8), (114, 5)], f),
            tail=(26, 8, 10 * math.sin(math.pi * u)),
            sniff=0,
        )
        if 0 < u < 1:
            b.update(fl=(10, 4), fr=(8, 5), hl=(-10, 0), hr=(-9, 0))
    elif SHOT == 3:
        b.update(
            p=(0.482, 0.030, 0),
            dir=187,
            ear=key([(117, 1.0), (134, 0.25), (150, 0.0)], f),
            crouch=key([(117, 5), (136, 2)], f),
            breath=15,
            sniff=key([(117, 0.2), (132, 1.0), (150, 0.6)], f),
            pitch=key([(117, -15), (131, -13), (139, 12), (150, 15)], f),
            yaw=key([(117, 2), (131, 4), (139, -8), (150, -10)], f),
        )
    elif SHOT == 4:
        return None
    elif SHOT in (5, 6):
        ls = lime_s(min(f, 229))
        u = (simt(min(f, 229)) - PR['push']['f0']) / (PR['push']['f1'] - PR['push']['f0'])
        s_ = min(ls, PR['lime']['s'] + PR['push']['reach'] + 0.004) - 0.0655
        go = sm(0.0, 0.1, u) * (1 - sm(0.97, 1.0, u))
        p = board_pt(s_)
        push = (
            math.sin(min(1, max(0, u / 0.34)) * math.pi)
            if u < 0.34
            else (math.sin((u - 0.34) / 0.30 * math.pi) if u < 0.64 else sm(0.64, 0.8, u))
        )
        b.update(
            p=tuple(p),
            dir=math.degrees(yaw),
            slope=math.degrees(tilt),
            stretch=1 + 3.5 * go * push,
            crouch=2.5 * go * push,
            pitch=2 - 5 * go * push,
            ear=0.8 * go * push,
            breath=14,
            sniff=0.2,
            tail=(8, 3, 6 * push),
            hl=(-5 * push + 1.5 * math.sin(t * 30) * push, 0),
            hr=(2 - 3 * push, 0),
            fl=(3 * push, 0),
            fr=(-2 * push, 0),
        )
        if SHOT == 6:
            b.update(pitch=key([(229, -4), (238, 9)], f), ear=0, stretch=0, crouch=0, sniff=0.6)
    elif SHOT == 8:
        b.update(
            p=tuple(board_pt(0.235)),
            dir=math.degrees(yaw),
            slope=math.degrees(tilt),
            yaw=key([(283, 24), (298, -34)], f),
            pitch=key([(283, 4), (300, 8)], f),
            up=16,
            ear=0,
            sniff=0.9,
            breath=14,
        )
    elif SHOT == 9:
        x = -0.41 + (f - 301) * 0.0200
        b.update(
            p=(x, -0.222 + 0.004 * math.sin(f * 0.5), 0),
            dir=4 * math.cos(f * 0.5),
        )
        b['tail'] = (16, 9, 9)
    elif SHOT == 11:
        b.update(
            p=(0.452, -0.030, 0),
            dir=181,
            up=key([(355, 14), (368, 14), (384, 0)], f),
            ear=key([(362, 0.0), (382, 0.9)], f),
            pitch=key([(355, 10), (366, 8), (386, -15)], f),
            sniff=key([(355, 1), (372, 0.1)], f),
            breath=key([(355, 14), (390, 7)], f),
        )
    elif SHOT == 15:
        b.update(
            p=(0.452, -0.030, 0),
            dir=181,
            up=key([(475, 5), (486, 9)], f),
            pitch=key([(475, -14), (479, -3), (486, 4)], f),
            yaw=key([(475, 0), (486, 14)], f),
            ear=key([(475, 0.8), (479, 0.0)], f),
            sniff=0,
        )
    elif SHOT == 16:
        u = sm(492, 510, f)
        px = C0.x + 0.062
        py = C0.y + 0.006
        x = mix(px + 0.26, px, u)
        hop = math.sin(math.pi * min(1.0, max(0.0, (px + 0.17 - x) / 0.13)))
        b.update(
            p=(x, mix(py + 0.04, py, u), 0.030 * hop),
            dir=mix(188, 182, u),
            slope=-10 * math.cos(math.pi * min(1.0, max(0.0, (px + 0.17 - x) / 0.13))) * (hop > 0.01),
            pitch=key([(492, 0), (510, -6)], f),
            sniff=1,
        )
    elif MORN:
        n = 0.5 + 0.5 * math.sin(t * 22)
        ch = key([(517, 1), (565, 1), (577, 0), (605, 0), (617, 1), (642, 1)], f)
        b.update(
            p=(C0.x + 0.0490, C0.y + 0.009, 0),
            dir=190,
            crouch=2,
            pitch=-9 + 3.0 * n * ch + key([(565, 0), (579, 11), (605, 11), (619, 0)], f),
            yaw=key([(565, 4), (581, 12), (605, 12), (621, 4)], f),
            sniff=0.8,
            breath=7,
            tail=(17, 0.9, 1.0),
            ear=0,
        )
    else:
        return None
    return b


def small(f):
    """The small mouse, seen first as a nose at the edge of the frame."""
    t = f / 24.0 + 3.3
    b = dict(t=t, sniff=0.8, tail=(10, 3.0, 4.0), dir=90)
    if SHOT in (12, 13, 14):
        k = simt(f)
        n0, n1 = PR['nudge']['f0'], PR['nudge']['f1']
        SZ[0] / 2 + 0.0070
        zt = SZ[2] * 0.86
        off = (
            key([(n0 - 110, -0.048), (n0 - 72, -0.022), (n0 - 30, -0.013), (n0, -0.007)], k)
            if k < n0
            else mix(-0.007, PR['nudge']['reach'] + 0.0035, sm(n0, n1, k))
        )
        if k > K0:
            off = mix(off, -0.02, sm(K0, K0 + 25, k))
        tgt = Vector((EX, EY - SZ[0] / 2 + off, zt + 0.003 * key([(n0 - 90, 1.5), (n0, 0)], k)))
        b.update(
            up=30,
            pitch=-8,
            stretch=2.5,
            ear=key([(n0 - 40, 0), (n0 + 30, 0.7)], k),
            sniff=key([(n0 - 60, 1.4), (n0, 0.6), (n0 + 20, 0.1)], k),
            yaw=key([(n0 - 90, -10), (n0 - 30, 4), (n0, 0)], k),
            p=(0, 0, 0),
        )
        if SHOT == 14:
            b.update(ear=1, up=key([(451, 30), (458, 16)], f), crouch=3)
        n = SMALL.nose(b)
        b['p'] = tuple(tgt - n)
        if SHOT == 14:
            b['p'] = (b['p'][0], b['p'][1] - 0.03 * sm(452, 459, f), b['p'][2] * (1 - 0.4 * sm(452, 459, f)))
        return b
    if MORN:
        n = 0.5 + 0.5 * math.sin(t * 25)
        ch = key([(517, 1), (553, 1), (561, 0), (589, 0), (599, 1), (642, 1)], f)
        b.update(
            p=(C1.x - 0.0372, C1.y + 0.007, 0),
            dir=-12,
            crouch=1.5,
            pitch=-7 + 3.0 * n * ch + key([(553, 0), (565, 12), (589, 12), (601, 0)], f),
            yaw=key([(553, 0), (565, -8), (595, 0)], f),
            sniff=0.8,
            breath=8,
            tail=(16, 1.1, 1.0),
        )
        return b
    return None


HB = {
    1: 130000,
    2: 70000,
    3: 230000,
    5: 170000,
    6: 40000,
    8: 220000,
    9: 40000,
    11: 120000,
    15: 220000,
    16: 120000,
    17: 50000,
    18: 170000,
}.get(SHOT, 0)
HS = {12: 200000, 13: 100000, 14: 70000, 17: 40000, 18: 130000}.get(SHOT, 0)
BIGM = Mouse('big', 1.0, HB, 1) if HB else None
SMALL = Mouse('small', 0.70, HS, 5, (1.18, 1.10, 1.02)) if HS else None


def ground(f):
    """Where the big mouse's paws carry it; off the ground in the hop over the domino line."""
    b = big0(f)
    return b['p'][0], b['p'][1], b['dir'], b['p'][2] < 0.002


STEP = Steps(ground, A - 3, B + 3, 1.0, 1.0) if BIGM and SHOT in (1, 9, 16) else None


def big(f):
    """The big mouse with its paws: each one set down and lifted in time with the ground it covers."""
    b = big0(f)
    return stepping(b, STEP.at(f)) if STEP and b else b


# ------------------------------------------------------------------ camera: position, aim, lens, f-stop, focus point
def cam(f):
    u = sm(A, B, f)
    (f - A) / max(1, B - A)
    if SHOT == 1:
        return (
            (0.402, -0.178, 0.046),
            (0.371, 0.012, 0.018),
            44,
            4.0,
            key(
                [
                    (1, (0.45, 0.22, 0.02)),
                    (36, (0.45, 0.21, 0.02)),
                    (44, (0.425, 0.10, 0.02)),
                    (56, (0.425, 0.10, 0.02)),
                    (76, (0.352, 0.018, 0.018)),
                ],
                f,
            ),
        )
    if SHOT == 2:
        return (0.402, -0.050, 0.335), (0.402, 0.010, 0.0), 41, 8, (0.36, 0, 0.01)
    if SHOT == 3:
        return (0.352, 0.012, 0.030 - 0.002 * u), (0.470, 0.030, 0.0215 + 0.003 * sm(131, 140, f)), 62, 7.0, (0.452, 0.027, 0.020)
    if SHOT == 4:
        return (
            (0.470, 0.012, 0.070 + 0.004 * u),
            (-0.30, 0.095, 0.030),
            46,
            2.6,
            key([(152, (0.30, 0.01, 0.01)), (170, (-0.76, 0.15, 0.09)), (180, (-0.76, 0.15, 0.09))], f),
        )
    if SHOT == 5:
        return (-0.812, -0.112, 0.128), (-0.806, 0.150, 0.099), 62, 4.5, (-0.80, 0.140, 0.10)
    if SHOT == 6:
        return (-0.375, 0.085, 0.022), (-0.560, 0.148, 0.047), 30, 4.0, key([(229, (-0.70, 0.15, 0.08)), (246, (-0.46, 0.15, 0.024))], f)
    if SHOT == 7:
        k = simt(f)
        wx = -0.46 + 0.024 * np.interp(k, [FALL['a%03d' % i] for i in range(0, 26)], range(0, 26))
        x = min(wx, 0.13) - 0.135
        return (x, 0.030, 0.040), (x + 0.150, 0.146, 0.021), 30, 3.2, (x + 0.15, 0.15, 0.03)
    if SHOT == 8:
        p = board_pt(0.235)
        return (p.x + 0.150, p.y - 0.075, 0.098), (p.x + 0.028, p.y - 0.004, p.z + 0.026), 60, 3.2, (p.x + 0.033, p.y - 0.006, p.z + 0.02)
    if SHOT == 9:
        return (-0.045 + 0.02 * u, -0.57, 0.34), (0.0 + 0.02 * u, -0.012, 0.0), 34, 8, (0.0, -0.05, 0.01)
    if SHOT == 10:
        return (
            (0.425, -0.205 + 0.012 * u, 0.034),
            (0.245, -0.135, 0.020),
            34,
            3.5,
            key([(331, (0.10, -0.17, 0.02)), (350, (0.325, -0.05, 0.03))], f),
        )
    if SHOT == 11:
        return (
            (0.172, -0.014, 0.034),
            (0.340, -0.0205, 0.0245),
            60,
            3.4,
            key([(355, (EX, EY, 0.03)), (368, (EX, EY, 0.03)), (377, (0.415, -0.03, 0.02)), (390, (0.415, -0.03, 0.02))], f),
        )
    if SHOT == 12:
        return (0.205, -0.056, 0.052), (0.330, -0.047, 0.0315), 70, 3.2, (EX, EY - 0.006, 0.04)
    if SHOT == 13:
        return (0.372, 0.118, 0.030), (0.326, -0.030, 0.0235), 46, 4.0, (EX, EY + 0.01, 0.03)
    if SHOT == 14:
        return (0.088, -0.100, 0.034), (0.312, 0.004, 0.034 + 0.118 * sm(451, 465, f)), 29, 5.0, (0.322, 0.0, 0.02)
    if SHOT == 15:
        return (0.335, -0.050, 0.030), (0.425, -0.030, 0.031), 58, 5.0, (0.415, -0.03, 0.030)
    if SHOT == 16:
        return (CM.x + 0.006, CM.y - 0.225, 0.084), (CM.x + 0.032, CM.y + 0.010, 0.014), 40, 5.0, (C0.x, C0.y, 0.012)
    if SHOT == 17:
        return (-0.30 + 0.02 * u, -0.62, 0.285), (0.02 + 0.02 * u, 0.02, 0.005), 34, 9, (CM.x, CM.y, 0.01)
    return (
        (CM.x + 0.006, CM.y - 0.180 + 0.016 * u, 0.088 - 0.004 * u),
        (CM.x + 0.010, CM.y + 0.014, 0.0190),
        31,
        5.0,
        (CM.x, CM.y + 0.002, 0.02),
    )


cd = bpy.data.cameras.new('cam')
CAM = bpy.data.objects.new('cam', cd)
sc.collection.objects.link(CAM)
sc.camera = CAM
cd.sensor_width = 36
cd.dof.use_dof = True
cd.dof.aperture_blades = 8
cd.clip_start = 0.003
for f in range(F0 - 2, F1 + 3):
    p, t_, lens, st, fo = cam(f)
    p, t_, fo = Vector(p), Vector(t_), Vector(fo)
    d_ = t_ - p
    CAM.location = p
    CAM.rotation_euler = d_.to_track_quat('-Z', 'Y').to_euler('XYZ', CAM.rotation_euler)
    cd.lens = lens
    cd.dof.aperture_fstop = st * 2.2
    cd.dof.focus_distance = max(0.02, (fo - p).dot(d_.normalized()))
    for q in ('location', 'rotation_euler'):
        CAM.keyframe_insert(q, frame=f)
    cd.keyframe_insert('lens', frame=f)
    cd.dof.keyframe_insert('focus_distance', frame=f)

# ------------------------------------------------------------------ everything the physics moves
eps = 0.25
for i, n in enumerate(NM):
    o = OB[n]
    o.rotation_mode = 'QUATERNION'
    moved = SHOT in (5, 6, 7, 9, 10, 11, 12, 13, 14, 16)
    still = not moved or np.abs(BP[int(simt(F0 - 1)) : int(simt(F1 + 1)) + 2, i] - BP[int(simt(F0 - 1)), i]).max() < 2e-5
    p, q = pose(i, simt(F0))
    o.location = p
    o.rotation_quaternion = q
    if still:
        continue
    for k in range(0, int((F1 - F0 + 2) / eps) + 1):
        f = F0 - 1 + k * eps
        p, q = pose(i, simt(f))
        o.location = p
        o.rotation_quaternion = q
        o.keyframe_insert('location', frame=f)
        o.keyframe_insert('rotation_quaternion', frame=f)
if SHOT <= 12:
    trap_pose(F0)
else:
    for f in range(F0 - 2, F1 + 3):
        trap_pose(f)
for m_, fn in ((BIGM, big), (SMALL, small)):
    if m_:
        for f in range(F0 - 2, F1 + 3):
            st = fn(f)
            if st:
                m_.place(st, f)
        st = fn(F0)
        m_.o.hide_render = st is None
        m_.ho.hide_render = st is None
for a_ in bpy.data.actions:
    try:
        fcs = list(a_.fcurves)
    except AttributeError:
        fcs = [c for l in a_.layers for s_ in l.strips for cb in s_.channelbags for c in cb.fcurves]
    for c in fcs:
        for kp in c.keyframe_points:
            kp.interpolation = 'LINEAR'


# ------------------------------------------------------------------ light
def area(name, loc, tgt, size, e, col, spread=180):
    l = bpy.data.lights.new(name, 'AREA')
    l.shape = 'RECTANGLE'
    l.size, l.size_y = size
    l.energy = e
    l.color = col
    l.spread = D(spread)
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    o.visible_camera = False
    return o


w_ = bpy.data.worlds.new('w')
sc.world = w_
w_.use_nodes = True
g = Gr(w_.node_tree)
env, est, ecol = ('lythwood_room', 0.42, (0.90, 0.95, 1.0)) if MORN else ('comfy_cafe', 0.30, (0.62, 0.74, 1.0))
mp = g.n('ShaderNodeMapping', Vector=g.n('ShaderNodeTexCoord').outputs['Generated'], Rotation=(0, 0, D(30))).outputs[0]
g.n(
    'ShaderNodeOutputWorld',
    Surface=g.n(
        'ShaderNodeBackground',
        Color=g.mixc(1.0, g.n('ShaderNodeTexEnvironment', {'image': img(env)}, _0=mp).outputs[0], ecol + (1,), 'MULTIPLY'),
        Strength=est,
    ).outputs[0],
)
for o in bpy.data.objects:  # the room's far walls stop the sky from lighting it like a street
    if o.name.startswith(('side', 'back', 'ceil')):
        o.visible_shadow = False
        o.visible_diffuse = not MORN
if MORN:
    l = bpy.data.lights.new('sun', 'SUN')
    l.energy = 10.5
    l.color = (1.0, 0.80, 0.56)
    l.angle = D(0.7)
    o = bpy.data.objects.new('sun', l)
    sc.collection.objects.link(o)
    d_ = Vector((math.cos(D(222)) * math.cos(D(24)), math.sin(D(222)) * math.cos(D(24)), math.sin(D(24))))
    o.rotation_euler = d_.to_track_quat('Z', 'Y').to_euler()
    # the window the sun comes through: panes and bars between the sun and the counter
    mf, g = mat('frame')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.7, 0.68, 0.62, 1)).outputs[0])
    W = Matrix.Translation(Vector((-0.12, -0.05, 0.0)) + d_ * 2.0) @ d_.to_track_quat('Z', 'Y').to_matrix().to_4x4()

    def bar(x0, x1, y0, y1):
        me = bpy.data.meshes.new('bar')
        me.from_pydata([W @ Vector((x, y, 0)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], [], [(0, 1, 2, 3)])
        me.materials.append(mf)
        o = put('bar', me)
        o.visible_camera = False
        o.visible_glossy = False
        o.visible_diffuse = False

    H = 0.62
    V_ = 0.36
    for a_ in (-3.0, -H * 0.02, H * 0.98):
        pass
    bar(-4, -H, -4, 4)
    bar(H, 4, -4, 4)
    bar(-H, H, V_, 4)
    bar(-H, H, -4, -V_)
    bar(-0.018, 0.018, -V_, V_)
    bar(-H, H, -0.015, 0.015)
    area('sky', (-1.8, -1.9, 1.4), (0, 0, 0), (1.8, 1.4), 11, (0.80, 0.90, 1.0))
    EXPO = -0.25
else:
    area('window', (-2.1, -1.5, 1.25), (-0.25, 0.1, 0.0), (1.5, 1.3), 46, (0.70, 0.82, 1.0))
    area('strip', (0.42, 0.20, 0.80), (0.36, 0.02, 0.0), (0.75, 0.05), 5.0, (1.0, 0.70, 0.38), 120)
    area('warm', (-0.55, 0.22, 0.75), (-0.75, 0.10, 0.1), (0.4, 0.05), 3.2, (1.0, 0.70, 0.40), 120)
    area('lampfar', (1.7, -1.2, 1.1), (0.3, 0.0, 0.0), (0.5, 0.5), 13, (1.0, 0.72, 0.44))
    EXPO = 0.55
if SHOT in (3, 8, 11, 12, 15):
    area('eyelight', tuple(Vector(cam(F0)[0]) + Vector((-0.02, -0.05, 0.10))), cam(F0)[1], (0.05, 0.05), 0.02, (1, 0.97, 0.92))


# ------------------------------------------------------------------ per frame
def on_frame(s, dg=None):
    if abs(s.frame_subframe) > 1e-4:
        return
    f = s.frame_current
    if not A - 3 <= f <= B + 3:
        return
    for m_, fn in ((BIGM, big), (SMALL, small)):
        if m_:
            st = fn(f)
            if st:
                m_.set(st)


bpy.app.handlers.frame_change_post.append(on_frame)

# ------------------------------------------------------------------ render
sc.render.engine = 'CYCLES'
c = sc.cycles
c.use_adaptive_sampling = True
c.adaptive_threshold = 0.012
c.use_denoising = True
c.denoiser = 'OPENIMAGEDENOISE'
c.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
c.max_bounces = 10
c.diffuse_bounces = 3
c.glossy_bounces = 4
c.transmission_bounces = 8
c.transparent_max_bounces = 12
c.caustics_reflective = False
c.caustics_refractive = False
c.sample_clamp_indirect = 4.0
c.sample_clamp_direct = 20.0
try:
    sc.cycles_curves.shape = 'RIBBONS'
except Exception as ex:
    print('curves', ex)
sc.render.use_motion_blur = True
sc.render.motion_blur_shutter = 0.45
sc.render.use_persistent_data = True
sc.render.fps = 24
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = 100
sc.view_settings.view_transform = 'AgX'
for lk in ('AgX - Medium High Contrast', 'Medium High Contrast', 'AgX - Punchy'):
    try:
        sc.view_settings.look = lk
        break
    except TypeError:
        pass
sc.view_settings.exposure = EXPO
sc.frame_set(F0)


def rpost(s, *a):
    print('FRAME', s.frame_current, 'at', round(time.time() - T0, 1), flush=True)


bpy.app.handlers.render_post.append(rpost)


def rdone(s, *a):
    fs = sorted(glob.glob('out/frame_*.png'))
    ff = shutil.which('ffmpeg')
    print('DONE', len(fs), 'frames; ffmpeg', ff, flush=True)
    if len(fs) < 6 or not ff:
        return
    enc = subprocess.run([ff, '-hide_banner', '-encoders'], capture_output=True, text=True).stdout
    a = (
        ['-c:v', 'libx264', '-preset', 'medium', '-crf', '6', '-pix_fmt', 'yuv444p']
        if 'libx264 ' in enc
        else ['-c:v', 'ffv1', '-level', '3', '-g', '1', '-slices', '16', '-pix_fmt', 'yuv422p10le']
    )
    r = subprocess.run(
        [
            ff,
            '-y',
            '-v',
            'error',
            '-framerate',
            '24',
            '-start_number',
            str(F0),
            '-i',
            'out/frame_%04d.png',
            *a,
            'out/part_%04d_%04d.mkv' % (F0, F1),
        ],
        capture_output=True,
        text=True,
    )
    print('ENCODE', a[1], r.returncode, r.stderr[-500:], flush=True)
    if r.returncode == 0:
        for p in fs:
            os.remove(p)


bpy.app.handlers.render_complete.append(rdone)
print(
    'BUILT shot',
    SHOT,
    'frames',
    F0,
    F1,
    'objects',
    len(bpy.data.objects),
    'K0',
    K0,
    'SNAP',
    SNAP,
    'cheese',
    tuple(round(v, 3) for v in C0),
    tuple(round(v, 3) for v in C1),
    'in',
    round(time.time() - T0, 1),
    's',
    flush=True,
)
