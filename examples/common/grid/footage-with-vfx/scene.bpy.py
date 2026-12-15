# SPDX-License-Identifier: GPL-3.0-or-later
# A worked example for the grid cell "footage-with-vfx": a scene script for blender.preview and blender.render.
# It runs inside Blender, so it lives in render-box-blender. Node and modifier type names were checked
# against the Blender 5.3.0 source; the script has not been rendered on a hosted machine.
# First test for "Footage with VFX": a CG cube and its shadow laid over a still plate.
# Runs as the `script` input of blender.render with plate.png as a second input. Written, not run.
import bpy, math, os

scene = bpy.context.scene
PLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plate.png")  # unverified: where inputs sit beside the script

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
scene.frame_start = scene.frame_end = 1
scene.render.film_transparent = True          # only the cube and its shadow carry alpha

# Ground: invisible except for the shadow it catches.
bpy.ops.mesh.primitive_plane_add(size=10, location=(0, 0, 0))
ground = bpy.context.object
ground.is_shadow_catcher = True               # confirmed on the 5.3 branch

# The element: a matte cube, roughly the size of a mug on the table.
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.5))
cube = bpy.context.object
m = bpy.data.materials.new("Element")
m.use_nodes = True                            # 5.3: no effect (trees are always on); goes in 6.0
b = m.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.8, 0.25, 0.2, 1)
b.inputs["Roughness"].default_value = 0.55
cube.data.materials.append(m)

# One sun matched by hand to the plate: direction from the plate's shadows, softness from their edges.
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(35)))
sun = bpy.context.object
sun.data.energy = 4.0
sun.data.angle = math.radians(3)              # a larger angle gives softer shadow edges

# Camera matched by hand: height and tilt of the phone that shot the plate.
bpy.ops.object.camera_add(location=(0, -3.2, 1.5), rotation=(math.radians(68), 0, 0))
cam = bpy.context.object
cam.data.lens = 26
scene.camera = cam

# Compositor: plate underneath, render (cube plus shadow, with alpha) on top.
# On 5.3 the compositor is a node group that ends in a Group Output; there is no Composite node.
tree = bpy.data.node_groups.new("PlateComp", "CompositorNodeTree")
tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = tree.nodes.new("CompositorNodeRLayers")
img = tree.nodes.new("CompositorNodeImage")
img.image = bpy.data.images.load(PLATE)
over = tree.nodes.new("CompositorNodeAlphaOver")
out = tree.nodes.new("NodeGroupOutput")
# Alpha Over on 5.3 lists Background, Foreground, Factor (4.x listed the factor first): link by name, never by index.
tree.links.new(img.outputs["Image"], over.inputs["Background"])
tree.links.new(rl.outputs["Image"], over.inputs["Foreground"])
tree.links.new(over.outputs["Image"], out.inputs[0])
scene.compositing_node_group = tree           # confirmed on the 5.3 branch

# The plate is display-referred: keep the view transform neutral so it passes through unchanged.
scene.view_settings.view_transform = "Standard"
