# ruff: noqa: F401, F821  (read by film.py with exec)
# shots.py: the eleven cameras, each finding the seed wherever the bake put it; the sun at the film's hour of the day
# (a June day at 48 degrees north), the courtyard sky turned to match it; and everything that changes from frame to
# frame: the seed, the old clock, the new plant, the puddle.
REL = PR['seed']['seed_detach_frame']


def tube(name, n, seg, m):
    vs = [(0, 0, 0)] * (n * seg)
    fs = [(i * seg + k, i * seg + (k + 1) % seg, (i + 1) * seg + (k + 1) % seg, (i + 1) * seg + k) for i in range(n - 1) for k in range(seg)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    return put(name, me, m=m)


def tube_set(o, pts, rad):
    n = len(pts)
    seg = len(o.data.vertices) // n
    out = []
    up = Vector((0.31, 0.17, 0.93))
    for i, p in enumerate(pts):
        t = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
        x = t.cross(up).normalized()
        y = t.cross(x)
        r = rad[i] if isinstance(rad, (list, tuple)) else rad
        for k in range(seg):
            a = math.tau * k / seg
            out.append(p + (x * math.cos(a) + y * math.sin(a)) * r)
    o.data.vertices.foreach_set('co', np.array(out, np.float32).ravel())
    o.data.update()


OLD_STALK = tube('oldstalk', 12, 8, M_STALK)


def hero_pose(f):
    """Where the seed we follow is, how it is turned, and how open its parachute is."""
    c, R = old_head(f)
    slot_dir = R @ HERO_SLOT
    if f <= REL:
        return axis_to(slot_dir), c + slot_dir * CLOCK_R0, 0.42
    p = path(f)
    if f < LAND or LAND == 9999:
        u = sm(REL, REL + 12, f)
        wob = Matrix.Rotation(0.14 * math.sin(f * 0.21) * u, 3, 'X') @ Matrix.Rotation(0.1 * math.sin(f * 0.17 + 1) * u, 3, 'Y')
        d = slot_dir.lerp(Vector((0, 0, 1)), u).normalized()
        Rm = Matrix.Rotation(bk('yaw', f), 3, 'Z') @ wob @ axis_to(d)
        return Rm, p, mix(0.42, 1.0, sm(REL, REL + 8, f))
    dd = days(f)
    if WHERE == 'soil':
        lean = Matrix.Rotation(0.35, 3, 'X') @ Matrix.Rotation(-0.2, 3, 'Y')
        Rm = Matrix.Rotation(bk('yaw', LAND), 3, 'Z') @ lean
        p = Vector((p.x, p.y, mix(0.004, -0.003, logi(dd, 0.4, 2.0))))
        return Rm, p, mix(1.0, 0.12, logi(dd, 0.25, 1.3))
    # on the water, then on the stone as the puddle dries away under it
    lie = logi(dd, 1.2, 2.2)
    Rm = Matrix.Rotation(bk('yaw', LAND), 3, 'Z') @ Matrix.Rotation(mix(0.3, 1.25, lie), 3, 'X')
    p = Vector((p.x + 0.004 * sm(LAND, LAND + 40, f), p.y, mix(PR['water_z'] + 0.003, slab_top(p.x, p.y) + 0.0016, lie)))
    return Rm, p, mix(1.0, 0.55, logi(dd, 0.2, 1.5))


GONE_ORDER = list(range(CLOCK_N))
random.Random(7).shuffle(GONE_ORDER)


def update(f):
    # the old clock: the breeze leans it; over the days its other seeds go too
    c, R = old_head(f)
    nd = int(CLOCK_N * logi(days(f), 0.3, 3.0))
    gone = set(GONE_ORDER[:nd])
    CLOCK.set(clock_poses(c, R, HDIRS, 0.42, gone))
    RECEPT.location = c
    RECEPT.rotation_euler = R.to_euler()
    tube_set(OLD_STALK, old_stalk(f), [0.0019 - 0.0006 * k / 11 for k in range(12)])
    # the seed
    Rm, p, o = hero_pose(f)
    hide_chute = WHERE == 'soil' and f >= LAND and days(f) > 2.0
    if hide_chute:
        HERO.set([(Rm, (p.x, p.y, -50), o)])
        HERO.ac.data.position_data.foreach_set('vector', np.array(seed_pts(Rm, p, o)[2], np.float32).ravel())
        HERO.ac.hide_render = days(f) > 3.2
    else:
        HERO.set([(Rm, p, o)])
    water_set(f)
    wet_slabs(f)
    if NEW:
        grow(f)


def head_h(d):
    """How tall the new flower stalk stands on day d: up for the flower, up again for the clock."""
    return 0.085 * logi(d, 25.0, 27.0) + 0.105 * logi(d, 32.2, 35.0)


def grow(f):
    """The new plant on day d: seed leaves, true leaves, the rosette, the stalk, the flower, the clock."""
    d = days(f)
    root = NEW['root']
    root.hide_render = False
    g_cot = logi(d, 2.3, 4.6) * (1 - logi(d, 11, 15))
    hyp = 0.003 * logi(d, 2.3, 3.6)
    op = logi(d, 3.0, 4.6)
    for k, o in enumerate(NEW['cot']):
        o.hide_render = g_cot < 0.02
        o.scale = (max(g_cot, 0.01),) * 3
        el = mix(1.35, 0.35, op)
        o.location = (0, 0, hyp * g_cot)
        o.rotation_euler = Euler((0, -el, k * math.pi + 0.6), 'XYZ')
    rs = logi(d, 4.0, 24.0)  # the true leaves: the rosette, from a centimetre across on day 5 to full size
    NEW['ros'].hide_render = rs < 0.004
    s = 0.05 + 0.95 * rs
    NEW['ros'].scale = (s, s, s * (0.7 + 0.3 * rs))
    NEW['ros'].rotation_euler = (0, 0, 0.4 + 0.3 * rs)
    # the flower stalk and its head
    h = head_h(d)
    head_on = d > 25.0
    sw = sway(f, 0.6 if d < 34 else 1.0, 1.7)
    base = Vector((L.x, L.y, 0.002))
    top = base + sw @ Vector((0.0, 0.0, max(h, 0.002)))
    if NEW['stalk'] is None:
        NEW['stalk'] = tube('newstalk', 10, 8, M_STALK)
    pts = [base.lerp(top, k / 9) + Vector((math.sin(math.pi * k / 9) * 0.004 * h / 0.19, 0, 0)) for k in range(10)]
    NEW['stalk'].hide_render = not head_on
    tube_set(NEW['stalk'], pts, [0.0017 - 0.0004 * k / 9 for k in range(10)])
    tilt = sw @ Matrix.Rotation(0.18 * logi(d, 27.5, 30.0) * (1 - logi(d, 30.5, 31.5)), 3, 'X').inverted()  # it turns to the sun
    size = mix(0.55, 1.0, logi(d, 25.0, 27.5))
    fo = logi(d, 27.0, 28.6) * (1 - logi(d, 31.0, 32.2))
    show_fl = 25.0 < d < 32.6
    NEW['flower'].hide_render = not show_fl
    if show_fl:
        NEW['flower'].data.vertices.foreach_set('co', np.array(flower_pts(top, tilt, fo, size), np.float32).ravel())
        NEW['flower'].data.update()
    closed = 1.0 - max(fo, logi(d, 34.2, 34.8))  # shut tight between the flower and the clock
    vs, fs = bract_mesh(top, tilt, closed, size)
    bm_ = NEW['bracts'].data
    if not len(bm_.vertices):
        bm_.from_pydata(vs, [], fs)
        bm_.shade_smooth()
    else:
        bm_.vertices.foreach_set('co', np.array(vs, np.float32).ravel())
        bm_.update()
    NEW['bracts'].hide_render = not head_on
    co = logi(d, 34.4, 35.6)  # the clock opens
    show_ck = d > 34.4
    NEW['recept'].hide_render = not show_ck
    NEW['recept'].location = top
    NEW['recept'].rotation_euler = tilt.to_euler()
    if show_ck:
        dirs = [Vector((0, 0, 1)).lerp(dd, mix(0.5, 1.0, co)).normalized() for dd in HDIRS]
        poses = clock_poses(top, tilt, dirs, mix(0.15, 0.42, co))
        out = []
        for i, (Rm, t, o) in enumerate(poses):
            t0 = 585 + (GONE_ORDER.index(i) * 0.31) + 6 * math.sin(i * 1.7)
            if f > t0 and t is not None:  # the evening breeze takes it
                s_ = (f - t0) / 24.0
                u = sm(0, 0.6, s_)
                vel = Vector((0.34 + 0.08 * math.sin(i), -0.10 + 0.06 * math.cos(i * 1.3), 0.10 + 0.05 * math.sin(i * 2.1)))
                p_ = t + vel * s_ + Vector((0.01 * math.sin(3 * s_ + i), 0.01 * math.cos(2.3 * s_ + i), 0.012 * math.sin(1.7 * s_ + i * 0.7)))
                up_ = (tilt @ HDIRS[i]).lerp(Vector((0, 0, 1)), u).normalized()
                Rm = Matrix.Rotation(s_ * 1.1 + i, 3, 'Z') @ axis_to(up_)
                out.append((Rm, p_, mix(0.42, 1.0, u)))
            else:
                out.append((Rm, t, o))
        NEW['clock'].set(out)
    else:
        NEW['clock'].set([(None, None, None)] * CLOCK_N)


# ------------------------------------------------------------------ cameras
def cam_for(f):
    s = SHOT
    if s == 1:  # the courtyard in the morning: the old clock by the wall, the puddle catching the sky
        u = (f - 1) / 83  # low along the wall, into the morning sun: the clock backlit at left, the puddle bright beyond
        return (-2.0 + 0.15 * u, -1.9 + 0.05 * u, 0.35), (3.0, 0.0, 0.17), 28, 8.0, HEAD
    if s == 2:  # close on the clock; one seed lifts away
        return HEAD + Vector((0.05, -0.165, 0.018)), HEAD + Vector((0.012, 0.0, 0.004)), 90, 4.5, HEAD
    if s == 3:  # alongside the seed as it rides the air
        t = path(f)
        a = 0.35 + 0.0035 * (f - 133)
        off = Vector((-0.2 * math.sin(a), -0.2 * math.cos(a), 0.018))
        return t + off, t + Vector((0, 0, 0.004)), 100, 11.0, t + Vector((0, 0, 0.004))
    if s == 4:  # low over the puddle: the seed comes down to meet its own reflection
        t = path(f)  # from beside the puddle: the camera tips down with the seed until it hangs over its reflection
        aim = t.lerp(Vector((t.x, t.y, PR['water_z'])), 0.5 * (1 - sm(0.12, 0.4, t.z)))
        return (2.95, -1.52, 0.075), aim, mix(100, 60, sm(217, 264, f)), 5.6, t
    if s == 5:  # the gust (or none)
        t = path(f)  # alongside it, low over the stones; in close once it is down
        k = sm(LAND, LAND + 10, f) if LAND < 9999 else 0.0
        o = Vector((-0.12, -0.52, 0.065)).lerp(Vector((-0.06, -0.24, 0.035)), k)
        return Vector((t.x + o.x, t.y + o.y, o.z)), t + Vector((0, 0, 0.01)), 85, 8.0, t
    t = Vector(BK['path'][-1])
    if not GROW:  # without the gust: the seed where the puddle dries, and the crack, which stays empty
        t = Vector((JX, t.y, 0.0)) if s in (7, 8, 9, 10) else Vector((t.x + 0.004, t.y, slab_top(t.x, t.y) + 0.002))
    if s == 6:  # where it came down, days passing
        return t + Vector((-0.07, -0.13, 0.05)), t + Vector((0, 0, 0.003)), 100, 11.0, t + Vector((0, 0, 0.003))
    if s == 7:
        return t + Vector((0.08, -0.12, 0.06)), t + Vector((0, 0, 0.006)), 100, 11.0, t + Vector((0, 0, 0.006))
    if s == 8:
        return t + Vector((-0.1, -0.21, 0.22)), t + Vector((0, 0, 0.004)), 45, 6.3, t
    hz = 0.075 if GROW else 0.004
    if s == 9:
        return t + Vector((0.05, -0.32, 0.07 if GROW else 0.03)), t + Vector((0, 0, hz)), 85, 4.5, t + Vector((0, 0, hz))
    hz = head_h(days(f)) + 0.012 if GROW else 0.004
    if s == 10:
        return t + Vector((-0.04, -0.31, 0.75 * hz if GROW else 0.035)), t + Vector((0, 0, hz)), 85, 4.5, t + Vector((0, 0, hz))
    hz = 0.19 if GROW else 0.004
    u = (f - 577) / 47
    if not GROW:  # evening, and the seed still lies where the puddle dried
        return t + Vector((0.1 - 0.01 * u, -0.12, 0.03)), t + Vector((0, 0, 0.002)), 100, 11.0, t + Vector((0, 0, 0.002))
    return t + Vector((0.44 - 0.04 * u, -0.2, 0.09 if GROW else 0.05)), t + Vector((-0.12, 0.0, hz)), 50, 3.5, t + Vector((0, 0, hz))


def smooth(fn, k=3):
    def g(f):
        acc = [Vector(), Vector(), 0.0, 0.0, Vector()]
        n = 0
        for d in range(-k, k + 1):
            ff = min(max(f + d, A), B)
            p, t_, lens, st, fo = fn(ff)
            acc[0] += Vector(p)
            acc[1] += Vector(t_)
            acc[2] += lens
            acc[3] += st
            acc[4] += Vector(fo)
            n += 1
        return acc[0] / n, acc[1] / n, acc[2] / n, acc[3] / n, acc[4] / n
    return g


CAM = camera(smooth(cam_for) if SHOT in (3, 4, 5) else cam_for)
CAM.data.clip_end = 400

# ------------------------------------------------------------------ the sun and the sky
LAT, DEC = math.radians(48.0), math.radians(23.3)


def sun_at(hr):
    """Elevation and compass bearing (radians) of the sun at solar hour hr of a June day at 48 degrees north."""
    h = math.radians(15.0 * ((hr % 24.0) - 12.0))
    el = math.asin(math.sin(LAT) * math.sin(DEC) + math.cos(LAT) * math.cos(DEC) * math.cos(h))
    az = math.atan2(math.sin(h), math.cos(h) * math.sin(LAT) - math.tan(DEC) * math.cos(LAT)) + math.pi
    return el, az


sun = bpy.data.lights.new('sun', 'SUN')
sun.angle = math.radians(0.6)
SUN = bpy.data.objects.new('sun', sun)
sc.collection.objects.link(SUN)
w_ = bpy.data.worlds.new('sky')
sc.world = w_
w_.use_nodes = True
wg = Gr(w_.node_tree)
sky = img('courtyard')
px = np.empty(sky.size[0] * sky.size[1] * 4, np.float32)
sky.pixels.foreach_get(px)
px = px.reshape(sky.size[1], sky.size[0], 4)
lum = px[..., :3].sum(2)[sky.size[1] // 2 + 2:]   # the upper half (rows run bottom up): the sky, not the ground
iy, ix = np.unravel_index(int(np.argmax(lum)), lum.shape)
SKY_AZ = (0.5 - ix / sky.size[0]) * math.tau   # where the sky's own sun is, so the sky can be turned to agree with ours
print('NOTE sky sun at', round(math.degrees(SKY_AZ), 1), flush=True)
wtc = wg.n('ShaderNodeTexCoord').outputs['Generated']
wmap = wg.n('ShaderNodeMapping', Vector=wtc)
env = wg.n('ShaderNodeTexEnvironment', {'image': sky}, Vector=wmap.outputs[0])
night = wg.n('ShaderNodeRGB')
night.outputs[0].default_value = (0.03, 0.045, 0.085, 1)
mixn = wg.n('ShaderNodeMixRGB', Fac=0.0, Color1=env.outputs[0], Color2=night.outputs[0])
bg = wg.n('ShaderNodeBackground', Color=mixn.outputs[0], Strength=0.7)
wg.n('ShaderNodeOutputWorld', Surface=bg.outputs[0])


def light(f):
    hr = bk('hour', f)
    el, az = sun_at(hr)
    d = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    SUN.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    day = sm(-0.06, 0.08, el)
    sun.energy = 4.2 * day * sm(-0.02, 0.2, el) ** 0.5
    warm = 1 - sm(0.05, 0.45, el)
    sun.color = (1.0, 1.0 - 0.18 * warm, 1.0 - 0.42 * warm)
    # turn the sky so its brightest spot stands where our sun does
    wmap.inputs['Rotation'].default_value = (0, 0, SKY_AZ - math.atan2(d.y, d.x))
    mixn.inputs['Fac'].default_value = 1 - day
    bg.inputs['Strength'].default_value = mix(0.5, 0.75, day)
    for x_, k in ((SUN, 'rotation_euler'),):
        x_.keyframe_insert(k, frame=f)
    sun.keyframe_insert('energy', frame=f)
    sun.keyframe_insert('color', frame=f)
    wmap.inputs['Rotation'].keyframe_insert('default_value', frame=f)
    mixn.inputs['Fac'].keyframe_insert('default_value', frame=f)
    bg.inputs['Strength'].keyframe_insert('default_value', frame=f)


for f in range(F0 - 2, F1 + 3):
    light(f)
update(F0)
render_setup(0.0, update, shutter=0.4, bounces=8)
sc.render.use_motion_blur = False  # what moves here is set frame by frame, so blur would smear only the camera's track
straight()
