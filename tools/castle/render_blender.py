"""Castle tool, renders, part 2 (in Blender): pictures of the castle in its setting, from render/scene.json.

    blender -b -P tools/castle/render_blender.py -- build/castles/<slug> [--samples 48] [--size 1600x1000] [--only view1,street]
    (castle.py --render runs it; Blender 4.2 or later. Python with the bpy module works too: python render_blender.py -- ...)
Cycles, a physical sky and sun, the terrain and aerial photos, the town's buildings, trees, the lake and the castle's
game model. Writes render/<slug>_<view>.jpg.
"""

import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
BD = os.path.abspath(argv[0])
opt = dict(zip(argv[1::2], argv[2::2]))
SAMPLES = int(opt.get("--samples", 48))
RW, RH = map(int, opt.get("--size", "1600x1000").split("x"))
ONLY = set(opt["--only"].split(",")) if "--only" in opt else None
RD = os.path.join(BD, "render")
SC = json.load(open(os.path.join(RD, "scene.json")))
rng = np.random.default_rng(5)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mesh_obj(name, V, F, uv=None, mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], [tuple(f) for f in F])
    me.update()
    if uv is not None:
        lay = me.uv_layers.new(name="UVMap")
        li = np.zeros(len(me.loops), np.int32)
        me.loops.foreach_get("vertex_index", li)
        lay.data.foreach_set("uv", np.asarray(uv, np.float32)[li].ravel())
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    if mat:
        me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = False
    return ob


def principled(name, colour=(0.5, 0.5, 0.5), rough=0.8, image=None, spec=0.3):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (*colour, 1)
    bs.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bs.inputs:
        bs.inputs["Specular IOR Level"].default_value = spec
    if image:
        tx = nt.nodes.new("ShaderNodeTexImage")
        tx.image = bpy.data.images.load(image)
        tx.extension = "EXTEND"
        nt.links.new(tx.outputs["Color"], bs.inputs["Base Color"])
    return m


def grid(name, Z, x0, y1, step, photo, skip=None, uvbox=None):
    """A height grid (row 0 at the north, y1) as quads, with the photo on it."""
    H, W = Z.shape
    xs = x0 + np.arange(W) * step
    ys = y1 - np.arange(H) * step
    XX, YY = np.meshgrid(xs, ys)
    V = np.c_[XX.ravel(), YY.ravel(), Z.ravel()]
    r, c = np.mgrid[0 : H - 1, 0 : W - 1]
    r, c = r.ravel(), c.ravel()
    q = np.c_[r * W + c, (r + 1) * W + c, (r + 1) * W + c + 1, r * W + c + 1]
    if skip is not None:
        q = q[~skip[r, c]]
    assert uvbox is not None, "a grid needs uvbox, the extent of its photo"
    bx0, by0, bx1, by1 = uvbox
    uv = np.c_[(V[:, 0] - bx0) / (bx1 - bx0), (V[:, 1] - by0) / (by1 - by0)]
    return mesh_obj(name, V, q, uv, principled(name, rough=0.92, image=photo, spec=0.15))


# ---------- terrain: 2 km at 4 m, and the box at 1 m on top of it
R = SC["radius"]
FS = SC["far"]["step"]
far = np.load(os.path.join(RD, "far_dem.npy"))
nx0, ny0, nx1, ny1 = SC["near"]["box"]
H, W = far.shape
xs = -R + (np.arange(W) + 0.5) * FS
ys = R - (np.arange(H) + 0.5) * FS
cx = (xs[:-1] + xs[1:]) / 2
cy = (ys[:-1] + ys[1:]) / 2
inner = (
    (cy[:, None] > ny0 + 2)
    & (cy[:, None] < ny1 - 2)
    & (cx[None, :] > nx0 + 2)
    & (cx[None, :] < nx1 - 2)
)
lakeq = np.zeros_like(inner)
if SC["lake"]:
    lakeq = (
        (far[:-1, :-1] < 0.5) & (far[1:, 1:] < 0.5) & (far[:-1, 1:] < 0.5) & (far[1:, :-1] < 0.5)
    )
grid(
    "terrain_far",
    far,
    xs[0],
    ys[0],
    FS,
    os.path.join(RD, "far_photo.jpg"),
    skip=inner | lakeq,
    uvbox=(-R, -R, R, R),
)
if SC.get("horizon"):
    R2 = SC["horizon"]
    hz = np.load(os.path.join(RD, "horizon_dem.npy"))
    HS = 16.0
    H2, W2 = hz.shape
    xs2 = -R2 + (np.arange(W2) + 0.5) * HS
    ys2 = R2 - (np.arange(H2) + 0.5) * HS
    cx2 = (xs2[:-1] + xs2[1:]) / 2
    cy2 = (ys2[:-1] + ys2[1:]) / 2
    in2 = (np.abs(cy2[:, None]) < R - 6) & (np.abs(cx2[None, :]) < R - 6)
    lk2 = (
        (hz[:-1, :-1] < 0.5) & (hz[1:, 1:] < 0.5) & (hz[:-1, 1:] < 0.5) & (hz[1:, :-1] < 0.5)
        if SC["lake"]
        else np.zeros_like(in2)
    )
    grid(
        "terrain_horizon",
        hz - 0.3,
        xs2[0],
        ys2[0],
        HS,
        os.path.join(RD, "horizon_photo.jpg"),
        skip=in2 | lk2,
        uvbox=(-R2, -R2, R2, R2),
    )
near = np.load(os.path.join(RD, "near_dtm.npy"))
ns = SC["near"]["step"]
grid(
    "terrain_near",
    near,
    nx0 + ns / 2,
    ny1 - ns / 2,
    ns,
    os.path.join(RD, "near_photo.jpg"),
    uvbox=(nx0, ny0, nx1, ny1),
)

if SC["lake"]:
    wm = bpy.data.materials.new("lake")
    wm.use_nodes = True
    nt = wm.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.02, 0.06, 0.07, 1)
    bs.inputs["Roughness"].default_value = 0.04
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.2
    nz.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1, 3, 1)
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.12
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], bs.inputs["Normal"])
    mesh_obj(
        "lake",
        [(-6000, -6000, 0.25), (6000, -6000, 0.25), (6000, 6000, 0.25), (-6000, 6000, 0.25)],
        [(0, 1, 2, 3)],
        mat=wm,
    )

# ---------- the town: swissBUILDINGS3D, plaster walls in a few warm whites, roofs from the photos
bz = np.load(os.path.join(RD, "buildings.npz"))
V = bz["v"]
F = bz["f"]
K = bz["k"]
walls_m = bpy.data.materials.new("town_walls")
walls_m.use_nodes = True
nt = walls_m.node_tree
bs = nt.nodes["Principled BSDF"]
oi = nt.nodes.new("ShaderNodeObjectInfo")
ramp = nt.nodes.new("ShaderNodeValToRGB")
for i, c in enumerate(((0.78, 0.74, 0.66), (0.86, 0.82, 0.74), (0.74, 0.68, 0.58))):
    if i < 2:
        ramp.color_ramp.elements[i].color = (*c, 1)
    else:
        e = ramp.color_ramp.elements.new(0.5)
        e.color = (*c, 1)
nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
bs.inputs["Roughness"].default_value = 0.9


def roofs_mat(name, photo, box_):
    m = principled(name, rough=0.75, image=photo, spec=0.25)
    nt = m.node_tree
    tx = [n for n in nt.nodes if n.type == "TEX_IMAGE"][0]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MULTIPLY_ADD"
    my = nt.nodes.new("ShaderNodeMath")
    my.operation = "MULTIPLY_ADD"
    x0, y0, x1, y1 = box_
    mx.inputs[1].default_value = 1 / (x1 - x0)
    mx.inputs[2].default_value = -x0 / (x1 - x0)
    my.inputs[1].default_value = 1 / (y1 - y0)
    my.inputs[2].default_value = -y0 / (y1 - y0)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["X"], mx.inputs[0])
    nt.links.new(sep.outputs["Y"], my.inputs[0])
    nt.links.new(mx.outputs[0], comb.inputs["X"])
    nt.links.new(my.outputs[0], comb.inputs["Y"])
    nt.links.new(comb.outputs[0], tx.inputs["Vector"])
    return m  # the photo straight down onto the roof, by position


roof_far = roofs_mat("town_roofs_far", os.path.join(RD, "far_photo.jpg"), (-R, -R, R, R))
roof_near = roofs_mat("town_roofs_near", os.path.join(RD, "near_photo.jpg"), (nx0, ny0, nx1, ny1))
# one object per few hundred faces' building group keeps memory low but gives each its own wall tone
cur, objs = [], 0


def flush(items):
    global objs
    if not items:
        return
    Vs, Fs, Ms = [], [], []
    for (o, n), k in items:
        b = len(Vs)
        Vs += V[o : o + n].tolist()
        Fs.append(list(range(b, b + n)))
        p = V[o]
        Ms.append(1 if k == 1 else (2 if nx0 < p[0] < nx1 and ny0 < p[1] < ny1 else 0))
    ob = mesh_obj(f"town_{objs}", Vs, Fs)
    objs += 1
    for m in (roof_far, walls_m, roof_near):
        ob.data.materials.append(m)
    ob.data.polygons.foreach_set("material_index", Ms)


step = 0
for i in range(len(F)):
    cur.append((tuple(F[i]), int(K[i])))
    if len(cur) > 400 and K[i] == 1 and (i + 1 == len(F) or K[i + 1] == 0):
        flush(cur)
        cur = []
flush(cur)

# ---------- trees: crowns of several blobs, in a few greens
leaf = bpy.data.materials.new("leaves")
leaf.use_nodes = True
nt = leaf.node_tree
bs = nt.nodes["Principled BSDF"]
oi = nt.nodes.new("ShaderNodeObjectInfo")
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.018, 0.04, 0.012, 1)
ramp.color_ramp.elements[1].color = (0.06, 0.09, 0.025, 1)
nz = nt.nodes.new("ShaderNodeTexNoise")
nz.inputs["Scale"].default_value = 9
nz.inputs["Detail"].default_value = 8
bp = nt.nodes.new("ShaderNodeBump")
bp.inputs["Strength"].default_value = 0.9
nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
nt.links.new(bp.outputs["Normal"], bs.inputs["Normal"])
bs.inputs["Roughness"].default_value = 0.85
if "Subsurface Weight" in bs.inputs:
    bs.inputs["Subsurface Weight"].default_value = 0.05
bark = principled("bark", (0.07, 0.05, 0.04), 0.9)
bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
for v in bm.verts:
    v.co *= 1 + rng.uniform(-0.22, 0.22)
blob = bpy.data.meshes.new("blob")
bm.to_mesh(blob)
bm.free()
blob.materials.append(leaf)
for p in blob.polygons:
    p.use_smooth = True
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.18, radius2=0.12, depth=1.0)
trunk = bpy.data.meshes.new("trunk")
bm.to_mesh(trunk)
bm.free()
trunk.materials.append(bark)
tcol = bpy.data.collections.new("trees")
scene.collection.children.link(tcol)
for x, y, zb, h, cr in SC["trees"]:
    t = bpy.data.objects.new("trunk", trunk)
    t.location = (x, y, zb + h * 0.25)
    t.scale = (1, 1, h * 0.5)
    tcol.objects.link(t)
    crown_h = max(h * 0.62, cr * 1.2)
    cz = zb + h - crown_h / 2
    for j in range(11):  # lumpy crowns: several smaller blobs inside the crown
        o = bpy.data.objects.new("crown", blob)
        u = rng.normal(0, 1, 3)
        u /= np.linalg.norm(u) + 1e-9
        u *= rng.uniform(0.25, 0.8)
        s = rng.uniform(0.36, 0.55)
        o.location = (x + u[0] * cr, y + u[1] * cr, cz + u[2] * crown_h / 2)
        o.scale = (cr * s, cr * s, crown_h / 2 * s * 1.1)
        o.rotation_euler = tuple(rng.uniform(0, 6.3, 3))
        tcol.objects.link(o)

# ---------- the castle: its game model, placed by the matrix from render_prep.py
for glb, mtx in [(SC["castle_glb"], SC["castle_matrix"])] + [
    (e["glb"], e["matrix"]) for e in SC.get("extras", [])
]:  # and its neighbours
    if not os.path.exists(glb):
        continue
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb)
    M = Matrix(mtx)
    for o in set(bpy.data.objects) - before:
        if o.parent is None:
            o.matrix_world = M @ o.matrix_world
for m in bpy.data.materials:  # the game's flat tones: a little more life in the render
    if m.name.startswith(("castle_window", "chillon_window")) and m.use_nodes:
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Roughness"].default_value = 0.08
            b.inputs["Metallic"].default_value = 0.0

# ---------- sky and sun
world = bpy.data.worlds.new("sky")
scene.world = world
world.use_nodes = True
nt = world.node_tree
sky = nt.nodes.new("ShaderNodeTexSky")
for t in ("NISHITA", "MULTIPLE_SCATTERING", "SINGLE_SCATTERING", "HOSEK_WILKIE"):
    try:
        sky.sky_type = t
        break
    except TypeError:
        continue
SUN_EL, SUN_AZ = math.radians(34), math.radians(215)  # afternoon sun from the south-west
for k, v in (
    ("sun_elevation", SUN_EL),
    ("sun_rotation", math.pi / 2 - SUN_AZ + math.pi),
    ("altitude", 600.0),
    ("air_density", 1.0),
    ("dust_density", 1.6),
):
    if hasattr(sky, k):
        setattr(sky, k, v)
bg = nt.nodes["Background"]
bg.inputs["Strength"].default_value = 0.35
nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 3.2
sun.angle = math.radians(0.6)
sun.color = (1.0, 0.96, 0.9)
so = bpy.data.objects.new("sun", sun)
scene.collection.objects.link(so)
d = Vector(
    (math.sin(SUN_AZ) * math.cos(SUN_EL), math.cos(SUN_AZ) * math.cos(SUN_EL), math.sin(SUN_EL))
)
so.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()

# ---------- haze: every material fades towards a pale sky blue with distance (cheap aerial perspective)
HAZE = (0.62, 0.72, 0.86)
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    nt = m.node_tree
    outn = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if not outn or not outn.inputs["Surface"].links:
        continue
    src = outn.inputs["Surface"].links[0].from_socket
    cd = nt.nodes.new("ShaderNodeCameraData")
    f = nt.nodes.new("ShaderNodeMath")
    f.operation = "MULTIPLY"
    f.inputs[1].default_value = -1 / 4500
    ex = nt.nodes.new("ShaderNodeMath")
    ex.operation = "EXPONENT"
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*HAZE, 1)
    em.inputs["Strength"].default_value = 0.55
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cd.outputs["View Distance"], f.inputs[0])
    nt.links.new(f.outputs[0], ex.inputs[0])
    nt.links.new(ex.outputs[0], inv.inputs[1])
    nt.links.new(inv.outputs[0], mix.inputs["Fac"])
    nt.links.new(src, mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], outn.inputs["Surface"])

# ---------- render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "CPU"
cy.samples = SAMPLES
cy.use_adaptive_sampling = True
cy.use_denoising = True
try:
    cy.denoiser = "OPENIMAGEDENOISE"
except Exception:
    pass
cy.max_bounces = 4
cy.diffuse_bounces = 2
cy.glossy_bounces = 2
cy.transparent_max_bounces = 4
scene.render.resolution_x, scene.render.resolution_y = RW, RH
scene.render.resolution_percentage = 100
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    scene.view_settings.view_transform = "Filmic"
scene.view_settings.exposure = float(opt.get("--exposure", -1.6))
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 90
scene.render.film_transparent = False

cam_d = bpy.data.cameras.new("cam")
cam_d.clip_start = 0.3
cam_d.clip_end = 6000
cam = bpy.data.objects.new("cam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam
out = []
for c in SC["cams"]:
    if ONLY and c["name"] not in ONLY:
        continue
    cam.location = c["loc"]
    cam_d.lens = c["lens"] * (RW / RH) / 1.6
    cam.rotation_euler = (
        (Vector(c["target"]) - Vector(c["loc"])).to_track_quat("-Z", "Y").to_euler()
    )
    p = os.path.join(RD, f"{SC['slug']}_{c['name']}.jpg")
    scene.render.filepath = p
    bpy.ops.render.render(write_still=True)
    out.append(p)
    print("rendered", p, flush=True)
print("renders:", len(out))
