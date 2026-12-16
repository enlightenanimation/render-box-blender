# ruff: noqa: F401, F821  (read by film.py with exec)
# shots.py: the nine cameras, the rat's body on every frame, the rain round each camera, the lamps and the sky.
# Shots 1 and 2 end before the brakes go on (frame 110), so they are the same in both versions; from shot 3 on every
# camera finds the train, its door and the rat wherever the bake put them.
F_OPEN, F_CLOSE, F_SHUT, F_GO = BK['f_open'], BK['f_close'], BK['f_shut'], BK['f_go']
F_REACH, NEAR = BK['f_reach'], BK['near_door']
RAT = PR['rat']


def heading(f):
    a, b = ratp(f - 2), ratp(f + 2)
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])), math.hypot(b[0] - a[0], b[1] - a[1]) / 4


def watch(f, x):
    """Where the rat looks along the train: the front while it comes in, then the rear door sliding up to it."""
    fr = front(f)
    tgt = fr if fr > x - 0.3 else fr + TR['doors'][-1]
    return 42.0 * math.tanh((tgt - x) / 4.0)


def mst0(f):
    """The rat's state at frame f, in the units mouse.py reads (degrees, millimetres), before its paws."""
    x, y, z, act = ratp(f)
    t = f / 24.0
    s = dict(t=t, sniff=0.5, tail=(12, 2.0, 1.0), breath=11.0, p=(x, y, z))
    if act == 'bun':        # under the bench with its bit of bun; at 32 it hears something and looks up
        s.update(dir=key([(1, 26), (30, 30), (36, 10)], f), sniff=0.9, crouch=3, tail=(10, 1.5, 0.5),
                 pitch=key([(1, -24), (30, -24), (34, 8)], f) + (5 * max(0.0, math.sin(t * 7.0)) if f < 30 else 0),
                 yaw=key([(1, 0), (30, 4), (34, 28)], f), ear=key([(30, 0), (34, 0.6)], f))
    elif act == 'walk':     # out from under the bench and over to the edge
        h, sp = heading(f)
        s.update(dir=key([(40, 10), (46, h)], f) if f < 46 else h, pitch=-4, stretch=2, sniff=0.6)
    elif act == 'wait':     # at the worn place on the edge, watching the train in
        wy = watch(f, x)
        s.update(dir=key([(88, -134), (100, -90)], f), yaw=wy, pitch=key([(90, -6), (110, 4)], f),
                 up=18 * sm(140, 170, f) * (1 - sm(F_OPEN - 30, F_OPEN, f)), ear=sm(135, 160, f) * (1 - sm(250, 300, f)),
                 sniff=0.3 + 0.7 * sm(F_OPEN, F_OPEN + 8, f), tail=(14, 2.5, 2.0))
        if f > F_OPEN - 6:   # the door is open: crouched to go
            s.update(crouch=4 * sm(F_OPEN - 6, F_OPEN + 4, f), stretch=3 * sm(F_OPEN, F_OPEN + 8, f), pitch=8)
    elif act == 'dash':     # along the edge to the door the train stopped at
        s.update(dir=-180, yaw=0, pitch=-6, stretch=3, ear=0.7, sniff=0, tail=(5, 9, 3.5))
    elif act == 'stop':     # too late: at the shut door, up on its hind legs; then it watches the train go
        s.update(dir=key([(F_REACH, -180), (F_REACH + 12, -128), (F_GO + 16, -128), (F_GO + 40, -158)], f),
                 up=30 * sm(F_REACH + 2, F_REACH + 14, f) * (1 - sm(F_GO, F_GO + 18, f)),
                 pitch=key([(F_REACH, 0), (F_REACH + 14, 20), (F_GO + 18, 0), (590, -12)], f),
                 yaw=key([(F_GO, 0), (F_GO + 30, -10)], f), crouch=2 * sm(F_GO + 10, F_GO + 30, f),
                 ear=key([(F_REACH, 0.5), (F_GO + 30, 0.2), (600, 0.4)], f), sniff=key([(F_REACH, 1.0), (F_GO, 0.4), (590, 0.1)], f),
                 breath=key([(F_REACH, 16), (600, 8)], f), tail=(6, 1.0, 0.0))
    elif act == 'jump':     # over the gap and in
        u = sm(F_REACH, F_REACH + RAT['jump_s'] * 24, f)
        s.update(dir=-90, slope=mix(-32, 22, u), stretch=7 * math.sin(math.pi * u), crouch=4 * (1 - u), ear=0.5, sniff=0, tail=(4, 2, 6))
        # the hind legs push it off and trail, the forelegs reach for the floor and take it first
        fore = (key([(0, 2), (0.3, 8), (0.7, 9), (1, 3)], u), 0, key([(0, 0), (0.2, 4), (0.8, 2), (1, 0)], u),
                key([(0, 0), (0.3, -10), (1, 0)], u))
        hind = (key([(0, -4), (0.25, -9), (0.7, -8), (1, 0)], u), 0, key([(0, 0), (0.25, 0.5), (0.6, 4), (1, 0)], u),
                key([(0, 0), (0.3, 25), (0.8, 10), (1, 0)], u))
        s.update(fl=fore, fr=fore, hl=hind, hr=hind)
    else:                   # aboard: it shakes the rain off, turns to the doors, and sits as the train takes it home
        g_ = sm(F_REACH + 14, F_REACH + 18, f) * (1 - sm(F_REACH + 34, F_REACH + 40, f))
        s.update(dir=key([(F_REACH + 12, -90), (F_REACH + 44, -90), (F_REACH + 66, 90)], f),
                 roll=26 * math.sin(t * 62) * g_, crouch=key([(F_REACH + 12, 1), (F_REACH + 70, 3)], f),
                 pitch=key([(F_REACH + 70, 2), (F_GO, 6), (F_GO + 30, -14), (F_GO + 60, -6)], f), sniff=0.6,
                 yaw=8 * math.sin(t * 0.9), breath=key([(F_REACH, 14), (F_GO + 40, 9)], f), tail=(8, 1.2, 0.4))
    return s


HAIR = {1: 60000, 2: 130000, 3: 30000, 4: 130000, 5: 110000, 6: 120000, 7: 100000, 8: 110000, 9: 120000}[SHOT]
if SHOT == 8 and ABOARD:
    HAIR = 0   # the rat is inside, on the floor, out of sight
MOU = Mouse('rat', 2.4, HAIR, 3, (0.22, 0.25, 0.36)) if HAIR else None


def ground(f):
    """Where the rat's paws carry it: aboard and moving, the train carries it, not its paws."""
    s = mst0(f)
    x, y, z, act = ratp(f)
    if act == 'aboard' and f > F_GO:
        x -= front(f) - BK['x_stop']
    return x, y, s['dir'], act != 'jump'


STEP = Steps(ground, A - 3, B + 3, 2.4, 1.0) if MOU else None


def mst(f):
    """The rat's state at frame f with its paws: each one set down and lifted in time with the ground it covers."""
    s = mst0(f)
    return stepping(s, STEP.at(f)) if STEP and ratp(f)[3] != 'jump' else s


# ------------------------------------------------------------------ cameras: position, aim, lens, f-stop, focus point
def rat_at(f, dz=0.05):
    x, y, z, _ = ratp(f)
    return Vector((x, y, z + dz))


def cam_for(f):
    s = SHOT
    if s == 1:  # the platform in the rain; the rat under the bench; far down the line, a headlamp
        u = (f - 1) / 59
        return (-4.0 + 0.6 * u, 3.55, 0.55), (3.0, 0.7, 0.4), 28, 4.0, (BX, BY, 0.15)
    if s == 2:  # down at the rat as it comes to the edge, the lamps of the train growing behind
        return (-1.15, 0.78, 0.16), (0.7, -0.08, 0.16), 40, 2.8, rat_at(f)
    if s == 3:  # beyond the line, low: the train brakes in on the wet rails, the rat a shape on the edge
        return (-11.0, -3.45, 0.06), (8.0, -1.0, 0.25), 45, 4.0, (front(f), -1.5, 0.5)
    if s == 4:  # behind the rat as the carriage slides past it, slowing
        return (1.9, 0.95, 0.3), (-1.2, -0.35, 0.45), 32, 2.8, rat_at(f)
    if s == 5:  # the doors: does one stop in front of it?
        return (-0.3, 2.6, 0.9), (0.0, -0.2, 0.4), 30, 4.0, rat_at(f)
    if s == 6:
        if ABOARD:  # inside: the rat on the floor, the open doors, the rain on the platform
            return (NEAR - 1.5, -2.2, 0.55), (NEAR, -0.35, 0.22), 28, 4.0, rat_at(f)
        return (1.3, 0.55, 0.14), (-10.0, -0.15, 0.4), 50, 5.6, rat_at(f)  # the door far down the platform
    if s == 7:
        if ABOARD:  # outside: the doors close on the warm carriage
            return (-1.6, 2.4, 1.0), (0.1, -0.3, 0.8), 35, 4.0, (0.0, -0.1, 0.8)
        r = rat_at(f)  # alongside the running rat
        return (r.x + 0.9, 1.05, 0.26), (r.x - 0.7, 0.0, 0.12), 35, 4.0, r
    if s == 8:
        if ABOARD:  # the train pulls away from the empty place on the edge
            return (2.8, 0.45, 0.3), (-10.0, -0.6, 0.9), 35, 5.6, (-3.0, -0.1, 0.8)
        return (-12.6, 0.85, 0.2), (-9.6, -0.05, 0.35), 40, 4.0, (NEAR, -0.1, 0.4)  # the doors close as it comes
    if ABOARD:  # riding home: inside with the rat, the station sliding past the windows
        fr = front(f)
        return (fr + TR['doors'][-1] - 1.7, -2.25, 0.5), rat_at(f, 0.06) + Vector((0, 0.3, 0.05)), 30, 4.0, rat_at(f)
    return (-7.5, 1.5, 0.45), (-16.0, -1.3, 0.55), 32, 4.0, rat_at(f)  # alone on the platform as the lamps go out


CAM = camera(cam_for)
CAM.data.clip_end = 400

# ------------------------------------------------------------------ the rain round each camera: (x0, x1, y0, y1, z0, z1, drops)
BOXES = {1: (-5, 14, -4, 4.4, -1.2, 5.5, 22000), 2: (-2, 10, -3, 2.5, -1.2, 3.5, 12000), 3: (-12, 14, -5, 1, -1.2, 4, 22000),
         4: (-6, 2.5, -0.3, 2.2, 0, 3.5, 9000), 5: (-2.5, 2.5, -0.3, 2.8, 0, 3.5, 7000)}
BOXES0 = {6: (NEAR - 3, NEAR + 3, 0, 3, 0, 4, 5000), 7: (-3, 3, -0.3, 2.6, 0, 4, 7000), 8: (-14, 4, -0.5, 2.5, 0, 3.5, 12000),
          9: (-45, -6, 0, 3.5, 0, 4, 20000)}
BOXES1 = {6: (-12, 2, -0.5, 1.5, 0, 3, 9000), 7: (-9, 1, -0.2, 1.8, 0, 3, 9000), 8: (-13, -6, -0.3, 1.5, 0, 3, 6000),
          9: (-18, -6, -3, 2.5, -1.2, 4, 14000)}
BXR = BOXES.get(SHOT) or (BOXES0 if ABOARD else BOXES1)[SHOT]
RNG = np.random.default_rng(100 + SHOT)
NR = BXR[6]
RX = RNG.uniform(BXR[0], BXR[1], NR)
RY = RNG.uniform(BXR[2], BXR[3], NR)
RTOP = BXR[5] + RNG.uniform(0, 0.5, NR)
RPH = RNG.random(NR)
RSP = RNG.uniform(6.2, 7.8, NR)
RLEN = 0.17
SLANT = np.array([0.13, 0.04, 1.0]) / np.linalg.norm([0.13, 0.04, 1.0])
RAIN = rain_mesh(NR)


def rain_set(f):
    t = f / 24.0
    fr = front(f)
    on_plat = (RY > 0) & (RX > X0) & (RX < X1)
    under = (RY < -0.05) & (RY > -2.95) & (RX > fr) & (RX < fr + LEN)
    bot = np.where(under, 2.5, np.where(on_plat, 0.0, -1.2))
    H = np.maximum(RTOP - bot, 0.05)
    d = np.mod(t * RSP + RPH * 9.0, H)
    pb = np.stack([RX - SLANT[0] * d / SLANT[2], RY - SLANT[1] * d / SLANT[2], RTOP - d], 1)
    pt = pb + SLANT * RLEN
    cam = np.array(CAM.matrix_world.translation)
    v = pb - cam
    sd = np.cross(SLANT, v)
    sd /= np.maximum(np.linalg.norm(sd, axis=1), 1e-9)[:, None]
    w = (0.0011 + 0.0004 * np.linalg.norm(v, axis=1) / 10)[:, None] * sd
    q = np.stack([pb - w, pb + w, pt + w, pt - w], 1)
    RAIN.data.vertices.foreach_set('co', q.astype(np.float32).ravel())
    RAIN.data.update()


# ------------------------------------------------------------------ the lamps (out at midnight) and the night sky
OFF = PR['lamps_off']


def lamps(f):
    on = 1.0 if f < OFF else (0.0 if f > OFF + 5 else (0.35 if f in (OFF + 1, OFF + 3) else (1.0 if f == OFF + 2 else 0.0)))
    for lt in LAMPS:
        lt.energy = 160 * on
        lt.keyframe_insert('energy', frame=f)
    for b_ in BULB:
        b_.default_value = 40.0 * on
        b_.keyframe_insert('default_value', frame=f)
    if 'WBG' in globals():   # the hall's own lights go with them: the sky falls to a glow
        WBG.inputs['Strength'].default_value = PR.get('sky', 0.3) * (0.25 + 0.75 * on)
        WBG.inputs['Strength'].keyframe_insert('default_value', frame=f)


w_ = bpy.data.worlds.new('sky')
sc.world = w_
w_.use_nodes = True
wg = Gr(w_.node_tree)
wmap = wg.n('ShaderNodeMapping', Vector=wg.n('ShaderNodeTexCoord').outputs['Generated'], Rotation=(0, 0, D(PR.get('sky_turn', 140))))
env = wg.n('ShaderNodeTexEnvironment', {'image': img('dresden_station_night')}, Vector=wmap.outputs[0])
WBG = wg.n('ShaderNodeBackground', Color=env.outputs[0], Strength=PR.get('sky', 0.3))
wg.n('ShaderNodeOutputWorld', Surface=WBG.outputs[0])

for f in range(F0 - 2, F1 + 3):
    train_at(f)
    lamps(f)
    if MOU:
        MOU.place(mst(f), f)
straight()


def on_frame(f):
    rain_set(f)
    if MOU:
        MOU.set(mst(f))


render_setup(PR.get('exposure', 0.8), on_frame, 0.4, 10)
