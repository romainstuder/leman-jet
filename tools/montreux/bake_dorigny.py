# Bake ambient occlusion (Cycles) into a second UV set and export one GLB for the game.
import os as _os
import sys
import time

import bpy

HERE = _os.path.dirname(_os.path.abspath(__file__))

bpy.ops.wm.open_mainfile(filepath=_os.path.join(HERE, "dorigny.blend"))
S = bpy.context.scene
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 64
S.render.bake.margin = 4
SIZES = {
    "dor_rlc": 2048,
    "dor_artlab": 1024,
    "dor_stcc": 1024,
    "dor_vortex": 1024,
    "dor_unitheque": 1024,
    "dor_amphimax": 512,
    "dor_chateau": 512,
    "dor_anthropole": 1024,
    "dor_internef": 1024,
    "dor_amphipole": 1024,
    "dor_geopolis": 1024,
}
VAR = []
for n in VAR:
    SIZES[n] = 512

# One glTF output group shared by all materials ("glTF Material Output" is what the exporter looks for)
grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
grp.nodes.new("NodeGroupInput")


def bake(name, size):
    ob = bpy.data.objects[name]
    # AO targets are per object, so give each object its own copy of its materials
    for i, m in enumerate(ob.data.materials):
        ob.data.materials[i] = m.copy()
        ob.data.materials[i].name = f"{m.name}@{name}"
    me = ob.data
    uv = me.uv_layers.new(name="AO")
    me.uv_layers.active = uv
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=1.15, island_margin=0.006, area_weight=0.0, scale_to_bounds=False
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    me.uv_layers.active = me.uv_layers["AO"]
    img = bpy.data.images.new(f"ao_{name}", size, size, alpha=False)
    img.generated_color = (1, 1, 1, 1)
    nodes = []
    for m in me.materials:
        nt = m.node_tree
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        t.interpolation = "Linear"
        u = nt.nodes.new("ShaderNodeUVMap")
        u.uv_map = "AO"
        nt.links.new(u.outputs[0], t.inputs[0])
        nt.nodes.active = t
        nodes.append((nt, t))
    t0 = time.time()
    for o in bpy.data.objects:
        o.hide_render = o is not ob and o.name != "GROUND"
    S.cycles.samples = 48 if size >= 1024 else 24
    bpy.ops.object.bake(type="AO", use_clear=True, margin=4)
    # soften: AO only darkens ambient light in the game; keep it from going pitch black
    px = list(img.pixels)
    px = [0.18 + 0.82 * v if (i % 4) != 3 else 1 for i, v in enumerate(px)]
    img.pixels = px
    img.filepath_raw = _os.path.join(HERE, "ao", f"ao_{name}.png")
    img.file_format = "PNG"
    img.save()
    me.uv_layers.active = me.uv_layers["UVMap"]
    me.uv_layers["UVMap"].active_render = True
    for nt, t in nodes:
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t.outputs["Color"], sep.inputs[0])
        g = nt.nodes.new("ShaderNodeGroup")
        g.node_tree = grp
        nt.links.new(sep.outputs[0], g.inputs["Occlusion"])
    print(f"  AO {name} {size}px {time.time() - t0:.1f}s", flush=True)


bpy.ops.mesh.primitive_plane_add(size=900, location=(0, 0, 0))
bpy.context.object.name = "GROUND"
import os

os.makedirs(_os.path.join(HERE, "ao"), exist_ok=True)
for n, sz in SIZES.items():
    bake(n, sz)
bpy.ops.wm.save_as_mainfile(filepath=_os.path.join(HERE, "dorigny_baked.blend"))
bpy.data.objects.remove(bpy.data.objects["GROUND"])
for o in bpy.data.objects:
    o.select_set(True)
    o.hide_render = False
bpy.ops.export_scene.gltf(
    filepath=_os.path.join(HERE, "dorigny.glb"),
    export_format="GLB",
    use_selection=True,
    export_image_format="JPEG",
    export_jpeg_quality=82,
    export_apply=True,
    export_yup=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
)
print("exported", os.path.getsize(_os.path.join(HERE, "dorigny.glb")) // 1024, "KB")

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ktx2

ktx2.model(_os.path.join(HERE, "dorigny.glb"))
