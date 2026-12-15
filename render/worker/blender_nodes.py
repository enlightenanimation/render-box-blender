# SPDX-License-Identifier: GPL-3.0-or-later
# nodes.build: node trees (shader, geometry, compositor) written as data (render.node_tree.v1) and turned into plain
# Python that builds them with no add-on; the same Python is run here, the built trees are read back and compared
# with the data, and both are returned. With a .blend alone, its trees are read and written out as Python.
# Runs inside Blender (render-box-blender).
#   blender -b --factory-startup [<file.blend>] --python blender_nodes.py -- <spec.json or -> <out folder>
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import blender_load as bl  # noqa: E402

SCHEMA = "render.node_build.v1"
SPEC = "render.node_tree.v1"
#: Each tree kind's Blender tree type and the node type prefixes it accepts (geometry trees also take the shader
#: math nodes, as Blender's own Add menu does).
KINDS = {"shader": ("ShaderNodeTree", ("ShaderNode",)),
         "geometry": ("GeometryNodeTree", ("GeometryNode", "FunctionNode", "ShaderNodeMath", "ShaderNodeVectorMath",
                                           "ShaderNodeMapRange", "ShaderNodeValToRGB", "ShaderNodeClamp",
                                           "ShaderNodeCombineXYZ", "ShaderNodeSeparateXYZ", "ShaderNodeTex")),
         "compositor": ("CompositorNodeTree", ("CompositorNode",))}
ANY_TREE = ("NodeFrame", "NodeReroute", "NodeGroupInput", "NodeGroupOutput")
TREES_MAX, NODES_MAX = 32, 400
TOLERANCE = 1e-4


def check_spec(spec):
    """Every rule the data can break before Blender sees it: known kinds, node types the kind accepts, unique node
    names, links between declared nodes. Refuses NODES_SPEC by the first broken rule."""
    if not isinstance(spec, dict) or spec.get("schema") != SPEC:
        raise bl.Blocked("NODES_SPEC", f"the spec is a {SPEC} object")
    trees = spec.get("trees")
    if not isinstance(trees, list) or not 1 <= len(trees) <= TREES_MAX:
        raise bl.Blocked("NODES_SPEC", f"trees lists 1 to {TREES_MAX} trees")
    seen = set()
    for tree in trees:
        name, kind = tree.get("name"), tree.get("kind")
        if kind not in KINDS or not isinstance(name, str) or not name or (kind, name) in seen:
            raise bl.Blocked("NODES_SPEC", f"each tree has a unique name and a kind of {', '.join(KINDS)}")
        seen.add((kind, name))
        nodes = tree.get("nodes") or []
        if not 1 <= len(nodes) <= NODES_MAX:
            raise bl.Blocked("NODES_SPEC", f"{name} has 1 to {NODES_MAX} nodes")
        names = set()
        for node in nodes:
            kind_ok = str(node.get("type", "")).startswith(KINDS[kind][1] + ANY_TREE)
            if not kind_ok or not isinstance(node.get("name"), str) or node["name"] in names:
                raise bl.Blocked("NODES_SPEC", f"node {node.get('name')!r} in {name}: a unique name and a {kind} type")
            names.add(node["name"])
        for link in tree.get("links") or []:
            if not isinstance(link, list) or len(link) != 4 or link[0] not in names or link[2] not in names:
                raise bl.Blocked("NODES_SPEC", f"a link in {name} is [from node, output, to node, input] on its nodes")
    return trees


def _literal(value):
    return repr(tuple(value) if isinstance(value, list) else value)


def to_python(doc):
    """Plain Python that builds every tree of a render.node_tree.v1 document in the open .blend: no add-on, nothing
    but bpy. A socket key ``#<n>`` is the n-th socket, for nodes whose sockets share a name."""
    lines = ["# Built by Render Box nodes.build from render.node_tree.v1. Run inside Blender: no add-on needed.",
             "import bpy", "", "", "def sock(sockets, key):",
             "    return sockets[int(key[1:])] if key.startswith('#') else sockets[key]", "", ""]
    for i, tree in enumerate(doc["trees"]):
        kind, name = tree["kind"], tree["name"]
        lines.append(f"def build_{i}():")
        if kind == "shader":
            lines += [f"    owner = bpy.data.materials.get({name!r}) or bpy.data.materials.new({name!r})",
                      "    tree = owner.node_tree"]
        else:
            lines += [f"    tree = bpy.data.node_groups.get({name!r})",
                      f"    tree = tree or bpy.data.node_groups.new({name!r}, {KINDS[kind][0]!r})"]
        lines += ["    tree.nodes.clear()", "    tree.interface.clear()" if kind != "shader" else "    pass",
                  "    n = {}"]
        for item in tree.get("interface") or []:
            lines.append(f"    tree.interface.new_socket(name={item['name']!r}, in_out={item['in_out']!r}, "
                         f"socket_type={item['socket_type']!r})")
        for node in tree["nodes"]:
            ref = f"n[{node['name']!r}]"
            lines.append(f"    {ref} = tree.nodes.new({node['type']!r})")
            lines.append(f"    {ref}.name = {ref}.label = {node['name']!r}")
            lines.append(f"    {ref}.location = {_literal(node.get('location') or [0, 0])}")
            for key, value in (node.get("props") or {}).items():
                lines.append(f"    {ref}.{key} = {_literal(value)}")
            for key, value in (node.get("inputs") or {}).items():
                lines.append(f"    sock({ref}.inputs, {key!r}).default_value = {_literal(value)}")
        for a, out, b, inp in tree.get("links") or []:
            lines.append(f"    tree.links.new(sock(n[{a!r}].outputs, {out!r}), sock(n[{b!r}].inputs, {inp!r}))")
        lines += ["    return tree", "", ""]
    lines += ["def build_all():", "    return [" + ", ".join(f"build_{i}()" for i in range(len(doc["trees"]))) + "]",
              "", "", "if __name__ == '__main__':", "    build_all()", ""]
    return "\n".join(lines)


def same(a, b):
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), abs_tol=TOLERANCE)
    return a == b


def differences(spec, read):
    """What the built trees lack of the data: a node, a value or a link the readback does not show."""
    found, out = {(t["kind"], t["name"]): t for t in read["trees"]}, []
    for tree in spec["trees"]:
        built = found.get((tree["kind"], tree["name"]))
        if built is None:
            out.append(f"tree {tree['name']} was not built")
            continue
        nodes = {n["name"]: n for n in built["nodes"]}
        for node in tree["nodes"]:
            have = nodes.get(node["name"])
            if have is None:
                out.append(f"{tree['name']}: node {node['name']} missing")
                continue
            for key, value in (node.get("inputs") or {}).items():
                if not same(value, have["inputs"].get(key)):
                    out.append(f"{tree['name']}: {node['name']}.{key} reads {have['inputs'].get(key)!r}")
        links = {tuple(link) for link in built["links"]}
        for link in tree.get("links") or []:
            if tuple(link) not in links:
                out.append(f"{tree['name']}: link {link} missing or invalid")
    return out


def _value(socket):
    value = getattr(socket, "default_value", None)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    try:
        return [round(float(v), 6) for v in value]
    except TypeError:
        return None


def _key(sockets, socket):
    """The socket's name, or ``#<n>`` when another socket of the node shares its name."""
    name = socket.name
    shared = sum(1 for s in sockets if s.name == name) > 1
    return f"#{list(sockets).index(socket)}" if shared else name


def read_tree(tree, kind, name):
    base = {p.identifier for p in bpy.types.Node.bl_rna.properties}
    nodes = []
    for node in tree.nodes:
        props = {}
        for prop in node.bl_rna.properties:
            if prop.identifier in base or prop.is_readonly or prop.type not in ("ENUM", "INT", "FLOAT", "BOOLEAN"):
                continue
            if getattr(prop, "is_array", False) or (prop.type == "ENUM" and prop.is_enum_flag):
                continue
            props[prop.identifier] = getattr(node, prop.identifier)
        inputs = {_key(node.inputs, s): _value(s) for s in node.inputs
                  if not s.is_linked and _value(s) is not None and s.enabled}
        nodes.append({"name": node.name, "type": node.bl_idname, "location": [round(node.location[0], 1),
                      round(node.location[1], 1)], "props": props, "inputs": inputs})
    links = [[l.from_node.name, _key(l.from_node.outputs, l.from_socket), l.to_node.name,
              _key(l.to_node.inputs, l.to_socket)] for l in tree.links if l.is_valid]
    interface = [{"name": item.name, "in_out": item.in_out, "socket_type": item.socket_type}
                 for item in getattr(tree, "interface", None).items_tree if item.item_type == "SOCKET"] \
        if kind != "shader" else []
    return {"name": name, "kind": kind, "interface": interface, "nodes": nodes, "links": links}


def read_file():
    trees = [read_tree(m.node_tree, "shader", m.name) for m in bpy.data.materials if m.node_tree is not None]
    kind_of = {value[0]: key for key, value in KINDS.items()}
    trees += [read_tree(g, kind_of[g.bl_idname], g.name) for g in bpy.data.node_groups if g.bl_idname in kind_of]
    return {"schema": SPEC, "trees": trees}


def attach(spec):
    for tree in spec["trees"]:
        target = tree.get("attach")
        if not target:
            continue
        if tree["kind"] == "compositor":
            bpy.context.scene.compositing_node_group = bpy.data.node_groups[tree["name"]]
            continue
        obj = bpy.data.objects.get(target)
        if obj is None or obj.type != "MESH":
            raise bl.Blocked("NODES_ATTACH", f"{tree['name']} attaches to {target}, which is not a mesh object")
        if tree["kind"] == "shader":
            obj.data.materials.append(bpy.data.materials[tree["name"]])
        else:
            obj.modifiers.new(tree["name"], "NODES").node_group = bpy.data.node_groups[tree["name"]]


def work(spec_path):
    started = time.time()
    spec = None
    if spec_path != "-":
        with open(spec_path, encoding="utf-8") as handle:
            spec = json.load(handle)
        check_spec(spec)
        code = to_python(spec)
        scope = {"__name__": "nodes_build"}
        try:
            exec(compile(code, "nodes.py", "exec"), scope)          # the same Python the call returns
            scope["build_all"]()
        except (KeyError, AttributeError, RuntimeError, TypeError, ValueError) as error:
            raise bl.Blocked("NODES_BUILD", f"{type(error).__name__}: {error}") from error
        attach(spec)
    read = read_file()
    gaps = differences(spec, read) if spec else []
    if gaps:
        raise bl.Blocked("NODES_READBACK", "; ".join(gaps[:8]))
    doc = spec if spec else read
    with open(os.path.join(OUT, "nodes.py"), "w", encoding="utf-8") as handle:
        handle.write(to_python(doc))
    bl.report(OUT, read, file="nodes.json")
    name = os.path.splitext(os.path.basename(bpy.data.filepath))[0] or "nodes"
    bl.save(OUT, name, export_glb=False)
    return {"name": name, "built": spec is not None, "trees": len(doc["trees"]),
            "nodes": sum(len(t["nodes"]) for t in doc["trees"]), "links": sum(len(t.get("links") or []) for t in doc["trees"]),
            "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    SPEC_PATH, OUT = sys.argv[sys.argv.index("--") + 1:][:2]
    bl.main(lambda: work(SPEC_PATH), OUT, SCHEMA)
