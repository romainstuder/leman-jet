"""Castle tool, step 2: the castle's outline, from the survey: where the surface stands 3 m above the ground.

Takes every built-up blob that reaches within `core` metres of the castle's point (from the place search, or given),
cut to `radius` metres round it, so neighbouring houses of a town stay out. swissTLM3D's building outlines can sit
metres off the surveyed walls, so walls and roofs both follow this one. Writes outline.pkl.
"""

import json
import pickle

import cv2
import numpy as np
import rasterio.features
import rasterio.transform
from common import DATUM, site
from shapely.geometry import Point, Polygon, shape
from shapely.ops import unary_union

S = site()
B = json.load(open("box.json"))
top = np.load("top.npy")
dtm = np.load("dtm.npy")
H, W = top.shape
hi = ((top - np.maximum(dtm, DATUM)) > 3).astype(np.uint8)
hi = cv2.resize(hi, (W * 2, H * 2), interpolation=cv2.INTER_LINEAR)  # 0.25 m
rs = rasterio.transform.from_origin(B["e0"], B["n1"], 0.25, 0.25)
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
m = cv2.morphologyEx(cv2.morphologyEx(hi, cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
c = Point(*S["centre"])
area = c.buffer(S["radius"])
blobs = [shape(g) for g, v in rasterio.features.shapes(m, mask=m > 0, transform=rs)]
keep = [b for b in blobs if b.distance(c) <= S["core"] and b.area > 20]
if not keep:
    # the point is often the middle of the castle's grounds: take the most massive building within the radius
    rs5 = rasterio.transform.from_origin(B["e0"], B["n1"], 0.5, 0.5)
    rise = top - dtm

    def mass(b):
        return b.area * float(
            rise[rasterio.features.geometry_mask([b], (H, W), rs5, invert=True)].mean()
        )

    near = [b for b in blobs if b.distance(c) <= S["radius"] and b.area > 80]
    if not near:
        raise SystemExit(
            f"no building within {S['radius']} m of the point: give --lonlat, or a larger --radius"
        )
    main_b = max(near, key=mass)
    keep = [b for b in blobs if b.distance(main_b) <= 2 and b.area > 20]
    print(
        f"no building at the point: taking the most massive one, {main_b.distance(c):.0f} m away ({main_b.area:.0f} m²)"
    )
u = unary_union(keep).intersection(area).buffer(0)
u = unary_union([g for g in (u.geoms if hasattr(u, "geoms") else [u]) if g.area > 20])


def clean(g):
    g = g.simplify(0.7)  # straight walls, not pixel steps
    return Polygon(g.exterior, [r for r in g.interiors if Polygon(r).area > 6])


parts = [clean(g) for g in (u.geoms if hasattr(u, "geoms") else [u])]
parts = [p for p in parts if p.is_valid and p.area > 20]
u = unary_union(parts)
pickle.dump(u, open("outline.pkl", "wb"))
print(
    f"outline {u.area:.0f} m² in {len(parts)} piece(s), {sum(len(p.interiors) for p in parts)} courtyard(s)"
)
