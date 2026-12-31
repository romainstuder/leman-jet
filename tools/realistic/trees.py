#!/usr/bin/env python3
"""
trees.py: every tree of a realistic area where it really stands, at its real height.

  uv run python tools/realistic/trees.py tanay                       # the box of the area in data/realistic.json
  uv run python tools/realistic/trees.py tanay --grow 700            # and 700 m round it

Run from the repository root, after make_realistic.py. swissSURFACE3D (the surface with trees) minus swissALTI3D (the ground)
gives the height of the canopy at 1 m; each tree top is a local high point of it, the taller the tree the wider it is searched.
Buildings are left out. The aerial photo tells broadleaves (lighter, yellower) from spruces. Writes data/trees_<area>.bin:
little-endian uint16 x 4 per tree (x and z from the box corner in decimetres / 2, height in decimetres, kind 0 spruce
1 broadleaf) and notes it in data/realistic.json; the game then plants these trees instead of scattering its own there.
Data (c) swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import argparse
import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "swisstopo")]
sys.path.append(os.path.dirname(HERE))
import ktx2
import make_realistic as MR


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("area")
    ap.add_argument("--grow", type=float, default=0)
    ap.add_argument("--min", type=float, default=3.5, help="smallest tree (m)")
    a = ap.parse_args()
    fn = "data/realistic.json"
    R = json.load(open(fn))
    A = R[a.area]
    b = A["box"]
    g = a.grow
    x0, z0, x1, z1 = b[0] - g, b[1] - g, b[2] + g, b[3] + g
    ll = lambda x, z: (MR.LON0 + x / MR.KX, MR.LAT0 - z / MR.KZ)
    c = [MR.TO_LV.transform(*ll(x, z)) for x in (x0, x1) for z in (z0, z1)]
    E0, E1 = int(min(p[0] for p in c)) - 5, int(max(p[0] for p in c)) + 5
    N0, N1 = int(min(p[1] for p in c)) - 5, int(max(p[1] for p in c)) + 5
    dsm = MR.dsm_mosaic(E0, N0, E1, N1)
    MR.STAC = MR.STAC.replace("swisssurface3d-raster", "swissalti3d")
    dtm = ground(E0, N0, E1, N1)
    H, W = min(dsm.shape[0], dtm.shape[0]), min(dsm.shape[1], dtm.shape[1])
    chm = np.nan_to_num(dsm[:H, :W] - dtm[:H, :W], nan=0.0)
    chm[chm > 55] = 0
    # buildings out, with a metre to spare
    m = np.zeros((H, W), np.uint8)
    for f in json.load(open(f"maps/extracted/swisstopo_{a.area}.geojson"))["features"]:
        if f["properties"]["kind"] in ("building", "lake"):
            p = np.array([MR.TO_LV.transform(*q[:2]) for q in f["geometry"]["coordinates"][0]])
            cv2.fillPoly(m, [np.stack([p[:, 0] - E0, N1 - p[:, 1]], 1).astype(np.int32)], 1)
    chm[cv2.dilate(m, np.ones((3, 3), np.uint8)) > 0] = 0
    s = cv2.GaussianBlur(chm.astype(np.float32), (0, 0), 0.8)
    top = np.zeros((H, W), bool)
    for lo, hi, r in ((a.min, 9, 1), (9, 18, 2), (18, 60, 3)):  # crown radius grows with height
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        top |= (s >= cv2.dilate(s, k) - 1e-6) & (s >= lo) & (s < hi)
    ys, xs = np.nonzero(top)
    lon, lat = MR.TO_LL.transform(E0 + xs + 0.5, N1 - ys - 0.5)
    X, Z = (lon - MR.LON0) * MR.KX, -(lat - MR.LAT0) * MR.KZ
    h = chm[ys, xs]
    ok = (X > x0) & (X < x1) & (Z > z0) & (Z < z1) & (h >= a.min)
    X, Z, h = X[ok], Z[ok], h[ok]
    # kind, from the photo
    O = json.load(open("data/ortho.json")).get(a.area)
    kind = np.zeros(len(X), np.uint16)
    if O:
        T = O["size"]
        I, J = np.floor(X / T).astype(int), np.floor(Z / T).astype(int)
        for i, j in set(zip(I.tolist(), J.tolist())):
            im = ktx2.read_tile(O["dir"], i, j)
            if im is None:
                continue
            im = cv2.blur(np.asarray(im)[:, :, ::-1], (5, 5)).astype(np.float32)
            k = (I == i) & (J == j)
            n = im.shape[0]
            q = im[
                np.clip(((Z[k] - j * T) / T * n).astype(int), 0, n - 1),
                np.clip(((X[k] - i * T) / T * n).astype(int), 0, n - 1),
            ]
            B, G, Rr = q[:, 0], q[:, 1], q[:, 2]
            kind[k] = (G > 112) & (G - B > 38) & (G >= Rr)
    kind[(h > 27)] = 0  # the tallest are spruces
    out = (
        np.stack([(X - x0) * 5, (Z - z0) * 5, h * 10, kind], 1).round().clip(0, 65535).astype("<u2")
    )
    order = np.lexsort((out[:, 0], out[:, 1]))
    out[order].tofile(f"data/trees_{a.area}.bin")
    A["trees"] = dict(
        file=f"data/trees_{a.area}.bin", box=[round(v, 1) for v in (x0, z0, x1, z1)], n=len(out)
    )
    json.dump(R, open(fn, "w"), indent=1, ensure_ascii=False)
    print(
        f"{len(out)} trees, {int(kind.sum())} broadleaves, heights {np.percentile(h, [5, 50, 95]).round(1)} m -> data/trees_{a.area}.bin ({os.path.getsize(f'data/trees_{a.area}.bin') // 1024} KB)"
    )


def ground(e0, n0, e1, n1):
    """swissALTI3D at 1 m, read like the surface model (its STAC items carry a 0.5 m and a 2 m file: the 2 m one is enough)."""
    import concurrent.futures as cf

    import rasterio
    import requests
    from rasterio.enums import Resampling

    lo0, la0 = MR.TO_LL.transform(e0, n0)
    lo1, la1 = MR.TO_LL.transform(e1, n1)
    best = {}
    url = f"{MR.STAC}?bbox={lo0},{la0},{lo1},{la1}&limit=100"
    while url:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        d = r.json()
        for f in d["features"]:
            _, yr, key = f["id"].split("_")[:3]
            href = next(
                (
                    v["href"]
                    for k, v in f["assets"].items()
                    if "_2_2056" in k and k.endswith(".tif")
                ),
                None,
            )
            if href and (key not in best or yr > best[key][0]):
                best[key] = (yr, href)
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
    mos = np.full((n1 - n0, e1 - e0), np.nan, np.float32)
    H, W = mos.shape

    def get(it):
        with rasterio.open("/vsicurl/" + it[1][1]) as s:
            return it[0], s.read(1, out_shape=(1000, 1000), resampling=Resampling.bilinear)

    with cf.ThreadPoolExecutor(8) as ex:
        for key, v in ex.map(get, best.items()):
            ke, kn = (int(q) * 1000 for q in key.split("-"))
            c0, r0 = ke - e0, n1 - (kn + 1000)
            ra, rb, ca, cb = max(0, r0), min(H, r0 + 1000), max(0, c0), min(W, c0 + 1000)
            if ra < rb and ca < cb:
                mos[ra:rb, ca:cb] = v[ra - r0 : rb - r0, ca - c0 : cb - c0]
    print(f"  ground: {len(best)} sheets", flush=True)
    return mos


if __name__ == "__main__":
    main()
