# ruff: noqa: F401, F821  (film.py reads lib.py into its own names with exec, so names come from it)
# "Storm Front": one script, nine shots, 624 frames at 24 a second. Runs on kit.blend (op blender.render).
# Metres; x east, y north, z up. A barn stands in the middle of a field, its ridge running north and south, a cupola
# on the ridge and the old weathercock on the cupola. Bearings are degrees clockwise from north, as a vane reads them:
# bearing b is the direction (sin b, cos b). How hard the wind blows and from where, where the cock points, the rain
# and the lightning all come from bake.py through bake.json; this file builds the farm in code and draws what the
# bake says.
import bpy, os, sys, json


def _P(rel):
    for r in (os.getcwd(), os.path.join(os.getcwd(), 'src'), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs'):
        if os.path.exists(os.path.join(r, rel)):
            return os.path.join(r, rel)


P = _P
SHOTS = {i + 1: tuple(s) for i, s in enumerate(json.load(open(P('timeline.json')))['shots'])}
exec(open(P('lib.py')).read())
PR = json.load(open(P('params.json')))
LK = PR['look']
BK = json.load(open(P('bake.json')))  # the wind, the cock, the rain and the lightning, as bake.py worked them out
NB = BK['frames']
WR = np.array(BK['wind'], np.float64)         # each frame: speed (m/s), from (deg), heading (deg), torque (N m), turn (deg/s)
FRS = np.arange(1, NB + 1, dtype=np.float64)
FROM = np.degrees(np.unwrap(np.radians(WR[:, 1])))
HEAD = np.degrees(np.unwrap(np.radians(WR[:, 2])))
RAINS = np.array(BK['rain'])
COVER = np.array(BK['cover'])
print('NOTE rust', BK['rust'], 'broke', BK['broke'], 'peak', BK['peak_torque'], 'at', BK['peak_frame'], flush=True)


def speed(f):
    return np.interp(f, FRS, WR[:, 0])


def wfrom(f):
    return np.interp(f, FRS, FROM)


def heading(f):
    return float(np.interp(f, FRS, HEAD))


def torque(f):
    return float(np.interp(f, FRS, WR[:, 3]))


def rain(f):
    return float(np.interp(f, FRS, RAINS))


def bear(b):
    r = math.radians(b)
    return Vector((math.sin(r), math.cos(r), 0.0))


# the gust front crosses the field towards the north-east at about 9.6 m/s: a place downwind of the barn feels the wind
# a little after the barn does, a place upwind a little before
U_FRONT = np.array(bear(PR['wind']['after_from'] + 180.0)[:2])
CS = 0.4                                       # metres a frame


def lag(xy):
    return (np.asarray(xy) @ U_FRONT) / CS


# ------------------------------------------------------------------ materials
WETS = []


def tmat(name, tex, scale, tint=(1, 1, 1), val=1.0, bump=1.0, proj=0.2, rot=0.0, dry=0.0, spec=None, far=None):
    """A scanned texture, box-projected in object space; the rain wets it (darker, glossier) as it comes."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    mp = g.n('ShaderNodeMapping', Vector=tc, Scale=(1 / scale,) * 3, Rotation=(0, 0, D(rot))).outputs[0]

    def t(k):
        return g.n('ShaderNodeTexImage', {'image': img(tex + k), 'projection': 'BOX', 'projection_blend': proj}, _0=mp).outputs[0]

    wv_ = g.n('ShaderNodeValue')
    wv_.label = 'wet'
    WETS.append(wv_)
    wet = g.math('MULTIPLY', wv_.outputs[0], 1.0 - dry)
    c = g.n('ShaderNodeHueSaturation', Color=t('_diff'), Value=g.math('MULTIPLY', g.math('SUBTRACT', 1.0, g.math('MULTIPLY', wet, 0.4)), val)).outputs[0]
    c = g.mixc(1.0, c, tint + (1,), 'MULTIPLY')
    if far:      # (from, to, colour): far off, a field reads as one dark green, not as its texture
        dist = g.n('ShaderNodeVectorMath', {'operation': 'LENGTH'}, _0=tc).outputs['Value']
        c = g.mixc(g.sstep(dist, far[0], far[1]), c, far[2] + (1,))
    nm = g.n('ShaderNodeNormalMap', Strength=bump, Color=t('_nor')).outputs[0]
    ro = g.n('ShaderNodeSeparateColor', _0=t('_arm')).outputs[1] if 'tex_' + tex + '_arm' in bpy.data.images else 0.8
    ro = g.math('MULTIPLY', ro, g.math('SUBTRACT', 1.0, g.math('MULTIPLY', wet, 0.65)))
    bs = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=ro, Normal=nm)
    if spec is not None:     # a far field seen edge-on should not mirror the bright sky
        bs.inputs['Specular IOR Level' if 'Specular IOR Level' in bs.inputs else 'Specular'].default_value = spec
    g.out(bs.outputs[0])
    return m


def simple(name, col, rough, metal=0.0, **k):
    m, g = mat(name)
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=col + (1,), Roughness=rough, Metallic=metal, **k).outputs[0])
    return m


def copperm(name):
    """Old copper: bright where the weather has worn it, green where the verdigris has grown."""
    m, g = mat(name)
    tc = g.n('ShaderNodeTexCoord').outputs['Object']
    n1 = g.noise(tc, 9.0, 5.0, 0.62)
    n2 = g.noise(tc, 40.0, 3.0, 0.5)
    v = g.sstep(g.math('ADD', n1, g.math('MULTIPLY', n2, 0.3)), 0.5, 0.64)
    base = g.mixc(v, (0.5, 0.29, 0.16, 1), (0.17, 0.36, 0.3, 1))
    ro = g.n('ShaderNodeMix', {'data_type': 'FLOAT'}, Factor=v, A=0.26, B=0.7).outputs[0]
    g.out(g.n('ShaderNodeBsdfPrincipled', Base_Color=base, Metallic=g.math('SUBTRACT', 1.0, v), Roughness=ro).outputs[0])
    return m


def glow(name, col, strength):
    m, g = mat(name)
    em = g.n('ShaderNodeEmission', Color=col + (1,), Strength=strength)
    g.out(em.outputs[0])
    return m, em


def grassm():
    """Late-summer grass: each blade its own green or straw, dark at the root, the light coming through it."""
    m, g = mat('grass')
    a = g.n('ShaderNodeAttribute', {'attribute_name': 'col', 'attribute_type': 'GEOMETRY'}).outputs['Color']
    ci = g.n('ShaderNodeHairInfo').outputs['Intercept']
    c = g.mixc(1.0, a, g.n('ShaderNodeCombineColor', Red=g.math('ADD', 0.35, g.math('MULTIPLY', ci, 0.65)),
                                                      Green=g.math('ADD', 0.35, g.math('MULTIPLY', ci, 0.65)),
                                                      Blue=g.math('ADD', 0.35, g.math('MULTIPLY', ci, 0.65))).outputs[0], 'MULTIPLY')
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.55).outputs[0]
    tr = g.n('ShaderNodeBsdfTranslucent', Color=c).outputs[0]
    g.out(g.n('ShaderNodeMixShader', Fac=0.3, _1=b, _2=tr).outputs[0])
    return m


def rainm():
    """A falling drop, drawn as the streak it makes while the shutter is open: mostly clear, it catches the light."""
    m, g = mat('rain')
    tr = g.n('ShaderNodeBsdfTransparent', Color=(1, 1, 1, 1)).outputs[0]
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=(0.85, 0.88, 0.92, 1), Roughness=0.2, IOR=1.33, Transmission_Weight=0.5).outputs[0]
    sh = g.n('ShaderNodeMixShader', Fac=0.5, _1=tr, _2=b).outputs[0]
    lp = g.n('ShaderNodeLightPath').outputs['Is Shadow Ray']
    g.out(g.n('ShaderNodeMixShader', Fac=lp, _1=sh, _2=tr).outputs[0])
    return m


def sockm():
    """The windsock: orange and white bands of cloth."""
    m, g = mat('sock')
    y = g.n('ShaderNodeSeparateXYZ', Vector=g.n('ShaderNodeTexCoord').outputs['Object']).outputs[1]
    band = g.math('LESS_THAN', g.math('PINGPONG', g.math('SUBTRACT', y, 0.08), 0.36), 0.18)
    c = g.mixc(band, (0.85, 0.83, 0.78, 1), (0.95, 0.28, 0.04, 1))
    b = g.n('ShaderNodeBsdfPrincipled', Base_Color=c, Roughness=0.8).outputs[0]
    tr = g.n('ShaderNodeBsdfTranslucent', Color=c).outputs[0]
    g.out(g.n('ShaderNodeMixShader', Fac=0.25, _1=b, _2=tr).outputs[0])
    return m


M_GROUND = tmat('ground', 'leafy_grass', 2.4, (0.42, 0.5, 0.22), 0.7, 0.0, spec=0.0,   # no UVs: no normal map; no gloss at grazing
                far=(35.0, 140.0, (0.045, 0.06, 0.018)))
M_PLANK = tmat('planks', 'weathered_plank_siding', 2.2, (0.86, 0.42, 0.33), 0.95, 1.2)
M_DOORP = tmat('doorplanks', 'weathered_plank_siding', 1.6, (0.62, 0.28, 0.22), 0.8, 1.2, rot=90)
M_SLATE = tmat('slate', 'red_slate_roof_tiles_01', 1.2, (0.62, 0.6, 0.62), 0.85, 1.0)
M_RIDGE = tmat('ridge', 'red_slate_roof_tiles_01', 0.5, (0.4, 0.38, 0.4), 0.7, 0.5)
M_RUST = tmat('rust', 'rust_coarse_01', 0.25, (0.95, 0.8, 0.7), 1.0, 2.0, dry=0.3)
M_IRON = tmat('iron', 'rusty_metal', 0.3, (0.8, 0.75, 0.72), 0.9, 1.0, dry=0.3)
M_TRIM = simple('trim', (0.74, 0.72, 0.66), 0.65)
M_DARK = simple('dark', (0.015, 0.014, 0.013), 0.9)
M_COPPER = copperm('copper')
M_GRASS = grassm()
M_RAIN = rainm()
M_SOCK = sockm()
M_POLE = simple('pole', (0.75, 0.75, 0.73), 0.4, 0.6)
M_BOLT, E_BOLT = glow('bolt', (0.82, 0.86, 1.0), 0.0)


def solid(name, vs, fs, m, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(vs, [], fs)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    return put(name, me, loc, rot, m=m, parent=parent)


def box(name, dim, loc, m, rot=(0, 0, 0), parent=None, r=0.01):
    return put(name, rbox(name, dim, min(r, 0.45 * min(dim)), 2), loc, rot, m=m, parent=parent)


def plate(name, pts, th, m, parent=None, loc=(0, 0, 0), sc_=1.0):
    """A flat cut-out, its outline in (y, z), th thick in x: the vane's parts are cut from copper sheet."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((-th / 2, y * sc_, z * sc_)) for y, z in pts])
    r_ = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, vec=(th, 0, 0), verts=[e for e in r_['geom'] if isinstance(e, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return put(name, me, loc, m=m, parent=parent)


# ------------------------------------------------------------------ the field and the barn
gr = bpy.data.meshes.new('ground')
gr.from_pydata([(-600, -600, 0), (600, -600, 0), (600, 600, 0), (-600, 600, 0)], [], [(0, 1, 2, 3)])
put('ground', gr, m=M_GROUND)

BW, BL, BH, RZ = 5.0, 7.0, 4.2, 7.4      # the barn: half its width (x), half its length (y), the eaves, the ridge
prof = [(-BW, 0), (BW, 0), (BW, BH), (0, RZ), (-BW, BH)]
vs = [(x, -BL, z) for x, z in prof] + [(x, BL, z) for x, z in prof]
fs = [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5)] + [(i, 5 + i, 5 + (i + 1) % 5, (i + 1) % 5) for i in range(5)]
solid('barn', vs, fs, M_PLANK)
# the roof: two slabs of slate from the ridge over the eaves, a ridge cap along the top
SLOPE = math.atan2(RZ - BH, BW)
LS = math.hypot(BW, RZ - BH) + 0.7
for s in (-1, 1):
    c = Vector((0, 0, RZ)) + (LS / 2) * Vector((s * math.cos(SLOPE), 0, -math.sin(SLOPE))) + 0.07 * Vector((s * math.sin(SLOPE), 0, math.cos(SLOPE)))
    box('roof', (LS, 2 * BL + 1.0, 0.14), c, M_SLATE, rot=(0, s * SLOPE, 0), r=0.02)
rod('ridgecap', [(0, -BL - 0.5, RZ + 0.14), (0, BL + 0.5, RZ + 0.14)], 0.13, M_RIDGE, 12)
# the south gable: a big double door with its braces, a hay door above it
for s in (-1, 1):
    box('door', (1.6, 0.08, 3.2), (s * 0.82, -BL - 0.04, 1.6), M_DOORP, r=0.01)
    box('dtrim', (1.64, 0.1, 0.12), (s * 0.82, -BL - 0.07, 3.2), M_TRIM)
    box('dtrim', (1.64, 0.1, 0.12), (s * 0.82, -BL - 0.07, 0.15), M_TRIM)
    box('dtrim', (0.12, 0.1, 3.2), (s * 1.6, -BL - 0.07, 1.6), M_TRIM)
    box('dtrim', (0.12, 0.1, 3.2), (s * 0.06, -BL - 0.07, 1.6), M_TRIM)
    box('brace', (0.12, 0.08, 3.3), (s * 0.82, -BL - 0.1, 1.68), M_TRIM, rot=(0, s * math.atan2(1.4, 2.95), 0))
box('haydoor', (1.3, 0.08, 1.3), (0, -BL - 0.04, 5.0), M_DOORP)
for dz in (-0.69, 0.69):
    box('htrim', (1.44, 0.1, 0.12), (0, -BL - 0.07, 5.0 + dz), M_TRIM)
    box('htrim', (0.12, 0.1, 1.44), (dz, -BL - 0.07, 5.0), M_TRIM)
for x in (-BW, BW):                       # the corner boards
    for y in (-BL, BL):
        box('corner', (0.16, 0.16, BH), (x * 1.005, y * 1.003, BH / 2), M_TRIM)

# the cupola on the ridge, its copper cap, the spindle, the arms of the compass and the letters
CZ = RZ + 1.2                              # the top of the cupola's walls
box('cupola', (1.4, 1.4, 1.75), (0, 0, CZ - 0.875), M_TRIM, r=0.02)
for k in range(4):
    a = k * math.pi / 2
    nx, ny = round(math.sin(a)), round(math.cos(a))
    box('louvre_back', (0.95 if ny else 0.04, 0.04 if ny else 0.95, 0.75), (nx * 0.69, ny * 0.69, CZ - 0.55), M_DARK)
    for j in range(5):
        box('slat', (0.95 if ny else 0.05, 0.05 if ny else 0.95, 0.07), (nx * 0.72, ny * 0.72, CZ - 0.86 + j * 0.15), M_TRIM,
            rot=(D(-35) * ny, D(35) * nx, 0))
box('cupola_eave', (1.7, 1.7, 0.08), (0, 0, CZ + 0.02), M_TRIM)
AZ = CZ + 0.95                             # the cap's peak
solid('cap', [(-0.9, -0.9, CZ + 0.06), (0.9, -0.9, CZ + 0.06), (0.9, 0.9, CZ + 0.06), (-0.9, 0.9, CZ + 0.06), (0, 0, AZ)],
      [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], M_COPPER)
ZP = AZ + 0.6                              # the pivot: the cock turns on the spindle here
rod('spindle', [(0, 0, AZ - 0.1), (0, 0, ZP + 0.35)], 0.022, M_IRON, 12)
lathe('collar', [(0.0, ZP - 0.08), (0.05, ZP - 0.08), (0.058, ZP - 0.05), (0.052, ZP - 0.01), (0.03, ZP), (0.0, ZP)], M_RUST, 24, wob=0.12)
ZA = AZ + 0.32                             # the compass arms
LETTERS = []
for k, (lt, b) in enumerate((('N', 0), ('E', 90), ('S', 180), ('W', 270))):
    d = bear(b)
    rod('arm', [(0, 0, ZA), (d.x * 0.62, d.y * 0.62, ZA)], 0.014, M_IRON, 8)
    cu = bpy.data.curves.new('letter_' + lt, 'FONT')
    cu.body = lt
    cu.size = 0.24
    cu.extrude = 0.012
    cu.align_x, cu.align_y = 'CENTER', 'CENTER'
    cu.materials.append(M_COPPER)
    o = bpy.data.objects.new('letter_' + lt, cu)
    sc.collection.objects.link(o)
    o.location = (d.x * 0.74, d.y * 0.74, ZA)
    LETTERS.append(o)
lathe('finial', [(0.0, ZP + 0.33), (0.04, ZP + 0.36), (0.05, ZP + 0.4), (0.04, ZP + 0.44), (0.0, ZP + 0.47)], M_COPPER, 24)

# the vane: an arrow with a feathered tail and the cockerel standing on it, cut from sheet copper. Its own frame has
# the arrowhead along +y, so turning it by -heading about z points it where the bake says.
VANE = bpy.data.objects.new('vane', None)
sc.collection.objects.link(VANE)
VANE.location = (0, 0, ZP)
rod('shaft', [(0, -0.84, 0.0), (0, 0.9, 0.0)], 0.012, M_COPPER, 10, parent=VANE)
lathe('hub', [(0.0, -0.05), (0.03, -0.05), (0.035, 0.0), (0.03, 0.05), (0.0, 0.05)], M_COPPER, 16).parent = VANE
plate('arrowhead', [(0.64, -0.085), (0.92, 0.0), (0.64, 0.085), (0.69, 0.0)], 0.008, M_COPPER, VANE)
plate('tailfin', [(-0.5, 0.0), (-0.6, 0.18), (-0.84, 0.2), (-0.76, 0.0), (-0.84, -0.2), (-0.6, -0.18)], 0.008, M_COPPER, VANE)
COCK = [(0.07, 0.00), (0.09, 0.12), (0.17, 0.20), (0.24, 0.31), (0.25, 0.44), (0.28, 0.49), (0.26, 0.53), (0.34, 0.575),
        (0.265, 0.605), (0.255, 0.645), (0.245, 0.70), (0.22, 0.735), (0.20, 0.695), (0.175, 0.745), (0.15, 0.695),
        (0.125, 0.72), (0.11, 0.66), (0.115, 0.60), (0.08, 0.50), (0.03, 0.42), (-0.08, 0.38), (-0.14, 0.42), (-0.17, 0.53),
        (-0.21, 0.66), (-0.28, 0.76), (-0.37, 0.79), (-0.44, 0.74), (-0.47, 0.64), (-0.46, 0.52), (-0.42, 0.42), (-0.36, 0.34),
        (-0.30, 0.36), (-0.34, 0.45), (-0.35, 0.56), (-0.32, 0.66), (-0.28, 0.62), (-0.27, 0.52), (-0.24, 0.42), (-0.18, 0.30),
        (-0.12, 0.21), (-0.05, 0.14), (0.01, 0.12), (-0.01, 0.00)]
plate('cockerel', COCK, 0.012, M_COPPER, VANE, loc=(0, 0.06, 0.008), sc_=1.25)

# the yard: two barrels by the door, a ladder against the east wall
prop('wooden_barrels_01', (3.6, -6.2, 0), 180, parts=[0, 1])
prop('ladder_sectioned_01', (5.56, -3.0, 0), 90, parts=[1], tilt=(-15, 0))

# hedges along the field's edges and a few bushes near the barn; the leaves are cut out by the alpha map
SHRUB_C = {0: (-1.44, 0.06), 1: (0.0, -0.12), 2: (1.71, -0.01), 3: (3.42, 0.1)}
for mt in {m for n, me in SRC.items() if n.startswith('shrub_02') for m in me.materials}:
    nt = mt.node_tree
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    lk = out.inputs['Surface'].links
    if not lk:
        continue
    src_ = lk[0].from_socket
    al = nt.nodes.new('ShaderNodeTexImage')
    al.image = img('shrub_02_alpha')
    uv = nt.nodes.new('ShaderNodeUVMap')
    nt.links.new(uv.outputs[0], al.inputs[0])
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(al.outputs[0], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(src_, mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs['Surface'])
SHRUBS = []
RS = random.Random(11)
spots = [(-7.5, -9.0, 1.0), (7.0, 8.5, 1.1), (-6.8, 9.5, 0.9), (8.5, -10.5, 1.0)]
for k in range(46):          # the hedge along the west and the north
    t_ = k / 45
    spots.append((-48 + RS.uniform(-1.5, 1.5), -40 + 95 * t_, RS.uniform(1.6, 2.4)) if k % 2 else (-50 + 100 * t_, 46 + RS.uniform(-1.5, 1.5), RS.uniform(1.6, 2.4)))
for k in range(24):          # and the east
    spots.append((52 + RS.uniform(-1.5, 1.5), -40 + 86 * k / 23, RS.uniform(1.6, 2.4)))
for i, (x, y, s) in enumerate(spots):
    part = i % 4
    cx, cy = SHRUB_C[part]
    yaw = RS.uniform(0, 360)
    piv = bpy.data.objects.new('shrub', None)      # it sways about its own foot
    sc.collection.objects.link(piv)
    piv.location = (x, y, 0)
    piv.rotation_euler = (0, 0, D(yaw))
    prop('shrub_02', (-cx * s, -cy * s, 0), 0, s, parts=[part]).parent = piv
    SHRUBS.append((piv, yaw, s, i))

# the windsock on its pole in the field
WS = Vector((-16.0, 6.0, 0.0))
rod('wspole', [(WS.x, WS.y, 0), (WS.x, WS.y, 6.1)], 0.045, M_POLE, 12)
SOCK = bpy.data.objects.new('sock', None)
sc.collection.objects.link(SOCK)
SOCK.location = (WS.x, WS.y, 5.95)
SOCK.rotation_mode = 'XYZ'
rod('swivel', [(0, -0.06, 0), (0, 0.12, 0)], 0.03, M_POLE, 10, parent=SOCK)
vs, fs = [], []
NR_, NS_ = 9, 18
for i in range(NR_):
    yy = 0.1 + 1.9 * i / (NR_ - 1)
    rr = 0.26 - 0.14 * i / (NR_ - 1)
    for k in range(NS_):
        a = math.tau * k / NS_
        vs.append((rr * math.cos(a), yy, rr * math.sin(a)))
for i in range(NR_ - 1):
    for k in range(NS_):
        q = (k + 1) % NS_
        fs.append((i * NS_ + k, i * NS_ + q, (i + 1) * NS_ + q, (i + 1) * NS_ + k))
me = bpy.data.meshes.new('sockcloth')
me.from_pydata(vs, [], fs)
me.shade_smooth()
SOCKC = put('sockcloth', me, m=M_SOCK, parent=SOCK)
HOOP = lathe('hoop', [(0.25, -0.02), (0.275, 0.0), (0.25, 0.02)], M_POLE, 24)
HOOP.parent = SOCK
HOOP.rotation_euler = (D(90), 0, 0)
HOOP.location = (0, 0.1, 0)


def roof_z(x, y):
    """Where a falling drop meets the barn (its roof or the cupola), or the ground."""
    ax = np.abs(x)
    on = (ax < BW + 0.6) & (np.abs(y) < BL + 0.5)
    z = np.where(on, RZ + 0.2 - (RZ - BH) * ax / BW, 0.0)
    return np.where((ax < 0.85) & (np.abs(y) < 0.85), CZ + 0.1, z)


exec(open(P('shots.py')).read())
