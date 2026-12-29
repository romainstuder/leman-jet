"""Castle tool, step 1: swisstopo's data for the box round the castle, in the build folder.

swissSURFACE3D (surface with buildings and trees, 0.5 m), swissALTI3D (ground, 0.5 m), SWISSIMAGE (aerial photo, 10 cm).
The aerial photo leans tall things a little (it is not a true orthophoto), so it is shifted onto the surface model by
matching their edges. Trees are taken out of the surface (green in the photo), so they do not become roofs.
Writes box.json, dsm.npy, dtm.npy, top.npy, ortho.jpg, ortho_aligned.jpg.
"""

import json
import sys

import cv2
import numpy as np
import rasterio
import rasterio.windows
import requests
from common import site
from pyproj import Transformer
from rasterio.enums import Resampling

S = site()
e0, n0, e1, n1 = S["box"]
TL = Transformer.from_crs(2056, 4326, always_xy=True)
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
    W, H = int(round((e1 - e0) / res)), int(round((n1 - n0) / res))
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
    if out is None:
        raise SystemExit(f"no {coll} data here")
    return out


print("surface model ...")
dsm = mosaic("ch.swisstopo.swisssurface3d-raster", 0.5, "_0.5_")[0]
print("ground model ...")
dtm = mosaic("ch.swisstopo.swissalti3d", 0.5, "_0.5_")[0]
print("aerial photo ...")
img = mosaic("ch.swisstopo.swissimage-dop10", 0.1, "_0.1_").transpose(1, 2, 0)
dtm = np.where(np.isfinite(dtm), dtm, np.nanmin(dtm))
dsm = np.where(np.isfinite(dsm), dsm, dtm)
json.dump(dict(e0=e0, n0=n0, e1=e1, n1=n1), open("box.json", "w"))
np.save("dsm.npy", dsm)
np.save("dtm.npy", dtm)
cv2.imwrite("ortho.jpg", cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
H, W = dsm.shape
o = cv2.imread("ortho.jpg", 0)
assert o is not None, "ortho.jpg is missing"
o = o.astype(np.float32)
o5 = cv2.resize(o, (W, H), interpolation=cv2.INTER_AREA)


def edges(a):
    a = cv2.GaussianBlur(a, (0, 0), 1)
    return np.hypot(cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1))


win = np.hanning(H)[:, None] * np.hanning(W)[None, :]
(dx, dy), _ = cv2.phaseCorrelate(
    (edges((dsm - np.nanmin(dsm)).astype(np.float32)) * win).astype(np.float32),
    (edges(o5) * win).astype(np.float32),
)
if abs(dx) > 8 or abs(dy) > 8:
    dx = dy = 0  # no clear match: leave the photo as it is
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
o5c = cv2.resize(oc, (W, H), interpolation=cv2.INTER_AREA).astype(np.int32)
b, g, r = o5c[..., 0], o5c[..., 1], o5c[..., 2]
veg = ((2 * g - r - b) > 18) & (g > 60)
top = dsm.copy()
top[veg] = dtm[veg]
np.save("top.npy", cv2.medianBlur(top.astype(np.float32), 3))
