# Shared Blender helpers for the Montreux models (true scale, metres, Z up, front = -Y = lake side)
import math
import os
import random

import bmesh
import bpy
from mathutils import Vector

TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tex", "")
R = random.Random(11)
MATS = {}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATS.clear()


def mat(name, tex=None, color=(1, 1, 1), rough=0.85, metal=0.0, emit=0.0, spec=0.4):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = spec
    if tex:
        im = bpy.data.images.load(TEX + tex + ".png", check_existing=True)
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = im
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap"
        nt.links.new(uv.outputs[0], t.inputs[0])
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if os.path.exists(TEX + tex + "_n.png"):  # relief: normal map
            ni = bpy.data.images.load(TEX + tex + "_n.png", check_existing=True)
            ni.colorspace_settings.name = "Non-Color"
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = ni
            nt.links.new(uv.outputs[0], tn.inputs[0])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = 1.0
            nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        if os.path.exists(TEX + tex + "_r.png"):  # shine: glTF layout, G = roughness, B = metal
            ri = bpy.data.images.load(TEX + tex + "_r.png", check_existing=True)
            ri.colorspace_settings.name = "Non-Color"
            tr = nt.nodes.new("ShaderNodeTexImage")
            tr.image = ri
            nt.links.new(uv.outputs[0], tr.inputs[0])
            sp = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(tr.outputs["Color"], sp.inputs[0])
            nt.links.new(sp.outputs["Green"], b.inputs["Roughness"])
            nt.links.new(sp.outputs["Blue"], b.inputs["Metallic"])
    else:
        b.inputs["Base Color"].default_value = (*color, 1)
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    MATS[name] = m
    return m


def M(n):  # material catalogue
    cat = {
        "trim": dict(color=(0.80, 0.76, 0.66), rough=0.8),
        "trim_w": dict(color=(0.86, 0.84, 0.80), rough=0.8),
        "glass": dict(color=(0.05, 0.07, 0.09), rough=0.08, spec=0.9),
        "zinc": dict(color=(0.30, 0.32, 0.34), rough=0.45, metal=0.7),
        "iron": dict(tex="iron", rough=0.55, metal=0.4),
        "bronze": dict(tex="bronze", rough=0.4, metal=0.9),
        "copper": dict(tex="copper", rough=0.6, metal=0.2),
        "stone_church": dict(tex="stone_church"),
        "stone_quay": dict(tex="stone_quay"),
        "pave": dict(tex="pave"),
        "gold": dict(color=(0.8, 0.62, 0.25), rough=0.3, metal=1),
        "leaf": dict(color=(0.10, 0.22, 0.07), rough=0.9),
        "palm": dict(color=(0.16, 0.30, 0.09), rough=0.8),
        "trunk": dict(color=(0.30, 0.24, 0.17), rough=0.95),
        "bark": dict(color=(0.16, 0.13, 0.10), rough=0.95),
        "flower_r": dict(color=(0.62, 0.06, 0.08), rough=0.9),
        "flower_y": dict(color=(0.85, 0.62, 0.08), rough=0.9),
        "flower_p": dict(color=(0.62, 0.22, 0.48), rough=0.9),
        "grass": dict(color=(0.16, 0.30, 0.08), rough=0.95),
        "lamp": dict(color=(1.0, 0.85, 0.6), emit=2.0),
        "awning": dict(color=(0.62, 0.48, 0.10), rough=0.9),
        "wood": dict(color=(0.36, 0.22, 0.12), rough=0.8),
        "concrete": dict(color=(0.70, 0.70, 0.68), rough=0.9),
        "plaster_w": dict(color=(0.84, 0.82, 0.78), rough=0.9),
    }
    if n in cat:
        return mat(n, **cat[n])
    return mat(n, tex=n)


# ---------------------------------------------------------------- mesh building
class Part:
    """Accumulates geometry for one object; every face carries a material and a UV rule."""

    def __init__(s, name):
        s.name = name
        s.bm = bmesh.new()
        s.mats = []
        s.uv = s.bm.loops.layers.uv.new("UVMap")
        s.rule = s.bm.faces.layers.int.new("rule")  # index into s.rules
        s.rules = []

    def mi(s, m):
        if m not in s.mats:
            s.mats.append(m)
        return s.mats.index(m)

    def face(s, pts, m, rule):
        vs = [s.bm.verts.new(p) for p in pts]
        f = s.bm.faces.new(vs)
        f.material_index = s.mi(m)
        if rule not in s.rules:
            s.rules.append(rule)
        f[s.rule] = s.rules.index(rule)
        return f

    def finish(s, coll=None):
        bm = s.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
        bm.normal_update()
        for f in bm.faces:
            kind, a, b, z0 = s.rules[f[s.rule]]
            n = f.normal
            for l in f.loops:
                p = l.vert.co
                if kind == "wall":  # a = bay width, b = storey height
                    hz = Vector((n.x, n.y, 0))
                    if hz.length < 1e-4:
                        u, v = p.x / a, p.y / a
                    else:
                        t = Vector((-hz.y, hz.x, 0)).normalized()
                        u = p.dot(t) / a
                        v = (p.z - z0) / b
                elif kind == "roof":  # a = tile size along slope
                    hz = Vector((n.x, n.y, 0))
                    if hz.length < 1e-3:
                        u, v = p.x / a, p.y / a
                    else:
                        t = Vector((-hz.y, hz.x, 0)).normalized()
                        up = n.cross(t).normalized()
                        u = p.dot(t) / a
                        v = p.dot(up) / a
                else:  # 'cube': planar per dominant axis
                    ax = max(range(3), key=lambda i: abs(n[i]))
                    c = [(p.y, p.z), (p.x, p.z), (p.x, p.y)][ax]
                    u, v = c[0] / a, c[1] / a
                l[s.uv].uv = (u, v)
        me = bpy.data.meshes.new(s.name)
        bm.to_mesh(me)
        bm.free()
        for m in s.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(s.name, me)
        (coll or bpy.context.scene.collection).objects.link(ob)
        return ob


WALL = lambda bay=4.0, st=3.6, z0=0.0: ("wall", bay, st, z0)
ROOF = lambda s=3.0: ("roof", s, 0, 0)
CUBE = lambda s=2.0: ("cube", s, 0, 0)


def box(P, x0, x1, y0, y1, z0, z1, m, rule, top=True, bottom=False, sides=(1, 1, 1, 1)):
    a = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    b = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    for i in range(4):
        j = (i + 1) % 4
        if sides[i]:
            P.face([a[i], a[j], b[j], b[i]], m, rule)
    if top:
        P.face(b, m, rule)
    if bottom:
        P.face(a[::-1], m, rule)


def prism(P, cx, cy, r, z0, z1, n, m, rule, top=True, rot=0.0):
    pts = [
        (cx + r * math.cos(rot + 2 * math.pi * i / n), cy + r * math.sin(rot + 2 * math.pi * i / n))
        for i in range(n)
    ]
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        P.face([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)], m, rule)
    if top:
        P.face([(x, y, z1) for x, y in pts], m, rule)


def lathe(P, cx, cy, z, prof, n, m, rule, rot=0.0):
    """prof = [(r, dz), ...] from bottom to top; n segments (4 = square imperial dome)."""
    rings = []
    for r, dz in prof:
        rings.append(
            [
                (
                    cx + r * math.cos(rot + 2 * math.pi * i / n),
                    cy + r * math.sin(rot + 2 * math.pi * i / n),
                    z + dz,
                )
                for i in range(n)
            ]
        )
    for k in range(len(rings) - 1):
        A, B = rings[k], rings[k + 1]
        for i in range(n):
            j = (i + 1) % n
            if prof[k + 1][0] < 1e-3:
                P.face([A[i], A[j], B[i]], m, rule)
            else:
                P.face([A[i], A[j], B[j], B[i]], m, rule)


def hip(P, x0, x1, y0, y1, z, h, m, rule, over=0.6):
    x0 -= over
    x1 += over
    y0 -= over
    y1 += over
    w, d = x1 - x0, y1 - y0
    if w >= d:
        r = d / 2
        a = (x0 + r, (y0 + y1) / 2, z + h)
        b = (x1 - r, (y0 + y1) / 2, z + h)
        P.face([(x0, y0, z), (x1, y0, z), b, a], m, rule)
        P.face([(x1, y1, z), (x0, y1, z), a, b], m, rule)
        P.face([(x1, y0, z), (x1, y1, z), b], m, rule)
        P.face([(x0, y1, z), (x0, y0, z), a], m, rule)
    else:
        r = w / 2
        a = ((x0 + x1) / 2, y0 + r, z + h)
        b = ((x0 + x1) / 2, y1 - r, z + h)
        P.face([(x1, y0, z), (x1, y1, z), b, a], m, rule)
        P.face([(x0, y1, z), (x0, y0, z), a, b], m, rule)
        P.face([(x0, y0, z), (x1, y0, z), a], m, rule)
        P.face([(x1, y1, z), (x0, y1, z), b], m, rule)


def gable(P, x0, x1, y0, y1, z, h, m, wallm, wrule, rule, over=0.5, along_x=True):
    if along_x:
        ym = (y0 + y1) / 2
        X0, X1 = x0 - over, x1 + over
        Y0, Y1 = y0 - over, y1 + over
        P.face([(X0, Y0, z), (X1, Y0, z), (X1, ym, z + h), (X0, ym, z + h)], m, rule)
        P.face([(X1, Y1, z), (X0, Y1, z), (X0, ym, z + h), (X1, ym, z + h)], m, rule)
        P.face([(x1, y0, z), (x1, y1, z), (x1, ym, z + h)], wallm, wrule)
        P.face([(x0, y1, z), (x0, y0, z), (x0, ym, z + h)], wallm, wrule)
    else:
        xm = (x0 + x1) / 2
        X0, X1 = x0 - over, x1 + over
        Y0, Y1 = y0 - over, y1 + over
        P.face([(X1, Y0, z), (X1, Y1, z), (xm, Y1, z + h), (xm, Y0, z + h)], m, rule)
        P.face([(X0, Y1, z), (X0, Y0, z), (xm, Y0, z + h), (xm, Y1, z + h)], m, rule)
        P.face([(x0, y0, z), (x1, y0, z), (xm, y0, z + h)], wallm, wrule)
        P.face([(x1, y1, z), (x0, y1, z), (xm, y1, z + h)], wallm, wrule)


def mansard(P, x0, x1, y0, y1, z, h1, ins, h2, m, topm, rule, dorm=None, dormm=None, bay=4.0):
    """Steep lower slope (h1, inset ins) then shallow hip (h2). Optional dormers on all four faces."""
    q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    r = [(x0 + ins, y0 + ins), (x1 - ins, y0 + ins), (x1 - ins, y1 - ins), (x0 + ins, y1 - ins)]
    for i in range(4):
        j = (i + 1) % 4
        P.face([(*q[i], z), (*q[j], z), (*r[j], z + h1), (*r[i], z + h1)], m, rule)
    hip(P, r[0][0], r[1][0], r[0][1], r[2][1], z + h1, h2, topm, ROOF(3), over=0.15)
    if dorm:  # dormers: small boxes with tiny gables sitting on the steep slope
        for ax, ay, bx, by, nx, ny in [
            (x0, y0, x1, y0, 0, -1),
            (x1, y1, x0, y1, 0, 1),
            (x0, y1, x0, y0, -1, 0),
            (x1, y0, x1, y1, 1, 0),
        ]:
            L = math.hypot(bx - ax, by - ay)
            n = int((L - 2) // bay)
            for k in range(n):
                t = (k + 0.5) / n
                cx = ax + (bx - ax) * t
                cy = ay + (by - ay) * t
                w = 1.25
                dz0 = z + 0.5
                dz1 = z + h1 * 0.78
                out = ins * 0.35
                # box sits slightly proud of the slope
                px, py = cx - nx * (ins * 0.55), cy - ny * (ins * 0.55)
                tx, ty = -ny, nx
                c = lambda u, v, zz: (px + tx * u + nx * v, py + ty * u + ny * v, zz)
                P.face(
                    [c(-w, out, dz0), c(w, out, dz0), c(w, out, dz1), c(-w, out, dz1)],
                    dorm,
                    WALL(2.6, (dz1 - dz0) * 1.05, dz0 - 0.05),
                )
                P.face(
                    [c(w, out, dz0), c(w, -ins * 0.6, dz0), c(w, -ins * 0.6, dz1), c(w, out, dz1)],
                    dormm,
                    ROOF(2),
                )
                P.face(
                    [
                        c(-w, -ins * 0.6, dz0),
                        c(-w, out, dz0),
                        c(-w, out, dz1),
                        c(-w, -ins * 0.6, dz1),
                    ],
                    dormm,
                    ROOF(2),
                )
                P.face(
                    [
                        c(-w - 0.2, out + 0.2, dz1),
                        c(w + 0.2, out + 0.2, dz1),
                        c(w + 0.2, -ins * 0.6, dz1 + 0.9),
                        c(-w - 0.2, -ins * 0.6, dz1 + 0.9),
                    ],
                    dormm,
                    ROOF(2),
                )


def cornice(P, x0, x1, y0, y1, z, out=0.5, h=0.6, m=None):
    """Projecting moulding as a ring (no hidden slab inside the building)."""
    m = m or M("trim")
    o = [(x0 - out, y0 - out), (x1 + out, y0 - out), (x1 + out, y1 + out), (x0 - out, y1 + out)]
    i = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for k in range(4):
        j = (k + 1) % 4
        P.face([(*o[k], z), (*o[j], z), (*o[j], z + h), (*o[k], z + h)], m, CUBE(2))
        P.face([(*o[k], z + h), (*o[j], z + h), (*i[j], z + h), (*i[k], z + h)], m, CUBE(2))
        P.face([(*i[k], z), (*i[j], z), (*o[j], z), (*o[k], z)], m, CUBE(2))


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def join(objs, name):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    o.data.name = name
    return o
