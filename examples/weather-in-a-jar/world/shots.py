# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# Who does what in each shot, the light and the lens. Read by film.py.
HOME = (-0.165, -0.066, 0.0)  # at the dish, facing it
AJ = math.degrees(math.atan2(0.040, 0.085))
ATJ = (J.x - 0.0939 * math.cos(D(AJ)), J.y - 0.0939 * math.sin(D(AJ)), 0.0)  # nose to the glass
SIT = (0.002, -0.078, 0.0)  # sat down with its back to the jar, facing the dish
EAST = (-0.056, -0.070, 0.0)  # at the dish from the jar's side


def walk(path, f):
    """path: [(frame, (x, y, dir))]; returns position and direction (the paws come from Steps) and the speed."""
    x, y, d = key(path, f)
    x2, y2, _ = key(path, f + 1)
    sp = math.hypot(x2 - x, y2 - y)
    return dict(p=(x, y, 0.0), dir=d), sp


def mst0(f):
    """The mouse's state at frame f, in the units mouse.py reads (degrees, millimetres), before its paws."""
    t = f / 24.0
    b = dict(t=t, sniff=0.4, tail=(12, 2.0, 1.0), breath=11.0)
    if SHOT == 1:
        b.update(
            p=HOME,
            dir=key([(1, -6), (60, -6), (72, 4)], f),
            sniff=key([(1, 1.0), (40, 1.0), (46, 0.2), (62, 0.2), (68, 0.9), (92, 0.9), (98, 0)], f),
            pitch=key(
                [(1, -20), (14, -24), (22, -18), (34, -25), (42, -4), (50, 6), (62, 4), (70, -22), (86, -24), (96, -18), (104, 10)], f
            ),
            yaw=key([(1, 0), (44, 0), (52, -18), (60, -16), (68, 0), (98, 0), (106, 14)], f),
            crouch=key([(1, 3), (60, 3), (66, 4)], f),
            stretch=key([(1, 3), (40, 3), (46, 0), (66, 0), (72, 4)], f),
            ear=key([(96, 0), (102, 0.8)], f),
            breath=14.0,
        )
    elif SHOT == 3:
        b.update(
            p=HOME,
            dir=key([(133, 4), (146, 22)], f),
            pitch=key([(133, 10), (138, 22), (156, 18)], f),
            yaw=key([(133, 14), (140, 26), (156, 20)], f),
            ear=key([(133, 0.8), (137, 1.0)], f),
            crouch=key([(133, 0), (136, 5), (142, 2)], f),
            sniff=key([(133, 0), (146, 0), (150, 1.0)], f),
            tail=(20, 6, 4),
        )
    elif SHOT == 4:
        b.update(p=HOME, dir=22, pitch=16, yaw=18, ear=0.6, sniff=1.0, crouch=1)
    elif SHOT == 5:
        b2, sp = walk(
            [
                (193, (HOME[0], HOME[1], 22)),
                (198, (HOME[0] + 0.004, HOME[1] - 0.012, -60)),
                (206, (-0.11, -0.118, -8)),
                (214, (-0.03, -0.104, 30)),
                (222, (ATJ[0] - 0.006, ATJ[1] - 0.004, AJ)),
                (228, (ATJ[0], ATJ[1], AJ)),
            ],
            f,
        )
        b.update(b2, pitch=0, sniff=0.2 if sp > 0.002 else 1.0, ear=0.3, stretch=4 if sp > 0.002 else 0, tail=(26, 9, 6))
    elif SHOT == 6:
        b.update(
            p=ATJ,
            dir=AJ,
            up=key([(229, 0), (238, 34), (250, 52), (264, 50)], f),
            pitch=key([(229, 0), (240, 8), (252, 14), (264, 12)], f),
            sniff=key([(229, 0.4), (244, 1.0)], f),
            ear=0.9,
            stretch=key([(229, 0), (250, 4)], f),
            yaw=key([(250, 0), (256, 6), (262, -4)], f),
        )
    elif SHOT == 7:
        b.update(
            p=ATJ,
            dir=AJ,
            up=key([(265, 50), (272, 46), (300, 44)], f),
            pitch=key([(265, 12), (276, -2), (300, -4)], f),
            stretch=key([(265, 4), (272, 9), (280, 2), (286, 9), (294, 1)], f),
            lean=key([(265, 0), (272, 6), (280, 0), (286, 7), (296, 0)], f),
            crouch=key([(265, 0), (272, 3), (280, 0), (286, 3), (300, 0)], f),
            ear=key([(265, 0.9), (296, 0.2)], f),
            sniff=0,
        )
    elif SHOT == 8:
        b2, sp = walk(
            [
                (301, (ATJ[0], ATJ[1], AJ)),
                (306, (ATJ[0], ATJ[1], AJ)),
                (316, (ATJ[0] - 0.010, ATJ[1] - 0.012, 160)),
                (326, (SIT[0], SIT[1], 200)),
                (336, (SIT[0], SIT[1], 200)),
            ],
            f,
        )
        b.update(
            b2,
            up=key([(301, 44), (308, 0)], f),
            crouch=key([(301, 0), (318, 3), (330, 7)], f),
            pitch=key([(301, -4), (310, -10), (326, -14), (336, -12)], f),
            yaw=key([(326, 0), (332, -6)], f),
            ear=key([(301, 0.2), (320, -0.3)], f),
            sniff=0.0,
            tail=(6, 1.0, 0.0),
            breath=16.0,
        )
    elif SHOT in (10, 12) or (SHOT == 13 and f < 452):
        startle = sm(BREAK, BREAK + 3, f) * (1 - sm(BREAK + 8, BREAK + 20, f)) if SHOT >= 12 else 0
        look = sm(BREAK + 14, BREAK + 30, f) if SHOT >= 12 else 0
        b.update(
            p=(SIT[0] - 0.004 * startle, SIT[1] - 0.003 * startle, 0.0),
            dir=200 - (30 if WET else 90) * look,
            crouch=7 - 6 * startle - 3 * look,
            pitch=-12 + 30 * startle + 36 * look,
            yaw=-6 + 20 * startle * (-1 if CRACK > 120 else 1),
            ear=-0.3 + 1.3 * startle + 0.6 * look,
            sniff=0.2 + 0.8 * look,
            tail=(6 + 20 * startle, 2.0 + 6 * startle, 0.0),
            breath=16.0,
        )
    elif SHOT == 13:
        if WET:
            b2, sp = walk(
                [
                    (452, (SIT[0], SIT[1], 170)),
                    (456, (SIT[0] - 0.006, SIT[1] + 0.002, 178)),
                    (470, (EAST[0], EAST[1], 180)),
                    (480, (EAST[0], EAST[1], 180)),
                ],
                f,
            )
            b.update(
                b2,
                pitch=key([(452, 24), (462, 0), (472, -14), (480, -20)], f),
                ear=key([(452, 0.6), (470, 0.2)], f),
                sniff=0.3,
                stretch=3 if sp > 0.002 else 0,
                tail=(18, 6, 4),
            )
        else:
            b.update(
                p=SIT,
                dir=key([(452, 110), (470, 100)], f),
                up=key([(452, 0), (464, 40), (480, 44)], f),
                pitch=key([(452, 20), (480, 26)], f),
                yaw=key([(452, 10), (480, 4)], f),
                ear=0.8,
                sniff=0.6,
            )
    elif SHOT == 14:
        if WET:
            lap = 4 * max(0.0, math.sin(t * 13)) * (1 - sm(560, 575, f))
            b.update(
                p=EAST,
                dir=180,
                pitch=key([(481, -20), (560, -22), (574, 6), (600, 8)], f) + lap,
                yaw=key([(560, 0), (578, 16), (600, 18)], f),
                ear=key([(481, 0.1), (578, 0.5)], f),
                sniff=key([(481, 0.0), (566, 0.0), (572, 0.6)], f),
                crouch=3,
                tail=(8, 1.4, 1.0),
                breath=9.0,
            )
        else:
            b.update(
                p=HOME,
                dir=key([(481, 6), (600, 10)], f),
                pitch=key([(481, 14), (520, 12), (540, -18), (560, -20), (580, 10)], f),
                yaw=key([(481, 22), (530, 20), (540, 0), (575, 0), (590, 24)], f),
                ear=0.2,
                sniff=key([(530, 0), (545, 1.0), (565, 1.0), (575, 0)], f),
                crouch=4,
                tail=(5, 1.0, 0.0),
                breath=15.0,
            )
    else:
        return None
    return b


HAIR = {1: 140000, 3: 220000, 4: 90000, 5: 120000, 6: 160000, 7: 140000, 8: 110000, 10: 90000, 12: 110000, 13: 170000, 14: 140000}.get(
    SHOT, 0
)
MOU = Mouse('mouse', 1.0, HAIR, 1, (1.06, 1.0, 0.94)) if HAIR else None


def ground(f):
    m = mst0(f)
    return (m['p'][0], m['p'][1], m['dir'], True) if m else (0.0, 0.0, 0.0, True)


STEP = Steps(ground, A - 3, B + 3, 1.0, 1.0) if MOU else None


def mst(f):
    """The mouse's state at frame f with its paws: each one set down and lifted in time with the ground it covers."""
    m = mst0(f)
    return stepping(m, STEP.at(f)) if m and STEP else m
# ------------------------------------------------------------------ camera: position, aim, lens, f-stop, focus point
CRK_P = J + CD * JR + Vector((0, 0, 0.088))


def cam(f):
    u = sm(A, B, f)
    m = mst(f) if MOU else None
    if SHOT == 1:
        return (-0.020 + 0.004 * u, -0.425, 0.040), (-0.030, 0.0, 0.034), 40, 2.8, (-0.128, -0.066, 0.020)
    if SHOT == 2:
        return (0.094, -0.235, 0.098), (0.100, -0.02, 0.110), 50, 8.0, (0.100, -0.030, 0.120)
    if SHOT == 3:
        hd = (m['p'][0] + 0.026 * math.cos(D(m['dir'])), m['p'][1] + 0.026 * math.sin(D(m['dir'])), 0.024)
        return (-0.032, -0.186, 0.030), hd, 70, 11.0, hd
    if SHOT == 4:
        return (-0.232, -0.098, 0.046), (0.100, -0.020, 0.075 + 0.006 * u), 70, 5.6, (0.095, -0.035, 0.10)
    if SHOT == 5:
        x = m['p'][0]
        return (x + 0.030, -0.330, 0.030), (x + 0.040, -0.070, 0.020), 50, 3.2, (x + 0.02, m['p'][1], 0.02)
    if SHOT == 6:
        return (0.190, 0.004, 0.058 - 0.004 * u), (0.020, -0.060, 0.044), 60, 5.6, (0.046, -0.050, 0.050)
    if SHOT == 7:
        return (-0.125 + 0.01 * u, -0.300, 0.090), (0.068, -0.030, 0.058), 45, 4.5, (0.03, -0.05, 0.04)
    if SHOT == 8:
        return (0.010 - 0.012 * u, -0.560, 0.120), (0.010, 0.000, 0.060), 35, 5.6, (0.0, -0.07, 0.03)
    if SHOT == 9:
        return (-0.110, -0.083, 0.130), (-0.110, -0.065, 0.0), 50, 16.0, (-0.11, -0.065, 0.002)
    if SHOT == 10:
        return (-0.095, -0.205, 0.032), (0.080, -0.030, 0.090), 60, 6.3, (0.090, -0.025, 0.118)
    if SHOT == 11:
        side = Vector((-CD.y, CD.x, 0))
        p = CRK_P + CD * 0.34 + side * 0.06 + Vector((0, 0, 0.02))  # 11 cm of glass in frame, all of the crack sharp
        return tuple(p), tuple(CRK_P + side * 0.004 * (1 - u)), 85, 16.0, tuple(CRK_P)
    if SHOT == 12:
        return (0.045, -0.300, 0.075), (0.080, -0.030, 0.070), 55, 4.5, (0.09, -0.05, 0.07)
    if SHOT == 13:
        p = Vector(m['p'])
        return (p.x + 0.035, -0.250, 0.034), (p.x - 0.010, p.y, 0.034 + 0.01 * (1 - u)), 50, 3.2, (p.x + 0.02, p.y, 0.025)
    if SHOT == 14:
        return (-0.330 + 0.025 * u, -0.370 + 0.030 * u, 0.075), (-0.020, -0.020, 0.085), 32, 5.6, (-0.08, -0.066, 0.02)


camera(cam)
# ------------------------------------------------------------------ light: the late sun through the window, the room's own light, the storm's flashes
wo = bpy.data.worlds.new('w')
sc.world = wo
wo.use_nodes = True
nt = wo.node_tree
nt.nodes.clear()
bg = nt.nodes.new('ShaderNodeBackground')
env = nt.nodes.new('ShaderNodeTexEnvironment')
env.image = img('kiara_7_late-afternoon')
mp = nt.nodes.new('ShaderNodeMapping')
tc = nt.nodes.new('ShaderNodeTexCoord')
nt.links.new(tc.outputs['Generated'], mp.inputs['Vector'])
mp.inputs['Rotation'].default_value = (0, 0, D(205))
nt.links.new(mp.outputs[0], env.inputs['Vector'])
nt.links.new(env.outputs[0], bg.inputs['Color'])
out = nt.nodes.new('ShaderNodeOutputWorld')
nt.links.new(bg.outputs[0], out.inputs['Surface'])
AFTER = SHOT >= 13
bg.inputs['Strength'].default_value = 0.55 if not AFTER else 0.42
sl = bpy.data.lights.new('sun', 'SUN')
sl.energy = 6.5 if not AFTER else 3.8
sl.color = (1.0, 0.70, 0.42) if not AFTER else (1.0, 0.60, 0.46)
sl.angle = D(0.7)
so = bpy.data.objects.new('sun', sl)
sc.collection.objects.link(so)
so.rotation_euler = Vector((0.34, -0.90, -0.27)).to_track_quat('-Z', 'Y').to_euler()
for o in (
    area(
        'room',
        (-0.30, -0.80, 0.45),
        (0.0, 0.0, 0.03),
        (0.9, 0.6),
        9.0 if not AFTER else 7.0,
        (0.92, 0.95, 1.0) if not AFTER else (0.85, 0.92, 1.0),
    ),
    area('bounce', (0.10, -0.40, -0.02), (0.0, 0.0, 0.04), (0.6, 0.1), 1.6, (1.0, 0.80, 0.60)),
):
    # fill light only: seen in the jar's back wall through its front, its rectangle read as a paper label
    o.visible_glossy = o.visible_transmission = False
if SHOT in (3, 6, 13, 14) and MOU:
    p0, t0 = cam(F0)[:2]
    el = area('eyelight', tuple(Vector(p0) + Vector((-0.02, -0.04, 0.06))), t0, (0.04, 0.04), 0.03, (1, 0.96, 0.92))
    el.visible_transmission = False
EXPO = {2: -0.3, 9: -0.2, 11: -0.4, 12: -0.2}.get(SHOT, 0.0) + (0.25 if AFTER else 0.0)
# ------------------------------------------------------------------ keys for what moves with motion blur, and the per-frame state
for f in range(F0 - 2, F1 + 3):
    p, s = cloud_at(f)
    CL.location = p
    CL.scale = (s,) * 3
    CL.keyframe_insert('location', frame=f)
    CL.keyframe_insert('scale', frame=f)
    rain_frame(f)
    dust_frame(f)
    if MOU:
        st = mst(f)
        if st:
            MOU.place(st, f)
straight()


def on_frame(f):
    storm_frame(f)
    bolt_frame(f)
    jar_water(f)
    crack_frame(f)
    dish_frame(f)
    if 'PUD' in globals():
        pud_frame(f)
    if 'ripple' in M_DWATER:
        M_DWATER.node_tree.nodes[M_DWATER['ripple']].inputs['W'].default_value = f * 0.06
    if MOU:
        st = mst(f)
        if st:
            MOU.set(st)


render_setup(EXPO, on_frame, 0.45, 10)
sc.cycles.volume_step_rate = 0.5
sc.cycles.volume_max_steps = 256
