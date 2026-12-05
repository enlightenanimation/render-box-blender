# Route A look for S01 (GPL-3.0-or-later: it imports bpy). Applied by blender.render to previs.blend:
# simple colour on the clay (concrete, wood, a mustard top and dark trousers on the stand-in, skin, a dark city)
# and dusk light (low warm sun from the left, a sky that runs from warm at the horizon to deep blue overhead).
# Nothing moves: framing and timing stay exactly the previs's.
import bpy

scene = bpy.context.scene
scene.render.engine = "CYCLES"


def mat(name, rgb, rough=0.6, emit=None, emit_strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    return m


CONCRETE = mat("look_concrete", (0.30, 0.29, 0.28), 0.85)
PARAPET = mat("look_parapet", (0.38, 0.37, 0.35), 0.8)
HUT = mat("look_hut", (0.33, 0.31, 0.30), 0.8)
TANK = mat("look_tank", (0.22, 0.24, 0.26), 0.5)
WOOD = mat("look_wood", (0.30, 0.15, 0.06), 0.55)
SWEATER = mat("look_sweater", (0.72, 0.45, 0.04), 0.9)
JEANS = mat("look_jeans", (0.03, 0.045, 0.08), 0.8)
SKIN = mat("look_skin", (0.50, 0.33, 0.24), 0.5)
HAIR = mat("look_hair", (0.03, 0.02, 0.015), 0.7)
SHOES = mat("look_shoes", (0.80, 0.79, 0.76), 0.7)  # plain white canvas sneakers (shared/person v4)
CITY = mat("look_city", (0.05, 0.06, 0.09), 0.7, emit=(1.0, 0.72, 0.4), emit_strength=0.08)


def paint(obj, m):
    if obj.type != "MESH":
        return
    obj.data.materials.clear()
    obj.data.materials.append(m)


for o in bpy.data.objects:
    n = o.name
    if n == "SET_roof":
        paint(o, CONCRETE)
    elif n.startswith("SET_parapet"):
        paint(o, PARAPET)
    elif n == "SET_stair_hut":
        paint(o, HUT)
    elif n.startswith("SET_tank"):
        paint(o, TANK)
    elif n.startswith("SET_city"):
        paint(o, CITY)
    elif n.startswith("PRP_chair"):
        paint(o, WOOD)
    elif n.startswith("ACT_standin_"):
        part = n[len("ACT_standin_"):]
        if part.startswith(("torso", "upper_arm", "forearm")):
            paint(o, SWEATER)
        elif part.startswith(("thigh", "shin")):
            paint(o, JEANS)
        elif part.startswith("foot"):
            paint(o, SHOES)
        elif part.startswith("head"):
            paint(o, SKIN)
        elif part == "facing":
            paint(o, SKIN)
        else:
            paint(o, SWEATER if "arm" in part or "shoulder" in part or "elbow" in part else JEANS)

# short dark hair: a cap on the head sphere, carried by the neck joint
neck = bpy.data.objects["ACT_standin_neck"]
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.118, location=(0, 0, 0), segments=24, ring_count=12)
cap = bpy.context.active_object
cap.name = "ACT_standin_hair"
cap.parent = neck
cap.location = (0, 0.025, 0.15)
cap.scale = (1.0, 1.0, 0.82)
paint(cap, HAIR)

# light: low warm sun from the left, a little stronger than the clay pass
sun = bpy.data.objects["LGT_sun"]
sun.data.energy = 4.0
sun.data.color = (1.0, 0.58, 0.32)
sun.data.angle = 0.02

# dusk sky: warm at the horizon, deep blue overhead; lights the scene softly
world = scene.world
nt = world.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeValToRGB")
bg = nt.nodes.new("ShaderNodeBackground")
out = nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
cr = ramp.color_ramp
cr.elements[0].position = 0.0
cr.elements[0].color = (1.0, 0.50, 0.25, 1)
cr.elements[1].position = 0.35
cr.elements[1].color = (0.10, 0.16, 0.38, 1)
mid = cr.elements.new(0.08)
mid.color = (0.85, 0.55, 0.45, 1)
nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.9
nt.links.new(bg.outputs[0], out.inputs[0])

scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "None"
scene.render.film_transparent = False
