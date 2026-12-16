# ruff: noqa: F401, F821, E501  (read into film.py with exec, after mouse.py)
# cast.py: the three rats, told apart at a glance since nobody speaks. mouse.py stays the Train's rig byte for byte;
# Rat adds what makes each one itself on top of it:
#   Pip   young and small, slim, a light grey coat, big clean ears
#   Mags  the biggest and heaviest, a warm brown coat, her left ear torn
#   Grey  old, grizzled, a white muzzle, a kink in his tail
# Names here start with c or C so they cannot clash with film.py or mouse.py.

CSPEC = {
    'pip': dict(scale=1.8, seed=5, tone=(1.55, 2.0, 2.8), ears=1.28, girth=0.9, torn=0, kink=0.0, muzzle=0.0, grizzle=0.05),
    'mags': dict(scale=2.95, seed=7, tone=(1.25, 0.98, 0.70), ears=1.0, girth=1.16, torn=1, kink=0.0, muzzle=0.0, grizzle=0.0),
    'grey': dict(scale=2.6, seed=9, tone=(0.62, 0.68, 0.88), ears=0.95, girth=0.95, torn=0, kink=38.0, muzzle=1.0, grizzle=0.32),
}
C_EAR_BASE = {s: np.array([0.0185, s * 0.0085, 0.0240]) for s in (1, -1)}
C_D = np.clip(-MX0 - 0.034, 0, None)                 # how far along the tail, from its root
C_SIDE = {1: (MY0 > 0.0), -1: (MY0 < 0.0)}


class Rat(Mouse):
    def __init__(s, who, hairs):
        sp = CSPEC[who]
        s.sp = sp
        Mouse.__init__(s, who, sp['scale'], hairs, sp['seed'], sp['tone'])
        # the coat: grizzled hairs through it, and a white muzzle
        f = s.f
        a, b, c = V0[tri[f['k'], 0]], V0[tri[f['k'], 1]], V0[tri[f['k'], 2]]
        root = a * (1 - f['u'] - f['v'])[:, None] + b * f['u'][:, None] + c * f['v'][:, None]
        col = f['col'] * np.array(sp['tone'])
        rs = np.random.default_rng(sp['seed'] + 31)
        gz = rs.random(len(col)) < sp['grizzle']
        col[gz] = np.clip(col[gz] * 2.6 + 0.12, 0, 0.85)
        mz = (S_(root[:, 0], 0.022, 0.034) * sp['muzzle'])[:, None]
        col = col * (1 - mz) + np.array([0.70, 0.68, 0.64]) * mz * rs.uniform(0.85, 1.1, (len(col), 1))
        nw = len(s.wh)
        c4 = np.concatenate([col, np.tile(np.array([[0.75, 0.68, 0.58]]), (nw, 1))])
        c4 = np.concatenate([c4, np.ones((len(c4), 1))], 1)
        s.hc.attributes['col'].data.foreach_set('color', c4.astype(np.float32).ravel())
        # the kink: where on the tail it bends, and how far
        s.kmask = W_TAIL * S_(C_D, 0.030, 0.036)

    def shape(s, v):
        sp = s.sp
        out = v.copy()
        for side in (1, -1):        # ears: Pip's big; Mags's left ear torn short and ragged
            w = W_EAR * C_SIDE[side]
            k = sp['ears'] - 1.0
            if side == sp['torn']:
                k = -0.42
                out[:, 2] += w * S_(MZ0, 0.0255, 0.0285) * 0.0007 * np.sin(MX0 * 2300.0)
            if k:
                base = C_EAR_BASE[side]
                out += (out - base) * (k * w * S_(MZ0, 0.0236, 0.0262))[:, None]
        if sp['girth'] != 1.0:      # the body round the ribs and belly
            gw = S_(MX0, -0.032, -0.012) * (1 - S_(MX0, 0.002, 0.016))
            out[:, 1] *= 1 + (sp['girth'] - 1.0) * gw
            out[:, 2] -= (sp['girth'] - 1.0) * gw * S_(-MZ0, -0.012, -0.006) * 0.004
        if sp['kink']:              # Grey's tail: bent hard a third of the way down, as if it was broken once
            near = np.abs(C_D - 0.033) < 0.0025
            piv = out[near & (W_TAIL > 0.5)].mean(0) if (near & (W_TAIL > 0.5)).any() else np.array([-0.067, 0, 0.004])
            out = rot(out, piv, 'z', D(sp['kink']), s.kmask)
            out = rot(out, piv, 'y', D(-12.0), s.kmask)
        return out

    def set(s, st):
        g_ = globals()
        orig = g_['body']
        g_['body'] = lambda st_: s.shape(orig(st_))
        try:
            Mouse.set(s, st)
        finally:
            g_['body'] = orig

    def nose(s, st):
        g_ = globals()
        orig = g_['body']
        g_['body'] = lambda st_: s.shape(orig(st_))
        try:
            return Mouse.nose(s, st)
        finally:
            g_['body'] = orig


class Cast:
    """One rat in one shot: mst0(f) its state without paws, ground(f) where its paws carry it; Steps does the paws."""

    def __init__(s, who, hairs, mst0, ground=None, vref=1.0, off=None):
        s.who, s.rat, s.mst0 = who, Rat(who, hairs), mst0
        s.ground = ground or (lambda f: (mst0(f)['p'][0], mst0(f)['p'][1], mst0(f)['dir'], True))
        s.steps = Steps(s.ground, A - 3, B + 3, CSPEC[who]['scale'], vref)
        s.off = off

    def mst(s, f):
        st = s.mst0(f)
        st = stepping(st, s.steps.at(f)) if s.ground(f)[3] else st
        if s.off:
            o = s.off(f)
            st = dict(st)
            st['p'] = (st['p'][0] + o[0], st['p'][1] + o[1], st['p'][2] + o[2])
        return st

    def key(s):
        for f in range(F0 - 2, F1 + 3):
            s.rat.place(s.mst(f), f)

    def pose(s, f):
        s.rat.set(s.mst(f))
