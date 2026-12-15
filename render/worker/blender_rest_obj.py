# SPDX-License-Identifier: GPL-3.0-or-later
# The image smoke's face.shapes_from_template target: the mesh with the most shape keys in a .blend, at rest, written
# as an OBJ (which keeps no shape keys), so the target head lies exactly over the template's. Runs inside Blender
# (render-box-blender).
#   blender -b --factory-startup <file.blend> --python blender_rest_obj.py -- <out.obj>
import sys

import bpy

mesh = max((o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys),
           key=lambda o: len(o.data.shape_keys.key_blocks))
# Every key at 0 first: the export writes the mixed shape, and a key left at a value moves the target off the template's
# rest (the farm's first round, 14 Dec 2026: mouthPucker found no target lip to carry onto).
for block in mesh.data.shape_keys.key_blocks:
    block.value = 0.0
bpy.ops.object.select_all(action="DESELECT")
mesh.select_set(True)
bpy.context.view_layer.objects.active = mesh
bpy.ops.wm.obj_export(filepath=sys.argv[-1], export_selected_objects=True, apply_modifiers=False, export_materials=False)
