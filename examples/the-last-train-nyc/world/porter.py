# ruff: noqa: F401, F821, E501  (read into film.py with exec, after dress.py)
# porter.py: the night porter, seen only from a rat's height. Rubber boots from the kit, work trousers tucked into
# them, the hem of a hi-vis vest, a gloved hand, his broom and the wet-floor sign. Names start with q or Q.
#
# Porter(keys): keys are (frame, x, y, heading in degrees) for his hips; he walks between them and stands at holds.
# His feet step by the distance walked, so a planted boot stays put; a stop is fitted so both boots are down.

Q_HIP, Q_THIGH, Q_SHIN = 0.93, 0.42, 0.42      # standing, hip to ankle is 0.83: the knee stays nearly straight


def q_smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def q_part(name):
    """A kit part centred on its shaft (the ankle), its toe turned to +x, as (mesh, shaft centre, toe length)."""
    me = SRC[name]
    co = np.array([v.co[:] for v in me.vertices])
    sh = co[co[:, 2] > 0.26]
    sx, sy = sh[:, 0].mean(), sh[:, 1].mean()
    cy = (co[:, 1].min() + co[:, 1].max()) / 2
    toe = -1.0 if sy > cy else 1.0                # the shaft stands over the heel; the toe is the other way
    return me, (sx, sy), toe


M_QTROU = None


def q_mats():
    global M_QTROU, M_QVEST, M_QJACK, M_QBAND, M_QGLOVE
    M_QTROU, g = mat('qtrousers')
    n = g.n('ShaderNodeTexNoise', Scale=38.0, Detail=6.0, Roughness=0.6).outputs[0]
    c = g.mixc(n, (0.022, 0.026, 0.036, 1), (0.04, 0.045, 0.058, 1))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.9, Sheen_Weight=0.4, Normal=g.bump(n, 0.002, 0.25)).outputs[0])
    M_QVEST, g = mat('qvest')
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.95, 0.30, 0.012, 1), Roughness=0.7, Sheen_Weight=0.3).outputs[0])
    M_QJACK = simple('qjacket', (0.025, 0.028, 0.034), 0.75)
    M_QBAND = simple('qband', (0.62, 0.64, 0.66), 0.28, 0.85)
    M_QGLOVE, g = mat('qglove')
    n = g.n('ShaderNodeTexNoise', Scale=90.0, Detail=4.0).outputs[0]
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=g.mixc(n, (0.20, 0.17, 0.11, 1), (0.30, 0.26, 0.17, 1)), Roughness=0.85, Normal=g.bump(n, 0.001, 0.35)).outputs[0])


class QTube:
    """A trouser leg: a tube along hip, knee and boot top, rebuilt each frame."""
    NR, NL = 20, 22

    def __init__(s, name):
        vs = [(0, 0, 0)] * (s.NR * s.NL)
        fs = [(j * s.NR + i, j * s.NR + (i + 1) % s.NR, (j + 1) * s.NR + (i + 1) % s.NR, (j + 1) * s.NR + i) for j in range(s.NL - 1) for i in range(s.NR)]
        s.me = bpy.data.meshes.new(name)
        s.me.from_pydata(vs, [], fs)
        s.me.materials.append(M_QTROU)
        s.me.shade_smooth()
        s.o = put(name, s.me)
        rs = np.random.default_rng(len(name) * 7)
        s.wr = rs.uniform(-1, 1, (s.NL, s.NR)) * 0.0035   # creases

    def set(s, hip, knee, top, fwd):
        hip, knee, top = np.array(hip), np.array(knee), np.array(top)
        ctrl = 2 * knee - (hip + top) / 2
        out = []
        for j in range(s.NL):
            t = j / (s.NL - 1)
            p = (1 - t) ** 2 * hip + 2 * (1 - t) * t * ctrl + t * t * top
            d = 2 * (1 - t) * (ctrl - hip) + 2 * t * (top - ctrl)
            d /= max(np.linalg.norm(d), 1e-9)
            a = np.array(fwd, float)
            a = a - d * a.dot(d)
            a /= max(np.linalg.norm(a), 1e-9)
            b = np.cross(d, a)
            r = 0.088 - 0.026 * min(1, t / 0.5) - 0.006 * max(0, (t - 0.5) / 0.5)
            r += 0.010 * math.exp(-((t - 0.90) / 0.05) ** 2) - 0.014 * q_smooth((t - 0.95) / 0.05)   # bunched over the boot top
            for i in range(s.NR):
                th = 2 * math.pi * i / s.NR
                rr = r * (1 + 0.10 * math.cos(th) * (1 - t)) + s.wr[j, i] * (0.4 + 1.6 * math.exp(-((t - 0.5) / 0.12) ** 2) + 1.2 * math.exp(-((t - 0.88) / 0.06) ** 2))
                out.append(p + rr * (math.cos(th) * a + math.sin(th) * b))
        s.me.vertices.foreach_set('co', np.array(out, np.float32).ravel())
        s.me.update()


def q_knee(hip, ank, fwd):
    hip, ank = np.array(hip), np.array(ank)
    d = ank - hip
    L = np.linalg.norm(d)
    L2 = min(L, Q_THIGH + Q_SHIN - 0.002)
    u = d / max(L, 1e-9)
    m = hip + u * L2 * 0.5
    h = math.sqrt(max(0.0, Q_THIGH ** 2 - (L2 / 2) ** 2))
    f = np.array(fwd, float)
    f = f - u * f.dot(u)
    f /= max(np.linalg.norm(f), 1e-9)
    return m + f * h


class Porter:
    def __init__(s, keys, stride=0.74, duty=0.62, vest=True, off=None):
        if M_QTROU is None:
            q_mats()
        s.keys = keys
        s.off = off or (lambda f: (0.0, 0.0, 0.0))
        fs = [k[0] for k in keys]
        s.f0, s.f1 = fs[0], fs[-1]
        # where the hips are on every quarter frame, and how far they have gone
        T = np.arange(min(fs[0], F0 - 3), max(fs[-1], F1 + 3) + 0.25, 0.25)
        P = np.array([s._key(t) for t in T])
        dist = np.concatenate([[0], np.cumsum(np.hypot(np.diff(P[:, 0]), np.diff(P[:, 1])))])
        s.T, s.P, s.S = T, P, dist
        # fit the stride so every hold falls where both boots are down
        L = stride
        stops = [dist[np.searchsorted(T, k[0])] for i, k in enumerate(keys) if i and k[1:3] == keys[i - 1][1:3]]
        if stops and stops[0] > 0.3:
            n = max(1, round(stops[0] / L - 0.04))
            L = stops[0] / (n + 0.04)
        s.L, s.duty = L, duty
        # the parts
        s.boot = {}
        for side, part in (('l', 'rubber_boots__1'), ('r', 'rubber_boots__0')):
            me, (sx, sy), toe = q_part(part)
            root = bpy.data.objects.new('qboot_' + side, None)
            sc.collection.objects.link(root)
            rz = math.pi / 2 if toe < 0 else -math.pi / 2
            ch = put('qbootm_' + side, me, parent=root)
            ch.rotation_euler = (0, 0, rz)
            c, sn = math.cos(rz), math.sin(rz)
            ch.location = (-(c * sx - sn * sy), -(sn * sx + c * sy), 0.0)
            s.boot[side] = root
        s.leg = {k: QTube('qleg_' + k) for k in ('l', 'r')}
        s.torso = bpy.data.objects.new('qtorso', None)
        sc.collection.objects.link(s.torso)
        put('qjacket', rbox('qjacket', (0.26, 0.42, 0.56), 0.08, 6), (0, 0, 0.30), m=M_QJACK, parent=s.torso)
        if vest:
            put('qvest', rbox('qvest', (0.275, 0.435, 0.30), 0.08, 6), (0, 0, 0.22), m=M_QVEST, parent=s.torso)
            put('qband', rbox('qband', (0.28, 0.44, 0.05), 0.02, 4), (0, 0, 0.12), m=M_QBAND, parent=s.torso)
        put('qseat', rbox('qseat', (0.24, 0.40, 0.16), 0.07, 6), (0, 0, 0.0), m=M_QTROU, parent=s.torso)
        s.key_all()

    def _key(s, t):
        ks = s.keys
        if t <= ks[0][0]:
            return ks[0][1:4]
        for a, b in zip(ks, ks[1:]):
            if a[0] <= t <= b[0]:
                u = q_smooth((t - a[0]) / max(1e-6, b[0] - a[0])) if (a is ks[0] or a[1:3] == ks[ks.index(a) - 1][1:3]) and (b is ks[-1] or b[1:3] == ks[ks.index(b) + 1][1:3]) else (t - a[0]) / max(1e-6, b[0] - a[0])
                dh = (b[3] - a[3] + 180) % 360 - 180
                return (a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, a[3] + dh * q_smooth((t - a[0]) / max(1e-6, b[0] - a[0])))
        return ks[-1][1:4]

    def at(s, f):
        i = int(np.clip(np.searchsorted(s.T, f), 0, len(s.T) - 1))
        return s.P[i], s.S[i]

    def path_at_dist(s, d):
        i = int(np.clip(np.searchsorted(s.S, d), 0, len(s.S) - 1))
        return s.P[i]

    def feet(s, f):
        """Each boot: (position, heading, pitch in degrees, lift)."""
        (x, y, h), d = s.at(f)
        out = {}
        for side, off in (('l', 0.0), ('r', 0.5)):
            ph = d / s.L - off
            n = math.floor(ph)
            u = ph - n
            lat = 0.105 if side == 'l' else -0.105
            def plant(k):
                px, py, ph_ = s.path_at_dist((k + 0.5 * s.duty + off) * s.L)
                return np.array([px - math.sin(D(ph_)) * lat, py + math.cos(D(ph_)) * lat]), ph_
            if u < s.duty or d < 0.02:
                p, hh = plant(n)
                out[side] = (p, hh, 0.0, 0.0)
            else:
                w = (u - s.duty) / (1 - s.duty)
                (p0, h0), (p1, h1) = plant(n), plant(n + 1)
                e = q_smooth(w)
                p = p0 + (p1 - p0) * e
                dh = (h1 - h0 + 180) % 360 - 180
                pitch = 28 * math.sin(math.pi * min(1, w / 0.45)) * (w < 0.45) - 16 * math.sin(math.pi * max(0, (w - 0.55) / 0.45)) * (w > 0.55)
                out[side] = (p, h0 + dh * e, pitch, 0.075 * math.sin(math.pi * w))
        return out

    def key_all(s):
        for f in range(F0 - 2, F1 + 3):
            (x, y, h), d = s.at(f)
            ft = s.feet(f)
            for side, (p, hh, pitch, lift) in ft.items():
                o = s.boot[side]
                hl = 0.12 * abs(math.sin(D(pitch)))
                ox, oy, oz = s.off(f)
                o.location = (p[0] + ox, p[1] + oy, lift + hl + oz)
                o.rotation_euler = (0, D(-pitch), D(hh))
                o.keyframe_insert('location', frame=f)
                o.keyframe_insert('rotation_euler', frame=f)
            bob = 0.018 * math.cos(4 * math.pi * d / s.L)
            ox, oy, oz = s.off(f)
            s.torso.location = (x + ox, y + oy, Q_HIP + 0.05 + bob + oz)
            sway = 2.2 * math.sin(2 * math.pi * d / s.L)
            s.torso.rotation_euler = (D(sway), D(4.0), D(h))
            s.torso.keyframe_insert('location', frame=f)
            s.torso.keyframe_insert('rotation_euler', frame=f)

    def pose(s, f):
        (x, y, h), d = s.at(f)
        ft = s.feet(f)
        bob = 0.018 * math.cos(4 * math.pi * d / s.L)
        fwd = (math.cos(D(h)), math.sin(D(h)), 0.0)
        ox, oy, oz = s.off(f)
        x, y = x + ox, y + oy
        bob += oz
        for side, (p, hh, pitch, lift) in ft.items():
            p = (p[0] + ox, p[1] + oy)
            lat = 0.10 if side == 'l' else -0.10
            hip = (x - math.sin(D(h)) * lat, y + math.cos(D(h)) * lat, Q_HIP + bob)
            hl = 0.12 * abs(math.sin(D(pitch)))
            bf = (math.cos(D(hh)), math.sin(D(hh)))
            ank = (p[0], p[1], lift + hl + 0.10 + oz)
            top = (p[0] - bf[0] * math.sin(D(pitch)) * 0.24, p[1] - bf[1] * math.sin(D(pitch)) * 0.24, lift + hl + 0.33 * math.cos(D(pitch)) + oz)
            knee = q_knee(hip, ank, fwd)
            s.leg[side].set(hip, knee, top, fwd)


def q_hands(por, f, side=-1, fwd=0.32, z=0.98):
    """Where one of his hands is at frame f: in front of his hips, to his right (side -1) or left (+1)."""
    (x, y, h), d = por.at(f)
    ox, oy, oz = por.off(f)
    c, sn = math.cos(D(h)), math.sin(D(h))
    return (x + ox + c * fwd - sn * 0.16 * side, y + oy + sn * fwd + c * 0.16 * side, z + oz)


def q_broom(loc, yaw=0.0, lean=0.0):
    """The kit's broom, from the middle of its head on the floor; lean tips the handle further from upright (degrees)."""
    root = bpy.data.objects.new('qbroom', None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (D(-lean), 0, D(yaw))
    for n, me in SRC.items():
        if n.startswith('plastic_broom__'):
            put(n, me, parent=root)
    return root


def q_aim_broom(root, head, hands, f, roll=0.0):
    """Key the broom so its head is at head and its handle runs to hands."""
    dx, dy, dz = hands[0] - head[0], hands[1] - head[1], hands[2] - head[2]
    yaw = math.atan2(dy, dx) - math.pi / 2
    th = math.atan2(math.hypot(dx, dy), dz)
    root.location = head
    root.rotation_euler = (-(th - math.atan2(0.528, 1.197)), D(roll), yaw)
    root.keyframe_insert('location', frame=f)
    root.keyframe_insert('rotation_euler', frame=f)


def q_sign(loc, yaw=0.0):
    root = bpy.data.objects.new('qsign', None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (0, 0, D(yaw))
    for n, me in SRC.items():
        if n.startswith('WetFloorSign'):
            put(n, me, parent=root)
    return root


def q_glove():
    """A worn leather work glove gripping, with the cuff of a dark sleeve, wrist at the origin, fingers along -z."""
    root = bpy.data.objects.new('qglove', None)
    sc.collection.objects.link(root)
    put('qpalm', rbox('qpalm', (0.034, 0.090, 0.095), 0.016, 6, amps=(0.0012,), freqs=(60,), seed=3), (0, 0, -0.06), m=M_QGLOVE, parent=root)
    for k in range(4):
        y = -0.033 + k * 0.022
        ln = (0.075, 0.085, 0.080, 0.065)[k]
        put('qfing', rbox('qfing', (0.020, 0.020, ln), 0.0095, 5, amps=(0.0008,), freqs=(90,), seed=k), (0.016, y, -0.105 - ln * 0.35), (0, D(-38), 0), m=M_QGLOVE, parent=root)
    put('qthumb', rbox('qthumb', (0.022, 0.022, 0.065), 0.010, 5, seed=9), (0.024, -0.05, -0.06), (D(28), D(-50), 0), m=M_QGLOVE, parent=root)
    put('qcuff', rbox('qcuff', (0.07, 0.10, 0.06), 0.025, 5), (0, 0, 0.0), m=M_QGLOVE, parent=root)
    put('qsleeve', rbox('qsleeve', (0.11, 0.13, 0.6), 0.05, 6), (-0.01, 0, 0.32), m=M_QJACK, parent=root)
    return root


print('NOTE porter module', flush=True)
