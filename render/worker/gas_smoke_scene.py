# SPDX-License-Identifier: GPL-3.0-or-later
"""The image smoke's gas scene for ``blender.render``'s ``smoke``: a small Mantaflow fire with smoke.

A 2 m domain cube at resolution 32, open (no collision) on its top so smoke may leave there, and a 0.3 m sphere near
its floor that burns (flow type ``BOTH``, behaviour ``INFLOW``), a camera and a sun. ``worker/blender_smoke.py`` bakes
and checks it; the smoke passes when ``out/smoke.json`` holds one domain with smoke in every frame after the first and
no flame on the domain's walls. It is the call's script, so it runs before the scene rule: Blender Python is
GPL-3.0-or-later and stays out of the image recipe, which copies this file in as the case's input.
"""
import bpy

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
scene = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
domain = bpy.context.active_object
domain.name = "Chimney"
settings = domain.modifiers.new("Fluid", "FLUID")
settings.fluid_type = "DOMAIN"
settings.domain_settings.domain_type = "GAS"
settings.domain_settings.resolution_max = 32
settings.domain_settings.use_collision_border_top = False
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, location=(0, 0, 0.35))
burner = bpy.context.active_object
burner.name = "Burner"
flow = burner.modifiers.new("Fluid", "FLUID")
flow.fluid_type = "FLOW"
flow.flow_settings.flow_type = "BOTH"
flow.flow_settings.flow_behavior = "INFLOW"
burner.hide_render = True
bpy.ops.object.camera_add(location=(5, -5, 3), rotation=(1.2, 0, 0.785))
scene.camera = bpy.context.active_object
bpy.ops.object.light_add(type="SUN", location=(0, 0, 5))
