"""``blender.render``'s molecules (``params.molecules``): each named structure file imported through Molecular Nodes
and checked against the file before anything renders.

Blender runs this after loading the call's ``.blend`` and before the call's own script. It puts the image's Molecular
Nodes 520.3.0 (GPL-3.0-or-later, ``/opt/tools/molnodes``: the extension and the wheels it ships, installed when the
image is made) on ``sys.path`` and registers it, so the call's script can ``import molecularnodes as mn`` too, then
loads each ``.pdb``, ``.cif`` or ``.mmcif`` with ``mn.Molecule.load`` in Molecular Nodes' ``spheres`` style. Each
object takes the file's name (``4HHB.cif``) and sits in Molecular Nodes' own collection; the script moves or hides it by
name and styles it through its entity, ``mn.session.get_session().match(bpy.data.objects["4HHB.cif"])``, whose
``add_style("cartoon")`` adds a style (positions are 0.1 Blender units an Angstrom, a unit a nanometre).

Then ``molecule_check.check`` reads each file on its own and compares atoms, elements, positions and bonds with the
object's mesh. A covalent bond the file declares that the import left out (an mmCIF's disulfides: Molecular Nodes
520.3.0 reads an mmCIF's bonds from residue templates only) is added to the mesh as a single bond and the file checked
again; ``added_bonds`` counts them. ``out/molecules.json`` (``render.molecules.v1``) records every file's sha256 and
checks. A failed blocker ends Blender with the scene rule's exit code before any frame renders, and names
``MOLECULE_MISMATCH`` in the op's notes (``op/notes.json`` under ``RENDER_OP_RUN``, ``note_refusal``), which the worker
answers the call with as a refusal by name, not ``OP_FAILED``.

A trajectory (``.extxyz`` or ``.xyz``: ``chem.run``'s ``traj.extxyz``, or any MD frames) needs no Molecular Nodes:
``molecule_check.read_extxyz`` reads every frame, ``unwrap`` takes each step as the atom's nearest periodic image
through the frame's own ``Lattice`` (so an atom leaving the box keeps moving, never jumps across it), and the atoms
become one mesh named after the file (an ``atomic_number`` attribute, 0.1 Blender units an Angstrom) with a shape key a
frame, keyed to play frame 1, 2, 3 ... of the scene; the call's script draws it (a Geometry Nodes instance on points,
or ``mn``'s styles on a Molecular Nodes copy). ``molecule_check.check_trajectory`` reads every shape key back against
the unwrapped file before anything renders.

Run as ``blender -b [file.blend] --python blender_molecules.py [--python script.py] ... -- --molecules '<json list>'
--molnodes <folder>``: Blender's own Python. ``molecule_args`` is pure so the contract tests run it without Blender.
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

OUT = os.path.join("out", "molecules.json")
SCHEMA = "render.molecules.v1"
#: The style every molecule loads in; the call's script adds others (``Molecule.add_style``).
STYLE = "spheres"


#: The code a failed blocker refuses the call with (``render_worker.OP_REFUSALS``).
MISMATCH = "MOLECULE_MISMATCH"


def note_refusal(message: str, folder: str | None) -> None:
    """``MOLECULE_MISMATCH`` and its message in the op's notes (``RENDER_OP_RUN``), kept beside any note already there:
    the worker makes the failed call that code, as ``mocap.py`` and ``physics.py`` do. Pure, so the contract tests run
    it without Blender."""
    if not folder or not os.path.isdir(folder):
        return
    path = os.path.join(folder, "notes.json")
    try:
        with open(path) as handle:
            notes = json.load(handle)
    except (OSError, ValueError):
        notes = {}
    notes = notes if isinstance(notes, dict) else {}
    notes.update({"refused": MISMATCH, "message": message[:300]})
    with open(path, "w") as handle:
        json.dump(notes, handle, sort_keys=True)


def molecule_args(argv: list[str]) -> tuple[list[str], str | None]:
    """The list after ``--molecules`` and the folder after ``--molnodes`` in the tail Blender leaves after ``--``."""
    tail = argv[argv.index("--") + 1:] if "--" in argv else []
    files: list[str] = []
    root = None
    for k, token in enumerate(tail[:-1]):
        if token == "--molecules":
            files = json.loads(tail[k + 1])
            if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
                raise SystemExit("blender_molecules.py needs -- --molecules <json list of files>")
        elif token == "--molnodes":
            root = tail[k + 1]
    return files, root


def mn_paths(root: str) -> list[str]:
    """The folders that make ``import molecularnodes`` work: the wheels' site-packages and the extension's parent."""
    site = sorted(glob.glob(os.path.join(root, "extensions", ".local", "lib", "python3.*", "site-packages")))
    return [*site, os.path.join(root, "extensions", "user_default")]


def read_back(obj: Any, np: Any) -> dict[str, Any]:
    """The object's mesh as ``molecule_check.check`` reads it: positions, atomic numbers and edges."""
    mesh = obj.data
    n = len(mesh.vertices)
    positions = np.empty(n * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", positions)
    numbers = np.zeros(n, dtype=np.int64)
    if "atomic_number" in mesh.attributes:
        mesh.attributes["atomic_number"].data.foreach_get("value", numbers)
    edges = np.empty(len(mesh.edges) * 2, dtype=np.int64)
    mesh.edges.foreach_get("vertices", edges)
    return {"object": obj.name, "positions": positions.reshape(-1, 3), "atomic_numbers": numbers,
            "edges": edges.reshape(-1, 2)}


def add_bonds(mesh: Any, pairs: list[list[int]]) -> None:
    """Each atom pair as a new edge, a single bond (``bond_type`` 1, biotite's ``BondType.SINGLE``)."""
    first = len(mesh.edges)
    mesh.edges.add(len(pairs))
    for k, (a, b) in enumerate(pairs):
        mesh.edges[first + k].vertices = (a, b)
    if "bond_type" in mesh.attributes:
        for k in range(len(pairs)):
            mesh.attributes["bond_type"].data[first + k].value = 1
    mesh.update()


def main() -> None:
    import bpy  # noqa: PLC0415 - Blender's own module, present only inside Blender
    import numpy as np  # noqa: PLC0415 - Blender's own NumPy

    files, root = molecule_args(sys.argv)
    if not files:
        return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import molecule_check  # noqa: PLC0415 - beside this file

    started = time.time()
    entries = [load_trajectory(bpy, np, molecule_check, path) for path in files
               if path.lower().endswith(molecule_check.TRAJECTORY_SUFFIXES)]
    files = [path for path in files if not path.lower().endswith(molecule_check.TRAJECTORY_SUFFIXES)]
    if files:
        entries += load_structures(bpy, np, molecule_check, files, root)
    finish(bpy, entries, started)


def load_trajectory(bpy: Any, np: Any, molecule_check: Any, path: str) -> dict[str, Any]:
    """One trajectory as a point mesh with a shape key a frame, each frame's key at 1 on its own scene frame only."""
    loaded = time.time()
    frames = molecule_check.read_extxyz(Path(path).read_text(errors="replace"))
    pos, _ = molecule_check.unwrap(frames)
    scale = molecule_check.WORLD_SCALE
    name = os.path.basename(path)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((pos[0] * scale).tolist(), [], [])
    attr = mesh.attributes.new("atomic_number", "INT", "POINT")
    attr.data.foreach_set("value", [molecule_check.ATOMIC_NUMBER.get(e, 0) for e in frames[0].elements])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.shape_key_add(name="Basis", from_mix=False)
    for t in range(len(pos)):
        key = obj.shape_key_add(name=f"frame_{t + 1:05d}", from_mix=False)
        key.data.foreach_set("co", (pos[t] * scale).ravel())
        for frame, value in ((t, 0.0), (t + 1, 1.0), (t + 2, 0.0)):
            if frame >= 1:
                key.value = value
                key.keyframe_insert("value", frame=frame)
    scene = bpy.context.scene
    scene.frame_end = max(scene.frame_end, len(pos))
    keys = obj.data.shape_keys.key_blocks[1:]
    back = np.empty((len(keys), len(mesh.vertices) * 3), dtype=np.float64)
    for t, key in enumerate(keys):
        key.data.foreach_get("co", back[t])
    entry = molecule_check.check_trajectory(Path(path), {"object": obj.name, "frames": back.reshape(len(keys), -1, 3),
                                                         "atomic_numbers": [molecule_check.ATOMIC_NUMBER.get(e, 0)
                                                                            for e in frames[0].elements]})
    entry.pop("missing_declared")
    entry["added_bonds"] = 0
    entry["load_s"] = round(time.time() - loaded, 3)
    print(f"BLENDER_MOLECULES {obj.name} {entry['frames']} frames of {entry['atoms']['scene']} atoms "
          f"({entry['boundary_crossings']} boundary crossings unwrapped) {'ok' if entry['ok'] else 'MISMATCH'}", flush=True)
    return entry


def load_structures(bpy: Any, np: Any, molecule_check: Any, files: list[str], root: str | None) -> list[dict[str, Any]]:
    """Each structure file through Molecular Nodes, checked against the file (and its missing declared bonds added)."""
    if not root or not os.path.isfile(os.path.join(root, "extensions", "user_default", "molecularnodes",
                                                   "blender_manifest.toml")):
        raise RuntimeError(f"NOT_IN_IMAGE: this image carries no Molecular Nodes at {root}")
    for folder in reversed(mn_paths(root)):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    import molecularnodes as mn  # noqa: PLC0415 - the image's extension, put on sys.path above

    mn.register()
    entries = []
    for path in files:
        loaded = time.time()
        mol = mn.Molecule.load(os.path.abspath(path), name=os.path.basename(path), style=STYLE)
        obj = mol.object
        entry = molecule_check.check(Path(path), read_back(obj, np))
        added = entry.pop("missing_declared")
        if added:
            add_bonds(obj.data, added)
            entry = molecule_check.check(Path(path), read_back(obj, np))
            entry.pop("missing_declared")
        entry["added_bonds"] = len(added)
        entry["load_s"] = round(time.time() - loaded, 3)
        entries.append(entry)
        print(f"BLENDER_MOLECULES {obj.name} {entry['atoms']['scene']} atoms {entry['bonds']['scene']} bonds "
              f"({entry['added_bonds']} added) {'ok' if entry['ok'] else 'MISMATCH'}", flush=True)
    return entries


def finish(bpy: Any, entries: list[dict[str, Any]], started: float) -> None:
    """``out/molecules.json`` for every file, then a refusal by name if any blocker failed."""
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if os.path.exists(OUT):
        raise RuntimeError("out/molecules.json is already there: an input may not claim an output's name")
    with open(OUT, "w") as handle:
        json.dump({"schema": SCHEMA, "engine": "molecularnodes-520.3.0", "blender": bpy.app.version_string,
                   "seconds": round(time.time() - started, 3), "molecules": entries}, handle, indent=1)
    bad = [e for e in entries if not e["ok"]]
    if bad:
        named = "; ".join(f"{e['file']}: " + ", ".join(f"{k} ({c['detail']})" for k, c in e["checks"].items()
                                                         if not c["ok"] and c["severity"] == "blocker")
                          for e in bad)
        note_refusal(f"a molecule does not match its file: {named}", os.environ.get("RENDER_OP_RUN"))
        raise RuntimeError(f"{MISMATCH}: {named}")


if __name__ == "__main__":
    main()
