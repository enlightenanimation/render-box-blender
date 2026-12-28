# SPDX-License-Identifier: GPL-3.0-or-later
"""structure.collapse's scene for blender.render: the debris, and the dust that follows it.

structure.collapse copies this file to out/scene.py. Give it to blender.render (or blender.preview) as ``script`` with
out/collapse.glb, out/tracks.json and out/dust.json among the inputs. With ``smoke: true`` it also builds a Mantaflow
gas domain in which the pieces dust.json names emit while they move fast and touch something (or have just broken
loose), as strongly as it says, drifting with its wind; blender.render bakes and checks it. dust.json's crumbs fly from the
broken joints with or without smoke. With ``DUST = False`` no gas is built; without dust.json the debris renders alone. Edit the constants, camera and light freely: it is a plain script.
"""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

DUST = True
RESOLUTION = 96        #: cells along the dust domain's longest side
EMITTERS = 48          #: the pieces that emit most
DENSITY = 1.0          #: a full emitter's density
VIEW = (1.0, -1.5, 0.55)  #: the camera's direction from the building
DISTANCE = 1.85        #: the camera's distance, in sizes of what it frames
COLOURS = {}           #: a material's name (or "<name> inside", the broken faces) to its (r, g, b)
SUN = (50, 35)         #: the sun's tilt from overhead and its turn, in degrees: a low sun shows dust and crumbs


def find(name):
    hit = sorted(Path.cwd().rglob(name), key=lambda p: len(p.parts))
    if not hit:
        raise RuntimeError(f"SCENE_INPUT_MISSING: {name} is not among the call's inputs (structure.collapse wrote it)")
    return hit[0]


def material(name, rgb, rough=0.85):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    shader = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = rough
    return m


def grained(plain, along):
    """``plain`` with fibres along object axis ``along``: one copy a material and axis."""
    name = f"{plain.name} grain {'xyz'[along]}"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = plain.copy()
    m.name = name
    tree = m.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgb = tuple(shader.inputs["Base Color"].default_value)[:3]
    where, stretch = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeMapping")
    stretch.inputs["Scale"].default_value = [6.0 if k == along else 120.0 for k in range(3)]
    noise, ramp, bump = (tree.nodes.new(f"ShaderNode{k}") for k in ("TexNoise", "ValToRGB", "Bump"))
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 1.0, 6.0
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.65
    ramp.color_ramp.elements[0].color = (*(0.55 * v for v in rgb), 1)
    ramp.color_ramp.elements[1].color = (*(min(1.0, 1.15 * v) for v in rgb), 1)
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.4, 0.004
    tree.links.new(where.outputs["Object"], stretch.inputs["Vector"])
    tree.links.new(stretch.outputs["Vector"], noise.inputs["Vector"])
    tree.links.new(noise.outputs[0], ramp.inputs[0])
    tree.links.new(noise.outputs[0], bump.inputs["Height"])
    tree.links.new(ramp.outputs[0], shader.inputs["Base Color"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    return m


scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
doc = json.loads(find("tracks.json").read_text())
fps, frames = doc["fps"], doc["frames"]
scene.render.fps = fps
scene.frame_start, scene.frame_end = 1, frames
bpy.ops.import_scene.gltf(filepath=str(find("collapse.glb")))
for name, rgb in COLOURS.items():
    next(n for n in bpy.data.materials[name].node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (*rgb, 1)
debris, gone_at = {}, dict(zip(doc["removed"]["names"], doc["removed"]["at_s"]))
for row in doc["pieces"]:
    obj = bpy.data.objects[row["name"]]
    obj.animation_data_clear()
    obj.parent, obj.scale, obj.rotation_mode = None, (1, 1, 1), "QUATERNION"
    debris[row["name"]] = (obj, row["track"])
    if row["name"] in gone_at:
        for hidden, frame in ((False, 1), (True, max(1, round(gone_at[row["name"]] * fps) + 1))):
            obj.hide_render = obj.hide_viewport = hidden
            obj.keyframe_insert("hide_render", frame=frame)
    last = None
    for frame, state in enumerate(row["track"], start=1):
        obj.location, obj.rotation_quaternion = state[:3], state[3:]
        if row["name"] in gone_at:
            continue
        if state != last or frame == frames:           # a piece at rest needs no key a frame
            if last is not None and state != last and frame > 2:
                obj.location, obj.rotation_quaternion = last[:3], last[3:]
                obj.keyframe_insert("location", frame=frame - 1)
                obj.keyframe_insert("rotation_quaternion", frame=frame - 1)
                obj.location, obj.rotation_quaternion = state[:3], state[3:]
            obj.keyframe_insert("location", frame=frame)
            obj.keyframe_insert("rotation_quaternion", frame=frame)
        last = state
    if row["name"] in gone_at:
        obj.location, obj.rotation_quaternion = row["track"][0][:3], row["track"][0][3:]
for (name, axis), objs in {(r["name"], tuple(r["grain"])): [debris[r["name"]][0]] for r in doc["pieces"] if r.get("grain")}.items():
    along = max(range(3), key=lambda k: abs(axis[k]))        # streaks along the grain, on the outside and the split faces
    for slot in objs[0].material_slots:
        slot.material = grained(slot.material, along)
live = [t for name, (o, t) in debris.items() if name not in gone_at]
floor = doc["floor_z"]
points = [Vector(t[0][:3]) for t in live]
home = sum(points, Vector()) / len(points)
ends = sorted((Vector(t[-1][:3]) for t in live), key=lambda p: (p - home).length)
points += ends[: max(1, int(0.9 * len(ends)))]          # the few pieces thrown farthest may leave the picture
low = Vector(min(p[k] for p in points) for k in range(3))
high = Vector(max(p[k] for p in points) for k in range(3))
middle, span = (low + high) / 2, max((high - low).length, 1.0)
if doc.get("impactor"):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=doc["impactor"]["radius_m"], segments=48, ring_count=24)
    ball = bpy.context.active_object
    ball.name = "impactor"
    ball.data.materials.append(material("ball", (0.02, 0.02, 0.025), 0.35))
    bpy.ops.object.shade_smooth()
    for frame, state in enumerate(doc["impactor"]["track"], start=1):
        ball.location = state[:3]
        ball.keyframe_insert("location", frame=frame)
bpy.ops.mesh.primitive_plane_add(size=span * 40, location=(middle.x, middle.y, floor))
bpy.context.active_object.data.materials.append(material("ground", (0.24, 0.21, 0.18)))
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(SUN[0]), 0, math.radians(SUN[1])))
bpy.context.active_object.data.energy = 4.5
bpy.context.active_object.data.angle = math.radians(1.5)
if scene.world is None:
    scene.world = bpy.data.worlds.new("sky")
scene.world.use_nodes = True
back = next((n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND"), None)
if back:
    back.inputs[0].default_value, back.inputs[1].default_value = (0.45, 0.58, 0.8, 1), 0.4
view = Vector(VIEW).normalized()
bpy.ops.object.camera_add(location=middle + view * span * DISTANCE)
scene.camera = bpy.context.active_object
scene.camera.rotation_euler = (-view).to_track_quat("-Z", "Y").to_euler()
scene.camera.data.clip_end = span * 100

try:
    plan = json.loads(find("dust.json").read_text())
except RuntimeError:
    plan = None
tones = {m.name.removesuffix(" inside"): m for o, _ in debris.values() for m in o.data.materials if m.name.endswith(" inside")}
chips = {}                                                        # one mesh a material: an operator call a crumb takes minutes
for number, crumb in enumerate((plan or {}).get("crumbs", [])):   # chips from the broken joints; wood gives slivers
    long, wide, thick = (4.0, 0.7, 0.4) if crumb["sliver"] else (1.0, 0.8, 0.7)
    if crumb["material"] not in chips:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.5)
        first = bpy.context.active_object
        chips[crumb["material"]] = first.data
        first.data.materials.append(tones.get(crumb["material"]) or debris[doc["pieces"][0]["name"]][0].data.materials[0])
        bpy.data.objects.remove(first)
    chip = bpy.data.objects.new(f"crumb_{number:03d}", chips[crumb["material"]])
    scene.collection.objects.link(chip)
    chip.scale = [crumb["size_m"] * k for k in (long, wide, thick)]
    for hidden, frame in ((True, 1), (False, crumb["frame"])):
        chip.hide_render = chip.hide_viewport = hidden
        if crumb["frame"] > 1 or not hidden:
            chip.keyframe_insert("hide_render", frame=frame)
    for step, place in enumerate(crumb["path"]):
        chip.location = place
        chip.rotation_euler = (0.9 * step + number, 0.35 * step * (step < len(crumb["path"]) - 1), number)
        if step == len(crumb["path"]) - 1:
            chip.rotation_euler = (0, 0, number)
        chip.keyframe_insert("location", frame=crumb["frame"] + step)
        chip.keyframe_insert("rotation_euler", frame=crumb["frame"] + step)
if not DUST:
    plan = None
if plan and plan["pieces"]:
    chosen = sorted(plan["pieces"].items(), key=lambda kv: -sum(kv[1]))[:EMITTERS]
    wind = Vector((*plan.get("wind_m_s", (0, 0)), 0))
    drift = wind * (frames / fps)
    lo = Vector((low.x - 0.5 * span + min(0, drift.x), low.y - 0.5 * span + min(0, drift.y), floor))
    hi = Vector((high.x + 0.5 * span + max(0, drift.x), high.y + 0.5 * span + max(0, drift.y), high.z + 0.6 * span))
    bpy.ops.mesh.primitive_cube_add(size=1, location=(lo + hi) / 2)
    domain = bpy.context.active_object
    domain.name = "DustDomain"
    domain.scale = hi - lo
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    domain["first_smoke_frame"] = min(next(f for f, v in enumerate(share, start=1) if v > 0) for _, share in chosen)
    gas = domain.modifiers.new("Fluid", "FLUID")
    gas.fluid_type = "DOMAIN"
    gas = gas.domain_settings
    gas.domain_type, gas.resolution_max = "GAS", RESOLUTION
    for side in ("front", "back", "left", "right", "top"):
        setattr(gas, f"use_collision_border_{side}", False)
    gas.alpha, gas.beta = 0.0, 1.0                        # dust is thrown by the pieces and barely rises
    gas.vorticity, gas.use_adaptive_domain = 0.3, True
    gas.use_dissolve_smoke, gas.dissolve_speed, gas.use_dissolve_smoke_log = True, 10 * fps, True
    dusty = bpy.data.materials.new("dust")
    dusty.use_nodes = True
    tree = dusty.node_tree
    tree.nodes.clear()
    volume, end = tree.nodes.new("ShaderNodeVolumePrincipled"), tree.nodes.new("ShaderNodeOutputMaterial")
    volume.inputs["Color"].default_value = (0.82, 0.75, 0.66, 1)
    volume.inputs["Density"].default_value = 40.0 / span
    volume.inputs["Anisotropy"].default_value = 0.2
    volume.inputs["Density Attribute"].default_value = "density"
    tree.links.new(volume.outputs[0], end.inputs["Volume"])
    domain.data.materials.append(dusty)
    scene.cycles.volume_bounces = 6                       # without them pale dust renders as black smoke
    for name, share in chosen:
        obj = debris[name][0]
        flow = obj.modifiers.new("Fluid", "FLUID")
        flow.fluid_type = "FLOW"
        flow = flow.flow_settings
        flow.flow_type, flow.flow_behavior = "SMOKE", "INFLOW"
        flow.surface_distance, flow.temperature, flow.subframes = 0.5, 0.15, 3
        flow.use_initial_velocity, flow.velocity_factor = True, 0.6
        path = f'modifiers["{obj.modifiers[-1].name}"].flow_settings.'
        was = None
        for frame, value in enumerate(share, start=1):
            if value == was:
                continue
            flow.use_inflow, flow.density = value > 0, DENSITY * value
            obj.keyframe_insert(path + "use_inflow", frame=frame)
            obj.keyframe_insert(path + "density", frame=frame)
            was = value
    if wind.length > 0:
        bpy.ops.object.effector_add(type="WIND", location=(lo.x, lo.y, floor), rotation=wind.to_track_quat("Z", "Y").to_euler())
        bpy.context.active_object.field.strength = wind.length
        bpy.context.active_object.field.flow = 1.0
print(f"COLLAPSE_SCENE pieces {len(debris)} dust {bool(plan and plan['pieces'])}", flush=True)
