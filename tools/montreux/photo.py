# Photoreal Cycles stills of Montreux, Chillon and Blonay.   python3.13 photo.py <shot> [samples] [width]
import math
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

sys.path.insert(0, ".")
from lib import CUBE, ROOF, WALL, M, Part, box, gable, hip, lathe, mat, prism, reset

SHOT = sys.argv[1]
SPP = int(sys.argv[2]) if len(sys.argv) > 2 else 96
WID = int(sys.argv[3]) if len(sys.argv) > 3 else 1600
reset()
S = bpy.context.scene
R = random.Random(4)


# ------------------------------------------------------------------ assets from the game models
def append(blend, names):
    with bpy.data.libraries.load(blend, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in names]
    return {o.name: o for o in dst.objects if o}


SRC = {}
SRC.update(
    append(
        "./montreux.blend",
        [
            "market",
            "eden",
            "majestic",
            "palace",
            "casino",
            "church",
            "p_lamp",
            "p_palm",
            "p_bench",
            "p_bed",
            "p_rail",
            "h_riv1",
            "h_riv2",
            "h_riv3",
            "h_mod1",
            "h_mod2",
            "h_hotel",
            "h_villa1",
            "h_villa2",
            "o_1",
            "o_2",
            "o_3",
            "o_4",
            "h_slab",
        ],
    )
)
SRC.update(
    append(
        "./blonay.blend",
        ["castle", "b_farm1", "b_farm2", "b_farm3", "b_chalet", "b_house1", "b_house2", "b_house3"],
    )
)


def put(name, x, y, z=0, rz=0, s=1):
    src = SRC[name]
    o = bpy.data.objects.new(name + "_i", src.data)
    S.collection.objects.link(o)
    o.location = (x, y, z)
    o.rotation_euler = (0, 0, math.radians(rz))
    o.scale = (s, s, s)
    return o


# ------------------------------------------------------------------ material realism: relief from the textures, varied roughness
def enhance():
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        nt = m.node_tree
        b = nt.nodes.get("Principled BSDF")
        if not b:
            continue
        img = [n for n in nt.nodes if n.type == "TEX_IMAGE"]
        if img and not b.inputs["Normal"].is_linked:
            bu = nt.nodes.new("ShaderNodeBump")
            bu.inputs["Strength"].default_value = 0.35
            bu.inputs["Distance"].default_value = 0.03
            nt.links.new(img[0].outputs["Color"], bu.inputs["Height"])
            nt.links.new(bu.outputs["Normal"], b.inputs["Normal"])
        n = m.name.split("@")[0].split(".")[0]
        if n == "glass":
            b.inputs["Base Color"].default_value = (0.02, 0.03, 0.035, 1)
            b.inputs["Roughness"].default_value = 0.04
            b.inputs["Metallic"].default_value = 0.0
            if "Specular IOR Level" in b.inputs:
                b.inputs["Specular IOR Level"].default_value = 1.0
        if n in ("bronze",):
            b.inputs["Metallic"].default_value = 1
            b.inputs["Roughness"].default_value = 0.32
        if n.startswith("roof") or n.startswith("stone") or n == "pave":
            b.inputs["Roughness"].default_value = 0.92
        if n == "lamp":
            b.inputs["Emission Strength"].default_value = 0.0
            b.inputs["Base Color"].default_value = (0.08, 0.09, 0.08, 1)
            b.inputs["Roughness"].default_value = 0.05


# ------------------------------------------------------------------ sky, sun, camera, colour
def light(elev=32, az=215, strength=4.0):
    w = bpy.data.worlds.new("sky")
    S.world = w
    w.use_nodes = True
    nt = w.node_tree
    sk = nt.nodes.new("ShaderNodeTexSky")
    sk.sky_type = "MULTIPLE_SCATTERING"
    sk.sun_disc = False
    sk.sun_elevation = math.radians(elev)
    sk.sun_rotation = math.radians(az + 90)
    sk.altitude = 400
    sk.air_density = 1.2
    sk.ozone_density = 1.0
    nt.links.new(sk.outputs[0], nt.nodes["Background"].inputs[0])
    nt.nodes["Background"].inputs[1].default_value = 0.22
    e, a = math.radians(elev), math.radians(az)
    d = Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.data.energy = strength
    sun.data.angle = math.radians(0.6)
    sun.data.color = (1, 0.95, 0.88)
    sun.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()


def camera(p, t, lens=35, fstop=None, focus=None):
    bpy.ops.object.camera_add(location=p)
    c = bpy.context.object
    S.camera = c
    c.rotation_euler = (Vector(t) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
    c.data.lens = lens
    c.data.clip_end = 60000
    c.data.sensor_width = 36
    if fstop:
        c.data.dof.use_dof = True
        c.data.dof.aperture_fstop = fstop
        c.data.dof.focus_distance = focus or (Vector(t) - Vector(p)).length


def haze(nt, out_shader, color=(0.62, 0.70, 0.80), dist=16000):
    """Aerial perspective: blend toward the sky colour with distance from the camera."""
    cam = nt.nodes.new("ShaderNodeCameraData")
    mp = nt.nodes.new("ShaderNodeMath")
    mp.operation = "DIVIDE"
    mp.inputs[1].default_value = dist
    ex = nt.nodes.new("ShaderNodeMath")
    ex.operation = "MULTIPLY"
    ex.inputs[1].default_value = -1
    e2 = nt.nodes.new("ShaderNodeMath")
    e2.operation = "EXPONENT"
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1
    nt.links.new(cam.outputs["View Distance"], mp.inputs[0])
    nt.links.new(mp.outputs[0], ex.inputs[0])
    nt.links.new(ex.outputs[0], e2.inputs[0])
    nt.links.new(e2.outputs[0], inv.inputs[1])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (*color, 1)
    em.inputs[1].default_value = 0.9
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(inv.outputs[0], mx.inputs[0])
    nt.links.new(out_shader, mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs[0])


# ------------------------------------------------------------------ terrain, water, mountains
def grid(name, x0, x1, y0, y1, nx, ny, hf, mat):
    bm = bmesh.new()
    V = []
    for j in range(ny + 1):
        row = []
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            y = y0 + (y1 - y0) * j / ny
            row.append(bm.verts.new((x, y, hf(x, y))))
        V.append(row)
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((V[j][i], V[j][i + 1], V[j + 1][i + 1], V[j + 1][i]))
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for l in f.loops:
            l[uvl].uv = (l.vert.co.x / 3, l.vert.co.y / 3)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    S.collection.objects.link(o)
    return o


def nmat(name, kind):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(nz.outputs["Fac"], ramp.inputs[0])
    bu = nt.nodes.new("ShaderNodeBump")
    nt.links.new(nz.outputs["Fac"], bu.inputs["Height"])
    nt.links.new(bu.outputs["Normal"], b.inputs["Normal"])
    if kind == "water":
        nz.inputs["Scale"].default_value = 0.5
        nz.inputs["Detail"].default_value = 10
        bu.inputs["Strength"].default_value = 0.12
        bu.inputs["Distance"].default_value = 0.8
        b.inputs["Base Color"].default_value = (0.008, 0.035, 0.045, 1)
        b.inputs["Roughness"].default_value = 0.025
        b.inputs["IOR"].default_value = 1.33
        if "Specular IOR Level" in b.inputs:
            b.inputs["Specular IOR Level"].default_value = 0.8
        haze(nt, b.outputs[0], dist=30000)
        return m
    if kind == "grass":
        nz.inputs["Scale"].default_value = 0.08
        ramp.color_ramp.elements[0].color = (0.045, 0.09, 0.02, 1)
        ramp.color_ramp.elements[1].color = (0.12, 0.17, 0.04, 1)
        bu.inputs["Strength"].default_value = 0.3
    if kind == "mountain":
        nz.inputs["Scale"].default_value = 0.002
        ramp.color_ramp.elements[0].color = (0.05, 0.075, 0.035, 1)
        ramp.color_ramp.elements[1].color = (0.13, 0.14, 0.09, 1)
        bu.inputs["Strength"].default_value = 0.6
    if kind == "forest":
        nz.inputs["Scale"].default_value = 0.05
        nz.inputs["Detail"].default_value = 12
        ramp.color_ramp.elements[0].color = (0.006, 0.016, 0.005, 1)
        ramp.color_ramp.elements[1].color = (0.028, 0.045, 0.014, 1)
        bu.inputs["Strength"].default_value = 1.0
        bu.inputs["Distance"].default_value = 3
    if kind == "rock":
        nz.inputs["Scale"].default_value = 0.3
        nz.inputs["Detail"].default_value = 10
        ramp.color_ramp.elements[0].color = (0.18, 0.17, 0.15, 1)
        ramp.color_ramp.elements[1].color = (0.42, 0.40, 0.36, 1)
        bu.inputs["Strength"].default_value = 0.9
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.95
    if kind == "mountain":  # rock on steep faces and snow on the summits
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        sz = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geo.outputs["Normal"], sz.inputs[0])
        snow = nt.nodes.new("ShaderNodeMapRange")
        snow.inputs[1].default_value = 1500
        snow.inputs[2].default_value = 1900
        nt.links.new(sep.outputs["Z"], snow.inputs[0])
        flat = nt.nodes.new("ShaderNodeMapRange")
        flat.inputs[1].default_value = 0.55
        flat.inputs[2].default_value = 0.8
        nt.links.new(sz.outputs["Z"], flat.inputs[0])
        rk = nt.nodes.new("ShaderNodeMapRange")
        rk.inputs[1].default_value = 900
        rk.inputs[2].default_value = 1500
        nt.links.new(sep.outputs["Z"], rk.inputs[0])
        m1 = nt.nodes.new("ShaderNodeMix")
        m1.data_type = "RGBA"
        nt.links.new(rk.outputs[0], m1.inputs[0])
        nt.links.new(ramp.outputs["Color"], m1.inputs[6])
        m1.inputs[7].default_value = (0.24, 0.23, 0.21, 1)
        sm_ = nt.nodes.new("ShaderNodeMath")
        sm_.operation = "MULTIPLY"
        nt.links.new(snow.outputs[0], sm_.inputs[0])
        nt.links.new(flat.outputs[0], sm_.inputs[1])
        m2 = nt.nodes.new("ShaderNodeMix")
        m2.data_type = "RGBA"
        nt.links.new(sm_.outputs[0], m2.inputs[0])
        nt.links.new(m1.outputs[2], m2.inputs[6])
        m2.inputs[7].default_value = (0.85, 0.87, 0.9, 1)
        nt.links.new(m2.outputs[2], b.inputs["Base Color"])
        haze(nt, b.outputs[0], color=(0.55, 0.64, 0.76), dist=42000)
    return m


def lake(level=-0.6):
    grid("lake", -40000, 40000, -40000, 4000, 4, 4, lambda x, y: level, nmat("water", "water"))


def mountains(cx, cy, w, d, base, peak, seed=1, res=180):
    """A range of peaks across the lake (Savoy Alps / Dents du Midi), fBm with ridges."""

    def hf(x, y):
        u = (x - cx) / w
        v = (y - cy) / d
        env = max(0, 1 - (v * 1.15) ** 2) * (1 - 0.3 * abs(u))
        n = noise.fractal(
            Vector((x / 4200 + seed, y / 4200, 0)), 0.55, 2.1, 7, noise_basis="PERLIN_ORIGINAL"
        )
        r = 1 - abs(noise.noise(Vector((x / 2600 + seed * 3, y / 2600, 1))))
        return base + max(0, env) * (peak * (0.45 + 0.35 * n + 0.45 * r * r))

    return grid("mtn", cx - w, cx + w, cy - d, cy + d, res, res // 2, hf, nmat("mtn", "mountain"))


# ------------------------------------------------------------------ vegetation: trunks with thousands of leaf cards
LEAF = None


def leaf_obj():
    global LEAF
    if LEAF:
        return LEAF
    me = bpy.data.meshes.new("leaf")
    me.from_pydata(
        [(-0.09, 0, 0), (0.09, 0, 0), (0.06, 0.22, 0.02), (-0.06, 0.22, 0.02)], [], [(0, 1, 2, 3)]
    )
    m = bpy.data.materials.new("leafm")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    oi = nt.nodes.new("ShaderNodeTexNoise")
    oi.inputs["Scale"].default_value = 1.7
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(oi.outputs["Fac"], ramp.inputs[0])
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[0].color = (0.025, 0.07, 0.012, 1)
    ramp.color_ramp.elements[1].color = (0.12, 0.19, 0.03, 1)
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6
    if "Transmission Weight" in b.inputs:
        pass
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = 0.15
    me.materials.append(m)
    LEAF = bpy.data.objects.new("leaf", me)
    S.collection.objects.link(LEAF)
    LEAF.hide_render = True
    LEAF.hide_viewport = True
    return LEAF


def tree(name, h=10, r=3.5, n=5000, kind="broad", seed=0):
    rr = random.Random(seed)
    P_ = Part(name + "_trunk")
    lathe(
        P_,
        0,
        0,
        0,
        [(0.35 * h / 10, 0), (0.25 * h / 10, h * 0.3), (0.18 * h / 10, h * 0.55), (0.04, h * 0.8)],
        8,
        M("bark"),
        CUBE(0.6),
    )
    trunk = P_.finish()
    bm = bmesh.new()
    lobes = [(0, 0, h * 0.68, r)] + [
        (
            rr.uniform(-1, 1) * r * 0.6,
            rr.uniform(-1, 1) * r * 0.6,
            h * rr.uniform(0.5, 0.8),
            r * rr.uniform(0.55, 0.8),
        )
        for _ in range(5)
    ]
    for x, y, z, rad in lobes:
        bmesh.ops.create_icosphere(
            bm,
            subdivisions=2,
            radius=rad,
            matrix=Matrix.Translation((x, y, z))
            @ Matrix.Diagonal((1, 1, 0.8 if kind == "broad" else 1.6, 1)),
        )
    for v in bm.verts:
        v.co += v.normal * 0 + Vector(
            (rr.uniform(-0.3, 0.3), rr.uniform(-0.3, 0.3), rr.uniform(-0.3, 0.3))
        )
    me = bpy.data.meshes.new(name + "_crown")
    bm.to_mesh(me)
    bm.free()
    cm = bpy.data.materials.new("crownm")
    cm.use_nodes = True
    cm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        0.02,
        0.045,
        0.01,
        1,
    )
    me.materials.append(cm)
    # scatter leaf cards over the crown lobes (area-weighted), each tilted along the surface with random spin
    me.calc_loop_triangles()
    tris = [(t, t.area) for t in me.loop_triangles]
    tot = sum(a for _, a in tris)
    lm = bmesh.new()
    acc = []
    c = 0
    for t, a_ in tris:
        c += a_
        acc.append(c)
    import bisect

    for k in range(n):
        t = tris[min(len(tris) - 1, bisect.bisect(acc, rr.random() * tot))][0]
        v = [me.vertices[i].co for i in t.vertices]
        u1, u2 = rr.random(), rr.random()
        if u1 + u2 > 1:
            u1, u2 = 1 - u1, 1 - u2
        p = v[0] + (v[1] - v[0]) * u1 + (v[2] - v[0]) * u2
        nrm = t.normal
        p = p - nrm * rr.uniform(0, 1.2)
        q = (
            nrm.to_track_quat("Z", "Y")
            @ Matrix.Rotation(rr.uniform(0, 6.28), 4, "Z").to_quaternion()
            @ Matrix.Rotation(rr.uniform(-0.9, 0.9), 4, "X").to_quaternion()
        )
        sc = rr.uniform(0.6, 1.3) * 1.05
        quad_ = [(-0.09, 0, 0), (0.09, 0, 0), (0.06, 0.22, 0.02), (-0.06, 0.22, 0.02)]
        vs = [lm.verts.new(p + q @ (Vector(c3) * sc)) for c3 in quad_]
        lm.faces.new(vs)
    fme = bpy.data.meshes.new(name + "_leaves")
    lm.to_mesh(fme)
    lm.free()
    fme.materials.append(leaf_obj().data.materials[0])
    foliage = bpy.data.objects.new(name + "_leaves", fme)
    S.collection.objects.link(foliage)
    bpy.data.meshes.remove(me)
    return [trunk, foliage]


TREES = {}


def plant(kind, x, y, z, s=1, rz=0):
    if kind not in TREES:
        c = bpy.data.collections.new("T_" + kind)
        bpy.context.scene.collection.children.link(c)
        parts = tree(
            "t" + kind,
            **{
                "broad": dict(h=11, r=3.6, n=70000),
                "small": dict(h=7, r=2.4, n=30000),
                "conifer": dict(h=16, r=2.4, n=45000, kind="con"),
            }[kind],
            seed=len(TREES),
        )
        for o in parts:
            S.collection.objects.unlink(o)
            c.objects.link(o)
        c.hide_render = False
        TREES[kind] = c
        bpy.context.view_layer.layer_collection.children[c.name].exclude = True
    e = bpy.data.objects.new("ti", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = TREES[kind]
    S.collection.objects.link(e)
    e.location = (x, y, z)
    e.scale = (s, s, s)
    e.rotation_euler = (0, 0, rz)
    return e


def palm(x, y, z=0, s=1):
    """Canary palm with leaflets on each frond."""
    if "palm" not in TREES:
        c = bpy.data.collections.new("T_palm")
        bpy.context.scene.collection.children.link(c)
        P_ = Part("palm_t")
        lathe(
            P_,
            0,
            0,
            0,
            [(0.5, 0), (0.44, 1), (0.4, 3), (0.42, 5), (0.55, 6.6), (0.3, 7.1)],
            16,
            mat("palmtrunk", tex="bark_palm", rough=0.95),
            CUBE(0.4),
        )
        t = P_.finish()
        bm = bmesh.new()
        rr = random.Random(2)
        for k in range(34):
            a = 2 * math.pi * k / 34 + rr.uniform(-0.1, 0.1)
            L = rr.uniform(3.6, 4.6)
            droop = rr.uniform(0.8, 1.6)
            up = 1.3 if k % 3 else 0.7
            for i in range(40):
                t1 = i / 40
                r0 = 0.4 + L * t1
                z0 = 6.9 + up * math.sin(t1 * 2.2) - droop * t1 * t1
                for sd in (-1, 1):
                    ln = 0.75 * math.sin(math.pi * min(1, t1 * 1.1)) + 0.1
                    p0 = Vector((r0, 0, z0))
                    p1 = Vector((r0 + 0.2, sd * ln, z0 - 0.4 * ln))
                    p2 = Vector((r0 + 0.34, sd * ln * 0.92, z0 - 0.4 * ln))
                    rot = Matrix.Rotation(a, 3, "Z")
                    vs = [bm.verts.new(rot @ p) for p in (p0, p1, p2)]
                    bm.faces.new(vs)
        me = bpy.data.meshes.new("fronds")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(LEAF.data.materials[0] if LEAF else leaf_obj().data.materials[0])
        f = bpy.data.objects.new("fronds", me)
        S.collection.objects.link(f)
        for o in (t, f):
            S.collection.objects.unlink(o)
            c.objects.link(o)
        TREES["palm"] = c
        bpy.context.view_layer.layer_collection.children[c.name].exclude = True
    e = bpy.data.objects.new("pi", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = TREES["palm"]
    S.collection.objects.link(e)
    e.location = (x, y, z)
    e.scale = (s, s, s)
    e.rotation_euler = (0, 0, R.uniform(0, 6.3))
    return e


def grass_patch(x0, x1, y0, y1, hf, count=180000, mat=None):
    o = grid("turf", x0, x1, y0, y1, 40, 40, hf, mat or nmat("turf", "grass"))
    ps = o.modifiers.new("grass", "PARTICLE_SYSTEM").particle_system
    st = ps.settings
    st.type = "HAIR"
    st.count = count
    st.hair_length = 0.22
    st.use_advanced_hair = True
    st.factor_random = 0.4
    st.brownian_factor = 0.02
    st.root_radius = 0.006 if hasattr(st, "root_radius") else 0
    gm = bpy.data.materials.new("blades")
    gm.use_nodes = True
    nt = gm.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    hb = (
        nt.nodes.new("ShaderNodeBsdfHairPrincipled")
        if False
        else nt.nodes.new("ShaderNodeBsdfPrincipled")
    )
    hb.inputs["Base Color"].default_value = (0.06, 0.12, 0.025, 1)
    hb.inputs["Roughness"].default_value = 0.7
    nt.links.new(hb.outputs[0], nt.nodes["Material Output"].inputs[0])
    o.data.materials.append(gm)
    st.material = 2
    return o


# ------------------------------------------------------------------ the quay, used by the market, statue and Stravinski shots
def quay(x0, x1, edge=-40, deep=60):
    grid("quay", x0, x1, edge, edge + deep, 2, 2, lambda x, y: 0.02, M("pave"))
    grid(
        "wall",
        x0,
        x1,
        edge - 0.4,
        edge,
        1,
        1,
        lambda x, y: -0.6 + 0.62 * (y - edge + 0.4) / 0.4,
        M("stone_quay"),
    )
    for x in range(int(x0) + 2, int(x1), 4):
        put("p_rail", x, edge + 0.5)
    for x in range(int(x0) + 6, int(x1), 24):
        put("p_lamp", x, edge + 5)
    for x in range(int(x0) + 14, int(x1), 24):
        put("p_bench", x, edge + 3, 0, 180)
    for x in range(int(x0) + 10, int(x1), 32):
        palm(x, edge + 11, 0, R.uniform(0.9, 1.1))
        put("p_bed", x + 16, edge + 11)
    for x in range(int(x0) + 4, int(x1), 18):
        plant("broad", x + R.uniform(-1, 1), edge + 22, 0, R.uniform(0.85, 1.1), R.uniform(0, 6))


def hillside(y0=120, rise=0.32, x0=-900, x1=900, houses=160, seed=2):
    """The town climbing the slope behind the lakefront, with gardens and woods above."""
    hf = lambda x, y: (
        0 if y < y0 else (y - y0) * rise + 30 * noise.noise(Vector((x / 300, y / 300, seed)))
    )
    grid(
        "slope",
        x0 - 2000,
        x1 + 2000,
        y0 - 20,
        y0 + 3600,
        140,
        140,
        lambda x, y: max(0, hf(x, y)),
        nmat("slope", "grass"),
    )
    rr = random.Random(seed)
    V = ["h_riv1", "h_riv2", "h_riv3", "h_mod2", "h_hotel", "h_villa1", "h_villa2", "h_mod1"]
    for k in range(houses):
        x = rr.uniform(x0, x1)
        y = y0 + 20 + rr.random() ** 1.6 * 900
        put(rr.choice(V), x, y, max(0, hf(x, y)) - 0.5, rr.uniform(-8, 8) + 180 * 0)
    for k in range(houses):
        x = rr.uniform(x0, x1)
        y = y0 + 40 + rr.random() * 1100
        plant(
            "broad" if rr.random() < 0.7 else "conifer",
            x,
            y,
            max(0, hf(x, y)),
            rr.uniform(0.8, 1.3),
        )


# ------------------------------------------------------------------ new models: Auditorium Stravinski and Château de Chillon
def stravinski():
    """2m2c convention centre with the Auditorium Stravinski (1993) rising behind the glazed lakeside foyer (approximate massing)."""
    P_ = Part("stravinski")
    W_, G_ = M("plaster_w"), M("glass")
    box(
        P_, -60, 60, -20, 25, 0, 9, M("fac_casino"), WALL(6, 4.5, 0), top=False
    )  # podium: halls and foyers
    box(P_, -61, 61, -21, 26, 9, 10, W_, CUBE(2), bottom=True)
    box(
        P_, -40, 30, -20, -6, 10, 18, G_, CUBE(3), top=False, sides=(1, 1, 0, 1)
    )  # tall glass foyer towards the lake
    for x in range(-40, 31, 5):
        box(P_, x - 0.2, x + 0.2, -20.3, -19.9, 10, 18, M("zinc"), CUBE(1), top=False)
    box(P_, -41, 31, -21, -5, 18, 18.8, W_, CUBE(2), bottom=True)
    box(
        P_, -36, 26, -6, 30, 10, 27, M("fac_modern2"), WALL(6, 3.4, 10), top=False
    )  # the auditorium volume
    P_.face([(-37, -7, 27), (27, -7, 27), (27, 31, 30), (-37, 31, 30)], M("zinc"), ROOF(4))
    box(P_, -37, 27, -7, -6, 26.5, 27.6, W_, CUBE(2))
    box(P_, 30, 58, -12, 22, 10, 16, M("fac_modern"), WALL(4, 3, 10), top=False)
    box(P_, 29.5, 58.5, -12.5, 22.5, 16, 16.6, W_, CUBE(2), bottom=True)
    box(P_, -70, 70, -40, -20, -0.3, 0.05, M("pave"), CUBE(3))
    return P_.finish()


def chillon():
    """Château de Chillon on its rock: land-side curtain wall with three round towers, the keep, the lake-side residences with turrets."""
    P_ = Part("chillon")
    W_ = M("fac_chillon")
    K = M("chillon_plain")
    RF = M("roof_tile_old")
    # rock island (rough oval)
    ROCK = nmat("rockm", "rock")
    n = 28
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n

        def rim(a, z, s=1):
            return (
                58 * s * math.cos(a) + 3 * math.sin(5 * a),
                30 * s * math.sin(a) + 2 * math.cos(7 * a),
                z,
            )

        P_.face(
            [rim(a0, -8, 1.14), rim(a1, -8, 1.14), rim(a1, 1.5, 1.02), rim(a0, 1.5, 1.02)],
            ROCK,
            CUBE(3),
        )
    # land side (+Y): curtain wall with covered wall-walk and three round towers
    box(P_, -48, 40, 18, 21, 2, 14, K, WALL(10, 8, 2), top=False)
    gable(P_, -48, 40, 17, 22, 14, 2.6, RF, K, WALL(10, 8, 2), ROOF(2), over=0.4, along_x=True)
    for tx in (-30, -6, 18):
        prism(P_, tx, 22, 5.6, 1, 23, 16, K, WALL(8, 8, 2), top=False)
        lathe(P_, tx, 22, 23, [(6, 0), (4.2, 3), (0.2, 10.5), (0, 11)], 16, RF, ROOF(2))
    # the keep (donjon), square and tall, in the middle
    box(P_, -5, 8, 1, 14, 1, 40, K, WALL(10, 8, 2), top=False)
    hip(P_, -5, 8, 1, 14, 40, 8, RF, ROOF(3), over=0.6)
    # lake side (-Y): a row of residential halls of different heights, with corner turrets on corbels
    xs = [
        (-52, -34, 18, -24, -9, "x"),
        (-34, -16, 21, -26, -8, "h"),
        (-16, 6, 14, -23, -10, "x"),
        (6, 24, 19, -25, -9, "h"),
        (24, 46, 12, -22, -10, "x"),
    ]
    for a, b, h, y0, y1, kind in xs:
        box(P_, a, b, y0, y1, 1, h, W_, WALL(9, 7.5, 2), top=False)
        if kind == "x":
            gable(
                P_, a, b, y0, y1, h, 7.5, RF, W_, WALL(9, 7.5, 2), ROOF(3), over=0.7, along_x=True
            )
        else:
            hip(P_, a, b, y0, y1, h, 9, RF, ROOF(3), over=0.7)
    for tx, ty, h in ((-52, -24, 19), (-32, -24, 22), (8, -24, 21), (46, -24, 17), (46, -10, 17)):
        prism(P_, tx, ty, 1.9, h - 7, h + 2, 10, W_, WALL(6, 6, 0), top=False)
        lathe(P_, tx, ty, h - 7, [(0.4, -1.8), (1.9, 0)], 10, W_, CUBE(1))
        lathe(P_, tx, ty, h + 2, [(2.3, 0), (0.1, 6), (0, 6.3)], 10, RF, ROOF(1.5))
    # end blocks closing the courtyards (north-west towards Montreux, south-east)
    box(P_, -56, -46, -10, 18, 2, 15, W_, WALL(9, 7.5, 2), top=False)
    gable(P_, -56, -46, -10, 18, 15, 5, RF, W_, WALL(9, 7.5, 2), ROOF(3), over=0.6, along_x=False)
    box(P_, 38, 50, -10, 18, 2, 13, K, WALL(10, 8, 2), top=False)
    gable(P_, 38, 50, -10, 18, 13, 5, RF, K, WALL(10, 8, 2), ROOF(3), over=0.6, along_x=False)
    box(P_, 12, 30, -10, 2, 2, 12, W_, WALL(9, 7.5, 2), top=False)
    gable(P_, 12, 30, -10, 2, 12, 4, RF, W_, WALL(9, 7.5, 2), ROOF(3), over=0.5, along_x=True)
    # the covered wooden bridge to the shore
    box(P_, -40, -36, 21, 46, 3, 3.6, M("wood"), CUBE(1), bottom=True)
    gable(
        P_,
        -40.4,
        -35.6,
        21,
        46,
        6.2,
        1.6,
        RF,
        M("wood"),
        CUBE(1),
        ROOF(1.5),
        over=0.3,
        along_x=False,
    )
    for y in range(22, 47, 4):
        for x in (-40, -36):
            box(P_, x - 0.15, x + 0.15, y - 0.15, y + 0.15, -2, 6.2, M("wood"), CUBE(1))
    return P_.finish()


# ------------------------------------------------------------------ a generic standing bronze figure (sculpted with metaballs; not a portrait)
def figure(x, y, z, rz):
    """Generic standing figure: overlapping spheres along the limbs, fused by a voxel remesh and smoothed like a cast."""
    bm = bmesh.new()

    def seg(p0, p1, r0, r1, n=None):
        p0, p1 = Vector(p0), Vector(p1)
        n = n or max(2, int((p1 - p0).length / 0.035))
        for i in range(n + 1):
            t = i / n
            bmesh.ops.create_icosphere(
                bm,
                subdivisions=2,
                radius=r0 + (r1 - r0) * t,
                matrix=Matrix.Translation(p0.lerp(p1, t)),
            )

    for sx in (-1, 1):
        seg((sx * 0.11, 0.02, 0.04), (sx * 0.11, 0, 0.48), 0.075, 0.062)  # shins
        seg((sx * 0.11, 0, 0.48), (sx * 0.12, 0, 0.92), 0.07, 0.095)  # thighs
        seg((sx * 0.11, -0.06, 0.03), (sx * 0.11, 0.1, 0.03), 0.045, 0.045)  # feet
        seg((sx * 0.21, 0, 1.43), (sx * 0.27, 0.02, 1.14), 0.058, 0.048)  # upper arms
        seg((sx * 0.27, 0.02, 1.14), (sx * 0.29, -0.06, 0.9), 0.046, 0.038)  # forearms
        seg((sx * 0.29, -0.06, 0.9), (sx * 0.29, -0.08, 0.82), 0.04, 0.03)  # hands
    seg((0, 0, 0.9), (0, 0, 1.05), 0.17, 0.15)
    seg((0, 0, 1.05), (0, 0, 1.3), 0.15, 0.17)
    seg((-0.14, 0, 1.36), (0.14, 0, 1.36), 0.1, 0.1)
    seg((0, 0, 1.3), (0, 0, 1.44), 0.17, 0.12)
    seg((0, 0, 1.44), (0, 0, 1.53), 0.06, 0.055)
    seg((0, -0.01, 1.6), (0, -0.01, 1.68), 0.095, 0.085)
    me = bpy.data.meshes.new("fig")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("figure", me)
    S.collection.objects.link(o)
    rm = o.modifiers.new("fuse", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = 0.012
    sm_ = o.modifiers.new("cast", "SMOOTH")
    sm_.iterations = 12
    sm_.factor = 0.8
    for p in me.polygons:
        p.use_smooth = True
    o.location = (x, y, z)
    o.scale = (1.7, 1.7, 1.7)
    o.rotation_euler = (0, 0, math.radians(rz))
    me.materials.append(M("bronze"))
    return o


def statue_new(x, y, rz=0):
    P_ = Part("plinth")
    G_ = mat("granite", color=(0.16, 0.16, 0.17), rough=0.35)
    box(P_, -2.2, 2.2, -2.2, 2.2, 0, 0.5, G_, CUBE(1.5))
    box(P_, -1.4, 1.4, -1.4, 1.4, 0.5, 2.6, G_, CUBE(1.5))
    box(P_, -1.6, 1.6, -1.6, 1.6, 2.6, 2.8, G_, CUBE(1.5))
    o = P_.finish()
    o.location = (x, y, 0)
    figure(x, y, 2.8, rz)


# ------------------------------------------------------------------ shots
if SHOT == "market":
    put("market", 0, 0)
    statue_new(0, -21)
    quay(-160, 160, edge=-42, deep=30)
    put("eden", 95, 75, 0, -4)
    put("majestic", -95, 85, 0, 3)
    put("h_riv2", 30, 80)
    put("h_riv1", -30, 78, 0, 2)
    hillside(y0=140, houses=180)
    lake()
    mountains(4000, -14000, 16000, 6000, -100, 2300, seed=3)
    light(elev=26, az=235)
    camera((-45, -39.6, 1.7), (-2, -8, 7), lens=28)
elif SHOT == "statue":
    statue_new(0, 0)
    quay(-60, 60, edge=-14, deep=40)
    put("market", 0, 22)
    lake()
    mountains(14000, -16000, 14000, 5500, -100, 2600, seed=5)
    light(elev=24, az=250)
    camera((-10, 5, 2.4), (0, -4, 4.4), lens=42, fstop=5.6, focus=11)
elif SHOT == "stravinski":
    o = stravinski()
    quay(-140, 140, edge=-48, deep=10)
    hillside(y0=60, houses=150, seed=7)
    lake()
    put("h_riv1", -100, 40)
    put("h_mod1", 110, 45, 0, 4)
    mountains(2000, -14000, 16000, 6000, -100, 2200, seed=8)
    light(elev=30, az=210)
    camera((-75, -62, 2.2), (0, 0, 14), lens=28)
elif SHOT == "chillon":
    o = chillon()
    lake()
    # the steep wooded slope behind the castle and the road along the shore
    hf = lambda x, y: (
        -1 if y < 44 else min(900, (y - 44) * 0.9 + 40 * noise.noise(Vector((x / 200, y / 200, 3))))
    )
    grid("shore", -3000, 3000, 40, 2600, 160, 120, hf, nmat("shore", "forest"))
    rr = random.Random(9)
    for k in range(4200):
        x = rr.uniform(-1000, 1000)
        y = 60 + rr.random() ** 0.8 * 900
        plant(
            "broad" if rr.random() < 0.55 else "conifer",
            x,
            y,
            hf(x, y) - 0.5,
            rr.uniform(1.1, 1.7),
            rr.uniform(0, 6),
        )
    for x in range(-200, 200, 14):
        plant("broad", x, 52 + rr.uniform(-2, 2), hf(x, 52), rr.uniform(0.8, 1.1))
    mountains(
        9000, 9000, 9000, 6000, -100, 2700, seed=11
    )  # Dents du Midi side, up the Rhône valley
    mountains(-2000, -15000, 16000, 6000, -100, 2200, seed=12)
    light(elev=30, az=225)
    camera((-210, -120, 4), (-4, 0, 15), lens=55)
elif SHOT == "blonay":
    put("castle", 0, 0, 0)
    hfb = lambda x, y: (
        (y * 0.085 if y < 0 else y * 0.05) + 6 * noise.noise(Vector((x / 120, y / 120, 1))) - 2
    )
    grid(
        "meadow",
        -2500,
        2500,
        -3800,
        900,
        160,
        140,
        lambda x, y: hfb(x, y) if y > -3300 else hfb(x, -3300) - (-3300 - y) * 0.2,
        nmat("meadow", "grass"),
    )
    rr = random.Random(5)
    for k in range(34):
        x = rr.uniform(-400, 400)
        y = rr.uniform(-500, -60)
        if abs(x) < 70 and y > -110:
            continue
        put(
            rr.choice(
                ["b_farm1", "b_farm2", "b_farm3", "b_chalet", "b_house1", "b_house2", "b_house3"]
            ),
            x,
            y,
            hfb(x, y) - 0.5,
            rr.uniform(-10, 10),
        )
    for k in range(420):
        x = rr.uniform(-900, 900)
        y = rr.uniform(-1400, 500)
        if abs(x) < 45 and abs(y) < 40:
            continue
        plant(
            "small" if rr.random() < 0.6 else "broad",
            x,
            y,
            hfb(x, y),
            rr.uniform(0.8, 1.2),
            rr.uniform(0, 6),
        )
    for t in range(40, 230, 12):
        for s_ in (-1, 1):
            plant("broad", s_ * 8, t, hfb(s_ * 8, t), 0.9)
    lake(level=-275)
    mountains(3000, -16000, 18000, 6500, -370, 2600, seed=21)
    light(elev=30, az=240)
    camera((52, 150, 30), (0, 0, 10), lens=34)

enhance()
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = SPP
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = 0.02
S.cycles.max_bounces = 6
S.cycles.diffuse_bounces = 3
S.cycles.glossy_bounces = 3
S.cycles.transparent_max_bounces = 4
try:
    S.cycles.use_denoising = True
except Exception:
    pass
S.render.resolution_x, S.render.resolution_y = WID, int(WID * 9 / 16)
S.view_settings.view_transform = "AgX"
try:
    S.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass
S.view_settings.exposure = -0.45
S.render.filepath = f"./photo_{SHOT}.png"
bpy.ops.render.render(write_still=True)
print("done", SHOT)
