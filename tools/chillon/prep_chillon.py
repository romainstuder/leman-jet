# Château de Chillon: geometry from swisstopo. Every building part of the castle (swissTLM3D outlines) gets crisp walls
# along its outline and a roof that is the real LiDAR surface (swissSURFACE3D, 0.5 m) clipped to the outline, so towers,
# cones, ridges and crenels come from the survey; courtyards are floored at ground level (swissALTI3D).
import json
import math
import pickle
from typing import Any

import cv2
import numpy as np
from pyproj import Transformer
from scipy.spatial import Delaunay
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep

B = json.load(open("box.json"))
top = np.load("top.npy")
dtm = np.load("dtm.npy")
H, W = top.shape
res = 0.5
parts = [p for p, *_ in pickle.load(open("parts.pkl", "rb"))]
LAKE = 372.0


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


V: Any = []
F = []  # vertices (e, n, h), faces (indices, kind) kind: 0 roof, 1 wall, 2 floor


def add(e, n, h):
    V.append((e, n, h))
    return len(V) - 1


def surface(poly, src, kind, inset=0.35, step=0.5):
    """Triangulated surface over a polygon (with holes) from a height grid, plus its boundary vertices."""
    inner = prep(poly.buffer(-inset))
    b0, b1, b2, b3 = poly.bounds
    pts, hs = [], []
    for r in range(int((B["n1"] - b3) / res) - 1, int((B["n1"] - b1) / res) + 2):
        for c in range(int((b0 - B["e0"]) / res) - 1, int((b2 - B["e0"]) / res) + 2):
            e, n = B["e0"] + (c + 0.5) * res, B["n1"] - (r + 0.5) * res
            if inner.contains(Point(e, n)):
                pts.append((e, n))
                hs.append(float(src[r, c]))
    rings = [poly.exterior, *poly.interiors]
    bnd = []
    for ring in rings:
        L = ring.length
        ids = []
        for k in range(max(4, int(L / step))):
            p = ring.interpolate(k * L / max(4, int(L / step)))
            pts.append((p.x, p.y))
            hs.append(None)
            ids.append(len(pts) - 1)
        bnd.append(ids)
    P = np.array(pts)
    tri = Delaunay(P)
    return P, hs, [t for t in tri.simplices if poly.contains(Point(P[t].mean(0)))], bnd


def edge_heights(P, ids, poly, src, inside=0.8):
    """Wall-top heights along a ring: the surface just inside, smoothed along the ring so it does not drip."""
    hs = []
    for i in ids:
        e, n = P[i]
        best = None
        for a in range(0, 360, 30):
            q = (e + inside * math.cos(math.radians(a)), n + inside * math.sin(math.radians(a)))
            if poly.contains(Point(q)):
                hv = samp(src, *q)
                best = hv if best is None else max(best, hv)
        hs.append(best if best is not None else samp(src, e, n))
    hs = np.array(hs)
    k = 3
    pad = np.r_[hs[-k:], hs, hs[:k]]
    return np.array([np.median(pad[i : i + 2 * k + 1]) for i in range(len(hs))])


union = unary_union([p.buffer(0.05) for p in parts]).buffer(-0.05)
outer = Polygon(union.exterior)
for p in parts:
    P, hs, tris, bnd = surface(p, top, 0)
    for ids in bnd:
        eh = edge_heights(P, ids, p, top)
        for i, h in zip(ids, eh):
            hs[i] = h
    base = {}
    idx = [add(P[i][0], P[i][1], hs[i]) for i in range(len(P))]
    for t in tris:
        F.append(([idx[t[0]], idx[t[1]], idx[t[2]]], 0))
    for (
        ids
    ) in bnd:  # walls: from below the ground (into the lake on the outer side) up to the eaves
        bot = [
            add(
                P[i][0],
                P[i][1],
                min(
                    samp(dtm, *P[i]) - 2.5,
                    LAKE - 3 if not outer.buffer(-1.5).contains(Point(P[i])) else 1e9,
                ),
            )
            for i in ids
        ]
        for k in range(len(ids)):
            j = (k + 1) % len(ids)
            F.append(([bot[k], bot[j], idx[ids[j]], idx[ids[k]]], 1))
# courtyards (the holes of the castle outline) floored at ground level
for hole in union.interiors:
    poly = Polygon(hole).buffer(0.3)
    P, hs, tris, bnd = surface(poly, dtm, 2, inset=0.2, step=1.0)
    for ids in bnd:
        for i in ids:
            hs[i] = samp(dtm, *P[i])
    idx = [add(P[i][0], P[i][1], hs[i] + 0.05) for i in range(len(P))]
    for t in tris:
        F.append(([idx[t[0]], idx[t[1]], idx[t[2]]], 2))
V = np.array(V)
TL = Transformer.from_crs(2056, 4326, always_xy=True)
lon, lat = TL.transform(V[:, 0], V[:, 1])
gx = (np.array(lon) - 6.55) * 76600
gz = -(np.array(lat) - 46.40) * 111200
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
    ),
    open("chillon_mesh2.json", "w"),
)
print(len(V), "vertices", len(F), "faces", "origin", round(ox, 1), round(oz, 1))
