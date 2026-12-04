# kit.py: every fetched model and texture in one packed .blend, kit.blend (op blender.render). A model's meshes are
# renamed <model>__0, <model>__1, ...; a texture or sky becomes the image tex_<name>.
import bpy, os, glob

ROOTS = [os.getcwd(), os.path.dirname(os.path.abspath(__file__)), '/inputs', '/work', '/mnt/inputs']


def P(rel):
    for r in ROOTS:
        p = os.path.join(r, rel)
        if os.path.exists(p):
            return p


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
info = []
for d in sorted(os.listdir(P('models'))):
    g = glob.glob(os.path.join(P('models'), d, '*.gltf'))[0]
    before = set(bpy.data.objects)
    bi = set(bpy.data.images)
    bpy.ops.import_scene.gltf(filepath=g)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.type == 'MESH':
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    for o in list(new):
        if o.type != 'MESH':
            bpy.data.objects.remove(o)
            new.remove(o)
    bpy.context.view_layer.update()
    for i, o in enumerate(sorted(new, key=lambda o: o.name)):
        o.data.transform(o.matrix_world)
        o.matrix_world.identity()
        co = [v.co for v in o.data.vertices]
        lo = [round(min(c[k] for c in co), 4) for k in range(3)]
        hi = [round(max(c[k] for c in co), 4) for k in range(3)]
        info.append((d, i, o.name, lo, hi, [m.name for m in o.data.materials if m], len(co)))
        o.name = f'{d}__{i}'
for t in sorted(os.listdir(P('tex'))):
    im = bpy.data.images.load(P('tex/' + t))
    im.name = 'tex_' + t.rsplit('.', 1)[0]
    im.use_fake_user = True
    if not ('diff' in t or t.endswith('.hdr')):
        im.colorspace_settings.name = 'Non-Color'
w = bpy.data.worlds.new('w')
sc.world = w
c = bpy.data.cameras.new('c')
co = bpy.data.objects.new('c', c)
sc.collection.objects.link(co)
sc.camera = co
co.location = (0, -3, 1)
for im in bpy.data.images:
    try:
        im.pack()
    except Exception as ex:
        info.append('pack %s %r' % (im.name, ex))
sc.render.engine = 'CYCLES'
os.makedirs('out', exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.getcwd(), 'out', 'kit.blend'), copy=True)
print('\n'.join(map(str, info)))
print('IMAGES', sorted(i.name for i in bpy.data.images))
