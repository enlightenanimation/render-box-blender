# ruff: noqa: F401, F821  (film.py reads lib.py and its own parts into one script with exec, so names come from them)
# "Weather in a Jar": one script, fourteen shots, 600 frames at 24 a second. Runs on kit.blend (op blender.render). Metres.
# A mouse on a hot windowsill wants a drink; its dish is dry. The only water in the house is a storm sealed in a jar.
# The storm sees it, and breaks the glass. Where the crack faces decides where the rain falls.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())


def islands(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    seen, out = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        st, isl = [v], []
        while st:
            q = st.pop()
            if q.index in seen:
                continue
            seen.add(q.index)
            isl.append(q.index)
            st += [e.other_vert(q) for e in q.link_edges]
        out.append(isl)
    bm.free()
    return out


PR = json.load(open(P('params.json')))
CRACK = PR['crack_deg']  # the one number: which way the crack in the glass faces
J = Vector((0.10, -0.02, 0.0))
JR, JH, JT = 0.060, 0.178, 0.004  # the jar: centre, outer radius, height of the glass, wall
DSH = Vector((-0.11, -0.065, 0.0))
DR = 0.034  # the dish
WIN_Y, GAP, OPEN = 0.13, 0.20, (-0.42, 0.42)  # the window's plane; the raised sash leaves the sill open this high
BREAK, CRACK0 = 414, 389  # the frame the glass gives, and the frame its crack starts
CD = Vector((math.cos(D(CRACK)), math.sin(D(CRACK)), 0.0))  # the way the crack faces, and the way the storm leaves
rel = DSH - J
S_D = rel.dot(CD)
OFF = (rel - CD * S_D).length
WET = S_D > 0 and OFF < DR * 1.6  # does the storm's way pass over the dish? geometry, not a flag
if WET:
    END = J + CD * S_D
else:
    s_w = (WIN_Y - J.y) / CD.y if CD.y > 0.05 else 0.35
    END = J + CD * (s_w + 0.30)  # it drifts on, through the open window if it meets it
OUT = (not WET) and CD.y > 0.05 and OPEN[0] < (J + CD * ((WIN_Y - J.y) / max(CD.y, 0.05))).x < OPEN[1]
print('NOTE crack', CRACK, 'WET', WET, 'OUT', OUT, 'over dish at', round(S_D, 3), 'off', round(OFF, 3), flush=True)
FLASH = [(109, 1.0), (118, 0.35), (171, 0.55), (236, 0.4), (292, 0.6), (366, 0.25), (397, 0.18), (BREAK, 1.3), (452, 0.5), (523, 0.3)]


def flash(f):
    e = 0.0
    for f0, a in FLASH:
        d = f - f0
        if -0.01 <= d < 4:
            e = max(e, a * (1.0 if d < 1 else (0.25 if d < 2 else (0.7 if d < 3 else 0.12))))
    return e


# the storm's way: in the jar until the glass gives, then out through the crack, along CD
def cloud_at(f):
    """Centre and size of the storm at frame f."""
    if f < BREAK:
        return J + Vector((0, 0, 0.122 + 0.004 * math.sin(f * 0.07))), 1.0
    u = sm(BREAK, BREAK + 60, f)
    p = J + Vector((0, 0, 0.122)) + (END - J) * u + Vector((0, 0, 0.030 * u + (0.10 * sm(BREAK + 90, 600, f) if not WET else 0)))
    size = 1.0 + 0.55 * sm(BREAK, BREAK + 30, f) - (0.55 * sm(470, 600, f) if WET else 0.25 * sm(500, 600, f))
    return p, size


def rain_rate(f):
    if f < BREAK:
        return 1.0
    return 1.6 * sm(BREAK + 4, BREAK + 16, f) * (1 - 0.85 * sm(500, 590, f))


def dish_level(f):
    return 0.0085 * sm(BREAK + 30, 560, f) if WET else 0.0


# ------------------------------------------------------------------ materials
def tmat(name, tex, scale, tint=(1, 1, 1), sat=1.0, val=1.0, bump=1.0, rough=None, proj=0.15):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': proj}, _0=mp).outputs[0]

    c = g.mixc(1.0, g.n('ShaderNodeHueSaturation', Color=t('_diff'), Saturation=sat, Value=val).outputs[0], tint + (1,), 'MULTIPLY')
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=t('_nor')).outputs[0]
    have = 'tex_' + tex + '_arm' in bpy.data.images
    ro = (
        g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1]
        if have
        else (t('_rough') if 'tex_' + tex + '_rough' in bpy.data.images else 0.7)
    )
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro if rough is None else rough, Normal=nm)
    g.out(b.outputs[0])
    return m, g, b


M_SILL, g_sill, b_sill = tmat('sill', 'wood_peeling_paint_weathered', 0.55, (1.0, 0.97, 0.90), 0.8, 1.0, 1.0)
M_WALL = tmat('wall', 'white_plaster_rough_01', 0.9, (1.0, 0.95, 0.88), 0.6, 0.95, 0.8)[0]


def glassm(name, beads=0.0, rough=0.02, shadow=False):
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    nm = None
    if beads:
        vo = g.n('ShaderNodeTexVoronoi', {'feature': 'F1'}, Vector=tc, Scale=210.0, Randomness=1.0)
        dome = g.math('POWER', g.math('SUBTRACT', 1.0, g.math('MULTIPLY', vo.outputs[0], 2.6, clamp=True)), 0.5)
        mask = g.math('GREATER_THAN', g.noise(tc, 9.0, 2.0), 0.62)
        nm = g.bump(g.math('MULTIPLY', dome, mask), 0.0012, beads)
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.97, 0.99, 0.98, 1), Roughness=rough, IOR=1.47, Transmission_Weight=1.0)
    if nm:
        g.t.links.new(nm, b.inputs['Normal'])
    if shadow:  # the sun reaches what is inside the jar: shadow rays pass the glass, lightly tinted
        lp = g.n('ShaderNodeLightPath')
        tr = g.n('ShaderNodeBsdfTransparent', Color=(0.88, 0.90, 0.90, 1))
        g.out(g.n('ShaderNodeMixShader', _0=lp.outputs['Is Shadow Ray'], _1=b.outputs[0], _2=tr.outputs[0]).outputs[0])
        return m
    g.out(b.outputs[0])
    return m


M_GLASS = glassm('glass', 0.4, shadow=True)
M_PANE = glassm('pane', 0.0, 0.05)


def waterm(name, ripple=0.0):
    m, g = mat(name)
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.85, 0.92, 0.95, 1), Roughness=0.01, IOR=1.333, Transmission_Weight=1.0)
    if ripple:
        tc = g.n('ShaderNodeTexCoord').outputs['Object']
        nz = g.n('ShaderNodeTexNoise', {'noise_dimensions': '4D'}, Vector=tc, Scale=140.0, Detail=1.0, W=0.0)
        m['ripple'] = nz.name
        g.t.links.new(g.bump(nz.outputs[0], 0.0006, ripple), b.inputs['Normal'])
    g.out(b.outputs[0])
    return m


M_WATER = waterm('water')
M_DWATER = waterm('dishwater', 0.6)
M_RAIN, g = mat('rain')
g.out(
    g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.92, 0.95, 1.0, 1), Roughness=0.08, IOR=1.333, Transmission_Weight=0.55).outputs[0]
)  # half clear, so a falling drop catches the light


def plain(name, col, rough=0.4, metal=0.0, spec=0.5):
    m, g = mat(name)
    g.out(
        g.n('ShaderNodeBsdfPrincipled', Base_Color=tuple(col) + (1,), Roughness=rough, Metallic=metal, Specular_IOR_Level=spec).outputs[0]
    )
    return m


M_LID = plain('lid', (0.62, 0.55, 0.42), 0.32, 1.0)
M_PAINT = plain('paint', (0.86, 0.84, 0.78), 0.55)


def ceramic():
    m, g = mat('dish')
    geo = g.n('ShaderNodeNewGeometry').outputs['Position']
    xy = g.n('ShaderNodeVectorMath', {'operation': 'SUBTRACT'}, _0=geo, _1=tuple(DSH)).outputs[0]
    r = g.n(
        'ShaderNodeVectorMath',
        {'operation': 'LENGTH'},
        _0=g.n('ShaderNodeVectorMath', {'operation': 'MULTIPLY'}, _0=xy, _1=(1, 1, 0)).outputs[0],
    ).outputs[1]
    ring = g.math(
        'MULTIPLY', g.sstep(r, 0.012, 0.016), g.math('SUBTRACT', 1.0, g.sstep(r, 0.019, 0.023))
    )  # where the water dried: a pale crust
    rim = g.sstep(r, 0.031, 0.0335)
    c = g.mixc(rim, g.mixc(ring, (0.93, 0.92, 0.88, 1), (0.80, 0.76, 0.66, 1)), (0.30, 0.42, 0.62, 1))
    crz = g.bump(
        g.math('LESS_THAN', g.n('ShaderNodeTexVoronoi', {'feature': 'DISTANCE_TO_EDGE'}, Vector=geo, Scale=180.0).outputs[0], 0.02),
        0.0002,
        0.3,
    )
    g.out(
        g.n(
            'ShaderNodeBsdfPrincipled',
            Base_Color=c,
            Roughness=g.math('ADD', 0.06, g.math('MULTIPLY', ring, 0.5)),
            Coat_Weight=0.4,
            Normal=crz,
        ).outputs[0]
    )
    return m


M_DISH = ceramic()


def cloudm():
    m, g = mat('cloud')
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    nz = g.n('ShaderNodeTexNoise', {'noise_dimensions': '4D'}, Vector=tc, Scale=2.2, Detail=6.0, Roughness=0.62, W=0.0)
    m['nz'] = nz.name
    r = g.n(
        'ShaderNodeVectorMath',
        {'operation': 'LENGTH'},
        _0=g.n('ShaderNodeVectorMath', {'operation': 'MULTIPLY'}, _0=tc, _1=(1.0, 1.0, 1.35)).outputs[0],
    ).outputs[1]
    d = g.math('MULTIPLY', g.math('SUBTRACT', g.math('ADD', nz.outputs[0], 0.38), r), 3.0, clamp=True)
    dens = g.math('MULTIPLY', g.math('POWER', d, 1.3), 380.0)
    m['dens'] = dens.node.name if hasattr(dens, 'node') else ''
    sct = g.n('ShaderNodeVolumeScatter', Color=(0.76, 0.78, 0.82, 1), Density=dens, Anisotropy=0.35)
    ab = g.n('ShaderNodeVolumeAbsorption', Color=(0.50, 0.53, 0.58, 1), Density=g.math('MULTIPLY', dens, 0.20))
    v = g.n('ShaderNodeAddShader', _0=sct.outputs[0], _1=ab.outputs[0])
    g.n('ShaderNodeOutputMaterial', Volume=v.outputs[0])
    return m


M_CLOUD = cloudm()


def emitm(name, col, e):
    m, g = mat(name)
    g.out(g.n('ShaderNodeEmission', Color=tuple(col) + (1,), Strength=e).outputs[0])
    return m


M_BOLT = emitm('bolt', (0.80, 0.86, 1.0), 60.0)


def fracturem():  # glass to air: a crack is a thin gap of air in the glass
    m, g = mat('fracture')
    g.out(g.n('ShaderNodeBsdfGlass', Color=(0.97, 0.99, 0.98, 1), Roughness=0.0, IOR=1.0 / 1.47).outputs[0])
    return m


M_FRACT = fracturem()


# ------------------------------------------------------------------ the sill, the wall and the window
def box(name, lo, hi, m, r=0.002):
    lo, hi = Vector(lo), Vector(hi)
    o = put(name, rbox(name, tuple(hi - lo), r, 6), tuple((lo + hi) / 2), m=m)
    return o


box('sill', (-0.9, -0.17, -0.035), (0.9, WIN_Y + 0.01, 0.0), M_SILL, 0.004)
box('nose', (-0.9, -0.19, -0.05), (0.9, -0.165, 0.004), M_SILL, 0.006)
box('outsill', (-0.9, WIN_Y + 0.10, -0.06), (0.9, WIN_Y + 0.26, -0.03), M_SILL, 0.004)
for lo, hi in (
    ((-2.0, WIN_Y, -0.4), (OPEN[0], WIN_Y + 0.12, 2.0)),
    ((OPEN[1], WIN_Y, -0.4), (2.0, WIN_Y + 0.12, 2.0)),
    ((OPEN[0], WIN_Y, 0.95), (OPEN[1], WIN_Y + 0.12, 2.0)),
):
    box('wall', lo, hi, M_WALL, 0.003)
box('wallbelow', (-2.0, -0.19, -0.9), (2.0, -0.17, -0.05), M_WALL)
for x0, x1 in ((OPEN[0], OPEN[0] + 0.045), (OPEN[1] - 0.045, OPEN[1])):
    box('stile', (x0, WIN_Y + 0.02, GAP), (x1, WIN_Y + 0.06, 0.95), M_PAINT)
box('rail', (OPEN[0], WIN_Y + 0.02, GAP), (OPEN[1], WIN_Y + 0.065, GAP + 0.045), M_PAINT)
box('mid', (-0.012, WIN_Y + 0.025, GAP), (0.012, WIN_Y + 0.055, 0.95), M_PAINT)
box('cross', (OPEN[0], WIN_Y + 0.025, 0.58), (OPEN[1], WIN_Y + 0.055, 0.605), M_PAINT)
quad(
    'pane',
    [
        (OPEN[0], WIN_Y + 0.04, GAP + 0.04),
        (OPEN[1], WIN_Y + 0.04, GAP + 0.04),
        (OPEN[1], WIN_Y + 0.04, 0.95),
        (OPEN[0], WIN_Y + 0.04, 0.95),
    ],
    M_PANE,
)


# ------------------------------------------------------------------ props: the scanned plant, the watering can, the clay pot
def grounded(name, loc, yaw, size, axis=2):
    ks = [k for k in SRC if k.rsplit('__', 1)[0] == name]
    co = np.concatenate([np.array([v.co for v in SRC[k].vertices]) for k in ks])
    lo, hi = co.min(0), co.max(0)
    s = size / float(hi[axis] - lo[axis])
    root = bpy.data.objects.new('p_' + name, None)
    sc.collection.objects.link(root)
    root.location = loc
    root.rotation_euler = (0, 0, D(yaw))
    root.scale = (s,) * 3
    for k in ks:
        o = put(k, SRC[k], parent=root)
        o.location = (-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])
    return root


grounded('potted_plant_01', (-0.40, 0.05, 0.0), 30, 0.30)
grounded('watering_can_metal_01', (0.43, 0.03, 0.0), 200, 0.20)
grounded('planter_pot_clay', (0.30, 0.07, 0.0), 0, 0.075)
for m in bpy.data.materials:  # the plant has had no water for days: its leaves go dull and yellow
    n_ = m.name.lower()
    b = next((q for q in m.node_tree.nodes if q.type == 'BSDF_PRINCIPLED'), None) if m.use_nodes else None
    if b and 'plant' in n_ and b.inputs['Base Color'].links:
        l_ = b.inputs['Base Color'].links[0].from_socket
        mx_ = m.node_tree.nodes.new('ShaderNodeMixRGB')
        mx_.blend_type = 'MULTIPLY'
        mx_.inputs[0].default_value = 1.0
        mx_.inputs[2].default_value = (1.0, 0.86, 0.55, 1)
        m.node_tree.links.new(l_, mx_.inputs[1])
        m.node_tree.links.new(mx_.outputs[0], b.inputs['Base Color'])
# ------------------------------------------------------------------ the dish
prof = [
    (0.0, 0.0015),
    (0.020, 0.0015),
    (0.024, 0.0022),
    (0.030, 0.0065),
    (0.0335, 0.0115),
    (0.0345, 0.0122),
    (0.0352, 0.0113),
    (0.0335, 0.0055),
    (0.028, 0.0008),
    (0.026, 0.0),
    (0.0, 0.0),
]
lathe('dish', [(r, z) for r, z in prof], M_DISH, 96, 0.0, tuple(DSH))
DWATER = (
    lathe('dwater', [(0.0, 0.0), (0.0315, 0.0), (0.0315, 0.0005), (0.0, 0.0005)], M_DWATER, 96, 0.0, (DSH.x, DSH.y, 0.0016))
    if WET and SHOT >= 13
    else None
)


def dish_frame(f):
    if DWATER:
        lv = dish_level(f)
        r = 0.0205 + (0.0315 - 0.0205) * min(1, lv / 0.0085) ** 0.7
        DWATER.scale = (r / 0.0315, r / 0.0315, max(0.01, lv / 0.0005) if lv > 0.0002 else 0.01)
        DWATER.location.z = 0.0016
        DWATER.hide_render = lv < 0.0003


# ------------------------------------------------------------------ the jar, its lid, the water in it, and the storm
WALL_PROF = [(JR - 0.006, 0.0), (JR, 0.006), (JR, JH - 0.026), (JR - 0.010, JH - 0.012), (JR - 0.010, JH)]


def jar_wall(gap=None):
    """The glass as a solid wall; gap = (azimuth deg, half width deg, z0, z1) leaves the shard's hole."""
    inner = [(r - JT, z + (0.004 if i == 0 else 0)) for i, (r, z) in enumerate(WALL_PROF)]
    seg = 160
    bm = bmesh.new()
    rings = []
    for r, z in WALL_PROF + inner[::-1]:
        rings.append(
            [bm.verts.new((J.x + r * math.cos(math.tau * k / seg), J.y + r * math.sin(math.tau * k / seg), z)) for k in range(seg)]
        )

    def inhole(k, z):
        if not gap:
            return False
        a = (math.degrees(math.tau * (k + 0.5) / seg) - gap[0] + 180) % 360 - 180
        return abs(a) < gap[1] and gap[2] < z < gap[3]

    for i in range(len(rings) - 1):
        for k in range(seg):
            q = (k + 1) % seg
            zc = (rings[i][k].co.z + rings[i + 1][k].co.z) / 2
            if inhole(k, zc) and i in (1, len(rings) - 3):
                continue
            bm.faces.new((rings[i][k], rings[i][q], rings[i + 1][q], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new('jar')
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return put('jar', me, m=M_GLASS)


SHARD = (CRACK, 34.0, 0.040, 0.128)
broken = SHOT >= 12
jar_wall(SHARD if broken else None)
lathe(
    'lid',
    [
        (0.0, JH + 0.012),
        (JR - 0.006, JH + 0.012),
        (JR - 0.004, JH + 0.010),
        (JR - 0.004, JH - 0.006),
        (JR - 0.0085, JH - 0.006),
        (JR - 0.0085, JH + 0.006),
        (0.0, JH + 0.006),
    ],
    M_LID,
    128,
    0.0,
    (J.x, J.y, 0.0),
)
for k in range(5):
    lathe(
        'thread',
        [(JR - 0.0098, JH - 0.0035 - 0.003 * k), (JR - 0.0082, JH - 0.0028 - 0.003 * k), (JR - 0.0098, JH - 0.0021 - 0.003 * k)],
        M_GLASS,
        128,
        0.0,
        (J.x, J.y, 0.0),
    )
JWATER = lathe('jwater', [(0.0, 0.0), (JR - JT - 0.0004, 0.0), (JR - JT - 0.0004, 1.0), (0.0, 1.0)], M_WATER, 128, 0.0, (J.x, J.y, 0.0041))


def jar_water(f):
    lv = (
        0.006 + 0.006 * min(1.0, f / BREAK)
        if f < BREAK
        else max(0.0012, 0.012 - 0.0105 * sm(BREAK, BREAK + 10, f) * (1 if SHARD[2] < 0.012 else 0.0))
    )
    JWATER.scale = (1, 1, lv)


CL = bpy.data.objects.new('storm', None)
sc.collection.objects.link(CL)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0)
cmesh = bpy.context.active_object
cmesh.name = 'stormvol'
cmesh.data.materials.append(M_CLOUD)
cmesh.parent = CL
cmesh.scale = (0.050, 0.050, 0.034)
SUBNZ = M_CLOUD.node_tree.nodes[M_CLOUD['nz']]
DENS = M_CLOUD.node_tree.nodes[M_CLOUD['dens']]
FL = bpy.data.lights.new('flash', 'POINT')
FL.color = (0.78, 0.84, 1.0)
FL.shadow_soft_size = 0.02
FLO = bpy.data.objects.new('flash', FL)
sc.collection.objects.link(FLO)
FLO.parent = CL
FLO.visible_camera = FLO.visible_glossy = FLO.visible_transmission = False  # it lights the cloud; its sphere is never seen


def storm_frame(f):
    p, s = cloud_at(f)
    CL.location = p
    CL.scale = (s,) * 3
    CL.rotation_euler = (0, 0, 0.004 * f)
    SUBNZ.inputs['W'].default_value = f * 0.018
    inside = f < BREAK
    DENS.inputs[1].default_value = 240.0 if inside else 380.0  # thinner in the jar, so the sun and its own light show through it
    FL.energy = 18.0 * flash(f) * s**2 + (0.5 if inside else 0.0)  # a low glow from inside between the flashes
    # inside the jar the storm leans towards the mouse when it sees it, then gathers at the crack
    if f < BREAK:
        lean = Vector((-0.010, -0.004, -0.004)) * sm(361, 384, f) + CD * 0.012 * sm(385, BREAK, f)
        CL.location = p + lean


# lightning: a bolt from the storm to the water, only on the frames of a strong flash
BOLTS = []


def bolt(f0, seed, to_out=False):
    r = random.Random(seed)
    p0, _ = cloud_at(f0)
    pts = [p0 + Vector((0, 0, -0.012))]
    tgt = Vector((J.x + r.uniform(-0.02, 0.02), J.y + r.uniform(-0.02, 0.02), 0.012)) if not to_out else END + Vector((0, 0, -0.03))
    for k in range(1, 9):
        u = k / 8
        q = pts[0].lerp(tgt, u) + Vector((r.gauss(0, 0.005), r.gauss(0, 0.005), 0)) * math.sin(math.pi * u)
        pts.append(q)
    o = rod('bolt%d' % f0, pts, 0.00045, M_BOLT, 6)
    o.visible_shadow = False
    o.hide_render = True
    BOLTS.append((f0, o))


for f0, a in FLASH:
    if a >= 0.5 and A - 2 <= f0 <= B + 2:
        bolt(f0, f0, f0 > BREAK)


def bolt_frame(f):
    for f0, o in BOLTS:
        o.hide_render = not (f0 <= f < f0 + 1.5)


# ------------------------------------------------------------------ rain: drops that fall from the storm's underside; in the jar until the glass gives
DROP = rbox('drop', (0.0009, 0.0009, 0.0024), 0.00044, 4)
NRAIN = {2: 70, 4: 70, 6: 60, 10: 70, 11: 40, 12: 110, 13: 220, 14: 160}.get(SHOT, 50)
RR = random.Random(31)
RAIN = []
for k in range(NRAIN):
    RAIN.append((put('rain', DROP, m=M_RAIN), RR.uniform(0, 1), RR.uniform(-1, 1), RR.uniform(-1, 1), RR.uniform(0.85, 1.25)))


def drop_at(f, ph, ux, uy, sp):
    """Where one drop is at frame f, or None. Each falls 1.2 m a second from the storm's underside to what is under it."""
    T = 0.11 / (1.2 * sp) * 24
    k = f / T + ph
    n = math.floor(k)
    u = k - n
    f0 = (n - ph) * T
    p, s = cloud_at(f0)
    if rain_rate(f0) < (hash((n, int(ph * 1e6))) % 1000) / 1000.0:
        return None
    rad = 0.036 * s if f0 < BREAK else 0.045 * s
    x, y = p.x + ux * rad, p.y + uy * rad
    if math.hypot(ux, uy) > 1:
        return None
    top = p.z - 0.022 * s
    inside = f0 < BREAK
    if inside and math.hypot(x - J.x, y - J.y) > JR - JT - 0.003:
        return None
    if not inside and OUT and y > WIN_Y + 0.05:
        bot = -0.06
    elif not inside and math.hypot(x - DSH.x, y - DSH.y) < 0.03:
        bot = 0.002 + dish_level(f)
    elif not inside and math.hypot(x - J.x, y - J.y) < JR:
        bot = 0.016
    else:
        bot = 0.0045 + 0.012 * (1 if inside else 0) - (0.0 if inside else 0.0045)
    z = top - (top - bot) * u
    return Vector((x, y, z)) if z > bot else None


def rain_frame(f):
    for o, ph, ux, uy, sp in RAIN:
        q = drop_at(f, ph, ux, uy, sp)
        if q is None:
            o.scale = (0.001,) * 3
            o.location = (J.x, J.y, -1)
        else:
            o.location = q
            o.scale = (1, 1, 1)
        o.keyframe_insert('location', frame=f)
        o.keyframe_insert('scale', frame=f)


# ------------------------------------------------------------------ the crack, and the shard of glass that falls out
def crack_frame(f):
    pass


if SHOT == 11:
    # the crack: a break through the 4 mm wall, an air gap that bends and throws back the light. It climbs the glass and
    # forks twice; each piece is a thin sheet across the wall, turned a little off square so it catches the light as it runs
    def path(a0, z0, a1, z1, n, seed, bow):
        r = random.Random(seed)
        pts = []
        da = dz = 0.0
        for k in range(n):
            u = k / (n - 1)
            da = 0.7 * da + r.gauss(0, 0.004)
            dz = 0.7 * dz + r.gauss(0, 0.0006)
            w = 0 < k < n - 1
            pts.append((a0 + (a1 - a0) * u + da * w, z0 + (z1 - z0) * u + bow * math.sin(math.pi * u) + dz * w))
        return pts

    a0, H = D(CRACK), D(SHARD[1]) * 0.85
    MAIN = path(a0 - H, 0.058, a0 + H * 0.9, 0.112, 36, 5, 0.010)
    B1 = path(MAIN[14][0], MAIN[14][1], a0 - H * 0.55, 0.126, 12, 6, -0.003)
    B2 = path(MAIN[24][0], MAIN[24][1], a0 + H * 0.75, 0.080, 9, 7, 0.004)
    SEGS = []

    def fin(pts, t0, t1, seed, tips):
        r = random.Random(seed)
        n = len(pts)
        tw = r.uniform(0, 6.3)
        for k in range(n - 1):
            vs = []
            for j in (k, k + 1):
                a, z = pts[j]
                u = j / (n - 1)
                dep = (JT - 0.0004) * min(1.0, (1 - u) / 0.25 + 0.15, (u / 0.25 + 0.15) if tips == 2 else 1.0)  # thinner towards a tip
                tilt = 0.018 * math.sin(tw + 9.0 * u)  # not square to the wall
                for rr, ta in ((JR - 0.0002, 0.0), (JR - 0.0002 - dep, tilt)):
                    vs.append(Vector((J.x + rr * math.cos(a + ta), J.y + rr * math.sin(a + ta), z)))
            me = bpy.data.meshes.new('crack')
            me.from_pydata(vs, [], [(0, 1, 3, 2)])
            o = put('crack', me, m=M_FRACT)
            o.visible_shadow = False
            SEGS.append((o, t0 + (t1 - t0) * k / (n - 1)))

    fin(MAIN, 0.0, 0.9, 11, 2)
    fin(B1, 0.42, 1.0, 12, 1)
    fin(B2, 0.68, 1.0, 13, 1)

    def crack_frame(f):
        u = sm(CRACK0, BREAK - 2, f) ** 0.8
        for o, t in SEGS:
            o.hide_render = t > u


if SHOT >= 12:

    def shard_mesh():
        seg, rows = 40, 24
        bm = bmesh.new()
        grid = []
        for i in range(rows + 1):
            z = SHARD[2] + (SHARD[3] - SHARD[2]) * i / rows
            row = []
            for k in range(seg + 1):
                a = D(CRACK - SHARD[1] + 2 * SHARD[1] * k / seg)
                for r in (JR, JR - JT):
                    pass
                row.append([bm.verts.new((r_ * math.cos(a), r_ * math.sin(a), z - (SHARD[2] + SHARD[3]) / 2)) for r_ in (JR, JR - JT)])
            grid.append(row)
        for i in range(rows):
            for k in range(seg):
                for s_ in (0, 1):
                    bm.faces.new((grid[i][k][s_], grid[i][k + 1][s_], grid[i + 1][k + 1][s_], grid[i + 1][k][s_]))
        me = bpy.data.meshes.new('shard')
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        return me

    SH = put('shard', shard_mesh(), m=M_GLASS)
    C0_ = Vector((J.x, J.y, (SHARD[2] + SHARD[3]) / 2))

    def shard_at(f):
        t = max(0.0, (f - BREAK) / 24.0)
        v = CD * 0.32 + Vector((0, 0, 0.25))
        p = C0_ + v * t + Vector((0, 0, -4.9 * t * t))
        if p.z < (SHARD[3] - SHARD[2]) / 2 * 0.3:
            p.z = 0.004
        q = Quaternion(Vector((-CD.y, CD.x, 0)), min(1.4, 6.0 * t)) if f > BREAK else Quaternion()
        return p, q

    keyed(SH, shard_at)
# ------------------------------------------------------------------ dust in the sun
DUST = []
if SHOT in (1, 4, 8, 9, 14):
    dm = rbox('dust', (0.0006, 0.0006, 0.0006), 0.00028, 2)
    M_DUST = plain('dust', (1.0, 0.95, 0.85), 0.9)
    rd = random.Random(8)
    for k in range(260):
        o = put('dust', dm, m=M_DUST)
        o.visible_shadow = False
        DUST.append(
            (
                o,
                Vector((rd.uniform(-0.35, 0.40), rd.uniform(-0.15, 0.12), rd.uniform(0.01, 0.32))),
                rd.uniform(0, 6.3),
                rd.uniform(0.5, 1.5),
            )
        )


def dust_frame(f):
    for o, p0, ph, s in DUST:
        t = f / 24.0
        o.location = p0 + Vector(
            (0.004 * math.sin(t * 0.7 * s + ph), 0.003 * math.cos(t * 0.5 * s + ph), 0.0025 * math.sin(t * 0.4 * s + ph * 2) + 0.0008 * t)
        )
        o.keyframe_insert('location', frame=f)


# ------------------------------------------------------------------ the wet sill under the storm's way
if not (SHOT >= 13 and WET):
    pass
else:
    PUD = put('puddle', rbox('pud', (1.0, 1.0, 0.0008), 0.0004, 10), (0, 0, 0.0004), m=M_WATER)
    mid = (J + END) / 2
    L_ = (END - J).length
    PUD.rotation_euler = (0, 0, math.atan2(CD.y, CD.x))
    PUD.location = (mid.x, mid.y, 0.0004)

    def pud_frame(f):
        u = sm(BREAK + 10, 520, f)
        PUD.scale = (max(0.001, (L_ + 0.05) * u), max(0.001, 0.06 * u), 1.0)


exec(open(P('mouse.py')).read())
exec(open(P('shots.py')).read())
