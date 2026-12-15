# SPDX-License-Identifier: GPL-3.0-or-later
# Look helpers for blender.preview and blender.render scripts (render-box-blender/SKILL.md, "Looks").
# It runs inside Blender and uses its Python API, so it lives in render-box-blender.
#
# Send this file as an input beside your script and import it:
#     import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
#     import looks
# Node, socket and property names were checked against the Blender 5.3 source. No function here has been run in
# Blender yet: preview one frame before a long range.
import math

import bpy

ENGINES = ("CYCLES", "BLENDER_EEVEE")


def _engine(engine):
    if engine not in ENGINES:
        raise ValueError(f"engine is one of {', '.join(ENGINES)}")
    return engine


def _fresh(name):
    """A new node material with an empty tree and its output node."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    return material, tree, tree.nodes.new("ShaderNodeOutputMaterial")


def _two_tone(tree, source, light, shadow, split):
    """``source`` (a 0..1 value or a colour) through a constant ramp: ``shadow`` below ``split``, ``light`` above."""
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*shadow, 1.0)
    ramp.color_ramp.elements[1].position = split
    ramp.color_ramp.elements[1].color = (*light, 1.0)
    tree.links.new(source, ramp.inputs["Fac"])
    return ramp.outputs["Color"]


def cel_material(name, light, shadow, engine="CYCLES", split=0.5, direction=(0.3, -0.4, 0.85)):
    """A two-tone cel material. ``light`` and ``shadow`` are RGB triples.

    CYCLES: the surface normal against the fixed ``direction`` (towards the light, world space), through a constant
    ramp into an emission. Exact colours and no noise, but no cast shadows and no reaction to the scene's lights.
    BLENDER_EEVEE (GPU machines only): Diffuse BSDF into Shader to RGB into the same ramp, so every light and every
    cast shadow moves the tone line. Shader to RGB does nothing in Cycles. ``split`` is where shadow turns to light:
    0.5 of the lit value in EEVEE; in Cycles the ramp reads the dot product, so 0.0 to 0.2 gives a half-lit ball.
    """
    engine = _engine(engine)
    material, tree, out = _fresh(name)
    if engine == "CYCLES":
        geometry = tree.nodes.new("ShaderNodeNewGeometry")
        dot = tree.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.inputs[1].default_value = direction
        tree.links.new(geometry.outputs["Normal"], dot.inputs[0])
        source = dot.outputs["Value"]
    else:
        diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
        to_rgb = tree.nodes.new("ShaderNodeShaderToRGB")
        tree.links.new(diffuse.outputs["BSDF"], to_rgb.inputs["Shader"])
        source = to_rgb.outputs["Color"]
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.0
    tree.links.new(_two_tone(tree, source, light, shadow, split), emission.inputs["Color"])
    tree.links.new(emission.outputs["Emission"], out.inputs["Surface"])
    return material


def cel_scene(scene, engine="CYCLES"):
    """Scene settings a cel frame needs: the Standard view transform, and no soft light the ramp would smear."""
    engine = _engine(engine)
    scene.view_settings.view_transform = "Standard"
    if engine == "CYCLES":
        scene.cycles.max_bounces = 0
    else:
        scene.eevee.use_raytracing = False
        scene.eevee.use_shadows = True


def hull_outline(obj, thickness=0.005, colour=(0.0, 0.0, 0.0), engine="CYCLES"):
    """An inverted-hull outline on a mesh object: a Solidify shell with flipped normals in a line material.

    CYCLES has no backface culling, so the line material hides the shell's near side itself: the Geometry node's
    Backfacing output mixes a Transparent BSDF over the line colour. BLENDER_EEVEE culls it with the material's own
    ``use_backface_culling``. ``thickness`` is in scene units: 0.002 to 0.01 for a figure about two units tall.
    Give the object a material first; the line material takes the last slot.
    """
    engine = _engine(engine)
    material, tree, out = _fresh(f"{obj.name}_outline")
    line = tree.nodes.new("ShaderNodeEmission")
    line.inputs["Color"].default_value = (*colour, 1.0)
    line.inputs["Strength"].default_value = 1.0
    if engine == "CYCLES":
        geometry = tree.nodes.new("ShaderNodeNewGeometry")
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        mix = tree.nodes.new("ShaderNodeMixShader")
        tree.links.new(geometry.outputs["Backfacing"], mix.inputs[0])
        tree.links.new(line.outputs["Emission"], mix.inputs[1])
        tree.links.new(clear.outputs["BSDF"], mix.inputs[2])
        tree.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        material.use_backface_culling = True
        tree.links.new(line.outputs["Emission"], out.inputs["Surface"])
    obj.data.materials.append(material)
    shell = obj.modifiers.new("outline", "SOLIDIFY")
    shell.thickness = thickness
    shell.offset = 1.0
    shell.use_flip_normals = True
    shell.use_rim = False
    shell.material_offset = len(obj.data.materials) - 1
    return shell


def retro_snap(obj, step=0.02):
    """PS1-style vertex wobble: a Geometry Nodes modifier, last in the stack, that snaps every vertex to a grid of
    ``step`` scene units in the active camera's space, so vertices jitter as the camera or the object moves and
    hold still when neither does. The same on both engines. Snapping in world space instead swims on still
    objects under a moving camera."""
    tree = bpy.data.node_groups.new(f"{obj.name}_snap", "GeometryNodeTree")
    tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = tree.nodes, tree.links
    group_in, group_out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    camera = nodes.new("GeometryNodeObjectInfo")
    links.new(nodes.new("GeometryNodeInputActiveCamera").outputs["Active Camera"], camera.inputs["Object"])
    itself = nodes.new("GeometryNodeObjectInfo")
    links.new(nodes.new("GeometryNodeSelfObject").outputs["Self Object"], itself.inputs["Object"])
    to_camera, to_local = nodes.new("FunctionNodeInvertMatrix"), nodes.new("FunctionNodeInvertMatrix")
    links.new(camera.outputs["Transform"], to_camera.inputs["Matrix"])
    links.new(itself.outputs["Transform"], to_local.inputs["Matrix"])
    position = nodes.new("GeometryNodeInputPosition").outputs["Position"]
    # local -> world -> camera, snap, camera -> world -> local
    chain = position
    for matrix in (itself.outputs["Transform"], to_camera.outputs["Matrix"]):
        move = nodes.new("FunctionNodeTransformPoint")
        links.new(chain, move.inputs["Vector"])
        links.new(matrix, move.inputs["Transform"])
        chain = move.outputs["Vector"]
    snap = nodes.new("ShaderNodeVectorMath")
    snap.operation = "SNAP"
    snap.inputs[1].default_value = (step, step, step)
    links.new(chain, snap.inputs[0])
    chain = snap.outputs["Vector"]
    for matrix in (camera.outputs["Transform"], to_local.outputs["Matrix"]):
        move = nodes.new("FunctionNodeTransformPoint")
        links.new(chain, move.inputs["Vector"])
        links.new(matrix, move.inputs["Transform"])
        chain = move.outputs["Vector"]
    place = nodes.new("GeometryNodeSetPosition")
    links.new(group_in.outputs[0], place.inputs["Geometry"])
    links.new(chain, place.inputs["Position"])
    links.new(place.outputs["Geometry"], group_out.inputs[0])
    modifier = obj.modifiers.new("retro_snap", "NODES")
    modifier.node_group = tree
    return modifier


def boil_tracing(frame, hold=2, tracings=3):
    """Which tracing a frame shows: each held ``hold`` frames, ``tracings`` of them in a cycle. Three tracings on
    twos read as a calm hand-drawn line; two read as a shiver; a new one every frame reads as static."""
    if hold < 1 or tracings < 1:
        raise ValueError("hold and tracings are at least 1")
    return (int(frame) // hold) % tracings


def line_boil(obj, strength=0.004, hold=2, tracings=3, scale=0.05):
    """A boiling line on a mesh or curve object: a Displace modifier reading a Clouds texture through an empty that
    jumps to a new place every ``hold`` frames and cycles through ``tracings`` places, so a held pose still
    shimmers. ``strength`` is the wobble in scene units (keep it under four pixels on screen). The same on both
    engines. The jump is a frame handler, so it lives in this Blender only: use it in a one-shot call's script,
    not in a file you save or a session."""
    texture = bpy.data.textures.new(f"{obj.name}_boil", type="CLOUDS")
    texture.noise_scale = scale
    anchor = bpy.data.objects.new(f"{obj.name}_boil", None)
    bpy.context.scene.collection.objects.link(anchor)
    wobble = obj.modifiers.new("boil", "DISPLACE")
    wobble.texture = texture
    wobble.texture_coords = "OBJECT"
    wobble.texture_coords_object = anchor
    wobble.strength = strength
    name = anchor.name

    def jump(scene, *_):
        target = bpy.data.objects.get(name)
        if target is not None:
            target.location = (7.3 * boil_tracing(scene.frame_current, hold, tracings), 0.0, 0.0)

    bpy.app.handlers.frame_change_pre.append(jump)
    jump(bpy.context.scene)
    return wobble


# -- helpers added 14 Dec 2026 -----------------------------------------------------------------------------------------
# The names below come from the Blender Python API as documented for 4.x and 5.x; they were not re-read in the 5.3
# source and nothing here has been run in Blender. Sockets whose label has changed between versions are taken by
# index.

def _to_camera(nodes, links):
    """A socket holding each point's place in the active camera's space (the camera looks down its own -Z)."""
    camera = nodes.new("GeometryNodeObjectInfo")
    links.new(nodes.new("GeometryNodeInputActiveCamera").outputs["Active Camera"], camera.inputs["Object"])
    itself = nodes.new("GeometryNodeObjectInfo")
    links.new(nodes.new("GeometryNodeSelfObject").outputs["Self Object"], itself.inputs["Object"])
    to_camera = nodes.new("FunctionNodeInvertMatrix")
    links.new(camera.outputs["Transform"], to_camera.inputs["Matrix"])
    chain = nodes.new("GeometryNodeInputPosition").outputs["Position"]
    for matrix in (itself.outputs["Transform"], to_camera.outputs["Matrix"]):
        move = nodes.new("FunctionNodeTransformPoint")
        links.new(chain, move.inputs["Vector"])
        links.new(matrix, move.inputs["Transform"])
        chain = move.outputs["Vector"]
    return chain


def affine_uv(obj, uv_map="UVMap", attribute="affine_uv"):
    """PS1-style texture warp, part one: a Geometry Nodes modifier that stores (u x depth, v x depth, depth) on every
    face corner as ``attribute``, depth being the distance in front of the active camera. A renderer interpolates an
    attribute correctly in perspective; dividing the first two parts by the third in the material
    (``affine_vector``) cancels that correction, so the texture slides across each triangle in straight screen
    lines and bends at the edges as the camera moves. Add it after ``retro_snap``. Triangulate the mesh first: the
    warp of a quad depends on how the renderer splits it. The same on both engines."""
    tree = bpy.data.node_groups.new(f"{obj.name}_affine", "GeometryNodeTree")
    tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = tree.nodes, tree.links
    group_in, group_out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    place = nodes.new("ShaderNodeSeparateXYZ")
    links.new(_to_camera(nodes, links), place.inputs["Vector"])
    depth = nodes.new("ShaderNodeMath")
    depth.operation = "MULTIPLY"
    depth.inputs[1].default_value = -1.0
    links.new(place.outputs["Z"], depth.inputs[0])
    uv = nodes.new("GeometryNodeInputNamedAttribute")
    uv.data_type = "FLOAT_VECTOR"
    uv.inputs["Name"].default_value = uv_map
    scaled = nodes.new("ShaderNodeVectorMath")
    scaled.operation = "SCALE"
    links.new(uv.outputs["Attribute"], scaled.inputs[0])
    links.new(depth.outputs["Value"], scaled.inputs["Scale"])
    parts, packed = nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeCombineXYZ")
    links.new(scaled.outputs["Vector"], parts.inputs["Vector"])
    links.new(parts.outputs["X"], packed.inputs["X"])
    links.new(parts.outputs["Y"], packed.inputs["Y"])
    links.new(depth.outputs["Value"], packed.inputs["Z"])
    store = nodes.new("GeometryNodeStoreNamedAttribute")
    store.data_type = "FLOAT_VECTOR"
    store.domain = "CORNER"
    store.inputs["Name"].default_value = attribute
    links.new(group_in.outputs[0], store.inputs["Geometry"])
    links.new(packed.outputs["Vector"], store.inputs["Value"])
    links.new(store.outputs["Geometry"], group_out.inputs[0])
    modifier = obj.modifiers.new("affine_uv", "NODES")
    modifier.node_group = tree
    return modifier


def affine_vector(tree, attribute="affine_uv"):
    """PS1-style texture warp, part two: in a material's node ``tree``, the socket to plug into an Image Texture's
    Vector input. It reads what ``affine_uv`` stored and divides u and v by the depth. Set the Image Texture's
    interpolation to Closest for the hard texels of the look."""
    read = tree.nodes.new("ShaderNodeAttribute")
    read.attribute_name = attribute
    parts, packed = tree.nodes.new("ShaderNodeSeparateXYZ"), tree.nodes.new("ShaderNodeCombineXYZ")
    tree.links.new(read.outputs["Vector"], parts.inputs["Vector"])
    for axis in ("X", "Y"):
        divide = tree.nodes.new("ShaderNodeMath")
        divide.operation = "DIVIDE"
        tree.links.new(parts.outputs[axis], divide.inputs[0])
        tree.links.new(parts.outputs["Z"], divide.inputs[1])
        tree.links.new(divide.outputs["Value"], packed.inputs[axis])
    return packed.outputs["Vector"]


def _grain(tree, scale, stretch=(1.0, 1.0, 1.0), cells=False):
    """A noise (or cell) value in the object's own space, so the grain stays on the surface as it moves."""
    coords, mapping = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = stretch
    tree.links.new(coords.outputs["Object"], mapping.inputs["Vector"])
    texture = tree.nodes.new("ShaderNodeTexVoronoi" if cells else "ShaderNodeTexNoise")
    texture.inputs["Scale"].default_value = scale
    tree.links.new(mapping.outputs["Vector"], texture.inputs["Vector"])
    return texture.outputs[0]


def _bumped(name, colour, roughness, grains):
    """A Principled material whose normal passes through one Bump for each (height socket, strength)."""
    material, tree, out = _fresh(name)
    surface = tree.nodes.new("ShaderNodeBsdfPrincipled")
    surface.inputs["Base Color"].default_value = (*colour, 1.0)
    surface.inputs["Roughness"].default_value = roughness
    normal = None
    for make, strength in grains:
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = strength
        tree.links.new(make(tree), bump.inputs["Height"])
        if normal is not None:
            tree.links.new(normal, bump.inputs["Normal"])
        normal = bump.outputs["Normal"]
    tree.links.new(normal, surface.inputs["Normal"])
    tree.links.new(surface.outputs["BSDF"], out.inputs["Surface"])
    return material


def paper_material(name, colour, fibre=0.3, scale=400.0):
    """Cut paper or card: a matt Principled surface (roughness 0.9) with long fine fibres in its normal. Colour is
    an RGB triple, ``fibre`` the strength of the grain (0.1 smooth card, 0.6 rough craft paper), ``scale`` how fine
    it is in the object's own space. Give paper its thickness with a Solidify modifier and light it from the side
    so the edges cast. The same on both engines."""
    return _bumped(name, colour, 0.9, [(lambda tree: _grain(tree, scale, stretch=(1.0, 12.0, 1.0)), fibre)])


def clay_material(name, colour, dents=0.5, prints=0.15):
    """Modelling clay: a Principled surface (roughness 0.6) with broad thumb dents (cells) under a fine grain.
    ``dents`` and ``prints`` are the two strengths; 0 removes one. Hold the animation on twos for the stop-motion
    read. The same on both engines."""
    return _bumped(name, colour, 0.6, [(lambda tree: _grain(tree, 6.0, cells=True), dents),
                                             (lambda tree: _grain(tree, 60.0), prints)])


def dispersion_glass(name, ior=1.5, spread=0.02, roughness=0.0):
    """Glass that splits light into colour, Cycles only: three Glass BSDFs, red, green and blue, whose index of
    refraction steps by ``spread`` around ``ior`` (red bends least), added together. 0.01 to 0.03 gives the fringe
    of real glass; 0.1 is a stylised prism. It needs about three times the samples of plain glass."""
    material, tree, out = _fresh(name)
    total = None
    for index, colour in enumerate(((1.0, 0.0, 0.0, 1.0), (0.0, 1.0, 0.0, 1.0), (0.0, 0.0, 1.0, 1.0))):
        glass = tree.nodes.new("ShaderNodeBsdfGlass")
        glass.inputs["Color"].default_value = colour
        glass.inputs["Roughness"].default_value = roughness
        glass.inputs["IOR"].default_value = ior + (index - 1) * spread
        if total is None:
            total = glass.outputs["BSDF"]
            continue
        add = tree.nodes.new("ShaderNodeAddShader")
        tree.links.new(total, add.inputs[0])
        tree.links.new(glass.outputs["BSDF"], add.inputs[1])
        total = add.outputs["Shader"]
    tree.links.new(total, out.inputs["Surface"])
    return material


def caustics(scene, caster, receiver, light, bounces=12):
    """Cycles shadow caustics: the bright pattern ``light`` (a light object) throws through the glass or liquid
    ``caster`` onto ``receiver``. Sets the three per-object switches Cycles asks for and lifts the scene's
    transmission bounces to at least ``bounces``. Cycles only; it draws caustics from Sun, Point and Spot lights."""
    caster.cycles.is_caustics_caster = True
    receiver.cycles.is_caustics_receiver = True
    light.data.cycles.is_caustics_light = True
    scene.cycles.caustics_refractive = True
    scene.cycles.transmission_bounces = max(scene.cycles.transmission_bounces, bounces)
    scene.cycles.max_bounces = max(scene.cycles.max_bounces, bounces)
    return caster

def face_shadow_step(forward, up, to_light):
    """The light's step for a face shadow map (image.shadow_threshold) and whether to mirror it: the angle between
    the head's forward and the light, in the head's horizontal plane, as 1 at the front and 0 behind. The map is
    painted for a light on the head's left; ``mirrored`` is true when the light is on its right. ``up`` is a unit
    vector; a light straight above or below gives 0.5."""
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))  # noqa: E731
    lift = dot(to_light, up)
    flat = [t - lift * u for t, u in zip(to_light, up)]
    size, ahead = math.sqrt(dot(flat, flat)), math.sqrt(dot(forward, forward))
    if size < 1e-9 or ahead < 1e-9:
        return 0.5, False
    angle = math.degrees(math.acos(max(-1.0, min(1.0, dot(flat, forward) / (size * ahead)))))
    left = (up[1] * forward[2] - up[2] * forward[1], up[2] * forward[0] - up[0] * forward[2],
            up[0] * forward[1] - up[1] * forward[0])
    return 1.0 - angle / 180.0, dot(flat, left) < 0


def face_shadow_material(name, shadow_map, light, shadow):
    """An anime face material for Cycles or EEVEE that reads a face shadow map (image.shadow_threshold's
    shadow_map.png, on the face's UV layout): lit where the map's value is under the light's step. Returns the
    material and its two controls, ``step`` and ``side``, which ``drive_face_shadow`` sets each frame."""
    material, tree, out = _fresh(name)
    image = bpy.data.images.load(shadow_map, check_existing=True)
    image.colorspace_settings.name = "Non-Color"
    coord, mirror = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeMapping")
    mirror.inputs["Scale"].default_value = (-1.0, 1.0, 1.0)
    mirror.inputs["Location"].default_value = (1.0, 0.0, 0.0)
    plain, flipped = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeTexImage")
    for node in (plain, flipped):
        node.image, node.interpolation, node.extension = image, "Linear", "EXTEND"
    tree.links.new(coord.outputs["UV"], plain.inputs["Vector"])
    tree.links.new(coord.outputs["UV"], mirror.inputs["Vector"])
    tree.links.new(mirror.outputs["Vector"], flipped.inputs["Vector"])
    step, side = tree.nodes.new("ShaderNodeValue"), tree.nodes.new("ShaderNodeValue")
    step.name, side.name = "face_step", "face_side"

    def math_node(operation, a, b):
        node = tree.nodes.new("ShaderNodeMath")
        node.operation = operation
        tree.links.new(a, node.inputs[0])
        tree.links.new(b, node.inputs[1])
        return node.outputs["Value"]

    gap = math_node("SUBTRACT", flipped.outputs["Color"], plain.outputs["Color"])
    value = math_node("ADD", plain.outputs["Color"], math_node("MULTIPLY", gap, side.outputs["Value"]))
    lit = math_node("LESS_THAN", value, step.outputs["Value"])
    emit = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(_two_tone(tree, lit, light, shadow, 0.5), emit.inputs["Color"])
    tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return material, {"step": step, "side": side}


def drive_face_shadow(controls, head, light, forward_axis=1, forward_sign=-1.0):
    """Sets ``face_shadow_material``'s controls from the head bone or object and the light every frame. The
    head's forward is its local axis ``forward_axis`` (1, Y) times ``forward_sign`` (-1: a head facing -Y, as
    Blender's front view sees it); its up is local Z. A frame handler, so use it in a one-shot call's script."""
    def place(scene, *_):
        m, l = head.matrix_world, light.matrix_world
        forward = tuple(forward_sign * m[i][forward_axis] for i in range(3))
        up = tuple(m[i][2] for i in range(3))
        size = math.sqrt(sum(u * u for u in up)) or 1.0
        to_light = tuple(l[i][3] - m[i][3] for i in range(3))
        step, mirrored = face_shadow_step(forward, tuple(u / size for u in up), to_light)
        controls["step"].outputs["Value"].default_value = step + 1e-4
        controls["side"].outputs["Value"].default_value = 1.0 if mirrored else 0.0

    bpy.app.handlers.frame_change_pre.append(place)
    place(bpy.context.scene)
    return place


def project_painting(camera, painting, objects, strength=1.0):
    """A matte painting thrown from ``camera`` onto simple geometry (camera projection): each object gets a
    ``projection`` UV map, a UV Project modifier with the camera as its projector, and one emission material
    showing the painting. Paint from the camera's own view, at its render aspect; move the camera a little for
    parallax, since what the painting does not show stretches."""
    image = bpy.data.images.load(painting, check_existing=True)
    width, height = image.size
    material, tree, out = _fresh("projected_painting")
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "projection"
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image, texture.extension = image, "EXTEND"
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = strength
    tree.links.new(uv.outputs["UV"], texture.inputs["Vector"])
    tree.links.new(texture.outputs["Color"], emit.inputs["Color"])
    tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    made = []
    for obj in objects:
        if "projection" not in obj.data.uv_layers:
            obj.data.uv_layers.new(name="projection")
        modifier = obj.modifiers.new("projection", "UV_PROJECT")
        modifier.uv_layer = "projection"
        modifier.projector_count = 1
        modifier.projectors[0].object = camera
        modifier.aspect_x, modifier.aspect_y = float(width), float(height)
        obj.data.materials.clear()
        obj.data.materials.append(material)
        made.append(modifier)
    return material, made
