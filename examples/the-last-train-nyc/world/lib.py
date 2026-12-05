# ruff: noqa: F401, F821
# lib.py: what the films share. A film sets SHOTS (its timeline) and P (where its files are), then reads this into its
# own names with exec, so one Blender script draws the film.
import bpy, bmesh, os, sys, json, math, random, time, glob, shutil, subprocess
import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion, noise

T0 = time.time()
pat = json.loads(sys.argv[sys.argv.index('--patch') + 1]) if '--patch' in sys.argv else {}
F0 = pat.get('frame_start', 1)
F1 = pat.get('frame_end', F0)
SHOT = [n for n, (a, b) in SHOTS.items() if a <= F0 <= b][0]
A, B = SHOTS[SHOT]


def sm(a, b, x):
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def mix(a, b, u):
    return a + (b - a) * u


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def D(d):
    return math.radians(d)


def key(pts, f):
    """Smooth keys: [(frame, value), ...]; a value may be a tuple."""
    if f <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if f <= b:
            u = sm(a, b, f)
            return tuple(mix(x, y, u) for x, y in zip(va, vb)) if isinstance(va, tuple) else mix(va, vb, u)
    return pts[-1][1]


sc = bpy.context.scene
R = random.Random(7)


class Gr:
    def __init__(s, tree):
        s.t = tree
        s.t.nodes.clear()

    def n(s, typ, props=None, **ins):
        nd = s.t.nodes.new(typ)
        for k, v in (props or {}).items():
            setattr(nd, k, v)
        for k, v in ins.items():
            sk = nd.inputs[int(k[1:]) if k[0] == '_' else k.replace('_', ' ')]
            if hasattr(v, 'is_output'):
                s.t.links.new(v, sk)
            else:
                sk.default_value = v
        return nd

    def math(s, op, a, b=0.0, c=0.0, clamp=False):
        return s.n('ShaderNodeMath', {'operation': op, 'use_clamp': clamp}, _0=a, _1=b, _2=c).outputs[0]

    def ramp(s, f, pts):
        r = s.n('ShaderNodeValToRGB', _0=f)
        e = r.color_ramp.elements
        while len(e) < len(pts):
            e.new(0.5)
        for i, (p, c) in enumerate(pts):
            e[i].position = p
            e[i].color = tuple(c) + (1,)
        return r.outputs[0]

    def mixc(s, f, a, b, mode='MIX'):
        return s.n('ShaderNodeMixRGB', {'blend_type': mode}, _0=f, _1=a, _2=b).outputs[0]

    def noise(s, vec, scale, detail=3.0, rough=0.5):
        return s.n('ShaderNodeTexNoise', Vector=vec, Scale=scale, Detail=detail, Roughness=rough).outputs[0]

    def bump(s, h, dist, st=1.0, nm=None):
        b = s.n('ShaderNodeBump', Strength=st, Distance=dist, Height=h)
        if nm:
            s.t.links.new(nm, b.inputs['Normal'])
        return b.outputs[0]

    def sstep(s, x, a, b):
        return s.n('ShaderNodeMapRange', {'interpolation_type': 'SMOOTHSTEP'}, _0=x, _1=a, _2=b, _3=0.0, _4=1.0).outputs[0]

    def out(s, sh):
        s.n('ShaderNodeOutputMaterial', Surface=sh)


def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, Gr(m.node_tree)


def img(n):
    return bpy.data.images['tex_' + n]


def put(name, me, loc=(0, 0, 0), rot=(0, 0, 0), m=None, scale=None, parent=None):
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = rot
    if scale:
        o.scale = scale if isinstance(scale, tuple) else (scale,) * 3
    if m:   # a mesh shared by several objects keeps its first material; the others take theirs on the object
        if len(me.materials) == 0 or me.users <= 1:
            me.materials.clear()
            me.materials.append(m)
        elif me.materials[0] != m:
            o.material_slots[0].link = 'OBJECT'
            o.material_slots[0].material = m
    if parent:
        o.parent = parent
    return o


SRC = {o.name: o.data.copy() for o in bpy.data.objects if o.type == 'MESH'}
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)


def prop(name, loc, yaw=0.0, scale=1.0, parts=None, tilt=(0, 0)):
    root = bpy.data.objects.new('p_' + name, None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (D(tilt[0]), D(tilt[1]), D(yaw))
    root.scale = (scale,) * 3
    for n, me in SRC.items():
        if n.rsplit('__', 1)[0] == name and (parts is None or int(n.rsplit('__', 1)[1]) in parts):
            put(n, me, parent=root)
    return root


def rbox(name, dim, r, sub=14, amps=(), freqs=(30, 110), seed=0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=sub, use_grid_fill=True)
    h = Vector(dim) / 2
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        # crowd the rows into the rounded edge, so a small radius is round
        q = Vector(
            [
                math.copysign(h[i] - (h[i] - 0) * (1 - abs(v.co[i])) ** 1.7 if False else abs(v.co[i]) ** 0.55 * h[i], v.co[i])
                for i in range(3)
            ]
        )
        c = Vector([max(-h[i] + r, min(h[i] - r, q[i])) for i in range(3)])
        d = q - c
        if d.length > 1e-9:
            q = c + d.normalized() * r
        for a, f in zip(amps, freqs):
            q += q.normalized() * a * noise.noise(q * f + off)
        v.co = q
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


def quad(name, co, m):
    me = bpy.data.meshes.new(name)
    me.from_pydata(co, [], [(0, 1, 2, 3)])
    me.materials.append(m)
    return put(name, me)


def rod(name, pts, rad, m, seg=8, parent=None):
    """A tube through points; rad is one radius or one for each point."""
    pts = [Vector(p) for p in pts]
    n = len(pts)
    rr = rad if isinstance(rad, (list, tuple)) else [rad] * n
    vs, fs = [], []
    up = Vector((0.31, 0.17, 0.93))
    for i, p in enumerate(pts):
        t = (pts[min(n - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
        x = t.cross(up).normalized()
        y = t.cross(x)
        for k in range(seg):
            a = math.tau * k / seg
            vs.append(p + (x * math.cos(a) + y * math.sin(a)) * rr[i])
    for i in range(n - 1):
        for k in range(seg):
            q = (k + 1) % seg
            fs.append((i * seg + k, i * seg + q, (i + 1) * seg + q, (i + 1) * seg + k))
    fs += [tuple(range(seg))[::-1], tuple((n - 1) * seg + k for k in range(seg))]
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    me.shade_smooth()
    return put(name, me, m=m, parent=parent)


def lathe(name, prof, m, seg=64, wob=0.0, loc=(0, 0, 0), smooth=True):
    """A turned shape from (radius, height) pairs."""
    vs, fs = [], []
    n = len(prof)
    for i, (r, z) in enumerate(prof):
        for k in range(seg):
            a = math.tau * k / seg
            w = 1 + wob * (noise.noise(Vector((math.cos(a) * 1.3, math.sin(a) * 1.3, z * 40 + 3))) if wob else 0)
            vs.append((r * w * math.cos(a), r * w * math.sin(a), z))
    for i in range(n - 1):
        for k in range(seg):
            q = (k + 1) % seg
            fs.append((i * seg + k, i * seg + q, (i + 1) * seg + q, (i + 1) * seg + k))
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    if smooth:
        me.shade_smooth()
    return put(name, me, loc, m=m)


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


def keyed(o, fn, f0=None, f1=None, eps=1.0, scale=False):
    """fn(frame) gives (location, rotation quaternion[, scale]); keys it every eps frames, straight between the keys."""
    o.rotation_mode = 'QUATERNION'
    last = None
    f0 = F0 - 2 if f0 is None else f0
    f1 = F1 + 2 if f1 is None else f1
    for k in range(int(round((f1 - f0) / eps)) + 1):
        f = f0 + k * eps
        v = fn(f)
        o.location = v[0]
        q = v[1]
        if last is not None and q.dot(last) < 0:
            q = -q
        last = q.copy()
        o.rotation_quaternion = q
        o.keyframe_insert('location', frame=f)
        o.keyframe_insert('rotation_quaternion', frame=f)
        if len(v) > 2:
            o.scale = v[2] if not isinstance(v[2], float) else (v[2],) * 3
            o.keyframe_insert('scale', frame=f)


def curves_obj(name, pts, per, rad, m, col=None, parent=None):
    """Hair: pts is (n, per, 3); rad is per radii or (n, per)."""
    n = len(pts)
    hc = bpy.data.hair_curves.new(name)
    hc.add_curves([per] * n)
    hc.position_data.foreach_set('vector', np.asarray(pts, np.float32).ravel())
    r = np.broadcast_to(np.asarray(rad, np.float32), (n, per)).ravel()
    at = hc.attributes.get('radius') or hc.attributes.new('radius', 'FLOAT', 'POINT')
    at.data.foreach_set('value', np.ascontiguousarray(r))
    if col is not None:
        c = np.concatenate([np.asarray(col, np.float32), np.ones((n, 1), np.float32)], 1)
        at = hc.attributes.new('col', 'FLOAT_COLOR', 'CURVE')
        at.data.foreach_set('color', c.ravel())
    hc.materials.append(m)
    o = bpy.data.objects.new(name, hc)
    sc.collection.objects.link(o)
    if parent:
        o.parent = parent
    return o


def camera(cam):
    cd = bpy.data.cameras.new('cam')
    c = bpy.data.objects.new('cam', cd)
    sc.collection.objects.link(c)
    sc.camera = c
    cd.sensor_width = 36
    cd.dof.use_dof = True
    cd.dof.aperture_blades = 9
    cd.clip_start = 0.002
    for f in range(F0 - 2, F1 + 3):
        p, t_, lens, st, fo = cam(f)[:5]
        p, t_, fo = Vector(p), Vector(t_), Vector(fo)
        d_ = t_ - p
        c.location = p
        c.rotation_euler = d_.to_track_quat('-Z', 'Y').to_euler('XYZ', c.rotation_euler)
        cd.lens = lens
        cd.dof.aperture_fstop = st
        cd.dof.focus_distance = max(0.01, (fo - p).dot(d_.normalized()))
        for q in ('location', 'rotation_euler'):
            c.keyframe_insert(q, frame=f)
        cd.keyframe_insert('lens', frame=f)
        cd.dof.keyframe_insert('focus_distance', frame=f)
    return c


def straight():
    for a_ in bpy.data.actions:
        try:
            fcs = list(a_.fcurves)
        except AttributeError:
            fcs = [c for l in a_.layers for s_ in l.strips for cb in s_.channelbags for c in cb.fcurves]
        for c in fcs:
            for kp in c.keyframe_points:
                kp.interpolation = 'LINEAR'


def scene_numbers():
    """What the shot built, in numbers: where each thing stands, each mesh and hair (middle and spread), lights, lens, materials."""
    out, seen = {}, set()

    def points(coll, attr='co'):
        a = np.empty(len(coll) * 3, np.float32)
        coll.foreach_get(attr, a)
        a = a.reshape(-1, 3).astype(np.float64)
        return [len(a), *a.mean(0), *a.std(0)] if len(a) else [0]

    for o in sc.objects:
        row = [v for r in o.matrix_world for v in r] + [o.hide_render]
        d = o.data
        if d is not None and (o.type, d.name) not in seen:
            seen.add((o.type, d.name))
            if o.type == 'MESH':
                row += points(d.vertices)
                for k in d.shape_keys.key_blocks if d.shape_keys else ():
                    row += [k.value, *points(k.data)]
            elif o.type == 'CURVES':
                row += points(d.position_data, 'vector')
            elif o.type == 'CAMERA':
                row += [d.lens, d.dof.focus_distance, d.dof.aperture_fstop]
            elif o.type == 'LIGHT':
                row += [d.energy, *d.color]
        out['object ' + o.name] = row
    for m in [m for m in bpy.data.materials if m.use_nodes] + [sc.world]:
        row = out['material ' + m.name] = []
        for n in m.node_tree.nodes:
            for i in n.inputs:
                v = getattr(i, 'default_value', None)
                if isinstance(v, (int, float)):
                    row.append(v)
                elif hasattr(v, '__len__') and not isinstance(v, str):
                    row += list(v)
    out['exposure'] = [sc.view_settings.exposure]
    return {k: [round(float(v), 7) for v in row] for k, row in sorted(out.items())}


def render_setup(expo, on_frame=None, shutter=0.45, bounces=10, look='AgX - Medium High Contrast'):
    sc.render.engine = 'CYCLES'
    c = sc.cycles
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.012
    c.use_denoising = True
    c.denoiser = 'OPENIMAGEDENOISE'
    c.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    c.max_bounces = bounces
    c.diffuse_bounces = 3
    c.glossy_bounces = 4
    c.transmission_bounces = 8
    c.transparent_max_bounces = 16
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.sample_clamp_indirect = 4.0
    c.sample_clamp_direct = 20.0
    try:
        sc.cycles_curves.shape = 'RIBBONS'
    except Exception as ex:
        print('curves', ex)
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = shutter
    sc.render.use_persistent_data = True
    sc.render.fps = 24
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = 'AgX'
    for lk in (look, look.replace('AgX - ', '')):
        try:
            sc.view_settings.look = lk
            break
        except TypeError:
            pass
    sc.view_settings.exposure = expo
    if on_frame:

        def h(s, dg=None):
            if abs(s.frame_subframe) > 1e-4 or not A - 3 <= s.frame_current <= B + 3:
                return
            on_frame(s.frame_current)

        bpy.app.handlers.frame_change_post.append(h)
    sc.frame_set(F0)
    if F0 == F1:
        os.makedirs('out', exist_ok=True)
        with open('out/scene_%04d.json' % F0, 'w') as fh:
            json.dump(scene_numbers(), fh)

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
    print('BUILT shot', SHOT, 'frames', F0, F1, 'objects', len(bpy.data.objects), 'in', round(time.time() - T0, 1), 's', flush=True)
