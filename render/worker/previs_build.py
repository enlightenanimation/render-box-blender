# SPDX-License-Identifier: GPL-3.0-or-later
"""``previs.render`` and ``matte.render`` inside Blender: build the scene text, render its tier, dump what Blender holds.

Run by ``tool_run.py previs_render`` or ``matte_render``, never by hand::

    blender -b --factory-startup -noaudio --python-exit-code 3 --python previs_build.py -- \
        <previs|matte> <scene.json> <out> <tier> <render> <samples> <frames>

``scene.json`` is already validated (``previs.validate_scene`` or ``validate_matte``) and every file it names sits in
the current folder at its input name. ``tier`` is ``clay`` (one grey material, Cycles at ``samples``, default 8),
``fast`` (EEVEE; a machine whose EEVEE cannot start stops the call ``EEVEE_UNAVAILABLE``, never a Cycles frame in its
place) or ``lit`` (Cycles at ``samples``, default 24, with OpenImageDenoise). ``render`` is ``keys`` (each shot's
first, middle and last frame), ``all`` or ``none``, and ``frames`` (comma-separated, or ``-``) names more frames to
render; a matte renders its one frame unless ``none``. At most ``MAX_RENDERS`` frames are rendered a call.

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
import sys

import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import previs  # noqa: E402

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


def image_material(name: str, path: str, tint=None, haze: float = 0.0, emit: bool = False) -> bpy.types.Material:
    """A picture on a card: shown as it was painted (emission) for a matte, lit for a set card; alpha kept; a haze
    mixes it toward ``tint`` by ``haze`` (0 to 1)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.abspath(path))
    tex.extension = "CLIP"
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

class Figure:
    """A placed figure: a root empty keyed by the scene's marks, holding human.build's objects or a proxy."""

    def __init__(self, spec, floor_z: float) -> None:
        self.id, self.height = spec["id"], spec["height_m"]
        self.root = bpy.data.objects.new(f"FIG_{self.id}", None)
        collection("02_FIGURES").objects.link(self.root)
        self.armature = None
        self.meshes = []
        self.head_object = None
        if spec.get("figure"):
            self._append(spec["figure"])
        else:
            self._proxy()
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

    def head(self) -> Vector:
        """The head's centre in world space at the current frame."""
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
        root's -Y."""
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


def world(color, strength: float) -> None:
    w = bpy.data.worlds.new("WORLD")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*color, 1.0)
    bg.inputs["Strength"].default_value = strength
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
        scene.cycles.use_denoising = tier == "lit"
        if tier == "lit":
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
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

def build_previs(doc, out: str, tier: str, render: str, samples: int, extra: set) -> dict:
    scene = reset(doc["resolution"], doc["fps"])
    pieces = {p["id"]: set_piece(p) for p in doc["set"]}
    figures = {f["id"]: Figure(f, doc["floor_z"]) for f in doc["figures"]}
    body_keys = sum(key_body(figures[f["id"]], f["body"]) for f in doc["figures"])
    face_keys = sum(key_face(figures[f["id"]], f.get("face"), doc["fps"]) for f in doc["figures"])
    physics_keys = key_physics(doc["physics"], pieces, doc["fps"]) if doc.get("physics") else 0
    for spec in doc["lights"]:
        light(spec)
    world(doc["world"]["color"], doc["world"]["strength"])
    engine = tier_settings(scene, tier, samples)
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
        aspect = scene.render.resolution_x / scene.render.resolution_y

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
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(out, "previs.blend")), compress=True)

    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    shots, rendered = [], 0
    for shot in doc["shots"]:
        cam = cams[shot["id"]]
        scene.camera = cam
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
        shots.append({"id": shot["id"], "frames": frames, "renders": renders,
                      "motion_blur": {"enabled": bool(scene.render.use_motion_blur),
                                      "shutter": round(scene.render.motion_blur_shutter, 6)}})
    return {"schema": previs.DUMP_SCHEMA, "mode": "previs", "tier": tier, "engine": engine,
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
                                                  atmos["color"] if atmos else None, haze, emit=True))
        card.visible_shadow = False
        cards[layer["id"]] = card
    figures = {}
    for f in doc["figures"]:
        spec = {**f, "keys": [{"f": 1, "location": f["location"], "facing_deg": f["facing_deg"]}], "body": []}
        figures[f["id"]] = Figure(spec, doc["ground_z"])
    bpy.ops.mesh.primitive_plane_add(size=1, location=(c["location"][0], c["location"][1], doc["ground_z"]))
    catcher = link(bpy.context.object, "01_SET")
    catcher.name = "SET_shadow_catcher"
    catcher.scale = (200, 200, 1)
    catcher.is_shadow_catcher = True
    key = doc["key"]
    az, el = math.radians(key["azimuth_deg"]), math.radians(key["elevation_deg"])
    sun = {"id": "key", "kind": "sun", "energy": key["energy"], "color_k": 5600, "size_m": 1.0, "spot_deg": 45,
           "location": [math.cos(az) * math.cos(el) * 10, math.sin(az) * math.cos(el) * 10, math.sin(el) * 10],
           "aim": [0, 0, 0]}
    light(sun)
    world((0.0, 0.0, 0.0), 0.0)
    engine = tier_settings(scene, tier if tier != "clay" else "lit", samples)
    if scene.render.engine == "CYCLES":
        scene.render.film_transparent = False
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(out, "matte.blend")), compress=True)
    if render != "none":
        render_frame(scene, os.path.join(out, "matte.png"))
    layers = {lid: {"projected": facts} for lid, facts in projected.items()}
    for lid, card in cards.items():
        corners = [card.matrix_world @ Vector(p) for p in ((-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0))]
        layers[lid] = {"quad": [uv(scene, cam, p) for p in corners]}
    figs = {}
    for fid, fig in figures.items():
        lo, hi = fig.bounds()
        base = fig.root.matrix_world.translation
        figs[fid] = {"feet": uv(scene, cam, (base.x, base.y, lo.z)), "head": uv(scene, cam, (base.x, base.y, hi.z)),
                     "height_m": round(hi.z - lo.z, 5), "lowest_z": round(lo.z, 5)}
    frame = {"f": 1, **cam_frame(cam), "camera_inside": False, "subjects": {}}
    return {"schema": previs.DUMP_SCHEMA, "mode": "matte", "tier": tier, "engine": engine,
            "blender": bpy.app.version_string, "resolution": doc["resolution"],
            "shots": [{"id": "matte", "frames": [frame], "renders": {"1": "matte.png"} if render != "none" else {},
                       "motion_blur": {"enabled": False, "shutter": 0.0}}],
            "layers": layers, "figures": figs, "render": "matte.png" if render != "none" else None}


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 7 or args[0] not in ("previs", "matte"):
        stop("BAD_ARGS", "previs_build.py -- <previs|matte> <scene.json> <out> <tier> <render> <samples> <frames>")
    mode, path, out, tier, render, samples, frames = args
    extra = {int(f) for f in frames.split(",") if f and f != "-"}
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    os.makedirs(out, exist_ok=True)
    build = build_previs if mode == "previs" else build_matte
    dump = build(doc, out, tier, render, int(samples), extra)
    with open(os.path.join(out, "dump.json"), "w", encoding="utf-8") as handle:
        json.dump(dump, handle, sort_keys=True, separators=(",", ":"))
    print(f"{mode}.render: {len(dump['shots'])} shot(s), engine {dump['engine']}, tier {tier}", flush=True)


if __name__ == "__main__":
    main()
