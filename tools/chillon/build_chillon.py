# Château de Chillon, step 6: the model, in Blender. Roofs and courtyards draped with the aerial photo, walls in stone,
# windows, eaves with their shadowed undersides; colours toned for the game's light.
#   blender -b --python build_chillon.py -- chillon_mesh3.json ortho_roof.jpg <folder with chillon_stone.png> out.glb
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1 :]
MESH, PHOTO, TEX, OUT = a[:4]
WALLS = a[4] if len(a) > 4 else None
D = json.load(open(MESH))
bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, img=None, rough=0.85, color=(0.8, 0.78, 0.72)):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Base Color"].default_value = (*color, 1)
    if img:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(img, check_existing=True)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        n = os.path.splitext(img)[0] + "_n.png"
        if os.path.exists(n):
            i = bpy.data.images.load(n)
            i.colorspace_settings.name = "Non-Color"
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = i
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


ROOF = mat("chillon_roofs", PHOTO, 0.8)
WALL = mat("chillon_wall", os.path.join(TEX, "chillon_stone.png"), 0.9)

x, z, y = np.array(D["x"]), np.array(D["z"]), np.array(D["y"])
bx, by = x, -z  # Blender: x east, y north
uv = np.array(D["uv"])
A = np.c_[bx, by, np.ones_like(bx)]
cu = np.linalg.lstsq(A, uv[:, 0], rcond=None)[0]
cv = np.linalg.lstsq(A, uv[:, 1], rcond=None)[0]
GROUND = mat("chillon_ground", PHOTO, 0.9)
bm = bmesh.new()
V = [bm.verts.new((bx[i], by[i], y[i])) for i in range(len(x))]
for f, k in D["faces"]:
    try:
        fa = bm.faces.new([V[i] for i in f])
        fa.material_index = k
    except ValueError:
        pass
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.01)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("chillon")
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("chillon", me)
bpy.context.scene.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
WIN = mat("chillon_window", None, 0.35, (0.035, 0.035, 0.04))
EAVE = mat("chillon_eave", None, 0.8, (0.30, 0.20, 0.15))  # tile edge
SOFF = mat("chillon_soffit", None, 0.9, (0.08, 0.065, 0.055))  # the shadowed underside
me.materials.append(ROOF)
me.materials.append(WALL)
me.materials.append(GROUND)
me.materials.append(WIN)
WOOD = mat("chillon_wood", None, 0.85, (0.20, 0.12, 0.07))  # the covered bridge
FLW = mat("chillon_flag_white", None, 0.7, (0.85, 0.85, 0.82))
FLG = mat("chillon_flag_green", None, 0.7, (0.02, 0.30, 0.08))
me.materials.append(EAVE)
me.materials.append(SOFF)
me.materials.append(WOOD)
me.materials.append(FLW)
me.materials.append(FLG)
ROOF.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (1, 1, 1, 1)
d = ob.modifiers.new("dec", "DECIMATE")
d.decimate_type = "DISSOLVE"
d.angle_limit = math.radians(3)
d.delimit = {"MATERIAL"}
bpy.ops.object.modifier_apply(modifier="dec")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.quads_convert_to_tris()
bpy.ops.object.mode_set(mode="OBJECT")

walls = json.load(open(WALLS)) if WALLS and os.path.exists(WALLS) else None
uvl = me.uv_layers.new(name="UVMap")
for f in me.polygons:
    n = f.normal
    if f.material_index >= 3:
        continue  # windows, eaves: plain colours
    if f.material_index in (0, 2) and abs(n.z) < 0.35:
        f.material_index = 1  # steep drops inside the survey: stone, not a stretched photo
    if f.material_index in (0, 2):  # roofs and courtyards: the photo, top-down
        for li in f.loop_indices:
            p = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (cu[0] * p.x + cu[1] * p.y + cu[2], cv[0] * p.x + cv[1] * p.y + cv[2])
    else:  # walls: stone
        h = Vector((n.x, n.y, 0)).normalized()
        t = Vector((-h.y, h.x, 0))
        for li in f.loop_indices:
            p = me.vertices[me.loops[li].vertex_index].co
            uvl.data[li].uv = (p.dot(t) / 6, p.z / 6)
print("faces", len(me.polygons))
bpy.ops.export_scene.gltf(
    filepath=OUT,
    export_format="GLB",
    use_selection=True,
    export_image_format="JPEG",
    export_jpeg_quality=88,
    export_yup=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
)
print("exported", OUT, os.path.getsize(OUT) // 1024, "KB")

# the game lights these pale textures brightly: tone the walls and roofs down in the file (baseColorFactor)
import struct

TONE = {
    "chillon_wall": [0.62, 0.6, 0.56],
    "chillon_roofs": [0.85, 0.6, 0.48],
    "chillon_ground": [0.75, 0.75, 0.72],
}  # roofs: towards the brown-red tiles
raw = open(OUT, "rb").read()
jl = struct.unpack("<I", raw[12:16])[0]
J = json.loads(raw[20 : 20 + jl])
rest = raw[20 + jl :]
for m in J["materials"]:
    if m["name"] in TONE:
        m.setdefault("pbrMetallicRoughness", {})["baseColorFactor"] = TONE[m["name"]] + [1]
js = json.dumps(J, separators=(",", ":")).encode()
while len(js) % 4:
    js += b" "
open(OUT, "wb").write(
    struct.pack("<III", 0x46546C67, 2, 20 + len(js) + len(rest))
    + struct.pack("<II", len(js), 0x4E4F534A)
    + js
    + rest
)
print("toned", OUT)
