"""Château de Chillon: the list of walls that can get a photo, for the marking page (mark.html).

Every straight run of the castle's outline (outline_dsm.py: from the survey; swissTLM3D's if that is missing) is a wall. Its bottom is whatever is a few metres outside it in the
surface model (ground, lake or a lower roof), its top is the roof edge just inside. Run it in the folder where
fetch_chillon.py and fit_chillon.py put their data (box.json, parts.pkl, outline_dsm.pkl, top.npy, chillon_mesh3.json):

    uv run python ../../tools/chillon/walls_plan.py ../../tools/chillon/walls_plan.json
"""

import json
import math
import pickle
import sys

import numpy as np
from pyproj import Transformer
from shapely.geometry import Point

OUT = sys.argv[1] if len(sys.argv) > 1 else "walls_plan.json"
LAKE = 372.0
B = json.load(open("box.json"))
top = np.load("top.npy")
H, W = top.shape
parts = [p for p, *_ in pickle.load(open("parts.pkl", "rb"))]
import os

if os.path.exists("outline_dsm.pkl"):  # the surveyed outline (outline_dsm.py): the model's walls
    u = pickle.load(open("outline_dsm.pkl", "rb"))
    parts = list(u.geoms) if hasattr(u, "geoms") else [u]
ORIGIN = json.load(
    open("chillon_mesh3.json" if os.path.exists("chillon_mesh3.json") else "chillon_mesh2.json")
)["origin"]  # where the game puts the model
TL = Transformer.from_crs(2056, 4326, always_xy=True)


def at(e, n):
    c = int((e - B["e0"]) / 0.5)
    r = int((B["n1"] - n) / 0.5)
    return float(top[r, c]) if 0 <= r < H and 0 <= c < W else LAKE


def game(e, n):  # model coordinates: x east, z south, metres
    lo, la = TL.transform(e, n)
    return [round((lo - 6.55) * 76600 - ORIGIN[0], 3), round(-(la - 46.40) * 111200 - ORIGIN[1], 3)]


ce = sum(p.centroid.x for p in parts) / len(parts)
cn = sum(p.centroid.y for p in parts) / len(parts)
walls = []
for pi, p in enumerate(parts):
    for ring in [p.exterior, *p.interiors]:
        cs = list(ring.coords)[:-1]
        n = len(cs)
        k = 0
        while k < n:  # grow a run while it stays straight (within 8°)
            a = cs[k]
            j = k + 1
            d0 = None
            while j <= n:
                b = cs[j % n]
                ang = math.atan2(b[1] - a[1], b[0] - a[0])
                if d0 is None:
                    d0 = ang
                elif abs((ang - d0 + math.pi) % (2 * math.pi) - math.pi) > math.radians(12):
                    break
                j += 1
            j = max(k + 1, j - 1)
            b = cs[j % n]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L > 2:
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
                if p.contains(Point(mx + nx * 0.4, my + ny * 0.4)):
                    nx, ny = -nx, -ny  # n points out of the part
                tops = [
                    at(a[0] + (b[0] - a[0]) * t - nx * 1.0, a[1] + (b[1] - a[1]) * t - ny * 1.0)
                    for t in np.linspace(0.1, 0.9, 7)
                ]
                # the outlines follow the roof edges, so look 2 to 6 m out, past the overhang, for the lowest ground, water or roof
                bots = [
                    np.median(
                        [
                            at(a[0] + (b[0] - a[0]) * t + nx * o, a[1] + (b[1] - a[1]) * t + ny * o)
                            for t in np.linspace(0.1, 0.9, 7)
                        ]
                    )
                    for o in (2, 3, 4, 5, 6)
                ]
                t_, b_ = float(np.median(tops)), max(LAKE, float(min(bots)))
                if t_ - b_ > 1.5:  # a wall you can see (not a shared edge under one roof)
                    # facing the wall from outside you look along -n; your left hand is on the side of (ny, -nx)
                    run = [
                        cs[i % n] for i in range(k, j + 1)
                    ]  # the outline between the ends (walls bow a little)
                    if (b[0] - a[0]) * ny - (b[1] - a[1]) * nx > 0:
                        left, right, run = b, a, run[::-1]
                    else:
                        left, right = a, b
                    walls.append(
                        dict(
                            id=len(walls),
                            part=pi,
                            left=[round(left[0] - ce, 2), round(left[1] - cn, 2)],
                            right=[round(right[0] - ce, 2), round(right[1] - cn, 2)],
                            n=[round(nx, 4), round(ny, 4)],
                            gleft=game(*left),
                            gright=game(*right),
                            gpts=[game(*q) for q in run],
                            pts=[[round(q[0] - ce, 2), round(q[1] - cn, 2)] for q in run],
                            len=round(L, 2),
                            bot=round(b_ - LAKE, 2),
                            top=round(t_ - LAKE, 2),
                        )
                    )
            k = j
outl = [[[round(x - ce, 2), round(y - cn, 2)] for x, y in p.exterior.coords] for p in parts]
TO = Transformer.from_crs(4326, 2056, always_xy=True)
lon0, lat0 = TL.transform(ce, cn)
d = 1e-3  # lon/lat to plan metres, linear near the castle (for the page)
e1, n1 = TO.transform(lon0 + d, lat0)
e2, n2 = TO.transform(lon0, lat0 + d)
geo = dict(
    lon=lon0, lat=lat0, ex=(e1 - ce) / d, ey=(e2 - ce) / d, nx=(n1 - cn) / d, ny=(n2 - cn) / d
)
json.dump(
    dict(centre_lv95=[round(ce, 2), round(cn, 2)], origin=ORIGIN, geo=geo, parts=outl, walls=walls),
    open(OUT, "w"),
    separators=(",", ":"),
)
print(len(walls), "walls ->", OUT)
