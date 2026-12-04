# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# shots.py: the fifteen cameras (each follows the game's positions, so an edit to the log moves them too), the sand
# under each shot, the sand the fans throw, the dust behind them, the low sun and the sky.
S7, S1 = 'seven', 'one'


def ev(name, what, default):
    return next((t for t, c, w in EVENTS if c == name and w == what), default)


CHOKE, BACK, BUMP = ev(S7, 'choke', 342), ev(S1, 'back', 9999), ev(S1, 'bump', 9999)
HELPED = BUMP < 9999


def eye(c, f):
    return cpos(c, f) + cup(c, f) * 0.056 + cfwd(c, f) * 0.12  # between its lamps


def mid(f):
    return (cpos(S7, f) + cpos(S1, f)) / 2


def sp(c, f, w=5):
    return smooth(lambda g: cpos(c, g), f, w)


def flagp(side=0.0):
    p, tg, lf = path(FLAG)
    q = p + lf * side
    q.z = Hs(q)
    return q


def on_ground(v, up=0.0):
    v = Vector(v)
    v.z = Hs(v) + up
    return v


def cam_for(f):
    """Each shot: (camera, aim, lens mm, f-stop, focus point)."""
    if SHOT == 1:  # locked: the start line; the flag far up the dune
        m = mid(1)
        fw = cfwd(S7, 1)
        lf = cleft(S7, 1)
        p = on_ground(m - fw * 0.85 - lf * 0.16, 0.075)
        t = m + fw * 1.6 + Vector((0, 0, 0.035))
        fo = eye(S7, 1).lerp(flagp(), sm(52, 86, f))
        return p, t, 40, 2.8, fo
    if SHOT == 2:  # behind the old one as its fan wakes
        s = cpos(S7, 104)
        fw = cfwd(S7, 104)
        lf = cleft(S7, 104)
        p = on_ground(s - fw * 0.34 - lf * 0.07, 0.085)
        return p, s + Vector((0, 0, 0.09)) + fw * 0.05, 32, 4.0, s + Vector((0, 0, 0.1)) - fw * 0.1
    if SHOT == 3:  # alongside, low: the new one pulls ahead
        m = sp(S7, f) * 0.6 + sp(S1, f) * 0.4
        lf = cleft(S7, f)
        fw = cfwd(S7, f)
        p = on_ground(m - lf * 1.05 - fw * 0.15, 0.07)
        return p, m + Vector((0, 0, 0.05)) + fw * 0.12, 55, 2.8, sp(S7, f) + Vector((0, 0, 0.05))
    if SHOT == 4:  # its face, in the other's sand
        s = sp(S7, f, 3)
        fw = cfwd(S7, f)
        lf = cleft(S7, f)
        p = on_ground(s + fw * 0.46 - lf * 0.13, 0.065)
        return p, s + Vector((0, 0, 0.055)), 80, 4.0, eye(S7, f)
    if SHOT == 5:  # the old turbo: it comes at the lens
        s = sp(S7, f, 3)
        fw = cfwd(S7, f)
        lf = cleft(S7, f)
        d = 1.15 - 0.028 * (f - A)
        p = on_ground(s + fw * d - lf * 0.20, 0.04)
        return p, s + Vector((0, 0, 0.05)), 40, 2.8, eye(S7, f)
    if SHOT == 6:  # between the two rocks: the pan
        g = (A + B) // 2
        s = cpos(S7, g)
        lf = cleft(S7, g)
        p = on_ground(s - lf * 0.95 + cfwd(S7, g) * 0.2, 0.055)
        return p, sp(S7, f, 3) + Vector((0, 0, 0.05)), 85, 2.8, sp(S7, f, 3) + Vector((0, 0, 0.05))
    if SHOT == 7:  # over its shoulder: the dune, the flags on top
        s = sp(S7, f, 4)
        fw = cfwd(S7, f)
        lf = cleft(S7, f)
        p = on_ground(s - fw * 0.75 + lf * 0.18, 0.20)
        return p, s + fw * 2.6 + Vector((0, 0, 0.18)), 30, 4.0, s + Vector((0, 0, 0.05))
    if SHOT == 8:  # the climb, from the side of the face
        g = (A + B) // 2 + 6
        s = cpos(S7, g)
        lf = cleft(S7, g)
        p = on_ground(s - lf * 0.9 - cfwd(S7, g) * 0.15, 0.06)
        return p, sp(S7, f, 4) + Vector((0, 0, 0.05)), 50, 2.8, sp(S7, f, 4) + Vector((0, 0, 0.05))
    if SHOT == 9:  # it stops; the other goes by
        s = cpos(S7, CHOKE)
        fw = cfwd(S7, CHOKE)
        lf = cleft(S7, CHOKE)
        p = on_ground(s + fw * 0.48 - lf * 0.30, 0.05)
        return p, sp(S7, f, 3) + Vector((0, 0, 0.05)), 50, 2.8, eye(S7, f)
    if SHOT == 10:  # beside its eyes, up the slope: the other at the top, turning round
        s = cpos(S7, A)
        fw = cfwd(S7, A)
        lf = cleft(S7, A)
        p = on_ground(s - lf * 0.27 + fw * 0.10, 0.045)
        o = cpos(S1, (A + B) // 2) + Vector((0, 0, 0.05))
        return p, o, 70, 4.0, o
    if SHOT == 11:  # still; a shape goes by behind it
        s = cpos(S7, A)
        fw = cfwd(S7, A)
        lf = cleft(S7, A)
        p = on_ground(s - lf * 0.42 + fw * 0.06, 0.045)
        return p, s + lf * 0.15 + Vector((0, 0, 0.05)), 65, 4.0, s - lf * 0.075 + Vector((0, 0, 0.05))
    if SHOT == 12:  # its tail and its dead fan; something comes from behind
        s = cpos(S7, A)
        fw = cfwd(S7, A)
        lf = cleft(S7, A)
        p = on_ground(s - fw * 0.24 - lf * 0.33, 0.085)
        return p, s - fw * 0.07 + Vector((0, 0, 0.08)), 45, 3.2, s - fw * 0.1 + Vector((0, 0, 0.08))
    if SHOT == 13:  # two fans: up the face together
        m = sp(S7, f, 4) * 0.5 + sp(S1, f, 4) * 0.5
        fw = cfwd(S7, f)
        lf = cleft(S7, f)
        p = on_ground(m - lf * 1.0 - fw * 0.1, 0.13)
        return p, m + Vector((0, 0, 0.05)), 45, 3.2, m + Vector((0, 0, 0.05))
    if SHOT == 14:  # over the crest, at the lens
        q = flagp()
        tg = path(FLAG)[1]
        p = on_ground(q + tg * 0.42 - path(FLAG)[2] * 0.05, 0.035)
        t = sp(S7, f, 3) + Vector((0, 0, 0.05))
        return p, t, 40, 4.0, eye(S7, f)
    if SHOT == 15:  # the end: a long calm look back from the crest
        q = flagp()
        tg, lf = path(FLAG)[1], path(FLAG)[2]
        p = on_ground(q + tg * 0.95 - lf * 0.55, 0.20)
        t = q - tg * 0.35 + Vector((0, 0, 0.03))
        p = p.lerp(q + Vector((0, 0, 0.14)), 0.16 * sm(A, B, f))
        return p, t, 38 + 6 * sm(A, B, f), 4.0, cpos(S7, f) + Vector((0, 0, 0.05))


CAM = camera(cam_for)
# ------------------------------------------------------------------ the sand under this shot: fine where the lens looks, coarse to the horizon
pts = (
    [Vector(cam_for(f)[0]) for f in range(A, B + 1, 4)]
    + [cpos(c, f) for c in NAMES for f in range(A, B + 1, 4)]
    + [Vector(cam_for(f)[1]) for f in range(A, B + 1, 4)]
)
xs, ys = [p.x for p in pts], [p.y for p in pts]
x0, x1, y0, y1 = min(xs) - 0.7, max(xs) + 0.7, min(ys) - 0.7, max(ys) + 0.7
if SHOT in (7, 15, 1):
    x1 = max(x1, path(FLAG)[0].x + 1.5)
st = max(0.004, math.sqrt((x1 - x0) * (y1 - y0) / 260000))


def axis(lo, hi, a, b, s):
    return np.unique(
        np.concatenate([a - (a - lo) * np.linspace(0, 1, 60) ** 2.2, np.arange(a, b, s), b + (hi - b) * np.linspace(0, 1, 60) ** 2.2])
    )


ax_, ay_ = axis(-60, 80, x0, x1, st), axis(-60, 60, y0, y1, st)
X, Y = np.meshgrid(ax_, ay_, indexing='ij')
Z = H(X, Y)
n, k = X.shape
i_ = np.arange(n * k).reshape(n, k)
fs = np.stack([i_[:-1, :-1], i_[1:, :-1], i_[1:, 1:], i_[:-1, 1:]], -1).reshape(-1, 4)
me = bpy.data.meshes.new('ground')
me.from_pydata(np.stack([X, Y, Z], -1).reshape(-1, 3).tolist(), [], fs.tolist())
me.shade_smooth()
put('ground', me, m=M_SAND)
print('NOTE ground', n, k, 'step', round(st, 4), flush=True)
# ------------------------------------------------------------------ what the fans throw: grains of sand, each its own little arc
M_GRAIN = simple('grain', (0.62, 0.40, 0.26), 0.8)
ng = bpy.data.node_groups.new('pts', 'GeometryNodeTree')
ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
gi = ng.nodes.new('NodeGroupInput')
go_ = ng.nodes.new('NodeGroupOutput')
m2p = ng.nodes.new('GeometryNodeMeshToPoints')
ra = ng.nodes.new('GeometryNodeInputNamedAttribute')
ra.data_type = 'FLOAT'
ra.inputs['Name'].default_value = 'r'
smat = ng.nodes.new('GeometryNodeSetMaterial')
smat.inputs['Material'].default_value = M_GRAIN
ng.links.new(gi.outputs[0], m2p.inputs['Mesh'])
ng.links.new(ra.outputs['Attribute'], m2p.inputs['Radius'])
ng.links.new(m2p.outputs[0], smat.inputs[0])
ng.links.new(smat.outputs[0], go_.inputs[0])
NG_ = 900
LIFE = 0.75
RG = np.random.RandomState(11)
SEEDS = {c: (RG.uniform(0, 1, NG_), RG.normal(0, 1, (NG_, 3)), RG.uniform(0.0005, 0.0016, NG_)) for c in NAMES}
GRAIN = {}
for c in NAMES:
    me = bpy.data.meshes.new('grains_' + c)
    me.from_pydata([(0, 0, -5)] * NG_, [], [])
    a_ = me.attributes.new('r', 'FLOAT', 'POINT')
    o = put('grains_' + c, me)
    md = o.modifiers.new('pts', 'NODES')
    md.node_group = ng
    GRAIN[c] = o


def grains(fr):
    t = fr / 24.0
    for c in NAMES:
        u0, rnd, rad = SEEDS[c]
        te = t - ((t - u0 * LIFE) % LIFE)
        age = t - te
        fe = te * 24.0  # each grain is born once a lifetime, at its own phase
        P0 = np.array([at_(POS[c], q) for q in fe])
        FW_ = np.array([at_(FWD[c], q) for q in fe])
        UP_ = np.array([at_(UP[c], q) for q in fe])
        LF_ = np.cross(UP_, FW_)
        fan = np.array([lift(c, q) for q in fe])
        vv = np.abs(np.array([at_(VEL[c], q) for q in fe]))
        side = np.sign(rnd[:, 1]) * (0.07 + 0.012 * np.abs(rnd[:, 1]))
        back = -0.11 - 0.02 * np.abs(rnd[:, 0])
        start = P0 + FW_ * back[:, None] + LF_ * side[:, None] + UP_ * 0.004
        vel = (
            -FW_ * (0.5 + 0.5 * np.abs(rnd[:, 0]))[:, None]
            + LF_ * (np.sign(rnd[:, 1]) * (0.35 + 0.25 * np.abs(rnd[:, 1])))[:, None]
            + UP_ * (0.35 + 0.3 * np.abs(rnd[:, 2]))[:, None]
        ) * (0.4 + 0.9 * fan * (0.3 + vv))[:, None]
        p = start + vel * age[:, None] + np.array([0, 0, -4.9]) * (age**2)[:, None]
        gz = H(p[:, 0], p[:, 1], False)
        p[:, 2] = np.maximum(p[:, 2], gz - 0.001)
        alive = (fan > 0.25) & (age < LIFE * (0.5 + 0.5 * np.abs(rnd[:, 2]) / 2.5)) & ((fan * (0.25 + vv)) > 0.3 * np.abs(rnd[:, 0]))
        me = GRAIN[c].data
        me.vertices.foreach_set('co', p.astype(np.float32).ravel())
        me.attributes['r'].data.foreach_set('value', np.where(alive, rad, 0.0).astype(np.float32))
        me.update()


def gh(s, dg=None):
    grains(s.frame_current + s.frame_subframe)


bpy.app.handlers.frame_change_pre.append(gh)
# ------------------------------------------------------------------ the dust: a soft cloud trailing each craft, as thick as its fan and its speed
for c in NAMES:
    m, g = mat('dust_' + c)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Location=(0, 0, 0))
    mp.inputs['Location'].default_value = (0, 0, 0)
    dn = g.n('ShaderNodeTexNoise', Vector=mp.outputs[0], Scale=6.0, Detail=4.0, Roughness=0.6).outputs[0]
    r_ = g.n('ShaderNodeVectorMath', {'operation': 'LENGTH'}, _0=tc).outputs[1]
    fall = g.sstep(r_, 1.0, 0.25)
    dens = g.math('MULTIPLY', g.math('MULTIPLY', g.sstep(dn, 0.42, 0.75), fall), 1.0)
    vol = g.n('ShaderNodeVolumePrincipled', Color=(0.80, 0.58, 0.40, 1), Density=dens, Anisotropy=0.55)
    m.node_tree.nodes.new('ShaderNodeOutputMaterial')
    out = [q for q in m.node_tree.nodes if q.type == 'OUTPUT_MATERIAL'][-1]
    m.node_tree.links.new(vol.outputs[0], out.inputs['Volume'])
    dm = m.node_tree.nodes[[q.name for q in m.node_tree.nodes if q.type == 'MATH'][-1]].inputs[1]
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    me = bpy.data.meshes.new('dust')
    bm.to_mesh(me)
    bm.free()
    o = put('dust_' + c, me, m=m)

    def dk(f, c=c):
        p = cpos(c, f)
        fw = cfwd(c, f)
        u = cup(c, f)
        vv = abs(at_(VEL[c], f))
        a = lift(c, f) * min(1.0, 0.2 + vv)
        L_ = 0.10 + 0.22 * a
        q = Matrix((fw, u.cross(fw), u)).transposed().to_quaternion()
        return p - fw * (0.12 + L_ * 0.8) + u * 0.03, q, Vector((L_, 0.10 + 0.05 * a, 0.045 + 0.03 * a))

    keyed(o, dk, scale=True)
    for f in range(F0 - 2, F1 + 3):
        vv = abs(at_(VEL[c], f))
        dm.default_value = 26.0 * lift(c, f) * min(1.0, 0.15 + vv) ** 1.5
        dm.keyframe_insert('default_value', frame=f)
        mp.inputs['Location'].default_value = (f * 0.05, 0, f * 0.012)
        mp.inputs['Location'].keyframe_insert('default_value', frame=f)
# ------------------------------------------------------------------ the low sun, and the sky it sets in
SUN_AZ, SUN_EL = math.radians(PR['sun'][0]), math.radians(PR['sun'][1])
TOSUN = Vector((math.cos(SUN_EL) * math.cos(SUN_AZ), math.cos(SUN_EL) * math.sin(SUN_AZ), math.sin(SUN_EL)))
l = bpy.data.lights.new('sun', 'SUN')
l.energy = PR['sun'][2]
l.color = (1.0, 0.70, 0.46)
l.angle = D(0.7)
o = bpy.data.objects.new('sun', l)
sc.collection.objects.link(o)
o.rotation_euler = (-TOSUN).to_track_quat('-Z', 'Y').to_euler()
hd = img('aarfontein_dusk')
W_, H_ = hd.size
px = np.empty(W_ * H_ * 4, np.float32)
hd.pixels.foreach_get(px)
px = px.reshape(H_, W_, 4)
lum = px[:, :, :3].sum(2)
lum[: H_ // 2 - 2] = 0
j, i = np.unravel_index(int(np.argmax(lum)), lum.shape)
az_h = (0.5 - i / W_) * math.tau
el_h = (j / H_ - 0.5) * math.pi
ROT = az_h - SUN_AZ
print('NOTE hdri sun at', round(math.degrees(az_h), 1), round(math.degrees(el_h), 1), 'turned by', round(math.degrees(ROT), 1), flush=True)
w = sc.world
w.use_nodes = True
g = Gr(w.node_tree)
vec = g.n('ShaderNodeMapping', Vector=g.n('ShaderNodeTexCoord').outputs['Generated'], Rotation=(0, 0, ROT)).outputs[0]
env = g.n('ShaderNodeTexEnvironment', {'image': hd}, _0=vec).outputs[0]
g.n('ShaderNodeOutputWorld', Surface=g.n('ShaderNodeBackground', Color=env, Strength=PR['sky']).outputs[0])
render_setup(PR['exposure'], shutter=0.5, bounces=8)
straight()
