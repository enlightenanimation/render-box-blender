# SPDX-License-Identifier: GPL-3.0-or-later
"""The image smoke's liquid scene for ``blender.render``'s ``liquid``: a small Mantaflow dam break.

A 2 m domain cube at resolution 32 and a 0.98 x 1.98 x 0.98 block of liquid against one wall (a fixed amount: flow
behaviour ``GEOMETRY``), a camera and a sun. ``worker/blender_liquid.py`` bakes and checks it; the smoke passes when
``out/liquid.json`` holds one domain whose volume stayed within the check's drift on every frame. It is the call's
script, so it runs before the scene rule: Blender Python is GPL-3.0-or-later and stays out of the image recipe, which
copies this file in as the case's input. Measured on the bench at resolution 64 and 120 frames (10 Dec 2026, Blender
5.3.0): the same scene held 0.956 to 0.986 of its true volume.
"""
import bpy

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
scene = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
domain = bpy.context.active_object
domain.name = "Tank"
settings = domain.modifiers.new("Fluid", "FLUID")
settings.fluid_type = "DOMAIN"
settings.domain_settings.domain_type = "LIQUID"
settings.domain_settings.resolution_max = 32
bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.5, 0, 0.5))
water = bpy.context.active_object
water.name = "Water"
water.scale = (0.98, 1.98, 0.98)
bpy.ops.object.transform_apply(scale=True)
flow = water.modifiers.new("Fluid", "FLUID")
flow.fluid_type = "FLOW"
flow.flow_settings.flow_type = "LIQUID"
flow.flow_settings.flow_behavior = "GEOMETRY"
water.hide_render = True
bpy.ops.object.camera_add(location=(5, -5, 4), rotation=(1.1, 0, 0.785))
scene.camera = bpy.context.active_object
bpy.ops.object.light_add(type="SUN", location=(0, 0, 5))
