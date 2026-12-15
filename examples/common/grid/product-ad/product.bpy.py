# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "product-ad": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# blender.preview then blender.render: script product.py on Blender's factory startup scene (cleared below).
# Smallest product ad shot: a bottle with a label on a curved studio sweep, a slow 30 degree
# camera arc over 4 seconds at 24 fps. The label art arrives as an input image, label.png.
# Dimensions are real: metres, a 500 ml bottle 0.21 m tall and 0.066 m across.
import bpy, math

# The factory startup scene holds a cube, a camera and a light: remove them first.
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete()

S = bpy.context.scene
S.render.fps = 24
S.frame_start, S.frame_end = 1, 96
S.render.resolution_x, S.render.resolution_y = 1080, 1920       # 9:16 first; rerun at 1920x1080 for 16:9

def principled(name):
    m = bpy.data.materials.new(name); m.use_nodes = True         # 5.3: no effect (trees are always on); goes in 6.0
    return m, m.node_tree.nodes.get("Principled BSDF")

# Bottle: a cylinder body, a narrower neck and a cap. Bevel every edge so highlights catch.
H, R = 0.21, 0.033
bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=R, depth=H * 0.72, location=(0, 0, H * 0.36)); body = bpy.context.object
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=R * 0.42, depth=H * 0.20, location=(0, 0, H * 0.82)); neck = bpy.context.object
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=R * 0.46, depth=H * 0.08, location=(0, 0, H * 0.96)); cap = bpy.context.object
for ob in (body, neck, cap):
    bev = ob.modifiers.new("bevel", "BEVEL"); bev.width = 0.0015; bev.segments = 3
    bpy.context.view_layer.objects.active = ob; bpy.ops.object.shade_smooth()

glass, g = principled("glass")
g.inputs["Base Color"].default_value = (0.75, 0.90, 0.80, 1)
g.inputs["Transmission Weight"].default_value = 1.0               # glass: full transmission
g.inputs["IOR"].default_value = 1.50                              # 1.45 to 1.52 for glass
g.inputs["Roughness"].default_value = 0.03
body.data.materials.append(glass); neck.data.materials.append(glass)
capm, c = principled("cap"); c.inputs["Base Color"].default_value = (0.05, 0.05, 0.06, 1); c.inputs["Roughness"].default_value = 0.35
cap.data.materials.append(capm)

# Label: an open cylinder band 0.2 mm outside the glass, mapped with the supplied art, never redrawn.
bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=R + 0.0002, depth=H * 0.30, end_fill_type="NOTHING", location=(0, 0, H * 0.36)); label = bpy.context.object
lm, l = principled("label")
tex = lm.node_tree.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load("//label.png")   # unverified: input path relative to the script
lm.node_tree.links.new(tex.outputs["Color"], l.inputs["Base Color"]); l.inputs["Roughness"].default_value = 0.55
label.data.materials.append(lm)

# Sweep: floor curving up into a back wall, one colour (the brand's ground colour).
bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 0)); floor = bpy.context.object
bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 1.2, 2), rotation=(math.radians(90), 0, 0))
sweep, s = principled("sweep"); s.inputs["Base Color"].default_value = (0.93, 0.90, 0.84, 1); s.inputs["Roughness"].default_value = 0.6
floor.data.materials.append(sweep); bpy.context.object.data.materials.append(sweep)

# Light: one large soft key from the left and behind (so the glass edge reads), a weak fill, a dim world.
def area(loc, rot, size, watts):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=[math.radians(a) for a in rot])
    L = bpy.context.object.data; L.shape = "RECTANGLE"; L.size, L.size_y = size, size * 1.6; L.energy = watts
area((-0.5, 0.35, 0.35), (80, 0, -125), 0.5, 60)      # key, behind and left: draws the bright edge
area((0.6, -0.5, 0.4), (65, 0, 50), 0.6, 15)          # fill at a quarter of the key
world = bpy.data.worlds.new("dim"); S.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.15

# Camera: 85 mm, product filling about 60 % of frame height, on an empty that turns 30 degrees.
bpy.ops.object.empty_add(location=(0, 0, H * 0.5)); pivot = bpy.context.object
bpy.ops.object.camera_add(location=(0, -1.25, H * 0.55), rotation=(math.radians(90), 0, 0)); cam = bpy.context.object
cam.data.lens = 85; cam.data.dof.use_dof = True; cam.data.dof.focus_object = body; cam.data.dof.aperture_fstop = 5.6
cam.parent = pivot; S.camera = cam
pivot.rotation_euler = (0, 0, math.radians(-15)); pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (0, 0, math.radians(15));  pivot.keyframe_insert("rotation_euler", frame=96)
S.cycles.max_bounces = 12; S.cycles.transmission_bounces = 12   # glass needs the bounces
