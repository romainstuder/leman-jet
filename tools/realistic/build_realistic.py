# Blender stage of make_realistic.py: one GLB with every building of the square.
#   blender -b --python tools/realistic/build_realistic.py -- data/real_<area>.json data/real_<area>.glb
# Local axes: x east, y north, z = height above the lake (game y). The game puts the model at the square's origin.
# Walls carry facade textures (with relief and shine maps when they exist); every roof is mapped onto the aerial photo:
# its material is called roof@<i>_<j> after the photo tile, and the game gives it that tile's texture when it loads.
import hashlib
import json
import math
import os
import sys

import bmesh
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(os.path.dirname(HERE), "montreux", "tex") + os.sep
args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[-2:]
SPEC, OUT = args[0], args[1]
S = json.load(open(SPEC))
OX, OZ = S["origin"]
T = S["ortho"]["size"]
bpy.ops.wm.read_factory_settings(use_empty=True)

MATS = {}


def mat(name, tex=None, color=(0.8, 0.8, 0.8), rough=0.85):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Base Color"].default_value = (*color, 1)
    if tex and os.path.exists(TEX + tex + ".png"):
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(TEX + tex + ".png", check_existing=True)
        nt.links.new(uv.outputs[0], t.inputs[0])
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if os.path.exists(TEX + tex + "_n.png"):
            i = bpy.data.images.load(TEX + tex + "_n.png", check_existing=True)
            i.colorspace_settings.name = "Non-Color"
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = i
            nt.links.new(uv.outputs[0], tn.inputs[0])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        if os.path.exists(TEX + tex + "_r.png"):
            i = bpy.data.images.load(TEX + tex + "_r.png", check_existing=True)
            i.colorspace_settings.name = "Non-Color"
            tr = nt.nodes.new("ShaderNodeTexImage")
            tr.image = i
            nt.links.new(uv.outputs[0], tr.inputs[0])
            sp = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(tr.outputs["Color"], sp.inputs[0])
            nt.links.new(sp.outputs["Green"], b.inputs["Roughness"])
            nt.links.new(sp.outputs["Blue"], b.inputs["Metallic"])
    MATS[name] = m
    return m


# facade families: (texture, bay width m, storey height m)
HOUSE = [
    ("fac_villa", 4, 3.1),
    ("fac_riviera", 4, 3.2),
    ("fac_riviera2", 4, 3.2),
    ("fac_vigneron", 4, 3.0),
    ("dor_chateau", 4, 3.4),
]
FLATS = [
    ("fac_modern", 4, 3.0),
    ("fac_modern2", 4, 3.0),
    ("dor_unil2", 4.2, 3.4),
    ("dor_vortex_out", 3.6, 3.0),
]
WORK = [
    ("dor_epfl2", 4.2, 3.6),
    ("dor_unil3", 4.2, 3.6),
    ("dor_amphimax", 5, 4.4),
    ("fac_casino", 4, 3.6),
]
TOWER = [("dor_stcc", 6, 4.2), ("dor_amphimax", 5, 4.2), ("dor_epfl2", 4.2, 3.6)]


def family(b, area):
    h = int(hashlib.md5(str(b["p"][:4]).encode()).hexdigest(), 16)
    fam = (
        TOWER
        if b["top"] > 32
        else WORK
        if area > 1500 or (b["flat"] and area > 700)
        else FLATS
        if b["top"] > 13 or area > 450
        else HOUSE
    )
    return fam[h % len(fam)]


bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
col = bm.loops.layers.color.new("Col")
mlist = []
CUR = [(1, 1, 1, 1)]


def mi(m):
    if m not in mlist:
        mlist.append(m)
    return mlist.index(m)


def face(pts, m, uvs):
    try:
        f = bm.faces.new([bm.verts.new(p) for p in pts])
    except ValueError:
        return
    f.material_index = mi(m)
    for l, uv in zip(f.loops, uvs):
        l[uvl].uv = uv
        l[col] = CUR[0]


def roof_mat(gx, gz):
    return mat(
        f"roof@{math.floor(gx / T)}_{math.floor(gz / T)}", color=(0.55, 0.45, 0.40), rough=0.9
    )


# tinted roofs: a neutral texture times the roof's own colour from the photo (vertex colour), where the photo would misfit
TILES = None
GRAVEL = None


def tinted(kind):
    global TILES, GRAVEL
    m = mat("real_" + kind, "real_" + kind, rough=0.8)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
    if not any(n.type == "VERTEX_COLOR" for n in nt.nodes):
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = "Col"
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.blend_type = "MULTIPLY"
        mx.inputs["Factor"].default_value = 1
        nt.links.new(t.outputs["Color"], mx.inputs["A"])
        nt.links.new(vc.outputs["Color"], mx.inputs["B"])
        nt.links.new(mx.outputs["Result"], b.inputs["Base Color"])
    return m


def roof_uv(gx, gz, i, j):
    return ((gx - i * T) / T, 1 - (gz - j * T) / T)


for b in S["buildings"]:
    g = list(zip(b["p"][0::2], b["p"][1::2]))
    pts = [(x - OX, -(z - OZ)) for x, z in g]  # Blender local, y north
    a2 = sum(
        pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        for i in range(len(pts))
    )
    if a2 < 0:
        pts, g = pts[::-1], g[::-1]
    area = abs(a2) / 2
    if area < 6:
        continue
    tex, bay, st = family(b, area)
    W = mat(tex, tex)
    CUR[0] = (1, 1, 1, 1)
    base = b["base"]
    z0 = base - 3
    zw = base + b["wall"]
    zt = base + b["top"]
    gcx, gcz = sum(x for x, _ in g) / len(g), sum(z for _, z in g) / len(g)
    ti, tj = math.floor(gcx / T), math.floor(gcz / T)
    photo_ok = (
        b["flat"] and b["top"] <= 15 or not b.get("rc")
    )  # tall buildings lean in the photo; pitched roofs read better tinted
    RM = roof_mat(gcx, gcz) if photo_ok else tinted("gravel" if b["flat"] else "tiles")
    tint = (
        (1, 1, 1, 1) if photo_ok else tuple([min(1.0, (c / 150) ** 2.2) for c in b["rc"]] + [1])
    )  # photo colour over the texture's own grey, in linear
    ruv = (
        (lambda lx, ly: roof_uv(lx + OX, -ly + OZ, ti, tj))
        if photo_ok
        else (lambda lx, ly: (lx / 6, ly / 6))
    )
    acc = 0
    for i in range(len(pts)):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % len(pts)]
        L = math.hypot(bx - ax, by - ay)
        if L < 0.05:
            continue
        u0, u1 = acc / bay, (acc + L) / bay
        acc += L
        face(
            [(ax, ay, z0), (bx, by, z0), (bx, by, zw), (ax, ay, zw)],
            W,
            [
                (u0, (z0 - base) / st),
                (u1, (z0 - base) / st),
                (u1, (zw - base) / st),
                (u0, (zw - base) / st),
            ],
        )
    CUR[0] = tint
    if b["flat"]:
        face([(x, y, zw) for x, y in pts], RM, [ruv(x, y) for x, y in pts])
        for i in range(len(pts)):  # a low parapet
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % len(pts)]
            CUR[0] = (1, 1, 1, 1)
            face(
                [(ax, ay, zw), (bx, by, zw), (bx, by, zw + 0.45), (ax, ay, zw + 0.45)],
                W,
                [(0, 0.95), (0.1, 0.95), (0.1, 1), (0, 1)],
            )
    else:
        # pitched: the eaves follow the outline 40 cm out, the roof rises to a ridge (hipped on rectangles, a peak otherwise)
        cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
        ev = []
        for x, y in pts:
            dx, dy = x - cx, y - cy
            l = math.hypot(dx, dy) or 1
            ev.append((x + dx / l * 0.4, y + dy / l * 0.4))
        # principal axis of the outline
        sxx = sum((x - cx) ** 2 for x, _ in pts)
        syy = sum((y - cy) ** 2 for _, y in pts)
        sxy = sum((x - cx) * (y - cy) for x, y in pts)
        ang = 0.5 * math.atan2(2 * sxy, sxx - syy)
        ux, uy = math.cos(ang), math.sin(ang)
        vx, vy = -uy, ux
        us = [(x - cx) * ux + (y - cy) * uy for x, y in pts]
        vs = [(x - cx) * vx + (y - cy) * vy for x, y in pts]
        Lh, Wh = (max(us) - min(us)) / 2, (max(vs) - min(vs)) / 2
        uc, vc = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
        rl = max(0.0, Lh - Wh)  # half-length of the ridge
        r1 = (cx + ux * (uc - rl) + vx * vc, cy + uy * (uc - rl) + vy * vc)
        r2 = (cx + ux * (uc + rl) + vx * vc, cy + uy * (uc + rl) + vy * vc)

        def ridge_pt(x, y):  # nearest point of the ridge segment
            t = (x - cx) * ux + (y - cy) * uy - uc
            t = max(-rl, min(rl, t))
            return (cx + ux * (uc + t) + vx * vc, cy + uy * (uc + t) + vy * vc)

        for i in range(len(ev)):
            a, c = ev[i], ev[(i + 1) % len(ev)]
            ra, rc = ridge_pt(*a), ridge_pt(*c)
            if math.hypot(ra[0] - rc[0], ra[1] - rc[1]) < 0.05:
                face(
                    [(a[0], a[1], zw), (c[0], c[1], zw), (ra[0], ra[1], zt)],
                    RM,
                    [ruv(*a), ruv(*c), ruv(*ra)],
                )
            else:
                face(
                    [(a[0], a[1], zw), (c[0], c[1], zw), (rc[0], rc[1], zt), (ra[0], ra[1], zt)],
                    RM,
                    [ruv(*a), ruv(*c), ruv(*rc), ruv(*ra)],
                )

me = bpy.data.meshes.new("real_" + S["area"])
bm.to_mesh(me)
bm.free()
for m in mlist:
    me.materials.append(m)
ob = bpy.data.objects.new("real_" + S["area"], me)
bpy.context.scene.collection.objects.link(ob)
ob.select_set(True)
bpy.context.view_layer.objects.active = ob
print(
    f"{len(S['buildings'])} buildings, {len(me.polygons)} faces, {len(mlist)} materials", flush=True
)
bpy.ops.export_scene.gltf(
    filepath=OUT,
    export_format="GLB",
    use_selection=True,
    export_image_format="JPEG",
    export_jpeg_quality=85,
    export_yup=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
    export_vertex_color="ACTIVE",
)
print("exported", OUT, os.path.getsize(OUT) // 1024, "KB")
