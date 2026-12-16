# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# shots.py: the eleven cameras (the ones on the boat follow the bake, so the edit moves them too), the mud and the water
# under each shot, the passing ship, the sky and the sun where they stood that day.
SH = BK['ship']
WV = PR['wave']


def gz(x, y, up):
    return Vector((x, y, Hs(x, y) + up))


def wz(x, y, up, f):
    return Vector((x, y, max(Hs(x, y), level(f)) + up))


def boatc(f, up=0.25):
    return Vector((bk_b('x', f), 0.0, bk_b('z', f) + up))


def sun_at(f):
    i = min(NB - 2, max(0, int(f) - 1))
    u = min(1.0, max(0.0, f - 1 - i))
    az = BK['sun'][i][0] + (BK['sun'][i + 1][0] - BK['sun'][i][0]) * u
    el = BK['sun'][i][1] + (BK['sun'][i + 1][1] - BK['sun'][i][1]) * u
    return az, el


def toward_sun(f):
    az, el = sun_at(f)
    a, e = math.radians(az), math.radians(el)
    return Vector((-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def ship_y(f):
    return SH[min(NB - 1, max(0, int(f) - 1))] if SH else PR['ship']['y0'] + PR['ship']['speed'] * (f - PR['ship']['f0'])


def cam_for(f):
    """Each shot: (camera, aim, lens mm, f-stop, focus point)."""
    if SHOT == 1:  # dawn: the boat on the bank, the flat, the water a far line
        p = gz(-5.7 + 0.6 * sm(A, B, f), 3.3, 1.15)
        return p, Vector((16.0, -3.2, 1.9)), 28, 8.0, boatc(f, 0.3)
    if SHOT == 2:  # close: inside it, the oars, the thwarts; the bucket on the bank
        p = gz(1.0 - 0.3 * sm(A, B, f), 2.05, 0.45)
        return p, Vector((0.05, 0.15, 2.72)), 50, 3.2, Vector((0.35, 0.4, 2.72))
    if SHOT == 3:  # the flood: two and a half hours of water across the flat
        p = gz(-7.5, 5.5, 2.6)
        return p, Vector((20.0, -3.0, 1.6)), 24, 8.0, Vector((6.0, 0.0, 2.2))
    if SHOT == 4:  # low on the mud: the edge creeps in over the ripples and runs under the lens
        p = Vector((1.05, 1.0, Hs(1.05, 1.0) + 0.13))
        e = max(2.2, bk('edge', f))
        return p, Vector((9.0, -0.4, 2.33)), 30, 5.6, Vector((e, 0.6, level(f)))
    if SHOT == 5:  # the water reaches the boat and runs round its keel
        p = gz(2.1, 1.7, 0.30)
        return p, Vector((0.5, 0.15, 2.52)), 40, 4.0, Vector((0.8, 0.3, 2.5))
    if SHOT == 6:  # the high: the water stands round it, and it does not move
        p = Vector((0.6, 4.6, 3.05))
        return p, Vector((0.1, 0.0, 2.62)), 45, 5.6, boatc(f, 0.25)
    if SHOT == 7:  # a ship in the channel
        p = gz(-3.0, 6.0, 1.7)
        t = Vector((PR['ship']['x'], ship_y(f), level(f) + 7.0))
        return p, t, 100, 5.6, t
    if SHOT == 8:  # its wake, running in across the shallows to the lens
        p = Vector((-0.35, 2.3, level(f) + 0.16))
        c = BK['crest'][min(NB - 1, max(0, int(f) - 1))]
        fo = Vector((max(1.0, c if c is not None else 4.0), 1.0, level(f)))
        return p, Vector((12.0, -1.5, 2.55)), 28, 8.0, fo
    if SHOT == 9:  # the lift: it rights itself and the backwash takes it off the bank
        b = smooth(lambda g: boatc(g, 0.25), f, 5)
        p = Vector((1.9 + 0.35 * (b.x - bk_b('x', A)), 3.9, 3.05))
        return p, b, 40, 5.6, b
    if SHOT == 10:  # the ebb: six and a half hours of water going out
        p = gz(-6.5, 4.5, 3.4)
        return p, Vector((28.0, -1.5, 0.6)), 24, 8.0, Vector((12.0, 0.0, 1.5))
    if SHOT == 11:  # dusk, into the low sun: wherever the boat is now
        b = smooth(lambda g: boatc(g, 0.25), f, 6)
        s = toward_sun(f)
        s = Vector((s.x, s.y, 0)).normalized()
        q = Vector((-s.y, s.x, 0))
        p = b - s * 7.5 + q * 1.4
        p = Vector((p.x, p.y, max(Hs(p.x, p.y), level(f)) + 1.05))
        return p, b + s * 12.0 + Vector((0, 0, 0.25)), 35, 5.6, b


def smooth(fn, f, w=4):
    return sum((fn(f + k) for k in range(-w, w + 1)), Vector()) / (2 * w + 1)


CAM = camera(cam_for)
CAM.data.clip_end = 6000.0
# ------------------------------------------------------------------ the mud under this shot: fine where the lens looks, coarse to the horizon
pts = [Vector(cam_for(f)[0]) for f in range(A, B + 1, 4)] + [Vector(cam_for(f)[1]) for f in range(A, B + 1, 4)]
pts += [boatc(f) for f in range(A, B + 1, 4)]
xs, ys = [p.x for p in pts], [p.y for p in pts]
x0, x1, y0, y1 = min(xs) - 1.0, max(xs) + 1.0, min(ys) - 1.0, max(ys) + 1.0
st = max(0.006, math.sqrt((x1 - x0) * (y1 - y0) / 260000))


def axis(lo, hi, a, b, s):
    return np.unique(
        np.concatenate([a - (a - lo) * np.linspace(0, 1, 90) ** 2.4, np.arange(a, b, s), b + (hi - b) * np.linspace(0, 1, 90) ** 2.4])
    )


ax_, ay_ = axis(-400, 3000, x0, x1, st), axis(-1500, 1500, y0, y1, st)
X, Y = np.meshgrid(ax_, ay_, indexing='ij')
Z = H(X, Y)
n, k = X.shape
i_ = np.arange(n * k).reshape(n, k)
fs = np.stack([i_[:-1, :-1], i_[1:, :-1], i_[1:, 1:], i_[:-1, 1:]], -1).reshape(-1, 4)
me = bpy.data.meshes.new('ground')
me.from_pydata(np.stack([X, Y, Z], -1).reshape(-1, 3).tolist(), [], fs.tolist())
me.shade_smooth()
put('ground', me, m=M_GROUND)
print('NOTE ground', n, k, 'step', round(st, 4), flush=True)
# ------------------------------------------------------------------ the water: a closed body, its top set every frame from the bake
NV = n * k
WX, WY, GZ = X.ravel(), Y.ravel(), Z.ravel()
top = np.stack([WX, WY, np.full(NV, level(F0))], -1)
bot = np.stack([WX, WY, np.full(NV, -8.0)], -1)
rim = np.concatenate([i_[:, 0], i_[-1, 1:], i_[::-1, -1][1:], i_[0, ::-1][1:-1]])
sides = [(int(a), int(a) + NV, int(b) + NV, int(b)) for a, b in zip(rim, np.roll(rim, -1))]
wfs = np.concatenate([fs, fs[:, ::-1] + NV]).tolist() + sides
me = bpy.data.meshes.new('water')
me.from_pydata(np.concatenate([top, bot]).tolist(), [], wfs)
me.attributes.new('foam', 'FLOAT', 'POINT')
WATER = put('water', me, m=M_WATER)
FADE = np.exp(-((WY / 60.0) ** 2))


def wave(f):
    """The wake's crest and height on a frame that may have a fraction, or None."""
    i = min(NB - 2, max(0, int(f) - 1))
    a, b = BK['crest'][i], BK['crest'][i + 1]
    if a is None or b is None:
        return None
    u = f - 1 - i
    return a + (b - a) * u, BK['amp'][i] + (BK['amp'][i + 1] - BK['amp'][i]) * u


def wset(fr):
    L = level(fr)
    z = np.full(NV, L)
    foam = np.zeros(NV)
    w = wave(fr)
    if w is not None:
        u = (WX + 0.22 * WY - w[0]) / WV['width']
        s = w[1] * (np.exp(-u * u) - 0.35 * np.exp(-((u - 1.6) ** 2)) + 0.4 * np.exp(-((u - 3.4) ** 2))) * FADE
        z += s
        d = np.maximum(z - GZ, 0.0)
        front = np.exp(-(((u + 0.12) / 0.16) ** 2)) + 0.25 * np.exp(-(((u - 0.25) / 0.3) ** 2))  # a thin breaking line on the front, a little froth behind
        foam = np.clip(front, 0, 1) * np.clip((s - 0.3 * d) / 0.04, 0, 1) * np.clip(s / 0.04, 0, 1) * (d > 0.004)
    loc, q = boat_tr(fr)
    near = np.nonzero((WX - loc.x) ** 2 + (WY - loc.y) ** 2 < 2.6**2)[0]
    if len(near):
        r = np.array(q.to_matrix())
        lp = (np.stack([WX[near] - loc.x, WY[near] - loc.y, z[near] - loc.z], -1)) @ r
        ux = np.clip(lp[:, 0] / HL, -1, 1)
        half = np.where(ux >= 0, HB * np.cos(np.clip(ux, 0, 1) * math.pi / 2) ** 0.75, HB * (1 - 0.45 * np.clip(-ux, 0, 1) ** 2.2))
        inside = (np.abs(lp[:, 0]) < HL * 0.985) & (np.abs(lp[:, 1]) < half - 0.012)
        keel = float((np.array(q.to_matrix()) @ HULLPTS.T)[2].min()) + loc.z
        z[near[inside]] = np.minimum(z[near[inside]], keel - 0.12)
    me = WATER.data
    co = np.empty(2 * NV * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    co[:NV, 2] = z
    me.vertices.foreach_set('co', co.ravel())
    me.attributes['foam'].data.foreach_set('value', np.concatenate([foam, np.zeros(NV)]).astype(np.float32))
    me.update()


def wh(s, dg=None):
    wset(s.frame_current + s.frame_subframe)


bpy.app.handlers.frame_change_pre.append(wh)
# ------------------------------------------------------------------ the ship, in the shots that can see it, when there is one
if SH and SHOT in (7, 8, 9):
    SHIP = prop('dutch_ship_medium', (0, 0, 0), 0.0, 1.0)

    def ship_tr(f):
        return (Vector((PR['ship']['x'], ship_y(f), level(f) + PR['ship']['z'])),
                Euler((D(1.2 * math.sin(0.07 * f)), D(0.6 * math.sin(0.05 * f + 1)), D(90))).to_quaternion())

    keyed(SHIP, ship_tr)
# ------------------------------------------------------------------ the sun where it stood, and the three skies of the day
l = bpy.data.lights.new('sun', 'SUN')
l.angle = D(0.6)
SUN = bpy.data.objects.new('sun', l)
sc.collection.objects.link(SUN)
for f in range(F0 - 2, F1 + 3):
    ts = toward_sun(f)
    el = sun_at(f)[1]
    SUN.rotation_euler = (-ts).to_track_quat('-Z', 'Y').to_euler()
    l.energy = PR['sun_power'] * float(ss((el + 1.0) / 9.0))
    w = float(ss((el - 1.0) / 18.0))
    l.color = (1.0, 0.56 + 0.39 * w, 0.32 + 0.56 * w)
    SUN.keyframe_insert('rotation_euler', frame=f)
    l.keyframe_insert('energy', frame=f)
    l.keyframe_insert('color', frame=f)


def sky_sun(name):
    """The sun's direction in a sky photograph (the brightest point of its upper half), as an angle about z."""
    hd = img(name)
    W_, H_ = hd.size
    px = np.empty(W_ * H_ * 4, np.float32)
    hd.pixels.foreach_get(px)
    px = px.reshape(H_, W_, 4)
    lum = px[:, :, :3].sum(2)
    up = lum[H_ // 2 + 2:]
    j, i = np.unravel_index(int(np.argmax(up)), up.shape)
    return hd, (0.5 - i / W_) * math.tau, float(up.mean())


w = sc.world
w.use_nodes = True
g = Gr(w.node_tree)
gen = g.n('ShaderNodeTexCoord').outputs['Generated']
SKIES = []
for nm_ in ('qwantani_dawn_puresky', 'qwantani_mid_morning_puresky', 'qwantani_dusk_1_puresky'):
    hd, az_h, mean = sky_sun(nm_)
    mp = g.n('ShaderNodeMapping', Vector=gen)
    env = g.n('ShaderNodeTexEnvironment', {'image': hd}, _0=mp.outputs[0]).outputs[0]
    SKIES.append((mp, az_h, mean, env))
    print('NOTE sky', nm_, 'sun at', round(math.degrees(az_h), 1), 'mean', round(mean, 4), flush=True)
mixa = g.n('ShaderNodeMixRGB', _1=SKIES[0][3], _2=SKIES[1][3])
mixb = g.n('ShaderNodeMixRGB', _1=mixa.outputs[0], _2=SKIES[2][3])
bg = g.n('ShaderNodeBackground', Color=mixb.outputs[0], Strength=1.0)
g.n('ShaderNodeOutputWorld', Surface=bg.outputs[0])
REF = SKIES[1][2]
for f in range(F0 - 2, F1 + 3):
    ts = toward_sun(f)
    ang = math.atan2(ts.y, ts.x)
    for mp, az_h, mean, env in SKIES:
        mp.inputs['Rotation'].default_value = (0, 0, az_h - ang)
        mp.inputs['Rotation'].keyframe_insert('default_value', frame=f)
    t = bk('clock', f)
    mixa.inputs[0].default_value = float(ss((t - 470.0) / 60.0))
    mixb.inputs[0].default_value = float(ss((t - 900.0) / 90.0))
    for sk in (mixa, mixb):
        sk.inputs[0].keyframe_insert('default_value', frame=f)
    k = [1 - mixa.inputs[0].default_value, mixa.inputs[0].default_value]
    k = [k[0] * (1 - mixb.inputs[0].default_value), k[1] * (1 - mixb.inputs[0].default_value), mixb.inputs[0].default_value]
    bg.inputs['Strength'].default_value = PR['sky'] * sum(kk * REF / sk_[2] for kk, sk_ in zip(k, SKIES)) ** 0.7
    bg.inputs['Strength'].keyframe_insert('default_value', frame=f)
def expo(f):
    """The exposure follows the hour: darker at dawn and dusk, so the low light stays low."""
    t = bk('clock', f)
    return PR['exposure'] + PR['dawn'] * (1 - float(ss((t - 425.0) / 60.0))) + PR['dusk'] * float(ss((t - 900.0) / 100.0))


def eh(s, dg=None):
    s.view_settings.exposure = expo(s.frame_current + s.frame_subframe)


bpy.app.handlers.frame_change_pre.append(eh)
render_setup(PR['exposure'], shutter=0.5, bounces=8)
straight()
