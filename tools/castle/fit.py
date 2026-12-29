"""Castle tool, step 5: clean architectural shapes fitted to swisstopo's survey.

The 0.5 m laser surface (swissSURFACE3D) rounds every ridge, hip and cone, so draping it makes a castle look melted.
Instead:
  * roof faces: the surface is split into planar faces (facets.py); each becomes an exact plane. Where two faces meet at
    a ridge or a hip, the roof is the lower of the two planes, at a valley the higher, so ridges come out sharp.
  * towers: a cone on a cylinder for each round tower, an exact pyramid or hipped roof for each square one (towers.py).
  * walls: vertical, along the outline (outline.py) and wherever one roof steps down to another; eaves with a dark
    underside, windows, arrow slits, machicolation galleries, chimneys, bridges from site.json, a flag on the keep.
Writes mesh.json (game coordinates, aerial-photo UVs; kinds 0 roof, 1 wall, 2 courtyard, 3 window, 4 eave, 5 shadow,
6 wood, 7 and up flag colours) and ortho_roof.jpg (the aerial photo, warmer, for the roofs).
"""

import json
import math
import os
import pickle
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2
import numpy as np
import rasterio.features
import rasterio.transform
import triangle
from common import DATUM, ROOT, site
from pyproj import Transformer
from scipy import ndimage as ndi
from shapely import coverage_simplify
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union
from shapely.prepared import prep

PLINTH = 6.0  # walls reach this far below the ground (the game's terrain is coarser)
S = site()
B = json.load(open("box.json"))
top = np.load("top.npy")
dtm = np.load("dtm.npy")
H, W = top.shape
res = 0.5
LAKE = DATUM
union = pickle.load(
    open("outline.pkl", "rb")
)  # the surveyed outline (outline.py), not swissTLM3D's
union = max(union.geoms, key=lambda g: g.area) if hasattr(union, "geoms") else union
outer = Polygon(union.exterior)
lab = np.load("lab.npy")
PL = json.load(open("planes.json"))
E = B["e0"] + (np.arange(W) + 0.5) * res
N = B["n1"] - (np.arange(H) + 0.5) * res
EE, NN = np.meshgrid(E, N)
z = np.where(np.isfinite(top), top, dtm)


def samp(a, e, n):
    c = (e - B["e0"]) / res - 0.5
    r = (B["n1"] - n) / res - 0.5
    c0 = int(np.clip(np.floor(c), 0, W - 2))
    r0 = int(np.clip(np.floor(r), 0, H - 2))
    u = c - c0
    v = r - r0
    return float(
        a[r0, c0] * (1 - u) * (1 - v)
        + a[r0, c0 + 1] * u * (1 - v)
        + a[r0 + 1, c0] * (1 - u) * v
        + a[r0 + 1, c0 + 1] * u * v
    )


# ---------- planes: refit on their cells, drop bad ones
planes = {}
for k in range(1, len(PL) + 1):
    m = lab == k
    if m.sum() < 10:
        lab[m] = 0
        continue
    P = np.c_[EE[m], NN[m], z[m]]
    c = P.mean(0)
    _, _, vt = np.linalg.svd(P - c)
    n = vt[2] * np.sign(vt[2][2])
    rms = float(np.sqrt(np.mean(((P - c) @ n) ** 2)))
    if rms > 0.45 or n[2] < 0.3:
        lab[m] = 0
        continue  # noisy, or too steep to be a roof
    if math.degrees(math.acos(n[2])) < 6:
        n = np.array([0, 0, 1.0])  # flat: exactly level
    planes[k] = (n, float(-n @ c))


def hp(k, e, n):
    nv, d = planes[k]
    return -(nv[0] * e + nv[1] * n + d) / nv[2]


# ---------- cones
cones = [
    c for c in json.load(open("cones.json")) if union.buffer(3).contains(Point(c["x"], c["y"]))
]
for c in cones:
    c["R"] += 0.35  # the wall stands a little outside the fitted cone
    c["eave"] = c["apex"] - c["s"] * c["R"]
    c["poly"] = Point(c["x"], c["y"]).buffer(c["R"], 24)
# ---------- square towers with pyramid or hipped roofs (hips.json, from cones.py)
hips = [
    h
    for h in (json.load(open("hips.json")) if os.path.exists("hips.json") else [])
    if union.contains(Point(h["x"], h["y"]))
]


def hip_xy(h, du, dv):
    return (
        h["x"] + du * math.cos(h["th"]) - dv * math.sin(h["th"]),
        h["y"] + du * math.sin(h["th"]) + dv * math.cos(h["th"]),
    )


for h in hips:
    h["s"] = (h["apex"] - h["eave"]) / h["b"]
    # the fit often covers only the clean upper roof: grow each side while the survey keeps following the same slope
    # (the planes stay the same, so the eaves come lower on a grown side)
    cos_, sin_ = math.cos(h["th"]), math.sin(h["th"])
    U = (EE - h["x"]) * cos_ + (NN - h["y"]) * sin_
    Vv = -(EE - h["x"]) * sin_ + (NN - h["y"]) * cos_
    hm_all = h["apex"] - h["s"] * np.maximum(np.abs(Vv), np.abs(U) - (h["a"] - h["b"]))
    ext = [h["a"], h["a"], h["b"], h["b"]]  # -u, +u, -v, +v
    for side in range(4):
        for d in np.arange(0.25, 4.01, 0.25):
            e2 = list(ext)
            e2[side] += 0.25
            inn = (U > -e2[0]) & (U < e2[1]) & (Vv > -e2[2]) & (Vv < e2[3])
            old_ = (U > -ext[0]) & (U < ext[1]) & (Vv > -ext[2]) & (Vv < ext[3])
            band = inn & ~old_
            if band.sum() and (np.abs(z[band] - hm_all[band]) < 1.0).mean() < 0.6:
                break
            ext = e2
    if sum(ext) - 2 * (h["a"] + h["b"]) > 0:
        print(
            f"square tower roof grown by {[round(e - o, 2) for e, o in zip(ext, (h['a'], h['a'], h['b'], h['b']))]} m"
        )
    h["ext"] = ext
    h["eave"] = h["apex"] - h["s"] * h["b"]
    h["poly"] = Polygon(
        [
            hip_xy(h, uu, vv)
            for uu, vv in (
                (-ext[0], -ext[2]),
                (ext[1], -ext[2]),
                (ext[1], ext[3]),
                (-ext[0], ext[3]),
            )
        ]
    )


def hhip(h, e, n):
    du = abs((e - h["x"]) * math.cos(h["th"]) + (n - h["y"]) * math.sin(h["th"]))
    dv = abs(-(e - h["x"]) * math.sin(h["th"]) + (n - h["y"]) * math.cos(h["th"]))
    return h["apex"] - h["s"] * max(dv, du - (h["a"] - h["b"]))


print(len(planes), "roof planes,", len(cones), "cone towers,", len(hips), "square towers")

# ---------- every cell inside the castle gets a face: its own, or the nearest one
inside = np.zeros((H, W), bool)
rs = rasterio.transform.from_origin(B["e0"], B["n1"], res, res)
inside = rasterio.features.geometry_mask([union.buffer(1.0)], (H, W), rs, invert=True)
# faces that lie mostly on a tower's roof belong to that tower: drop them, or their planes stick out around it
tower_zone = (
    rasterio.features.geometry_mask(
        [c["poly"].buffer(1.2) for c in cones] + [h["poly"].buffer(1.2) for h in hips],
        (H, W),
        rs,
        invert=True,
    )
    if cones or hips
    else np.zeros((H, W), bool)
)
for k in list(planes):
    m = lab == k
    if m.any() and tower_zone[m].mean() > 0.5:
        lab[m] = 0
        del planes[k]
cone_m = (
    rasterio.features.geometry_mask(
        [c["poly"] for c in cones] + [h["poly"] for h in hips], (H, W), rs, invert=True
    )
    if cones or hips
    else np.zeros((H, W), bool)
)
lab[cone_m] = 0
_, (ir, ic) = ndi.distance_transform_edt(lab == 0, return_indices=True)
full = np.where(inside & ~cone_m, lab[ir, ic], 0).astype(np.int32)
# merge specks (< 2 m²) into the neighbour they share most border with
for it in range(3):
    for k in np.unique(full):
        if k == 0:
            continue
        cc, n = ndi.label(full == k)
        for j in range(1, n + 1):
            m = cc == j
            if m.sum() >= 8:
                continue
            ring = ndi.binary_dilation(m) & ~m
            nb = full[ring]
            nb = nb[nb > 0]
            if len(nb):
                full[m] = np.bincount(nb).argmax()

# where no face was found and the nearest face's plane does not fit (off by more than 1.2 m), keep the survey itself
RAW = 9999
zs = ndi.gaussian_filter(ndi.median_filter(z, 3), 0.7)
resid = np.zeros_like(z)
for k in planes:
    m = full == k
    resid[m] = np.abs(
        -(planes[k][0][0] * EE[m] + planes[k][0][1] * NN[m] + planes[k][1]) / planes[k][0][2] - z[m]
    )
edge = (
    ndi.distance_transform_edt(inside) * res < 1.6
)  # cells at the walls mix wall top and ground: not a roof
rawm = (
    (full > 0) & (lab == 0) & (resid > 1.2) & ~edge & ~ndi.binary_dilation(tower_zone, iterations=2)
)  # not round the towers
rawm = ndi.binary_opening(ndi.binary_closing(rawm, iterations=1), iterations=1)
full[rawm] = RAW
print(int(rawm.sum() * res * res), "m² kept from the survey surface")

# ---------- which faces meet at a ridge or hip (convex), so the roof is the lower of their planes there
adj = {}
for a, b in ((full[:, :-1], full[:, 1:]), (full[:-1, :], full[1:, :])):
    m = (a != b) & (a > 0) & (b > 0)
    for x, y in zip(a[m], b[m]):
        adj[(min(x, y), max(x, y))] = adj.get((min(x, y), max(x, y)), 0) + 1
cent = {k: (EE[full == k].mean(), NN[full == k].mean()) for k in planes if (full == k).any()}
planes_k = set(planes)
partners = {k: set() for k in planes}
valleys = {k: set() for k in planes}
for (a, b), cnt in adj.items():
    if cnt < 3 or a not in cent or b not in cent or RAW in (a, b):
        continue
    ca, cb = cent[a], cent[b]
    convex = hp(b, *ca) > hp(a, *ca) + 0.2 and hp(a, *cb) > hp(b, *cb) + 0.2
    # they really meet: along their shared border the planes agree
    m = ((full == a) & ndi.binary_dilation(full == b)) | (
        (full == b) & ndi.binary_dilation(full == a)
    )
    d = np.median(np.abs([hp(a, e, n) - hp(b, e, n) for e, n in zip(EE[m], NN[m])]))
    concave = hp(b, *ca) < hp(a, *ca) - 0.2 and hp(a, *cb) < hp(b, *cb) - 0.2
    if convex and d < 1.0:
        partners[a].add(b)
        partners[b].add(a)
    elif concave and d < 1.0:
        valleys[a].add(b)
        valleys[b].add(a)
# no face rises above the highest surveyed point in its area
cap = {k: float(np.percentile(z[full == k], 99)) + 0.4 for k in planes if (full == k).any()}
print(
    sum(len(v) for v in partners.values()) // 2,
    "ridges and hips,",
    sum(len(v) for v in valleys.values()) // 2,
    "valleys",
)


def hf(k, e, n):
    """Roof height of face k at a point: its plane, cut by the faces it meets at a ridge."""
    if k == RAW:
        return samp(zs, e, n)
    h = hp(k, e, n)
    for j in valleys[k]:
        h = max(h, hp(j, e, n))
    for j in partners[k]:
        h = min(h, hp(j, e, n))
    return min(h, cap.get(k, h))


def hcone(c, e, n):
    return c["apex"] - c["s"] * min(math.hypot(e - c["x"], n - c["y"]), c["R"])


# ---------- face outlines: vectorised, simplified together (no gaps), cut to the castle outline
geoms, keys = [], []
for g, v in rasterio.features.shapes(full, mask=full > 0, transform=rs):
    geoms.append(shape(g))
    keys.append(int(v))
geoms = list(coverage_simplify(geoms, 0.6))
regions = []
cone_union = unary_union([c["poly"] for c in cones]) if cones else Polygon()
hip_union = unary_union([h["poly"] for h in hips]) if hips else Polygon()
for g, k in zip(geoms, keys):
    g = g.intersection(union).difference(cone_union).difference(hip_union).buffer(0)
    for q in g.geoms if hasattr(g, "geoms") else [g]:
        if q.geom_type == "Polygon" and q.area > 0.3:
            regions.append(dict(poly=q, k=k))
for c in cones:
    q = c["poly"].intersection(union.buffer(0.5))
    regions.append(dict(poly=c["poly"], cone=c))
for h in hips:
    regions.append(dict(poly=h["poly"], hip=h))
print(len(regions), "roof pieces")
idx = [prep(r["poly"].buffer(0.02)) for r in regions]


# next to a tower, no other roof rises above the tower's eaves (the survey's rounding there belongs to the tower's own roof)
TOWER_CAP = [(prep(c["poly"].buffer(2.5)), c["eave"]) for c in cones] + [
    (prep(h["poly"].buffer(2.5)), h["eave"]) for h in hips
]


def height(r, e, n):
    if "cone" in r:
        return hcone(r["cone"], e, n)
    if "hip" in r:
        return hhip(r["hip"], e, n)
    h = hf(r["k"], e, n)
    p = Point(e, n)
    for zone, eave in TOWER_CAP:
        if h > eave and zone.contains(p):
            h = eave
    return h


def region_at(e, n, skip):
    p = Point(e, n)
    for i, r in enumerate(regions):
        if i != skip and idx[i].contains(p):
            return r
    return None


verts, F = [], []
V: Any = verts  # the same list while building, an array afterwards


def add(e, n, h):
    verts.append((e, n, h))
    return len(verts) - 1


nfb = [0]
# ---------- roofs: each piece triangulated with its ridge lines, heights from its planes
for i, r in enumerate(regions):
    q = r["poly"]
    if "cone" in r:
        c = r["cone"]
        ap = add(c["x"], c["y"], c["apex"])
        ring = list(q.exterior.coords)[:-1]
        ids = [add(e, n, hcone(c, e, n)) for e, n in ring]
        for j in range(len(ids)):
            F.append(([ids[j], ids[(j + 1) % len(ids)], ap], 0))
        continue
    if "hip" in r:  # exact: two slopes and two hipped ends (a pyramid if square)
        h = r["hip"]
        e_ = h["ext"]
        rr = h["a"] - h["b"]
        # the hips run at 45° in plan from the ridge ends; on a grown side the footprint corner sits further out on it
        cu = [(-e_[0], -e_[2]), (e_[1], -e_[2]), (e_[1], e_[3]), (-e_[0], e_[3])]
        c4 = [add(*hip_xy(h, uu, vv), hhip(h, *hip_xy(h, uu, vv))) for uu, vv in cu]
        r0, r1 = add(*hip_xy(h, -rr, 0), h["apex"]), add(*hip_xy(h, rr, 0), h["apex"])
        F += [
            ([c4[0], c4[1], r1, r0], 0),
            ([c4[2], c4[3], r0, r1], 0),
            ([c4[1], c4[2], r1], 0),
            ([c4[3], c4[0], r0], 0),
        ]
        continue
    pts, segs = [], []

    def ring_pts(rg):
        cs = list(rg.coords)[:-1]
        out = []
        for j in range(len(cs)):
            a, b = cs[j], cs[(j + 1) % len(cs)]
            L = math.dist(a, b)
            s = max(1, int(L / 1.0))
            for t in range(s):
                out.append((a[0] + (b[0] - a[0]) * t / s, a[1] + (b[1] - a[1]) * t / s))
        return out

    holes = []
    for ri, rg in enumerate([q.exterior, *q.interiors]):
        o = len(pts)
        rp = ring_pts(rg)
        pts += rp
        segs += [(o + j, o + (j + 1) % len(rp)) for j in range(len(rp))]
        if ri:
            holes.append(Polygon(rg).representative_point().coords[0])
    # ridge and hip lines inside the piece: where its plane meets a partner's
    k = r["k"]
    for j in partners.get(k, ()):
        (n1, d1), (n2, d2) = planes[k], planes[j]
        dirv = np.cross(n1, n2)
        if np.linalg.norm(dirv[:2]) < 1e-6:
            continue
        # a point on the line: solve the two plane equations with h = 0 offset
        A = np.array([[n1[0], n1[1]], [n2[0], n2[1]]])
        bb = -np.array([d1 + n1[2] * 0, d2 + n2[2] * 0])
        # project the intersection to the ground: points where hp(k) == hp(j)
        a1 = np.array([n1[0] / n1[2] - n2[0] / n2[2], n1[1] / n1[2] - n2[1] / n2[2]])
        c1 = -(d1 / n1[2] - d2 / n2[2])
        if np.linalg.norm(a1) < 1e-9:
            continue
        p0 = a1 * c1 / (a1 @ a1)
        dv = np.array([-a1[1], a1[0]])
        dv /= np.linalg.norm(dv)
        cx, cy = q.centroid.x, q.centroid.y
        base = p0 + dv * ((np.array([cx, cy]) - p0) @ dv)
        line = LineString([base - dv * 200, base + dv * 200]).intersection(q.buffer(-0.05))
        for ln in line.geoms if hasattr(line, "geoms") else [line]:
            if ln.geom_type != "LineString" or ln.length < 0.5:
                continue
            a, b = ln.coords[0], ln.coords[-1]
            s = max(1, int(ln.length / 1.0))
            o = len(pts)
            for t in range(s + 1):
                pts.append((a[0] + (b[0] - a[0]) * t / s, a[1] + (b[1] - a[1]) * t / s))
            segs += [(o + t, o + t + 1) for t in range(s)]
    # a few interior points so long faces are not slivers
    b0, b1, b2, b3 = q.bounds
    pq = prep(q.buffer(-0.4))
    st = 0.75 if k == RAW else 3.0  # the survey surface needs its detail
    for e in np.arange(b0 + st / 2, b2, st):
        for n in np.arange(b1 + st / 2, b3, st):
            if pq.contains(Point(e, n)):
                pts.append((e, n))
    # merge points closer than 2 cm and drop degenerate segments (the triangulator crashes on them)
    O = np.array([q.centroid.x, q.centroid.y])
    P_ = np.array(pts) - O
    key = {}
    remap = []
    uniq = []
    for p in P_:
        kk = (round(p[0] / 0.02), round(p[1] / 0.02))
        if kk not in key:
            key[kk] = len(uniq)
            uniq.append(p)
        remap.append(key[kk])
    sg = sorted(
        {
            (min(remap[a], remap[b]), max(remap[a], remap[b]))
            for a, b in segs
            if remap[a] != remap[b]
        }
    )
    T = dict(vertices=np.array(uniq), segments=np.array(sg).reshape(-1, 2))
    if holes:
        T["holes"] = np.array(holes) - O
    try:
        t = triangle.triangulate(T, "p")
    except Exception as ex:
        print("skip piece", i, ex)
        continue
    if "triangles" not in t:  # crossing lines: fall back to the outline alone
        from shapely import constrained_delaunay_triangles

        trs = [list(tr.exterior.coords)[:3] for tr in constrained_delaunay_triangles(q).geoms]
        vs = np.array([p for tr in trs for p in tr])
        t = dict(triangles=np.arange(len(vs)).reshape(-1, 3))
        nfb[0] += 1
    vs = t["vertices"] + O if "vertices" in t else vs
    ids = [add(e, n, hf(k, e, n)) for e, n in vs]
    for a, b, c in t["triangles"]:
        m = vs[[a, b, c]].mean(0)
        if q.contains(Point(m)):
            F.append(([ids[a], ids[b], ids[c]], 0))

print(nfb[0], "pieces without ridge lines")
# ---------- walls: along every piece's border, from its roof down to the neighbour's roof, or to the ground / into the lake
outer_in = prep(outer.buffer(-1.5))
for i, r in enumerate(regions):
    q = r["poly"]
    for rg in [q.exterior, *q.interiors]:
        cs = list(rg.coords)
        ccw = rg.is_ccw if rg is q.exterior else not rg.is_ccw
        for j in range(len(cs) - 1):
            a, b = cs[j], cs[j + 1]
            L = math.dist(a, b)
            if L < 1e-3:
                continue
            s = max(1, int(L / 0.75))
            nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
            if not ccw:
                nx, ny = -nx, -ny  # outward
            if q.contains(Point((a[0] + b[0]) / 2 + nx * 0.1, (a[1] + b[1]) / 2 + ny * 0.1)):
                nx, ny = -nx, -ny
            for t in range(s):
                p0 = (a[0] + (b[0] - a[0]) * t / s, a[1] + (b[1] - a[1]) * t / s)
                p1 = (a[0] + (b[0] - a[0]) * (t + 1) / s, a[1] + (b[1] - a[1]) * (t + 1) / s)
                mid = ((p0[0] + p1[0]) / 2 + nx * 0.15, (p0[1] + p1[1]) / 2 + ny * 0.15)
                nb = region_at(*mid, i)
                tops = [height(r, *p0), height(r, *p1)]
                if nb is not None:
                    bots = [min(tt, height(nb, *p)) for tt, p in zip(tops, (p0, p1))]
                else:
                    g = [samp(dtm, *p) - PLINTH for p in (p0, p1)]
                    if samp(dtm, *mid) < LAKE + 0.6:
                        g = [min(x, LAKE - 3) for x in g]  # standing in the lake
                    bots = [min(tt, x) for tt, x in zip(tops, g)]
                if tops[0] - bots[0] < 0.05 and tops[1] - bots[1] < 0.05:
                    continue
                i0, i1, i2, i3 = (
                    add(*p0, bots[0]),
                    add(*p1, bots[1]),
                    add(*p1, tops[1]),
                    add(*p0, tops[0]),
                )
                F.append(([i0, i1, i2, i3], 1))

# ---------- eaves: the roof runs 0.45 m past the wall, with a dark underside (kinds 4 eave top, 5 underside)
OV = 0.45
for i, r in enumerate(regions):
    q = r["poly"]
    for rg in [q.exterior, *q.interiors]:
        cs = list(rg.coords)
        for j in range(len(cs) - 1):
            a, b = cs[j], cs[j + 1]
            L = math.dist(a, b)
            if L < 0.3:
                continue
            nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
            if q.contains(Point((a[0] + b[0]) / 2 + nx * 0.1, (a[1] + b[1]) / 2 + ny * 0.1)):
                nx, ny = -nx, -ny
            mid = ((a[0] + b[0]) / 2 + nx * 0.2, (a[1] + b[1]) / 2 + ny * 0.2)
            ha, hb = height(r, *a), height(r, *b)
            nb = region_at(*mid, i)
            if nb is not None and height(nb, *mid) > min(ha, hb) - 1.0:
                continue  # no drop here: no eave
            # how much the roof falls over the overhang: its slope towards the edge, at least a little
            slope = (
                max(0.25, (height(r, mid[0] - nx * 1.2, mid[1] - ny * 1.2) - (ha + hb) / 2) / 1.0)
                if "cone" not in r
                else 0.5
            )
            if slope > 2.5:
                continue  # gable ends and walls: no overhang
            ov = 0.8 if "cone" in r else OV  # tower roofs flare out over their galleries
            dz = slope * ov
            pa, pb = (a[0] + nx * ov, a[1] + ny * ov), (b[0] + nx * ov, b[1] + ny * ov)
            i0, i1, i2, i3 = add(*a, ha), add(*b, hb), add(*pb, hb - dz), add(*pa, ha - dz)
            F.append(([i0, i3, i2, i1], 4))
            k0, k1, k2, k3 = (
                add(*a, ha - 0.22),
                add(*b, hb - 0.22),
                add(*pb, hb - dz - 0.12),
                add(*pa, ha - dz - 0.12),
            )
            F.append(([k0, k1, k2, k3], 5))
            F.append(
                (
                    [
                        add(*pa, ha - dz),
                        add(*pb, hb - dz),
                        add(*pb, hb - dz - 0.12),
                        add(*pa, ha - dz - 0.12),
                    ],
                    4,
                )
            )


def roof_at(e, n):
    for r in regions:
        if r["poly"].contains(Point(e, n)):
            return height(r, e, n)
    return None


# ---------- defences: machicolation galleries (a corbelled band with dark openings) and battlements
def box(a, b, nx, ny, z0, z1, depth, kind, out=0.0):
    """A block along a-b, from `out` metres outside the wall to `depth` inside, between heights z0 and z1."""
    o = [(a[0] + nx * out, a[1] + ny * out), (b[0] + nx * out, b[1] + ny * out)]
    i_ = [(a[0] - nx * depth, a[1] - ny * depth), (b[0] - nx * depth, b[1] - ny * depth)]
    q = lambda p, z: add(p[0], p[1], z)
    F.append(([q(o[0], z0), q(o[1], z0), q(o[1], z1), q(o[0], z1)], kind))  # outer face
    F.append(([q(i_[1], z0), q(i_[0], z0), q(i_[0], z1), q(i_[1], z1)], kind))  # inner face
    F.append(([q(o[0], z1), q(o[1], z1), q(i_[1], z1), q(i_[0], z1)], kind))  # top
    F.append(([q(i_[0], z0), q(o[0], z0), q(o[0], z1), q(i_[0], z1)], kind))  # ends
    F.append(([q(o[1], z0), q(i_[1], z0), q(i_[1], z1), q(o[1], z1)], kind))


def gallery(a, b, nx, ny, top_a, top_b):
    """Machicolations under a roof edge: a band 1.1 m tall standing 0.5 m out, on corbels, open (dark) underneath."""
    L = math.dist(a, b)
    zt = min(top_a, top_b) - 0.1
    zb = zt - 1.1
    OUT = 0.5
    box(a, b, nx, ny, zb, zt, 0.05, 1, out=OUT)
    F.append(
        (
            [
                add(a[0] + nx * OUT, a[1] + ny * OUT, zb - 0.01),
                add(b[0] + nx * OUT, b[1] + ny * OUT, zb - 0.01),
                add(b[0], b[1], zb - 0.01),
                add(a[0], a[1], zb - 0.01),
            ],
            5,
        )
    )  # the openings, in shadow
    for t in np.arange(0.4, L - 0.15, 0.8):  # corbels, in two steps
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        c0 = (a[0] + ux * (t - 0.16), a[1] + uy * (t - 0.16))
        c1 = (a[0] + ux * (t + 0.16), a[1] + uy * (t + 0.16))
        box(c0, c1, nx, ny, zb - 0.5, zb, 0.02, 1, out=OUT - 0.02)
        box(c0, c1, nx, ny, zb - 1.0, zb - 0.5, 0.02, 1, out=OUT * 0.55)


ngal = nbat = 0
for c in cones:  # round towers: all round
    segs = 28
    for j in range(segs):
        a0, a1 = 2 * math.pi * j / segs, 2 * math.pi * (j + 1) / segs
        am = (a0 + a1) / 2
        nx, ny = math.cos(am), math.sin(am)
        a = (c["x"] + c["R"] * math.cos(a0), c["y"] + c["R"] * math.sin(a0))
        b = (c["x"] + c["R"] * math.cos(a1), c["y"] + c["R"] * math.sin(a1))
        gallery(a, b, nx, ny, c["eave"] - 0.4, c["eave"] - 0.4)
        ngal += 1
keep_h = max(hips, key=lambda h: h["apex"]) if hips else None
for h in hips:
    if h is keep_h:
        continue
    cs = list(h["poly"].exterior.coords)
    for j in range(4):
        a, b = cs[j], cs[j + 1]
        L = math.dist(a, b)
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
        if h["poly"].contains(Point((a[0] + b[0]) / 2 + nx * 0.1, (a[1] + b[1]) / 2 + ny * 0.1)):
            nx, ny = -nx, -ny
        gallery(a, b, nx, ny, h["eave"] - 0.1, h["eave"] - 0.1)
        ngal += 1
for rg in [union.exterior]:  # tall walls on the land side
    cs = list(rg.simplify(0.6).coords)
    for j in range(len(cs) - 1):
        a, b = cs[j], cs[j + 1]
        L = math.dist(a, b)
        if L < 2.5:
            continue
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
        if union.contains(Point((a[0] + b[0]) / 2 + nx * 0.3, (a[1] + b[1]) / 2 + ny * 0.3)):
            nx, ny = -nx, -ny
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        out = (mid[0] + nx * 3, mid[1] + ny * 3)
        if cone_union.buffer(1).intersects(LineString([a, b])) or hip_union.buffer(1).intersects(
            LineString([a, b])
        ):
            continue
        ground = samp(dtm, *out)
        if ground < LAKE + 1.0:
            continue  # the lake side is plain
        ins = [(p[0] - nx * 0.4, p[1] - ny * 0.4) for p in (a, b)]
        hs = [roof_at(*p) for p in ins]
        if None in hs or min(hs) - ground < 9:
            continue
        reg_in = next((r for r in regions if r["poly"].contains(Point(*ins[0]))), None)
        flat = (
            reg_in is not None
            and "k" in reg_in
            and reg_in["k"] in planes
            and planes[reg_in["k"]][0][2] > 0.999
        )
        if flat:  # an open wall-walk: battlements
            h = min(hs)
            box(a, b, nx, ny, h, h + 0.55, 0.5, 1)
            for t in np.arange(0.2, L - 0.8, 1.4):
                ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                box(
                    (a[0] + ux * t, a[1] + uy * t),
                    (a[0] + ux * (t + 0.8), a[1] + uy * (t + 0.8)),
                    nx,
                    ny,
                    h + 0.55,
                    h + 1.45,
                    0.5,
                    1,
                )
            nbat += 1
        else:
            gallery(a, b, nx, ny, *hs)
            ngal += 1
print(ngal, "machicolation runs,", nbat, "battlements")

# ---------- windows: rows of small windows along the castle's outline, arrow slits on the round towers (kind 3)
rng = np.random.default_rng(3)
rings = [union.exterior, *union.interiors]
for ri, rg in enumerate(rings):
    cs = list(rg.simplify(0.6).coords)
    for j in range(len(cs) - 1):
        a, b = cs[j], cs[j + 1]
        L = math.dist(a, b)
        if L < 2.5:
            continue
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
        if union.contains(Point((a[0] + b[0]) / 2 + nx * 0.3, (a[1] + b[1]) / 2 + ny * 0.3)):
            nx, ny = -nx, -ny  # outward
        for t in np.arange(1.6, L - 1.0, 3.1) / L:
            px, py = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            if cone_union.buffer(0.5).contains(Point(px, py)):
                continue
            h = roof_at(px - nx * 0.4, py - ny * 0.4)
            if h is None:
                continue
            out = (px + nx * 0.5, py + ny * 0.5)
            low = max(LAKE, samp(dtm, *out)) + (
                5.0 if samp(dtm, *out) < LAKE + 0.6 else 2.5
            )  # higher above water
            for zc in np.arange(low + 0.6, h - 2.0, 3.4):
                if rng.random() < 0.4:
                    continue
                ww, wh = 0.75, 1.25
                cxp, cyp = px + nx * 0.04, py + ny * 0.04
                ux, uy = (b[0] - a[0]) / L * ww / 2, (b[1] - a[1]) / L * ww / 2
                ids = [
                    add(cxp - ux, cyp - uy, zc - wh / 2),
                    add(cxp + ux, cyp + uy, zc - wh / 2),
                    add(cxp + ux, cyp + uy, zc + wh / 2),
                    add(cxp - ux, cyp - uy, zc + wh / 2),
                ]
                F.append((ids, 3))
for c in cones:  # arrow slits around the round towers
    for ang in np.arange(0, 2 * math.pi, math.pi / 3):
        nx, ny = math.cos(ang), math.sin(ang)
        px, py = c["x"] + nx * (c["R"] + 0.04), c["y"] + ny * (c["R"] + 0.04)
        if union.buffer(-0.3).contains(
            Point(c["x"] + nx * (c["R"] + 0.6), c["y"] + ny * (c["R"] + 0.6))
        ):
            continue  # faces into the castle
        low = max(LAKE, samp(dtm, c["x"] + nx * (c["R"] + 1.5), c["y"] + ny * (c["R"] + 1.5))) + 3
        for zc in np.arange(low, c["eave"] - 1.5, 4.5):
            ww, wh = 0.22, 1.1
            ux, uy = -ny * ww / 2, nx * ww / 2
            ids = [
                add(px - ux, py - uy, zc - wh / 2),
                add(px + ux, py + uy, zc - wh / 2),
                add(px + ux, py + uy, zc + wh / 2),
                add(px - ux, py - uy, zc + wh / 2),
            ]
            F.append((ids, 3))

# ---------- chimneys: small blobs where the survey stands well above the fitted roof
reg_idx = rasterio.features.rasterize(
    [(r["poly"], i + 1) for i, r in enumerate(regions)], (H, W), transform=rs
)
model = np.full((H, W), np.nan)
for r_, c_ in zip(*np.nonzero(reg_idx)):
    model[r_, c_] = height(regions[reg_idx[r_, c_] - 1], EE[r_, c_], NN[r_, c_])
over = np.nan_to_num(z - model, nan=0)
blobs, nb_ = ndi.label(over > 1.0)
nch = 0
for j in range(1, nb_ + 1):
    m = blobs == j
    cnt = int(m.sum())
    if cnt > 6 or over[m].max() < 1.8:
        continue  # big blobs are not chimneys (a roof the fit missed)
    ring = ndi.binary_dilation(m, iterations=2) & ~ndi.binary_dilation(m)
    if np.nanmax(z[m]) - np.nanmedian(z[ring]) < 1.5:
        continue  # it must stand clear of the roof around it
    ce_, cn_ = float(EE[m].mean()), float(NN[m].mean())
    if cone_union.buffer(1).contains(Point(ce_, cn_)) or not union.buffer(-0.5).contains(
        Point(ce_, cn_)
    ):
        continue
    base = float(np.nanmin(model[m])) - 0.3
    topz = float(np.nanmax(z[m])) + 0.2
    w = min(1.0, max(0.6, math.sqrt(cnt) * res * 0.8)) / 2
    a, b = (ce_ - w, cn_), (ce_ + w, cn_)
    box(a, b, 0, 1, base, topz, w, 1, out=w)  # the stack
    box(
        (ce_ - w - 0.08, cn_),
        (ce_ + w + 0.08, cn_),
        0,
        1,
        topz,
        topz + 0.12,
        w + 0.08,
        4,
        out=w + 0.08,
    )  # its cap
    nch += 1
print(nch, "chimneys")

# ---------- covered wooden bridges (site.json "bridges": ends a, b in LV95, half width, ridge, eaves and deck heights above sea level)
for BR in S.get("bridges", []):
    (ax, ay), (bx, by) = BR["a"], BR["b"]
    L = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    nx, ny = -uy, ux
    P_ = lambda t, o: (ax + ux * t + nx * o, ay + uy * t + ny * o)
    hw = BR["half"] + 0.35  # roof with overhang
    for side in (1, -1):  # the two roof slopes (photo-textured like the castle roofs)
        F.append(
            (
                [
                    add(*P_(0, 0), BR["ridge"]),
                    add(*P_(L, 0), BR["ridge"]),
                    add(*P_(L, side * hw), BR["eave"] - 0.3),
                    add(*P_(0, side * hw), BR["eave"] - 0.3),
                ][::side],
                0,
            )
        )
    F.append(
        (
            [
                add(*P_(0, -BR["half"]), BR["eave"]),
                add(*P_(0, BR["half"]), BR["eave"]),
                add(*P_(0, 0), BR["ridge"]),
            ],
            6,
        )
    )  # boarded gable ends
    F.append(
        (
            [
                add(*P_(L, BR["half"]), BR["eave"]),
                add(*P_(L, -BR["half"]), BR["eave"]),
                add(*P_(L, 0), BR["ridge"]),
            ],
            6,
        )
    )
    box(
        P_(0, -1.7), P_(L, -1.7), nx, ny, BR["deck"] - 0.35, BR["deck"], -1.7 + 0, 6, out=3.4
    )  # the deck, 3.4 m wide
    for side in (1, -1):
        o = side * 1.7
        box(
            P_(0, o),
            P_(L, o),
            nx * side,
            ny * side,
            BR["deck"],
            BR["deck"] + 1.05,
            0.1,
            6,
            out=0.05,
        )  # timber parapets
        for t in np.arange(0, L + 0.01, L / 6):  # posts holding the roof
            box(
                P_(max(0, t - 0.1), o),
                P_(min(L, t + 0.1), o),
                nx * side,
                ny * side,
                BR["deck"],
                BR["eave"],
                0.1,
                6,
                out=0.1,
            )
    for t in [L * 0.45] if BR.get("pier", True) else []:  # a stone pier in the middle
        box(
            P_(t - 0.6, -1.4),
            P_(t + 0.6, -1.4),
            nx,
            ny,
            samp(dtm, *P_(t, 0)) - 2,
            BR["deck"] - 0.35,
            -1.4,
            1,
            out=2.8,
        )
    print("covered bridge", round(L, 1), "m")

# ---------- a flag on the keep (site.json "flag": a canton, "swiss" or "none"); simplified: fields and stripes, no emblems
from common import FLAGS

flag = FLAGS.get(S.get("flag", "swiss"))
colours = []
kr = next((r for r in regions if r.get("hip") is keep_h), None) if keep_h else None
kr = kr or max(
    regions,
    key=lambda r: max(
        height(r, *p) for p in list(r["poly"].exterior.coords)[:-1] + [r["poly"].centroid.coords[0]]
    ),
)
kp = max(
    list(kr["poly"].exterior.coords)[:-1] + [kr["poly"].centroid.coords[0]],
    key=lambda p: height(kr, *p),
)
kh = height(kr, *kp)
if "cone" in kr:
    kp = (kr["cone"]["x"], kr["cone"]["y"])
    kh = kr["cone"]["apex"]
if flag:
    box(
        (kp[0] - 0.06, kp[1]), (kp[0] + 0.06, kp[1]), 0, 1, kh - 0.5, kh + 6.0, 0.06, 3, out=0.06
    )  # the pole
    fx, fy = kp[0] + 0.06, kp[1]
    fw, fh = (1.8, 1.8) if S.get("flag") == "swiss" else (2.4, 1.6)
    ft = kh + 5.8
    for li, (u0, v0, u1, v1, col) in enumerate(flag):
        if col not in colours:
            colours.append(col)
        kind = 7 + colours.index(col)
        off = 0.01 * li  # later pieces a hair in front
        for side in (1, -1):
            F.append(
                (
                    [
                        add(fx + fw * u0, fy - 0.25 * u0 + side * off, ft - fh + fh * v0),
                        add(fx + fw * u1, fy - 0.25 * u1 + side * off, ft - fh + fh * v0),
                        add(fx + fw * u1, fy - 0.25 * u1 + side * off, ft - fh + fh * v1),
                        add(fx + fw * u0, fy - 0.25 * u0 + side * off, ft - fh + fh * v1),
                    ],
                    kind,
                )
            )
print(f"{S.get('flag', 'swiss')} flag on the keep at {kh:.1f} m" if flag else "no flag")

# ---------- courtyards (holes in the castle outline) at ground level
for hole in union.interiors:
    poly = Polygon(hole).buffer(0.3)
    cs = list(poly.exterior.coords)[:-1]
    from shapely import constrained_delaunay_triangles

    for tr in constrained_delaunay_triangles(poly.simplify(0.1)).geoms:
        ids = [add(e, n, samp(dtm, e, n) + 0.05) for e, n in list(tr.exterior.coords)[:3]]
        F.append((ids, 2))

V = np.array(V)
TL = Transformer.from_crs(2056, 4326, always_xy=True)
lon, lat = TL.transform(V[:, 0], V[:, 1])
gx = (np.array(lon) - 6.55) * 76600
gz = -(np.array(lat) - 46.40) * 111200
RJ = os.path.join(ROOT, "data", "realistic.json")
if os.path.exists(RJ) and S["slug"] in json.load(open(RJ)):
    ox, oz = json.load(open(RJ))[S["slug"]]["origin"]  # where the game puts it
else:
    ox, oz = float(gx.mean()), float(gz.mean())
o = cv2.imread("ortho_aligned.jpg")
assert o is not None, "ortho_aligned.jpg is missing"
oh, ow = o.shape[:2]
uv = np.stack([(V[:, 0] - B["e0"]) / (ow * 0.1), 1 - (B["n1"] - V[:, 1]) / (oh * 0.1)], 1)
json.dump(
    dict(
        origin=[ox, oz],
        x=(gx - ox).round(3).tolist(),
        z=(gz - oz).round(3).tolist(),
        y=(V[:, 2] - LAKE).round(3).tolist(),
        uv=uv.round(5).tolist(),
        lv=V[:, :2].round(2).tolist(),
        faces=[[f, k] for f, k in F],
        colours=[list(c) for c in colours],
        walls=S.get("walls", "stone"),
    ),
    open("mesh.json", "w"),
)
print(len(V), "vertices", len(F), "faces")

# the roofs: the aerial photo a little warmer and more saturated (weathered tiles look grey from above, brown-red from the ground)
o = cv2.imread("ortho_aligned.jpg")
assert o is not None, "ortho_aligned.jpg is missing"
hsv = cv2.cvtColor(o, cv2.COLOR_BGR2HSV).astype(np.float32)
hsv[..., 1] = np.clip(hsv[..., 1] * 1.6 + 10, 0, 255)
hsv[..., 2] *= 0.82
o2 = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
o2[..., 2] *= 1.06
o2[..., 0] *= 0.86
cv2.imwrite("ortho_roof.jpg", np.clip(o2, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])
