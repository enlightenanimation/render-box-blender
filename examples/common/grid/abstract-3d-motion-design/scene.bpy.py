# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "abstract-3d-motion-design": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# First test for "Abstract 3D motion design": one soft pastel cube that bounces in a closed loop.
# Runs as the `script` input of blender.render (Cycles). Written, not run.
import bpy, math

scene = bpy.context.scene
PERIOD = 24                      # frames in one bounce; the clip renders two periods (48 frames)

# Empty the factory scene (it starts with a cube, a camera and a light).
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()

scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, PERIOD * 2
scene.view_settings.view_transform = "AgX"

def material(name, rgb, rough, sss=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True                            # 5.3: no effect (trees are always on); goes in 6.0
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Subsurface Weight"].default_value = sss      # setting under test
    b.inputs["Coat Weight"].default_value = coat           # setting under test
    return m

# Seamless sweep: a floor plane and a back wall, same pastel colour.
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
floor = bpy.context.object
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 5, 10), rotation=(math.radians(90), 0, 0))
wall = bpy.context.object
sweep = material("Sweep", (0.93, 0.80, 0.78), 0.6)
floor.data.materials.append(sweep)
wall.data.materials.append(sweep)

# The subject: a rounded cube, about one unit across.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5))
cube = bpy.context.object
bev = cube.modifiers.new("Round", "BEVEL")
bev.width, bev.segments = 0.12, 8
bpy.ops.object.shade_smooth()
cube.data.materials.append(material("Soft", (0.55, 0.72, 0.95), 0.4, sss=0.1, coat=0.3))

# The loop comes from the period: the same pose at frames 1, 25 and 49.
def key(frame, z, squash):
    cube.location.z = z
    cube.scale = (1 + squash * 0.5, 1 + squash * 0.5, 1 - squash)
    cube.keyframe_insert("location", frame=frame)
    cube.keyframe_insert("scale", frame=frame)

for start in (1, 1 + PERIOD, 1 + PERIOD * 2):
    key(start, 0.42, 0.16)                 # on the floor, squashed
    key(start + PERIOD // 2, 1.8, -0.06)   # top of the bounce, slightly stretched

# One large soft key and a weak fill, as on a product set.
bpy.ops.object.light_add(type="AREA", location=(-3, -3, 5))
keyl = bpy.context.object
keyl.data.energy, keyl.data.size = 800, 5
keyl.rotation_euler = (math.radians(45), 0, math.radians(-45))
bpy.ops.object.light_add(type="AREA", location=(4, -2, 2))
fill = bpy.context.object
fill.data.energy, fill.data.size = 150, 4
fill.rotation_euler = (math.radians(70), 0, math.radians(60))

# Camera: locked, slightly above, 50 mm.
bpy.ops.object.camera_add(location=(0, -6, 1.6), rotation=(math.radians(84), 0, 0))
cam = bpy.context.object
cam.data.lens = 50
scene.camera = cam
