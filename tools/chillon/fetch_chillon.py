# Château de Chillon, step 1: swisstopo data for a 220 m × 180 m box round the castle, the castle's building parts, and
# what each part measures (ridge, eaves, ground). Writes box.json, dsm.npy, dtm.npy, ortho.jpg, ortho_aligned.jpg, top.npy,
# castle.pkl, parts.pkl in the current folder. Then: prep_chillon.py, build_chillon.py (see README.md).
#   uv run python fetch_chillon.py ../../maps/extracted/swisstopo_riviera.geojson
import json
import math
import pickle
import sys

import cv2
import numpy as np
import rasterio
import rasterio.windows
import requests
from pyproj import Transformer
from rasterio.enums import Resampling
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

TO = Transformer.from_crs(4326, 2056, always_xy=True)
TL = Transformer.from_crs(2056, 4326, always_xy=True)
E, N = TO.transform(6.92745, 46.41419)
e0, n0, e1, n1 = E - 110, N - 90, E + 110, N + 90
lo0, la0 = TL.transform(e0, n0)
lo1, la1 = TL.transform(e1, n1)


def mosaic(coll, res, pattern):
    d = requests.get(
        f"https://data.geo.admin.ch/api/stac/v1/collections/{coll}/items?bbox={lo0},{la0},{lo1},{la1}&limit=50",
        timeout=60,
    )
    d.raise_for_status()
    d = d.json()
    best = {}
    for f in d["features"]:
        yr, key = f["id"].split("_")[1], f["id"].split("_")[2]
        href = [a["href"] for k, a in f["assets"].items() if pattern in k and k.endswith(".tif")]
        if href and (key not in best or yr > best[key][0]):
            best[key] = (yr, href[0])
    if not best:
        sys.exit(f"{coll}: swisstopo has no sheet here")
    W, H = int((e1 - e0) / res), int((n1 - n0) / res)
    out = None
    for key, (yr, href) in best.items():
        ke, kn = (int(v) * 1000 for v in key.split("-"))
        with rasterio.open("/vsicurl/" + href) as s:
            win = rasterio.windows.from_bounds(
                max(e0, ke), max(n0, kn), min(e1, ke + 1000), min(n1, kn + 1000), s.transform
            )
            a = s.read(
                window=win,
                out_shape=(
                    s.count,
                    int(round(win.height * s.res[0] / res)),
                    int(round(win.width * s.res[0] / res)),
                ),
                resampling=Resampling.bilinear,
            )
        if out is None:
            out = np.full((a.shape[0], H, W), np.nan if a.dtype != np.uint8 else 0, a.dtype)
        c0 = int(round((max(e0, ke) - e0) / res))
        r0 = int(round((n1 - min(n1, kn + 1000)) / res))
        h, w = a.shape[1:]
        out[:, r0 : r0 + h, c0 : c0 + w] = a[:, : min(h, H - r0), : min(w, W - c0)]
    return out


dsm = mosaic("ch.swisstopo.swisssurface3d-raster", 0.5, "_0.5_")[0]
dtm = mosaic("ch.swisstopo.swissalti3d", 0.5, "_0.5_")[0]
img = mosaic("ch.swisstopo.swissimage-dop10", 0.1, "_0.1_").transpose(1, 2, 0)
B = dict(e0=e0, n0=n0, e1=e1, n1=n1)
json.dump(B, open("box.json", "w"))
np.save("dsm.npy", dsm)
np.save("dtm.npy", dtm)
cv2.imwrite("ortho.jpg", cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
H, W = dsm.shape
# the castle's parts in the official outlines
g = json.load(
    open(sys.argv[1] if len(sys.argv) > 1 else "maps/extracted/swisstopo_riviera.geojson")
)
parts = []
for f in g["features"]:
    if f["properties"]["kind"] != "building":
        continue
    p = Polygon([TO.transform(*c[:2]) for c in f["geometry"]["coordinates"][0]]).buffer(0)
    if p.centroid.distance(Point(E, N)) < 75 and p.centroid.x < E + 25:
        parts.append(p)
u = unary_union([p.buffer(0.05) for p in parts]).buffer(-0.05)
pickle.dump(u, open("castle.pkl", "wb"))
# the aerial photo leans (it is not a true orthophoto): shift it onto the surface model by matching their edges
o = cv2.imread("ortho.jpg", 0)
assert o is not None, "ortho.jpg is missing"
o = o.astype(np.float32)
o5 = cv2.resize(o, (W, H), interpolation=cv2.INTER_AREA)


def edges(a):
    a = cv2.GaussianBlur(a, (0, 0), 1)
    return np.hypot(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))


win = np.hanning(H)[:, None] * np.hanning(W)[None, :]
(dx, dy), _ = cv2.phaseCorrelate(
    (edges(np.nan_to_num(dsm - 372).astype(np.float32)) * win).astype(np.float32),
    (edges(o5) * win).astype(np.float32),
)
oc = cv2.imread("ortho.jpg")
assert oc is not None, "ortho.jpg is missing"
oc = cv2.warpAffine(
    oc,
    np.array([[1, 0, -dx * 5], [0, 1, -dy * 5]], np.float32),
    (oc.shape[1], oc.shape[0]),
    borderMode=cv2.BORDER_REPLICATE,
)
cv2.imwrite("ortho_aligned.jpg", oc, [cv2.IMWRITE_JPEG_QUALITY, 92])
print(f"photo shifted {dx * 0.5:.2f} m, {dy * 0.5:.2f} m onto the survey")
# the garden trees come down to the ground; light smoothing of the survey
o5c = cv2.resize(oc, (W, H), interpolation=cv2.INTER_AREA).astype(np.int32)
b, gg, r = o5c[..., 0], o5c[..., 1], o5c[..., 2]
veg = ((2 * gg - r - b) > 18) & (gg > 60)
top = dsm.copy()
top[veg] = dtm[veg]
np.save("top.npy", cv2.medianBlur(top.astype(np.float32), 3))
out = []
for p in parts:
    m = np.zeros((H, W), np.uint8)
    q = p.buffer(-0.6)
    q = q if (not q.is_empty and q.geom_type == "Polygon") else p
    cv2.fillPoly(
        m, [np.array([[(e - e0) / 0.5, (n1 - n) / 0.5] for e, n in q.exterior.coords], np.int32)], 1
    )
    v = top[m > 0]
    gr = dtm[m > 0]
    if v.size >= 3:
        out.append(
            (
                p,
                float(np.percentile(v, 96)),
                float(np.percentile(v, 25)),
                float(np.percentile(gr, 5)),
                4 * math.pi * p.area / p.length**2,
            )
        )
pickle.dump(out, open("parts.pkl", "wb"))
print(len(out), "castle parts")
