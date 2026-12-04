"""One physics bake: every movement on the counter, and every knock that will be heard. Blender's Bullet, one thread.

    blender -b -t 1 --python bake.py -- params.json out

Two passes. The first runs until the last block has fallen on the trap; the second runs the same world again with the
trap's bar, its jump and the cheese's leap added at that moment. Writes out/bake.npz (poses at 240 a second) and
out/bake.json (names, contacts, the times the film is cut on). The one edit is params.json "board_yaw_deg".
"""

import bpy, bmesh, sys, json, math, os, time
import numpy as np
from mathutils import Matrix

argv = sys.argv[sys.argv.index('--') + 1 :]
PR = json.load(open(argv[0]))
OUT = argv[1]
os.makedirs(OUT, exist_ok=True)
for a in argv[2:]:
    k, v = a.split('=')
    d = PR
    *ks, kl = k.split('.')
    for q in ks:
        d = d[q]
    d[kl] = json.loads(v)
S, RATE, SUB = 10.0, 240, 4
T0 = time.time()


def path():
    """The row of dominoes: lines and arcs, one position and heading every pitch."""
    x, y, h = PR['row']['start']
    h = math.radians(h)
    out = []
    pitch = PR['pitch']
    carry = 0.0
    for kind, val, *r in PR['row']['segments']:
        n = int(400 * (abs(val) if kind == 'line' else abs(math.radians(val)) * r[0]) / 1.0) + 60
        ln = val if kind == 'line' else abs(math.radians(val)) * r[0]
        d = ln / n
        for _ in range(n):
            x += math.cos(h) * d
            y += math.sin(h) * d
            if kind == 'arc':
                h += math.radians(val) / n
            carry += d
            if carry >= pitch:
                carry -= pitch
                out.append((x, y, h))
    return out


def row_b():
    x, y, h = PR['row_b']['start']
    h = math.radians(h)
    return [(x + math.cos(h) * PR['pitch'] * i, y + math.sin(h) * PR['pitch'] * i, h) for i in range(PR['row_b']['count'])]


D = PR['domino']
A = path()
B = row_b()
END = PR['end']  # the block that must not fall by itself
bodies = []  # name, kind, size, mass, position, heading
for i, (x, y, h) in enumerate(A):
    bodies.append((f'a{i:03d}', 'domino', D['size'], D['mass'], (x, y, D['size'][2] / 2), h))
ex, ey, eh = A[-1]
eh = math.radians(END['heading'])
g = PR['end_gap']
bodies.append(('end', 'domino', D['size'], D['mass'] * END['mass'], (ex + math.cos(eh) * g, ey + math.sin(eh) * g, D['size'][2] / 2), eh))
for i, (x, y, h) in enumerate(B):
    bodies.append((f'b{i:03d}', 'domino', D['size'], D['mass'], (x, y, D['size'][2] / 2), h))
R_L = PR['lime']['radius']
yaw = math.radians(PR['board_yaw_deg'])
bx, by = PR['board']['head']
BL, BT = PR['board']['length'], PR['board']['thick']
tilt = math.asin(PR['board']['lift'] / BL)


def board_pt(s, up=0.0, side=0.0):
    """A point on the board's top face, s metres down from its head."""
    c = math.cos(tilt)
    d = s * c + up * math.sin(tilt)
    return (
        bx + math.cos(yaw) * d - math.sin(yaw) * side,
        by + math.sin(yaw) * d + math.cos(yaw) * side,
        PR['board']['lift'] + BT - s * math.sin(tilt) + up * c,
    )


lp = board_pt(PR['lime']['s'], R_L + 0.0004)
bodies.append(('lime', 'lime', [2 * R_L] * 3, PR['lime']['mass'], lp, yaw))
tx, ty = PR['trap']['pos']
th = math.radians(PR['trap']['yaw'])


def trap_pt(x, y, z):
    return (tx + math.cos(th) * x - math.sin(th) * y, ty + math.sin(th) * x + math.cos(th) * y, z)


CH = PR['cheese']
for k, sx in (('cheese0', -1), ('cheese1', 1)):
    bodies.append((k, 'cheese', CH['size'], CH['mass'], trap_pt(sx * CH['size'][0] * 0.5, CH['y'], CH['z'] + CH['size'][2] / 2), th))
NAMES = [b[0] for b in bodies]


def mesh_box(name, sx, sy, sz):
    me = bpy.data.meshes.new(name)
    x, y, z = sx / 2, sy / 2, sz / 2
    me.from_pydata(
        [(a, b, c) for a in (-x, x) for b in (-y, y) for c in (-z, z)],
        [],
        [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)],
    )
    return me


def add(name, me, pos, rot, typ, shape='BOX', **k):
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.location = [v * S for v in pos]
    o.rotation_euler = rot
    with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
        bpy.ops.rigidbody.object_add(type=typ)
    b = o.rigid_body
    b.collision_shape = shape
    b.use_margin = True
    b.collision_margin = 0.0004 * S
    b.use_deactivation = False
    for kk, v in k.items():
        setattr(b, kk, v)
    return o


def shove(u):
    # two tries that roll back a little, then the one that goes
    return (
        0.28 * max(0, math.sin(math.pi * min(1, u / 0.34))) ** 1.5
        if u < 0.34
        else (0.45 * max(0, math.sin(math.pi * (u - 0.34) / 0.30)) ** 1.5 if u < 0.64 else ((u - 0.64) / 0.36) ** 2)
    )


def world(steps, snap=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = RATE
    bpy.ops.rigidbody.world_add()
    w = sc.rigidbody_world
    w.substeps_per_frame = SUB
    w.solver_iterations = 30
    w.use_split_impulse = True
    w.point_cache.frame_start, w.point_cache.frame_end = 1, steps + 2
    sc.frame_start, sc.frame_end = 1, steps + 2
    sc.gravity = (0, 0, -9.81 * S)
    add('counter', mesh_box('counter', 30, 12, 1.0), (0, 0, -0.05), (0, 0, 0), 'PASSIVE', friction=0.55, restitution=0.05)
    mid = board_pt(BL / 2, -BT / 2)
    add('board', mesh_box('board', BL * S, PR['board']['width'] * S, BT * S), mid, (0, tilt, yaw), 'PASSIVE', friction=0.5, restitution=0.1)
    add(
        'trapbase',
        mesh_box('tb', 0.055 * S, 0.1004 * S, 0.0085 * S),
        trap_pt(0, 0, 0.00425),
        (0, 0, th),
        'PASSIVE',
        friction=0.7,
        restitution=0.0,
    )
    add('wall', mesh_box('wall', 30, 1.0, 12), (0, 0.36 + 0.05, 0.6), (0, 0, 0), 'PASSIVE', friction=0.5, restitution=0.2)
    cx, cy = PR['clock']['pos']
    add(
        'clock',
        mesh_box('clk', 0.12 * S, 0.05 * S, 0.14 * S),
        (cx, cy, 0.07),
        (0, 0, math.radians(PR['clock']['yaw'])),
        'PASSIVE',
        friction=0.5,
        restitution=0.2,
    )
    obs = []
    for n, kind, size, mass, pos, h in bodies:
        if kind == 'lime':
            me = bpy.data.meshes.new(n)
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=size[0] / 2 * S)
            bm.to_mesh(me)
            bm.free()
            o = add(
                n,
                me,
                pos,
                (0, 0, h),
                'ACTIVE',
                'SPHERE',
                mass=mass,
                friction=0.5,
                restitution=0.15,
                linear_damping=0.06,
                angular_damping=0.12,
            )
        elif kind == 'cheese':
            o = add(
                n,
                mesh_box(n, *(v * S for v in size)),
                pos,
                (0, 0, h),
                'ACTIVE',
                mass=mass,
                friction=0.8,
                restitution=0.12,
                linear_damping=0.02,
                angular_damping=0.15,
            )
        else:
            o = add(
                n,
                mesh_box(n, *(v * S for v in size)),
                pos,
                (0, 0, h),
                'ACTIVE',
                mass=mass,
                friction=PR['friction'],
                restitution=0.12,
                linear_damping=0.02,
                angular_damping=0.06,
            )
        obs.append(o)

    def kin(name, sz, keys, shape='BOX'):
        o = add(
            name, mesh_box(name, *(v * S for v in sz)), keys[0][1], keys[0][2], 'ACTIVE', shape, mass=0.05, kinematic=True, friction=0.4
        )
        for f, p, r in keys:
            o.location = [v * S for v in p]
            o.rotation_euler = r
            o.keyframe_insert('location', frame=f)
            o.keyframe_insert('rotation_euler', frame=f)
        for fc in curves(o):
            for kp in fc.keyframe_points:
                kp.interpolation = 'BEZIER'
        return o

    # the mouse's forehead rolls the lime: three shoves, then it goes by itself
    f0, f1, reach = int(PR['push']['f0']), int(PR['push']['f1']), PR['push']['reach']
    L = obs[NAMES.index('lime')]
    L.rigid_body.kinematic = True
    L.rigid_body.keyframe_insert('kinematic', frame=1)
    L.rigid_body.keyframe_insert('kinematic', frame=f1)
    L.rigid_body.kinematic = False
    L.rigid_body.keyframe_insert('kinematic', frame=f1 + 1)
    for f in range(1, f1 + 4):
        u = min(1.0, max(0.0, (f - f0) / (f1 - f0)))
        d = reach * shove(u) + (PR['push']['v'] * max(0, f - f1) / RATE)
        L.location = [v * S for v in board_pt(PR['lime']['s'] + d, R_L + 0.0004)]
        r = Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'Y') @ Matrix.Rotation(d / R_L, 4, 'Y')
        L.rotation_euler = r.to_euler()
        L.keyframe_insert('location', frame=f)
        L.keyframe_insert('rotation_euler', frame=f)
    for fc in curves(L):
        for kp in fc.keyframe_points:
            kp.interpolation = 'CONSTANT' if 'kinematic' in fc.data_path else 'LINEAR'
    e = next(b for b in bodies if b[0] == 'end')
    px, py, _ = e[4]
    n0, n1 = PR['nudge']['f0'], PR['nudge']['f1']
    c_, s_ = math.cos(eh), math.sin(eh)
    back = D['size'][0] / 2 + 0.004 + 0.006
    zt = D['size'][2] * 0.86
    kin(
        'nudge',
        (0.006, 0.006, 0.006),
        [
            (1, (px - c_ * 0.12, py - s_ * 0.12, 0.12), (0, 0, eh)),
            (n0 - 40, (px - c_ * back, py - s_ * back, zt + 0.02), (0, 0, eh)),
            (n0, (px - c_ * back, py - s_ * back, zt), (0, 0, eh)),
            (n1, (px + c_ * PR['nudge']['reach'], py + s_ * PR['nudge']['reach'], zt), (0, 0, eh)),
            (n1 + 60, (px - c_ * 0.04, py - s_ * 0.04, zt + 0.01), (0, 0, eh)),
        ],
    )
    if abs(math.sin(yaw)) * BL > 0.03:
        n_ = bpy.data.objects['nudge']
        n_.animation_data_clear()
        n_.location = (0, 0, 50)  # the other branch: nobody pushes
    if snap:
        fs, endpose = snap
        for k, o in enumerate(obs):
            n = NAMES[k]
            if n.startswith('cheese'):
                i = int(n[-1])
                p0 = np.array(next(b[4] for b in bodies if b[0] == n))
                v = np.array(PR['snap']['v'][i])
                w_ = PR['snap']['w'][i]
                o.rigid_body.kinematic = True
                o.rigid_body.keyframe_insert('kinematic', frame=1)
                o.rigid_body.keyframe_insert('kinematic', frame=fs + 6)
                for f in range(0, 8):
                    q = p0 + (v * f / RATE if f else 0)
                    o.location = [c * S for c in q]
                    o.rotation_euler = (w_[0] * f / RATE, w_[1] * f / RATE, th + w_[2] * f / RATE)
                    o.keyframe_insert('location', frame=fs + f)
                    o.keyframe_insert('rotation_euler', frame=fs + f)
                o.rigid_body.kinematic = False
                o.rigid_body.keyframe_insert('kinematic', frame=fs + 7)
                for fc in curves(o):
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'CONSTANT' if 'kinematic' in fc.data_path else 'LINEAR'
    return obs


def curves(o):
    out = []
    ad = o.animation_data
    if not ad or not ad.action:
        return out
    try:
        return list(ad.action.fcurves)
    except AttributeError:
        for l in ad.action.layers:
            for st in l.strips:
                for cb in st.channelbags:
                    out += list(cb.fcurves)
        return out


def run(obs, steps, stop=None):
    sc = bpy.context.scene
    P = np.zeros((steps, len(obs), 3), np.float64)
    Q = np.zeros((steps, len(obs), 4))
    for k in range(steps):
        sc.frame_set(k + 1)
        for i, o in enumerate(obs):
            m = o.matrix_world
            P[k, i] = m.translation
            q = m.to_quaternion()
            Q[k, i] = q if k == 0 or np.dot(q, Q[k - 1, i]) >= 0 else [-c for c in q]
        if stop and stop(k, P, Q):
            return P[: k + 1] / S, Q[: k + 1]
    return P / S, Q


IE = NAMES.index('end')


def tilt_of(q):
    w, x, y, z = q
    return math.degrees(math.acos(max(-1, min(1, 1 - 2 * (x * x + y * y)))))


STEPS = int(PR['seconds'] * RATE)
FS = None


def hit(k, P, Q):
    return k > PR['nudge']['f0'] and tilt_of(Q[k, IE]) > PR['snap']['tilt']


P, Q = run(world(STEPS), STEPS, hit)
k1 = len(P)
snapped = k1 < STEPS
print('PASS1', k1, 'steps', round(time.time() - T0, 1), 's; end tilt', round(tilt_of(Q[-1, IE]), 1), flush=True)
if snapped and not PR.get('probe'):
    FS = k1 + 1
    P, Q = run(world(STEPS, (FS, None)), STEPS)
T = np.degrees(np.arccos(np.clip(1 - 2 * (Q[:, :, 1] ** 2 + Q[:, :, 2] ** 2), -1, 1)))
V = np.linalg.norm(np.diff(P, axis=0), axis=2) * RATE
w_ = np.zeros((len(P) - 1, len(NAMES)))
d_ = np.abs((Q[1:] * Q[:-1]).sum(2)).clip(0, 1)
w_ = 2 * np.arccos(d_) * RATE
con = []
for i, n in enumerate(NAMES):
    size = max(next(b[2] for b in bodies if b[0] == n))
    a = np.abs(np.diff(w_[:, i])) * size / 2 + np.linalg.norm(np.diff(np.diff(P[:, i], axis=0), axis=0), axis=1) * RATE
    last = -99
    for k in np.nonzero(a > 0.10)[0]:
        if k - last < 6 or a[k] < a[max(0, k - 2) : k + 3].max():
            continue
        last = k
        con.append([int(k + 1), n, round(float(a[k]), 3), [round(float(c), 3) for c in P[k + 1, i]]])
con.sort(key=lambda c: c[0])
fall = {n: (int(np.argmax(T[:, i] > 12)) if (T[:, i] > 12).any() else None) for i, n in enumerate(NAMES) if n[0] in 'abe'}
print(
    'FALL',
    {
        n: fall[n]
        for n in list(fall)
        if n in ('a000', 'a010', 'a020', 'a030', 'a040', 'a050', 'a060', 'a070', 'a080', 'end', 'b000') or n == f'a{len(A) - 1:03d}'
    },
    'row',
    len(A),
    'standing',
    [n for n in fall if fall[n] is None][:12],
)
print(
    'LIME end',
    P[-1, NAMES.index('lime')].round(3),
    'END tilt max before nudge',
    T[: PR['nudge']['f0'], IE].max().round(2),
    'first lime move',
    int(np.argmax(np.linalg.norm(P[:, NAMES.index('lime')] - P[0, NAMES.index('lime')], axis=1) > 0.002)),
    'SNAP',
    FS,
    'contacts',
    len(con),
    'cheese end',
    P[-1, NAMES.index('cheese0')].round(3),
    P[-1, NAMES.index('cheese1')].round(3),
    round(time.time() - T0, 1),
    's',
)
np.savez_compressed(os.path.join(OUT, 'bake.npz'), P=P.astype(np.float32), Q=Q.astype(np.float32))
json.dump(
    {
        'rate': RATE,
        'names': NAMES,
        'kinds': [b[1] for b in bodies],
        'sizes': [b[2] for b in bodies],
        'contacts': con,
        'fall': fall,
        'snap': FS,
        'steps': len(P),
        'rowA': len(A),
        'rowB': len(B),
        'params': PR,
    },
    open(os.path.join(OUT, 'bake.json'), 'w'),
)
