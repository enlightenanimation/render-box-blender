# SPDX-License-Identifier: GPL-3.0-or-later
# Geometry Nodes scatter with a seed, and its geometry hash (render-box-procedural/geometry_nodes.md).
# It runs inside Blender and uses its Python API, so it lives in render-box-blender.
import bpy, hashlib, json, os, sys
import numpy as np

seeds_path, height_path, out_path = sys.argv[sys.argv.index("--") + 1:]
seeds = json.load(open(seeds_path))
bpy.ops.wm.read_factory_settings(use_empty=True)

# Ground: a 120 m grid of 256 x 256 cells, displaced by the heightmap (Non-Color, mid level 0.5, 14 m range).
bpy.ops.mesh.primitive_grid_add(x_subdivisions=256, y_subdivisions=256, size=120)
ground = bpy.context.active_object
image = bpy.data.images.load(os.path.abspath(height_path))
image.colorspace_settings.name = "Non-Color"
texture = bpy.data.textures.new("height", type="IMAGE")
texture.image, texture.extension = image, "EXTEND"
displace = ground.modifiers.new("height", "DISPLACE")
displace.texture, displace.texture_coords, displace.strength, displace.mid_level = texture, "UV", 14.0, 0.5

# Scatter: points on the displaced faces, a rock on each, instances realised so the hash sees them.
tree = bpy.data.node_groups.new("scatter", "GeometryNodeTree")
tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
nodes, links = tree.nodes, tree.links
group_in, group_out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
points = nodes.new("GeometryNodeDistributePointsOnFaces")
points.inputs["Density"].default_value = 0.02          # rocks per square metre: about 290 on 14,400 m2
points.inputs["Seed"].default_value = seeds["rocks"]   # the seed lives in seeds.json, never in the code
rock = nodes.new("GeometryNodeMeshIcoSphere")
rock.inputs["Radius"].default_value = 0.6
rock.inputs["Subdivisions"].default_value = 1
place = nodes.new("GeometryNodeInstanceOnPoints")
real = nodes.new("GeometryNodeRealizeInstances")
join = nodes.new("GeometryNodeJoinGeometry")
links.new(group_in.outputs[0], points.inputs["Mesh"])
links.new(points.outputs["Points"], place.inputs["Points"])
links.new(rock.outputs["Mesh"], place.inputs["Instance"])
links.new(place.outputs["Instances"], real.inputs["Geometry"])
links.new(group_in.outputs[0], join.inputs["Geometry"])
links.new(real.outputs["Geometry"], join.inputs["Geometry"])
links.new(join.outputs["Geometry"], group_out.inputs[0])
ground.modifiers.new("scatter", "NODES").node_group = tree

# Hash the evaluated geometry: same seeds, heightmap and Blender build must give the same bytes on any machine.
graph = bpy.context.evaluated_depsgraph_get()
mesh = ground.evaluated_get(graph).to_mesh()
co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
mesh.vertices.foreach_get("co", co)
digest = hashlib.sha256(np.round(co.astype(np.float64), 4).tobytes()).hexdigest()
json.dump({"seeds": seeds, "vertices": len(mesh.vertices), "sha256": digest,
           "bounds_z": [round(float(co[2::3].min()), 3), round(float(co[2::3].max()), 3)],
           "blender": bpy.app.version_string}, open(out_path, "w"), indent=1)
print(json.dumps({"vertices": len(mesh.vertices), "sha256": digest}))
