"""Château de Chillon, step 2: the castle's outline from the survey: where the surface stands 3 m above the ground, near swisstopo's outlines.
swissTLM3D's outlines sit up to 2.5 m off the surveyed walls in places, so walls and roofs both follow this one. Writes outline_dsm.pkl. Run in the build folder after fetch_chillon.py."""
import json, pickle, numpy as np, cv2
import rasterio.features, rasterio.transform
from shapely.geometry import shape, Polygon
from shapely.ops import unary_union
B = json.load(open('box.json')); top = np.load('top.npy'); dtm = np.load('dtm.npy'); H, W = top.shape; res = .25
parts = [p for p, *_ in pickle.load(open('parts.pkl', 'rb'))]
tlm = unary_union([p.buffer(.05) for p in parts]).buffer(-.05)
hi = ((np.nan_to_num(top, nan=0) - np.maximum(dtm, 372)) > 3).astype(np.uint8)
hi = cv2.resize(hi, (W * 2, H * 2), interpolation=cv2.INTER_LINEAR)               # 0.25 m
rs = rasterio.transform.from_origin(B['e0'], B['n1'], res, res)
near = rasterio.features.geometry_mask([tlm.buffer(4)], hi.shape, rs, invert=True)
k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
m = cv2.morphologyEx(cv2.morphologyEx(((hi > 0) & near).astype(np.uint8), cv2.MORPH_OPEN, k), cv2.MORPH_CLOSE, k)
polys = [shape(g) for g, v in rasterio.features.shapes(m, mask=m > 0, transform=rs)]
u = unary_union(polys).buffer(0)
u = unary_union([g for g in (u.geoms if hasattr(u, 'geoms') else [u]) if g.area > 20])
def clean(g):
    g = g.simplify(.7)                                                          # straight walls, not pixel steps
    return Polygon(g.exterior, [r for r in g.interiors if Polygon(r).area > 6])
u = unary_union([clean(g) for g in (u.geoms if hasattr(u, 'geoms') else [u])])
pickle.dump(u, open('outline_dsm.pkl', 'wb'))
print(f'outline {u.area:.0f} m² (swisstopo {tlm.area:.0f} m²), {len(getattr(u, "geoms", [u]))} pieces, overlap {u.intersection(tlm).area / u.union(tlm).area:.2f}')
