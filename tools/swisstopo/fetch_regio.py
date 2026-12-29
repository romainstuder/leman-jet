#!/usr/bin/env python3
"""
fetch_regio.py — coarse real terrain for a large area from swisstopo's swissALTIRegio (10 m, Switzerland and its borders).

  uv run python tools/swisstopo/fetch_regio.py jura --game=-60000,-115000,130000,-40000 --step 90     # "=" because of the minus sign
  uv run python tools/swisstopo/fetch_regio.py jura --bbox 5.77,46.76,8.25,47.43

Writes data/dem_<area>.json + .bin in the same format as fetch_swisstopo.py, so tools/bake.js blends it in. The bake uses the
finest grid that covers a point, so detailed areas (fetch_swisstopo.py) still win inside their boxes. Only the needed overview
level of the national cloud-optimised GeoTIFF is read, a few MB for a whole region.

Data: swissALTIRegio © swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import argparse
import json
import os

import cv2
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.windows import from_bounds

LON0, LAT0, KX, KZ, LAKE = 6.55, 46.40, 76600, 111200, 372.0
URL = "/vsicurl/https://data.geo.admin.ch/ch.swisstopo.swissaltiregio/swissaltiregio/swissaltiregio_2056_5728.tif"


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("area")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--game", help="x0,z0,x1,z1 in game metres")
    g.add_argument("--bbox", help="lon0,lat0,lon1,lat1")
    ap.add_argument("--step", type=float, default=90)
    ap.add_argument("--out", default="data")
    a = ap.parse_args()
    if a.game:
        x0, z0, x1, z1 = map(float, a.game.split(","))
    else:
        lo0, la0, lo1, la1 = map(float, a.bbox.split(","))
        x0, x1 = (lo0 - LON0) * KX, (lo1 - LON0) * KX
        z0, z1 = -(la1 - LAT0) * KZ, -(la0 - LAT0) * KZ
    st = a.step
    W, H = int((x1 - x0) / st) + 1, int((z1 - z0) / st) + 1
    X, Z = np.meshgrid(x0 + np.arange(W) * st, z0 + np.arange(H) * st)
    E, N = Transformer.from_crs(4326, 2056, always_xy=True).transform(LON0 + X / KX, LAT0 - Z / KZ)
    e0, e1, n0, n1 = E.min() - 500, E.max() + 500, N.min() - 500, N.max() + 500
    res = st * 0.8
    with rasterio.open(URL) as s:
        win = from_bounds(e0, n0, e1, n1, s.transform)
        ow, oh = int((e1 - e0) / res), int((n1 - n0) / res)
        arr = s.read(
            1,
            window=win,
            out_shape=(oh, ow),
            resampling=Resampling.average,
            boundless=True,
            fill_value=np.nan,
        ).astype(np.float32)
        nod = s.nodata
    if nod is not None:
        arr[arr > 1e30] = np.nan
    mx = ((E - e0) / res - 0.5).astype(np.float32)
    my = ((n1 - N) / res - 0.5).astype(np.float32)
    h = (
        cv2.remap(
            arr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=float("nan")
        )
        - LAKE
    )
    os.makedirs(a.out, exist_ok=True)
    h.astype(np.float32).tofile(os.path.join(a.out, f"dem_{a.area}.bin"))
    ok = h[np.isfinite(h)]
    meta = dict(
        name=a.area,
        source="swissALTIRegio (swisstopo), 10 m, resampled",
        x0=x0,
        z0=z0,
        st=st,
        W=W,
        H=H,
        lv95=[e0, n0, e1, n1],
        file=f"dem_{a.area}.bin",
        min=float(ok.min()),
        max=float(ok.max()),
    )
    json.dump(meta, open(os.path.join(a.out, f"dem_{a.area}.json"), "w"), indent=1)
    print(
        f"{a.area}: {W} × {H} at {st:g} m, {ok.size / h.size:.0%} covered, {ok.min() + LAKE:.0f}–{ok.max() + LAKE:.0f} m -> {a.out}/dem_{a.area}.*"
    )


if __name__ == "__main__":
    main()
