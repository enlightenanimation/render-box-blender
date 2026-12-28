# SPDX-License-Identifier: GPL-3.0-or-later
"""``previs.render`` and ``matte.render`` inside Blender: build the scene text, render its tier, dump what Blender holds.

Run by ``tool_run.py previs_render`` or ``matte_render``, never by hand::

    blender -b --factory-startup -noaudio --python-exit-code 3 --python previs_build.py -- \
        <previs|matte> <scene.json> <out> <tier> <render> <samples> <frames> <ffmpeg|->

``scene.json`` is already validated (``previs.validate_scene`` or ``validate_matte``) and every file it names sits in
the current folder at its input name. ``tier`` is ``clay`` (one grey material, Cycles at ``samples``, default 8),
``fast`` (EEVEE; a machine whose EEVEE cannot start stops the call ``EEVEE_UNAVAILABLE``, never a Cycles frame in its
place), ``lit`` (Cycles at ``samples``, default 24, with OpenImageDenoise) or ``built`` (``lit`` with every set piece
built out by its role, ``worker/blender_set.py``, walls opened where a window or a door stands in them, and AgX in place
of a plain curve, so that a bright window does not burn out). ``render`` is ``keys`` (each shot's
first, middle and last frame), ``all`` or ``none``, and ``frames`` (comma-separated, or ``-``) names more frames to
render; a matte renders its one frame unless ``none``. At most ``MAX_RENDERS`` frames are rendered a call.

A scene whose shots have ``people`` has its figures posed by them: ``worker/set_pose.py`` says where every joint is, and
``worker/blender_pose.py`` puts a ``human.build`` figure there; a figure without a .blend is a clay body of the same
joints. What a hand holds goes with the hand, and a wall or door between the camera and a person is left out of the
picture and still lights the room. With ``<ffmpeg>`` each shot also becomes three guiding videos at the scene's size:
``<out>/<shot>.mp4`` (the picture), ``<shot>_depth.mp4`` (near is bright, one scale a shot) and ``<shot>_joints.mp4``
(the skeleton in OpenPose's colours). A frame in which nothing moved is drawn once.

Writes ``<out>/frames/<shot>_<frame>.png`` (a matte: ``<out>/matte.png``), ``<out>/dump.json``
(``render.previs_dump.v1``, read back from the built scene frame by frame) and ``<out>/previs.blend`` or
``matte.blend``. The checks run afterwards, outside Blender (``previs.previs_checks``, ``previs.matte_checks``).

The camera of every frame comes from ``previs.camera_at``, the one rule for lens language, so the text and the built
scene cannot disagree by construction; the dump still reads each number back from Blender. This file imports ``bpy``,
so it is GPL-3.0-or-later and is exported to render-box-blender (``blender_repo/FILES``).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys

import bmesh  # noqa: E402
import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_pose  # noqa: E402
import blender_set  # noqa: E402
import previs  # noqa: E402
import previs_guides  # noqa: E402

MAX_RENDERS = previs.MAX_RENDERS
HEAD_RADIUS = 0.12


def stop(code: str, reason: str) -> None:
    print(f"{code}: {reason}", flush=True)
    sys.exit(3)


# -- the empty scene ---------------------------------------------------------------------------------------------------

def reset(resolution, fps: int) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    for name in ("01_SET", "02_FIGURES", "03_CAMERAS", "04_LIGHTS"):
        scene.collection.children.link(bpy.data.collections.new(name))
    return scene


def collection(name: str) -> bpy.types.Collection:
    return bpy.data.collections[name]


def material(name: str, color, roughness: float = 0.6, emission: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def image_material(name: str, path: str, tint=None, haze: float = 0.0, emit: bool = False,
                   fills: bool = False) -> bpy.types.Material:
    """A picture on a card: shown as it was painted (emission) for a matte, lit for a set card; alpha kept; a haze
    mixes it toward ``tint`` by ``haze`` (0 to 1). A picture that ``fills`` the view has no dark rim at the frame's edge."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.abspath(path))
    tex.extension = "EXTEND" if fills else "CLIP"
    color = tex.outputs["Color"]
    if haze and tint is not None:
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["Factor"].default_value = haze
        links.new(color, mix.inputs[6])
        mix.inputs[7].default_value = (*tint, 1.0)
        color = mix.outputs[2]
    if emit:
        shader = nodes.new("ShaderNodeEmission")
        links.new(color, shader.inputs["Color"])
    else:
        shader = nodes.new("ShaderNodeBsdfPrincipled")
        links.new(color, shader.inputs["Base Color"])
    clear = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(shader.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    return mat


def link(obj: bpy.types.Object, coll: str) -> bpy.types.Object:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    collection(coll).objects.link(obj)
    return obj


# -- the set -----------------------------------------------------------------------------------------------------------

def built_piece(piece, middle) -> bpy.types.Object:
    """A piece built out by its role, in the place, turn and outline the scene gives it."""
    if piece.get("image"):
        return set_piece(piece)
    obj = blender_set.furnish(piece, piece["color"], middle)
    obj.location = piece["location"]
    obj.rotation_euler = [math.radians(a) for a in piece["rotation_deg"]]
    obj.name = f"SET_{piece['id']}"
    for part in (obj, *obj.children_recursive):
        link(part, "01_SET")
    if piece.get("surface"):
        blender_set.wear(obj, piece["surface"])
    if piece.get("surface_2"):
        blender_set.wear(obj, piece["surface_2"], 1)
    return obj


def set_piece(piece) -> bpy.types.Object:
    kind, size = piece["kind"], piece["size"]
    loc = Vector(piece["location"])
    if kind in ("plane", "card"):
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
        obj = bpy.context.object
        obj.scale = (max(size[0], 1e-4), max(size[1], 1e-4), 1)
    elif kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        obj = bpy.context.object
        obj.scale = [max(s, 1e-4) for s in size]
    elif kind == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1, location=loc, vertices=32)
        obj = bpy.context.object
        obj.scale = [max(s, 1e-4) for s in size]
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=loc, segments=32, ring_count=16)
        obj = bpy.context.object
        obj.scale = [max(s, 1e-4) for s in size]
    obj.rotation_euler = [math.radians(a) for a in piece["rotation_deg"]]
    obj.name = f"SET_{piece['id']}"
    if piece.get("image"):
        obj.data.materials.append(image_material(f"MAT_{piece['id']}", piece["image"]))
    else:
        obj.data.materials.append(material(f"MAT_{piece['id']}", piece["color"], piece["roughness"], piece["emission"]))
    return link(obj, "01_SET")


# -- figures -----------------------------------------------------------------------------------------------------------

#: The hair pieces of ``human.build``'s pack and the scene's word (``previs.HAIR``) each one reads as.
HAIR_PIECES = {"short": "short", "bob": "bob", "long": "long", "braid": "braid", "ponytail": "ponytail", "afro": "afro"}
HAIR_NAMES = r"\b(" + "|".join(HAIR_PIECES) + r")\d\d"       # bob01, never a pair of shorts


class Figure:
    """A placed figure: a root empty keyed by the scene's marks, holding human.build's objects or a proxy."""

    def __init__(self, spec, floor_z: float, posed: bool = False) -> None:
        self.id, self.height = spec["id"], spec["height_m"]
        self.root = bpy.data.objects.new(f"FIG_{self.id}", None)
        collection("02_FIGURES").objects.link(self.root)
        self.armature = None
        self.meshes = []
        self.head_object = None
        self.person = None              # set_pose.Person of the shot now set, when the scene's shots have people
        self.off: dict = {}
        self.hair = {"asked": spec.get("hair"), "given": spec.get("hair")}      # a clay body wears what the scene says
        self.dyed: list | None = None
        self.posed = posed
        if spec.get("figure"):
            self._append(spec["figure"])
        elif posed:
            pass                        # ``stand`` makes a clay body a pose, shown in its frames only
        else:
            self._proxy()
        if posed:                       # the bones and the clay take places in the world
            self.root.location = (0, 0, 0)
            return
        for key in spec["keys"]:
            x, y, z = key["location"]
            self.root.location = (x, y, z if z else floor_z)
            # human.build's figures face -Y; a facing of 0 degrees looks down +X
            self.root.rotation_euler = (0, 0, math.radians(key.get("facing_deg", 0) + 90))
            self.root.keyframe_insert("location", frame=key["f"])
            self.root.keyframe_insert("rotation_euler", frame=key["f"])

    def _append(self, path: str) -> None:
        with bpy.data.libraries.load(os.path.abspath(path), link=False) as (src, dst):
            dst.objects = list(src.objects)
        for obj in dst.objects:
            if obj is None:
                continue
            link(obj, "02_FIGURES")
            if obj.parent is None:
                obj.parent = self.root
            if obj.type == "ARMATURE" and self.armature is None:
                self.armature = obj
            elif obj.type == "MESH":
                self.meshes.append(obj)
        pieces = [found.group(1) for o in self.meshes if (found := re.search(HAIR_NAMES, o.name.lower()))]
        self.hair["given"] = HAIR_PIECES[pieces[0]] if pieces else "none"
        if not self.meshes:
            stop("FIGURE_INVALID", f"{path} holds no mesh: name human.build's .blend")
        if self.armature is not None:
            strays = sorted(o.name for o in dst.objects if o is not None and not self._of_rig(o))
            if strays:
                stop("FIGURE_INVALID", f"{path} holds {len(strays)} objects outside its rig, first {strays[0]} (a "
                                       "figure from before human.build cleared Blender's startup scene: build it again)")

    def _of_rig(self, obj) -> bool:
        """Whether ``obj`` belongs to the figure: the rig, or an object the rig deforms or that hangs under one."""
        while obj is not None:
            if obj == self.armature or any(m.type == "ARMATURE" and m.object == self.armature for m in obj.modifiers):
                return True
            obj = obj.parent
        return False

    def _proxy(self) -> None:
        body_h = self.height - 2 * HEAD_RADIUS
        bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=body_h, location=(0, 0, body_h / 2), vertices=24)
        body = link(bpy.context.object, "02_FIGURES")
        body.name = f"FIG_{self.id}_body"
        bpy.ops.mesh.primitive_uv_sphere_add(radius=HEAD_RADIUS, location=(0, 0, self.height - HEAD_RADIUS))
        head = link(bpy.context.object, "02_FIGURES")
        head.name = f"FIG_{self.id}_head"
        bpy.ops.mesh.primitive_cone_add(radius1=0.06, depth=0.15, location=(0, -0.24, body_h * 0.8),
                                        rotation=(math.radians(90), 0, 0))
        nose = link(bpy.context.object, "02_FIGURES")
        nose.name = f"FIG_{self.id}_facing"
        clay = material(f"MAT_{self.id}", (0.55, 0.5, 0.45))
        for obj in (body, head, nose):
            obj.data.materials.append(clay)
            obj.parent = self.root
        self.meshes = [body, head, nose]
        self.head_object = head

    def stand(self, person, f: int) -> None:
        """The figure in ``person``'s pose from frame ``f`` on."""
        if self.armature is not None:
            if self.dyed is None:       # one look for a figure in all shots, the clay drawing's own colours
                self.dyed = blender_set.dye(self.meshes, person.top, person.trousers)
            self.off = blender_pose.pose(self, person, f)
        else:
            for obj in self.meshes:     # the body before this one ends here
                for hidden in ("hide_render", "hide_viewport"):
                    setattr(obj, hidden, True)
                    obj.keyframe_insert(hidden, frame=f)
            body = blender_set.clay_body(f"FIG_{self.id}_{f}", person.bodies)
            link(body, "02_FIGURES").parent = self.root
            for at, gone in ((f - 1, True), (f, False)):
                for hidden in ("hide_render", "hide_viewport"):
                    setattr(body, hidden, gone)
                    body.keyframe_insert(hidden, frame=at)
            self.meshes = [body]

    def head(self) -> Vector:
        """The head's centre in world space at the current frame."""
        if self.armature is None and self.person is not None:
            return Vector(self.person.head)
        if self.head_object is not None:
            return self.head_object.matrix_world.translation.copy()
        if self.armature is not None:
            for name in ("head", "Head", "DEF-spine.006", "spine.006", "neck_01"):
                bone = self.armature.pose.bones.get(name)
                if bone is not None:
                    return self.armature.matrix_world @ ((bone.head + bone.tail) / 2)
        lo, hi = self.bounds()
        return Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z - HEAD_RADIUS))

    def facing(self) -> Vector:
        """Where the figure faces at the current frame. A rigged figure faces square to its hips' left-to-right line,
        as posed (motion turns the body inside its root, so the root alone says nothing of it); a proxy faces its
        root's -Y. A posed figure faces where its face does."""
        if self.person is not None:
            ahead = Vector(self.person.hf)
            ahead.z = 0
            if ahead.length > 1e-6:
                return ahead.normalized()
        if self.armature is not None:
            bones = self.armature.pose.bones
            for left, right in (("thigh_l", "thigh_r"), ("upperleg01.L", "upperleg01.R"), ("thigh.L", "thigh.R")):
                if left in bones and right in bones:
                    across = self.armature.matrix_world @ bones[left].head - self.armature.matrix_world @ bones[right].head
                    forward = across.cross(Vector((0, 0, 1)))
                    forward.z = 0
                    if forward.length > 1e-6:
                        return forward.normalized()
        forward = self.root.matrix_world.to_3x3() @ Vector((0, -1, 0))
        forward.z = 0
        return forward.normalized() if forward.length > 1e-9 else Vector((1, 0, 0))

    def eye(self) -> Vector:
        return self.head() + self.facing() * 0.09 + Vector((0, 0, 0.03))

    def place(self) -> Vector:
        """Where the figure stands in the world at the current frame."""
        return Vector(self.person.foot) if self.posed and self.person is not None else self.root.matrix_world.translation

    def bounds(self) -> tuple[Vector, Vector]:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        corners = []
        for obj in self.meshes:
            ev = obj.evaluated_get(depsgraph)
            corners += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
        lo = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        hi = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        return lo, hi


def key_body(figure: Figure, layers) -> int:
    """Each curve layer keyed onto the figure's armature in order (a later key replaces an earlier one at the same
    bone, channel and frame); returns how many keys were set."""
    if not layers:
        return 0
    if figure.armature is None:
        stop("FIGURE_INVALID", f"figure {figure.id} has body curves but no armature: give it human.build's .blend")
    rows = {}
    for layer in layers:
        with open(layer["src"], encoding="utf-8") as handle:
            for n, line in enumerate(handle):
                if not line.strip():
                    continue
                row = json.loads(line)
                rows[(row.get("bone", ""), row["ch"], row["f"] + layer["offset"])] = row["v"]
    arm = figure.armature
    count = 0
    for (bone, ch, f), v in sorted(rows.items(), key=lambda kv: kv[0][2]):
        if bone == "":
            owner, prop, index = _object_channel(arm, ch, figure.id)
        else:
            owner = arm.pose.bones.get(bone)
            if owner is None:
                stop("BONE_NOT_FOUND", f"figure {figure.id} has no bone {bone}")
            prop, index = _bone_channel(owner, ch, figure.id)
        values = getattr(owner, prop)
        values[index] = math.radians(v) if prop == "rotation_euler" else v
        owner.keyframe_insert(prop, index=index, frame=f)
        count += 1
    return count


def key_face(figure: Figure, face, fps: int) -> int:
    """face-layers' face track keyed onto the figure's ARKit shape keys, every frame of it; returns the keys set."""
    if not face:
        return 0
    with open(face["src"], encoding="utf-8") as handle:
        track = json.load(handle)
    channels = track.get("channels") if isinstance(track, dict) else None
    if track.get("schema") != "perf.face_track.v1" or not isinstance(channels, dict) or track.get("fps") != fps:
        stop("FACE_TRACK_INVALID", f"figure {figure.id}: {face['src']} is not a perf.face_track.v1 at {fps} fps")
    first = int(track.get("first_frame", 0)) + face["offset"]
    count = 0
    for name, values in sorted(channels.items()):
        blocks = [m.data.shape_keys.key_blocks[name] for m in figure.meshes
                  if m.data.shape_keys and name in m.data.shape_keys.key_blocks]
        if not blocks:
            stop("FACE_KEYS_MISSING", f"figure {figure.id} has no shape key {name}")
        for i, v in enumerate(values):
            for block in blocks:
                block.value = float(v)
                block.keyframe_insert("value", frame=first + i)
                count += 1
    return count


def _bone_channel(bone, ch: str, who: str):
    kind, _, axis = ch.partition(".")
    if kind == "loc" and axis in "xyz" and axis:
        return "location", "xyz".index(axis)
    if kind == "scale" and axis in "xyz" and axis:
        return "scale", "xyz".index(axis)
    if kind == "rot" and axis in ("w", "x", "y", "z"):
        bone.rotation_mode = "QUATERNION"
        return "rotation_quaternion", "wxyz".index(axis)
    stop("CHANNEL_UNKNOWN", f"figure {who}: channel {ch} is loc.x|y|z, rot.w|x|y|z or scale.x|y|z")


def _object_channel(arm, ch: str, who: str):
    if ch.startswith("obj.loc.") and ch[-1] in "xyz":
        return arm, "location", "xyz".index(ch[-1])
    if ch == "obj.rot_z_deg":
        return arm, "rotation_euler", 2
    stop("CHANNEL_UNKNOWN", f"figure {who}: an armature channel is obj.loc.x|y|z or obj.rot_z_deg")


def key_physics(physics, pieces, fps: int) -> int:
    """Each body's free joint from a physics trace keyed onto its set piece, sample time to the nearest frame."""
    import numpy as np  # noqa: PLC0415 - Blender's own numpy
    with np.load(physics["trace"], allow_pickle=False) as trace:
        t = np.asarray(trace["t"], dtype=float).reshape(-1)
        qpos = np.asarray(trace["qpos"], dtype=float)
    if qpos.ndim != 3 or physics["row"] >= qpos.shape[0] or qpos.shape[1] != t.shape[0]:
        stop("PHYSICS_TRACE_INVALID", "the trace is not physics.run's rows.npz, or has no such row")
    count = 0
    for body in physics["bodies"]:
        obj = pieces[body["id"]]
        k = body["qpos"]
        if k + 7 > qpos.shape[2]:
            stop("PHYSICS_TRACE_INVALID", f"qpos index {k} of {body['id']} is past the model's coordinates")
        obj.rotation_mode = "QUATERNION"
        last = None
        for s in range(t.shape[0]):
            f = int(round(t[s] * fps))
            if f == last:
                continue
            last = f
            q = qpos[physics["row"], s, k:k + 7]
            obj.location = (float(q[0]), float(q[1]), float(q[2]))
            obj.rotation_quaternion = (float(q[3]), float(q[4]), float(q[5]), float(q[6]))
            obj.keyframe_insert("location", frame=f)
            obj.keyframe_insert("rotation_quaternion", frame=f)
            count += 1
    return count


# -- lights and world --------------------------------------------------------------------------------------------------

def kelvin_rgb(k: float) -> tuple[float, float, float]:
    """A blackbody's colour, normalised (Tanner Helland's fit, then to linear)."""
    t = k / 100.0
    r = 255.0 if t <= 66 else 329.698727446 * (t - 60) ** -0.1332047592
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * (t - 60) ** -0.0755148492
    b = 255.0 if t >= 66 else (0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    srgb = [max(0.0, min(255.0, c)) / 255.0 for c in (r, g, b)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb)


def aim(obj, location, target, roll: float = 0.0) -> None:
    obj.matrix_world = Matrix([previs.look_at(location, target, roll)[i * 4:i * 4 + 4] for i in range(4)])


def light(spec) -> None:
    data = bpy.data.lights.new(f"LGT_{spec['id']}", spec["kind"].upper())
    data.energy = spec["energy"]
    data.color = kelvin_rgb(spec["color_k"])
    if spec["kind"] == "area":
        data.size = spec["size_m"]
    elif spec["kind"] in ("point", "spot"):
        data.shadow_soft_size = spec["size_m"]
    if spec["kind"] == "spot":
        data.spot_size = math.radians(spec["spot_deg"])
    if spec["kind"] == "sun":
        data.angle = math.radians(max(0.5, spec["size_m"]))
    obj = bpy.data.objects.new(f"LGT_{spec['id']}", data)
    collection("04_LIGHTS").objects.link(obj)
    aim(obj, spec["location"], spec["aim"])


def world(color, strength: float, hdri: str | None = None, turn_deg: float = 0.0) -> None:
    w = bpy.data.worlds.new("WORLD")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*color, 1.0)
    bg.inputs["Strength"].default_value = strength
    if hdri:
        nodes, links = w.node_tree.nodes, w.node_tree.links
        sky, turn, where = (nodes.new(n) for n in ("ShaderNodeTexEnvironment", "ShaderNodeMapping", "ShaderNodeTexCoord"))
        sky.image = bpy.data.images.load(os.path.abspath(hdri))
        turn.inputs["Rotation"].default_value[2] = math.radians(turn_deg)
        links.new(where.outputs["Generated"], turn.inputs["Vector"])
        links.new(turn.outputs["Vector"], sky.inputs["Vector"])
        links.new(sky.outputs["Color"], bg.inputs["Color"])
    bpy.context.scene.world = w


# -- render settings ---------------------------------------------------------------------------------------------------

def eevee_name() -> str:
    names = {item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if name in names:
            return name
    stop("EEVEE_UNAVAILABLE", "this Blender has no EEVEE engine")


def tier_settings(scene, tier: str, samples: int) -> str:
    if tier == "fast":
        scene.render.engine = eevee_name()
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples or 16
    else:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples or (8 if tier == "clay" else 24)
        scene.cycles.use_denoising = tier in ("lit", "built")
        if tier in ("lit", "built"):
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        if tier == "built":
            scene.view_settings.view_transform = "AgX"
            scene.render.use_persistent_data = True     # one scene, many frames: the light tree and the shapes are kept
        scene.cycles.seed = 0
    if tier == "clay":
        scene.view_layers[0].material_override = material("CLAY", (0.4, 0.4, 0.4))
    return scene.render.engine


def render_frame(scene, path: str) -> None:
    scene.render.filepath = os.path.abspath(path)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as error:
        if scene.render.engine != "CYCLES":
            stop("EEVEE_UNAVAILABLE", f"EEVEE could not render on this machine: {error}")
        raise
    if not os.path.isfile(path):
        stop("RENDER_FAILED", f"Blender wrote no {os.path.basename(path)}")


# -- reading the built scene back --------------------------------------------------------------------------------------

def cam_frame(cam) -> dict:
    m = cam.matrix_world
    return {"focal_mm": round(cam.data.lens, 6), "sensor_mm": round(cam.data.sensor_width, 6),
            "shift": [round(cam.data.shift_x, 6), round(cam.data.shift_y, 6)],
            "f_stop": round(cam.data.dof.aperture_fstop, 4) if cam.data.dof.use_dof else None,
            "focus_m": round(cam.data.dof.focus_distance, 5),
            "matrix_world": [round(m[i][j], 7) for i in range(4) for j in range(4)]}


def uv(scene, cam, point) -> list[float]:
    p = world_to_camera_view(scene, cam, Vector(point))
    return [round(p.x, 6), round(1 - p.y, 6)]


def box(scene, cam, lo, hi) -> list[float]:
    pts = [world_to_camera_view(scene, cam, Vector((x, y, z))) for x in (lo.x, hi.x) for y in (lo.y, hi.y)
           for z in (lo.z, hi.z)]
    front = [p for p in pts if p.z > 0]
    if not front:
        return [2.0, 2.0, 2.0, 2.0]
    return [round(min(p.x for p in front), 6), round(1 - max(p.y for p in front), 6),
            round(max(p.x for p in front), 6), round(1 - min(p.y for p in front), 6)]


def inside_mesh(scene, point) -> bool:
    """A point inside a closed mesh: an odd count of hits on a ray straight up."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    origin, hits = Vector(point), 0
    for _ in range(64):
        hit, location, _n, _i, _o, _m = scene.ray_cast(depsgraph, origin, Vector((0, 0, 1)))
        if not hit:
            break
        hits += 1
        origin = location + Vector((0, 0, 1e-4))
    return hits % 2 == 1


def subject_facts(scene, cam, who, figures, pieces, previous) -> dict:
    if who in figures:
        fig = figures[who]
        head, eye, lo_hi = fig.head(), fig.eye(), fig.bounds()
        r = Vector((HEAD_RADIUS, HEAD_RADIUS, HEAD_RADIUS))
        facts = {"head_box": box(scene, cam, head - r, head + r), "body_box": box(scene, cam, *lo_hi),
                 "eye": uv(scene, cam, eye), "head_world": [round(v, 5) for v in head],
                 "facing_world": [round(v, 5) for v in fig.facing()], "lowest_z": round(lo_hi[0].z, 5)}
    else:
        obj = pieces[who]
        depsgraph = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(depsgraph)
        corners = [ev.matrix_world @ Vector(c) for c in ev.bound_box]
        lo = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        hi = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        head = (lo + hi) / 2
        eye = head
        facts = {"head_box": box(scene, cam, lo, hi), "body_box": box(scene, cam, lo, hi), "eye": uv(scene, cam, eye),
                 "head_world": [round(v, 5) for v in head], "lowest_z": round(lo.z, 5)}
    facts["distance_m"] = round((Vector(facts["head_world"]) - cam.matrix_world.translation).length, 5)
    w = scene.render.resolution_x
    if previous is not None:
        facts["velocity_world"] = [round((a - b) * scene.render.fps, 5)
                                   for a, b in zip(facts["head_world"], previous["head_world"])]
        facts["speed_px"] = round(math.hypot((facts["eye"][0] - previous["eye"][0]) * w,
                                             (facts["eye"][1] - previous["eye"][1]) * scene.render.resolution_y), 3)
    else:
        facts["velocity_world"], facts["speed_px"] = [0.0, 0.0, 0.0], 0.0
    return facts


# -- previs ------------------------------------------------------------------------------------------------------------

def build_set(doc, tier: str) -> dict:
    """The set pieces' objects by id; built out by role for tier ``built``."""
    if tier != "built":
        return {p["id"]: set_piece(p) for p in doc["set"]}
    places = [k["location"] for f in doc["figures"] for k in f["keys"]] or [p["location"] for p in doc["set"]] or [[0, 0, 0]]
    middle = [sum(p[i] for p in places) / len(places) for i in range(3)]
    doc["set"], added = previs.closed_room(doc)
    lifts = blender_set.settle(doc["set"])
    for piece in doc["set"]:
        x, y, z = piece["location"]
        piece["location"] = [x, y, z + lifts.get(piece["id"], 0.0)]
    pieces = {p["id"]: built_piece(p, middle) for p in doc["set"]}
    blender_set.cut_openings([(pieces[p["id"]], p) for p in doc["set"] if p.get("role") == "wall" and p["kind"] == "box"],
                             [p for p in doc["set"] if p.get("role") in ("window", "door")])
    for name in added:      # what nobody lit for takes no light away: it is there to be seen
        pieces[name].visible_shadow = pieces[name].visible_diffuse = False
    return pieces


def play_people(doc, figures, pieces, aspect: float) -> dict:
    """Each shot's people put in their poses and what they hold into their hands, from the shot's first frame until the
    next shot's. Returns by shot the people (``set_pose.Person``) and the pieces that would hide them."""
    played = {}
    import set_pose  # noqa: PLC0415 - only a scene with people needs it
    homes = {p["id"]: p for p in doc["set"]}
    stages = {shot["id"]: set_pose.stage(doc, shot, aspect) for shot in doc["shots"]}
    staged = sorted({h["item"] for s in doc["shots"] for r in s["people"] for h in (r.get("left"), r.get("right")) if h and "item" in h}
                    | {name for s in doc["shots"] for name in (*s["hidden"], *s["places"])}
                    | {p["id"] for *_, moved in stages.values() for p in moved      # and what a shot moves out of another's way
                       if any(abs(a - b) > 1e-6 for a, b in zip(p["location"], homes[p["id"]]["location"]))})
    scales = {name: list(pieces[name].scale) for name in staged}
    for shot in doc["shots"]:
        f = shot["frame_in"]
        _, view, people, moved = stages[shot["id"]]
        for who, person in people.items():
            if figures[who].posed:
                figures[who].stand(person, f)
        here = {p["id"]: p for p in moved}
        for name in staged:
            obj, piece = pieces[name], here.get(name)
            for part in (obj, *obj.children_recursive):
                part.hide_render = piece is None
                part.keyframe_insert("hide_render", frame=f)
            if piece is None:
                continue
            turn = Matrix(piece["axes"]).transposed().to_euler() if "axes" in piece else [math.radians(a) for a in piece["rotation_deg"]]
            obj.location, obj.rotation_euler = piece["location"], turn
            obj.scale = [b / a * s if a > 0 else s for a, b, s in zip(homes[name]["size"], piece["size"], scales[name])]
            for what in ("location", "rotation_euler", "scale"):
                obj.keyframe_insert(what, frame=f)
        targets = [people[w].head for w in shot["subjects"] if w in people] or [p.head for p in people.values()]
        screens = [p["id"] for p in doc["set"] if p.get("role") in ("wall", "ceiling", "window", "door")
                   and any(crosses(homes[p["id"]], view["location"], t) for t in targets)]
        played[shot["id"]] = {"people": people, "screens": screens}
    moved_by = [part for name in staged for part in (pieces[name], *pieces[name].children_recursive)]
    for figure in figures.values():
        if figure.posed:
            moved_by += [figure.armature, *figure.meshes, *(m.data.shape_keys for m in figure.meshes)]
    for owner in moved_by:
        hold(owner)
    return played


def hold(owner) -> None:
    """The keys of ``owner`` jump from one to the next: a cut is no movement. They jump half a frame early, because the
    first frame's motion blur opens before the frame: on the frame itself it would mix in the shot before."""
    data = getattr(owner, "animation_data", None)
    if data is None or data.action is None:
        return
    for layer in data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    for key in curve.keyframe_points:
                        key.interpolation = "CONSTANT"
                        key.co.x -= 0.5


def crosses(piece, a, b) -> bool:
    """Whether a box or a plane of the set stands on the way from ``a`` to ``b``, or holds ``a``."""
    turn = Matrix.Identity(3)
    for i, angle in enumerate(piece["rotation_deg"]):
        turn = Matrix.Rotation(math.radians(angle), 3, "XYZ"[i]) @ turn
    inward = turn.transposed()
    p, d = inward @ (Vector(a) - Vector(piece["location"])), inward @ (Vector(b) - Vector(a))
    low, high = 0.0, 1.0
    for i in range(3):
        half = max(piece["size"][i], 0.01) / 2
        if abs(d[i]) < 1e-9:
            if abs(p[i]) > half:
                return False
            continue
        t0, t1 = sorted(((-half - p[i]) / d[i], (half - p[i]) / d[i]))
        low, high = max(low, t0), min(high, t1)
    return low <= high


def skeleton(figure, scene, cam) -> dict:
    """The figure's joints on the frame, ``name: [u, v, metres]``, by the names ``previs_guides`` draws."""
    if figure.person is None:
        return {}
    person, places = figure.person, {}
    if figure.armature is not None:
        bones, world_of = figure.armature.pose.bones, figure.armature.matrix_world
        for name, bone in {"neck": "neck_01", **{f"{n}_{s}": f"{b}_{s}" for s in "lr" for n, b in (
                ("shoulder", "upperarm"), ("elbow", "lowerarm"), ("wrist", "hand"), ("hip", "thigh"), ("knee", "calf"),
                ("ankle", "foot"))}}.items():
            places[name] = world_of @ bones[bone].head
        for side in "lr":
            for finger in previs_guides.FINGERS:
                for joint in (1, 2, 3):
                    bone = bones.get(f"{finger}_{joint:02d}_{side}")
                    if bone is not None:
                        places[f"{finger}_{joint}_{side}"] = world_of @ bone.head
                        if joint == 3:
                            places[f"{finger}_4_{side}"] = world_of @ bone.tail
        head = world_of @ ((bones["head"].head + bones["head"].tail) / 2)
    else:
        places = {k: Vector(v) for k, v in person.joints.items() if k in previs_guides.JOINTS}
        head = Vector(person.head)
    ahead, left, up, k = Vector(person.hf), Vector(person.hl), Vector(person.hu), person.s
    for name, (x, y, z) in {"nose": (0.105, 0, -0.018), "eye_l": (0.08, 0.032, 0.012), "eye_r": (0.08, -0.032, 0.012),
                            "ear_l": (-0.005, 0.08, -0.005), "ear_r": (-0.005, -0.08, -0.005)}.items():
        places[name] = head + (ahead * x + left * y + up * z) * k
    found = {}
    for name, place in places.items():
        p = world_to_camera_view(scene, cam, place)
        found[name] = [round(p.x, 5), round(1 - p.y, 5), round(p.z, 4)]
    return found


def depth_node(scene, folder: str) -> None:
    """Every rendered frame also writes its distances to ``folder/depth_.exr`` (metres along the view)."""
    scene.view_layers[0].use_pass_z = True
    tree = bpy.data.node_groups.new("GUIDES", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    end, layers, file = (tree.nodes.new(n) for n in ("NodeGroupOutput", "CompositorNodeRLayers", "CompositorNodeOutputFile"))
    layers.scene, layers.layer = scene, scene.view_layers[0].name
    tree.links.new(layers.outputs["Image"], end.inputs[0])
    file.directory, file.file_name = os.path.abspath(folder), "depth_"
    file.format.media_type, file.format.file_format = "IMAGE", "OPEN_EXR"
    file.format.color_mode, file.format.color_depth = "BW", "32"
    file.file_output_items.new("FLOAT", "")
    tree.links.new(layers.outputs["Depth"], file.inputs[0])
    scene.compositing_node_group = tree
    scene.render.use_compositing = True


def read_picture(path: str, channels: int):
    """A picture file's pixels as they are stored, rows from the top."""
    import numpy as np  # noqa: PLC0415 - Blender's own numpy
    image = bpy.data.images.load(os.path.abspath(path))
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    pixels = np.empty(w * h * image.channels, np.float32)
    image.pixels.foreach_get(pixels)
    many = image.channels
    bpy.data.images.remove(image)
    return pixels.reshape(h, w, many)[::-1, :, :channels]


def write_guides(ffmpeg: str, out: str, shot, fps: int, size, frames, drawn, joints) -> dict:
    """A shot's three guiding videos: ``frames`` in order, ``drawn`` the frame each one's picture was rendered as."""
    import numpy as np  # noqa: PLC0415
    names = {k: f"{shot['id']}{end}.mp4" for k, end in (("picture", ""), ("depth", "_depth"), ("joints", "_joints"))}
    folder = os.path.join(out, ".guides")
    distinct = sorted(set(drawn.values()))
    depths = {f: read_picture(os.path.join(folder, f"depth_{f:04d}.exr"), 1)[..., 0] for f in distinct}
    near, far = previs_guides.depth_range(list(depths.values()))
    videos = {k: previs_guides.Video(ffmpeg, os.path.join(out, n), size, fps) for k, n in names.items()}
    last, picture, depth = None, None, None
    for f in frames:
        if drawn[f] != last:
            last = drawn[f]
            picture = (read_picture(os.path.join(folder, f"{shot['id']}_{last:04d}.png"), 3) * 255 + 0.5).astype(np.uint8)
            depth = previs_guides.depth_picture(depths[last], near, far)
        videos["picture"].add(picture)
        videos["depth"].add(depth)
        videos["joints"].add(previs_guides.joints_picture(joints[f], size))
    for video in videos.values():
        video.close()
    return {**names, "depth_near_m": round(near, 4), "depth_far_m": round(far, 4), "frames": len(frames), "rendered": len(distinct)}


def expose(scene, shots, cams, out: str) -> float:
    """One exposure for all shots, as a phone sets it: a thumbnail of each shot's middle, its light brought to middle
    grey. Returns the stops."""
    import numpy as np  # noqa: PLC0415
    render, image = scene.render, scene.render.image_settings
    kept = (render.resolution_percentage, scene.cycles.samples, render.use_compositing, scene.camera, image.file_format, image.color_mode)
    render.resolution_percentage = max(5, round(100 * 96 / max(render.resolution_x, render.resolution_y)))
    scene.cycles.samples, render.use_compositing, image.file_format = 16, False, "OPEN_EXR"
    logs = []
    for shot in shots:
        scene.camera = cams[shot["id"]]
        scene.frame_set((shot["frame_in"] + shot["frame_out"]) // 2)
        path = os.path.join(out, ".light.exr")
        render_frame(scene, path)
        rgb = read_picture(path, 3)
        light = (rgb * (0.2126, 0.7152, 0.0722)).sum(2)
        logs.append(np.log2(np.clip(light, 1e-3, 4)).mean())
        os.remove(path)
    (render.resolution_percentage, scene.cycles.samples, render.use_compositing, scene.camera, image.file_format,
     image.color_mode) = kept
    stops = max(-3.0, min(4.0, math.log2(0.30) - float(np.mean(logs))))
    scene.view_settings.exposure = stops
    return stops


def build_previs(doc, out: str, tier: str, render: str, samples: int, extra: set, ffmpeg: str | None = None) -> dict:
    scene = reset(doc["resolution"], doc["fps"])
    aspect = doc["resolution"][0] / doc["resolution"][1]
    pieces = build_set(doc, tier)
    posed = tier == "built"        # the other tiers read none of the shots' staging
    figures = {f["id"]: Figure(f, doc["floor_z"], posed and not f["body"]) for f in doc["figures"]}
    played = play_people(doc, figures, pieces, aspect) if posed else {}
    body_keys = sum(key_body(figures[f["id"]], f["body"]) for f in doc["figures"])
    face_keys = sum(key_face(figures[f["id"]], f.get("face"), doc["fps"]) for f in doc["figures"])
    physics_keys = key_physics(doc["physics"], pieces, doc["fps"]) if doc.get("physics") else 0
    for spec in doc["lights"]:
        light(spec)
    world(doc["world"]["color"], doc["world"]["strength"], doc["world"].get("hdri"), doc["world"].get("turn_deg", 0))
    engine = tier_settings(scene, tier, samples)
    if ffmpeg:
        os.makedirs(os.path.join(out, ".guides"), exist_ok=True)
        depth_node(scene, os.path.join(out, ".guides"))
    cams = {}
    for shot in doc["shots"]:
        data = bpy.data.cameras.new(f"CAM_{shot['id']}")
        data.sensor_fit = "HORIZONTAL"
        data.sensor_width = shot["camera"]["sensor_mm"]
        data.dof.use_dof = shot["camera"]["f_stop"] is not None
        if data.dof.use_dof:
            data.dof.aperture_fstop = shot["camera"]["f_stop"]
        cam = bpy.data.objects.new(f"CAM_{shot['id']}", data)
        collection("03_CAMERAS").objects.link(cam)
        cams[shot["id"]] = cam
        marker = scene.timeline_markers.new(shot["id"], frame=shot["frame_in"])
        marker.camera = cam
        on, aim = shot["camera"]["focus_on"], shot["camera"].get("aim_on")
        for who, person in played.get(shot["id"], {}).get("people", {}).items():
            figures[who].person = person if figures[who].posed else None

        def where(name):
            if name in figures:
                return list(figures[name].eye())
            if name in pieces:
                return list(pieces[name].matrix_world.translation)
            return None
        for f in range(shot["frame_in"], shot["frame_out"] + 1):
            scene.frame_set(f)
            state = previs.camera_at(shot["camera"], f, doc["fps"], where(on), where(aim), aspect)
            cam.matrix_world = Matrix([state["matrix_world"][i * 4:i * 4 + 4] for i in range(4)])
            cam.keyframe_insert("location", frame=f)
            cam.keyframe_insert("rotation_euler", frame=f)
            data.lens = state["focal_mm"]
            data.keyframe_insert("lens", frame=f)
            data.dof.focus_distance = state["focus_m"]
            data.dof.keyframe_insert("focus_distance", frame=f)
    scene.frame_start = min(s["frame_in"] for s in doc["shots"])
    scene.frame_end = max(s["frame_out"] for s in doc["shots"])
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    stops = expose(scene, doc["shots"], cams, out) if tier == "built" and (render != "none" or ffmpeg or extra) else None
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(out, "previs.blend")), compress=True)
    shots, rendered = [], 0
    for shot in doc["shots"]:
        cam = cams[shot["id"]]
        scene.camera = cam
        play = played.get(shot["id"], {})
        for who, person in play.get("people", {}).items():
            figures[who].person = person if figures[who].posed else None
        for name, obj in pieces.items():
            for part in (obj, *obj.children_recursive):
                part.visible_camera = name not in play.get("screens", ())
        drawn, joints, still = {}, {}, None
        shutter = shot["camera"]["shutter_deg"] / 360.0
        scene.render.use_motion_blur = shutter > 0
        if shutter > 0:
            scene.render.motion_blur_shutter = shutter
        wanted = []
        if render == "all":
            wanted = list(range(shot["frame_in"], shot["frame_out"] + 1))
        elif render == "keys":
            wanted = sorted({shot["frame_in"], (shot["frame_in"] + shot["frame_out"]) // 2, shot["frame_out"]})
        wanted = set(wanted) | {f for f in extra if shot["frame_in"] <= f <= shot["frame_out"]}
        frames, renders, previous = [], {}, {}
        seen = {*shot["subjects"], *(lk["who"] for lk in shot["looks"]), *(lk["at"] for lk in shot["looks"])}
        scene.frame_set(shot["frame_in"] - 1)   # the frame before the shot gives its first frame's speeds
        previous = {who: subject_facts(scene, cam, who, figures, pieces, None) for who in seen}
        for f in range(shot["frame_in"], shot["frame_out"] + 1):
            scene.frame_set(f)
            row = {"f": f, **cam_frame(cam), "camera_inside": inside_mesh(scene, cam.matrix_world.translation),
                   "subjects": {}}
            for who in seen:
                row["subjects"][who] = subject_facts(scene, cam, who, figures, pieces, previous.get(who))
            previous = row["subjects"]
            frames.append(row)
            if f in wanted and rendered < MAX_RENDERS:
                name = f"frames/{shot['id']}_{f:04d}.png"
                render_frame(scene, os.path.join(out, name))
                renders[str(f)] = name
                rendered += 1
            if ffmpeg:
                joints[f] = [skeleton(fig, scene, cam) for fig in figures.values()]
                now = json.dumps([row["matrix_world"], row["focal_mm"], row["focus_m"], joints[f],
                                  [[round(v, 5) for r in o.matrix_world for v in r] for o in (*pieces.values(), *(
                                      x.root for x in figures.values()))]])
                moving = any(f2["body"] or f2.get("face") for f2 in doc["figures"])
                if still is None or now != still[1] or moving:
                    still = (f, now)
                    folder = os.path.join(out, ".guides")
                    render_frame(scene, os.path.join(folder, f"{shot['id']}_{f:04d}.png"))
                    os.replace(os.path.join(folder, "depth_.exr"), os.path.join(folder, f"depth_{f:04d}.exr"))
                drawn[f] = still[0]
        guides = write_guides(ffmpeg, out, shot, doc["fps"], doc["resolution"], sorted(drawn), drawn, joints) if ffmpeg else None
        middle = (shot["frame_in"] + shot["frame_out"]) // 2
        if play:
            scene.frame_set(middle)
            view = cam.matrix_world.to_3x3().transposed()
            seen_as = {w: {"joints": skeleton(f, scene, cam), "look": [round(v, 5) for v in view @ Vector(f.person.eyes)]}
                       for w, f in figures.items() if f.person is not None}
            play["middle"] = {"f": middle, "render": renders.get(str(middle)), "people": seen_as}
        shots.append({"id": shot["id"], "frames": frames, "renders": renders, **({"guides": guides} if guides else {}),
                      **({"left_out": play["screens"], "middle": play["middle"], "hair": {w: f.hair for w, f in figures.items()}, "off_m": {w: f.off for w, f in figures.items() if f.off}} if play else {}),
                      "motion_blur": {"enabled": bool(scene.render.use_motion_blur),
                                      "shutter": round(scene.render.motion_blur_shutter, 6)}})
    if ffmpeg:
        shutil.rmtree(os.path.join(out, ".guides"))
    return {"schema": previs.DUMP_SCHEMA, "mode": "previs", "tier": tier, "engine": engine, "exposure_stops": stops,
            "blender": bpy.app.version_string, "resolution": doc["resolution"], "shots": shots,
            "keys": {"body": body_keys, "face": face_keys, "physics": physics_keys}}


# -- matte -------------------------------------------------------------------------------------------------------------

def import_geometry(path: str, names) -> list:
    """The meshes a layer's geometry file adds, appended beside the scene (all of them, or the ones ``names`` lists)."""
    before = set(bpy.data.objects)
    suffix = os.path.splitext(path)[1].lower()
    if suffix == ".blend":
        with bpy.data.libraries.load(os.path.abspath(path), link=False) as (src, dst):
            dst.objects = [n for n in src.objects if names is None or n in names]
        for obj in dst.objects:
            if obj is not None:
                bpy.context.scene.collection.objects.link(obj)
    elif suffix in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
    else:
        bpy.ops.wm.obj_import(filepath=os.path.abspath(path))
    bpy.context.view_layer.update()
    found = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and len(o.data.polygons)]
    if names is not None:
        missing = sorted(set(names) - {o.name for o in found})
        if missing:
            stop("GEOMETRY_OBJECT", f"{os.path.basename(path)} has no mesh named {missing[0]}")
        found = [o for o in found if o.name in names]
    if not found:
        stop("GEOMETRY_EMPTY", f"{os.path.basename(path)} holds no mesh with faces")
    return found


def fine_enough(obj, eye) -> None:
    """Long edges halved until each is under a tenth of its distance from the camera: a picture's place is kept at the
    corners only, so across a large face seen in perspective it would be drawn askew."""
    shape = bmesh.new()
    shape.from_mesh(obj.data)
    near = obj.matrix_world.inverted() @ eye
    for _ in range(12):
        long = []
        for edge in shape.edges:
            a, b = (v.co for v in edge.verts)
            t = min(1.0, max(0.0, (near - a).dot(b - a) / max(1e-12, (b - a).length_squared)))
            if (b - a).length > 0.1 * max(0.5, (a + (b - a) * t - near).length):
                long.append(edge)
        if not long or len(shape.faces) > 150000:
            break
        bmesh.ops.subdivide_edges(shape, edges=long, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(shape, faces=[f for f in shape.faces if len(f.verts) > 4])
    shape.to_mesh(obj.data)
    shape.free()


def project_layer(scene, cam, layer, mat) -> dict:
    """A painting projected from the projection camera onto the layer's own geometry, in one pass: every face corner
    gets the place its point lands in the camera's frame as its UV (a camera projection baked into a UV map named
    ``projection``, so it holds when the camera later moves), and the painting is shown as painted. Returns what the
    check reads: the share of the geometry's points inside the camera's view and the share of its area the camera
    sees at a grazing angle (under about 15 degrees), where the painting smears."""
    meshes = import_geometry(layer["geometry"], layer.get("objects"))
    eye = cam.matrix_world.translation
    inside = total = 0
    grazing = area = 0.0
    for obj in meshes:
        link(obj, "01_SET")
        fine_enough(obj, eye)
        mesh = obj.data
        uvs = mesh.uv_layers.new(name="projection")
        mesh.uv_layers.active = uvs
        uvs.active_render = True
        world = obj.matrix_world
        normals = world.to_3x3().inverted_safe().transposed()
        points = [world @ v.co for v in mesh.vertices]
        seen = [world_to_camera_view(scene, cam, p) for p in points]
        for poly in mesh.polygons:
            for li in poly.loop_indices:
                s = seen[mesh.loops[li].vertex_index]
                uvs.data[li].uv = (s.x, s.y)
            centre = world @ poly.center
            n = (normals @ poly.normal).normalized()
            look = (eye - centre).normalized()
            a = poly.area * world.median_scale ** 2
            area += a
            if abs(n.dot(look)) < 0.26:
                grazing += a
        for s in seen:
            total += 1
            inside += int(s.z > 0 and 0 <= s.x <= 1 and 0 <= s.y <= 1)
        mesh.materials.clear()
        mesh.materials.append(mat)
        obj.name = f"LAYER_{layer['id']}_{obj.name}"
    return {"objects": len(meshes), "points": total, "in_view": round(inside / total, 4) if total else 0.0,
            "grazing": round(grazing / area, 4) if area else 0.0}


def painted_sky(path: str, sun: float) -> None:
    """The light the painting's open sky gives its people, so that their shaded side is not black: as strong beside the
    ground's ``sun`` as a full shadow leaves (``previs.SHADOW_DEPTH``), half in the farthest painting's own mean colour.
    The camera never sees it."""
    import numpy as np  # noqa: PLC0415
    image = bpy.data.images.load(os.path.abspath(path), check_existing=True)
    small = image.copy()
    small.scale(32, 18)
    rgba = np.empty(32 * 18 * 4, np.float32)
    small.pixels.foreach_get(rgba)
    bpy.data.images.remove(small)
    rgba = rgba.reshape(-1, 4)
    rgb = rgba[rgba[:, 3] > 0.5, :3]
    mean = [sum(c) / len(rgb) for c in zip(*(previs._light(p) for p in rgb.tolist()))] if len(rgb) else [1.0, 1.0, 1.0]
    grey = max(1e-3, 0.2126 * mean[0] + 0.7152 * mean[1] + 0.0722 * mean[2])
    left = 1 - previs.SHADOW_DEPTH
    world([0.5 + 0.5 * c / grey for c in mean], left / (1 - left) * sun / math.pi)
    tree = bpy.context.scene.world.node_tree
    shown, seen, black = tree.nodes.new("ShaderNodeMixShader"), tree.nodes.new("ShaderNodeLightPath"), tree.nodes.new("ShaderNodeBackground")
    black.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    tree.links.new(seen.outputs["Is Camera Ray"], shown.inputs[0])
    tree.links.new(tree.nodes["Background"].outputs[0], shown.inputs[1])
    tree.links.new(black.outputs[0], shown.inputs[2])
    tree.links.new(shown.outputs[0], next(n for n in tree.nodes if n.type == "OUTPUT_WORLD").inputs["Surface"])


def float_render(scene, path: str):
    """One frame of the scene as linear numbers, rows from the bottom up: ``(height, width, 4)``."""
    import numpy as np  # noqa: PLC0415 - Blender brings its own
    kept = scene.render.image_settings
    was = (kept.file_format, kept.color_mode, kept.color_depth)
    kept.file_format, kept.color_mode, kept.color_depth = "OPEN_EXR", "RGBA", "32"
    render_frame(scene, path)
    kept.file_format = was[0]
    kept.color_mode, kept.color_depth = was[1:]
    image = bpy.data.images.load(os.path.abspath(path))
    values = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(values)
    values = values.reshape(image.size[1], image.size[0], 4)
    bpy.data.images.remove(image)
    os.remove(path)
    return values


def ground_shadow(scene, out: str, cards, painted_on, figures, ground):
    """How much of the sun the ground keeps where a figure stands in it, 0 to 1 for each pixel. The painting is not in
    this picture: the ground and the geometry a layer is projected on are plain white under the sun alone, rendered with
    the figures and without them, and the first is divided by the second. A shadow the geometry throws on itself is
    in both, so it stays as it was painted. Figures, and the cards in front of one, cover the ground behind them."""
    import numpy as np  # noqa: PLC0415
    eye = scene.camera.matrix_world.translation
    ahead = scene.camera.matrix_world.to_3x3() @ Vector((0, 0, -1))
    farthest = max((f.place() - eye).dot(ahead) for f in figures.values())
    for card in cards.values():
        if (card.matrix_world.translation - eye).dot(ahead) >= farthest:
            card.hide_render = True
            continue
        tree = card.data.materials[0].node_tree
        shown = next(n for n in tree.nodes if n.type == "MIX_SHADER")
        tree.links.new(tree.nodes.new("ShaderNodeHoldout").outputs[0], shown.inputs[2])
    white = material("MAT_ground", (0.8, 0.8, 0.8), roughness=1.0)
    for obj in painted_on:
        obj.data.materials.clear()
        obj.data.materials.append(white)
    ground.data.materials.append(white)
    ground.hide_render = False
    bodies = [o for o in bpy.data.collections["02_FIGURES"].all_objects if o.type not in ("EMPTY", "ARMATURE")]   # hair is no mesh
    for obj in bodies:
        obj.animation_data_clear()      # a clay body's hiding is keyed: a render would bring it back into the bare ground
        obj.is_holdout = True
    scene.render.film_transparent = True
    world((0.0, 0.0, 0.0), 0.0)
    if scene.render.engine == "CYCLES":
        scene.cycles.max_bounces = 0            # the sun alone: where nothing stands in it there is no noise
        scene.cycles.use_denoising = False
        scene.cycles.use_adaptive_sampling = False
        scene.cycles.transparent_max_bounces = 64       # hair lies in many clear layers
        scene.cycles.samples = max(scene.cycles.samples, 48)
    shaded = float_render(scene, os.path.join(out, "shaded.exr"))
    for obj in bodies:
        obj.hide_render = True
    plain = float_render(scene, os.path.join(out, "plain.exr"))
    shown = shaded[..., 3] / np.maximum(plain[..., 3], 1e-3)        # how much of the ground no figure covers
    full = plain[..., :3].max(-1) * shown
    return np.where((full > 1e-3) & (shown > 0.02), np.clip(shaded[..., :3].max(-1) / np.maximum(full, 1e-3), 0, 1), 1.0)


def shade_runs(sun) -> list:
    """Where a figure's shadow lies, on the check's grid of ``previs.GRID``: ``[row from the top, first, last]``."""
    import numpy as np  # noqa: PLC0415
    across, down = previs.GRID
    cells = np.ones((down, across), np.float32)
    h, w = sun.shape
    np.minimum.at(cells, (np.arange(h)[::-1, None] * down // h, np.arange(w)[None] * across // w), sun)
    return [[int(y), int(run[0]), int(run[-1])] for y in range(down) if len(cols := np.flatnonzero(cells[y] < 0.98))
            for run in np.split(cols, np.flatnonzero(np.diff(cols) > 1) + 1)]


def render_matte(scene, out: str, cards, painted_on, figures, ground) -> list:
    """``matte.png``: the painting with its figures, darkened only where a figure's shadow falls. Returns ``shade_runs``."""
    import numpy as np  # noqa: PLC0415
    if not figures:
        render_frame(scene, os.path.join(out, "matte.png"))
        return []
    whole = float_render(scene, os.path.join(out, "whole.exr"))
    sun = ground_shadow(scene, out, cards, painted_on, figures, ground)
    whole[..., :3] *= (1 - previs.SHADOW_DEPTH * (1 - sun))[..., None]
    h, w = sun.shape
    image = bpy.data.images.new("matte", w, h, float_buffer=True)
    image.pixels.foreach_set(np.ascontiguousarray(whole, np.float32).ravel())
    image.save_render(os.path.abspath(os.path.join(out, "matte.png")), scene=scene)
    return shade_runs(sun)


def screen_box(scene, cam, lo, hi) -> list:
    """The box on screen around a box in the world: ``[left, top, right, bottom]``, 0 to 1."""
    spots = [uv(scene, cam, (x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    return [min(s[0] for s in spots), min(s[1] for s in spots), max(s[0] for s in spots), max(s[1] for s in spots)]


def build_matte(doc, out: str, tier: str, render: str, samples: int, extra: set) -> dict:
    scene = reset(doc["resolution"], 24)
    w, h = doc["resolution"]
    c = doc["camera"]
    data = bpy.data.cameras.new("CAM_matte")
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = c["sensor_mm"]
    data.lens = c["focal_mm"]
    data.clip_end = max(la["depth_m"] for la in doc["layers"]) * 1.5
    cam = bpy.data.objects.new("CAM_matte", data)
    collection("03_CAMERAS").objects.link(cam)
    aim(cam, c["location"], c["look_at"], c["roll_deg"])
    scene.camera = cam
    bpy.context.view_layer.update()
    rot = cam.matrix_world.to_3x3()
    forward = rot @ Vector((0, 0, -1))
    atmos = doc.get("atmosphere")
    cards = {}
    projected = {}
    for layer in sorted(doc["layers"], key=lambda la: -la["depth_m"]):
        d = layer["depth_m"]
        if layer.get("geometry"):
            haze = 1 - math.exp(-atmos["density"] * d) if atmos else 0.0
            projected[layer["id"]] = project_layer(scene, cam, layer, image_material(
                f"MAT_{layer['id']}", layer["image"], atmos["color"] if atmos else None, haze, emit=True))
            continue
        width = d * c["sensor_mm"] / c["focal_mm"]
        bpy.ops.mesh.primitive_plane_add(size=1)
        card = link(bpy.context.object, "01_SET")
        card.name = f"LAYER_{layer['id']}"
        card.matrix_world = Matrix.Translation(cam.matrix_world.translation + forward * d) @ rot.to_4x4() @ \
            Matrix.Diagonal((width, width * h / w, 1, 1))
        haze = 1 - math.exp(-atmos["density"] * d) if atmos else 0.0
        card.data.materials.append(image_material(f"MAT_{layer['id']}", layer["image"],
                                                  atmos["color"] if atmos else None, haze, emit=True, fills=True))
        card.visible_shadow = False
        cards[layer["id"]] = card
    figures = {}
    for f in doc["figures"]:
        spec = {**f, "keys": [{"f": 1, "location": f["location"], "facing_deg": f["facing_deg"]}], "body": []}
        figures[f["id"]] = Figure(spec, doc["ground_z"], posed=f["pose"] is not None)
    if any(f.posed for f in figures.values()):
        import set_pose  # noqa: PLC0415 - only posed people need it
        _, _, people, _ = set_pose.stage(*previs.matte_staging(doc), w / h)
        for f in doc["figures"]:
            if f["pose"] is not None:
                figure = figures[f["id"]]
                figure.dyed = None if f["top"] or f["bottom"] else []       # its own clothes, unless the matte colours them
                figure.person = people[f["id"]]
                figure.stand(figure.person, 1)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(c["location"][0], c["location"][1], doc["ground_z"]))
    ground = link(bpy.context.object, "01_SET")
    ground.name = "SET_shadow_ground"
    ground.scale = (200, 200, 1)
    ground.hide_render = True       # it only takes the figures' shadow (ground_shadow); in the painting it would hide it
    key = doc["key"]
    az, el = math.radians(key["azimuth_deg"]), math.radians(key["elevation_deg"])
    sun = {"id": "key", "kind": "sun", "energy": key["energy"], "color_k": 5600, "size_m": 1.0, "spot_deg": 45,
           "location": [math.cos(az) * math.cos(el) * 10, math.sin(az) * math.cos(el) * 10, math.sin(el) * 10],
           "aim": [0, 0, 0]}
    light(sun)
    painted_sky(max(doc["layers"], key=lambda la: la["depth_m"])["image"], key["energy"] * max(0.0, math.sin(el)))
    engine = tier_settings(scene, tier if tier != "clay" else "lit", samples)
    if scene.render.engine == "CYCLES":
        scene.render.film_transparent = False
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(out, "matte.blend")), compress=True)
    runs = []
    if render != "none":
        runs = render_matte(scene, out, cards, [o for o in bpy.data.objects if o.name.startswith("LAYER_") and
                                                o not in cards.values()], figures, ground)
    layers = {lid: {"projected": facts} for lid, facts in projected.items()}
    for lid, card in cards.items():
        corners = [card.matrix_world @ Vector(p) for p in ((-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0))]
        layers[lid] = {"quad": [uv(scene, cam, p) for p in corners]}
    figs = {}
    for fid, fig in figures.items():
        lo, hi = fig.bounds()
        base = fig.place()
        figs[fid] = {"feet": uv(scene, cam, (base.x, base.y, lo.z)), "head": uv(scene, cam, (base.x, base.y, hi.z)),
                     "height_m": round(hi.z - lo.z, 5), "lowest_z": round(lo.z, 5), "box": screen_box(scene, cam, lo, hi)}
    frame = {"f": 1, **cam_frame(cam), "camera_inside": False, "subjects": {}}
    return {"schema": previs.DUMP_SCHEMA, "mode": "matte", "tier": tier, "engine": engine,
            "blender": bpy.app.version_string, "resolution": doc["resolution"],
            "shots": [{"id": "matte", "frames": [frame], "renders": {"1": "matte.png"} if render != "none" else {},
                       "motion_blur": {"enabled": False, "shutter": 0.0}}],
            "layers": layers, "figures": figs, "shade": runs, "render": "matte.png" if render != "none" else None}


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 8 or args[0] not in ("previs", "matte"):
        stop("BAD_ARGS", "previs_build.py -- <previs|matte> <scene.json> <out> <tier> <render> <samples> <frames> <ffmpeg|->")
    mode, path, out, tier, render, samples, frames, ffmpeg = args
    extra = {int(f) for f in frames.split(",") if f and f != "-"}
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    os.makedirs(out, exist_ok=True)
    if mode == "previs":
        dump = build_previs(doc, out, tier, render, int(samples), extra, None if ffmpeg == "-" else ffmpeg)
    else:
        dump = build_matte(doc, out, tier, render, int(samples), extra)
    with open(os.path.join(out, "dump.json"), "w", encoding="utf-8") as handle:
        json.dump(dump, handle, sort_keys=True, separators=(",", ":"))
    print(f"{mode}.render: {len(dump['shots'])} shot(s), engine {dump['engine']}, tier {tier}", flush=True)


if __name__ == "__main__":
    main()
