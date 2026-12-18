"""GPL-3.0-or-later Blender helper for loading Handcraft 60fps hand animations onto armatures.

Lives in render-box-blender (listed in blender_repo/FILES) because it imports bpy.
Loads /opt/tools/assets/handcraft/library/hands.glb (MIT) and lists or appends named hand actions.
"""
from __future__ import annotations

from pathlib import Path
import bpy

DEFAULT_HANDS_GLB = Path("/opt/tools/assets/handcraft/library/hands.glb")


def load_handcraft_actions(glb_path: str | Path = DEFAULT_HANDS_GLB) -> list[str]:
    """Import the Handcraft GLB into the current Blender scene and return available action names."""
    path = Path(glb_path)
    if not path.is_file():
        raise FileNotFoundError(f"Handcraft GLB not found: {path}")
    before = set(bpy.data.actions.keys())
    bpy.ops.import_scene.gltf(filepath=str(path))
    after = set(bpy.data.actions.keys())
    return sorted(after - before) or sorted(after)


def apply_handcraft_action(armature_name: str, action_name: str) -> None:
    """Assign a loaded Handcraft action to the named armature's animation_data."""
    obj = bpy.data.objects.get(armature_name)
    if obj is None or obj.type != "ARMATURE":
        raise ValueError(f"Armature not found: {armature_name}")
    act = bpy.data.actions.get(action_name)
    if act is None:
        raise ValueError(f"Handcraft action not found: {action_name}")
    if obj.animation_data is None:
        obj.animation_data_create()
    obj.animation_data.action = act
