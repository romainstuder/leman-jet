#!/usr/bin/env python3
"""
fetch_ortho.py — drape swisstopo's aerial photos (SWISSIMAGE 10 cm) over the game's terrain.

  uv run python tools/swisstopo/fetch_ortho.py dorigny --bbox 6.555,46.513,6.592,46.530          # lon/lat box
  uv run python tools/swisstopo/fetch_ortho.py geneve --near "Genève" --size 3000 --res 0.6

Writes data/ortho_<area>/<i>_<j>.ktx2 (square tiles in game metres, north up) and adds the area to data/ortho.json,
which index.html reads at start. The newest flight is used for every 1 km sheet; only the needed overview level of each
cloud-optimised GeoTIFF is read over HTTP, so a 3 km × 2 km area downloads in about a minute.

Data: SWISSIMAGE © swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
Needs: pip install rasterio pyproj numpy opencv-python requests pillow
"""

import argparse
import json
import math
import os
import sys

import cv2
import numpy as np
import rasterio
import requests
from PIL import Image
from pyproj import Transformer
from rasterio.enums import Resampling

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ktx2

LON0, LAT0, KX, KZ = 6.55, 46.40, 76600, 111200
STAC = "https://data.geo.admin.ch/api/stac/v1/collections/ch.swisstopo.swissimage-dop10/items"
TO_LV95 = Transformer.from_crs(4326, 2056, always_xy=True)


def place(name):
    r = requests.get(
        "https://api3.geo.admin.ch/rest/services/api/SearchServer",
        params=dict(searchText=name, type="locations", sr=4326, limit=10),
        timeout=20,
    )
    r.raise_for_status()
    r = r.json()["results"]
    if not r:
        sys.exit(f'no place called "{name}"')
    a = min(r, key=lambda x: x["attrs"]["origin"] != "gg25")["attrs"]
    return a["lon"], a["lat"]


def sheets(lv):
    """Newest SWISSIMAGE sheet for every 1 km square touching the LV95 box."""
    e0, n0, e1, n1 = lv
    best = {}
    lo0, la0 = Transformer.from_crs(2056, 4326, always_xy=True).transform(e0, n0)
    lo1, la1 = Transformer.from_crs(2056, 4326, always_xy=True).transform(e1, n1)
    url = f"{STAC}?bbox={lo0},{la0},{lo1},{la1}&limit=100"
    while url:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        d = r.json()
        for f in d["features"]:
            yr, key = f["id"].split("_")[1], f["id"].split("_")[2]
            href = next(a["href"] for k, a in f["assets"].items() if "_0.1_" in k)
            if key not in best or yr > best[key][0]:
                best[key] = (yr, href)
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
    return best


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("area")
    ap.add_argument("--bbox", help="lon0,lat0,lon1,lat1")
    ap.add_argument("--near")
    ap.add_argument("--size", type=float, default=3000)
    ap.add_argument(
        "--res", type=float, default=0.5, help="metres per pixel in the game (default 0.5)"
    )
    ap.add_argument("--tile", type=int, default=1024, help="pixels per tile side (default 1024)")
    ap.add_argument(
        "--ring",
        action="store_true",
        help="add tiles round an area already fetched (coarser is fine: --tile 512 --res 1 joins 0.5 m tiles of 1024 px)",
    )
    ap.add_argument("--out", default="data")
    a = ap.parse_args()
    if a.bbox:
        lo0, la0, lo1, la1 = map(float, a.bbox.split(","))
    elif a.near:
        lo, la = place(a.near)
        dlo, dla = a.size / 2 / KX, a.size / 2 / KZ
        lo0, la0, lo1, la1 = lo - dlo, la - dla, lo + dlo, la + dla
    else:
        sys.exit("give --bbox or --near")
    x0, x1 = (lo0 - LON0) * KX, (lo1 - LON0) * KX
    z0, z1 = -(la1 - LAT0) * KZ, -(la0 - LAT0) * KZ
    T = a.tile * a.res
    i0, i1, j0, j1 = math.floor(x0 / T), math.ceil(x1 / T), math.floor(z0 / T), math.ceil(z1 / T)
    # LV95 box of the whole area, a little wider than needed
    cs = [
        TO_LV95.transform(LON0 + x / KX, LAT0 - z / KZ)
        for x in (i0 * T, i1 * T)
        for z in (j0 * T, j1 * T)
    ]
    e0, e1 = min(c[0] for c in cs) - 20, max(c[0] for c in cs) + 20
    n0, n1 = min(c[1] for c in cs) - 20, max(c[1] for c in cs) + 20
    src_res = a.res * 0.8  # read a bit sharper than the output, resample down once
    W, H = int((e1 - e0) / src_res), int((n1 - n0) / src_res)
    print(
        f"{a.area}: {i1 - i0} × {j1 - j0} tiles of {T:.0f} m, mosaic {W} × {H} px from SWISSIMAGE",
        flush=True,
    )
    mos = np.zeros((H, W, 3), np.uint8)
    for key, (yr, href) in sorted(sheets((e0, n0, e1, n1)).items()):
        ke, kn = (int(v) * 1000 for v in key.split("-"))
        c0, r0 = int((ke - e0) / src_res), int((n1 - (kn + 1000)) / src_res)
        n = int(1000 / src_res)
        with rasterio.open("/vsicurl/" + href) as s:
            # most tiles are RGB, some carry a 4th band (alpha) or are single-band: take red, green and blue whatever comes
            bands = [1, 2, 3] if s.count >= 3 else [1, 1, 1]
            img = s.read(bands, out_shape=(3, n, n), resampling=Resampling.average).transpose(
                1, 2, 0
            )
            if img.dtype != np.uint8:
                img = np.clip(img / (img.max() / 255 if img.max() > 255 else 1), 0, 255).astype(
                    np.uint8
                )
        ra, rb, ca, cb = max(0, r0), min(H, r0 + n), max(0, c0), min(W, c0 + n)
        if ra < rb and ca < cb:
            mos[ra:rb, ca:cb] = img[ra - r0 : rb - r0, ca - c0 : cb - c0]
        print(f"  sheet {key} ({yr})", flush=True)
    od = os.path.join(a.out, f"ortho_{a.area}")
    os.makedirs(od, exist_ok=True)
    tiles = []
    man = os.path.join(a.out, "ortho.json")
    M = json.load(open(man)) if os.path.exists(man) else {}
    if a.ring:
        if M[a.area]["size"] != T:
            sys.exit(f"tiles must be {M[a.area]['size']:g} m wide like the area's own")
        if M[a.area].get("ext") != "ktx2":
            ktx2.tiles(od)  # one kind of file per area
            M = json.load(open(man))
        tiles = [list(t) for t in M[a.area]["tiles"]]
        near = sorted(map(tuple, M[a.area].get("fine") or tiles))
        M[a.area]["fine"] = [list(t) for t in near]
    have = {tuple(t) for t in tiles}
    new = []
    for i in range(i0, i1):
        for j in range(j0, j1):
            if (i, j) in have:
                continue
            # every output pixel: game metres -> lon/lat -> LV95 -> mosaic pixel
            u = (np.arange(a.tile) + 0.5) * a.res
            X, Z = np.meshgrid(i * T + u, j * T + u)
            E, N = TO_LV95.transform(LON0 + X / KX, LAT0 - Z / KZ)
            mx = ((E - e0) / src_res - 0.5).astype(np.float32)
            my = ((n1 - N) / src_res - 0.5).astype(np.float32)
            t = cv2.remap(mos, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            if (t.max(2) == 0).mean() > (0.02 if a.ring else 0.999):
                continue  # nothing there, or half of it beyond the border
            new.append((i, j, t))
            tiles.append([i, j])

    def write(job):
        i, j, t = job
        f = os.path.join(od, f"{i}_{j}")
        with open(f + ".ktx2", "wb") as o:
            o.write(ktx2.encode(Image.fromarray(t), tile=True))
        if os.path.exists(f + ".jpg"):  # the same photo from before KTX2
            os.remove(f + ".jpg")

    ktx2.many(write, new)
    M[a.area] = dict(
        size=T,
        dir=f"data/ortho_{a.area}",
        ext="ktx2",
        tiles=tiles,
        **({"fine": M[a.area]["fine"]} if a.ring else {}),
        source="SWISSIMAGE 10 cm © swisstopo",
    )
    json.dump(M, open(man, "w"), indent=1)
    mb = sum(os.path.getsize(os.path.join(od, f)) for f in os.listdir(od)) / 1e6
    print(f"{len(tiles)} tiles, {mb:.1f} MB -> {od}; {man} updated")


if __name__ == "__main__":
    main()
