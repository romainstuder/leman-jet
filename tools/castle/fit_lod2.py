"""Castle tool, step 5 with swisstopo's building model (lod2.json from lod2.py): the castle's mesh, mesh.json.

The roofs and walls are swissBUILDINGS3D's own faces. Added to them, as in fit.py:
  - walls carried down below the ground (the game's terrain is coarser) or into the lake,
  - eaves: the roof runs 0.45 m past the wall, with a dark underside,
  - windows in regular rows on the outer and courtyard walls, with stone surrounds, sills and cross mullions; quoins on
    the corners of rendered walls; chimneys where the survey stands clear above the model's roof,
  - machicolation galleries under the eaves of towers, only if site.json says "machicolations": true,
  - courtyards at ground level, covered bridges (site.json "bridges") and a flag on the highest roof.
    uv run python tools/castle/fit_lod2.py        (castle.py runs it, in build/castles/<slug>)
"""

import json
import math
import os
import pickle
from typing import Any

import cv2
import numpy as np
import rasterio.features
import rasterio.transform
from common import DATUM, FLAGS, ROOT, site
from pyproj import Transformer
from scipy import ndimage as ndi
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

PLINTH = 6.0
OV = 0.45
S = site()
B = json.load(open("box.json"))
top = np.load("top.npy")
dtm = np.load("dtm.npy")
H, W = top.shape
res = 0.5
LAKE = DATUM
z = np.where(np.isfinite(top), top, dtm)
L2 = json.load(open("lod2.json"))
union = pickle.load(open("outline.pkl", "rb"))
parts = list(union.geoms) if hasattr(union, "geoms") else [union]
rs = rasterio.transform.from_origin(B["e0"], B["n1"], res, res)
E = B["e0"] + (np.arange(W) + 0.5) * res
N = B["n1"] - (np.arange(H) + 0.5) * res
EE, NN = np.meshgrid(E, N)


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


verts, F = [], []
V: Any = verts  # the same list while building, an array afterwards


def add(e, n, h):
    verts.append((e, n, h))
    return len(verts) - 1


def plane(poly):
    P = np.array(poly, float)
    c = P.mean(0)
    _, _, vt = np.linalg.svd(P - c)
    n = vt[2] * (1 if vt[2][2] >= 0 else -1)
    return n, c


# ---------- roofs, and a height map of them (the highest roof at each cell)
roofs = [r for b in L2["buildings"] for r in b["roofs"] if len(r) >= 3]
roof_z = np.full((H, W), np.nan)
for r in roofs:
    F.append(([add(*p) for p in r], 0))
    n, c = plane(r)
    if n[2] < 0.15:
        continue  # steep pieces of roof add nothing seen from above
    q = Polygon([p[:2] for p in r]).buffer(0.26)
    if q.is_empty:
        continue
    m = rasterio.features.geometry_mask([q], (H, W), rs, invert=True)
    if not m.any():
        continue
    h = c[2] - (n[0] * (EE[m] - c[0]) + n[1] * (NN[m] - c[1])) / n[2]
    h = np.clip(h, min(p[2] for p in r) - 0.3, max(p[2] for p in r) + 0.3)
    roof_z[m] = np.fmax(roof_z[m], h)
print(len(roofs), "roof faces")


def roof_at(e, n):
    c = int((e - B["e0"]) / res)
    r = int((B["n1"] - n) / res)
    if not (0 <= r < H and 0 <= c < W) or np.isnan(roof_z[r, c]):
        return None
    return float(roof_z[r, c])


# ---------- walls, carried down below the ground where they stand on it; in a village each house has its own render colour
AREA = bool(S.get("area") or L2.get("area"))
TINTS = [
    (1.0, 0.97, 0.9),
    (1.0, 1.0, 0.97),
    (1.0, 0.88, 0.7),
    (0.98, 0.87, 0.8),
    (0.9, 0.9, 0.87),
    (1.0, 0.94, 0.76),
    (0.95, 0.93, 0.88),
]
SHUTTERS = [
    (0.22, 0.3, 0.2),
    (0.35, 0.13, 0.1),
    (0.28, 0.18, 0.11),
    (0.25, 0.3, 0.36),
    (0.85, 0.82, 0.74),
]  # green, red, brown, blue-grey, white
if S.get("walls") == "wood":  # chalets: sun-burnt to silvery larch, one or two whitewashed
    TINTS = [
        (0.50, 0.31, 0.19),
        (0.36, 0.22, 0.14),
        (0.60, 0.40, 0.25),
        (0.46, 0.37, 0.30),
        (0.30, 0.20, 0.14),
        (0.66, 0.47, 0.30),
        (0.92, 0.88, 0.80),
    ]
    SHUTTERS = [(0.42, 0.10, 0.07), (0.16, 0.27, 0.17), (0.62, 0.44, 0.28), (0.80, 0.76, 0.68)]
import zlib

bhash = lambda uid: zlib.crc32(str(uid).encode())
nw = 0
for b in L2["buildings"]:
    wk = -(100 + bhash(b["uuid"]) % len(TINTS)) if AREA else 1
    for w in b["walls"]:
        if len(w) < 3:
            continue
        zmin = min(p[2] for p in w)
        pts = []
        for e, n, h in w:
            g = samp(dtm, e, n)
            if h < zmin + 0.5 and h < g + 3:  # a bottom corner, on the ground
                h = min(h, (LAKE - 3) if g < LAKE + 0.6 else g - PLINTH)
            pts.append(add(e, n, h))
        F.append((pts, wk))
        nw += 1
print(nw, "wall faces")

# ---------- eaves: on roof edges that are level and have a drop outside them
ne = 0
for r in roofs:
    n, c = plane(r)
    if n[2] < 0.3:
        continue
    q = Polygon([p[:2] for p in r])
    if not q.is_valid or q.area < 0.5:
        continue
    for j in range(len(r)):
        a, b = r[j], r[(j + 1) % len(r)]
        L = math.dist(a[:2], b[:2])
        if L < 0.6 or abs(a[2] - b[2]) > 0.25:
            continue
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if q.contains(Point(mid[0] + nx * 0.1, mid[1] + ny * 0.1)):
            nx, ny = -nx, -ny
        hout = roof_at(mid[0] + nx * 0.8, mid[1] + ny * 0.8)
        ha, hb = a[2], b[2]
        if hout is not None and hout > min(ha, hb) - 1.0:
            continue  # another roof goes on here: no eave
        slope = math.hypot(n[0], n[1]) / n[2]  # the plane falls this much per metre, outwards
        if slope > 2.5:
            continue
        dz = max(0.12, slope * OV)
        pa, pb = (a[0] + nx * OV, a[1] + ny * OV), (b[0] + nx * OV, b[1] + ny * OV)
        F.append(([add(*a[:2], ha), add(*pa, ha - dz), add(*pb, hb - dz), add(*b[:2], hb)], 4))
        F.append(
            (
                [
                    add(*a[:2], ha - 0.22),
                    add(*b[:2], hb - 0.22),
                    add(*pb, hb - dz - 0.12),
                    add(*pa, ha - dz - 0.12),
                ],
                5,
            )
        )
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
        ne += 1
print(ne, "eaves")


def box(a, b, nx, ny, z0, z1, depth, kind, out=0.0):
    """A block along a-b, from `out` metres outside the wall to `depth` inside, between heights z0 and z1."""
    o = [(a[0] + nx * out, a[1] + ny * out), (b[0] + nx * out, b[1] + ny * out)]
    i_ = [(a[0] - nx * depth, a[1] - ny * depth), (b[0] - nx * depth, b[1] - ny * depth)]
    q = lambda p, zz: add(p[0], p[1], zz)
    F.append(([q(o[0], z0), q(o[1], z0), q(o[1], z1), q(o[0], z1)], kind))
    F.append(([q(i_[1], z0), q(i_[0], z0), q(i_[0], z1), q(i_[1], z1)], kind))
    F.append(([q(o[0], z1), q(o[1], z1), q(i_[1], z1), q(i_[0], z1)], kind))
    F.append(([q(i_[0], z0), q(o[0], z0), q(o[0], z1), q(i_[0], z1)], kind))
    F.append(([q(o[1], z0), q(i_[1], z0), q(i_[1], z1), q(o[1], z1)], kind))


def outward(rg_poly, a, b):
    L = math.dist(a, b)
    nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
    if rg_poly.contains(Point((a[0] + b[0]) / 2 + nx * 0.3, (a[1] + b[1]) / 2 + ny * 0.3)):
        nx, ny = -nx, -ny
    return nx, ny


# ---------- machicolations (only when asked): under the eaves of the outline's tall stretches
if S.get("machicolations"):
    ng = 0
    for p in parts:
        cs = list(p.exterior.simplify(0.4).coords)
        for j in range(len(cs) - 1):
            a, b = cs[j], cs[j + 1]
            L = math.dist(a, b)
            if L < 1.0:
                continue
            nx, ny = outward(p, a, b)
            hs = [roof_at(x - nx * 0.4, y - ny * 0.4) for x, y in (a, b)]
            if (
                None in hs
                or min(hs) - samp(dtm, (a[0] + b[0]) / 2 + nx * 3, (a[1] + b[1]) / 2 + ny * 3) < 12
            ):
                continue
            zt = min(hs) - 0.5
            zb = zt - 1.1
            box(a, b, nx, ny, zb, zt, 0.05, 1, out=0.5)
            F.append(
                (
                    [
                        add(a[0] + nx * 0.5, a[1] + ny * 0.5, zb - 0.01),
                        add(b[0] + nx * 0.5, b[1] + ny * 0.5, zb - 0.01),
                        add(*b, zb - 0.01),
                        add(*a, zb - 0.01),
                    ],
                    5,
                )
            )
            ng += 1
    print(ng, "machicolation runs")

# ---------- windows: regular rows on every outer and courtyard wall, each with a stone surround, a sill and a cross
# mullion; on rendered (plaster) castles, stone quoins on the outer corners. The stone parts are kind FRAME (set below).
FRAME = -1
rng = np.random.default_rng(3)
nwin = 0
PLASTER = S.get("walls") == "plaster"


def along(a, b, nx, ny, u0, u1, z0, z1, out, depth=0.03, kind=None):
    """A block on the wall a-b: from u0 to u1 metres along it, z0 to z1 high, standing `out` metres proud."""
    L = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    box(
        (a[0] + ux * u0, a[1] + uy * u0),
        (a[0] + ux * u1, a[1] + uy * u1),
        nx,
        ny,
        z0,
        z1,
        depth,
        FRAME if kind is None else kind,
        out=out,
    )


# villages: which house a point of wall belongs to (shutter colour), which walls face a street (doors, shop windows)
from shapely.strtree import STRtree

FPS = [
    unary_union([Polygon([q[:2] for q in r]).buffer(0) for r in b["roofs"] if len(r) >= 3])
    for b in L2["buildings"]
]
FTREE = STRtree(FPS)


def house(px, py):
    for i in FTREE.query(Point(px, py).buffer(0.8)):
        if FPS[i].distance(Point(px, py)) < 0.8:
            return i
    return None


def facing_street(mx, my, nx, ny):
    # another house's wall within 3-30 m straight out: a street or a square between them
    for d in np.arange(3, 30.1, 1.0):
        if roof_at(mx + nx * d, my + ny * d) is not None:
            return d
    return None


SIGNS: list[dict[str, Any]] = [sg for sg in S.get("signs", []) if sg.get("lv")]
sign_at = []  # (segment end points, u along it, sign)
signs_out: list[dict[str, Any]] = []
if AREA:
    for sg in SIGNS:  # the street wall of the house at that address
        P0 = Point(*sg["lv"])
        best = None
        for p in parts:
            for rg in [p.exterior]:
                cs = list(rg.simplify(0.3).coords)
                for j in range(len(cs) - 1):
                    a, b = cs[j], cs[j + 1]
                    L = math.dist(a, b)
                    if L < 2.5:
                        continue
                    seg = LineString([a, b])
                    d = seg.distance(P0)
                    if d > 18:
                        continue
                    nx, ny = outward(p, a, b)
                    u = seg.project(P0)
                    u = min(max(u, 1.2), L - 1.2)
                    mx, my = a[0] + (b[0] - a[0]) * u / L, a[1] + (b[1] - a[1]) * u / L
                    st = facing_street(mx, my, nx, ny)
                    score = d + (0 if st else 12)
                    if best is None or score < best[0]:
                        best = (score, a, b, u, nx, ny, mx, my)
        if best:
            _, a, b, u, nx, ny, mx, my = best
            sign_at.append((a, b, u, sg))
            g = samp(dtm, mx + nx * 1.5, my + ny * 1.5)
            signs_out.append(dict(text=sg["text"], lv=[mx, my], n=[nx, ny], h=g + 3.2))

ndoor = nshop = 0
for p in parts:
    for rg in [p.exterior, *p.interiors]:
        cs = list(rg.simplify(0.3).coords)
        for j in range(len(cs) - 1):
            a, b = cs[j], cs[j + 1]
            L = math.dist(a, b)
            if L < 2.2:
                continue
            nx, ny = outward(p, a, b)
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            n = max(1, int((L - 2.0) / 2.9) + 1)
            us = (
                [L / 2]
                if n == 1
                else list(
                    np.linspace(
                        1.0 + (L - 2.0 - 2.9 * (n - 1)) / 2,
                        L - 1.0 - (L - 2.0 - 2.9 * (n - 1)) / 2,
                        n,
                    )
                )
            )
            cols = []
            for u in us:
                px, py = a[0] + ux * u, a[1] + uy * u
                h = roof_at(px - nx * 0.4, py - ny * 0.4)
                if h is None:
                    continue
                hn = roof_at(px + nx * 1.0, py + ny * 1.0)
                g = samp(dtm, px + nx * 0.8, py + ny * 0.8)
                cols.append(
                    (
                        u,
                        h,
                        max(LAKE, g, hn if hn is not None else -1e9)
                        + (4.0 if g < LAKE + 0.6 else 0.0),
                    )
                )
            if not cols or S.get("roof") == "model":
                continue  # a ruin has no windows left
            low = max(c[2] for c in cols)  # one floor line along the whole wall
            if AREA:
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                street = (
                    facing_street(mx, my, nx, ny) is not None
                    and low - samp(dtm, mx + nx * 2, my + ny * 2) < 1.5
                )
                hi_ = house(mx - nx * 0.5, my - ny * 0.5)
                hseed = bhash(L2["buildings"][hi_]["uuid"]) if hi_ is not None else 0
                shut = (
                    -(200 + hseed // 7 % len(SHUTTERS)) if hseed % 3 else None
                )  # two houses in three have shutters
                su = [s_[2] for s_ in sign_at if s_[0] == a and s_[1] == b]
                door_u = (
                    min((c[0] for c in cols), key=lambda u_: abs(u_ - (su[0] if su else L / 2)))
                    if street and L > 3.5
                    else None
                )
            for u, h, _ in cols:
                if not AREA and rng.random() < 0.12:
                    continue  # a blind column now and then
                if AREA and street:  # street side, ground floor: a door, else shop windows
                    g0 = low
                    if u == door_u:
                        along(
                            a, b, nx, ny, u - 0.55, u + 0.55, g0 - 0.3, g0 + 2.3, 0.06, kind=6
                        )  # the door
                        along(
                            a, b, nx, ny, u - 0.72, u + 0.72, g0 + 2.3, g0 + 2.5, 0.1
                        )  # its lintel
                        along(a, b, nx, ny, u - 0.72, u - 0.55, g0 - 0.3, g0 + 2.3, 0.1)
                        along(a, b, nx, ny, u + 0.55, u + 0.72, g0 - 0.3, g0 + 2.3, 0.1)
                        ndoor += 1
                    elif rng.random() < 0.65:
                        cxp, cyp = a[0] + ux * u + nx * 0.02, a[1] + uy * u + ny * 0.02
                        F.append(
                            (
                                [
                                    add(cxp - ux * 0.8, cyp - uy * 0.8, g0 + 0.5),
                                    add(cxp + ux * 0.8, cyp + uy * 0.8, g0 + 0.5),
                                    add(cxp + ux * 0.8, cyp + uy * 0.8, g0 + 2.3),
                                    add(cxp - ux * 0.8, cyp - uy * 0.8, g0 + 2.3),
                                ],
                                3,
                            )
                        )
                        along(a, b, nx, ny, u - 0.95, u + 0.95, g0 + 2.3, g0 + 2.5, 0.08)
                        along(a, b, nx, ny, u - 0.95, u + 0.95, g0 + 0.3, g0 + 0.5, 0.12)
                        nshop += 1
                for k, zs in enumerate(
                    np.arange(low + 1.1, h - 2.4, 3.3)
                ):  # sill heights, floor by floor
                    if AREA and street and k == 0:
                        continue  # the shop floor is done
                    ww, wh = (
                        ((0.7, 0.9) if k == 0 else (0.9, 1.5)) if not AREA else (0.8, 1.3)
                    )  # castles: small, barred-looking windows at the bottom
                    if (not AREA and k == 0 and rng.random() < 0.45) or rng.random() < 0.07:
                        continue
                    zt = zs + wh
                    if zt > h - 0.9:
                        continue
                    cxp, cyp = a[0] + ux * u + nx * 0.02, a[1] + uy * u + ny * 0.02
                    F.append(
                        (
                            [
                                add(cxp - ux * ww / 2, cyp - uy * ww / 2, zs),
                                add(cxp + ux * ww / 2, cyp + uy * ww / 2, zs),
                                add(cxp + ux * ww / 2, cyp + uy * ww / 2, zt),
                                add(cxp - ux * ww / 2, cyp - uy * ww / 2, zt),
                            ],
                            3,
                        )
                    )
                    fw = 0.13
                    if AREA:  # village windows: white frame, sill, cross, shutters
                        along(a, b, nx, ny, u - ww / 2 - 0.1, u + ww / 2 + 0.1, zt, zt + 0.1, 0.05)
                        along(
                            a, b, nx, ny, u - ww / 2 - 0.14, u + ww / 2 + 0.14, zs - 0.08, zs, 0.12
                        )
                        along(a, b, nx, ny, u - 0.03, u + 0.03, zs, zt, 0.03)
                        along(
                            a,
                            b,
                            nx,
                            ny,
                            u - ww / 2,
                            u + ww / 2,
                            zs + wh * 0.6,
                            zs + wh * 0.6 + 0.06,
                            0.03,
                        )
                        if shut is not None:
                            along(
                                a,
                                b,
                                nx,
                                ny,
                                u - ww - 0.1,
                                u - ww / 2 - 0.1,
                                zs,
                                zt,
                                0.05,
                                kind=shut,
                            )
                            along(
                                a,
                                b,
                                nx,
                                ny,
                                u + ww / 2 + 0.1,
                                u + ww + 0.1,
                                zs,
                                zt,
                                0.05,
                                kind=shut,
                            )
                        nwin += 1
                        continue
                    along(
                        a, b, nx, ny, u - ww / 2 - fw, u + ww / 2 + fw, zt, zt + fw, 0.07
                    )  # lintel
                    along(a, b, nx, ny, u - ww / 2 - fw, u - ww / 2, zs, zt, 0.07)  # jambs
                    along(a, b, nx, ny, u + ww / 2, u + ww / 2 + fw, zs, zt, 0.07)
                    along(
                        a, b, nx, ny, u - ww / 2 - 0.18, u + ww / 2 + 0.18, zs - 0.11, zs, 0.15
                    )  # sill
                    if k > 0:
                        along(a, b, nx, ny, u - 0.035, u + 0.035, zs, zt, 0.045)  # cross mullion
                        along(
                            a,
                            b,
                            nx,
                            ny,
                            u - ww / 2,
                            u + ww / 2,
                            zs + wh * 0.62,
                            zs + wh * 0.62 + 0.07,
                            0.045,
                        )
                    nwin += 1
print(nwin, "windows" + (f", {ndoor} doors, {nshop} shop windows" if AREA else ""))

if PLASTER and not AREA:  # quoins on the outer corners
    nq = 0
    for p in parts:
        cs = list(p.exterior.simplify(0.3).coords)[:-1]
        m = len(cs)
        for j in range(m):
            pa, c, pb = cs[j - 1], cs[j], cs[(j + 1) % m]
            v1 = np.subtract(c, pa)
            v2 = np.subtract(pb, c)
            if min(np.linalg.norm(v1), np.linalg.norm(v2)) < 2.0:
                continue
            turn = math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1 @ v2))
            mid = (
                c[0] - (v1[0] / np.linalg.norm(v1) - v2[0] / np.linalg.norm(v2)) * 0.3,
                c[1] - (v1[1] / np.linalg.norm(v1) - v2[1] / np.linalg.norm(v2)) * 0.3,
            )
            if abs(turn) < 35 or not p.contains(Point(mid)):
                continue  # an outer corner: the point just inside it is in
            h = roof_at(*mid)
            if h is None:
                continue
            g = samp(dtm, c[0] - (mid[0] - c[0]) * 3, c[1] - (mid[1] - c[1]) * 3)
            for side, (s0, s1) in enumerate(
                ((c, pa), (c, pb))
            ):  # each face, from the corner along the wall
                nx_, ny_ = outward(p, s0, s1)
                for i_, zb in enumerate(np.arange(max(g, LAKE) - 0.5, h - 0.9, 0.52)):
                    w_ = 0.72 if (i_ + side) % 2 == 0 else 0.42
                    along(s0, s1, nx_, ny_, 0, w_, zb, zb + 0.48, 0.035, depth=0.02)
                    nq += 1
    print(nq, "quoin stones")

# ---------- chimneys: small blobs where the survey stands well above the model's roof
over = np.nan_to_num(z - roof_z, nan=0)
blobs, nb_ = ndi.label(over > 1.0)
nch = 0
for j in range(1, nb_ + 1):
    m = blobs == j
    cnt = int(m.sum())
    if cnt > 6 or over[m].max() < 1.8:
        continue
    ring = ndi.binary_dilation(m, iterations=2) & ~ndi.binary_dilation(m)
    if np.nanmax(z[m]) - np.nanmedian(z[ring]) < 1.5:
        continue
    ce_, cn_ = float(EE[m].mean()), float(NN[m].mean())
    if not union.buffer(-0.8).contains(Point(ce_, cn_)):
        continue
    base = float(np.nanmin(roof_z[m])) - 0.3
    topz = float(np.nanmax(z[m])) + 0.2
    w = min(1.0, max(0.6, math.sqrt(cnt) * res * 0.8)) / 2
    box((ce_ - w, cn_), (ce_ + w, cn_), 0, 1, base, topz, w, 1, out=w)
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
    )
    nch += 1
print(nch, "chimneys")

# ---------- covered wooden bridges (site.json "bridges", as in fit.py)
for BR in S.get("bridges", []):
    (ax, ay), (bx, by) = BR["a"], BR["b"]
    L = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    nx, ny = -uy, ux
    P_ = lambda t, o: (ax + ux * t + nx * o, ay + uy * t + ny * o)
    hw = BR["half"] + 0.35
    for side in (1, -1):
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
    )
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
    box(P_(0, -1.7), P_(L, -1.7), nx, ny, BR["deck"] - 0.35, BR["deck"], -1.7 + 0, 6, out=3.4)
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
        )
        for t in np.arange(0, L + 0.01, L / 6):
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
    for t in [L * 0.45] if BR.get("pier", True) else []:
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

# ---------- signs (site.json "signs"): an iron bracket from the wall and a painted board hanging from it, both sides lettered
SIGN_GEO: list[dict[str, Any]] = []


def sign_png(text, path):
    from PIL import Image, ImageDraw, ImageFont

    font = None
    for f in (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "C:/Windows/Fonts/georgiab.ttf",
    ):
        if os.path.exists(f):
            font = ImageFont.truetype(f, 92)
            break
    font = font or ImageFont.load_default(size=92)
    W_, H_ = 1024, 320
    im = Image.new("RGB", (W_, H_), (34, 30, 28))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, W_ - 11, H_ - 11], outline=(176, 150, 96), width=8)
    tw = d.textlength(text, font=font)
    sc = min(1.0, (W_ - 90) / tw)
    if sc < 1 and isinstance(font, ImageFont.FreeTypeFont):
        font = font.font_variant(size=int(92 * sc))
    bb = d.textbbox((0, 0), text, font=font)
    d.text(
        ((W_ - (bb[2] - bb[0])) / 2 - bb[0], (H_ - (bb[3] - bb[1])) / 2 - bb[1]),
        text,
        font=font,
        fill=(222, 196, 128),
    )
    im.save(path, quality=92)


for i, sg in enumerate(signs_out):
    (mx, my), (nx, ny) = sg["lv"], sg["n"]
    h0 = sg["h"]
    bw, bh = max(1.1, 0.085 * len(sg["text"])), 0.42
    box(
        (mx - ny * 0.03, my + nx * 0.03),
        (mx + ny * 0.03, my - nx * 0.03),
        nx,
        ny,
        h0 + bh + 0.12,
        h0 + bh + 0.18,
        -0.0,
        5,
        out=bw + 0.45,
    )  # bracket
    a0 = (mx + nx * 0.35, my + ny * 0.35)
    a1 = (mx + nx * (0.35 + bw), my + ny * (0.35 + bw))
    for t in (0.1, 0.9):  # the two rods it hangs from
        px, py = a0[0] + (a1[0] - a0[0]) * t, a0[1] + (a1[1] - a0[1]) * t
        box((px - 0.015, py), (px + 0.015, py), 0, 1, h0 + bh, h0 + bh + 0.13, 0.015, 5, out=0.015)
    kind = -(300 + i)
    px_, py_ = -ny * 0.015, nx * 0.015  # the two faces of the board, 3 cm apart
    F.append(
        (
            [
                add(a0[0] + px_, a0[1] + py_, h0),
                add(a1[0] + px_, a1[1] + py_, h0),
                add(a1[0] + px_, a1[1] + py_, h0 + bh),
                add(a0[0] + px_, a0[1] + py_, h0 + bh),
            ][::-1],
            kind,
        )
    )
    F.append(
        (
            [
                add(a0[0] - px_, a0[1] - py_, h0),
                add(a1[0] - px_, a1[1] - py_, h0),
                add(a1[0] - px_, a1[1] - py_, h0 + bh),
                add(a0[0] - px_, a0[1] - py_, h0 + bh),
            ],
            kind,
        )
    )
    png = os.path.abspath(f"sign_{i}.jpg")
    sign_png(sg["text"], png)
    SIGN_GEO.append(dict(png=png, o=[a0[0], a0[1], h0], u=[a1[0] - a0[0], a1[1] - a0[1]], h=bh))
    print("sign", sg["text"])

# ---------- a flag on the highest point of the roofs (the keep's spire, as a rule)
flag = FLAGS.get(S.get("flag", "swiss"))
colours = []
kp = max((p for r in roofs for p in r), key=lambda p: p[2])
kh = kp[2]
if flag:
    box((kp[0] - 0.06, kp[1]), (kp[0] + 0.06, kp[1]), 0, 1, kh - 0.5, kh + 6.0, 0.06, 3, out=0.06)
    fx, fy = kp[0] + 0.06, kp[1]
    fw, fh = (1.8, 1.8) if S.get("flag") == "swiss" else (2.4, 1.6)
    ft = kh + 5.8
    for li, (u0, v0, u1, v1, col) in enumerate(flag):
        if col not in colours:
            colours.append(col)
        kind = 7 + colours.index(col)
        off = 0.01 * li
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
print(f"{S.get('flag', 'swiss')} flag at {kh:.1f} m" if flag else "no flag")
FRAME = 7 + len(colours)  # stone surrounds and quoins: after the flag colours
NT = len(TINTS) if AREA else 0  # then a village's wall colours and shutter colours
NS = len(SHUTTERS) if AREA else 0  # then shutters, then signs
F = [
    (
        f,
        FRAME
        if k == -1
        else (
            FRAME + 1 + (-k - 100)
            if -200 < k <= -100
            else (
                FRAME + 1 + NT + (-k - 200)
                if -300 < k <= -200
                else (FRAME + 1 + NT + NS + (-k - 300) if k <= -300 else k)
            )
        ),
    )
    for f, k in F
]

# ---------- courtyards at ground level (a village's squares and streets are the game's ground, with the aerial photo)
for p in [] if AREA else parts:
    for hole in p.interiors:
        poly = Polygon(hole).buffer(0.3)
        for tr in constrained_delaunay_triangles(poly.simplify(0.1)).geoms:
            F.append(
                ([add(e, n, samp(dtm, e, n) + 0.05) for e, n in list(tr.exterior.coords)[:3]], 2)
            )

# ---------- out, in the same form as fit.py's
V = np.array(V)
TL = Transformer.from_crs(2056, 4326, always_xy=True)
lon, lat = TL.transform(V[:, 0], V[:, 1])
gx = (np.array(lon) - 6.55) * 76600
gz = -(np.array(lat) - 46.40) * 111200
RJ = os.path.join(ROOT, "data", "realistic.json")
if os.path.exists(RJ) and S["slug"] in json.load(open(RJ)):
    ox, oz = json.load(open(RJ))[S["slug"]]["origin"]
else:
    ox, oz = float(gx.mean()), float(gz.mean())
game_signs = []
for sg in signs_out:  # in the game's frame: position, height, the wall's normal
    (mx, my), (nx, ny) = sg["lv"], sg["n"]
    (lo, la), (lo2, la2) = TL.transform(mx, my), TL.transform(mx + nx, my + ny)
    x0_, z0_ = (lo - 6.55) * 76600, -(la - 46.40) * 111200
    x1_, z1_ = (lo2 - 6.55) * 76600, -(la2 - 46.40) * 111200
    game_signs.append(
        dict(
            text=sg["text"],
            x=round(x0_, 2),
            z=round(z0_, 2),
            y=round(sg["h"] - LAKE, 2),
            nx=round(x1_ - x0_, 3),
            nz=round(z1_ - z0_, 3),
        )
    )
for sg in SIGN_GEO:  # the boards in build.py's frame (game metres, y north)
    (lo, la), (lo2, la2) = (
        TL.transform(sg["o"][0], sg["o"][1]),
        TL.transform(sg["o"][0] + sg["u"][0], sg["o"][1] + sg["u"][1]),
    )
    p0 = ((lo - 6.55) * 76600 - ox, (la - 46.40) * 111200 + oz)
    p1 = ((lo2 - 6.55) * 76600 - ox, (la2 - 46.40) * 111200 + oz)
    sg.update(bo=[p0[0], p0[1], sg["o"][2] - LAKE], bu=[p1[0] - p0[0], p1[1] - p0[1]])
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
        frame=FRAME,
        tints=[list(t) for t in TINTS] if AREA else [],
        shutters=[list(t) for t in SHUTTERS] if AREA else [],
        signs=game_signs,
        sign_geo=SIGN_GEO,
        source=L2["source"],
    ),
    open("mesh.json", "w"),
)
print(len(V), "vertices", len(F), "faces")

o = cv2.imread("ortho_aligned.jpg")
assert o is not None, "ortho_aligned.jpg is missing"
hsv = cv2.cvtColor(o, cv2.COLOR_BGR2HSV).astype(np.float32)
hsv[..., 1] = np.clip(hsv[..., 1] * 1.6 + 10, 0, 255)
hsv[..., 2] *= 0.82
o2 = cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
o2[..., 2] *= 1.06
o2[..., 0] *= 0.86
o2 = np.clip(o2, 0, 255).astype(np.uint8)
if max(o2.shape[:2]) > 4096:
    o2 = cv2.resize(
        o2,
        None,
        fx=4096 / max(o2.shape[:2]),
        fy=4096 / max(o2.shape[:2]),
        interpolation=cv2.INTER_AREA,
    )  # a village: keep the glb small
cv2.imwrite("ortho_roof.jpg", o2, [cv2.IMWRITE_JPEG_QUALITY, 88])
