# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "3d-game-ready-model-and-prop": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# Smallest game-ready prop: a low-poly crate with one palette texture, exported as GLB and re-imported to check.
# Runs with sandbox.run (runtime bash: /opt/render/blender/blender -b -P build.py) or as blender.preview's script.
import os
import bpy
import bmesh

BUDGET_TRIS = 500
os.makedirs("out", exist_ok=True)

# 1. Mesh at final density: a 1 m cube with inset faces for the plank frame.
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.5))
crate = bpy.context.active_object
crate.name = "Crate"
bm = bmesh.new()
bm.from_mesh(crate.data)
res = bmesh.ops.inset_individual(bm, faces=bm.faces[:], thickness=0.08, depth=-0.03)
inner = set(res["faces"])  # unverified: inset returns the rim faces; palette cells below may swap
uv = bm.loops.layers.uv.verify()
# 2. UVs: every face maps to one cell of an 8 x 1 palette texture (cell 1 frame, cell 3 panel).
for f in bm.faces:
    cell = 1 if f in inner else 3
    for loop in f.loops:
        loop[uv].uv = ((cell + 0.5) / 8.0, 0.5)
bmesh.ops.triangulate(bm, faces=bm.faces[:])  # engines and bakers then agree on the triangles
tris = len(bm.faces)
bm.to_mesh(crate.data)
bm.free()
assert tris <= BUDGET_TRIS, f"{tris} triangles over budget {BUDGET_TRIS}"

# 3. Palette texture, 8 x 1 px, saved beside the model and packed into the GLB.
img = bpy.data.images.new("palette", 8, 1)
cols = [(0.1, 0.07, 0.05), (0.36, 0.23, 0.12), (0.5, 0.33, 0.18), (0.66, 0.46, 0.26),
        (0.8, 0.6, 0.38), (0.3, 0.3, 0.32), (0.6, 0.6, 0.62), (0.9, 0.9, 0.9)]
img.pixels = [c for rgb in cols for c in (*rgb, 1.0)]
img.filepath_raw = "out/palette.png"
img.file_format = "PNG"
img.save()

mat = bpy.data.materials.new("Palette")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes.get("Principled BSDF")
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = img
tex.interpolation = "Closest"   # nearest filtering keeps palette cells from bleeding
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.9
crate.data.materials.append(mat)

# 4. Flat shading, pivot at the base centre, transforms applied.
bpy.ops.object.shade_flat()
bpy.context.scene.cursor.location = (0, 0, 0)
bpy.ops.object.origin_set(type="ORIGIN_CURSOR")
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

# 5. Export, then re-import and compare counts (no glTF validator is in the image).
bpy.ops.export_scene.gltf(filepath="out/crate.glb", export_format="GLB", export_apply=True, export_yup=True)
before = {o.name for o in bpy.data.objects}
bpy.ops.import_scene.gltf(filepath="out/crate.glb")
back = [o for o in bpy.data.objects if o.name not in before and o.type == "MESH"]
assert len(back) == 1, "re-import should give one mesh"
back_tris = sum(len(p.vertices) - 2 for p in back[0].data.polygons)
assert back_tris == tris, f"triangle count changed on export: {tris} -> {back_tris}"
with open("out/facts.json", "w") as f:
    f.write('{"triangles": %d, "materials": 1, "texture": "8x1 palette", "pivot": "base centre"}\n' % tris)
