# Cycles preview of the Montreux models laid out like the lakefront.  python3.13 render.py [view] [samples]
import math
import sys

import bpy
from mathutils import Vector

view = sys.argv[-2] if len(sys.argv) > 2 else "quay"
spp = int(sys.argv[-1]) if len(sys.argv) > 2 else 32
bpy.ops.wm.open_mainfile(filepath="./montreux.blend")
S = bpy.context.scene
O = bpy.data.objects
for o in O:
    o.hide_render = True


def place(n, x, y, z=0, rz=0):
    o = O[n].copy()
    S.collection.objects.link(o)
    o.hide_render = False
    o.location = (x, y, z)
    o.rotation_euler = (0, 0, math.radians(rz))
    return o


# lakefront row (front = -Y = lake)
place("palace", -260, 60, 2)
place("majestic", 0, 70, 6)
place("market", 120, 10, 1)
place("statue", 120, -18, 1)
place("eden", 260, 40, 2)
place("casino", 400, 30, 1)
place("church", 150, 260, 34)
import random

r = random.Random(3)
vs = ["h_riv1", "h_riv2", "h_villa1", "h_mod1", "h_hotel", "h_riv3", "h_mod2", "h_slab", "h_villa2"]
for i in range(60):
    x = r.uniform(-450, 520)
    y = r.uniform(110, 420)
    if abs(x - 150) < 60 and abs(y - 260) < 50:
        continue
    place(r.choice(vs), x, y, (y - 100) * 0.16, r.uniform(-12, 12))
for i, v in enumerate(["o_1", "o_2", "o_3", "o_4", "o_2", "o_1"]):
    place(v, 200 + i * 11, 300, 40)
for x in range(-340, 480, 20):
    place("p_lamp", x, -40)
    place("p_rail", x + 10, -44)
    if x % 40 == 0:
        place("p_palm", x + 5, -32)
    else:
        place("p_bed", x + 5, -30)
    if x % 60 == 0:
        place("p_tree", x + 12, -22)
        place("p_bench", x + 2, -38, 0, 180)
# ground (promenade + slope) and lake
bpy.ops.mesh.primitive_plane_add(size=1, location=(60, 40, 0))
g = bpy.context.object
g.scale = (2000, 140, 1)
bpy.ops.mesh.primitive_plane_add(size=1, location=(60, 460, 58))
g2 = bpy.context.object
g2.scale = (2000, 730, 1)
g2.rotation_euler = (math.atan(0.16), 0, 0)
gm = bpy.data.materials.new("ground")
gm.use_nodes = True
gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.20, 0.26, 0.12, 1)
g.data.materials.append(gm)
g2.data.materials.append(gm)
bpy.ops.mesh.primitive_plane_add(size=1, location=(60, -40, 0.3))
q = bpy.context.object
q.scale = (2000, 60, 1)
q.data.materials.append(O["palace"].data.materials["pave"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(60, -1200, -0.4))
w = bpy.context.object
w.scale = (6000, 2300, 1)
wm = bpy.data.materials.new("lake")
wm.use_nodes = True
b = wm.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.02, 0.07, 0.09, 1)
b.inputs["Roughness"].default_value = 0.06
w.data.materials.append(wm)
# light: physical sky + sun
world = bpy.data.worlds.new("w")
S.world = world
world.use_nodes = True
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
try:
    sky.sky_type = "NISHITA"
except Exception:
    pass
for k, v in (("sun_elevation", math.radians(28)), ("sun_rotation", math.radians(200))):
    if hasattr(sky, k):
        setattr(sky, k, v)
world.node_tree.links.new(sky.outputs[0], world.node_tree.nodes["Background"].inputs[0])
world.node_tree.nodes["Background"].inputs[1].default_value = 0.12
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(62), 0, math.radians(200)))
sun = bpy.context.object
sun.data.energy = 3.0
sun.data.angle = 0.02
cams = {
    "quay": ((-80, -150, 12), (40, 40, 18)),
    "palace": ((-200, -110, 10), (-260, 60, 18)),
    "market": ((95, -45, 2.2), (120, 10, 5)),
    "church": ((110, 170, 36), (150, 260, 52)),
    "aerial": ((-500, -700, 260), (60, 120, 20)),
}
p, t = cams[view]
bpy.ops.object.camera_add(location=p)
cam = bpy.context.object
S.camera = cam
d = Vector(t) - Vector(p)
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 28 if view != "aerial" else 40
cam.data.clip_end = 20000
S.render.engine = "CYCLES"
S.cycles.samples = spp
S.cycles.device = "CPU"
try:
    S.cycles.use_denoising = True
except Exception:
    pass
S.render.resolution_x, S.render.resolution_y = 1280, 720
S.view_settings.view_transform = "AgX"
S.view_settings.look = (
    "AgX - Punchy"
    if "AgX - Punchy"
    in [e.identifier for e in S.view_settings.bl_rna.properties["look"].enum_items]
    else "None"
)
S.view_settings.exposure = -0.6
S.render.filepath = f"./render_{view}.png"
bpy.ops.render.render(write_still=True)
print("rendered", view)
