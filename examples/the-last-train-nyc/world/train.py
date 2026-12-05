# ruff: noqa: F401, F821, E501  (read into film.py with exec)
# train.py: the last train, three stainless cars, car 5207 at the back. It comes in from the east tunnel heading west,
# brakes, and stops with the rear car's rear door on the worn patch (x = 0). The doors open, the chime, they close on
# the broom handle and spring back, close again, and it leaves west. Story frames: a shot may run the train earlier or
# later than its own frames (TR_OFF), as a cut does; every other shot is on the film's own clock. Shots 13 and 14 run
# 140 frames early, so the train is still in the tunnel behind Grey and Pip and comes out of it in shot 14.

TR_STOP, TR_GO = 1340, 1790          # stops, leaves (story frames)
TR_A, TR_V = 1.15, 14.0              # braking m/s2, the speed it comes in at
TR_A2 = 1.0                          # pulling away
CAR_L, CAR_W, CAR_H = 18.3, 3.04, 3.55
TDOORS = (-4.6, 0.0, 4.6)            # doors along a car from its middle
TDW, TDH = 1.27, 1.93
NCARS = 3
TR_OFF = {13: -140, 14: -140, 15: -60, 23: 60}


def story(f):
    return f + TR_OFF.get(SHOT, 0)


def anchor(f):
    """Where the rear car's middle door is along x at film frame f (0 on the worn patch)."""
    s = story(f)
    if s <= TR_STOP:
        t = (TR_STOP - s) / 24.0
        tc = TR_V / TR_A
        return 0.5 * TR_A * t * t if t <= tc else 0.5 * TR_A * tc * tc + TR_V * (t - tc)
    if s <= TR_GO:
        return 0.0
    t = (s - TR_GO) / 24.0
    return -0.5 * TR_A2 * t * t


def door_open(f):
    """0 shut, 1 open: opens at 1352; closes from 1598 and meets the broom handle at 1650 (a gap of 4 cm); springs back
    open; closes for good from 1741."""
    s = story(f)
    if s < 1352:
        return 0.0
    if s < 1598:
        return sm(1352, 1368, s)
    if s < 1650:
        return 1.0 - 0.98 * sm(1598, 1650, s) ** 0.8          # meets the handle: 2.5 cm between the rubbers
    if s < 1741:
        return 0.02 + 0.86 * sm(1652, 1668, s) - 0.02 * math.sin(max(0, s - 1650) * 1.9) * math.exp(-max(0, s - 1650) / 5.0)
    return 0.88 * (1.0 - sm(1741, 1758, s))


def brake_shake(f):
    s = story(f)
    return 0.004 * math.sin(s * 2.7) * (1.0 - sm(TR_STOP - 40, TR_STOP + 6, s)) if s < TR_STOP + 6 else 0.0


def flutem():
    """The cars' stainless skin: horizontal flutes on the lower side, brushed, finger-marked and grimy at the bottom."""
    m, g = mat('carside')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    z = g.n('ShaderNodeSeparateXYZ', Vector=tc).outputs[2]
    fl = g.math('MULTIPLY', g.math('SINE', g.math('MULTIPLY', z, math.tau / 0.025)), g.math('LESS_THAN', z, 1.05))
    st = g.noise(g.n('ShaderNodeMapping', Vector=tc, Scale=(2.0, 500.0, 500.0)).outputs[0], 1.0, 2.0, 0.5)
    low = g.math('SUBTRACT', 1.0, g.sstep(z, -0.35, 0.35))
    dirt = g.math('MULTIPLY', low, g.sstep(g.noise(tc, 3.0, 4.0, 0.6), 0.3, 0.6))
    col = g.mixc(dirt, (0.60, 0.59, 0.57, 1), (0.16, 0.14, 0.12, 1))
    ro = g.math('ADD', 0.22, g.math('ADD', g.math('MULTIPLY', st, 0.10), g.math('MULTIPLY', dirt, 0.5)))
    met = g.math('SUBTRACT', 1.0, g.math('MULTIPLY', dirt, 0.8))
    h = g.math('ADD', g.math('MULTIPLY', fl, 0.0012), g.math('MULTIPLY', st, 0.00015))
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col, Metallic=met, Roughness=ro, Normal=g.bump(h, 1.0, 1.0)).outputs[0])
    return m


TM_SIDE = flutem()
TM_SS = brushed('trainss', (0.56, 0.55, 0.53), 0.3)
TM_BLACK = simple('trainblack', (0.015, 0.015, 0.016), 0.5)
TM_RUB = simple('trainrubber', (0.012, 0.012, 0.012), 0.65)
TM_GLASS = glassm('trainglass', (0.86, 0.9, 0.88), 0.03)
TM_UNDER = tmat('underframe', 'rusty_metal_02', 0.5, (0.18, 0.16, 0.15), 0.6, 1.0)
TM_INSIDE, _ = lampm('traininside', 4300, 2.2, (1.0, 0.97, 0.9))
TM_HEAD, TE_HEAD = lampm('headlamp', 5600, 900.0)
TM_TAIL, _ = lampm('taillamp', 1800, 120.0, (1.0, 0.1, 0.05))
TM_SIGN, _ = lampm('destsign', 2400, 30.0, (1.0, 0.55, 0.1))
TM_NUM = simple('carnumber', (0.03, 0.03, 0.03), 0.4)
for m_ in (TM_HEAD, TM_TAIL, TM_SIGN, TM_INSIDE):
    m_.cycles.emission_sampling = 'FRONT_BACK'


def tlabel(text, h, root, loc, side, m):
    """Text on the platform side of a car (side 'y', read from +y) or on the front end (side 'x', read from -x)."""
    me = text_mesh(text, 1.0, 0.0, 1.05)
    co = np.array([v.co for v in me.vertices])
    k = h / max(1e-6, co[:, 1].max() - co[:, 1].min())
    for v in me.vertices:
        if side == 'y':
            v.co = Vector((loc[0] - v.co.x * k, loc[1], loc[2] + v.co.y * k))
        else:
            v.co = Vector((loc[0], loc[1] - v.co.x * k, loc[2] + v.co.y * k))
    return put('label', me, m=m, parent=root)


def build_cars():
    """Three cars parented to TRAIN (whose x is the anchor). Returns the door leaves to slide: (object, open offset)."""
    leaves = []
    yp = CAR_W / 2                  # the platform side of a car is y = +CAR_W/2 from its middle (the track's middle)
    for k in range(NCARS):
        root = bpy.data.objects.new('car%d' % k, None)
        sc.collection.objects.link(root)
        root.parent = TRAIN
        root.location = (-k * CAR_L, 0.0, 0.0)          # car k's middle, from the anchor; k = 0 the rear car, its middle door the anchor
        # the body between the doors and the windows over it, both sides
        for s in (1, -1):
            cuts = sorted(TDOORS)
            spans, a = [], -CAR_L / 2 + 0.25
            for d in cuts:
                spans.append((a, d - TDW / 2 - 0.06))
                a = d + TDW / 2 + 0.06
            spans.append((a, CAR_L / 2 - 0.25))
            for a, b in spans:
                L, xm = b - a, (a + b) / 2
                fbox('side', (L, 0.04, 1.02), (xm, s * (yp - 0.02), 0.51 - 0.02), TM_SIDE, root)
                fbox('pier', (L, 0.04, 0.30), (xm, s * (yp - 0.03), 1.86), TM_SS, root)
                fbox('glass', (L - 0.1, 0.01, 0.78), (xm, s * (yp - 0.05), 1.39), TM_GLASS, root)
                if not (k == 0 and SHOT in CAR_SHOTS):
                    fbox('glow', (L - 0.1, 0.01, 0.74), (xm, s * (yp - 0.45), 1.39), TM_INSIDE, root)
                n = max(1, int(round(L / 1.3)))
                for q in range(n + 1):
                    fbox('mullion', (0.08, 0.05, 0.80), (a + q * L / n, s * (yp - 0.03), 1.39), TM_SS, root)
            fbox('roofside', (CAR_L - 0.5, 0.05, 0.62), (0, s * (yp - 0.1), 2.33), TM_SS, root, rot=(D(-s * 14), 0, 0))
            fbox('sill', (CAR_L - 0.4, 0.07, 0.05), (0, s * (yp - 0.01), 0.96), TM_SS, root, bev=0.006)
            for d in TDOORS:
                fbox('doorhead', (TDW + 0.12, 0.05, 2.06 - TDH), (d, s * (yp - 0.03), (TDH + 2.06) / 2), TM_SS, root)
                fbox('threshold', (TDW, 0.10, 0.02), (d, s * (yp - 0.05), -0.01), TM_SS, root)
                if not (k == 0 and SHOT in CAR_SHOTS):
                    fbox('doorglow', (TDW, 0.01, TDH), (d, s * (yp - 0.9), TDH / 2), TM_INSIDE, root)
                for e in (-1, 1):
                    fbox('jamb', (0.06, 0.06, TDH + 0.02), (d + e * (TDW / 2 + 0.03), s * (yp - 0.03), TDH / 2), TM_SS, root)
                    lf = fbox('leaf', (TDW / 2, 0.035, TDH - 0.02), (d + e * TDW / 4, s * (yp - 0.03), TDH / 2), TM_SS, root)
                    fbox('leafwin', (TDW / 2 - 0.2, 0.012, 0.62), (0, 0.0, 0.42), TM_GLASS, lf)
                    box('leafrub', (0.03, 0.05, TDH - 0.05), (-e * TDW / 4 + -e * 0.0, 0.0, 0.0), TM_RUB, lf, r=0.012)
                    if s > 0:
                        leaves.append((lf, e * TDW / 2, d + e * TDW / 4))
        fbox('roof', (CAR_L - 0.3, CAR_W - 0.5, 0.04), (0, 0, 2.62), TM_SS, root)
        fbox('floorpan', (CAR_L - 0.2, CAR_W - 0.06, 0.10), (0, 0, -0.06), TM_UNDER, root)
        # under the floor: the two trucks, their wheels on the rails, and the boxes slung between
        for tx in (-CAR_L / 2 + 2.6, CAR_L / 2 - 2.6):
            fbox('truck', (2.4, 2.1, 0.32), (tx, 0, -0.62), TM_UNDER, root, bev=0.01)
            for wx in (-1.05, 1.05):
                for s in (1, -1):
                    w = lathe_me([(0.0, -0.06), (0.43, -0.06), (0.43, 0.06), (0.0, 0.06)], 28)
                    put('wheel', w, (tx + wx, s * GAUGE / 2, -1.05 + 0.43), (D(90), 0, 0), m=TM_UNDER, parent=root)
        for bx in (-4.5, -1.0, 2.6, 5.4):
            fbox('ubox', (1.6, 1.6, 0.45), (bx, 0, -0.42), TM_UNDER, root, bev=0.01)
        fbox('skirt', (CAR_L - 0.6, 0.03, 0.28), (0, yp - 0.04, -0.15), TM_BLACK, root)
        for e in (-1, 1):
            fbox('carend', (0.06, CAR_W - 0.1, 2.6), (e * CAR_L / 2, 0, 1.25), TM_SS, root)
        if k == 0:   # car 5207: its number on the side by the rear door, and the tail lamps on its rear end
            tlabel('5207', 0.13, root, (CAR_L / 2 - 1.3, yp + 0.001, 1.92), 'y', TM_NUM)
            for s in (1, -1):
                o = put('tail', rbox('tl', (0.03, 0.14, 0.09), 0.02, 3), (CAR_L / 2 + 0.035, s * 1.05, 1.05), m=TM_TAIL, parent=root)
        if k == NCARS - 1:   # the front: headlamps, marker lamps, the destination in text only
            for s in (1, -1):
                put('head', rbox('hl', (0.03, 0.20, 0.20), 0.09, 4), (-CAR_L / 2 - 0.035, s * 0.85, 0.95), m=TM_HEAD, parent=root)
                hl = bpy.data.lights.new('headbeam', 'SPOT')
                hl.energy, hl.spot_size, hl.spot_blend, hl.shadow_soft_size, hl.color = 2600.0, D(48), 0.6, 0.08, (1.0, 0.97, 0.92)
                ho = bpy.data.objects.new('headbeam', hl)
                sc.collection.objects.link(ho)
                ho.parent = root
                ho.location = (-CAR_L / 2 - 0.08, s * 0.85, 0.95)
                ho.rotation_euler = (0, D(86), 0)          # down the line, west, a touch down
            fbox('destbox', (0.03, 1.2, 0.22), (-CAR_L / 2 - 0.02, 0, 2.15), TM_BLACK, root)
            tlabel('HARROW POINT', 0.12, root, (-CAR_L / 2 - 0.04, 0, 2.15), 'x', TM_SIGN)
    return leaves


TRAIN = bpy.data.objects.new('train', None)
sc.collection.objects.link(TRAIN)
TLEAVES = build_cars()
for f in range(F0 - 2, F1 + 3):
    TRAIN.location = (anchor(f), TRACK_Y, brake_shake(f))
    TRAIN.keyframe_insert('location', frame=f)
    u = door_open(f)
    for lf, off, x0 in TLEAVES:
        lf.location.x = x0 + off * u
        lf.keyframe_insert('location', frame=f)
print('NOTE train', len(TLEAVES), 'leaves; anchor at F0', round(anchor(F0), 2), flush=True)
