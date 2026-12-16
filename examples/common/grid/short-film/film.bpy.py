# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "short-film": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# blender.preview then blender.render: script film.py on Blender's factory startup scene (cleared below).
# Smallest short film: one character (a ball with eyes) meets a wall and hops over it.
# Three shots in one timeline at 24 fps, cut by timeline markers bound to cameras:
#   shot 1  frames   1-48   wide: the ball rolls in and stops at the wall
#   shot 2  frames  49-84   close: it looks up (squash, then stretch)
#   shot 3  frames  85-144  wide from the other side: it hops over and rolls out
# Planned hard cuts for measure.cuts: 2.0 s and 3.5 s (frames 49 and 85 at 24 fps).
import bpy, math

# The factory startup scene holds a cube, a camera and a light: remove them first.
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete()

S = bpy.context.scene
S.render.fps = 24
S.frame_start, S.frame_end = 1, 144
S.render.resolution_x, S.render.resolution_y = 1920, 1080

def mat(name, rgb, rough=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True                      # 5.3: no effect (trees are always on); goes in 6.0
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Roughness"].default_value = rough
    return m

# The shared look: three colours and one warm key. Every shot uses the same objects and lights.
GROUND, HERO, WALL = mat("ground", (0.80, 0.72, 0.60)), mat("hero", (0.90, 0.25, 0.15), 0.35), mat("wall", (0.25, 0.35, 0.55))

bpy.ops.mesh.primitive_plane_add(size=40); bpy.context.object.data.materials.append(GROUND)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.6)); wall = bpy.context.object
wall.scale = (0.4, 6, 1.2); wall.data.materials.append(WALL)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(-6, 0, 0.5)); hero = bpy.context.object
bpy.ops.object.shade_smooth(); hero.data.materials.append(HERO)
for side in (-1, 1):                         # two eyes, children of the hero so they follow every move
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09, location=(-6 + 0.42, 0.17 * side, 0.68))
    eye = bpy.context.object; eye.data.materials.append(mat("eye%d" % side, (0.02, 0.02, 0.02), 0.2))
    eye.parent = hero; eye.matrix_parent_inverse = hero.matrix_world.inverted()

bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(35)))
bpy.context.object.data.energy = 3.5; bpy.context.object.data.color = (1.0, 0.93, 0.82)
world = bpy.data.worlds.new("sky"); S.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.70, 0.95, 1.0)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8

def key(obj, frame, loc=None, scale=None):
    if loc is not None: obj.location = loc; obj.keyframe_insert("location", frame=frame)
    if scale is not None: obj.scale = scale; obj.keyframe_insert("scale", frame=frame)

# Acting, pose by pose. Squash and stretch keep volume: z scale times x and y scale squared stays near 1.
key(hero, 1,  loc=(-6, 0, 0.5), scale=(1, 1, 1))
key(hero, 40, loc=(-1.2, 0, 0.5))                         # rolls in, eases to a stop at the wall
key(hero, 48, loc=(-1.1, 0, 0.5))
key(hero, 60, scale=(1.15, 1.15, 0.75))                   # shot 2: squash (anticipation)
key(hero, 72, scale=(0.88, 0.88, 1.30))                   # stretch up to look over
key(hero, 84, scale=(1, 1, 1))
key(hero, 90, loc=(-1.1, 0, 0.5), scale=(1.2, 1.2, 0.7))  # shot 3: crouch
key(hero, 102, loc=(0, 0, 2.3), scale=(0.9, 0.9, 1.25))   # top of the hop, above the wall
key(hero, 112, loc=(1.2, 0, 0.5), scale=(1.2, 1.2, 0.7))  # lands with a squash
key(hero, 118, scale=(1, 1, 1))
key(hero, 144, loc=(6, 0, 0.5))                           # rolls out

def camera(name, loc, target, lens):
    bpy.ops.object.camera_add(location=loc); cam = bpy.context.object; cam.name = name
    cam.data.lens = lens
    d = [t - l for t, l in zip(target, loc)]              # aim -Z at the target, Y up
    cam.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, math.atan2(d[0], -d[1]))  # unverified: check the aim on the preview
    return cam

# All three cameras stay on the same side of the wall line (y < 0): screen direction is kept.
cams = [camera("cam1", (-2, -11, 2.2), (-2, 0, 0.8), 35),
        camera("cam2", (-2.4, -3.2, 0.9), (-1.1, 0, 0.7), 70),
        camera("cam3", (2, -11, 2.2), (1, 0, 1.0), 35)]
for frame, cam in zip((1, 49, 85), cams):                 # a marker bound to a camera makes a hard cut
    m = S.timeline_markers.new(cam.name, frame=frame); m.camera = cam
S.camera = cams[0]
