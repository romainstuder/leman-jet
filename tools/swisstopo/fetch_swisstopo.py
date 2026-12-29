#!/usr/bin/env python3
"""
fetch_swisstopo.py — pull official swisstopo open data for an area straight into the game.

  uv run python tools/swisstopo/fetch_swisstopo.py riviera                        # the preset: Vevey – Villeneuve – Les Pléiades
  uv run python tools/swisstopo/fetch_swisstopo.py lavaux --near "Cully" --size 8000
  uv run python tools/swisstopo/fetch_swisstopo.py --near "Cully" --size 8000          # area name taken from the place: cully
  uv run python tools/swisstopo/fetch_swisstopo.py myarea --bbox 2551500,1138500,2562500,1152000   # LV95 metres

For the area it writes
  data/dem_<area>.json + .bin           real terrain (swissALTI3D), resampled onto the game grid; tools/bake.js uses it
  maps/extracted/swisstopo_<area>.geojson   roads (with their real elevation, bridges and tunnels), railways, buildings,
                                            streams, lakes, forest and names (swissTLM3D)
then run  uv run python tools/mapextract/merge.py  and  node tools/bake.js geo.json .  as usual.

Elevation tiles (1 MB per km²) are cached in data/cache; swissTLM3D is read inside the national geodatabase over HTTP range requests (GDAL /vsizip//vsicurl/), only for the area.
Needs: pip install pyogrio rasterio shapely pyproj numpy requests
Data: © swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import argparse
import concurrent.futures as cf
import json
import math
import os
import re
import sys
import time
import unicodedata
from typing import Any

import numpy as np
import requests
from pyproj import Transformer

STAC = "https://data.geo.admin.ch/api/stac/v1"
PRESETS = {"riviera": (2551500, 1138500, 2562500, 1152000)}
LV2WGS = Transformer.from_crs(2056, 4326, always_xy=True)
WGS2LV = Transformer.from_crs(4326, 2056, always_xy=True)


def game(lon, lat):
    return (lon - 6.55) * 76600, -(lat - 46.40) * 111200  # true-scale game metres


def ungame(x, z):
    return 6.55 + x / 76600, 46.40 - z / 111200


LAKE = 372.0


def stac_items(coll, bbox_wgs):
    out, url, params = (
        [],
        f"{STAC}/search",
        dict(collections=coll, bbox=",".join(map(str, bbox_wgs)), limit=100),
    )
    while url:
        r = requests.get(url, params=params, timeout=60)
        r.raise_for_status()
        r = r.json()
        out += r.get("features", [])
        nxt = [l for l in r.get("links", []) if l.get("rel") == "next"]
        url = nxt[0]["href"] if nxt else None
        params = None
    return out


def latest_asset(coll, bbox_wgs, pick):
    items = stac_items(coll, bbox_wgs)
    for it in sorted(items, key=lambda f: f["id"], reverse=True):
        for k, a in it["assets"].items():
            if pick(k):
                return a["href"]
    sys.exit(f"swisstopo has no matching file in {coll} for {bbox_wgs}")


# ------------------------------------------------------------------------------------------------ terrain
def fetch_dem(bbox, step, name, zone=None):
    import rasterio
    from rasterio.enums import Resampling

    E0, N0, E1, N1 = bbox
    lo0, la0 = LV2WGS.transform(E0, N0)
    lo1, la1 = LV2WGS.transform(E1, N1)
    items = stac_items("ch.swisstopo.swissalti3d", [lo0, la0, lo1, la1])
    tiles = {}
    for it in items:  # newest acquisition of each 1 km tile, 2 m version
        key = it["id"].split("_")[-1]
        for k, a in it["assets"].items():
            if (
                "_2_2056" in k
                and k.endswith(".tif")
                and (key not in tiles or it["id"] > tiles[key][0])
            ):
                tiles[key] = (it["id"], a["href"])
    if zone is not None:  # a valley: only the squares it runs through
        from shapely.geometry import box as Box

        km = lambda k: Box(*(int(v) * 1000 + d for d in (0, 1000) for v in k.split("-")))
        tiles = {k: t for k, t in tiles.items() if zone.intersects(km(k))}
    print(f"swissALTI3D: {len(tiles)} tiles of 1 km", flush=True)
    sub = 5  # read each tile at 10 m (100 x 100 samples)
    W, H = int((E1 - E0) / (2 * sub)), int((N1 - N0) / (2 * sub))
    mos = np.full((H, W), np.nan, np.float32)
    os.makedirs("data/cache", exist_ok=True)

    def one(t):
        f = os.path.join("data/cache", t[1].rsplit("/", 1)[-1])
        if not os.path.exists(f):  # 1 MB per tile, kept for next time
            r = requests.get(t[1], timeout=120)
            r.raise_for_status()
            open(f + ".part", "wb").write(r.content)
            os.replace(f + ".part", f)
        with rasterio.open(f) as d:
            a = d.read(
                1, out_shape=(d.height // sub, d.width // sub), resampling=Resampling.average
            ).astype(np.float32)
            a[a < -1000] = np.nan
            return d.bounds, a

    with cf.ThreadPoolExecutor(8) as ex:
        for b, a in ex.map(one, tiles.values()):
            c0 = int(round((b.left - E0) / (2 * sub)))
            r0 = int(round((N1 - b.top) / (2 * sub)))
            # the search also returns tiles that only touch the box: copy just the part that overlaps it
            ra, rb, ca, cb = (
                max(0, r0),
                min(H, r0 + a.shape[0]),
                max(0, c0),
                min(W, c0 + a.shape[1]),
            )
            if ra < rb and ca < cb:
                mos[ra:rb, ca:cb] = a[ra - r0 : rb - r0, ca - c0 : cb - c0]
    D = dict(mos=mos, E0=E0, N1=N1, res=2 * sub)
    if zone is None:
        save_dem(D, bbox, step, name)
    return D


def save_dem(D, bbox, step, name):
    E0, N0, E1, N1 = bbox
    mos, res = D["mos"], D["res"]
    H, W = mos.shape
    # resample onto a regular grid in game coordinates (x east, z south), heights relative to the lake
    corners = [game(*LV2WGS.transform(e, n)) for e, n in ((E0, N0), (E1, N0), (E0, N1), (E1, N1))]
    x0, x1 = max(min(c[0] for c in corners), -1e9), max(c[0] for c in corners)
    z0, z1 = min(c[1] for c in corners), max(c[1] for c in corners)
    gx = np.arange(math.ceil(x0 / step) * step, x1, step)
    gz = np.arange(math.ceil(z0 / step) * step, z1, step)
    X, Z = np.meshgrid(gx, gz)
    lon, lat = ungame(X, Z)
    E, N = WGS2LV.transform(lon, lat)
    fx = (E - D["E0"]) / res - 0.5
    fy = (D["N1"] - N) / res - 0.5
    ix, iy = np.floor(fx).astype(int), np.floor(fy).astype(int)
    u, v = fx - ix, fy - iy
    ok = (ix >= 0) & (iy >= 0) & (ix < W - 1) & (iy < H - 1)
    ix, iy = np.clip(ix, 0, W - 2), np.clip(iy, 0, H - 2)
    h = (
        mos[iy, ix] * (1 - u) * (1 - v)
        + mos[iy, ix + 1] * u * (1 - v)
        + mos[iy + 1, ix] * (1 - u) * v
        + mos[iy + 1, ix + 1] * u * v
    ) - LAKE
    h[~ok] = np.nan
    h = h.astype(np.float32)
    os.makedirs("data", exist_ok=True)
    h.tofile(f"data/dem_{name}.bin")
    meta: dict[str, Any] = dict(
        name=name,
        source="swissALTI3D (swisstopo), 2 m tiles averaged to 10 m",
        x0=float(gx[0]),
        z0=float(gz[0]),
        st=step,
        W=len(gx),
        H=len(gz),
        lv95=bbox,
        file=f"dem_{name}.bin",
        min=float(np.nanmin(h)),
        max=float(np.nanmax(h)),
    )
    json.dump(meta, open(f"data/dem_{name}.json", "w"), indent=1)
    print(
        f"terrain: {meta['W']} x {meta['H']} at {step} m, {meta['min'] + LAKE:.0f}–{meta['max'] + LAKE:.0f} m a.s.l. -> data/dem_{name}.bin",
        flush=True,
    )


def dem_at(D, E, N):
    fx = (E - D["E0"]) / D["res"] - 0.5
    fy = (D["N1"] - N) / D["res"] - 0.5
    i, j = (
        int(np.clip(np.floor(fx), 0, D["mos"].shape[1] - 2)),
        int(np.clip(np.floor(fy), 0, D["mos"].shape[0] - 2)),
    )
    u, v = fx - i, fy - j
    m = D["mos"]
    return (
        m[j, i] * (1 - u) * (1 - v)
        + m[j, i + 1] * u * (1 - v)
        + m[j + 1, i] * (1 - u) * v
        + m[j + 1, i + 1] * u * v
    )


# ------------------------------------------------------------------------------------------------ landscape model
def carve(polys, D, name):
    """Lower the ground grid inside water outlines (LV95): to a given height, or 2.5 m below what is there."""
    import shapely

    m = json.load(open(f"data/dem_{name}.json"))
    fn = f"data/dem_{name}.bin"
    h = np.fromfile(fn, np.float32).reshape(m["H"], m["W"])
    X, Z = np.meshgrid(m["x0"] + np.arange(m["W"]) * m["st"], m["z0"] + np.arange(m["H"]) * m["st"])
    E, N = WGS2LV.transform(*ungame(X, Z))
    src = h.copy()
    n = 0
    for p, y in polys:
        k = shapely.contains_xy(p, E, N)
        n += int(k.sum())
        h[k] = np.minimum(h[k], y) if y is not None else src[k] - 2.5
    h.astype(np.float32).tofile(fn)
    print(f"water beds: {len(polys)} outlines, {n} grid points lowered", flush=True)


ROADS = {  # TLM_STRASSE OBJEKTART -> width class (10 m, 8 m, 6 m, 4 m, 3 m roads; 2 m and 1 m ways are paths)
    8: "road10",
    9: "road8",
    10: "road6",
    11: "road4",
    12: "road3",
    20: "road4",
    6: "road4",
    15: "path",
    16: "path",
}
FOREST = {12: "forest", 11: "forest_open", 14: "forest_open"}


def fetch_tlm(bbox, name, D, zone=None, windows=None, dems=None, skip=None):
    import pyogrio
    from shapely import from_wkb

    url = latest_asset(
        "ch.swisstopo.swisstlm3d", [5.9, 45.8, 10.5, 47.8], lambda k: k.endswith(".gdb.zip")
    )
    src = "/vsizip//vsicurl/" + url
    print("swissTLM3D:", url.rsplit("/", 1)[-1], flush=True)
    os.environ.setdefault("CPL_VSIL_CURL_CHUNK_SIZE", "2097152")
    os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")
    feats: list[dict[str, Any]] = []

    def ll(c):
        lo, la = LV2WGS.transform(c[0], c[1])
        return [round(lo, 7), round(la, 7)]

    def read(layer, cols):
        if windows:  # a valley: read window by window, each feature once, only what touches it
            t = time.time()
            out = {}
            import shapely

            shapely.prepare(zone)
            for w in windows:
                for tries in range(4):
                    try:
                        r = pyogrio.raw.read(src, layer=layer, bbox=w, columns=cols + ["UUID"])
                        break
                    except Exception as ex:
                        if tries == 3:
                            raise
                        print("   retry", layer, str(ex)[:80], flush=True)
                        time.sleep(3)
                names = list(r[0]["fields"])
                u = names.index("UUID")
                for k, g in enumerate(r[2]):
                    key = r[3][u][k]
                    if key in out:
                        continue
                    g = from_wkb(g)
                    out[key] = (
                        (g, {n: r[3][i][k] for i, n in enumerate(names)})
                        if (zone is None or zone.intersects(g)) and not (skip and skip(g))
                        else None
                    )
            out = [v for v in out.values() if v]
            print(f"  {layer}: {len(out)} in {time.time() - t:.0f} s", flush=True)
            return out
        t = time.time()
        r = pyogrio.raw.read(src, layer=layer, bbox=bbox, columns=cols)
        names = list(r[0]["fields"])
        print(f"  {layer}: {len(r[2])} in {time.time() - t:.0f} s", flush=True)
        return [
            (from_wkb(g), {n: r[3][i][k] for i, n in enumerate(names)}) for k, g in enumerate(r[2])
        ]

    def lines(g):
        return [list(l.coords) for l in (g.geoms if g.geom_type.startswith("Multi") else [g])]

    # roads: elevation of every vertex from the model itself; bridges and tunnels where it leaves the ground
    for g, a in read("TLM_STRASSE", ["OBJEKTART", "BELAGSART", "STRASSENNAME", "STUFE"]):
        k = ROADS.get(int(a["OBJEKTART"]))
        if not k:
            continue
        if k.startswith("road") and int(a["BELAGSART"]) == 200:
            k = "track"
        for l in lines(g):
            if len(l) < 2:
                continue
            z = [round(c[2] - LAKE, 2) for c in l]
            b = []
            for c in l:
                d = c[2] - dem_at(D, c[0], c[1])
                b.append(1 if d > 3 else 2 if d < -5 else 0)
            feats.append(
                dict(
                    type="Feature",
                    geometry=dict(type="LineString", coordinates=[ll(c) for c in l]),
                    properties=dict(kind=k, name=a["STRASSENNAME"] or "", z=z, b=b),
                )
            )
    for g, a in read("TLM_EISENBAHN", ["OBJEKTART", "STANDSEILBAHN", "ZAHNRADBAHN"]):
        for l in lines(g):
            if len(l) < 2:
                continue
            z = [round(c[2] - LAKE, 2) for c in l]
            b = [
                1
                if c[2] - dem_at(D, c[0], c[1]) > 3
                else 2
                if c[2] - dem_at(D, c[0], c[1]) < -5
                else 0
                for c in l
            ]
            feats.append(
                dict(
                    type="Feature",
                    geometry=dict(type="LineString", coordinates=[ll(c) for c in l]),
                    properties=dict(kind="rail", z=z, b=b),
                )
            )
    # buildings: footprints (their outline z is the ground); height from the footprint size
    for g, a in read("TLM_GEBAEUDE_FOOTPRINT", ["OBJEKTART", "NAME", "SHAPE_Area"]):
        for p in g.geoms if g.geom_type == "MultiPolygon" else [g]:
            ring = list(p.exterior.coords)[:-1]
            if len(ring) < 3:
                continue
            feats.append(
                dict(
                    type="Feature",
                    geometry=dict(
                        type="Polygon", coordinates=[[ll(c) for c in ring] + [ll(ring[0])]]
                    ),
                    properties=dict(kind="building", area=round(p.area, 1), name=a["NAME"] or None),
                )
            )
    for g, a in read("TLM_FLIESSGEWAESSER", ["OBJEKTART", "NAME", "STUFE"]):
        if int(a["STUFE"]) < 0:
            continue  # piped underground
        for l in lines(g):
            if len(l) > 1:
                feats.append(
                    dict(
                        type="Feature",
                        geometry=dict(type="LineString", coordinates=[ll(c) for c in l]),
                        properties=dict(kind="river", name=a["NAME"] or ""),
                    )
                )
    for g, a in read("TLM_BODENBEDECKUNG", ["OBJEKTART"]):
        k = FOREST.get(int(a["OBJEKTART"]))
        if not k:
            continue
        for p in g.geoms if g.geom_type == "MultiPolygon" else [g]:
            p = p.simplify(4)
            if p.area < 800:
                continue
            feats.append(
                dict(
                    type="Feature",
                    geometry=dict(
                        type="Polygon",
                        coordinates=[[ll(c) for c in p.exterior.coords]]
                        + [[ll(c) for c in h.coords] for h in p.interiors if h.length > 60],
                    ),
                    properties=dict(kind=k),
                )
            )
    # standing water (lakes, ponds, gravel pits) with its own level, and broad rivers: the ground grid is lowered under them,
    # so the game's water surface has a bed below it. Lake Geneva has its own shoreline in the game and is left out.
    from shapely.geometry import box as Box

    frame = zone if zone is not None else Box(*bbox)
    bed = []
    for g, a in read("TLM_BODENBEDECKUNG", ["OBJEKTART"]):
        o = int(a["OBJEKTART"])
        if o not in (5, 10):
            continue
        for p in g.geoms if g.geom_type == "MultiPolygon" else [g]:
            if p.area < 600:
                continue
            if o == 10:
                y = sorted(c[2] for c in p.exterior.coords)[len(p.exterior.coords) // 2]
                if abs(y - LAKE) < 2 or not p.intersects(frame):
                    continue
                bed.append((p, y - LAKE - 3))
                q = p.simplify(1.0)
                feats.append(
                    dict(
                        type="Feature",
                        geometry=dict(
                            type="Polygon",
                            coordinates=[[ll(c) for c in q.exterior.coords]]
                            + [[ll(c) for c in h.coords] for h in q.interiors],
                        ),
                        properties=dict(kind="lake", y=round(y - LAKE, 2)),
                    )
                )
            else:
                q = p.buffer(0).intersection(frame)
                if not q.is_empty:
                    bed.append((q, None))
    for nm in (dems or [name]) if bed else []:
        carve(bed, D, nm)
    # hard runways: centre line and width
    for g, a in read("TLM_VERKEHRSBAUTE_PLY", ["OBJEKTART"]):
        if int(a["OBJEKTART"]) != 3 or g.area < 15000:
            continue
        c = list(g.minimum_rotated_rectangle.exterior.coords)[:4]
        d = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1])
        if d(c[0], c[1]) > d(c[1], c[2]):
            c = c[1:] + c[:1]  # now 0-1 and 2-3 are the short ends
        mid = lambda p, q: ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        feats.append(
            dict(
                type="Feature",
                geometry=dict(
                    type="LineString", coordinates=[ll(mid(c[0], c[1])), ll(mid(c[2], c[3]))]
                ),
                properties=dict(kind="runway", width=round(d(c[0], c[1]), 1)),
            )
        )
    for layer, kind in (
        ("TLM_SIEDLUNGSNAME_ZENTRUM", "place"),
        ("TLM_FLURNAME", "name"),
        ("TLM_NAME_PKT", "name"),
    ):
        for g, a in read(layer, ["NAME", "OBJEKTART"]):
            if not a.get("NAME"):
                continue
            c = g.coords[0] if g.geom_type == "Point" else g.centroid.coords[0]
            feats.append(
                dict(
                    type="Feature",
                    geometry=dict(type="Point", coordinates=ll(c)),
                    properties=dict(
                        kind=kind if kind == "name" else "name",
                        name=a["NAME"],
                        verified=True,
                        major=kind == "place",
                    ),
                )
            )
    lo0, la0 = LV2WGS.transform(bbox[0], bbox[1])
    lo1, la1 = LV2WGS.transform(bbox[2], bbox[3])
    meta: dict[str, Any] = dict(
        source="swissTLM3D (swisstopo), " + url.rsplit("/", 1)[-1],
        replaces=True,
        bbox_wgs84=[lo0, la0, lo1, la1],
        lv95=bbox,
        **(
            {
                "boxes": [
                    [*LV2WGS.transform(w[0], w[1]), *LV2WGS.transform(w[2], w[3])] for w in windows
                ]
            }
            if windows
            else {}
        ),
        counts={
            k: sum(f["properties"]["kind"] == k for f in feats)
            for k in sorted({f["properties"]["kind"] for f in feats})
        },
    )
    os.makedirs("maps/extracted", exist_ok=True)
    json.dump(
        dict(type="FeatureCollection", metadata=meta, features=feats),
        open(f"maps/extracted/swisstopo_{name}.geojson", "w"),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    print(
        "landscape model ->", f"maps/extracted/swisstopo_{name}.geojson", meta["counts"], flush=True
    )


# English / German names the gazetteer does not know as towns
ALIASES = {
    "geneva": "Genève",
    "genf": "Genève",
    "lake geneva": "Lac Léman",
    "vevey": "Vevey",
    "lucerne": "Luzern",
    "berne": "Bern",
    "neuchatel": "Neuchâtel",
}


def find_place(name):
    """The town itself (its settlement point, else the municipality), never a school or a bus stop that merely contains the word."""
    q = ALIASES.get(name.strip().lower(), name)
    res = requests.get(
        "https://api3.geo.admin.ch/rest/services/api/SearchServer",
        params=dict(searchText=q, type="locations", sr=2056, limit=20),
        timeout=20,
    )
    res.raise_for_status()
    res = res.json()["results"]
    if not res:
        sys.exit(f'no place found for "{name}"')
    clean = lambda l: (
        re.sub(
            r"<[^>]+>",
            "",
            next(iter(re.findall(r"<b>(.*?)</b>", l, re.S)), l),
        )
        .split("(")[0]
        .strip()
        .lower()
    )
    want = unicodedata.normalize("NFC", q).lower()

    def rank(r):
        o, l = r["attrs"]["origin"], r["attrs"]["label"]
        exact = want in [n.strip() for n in clean(l).split("|")]
        town = (
            o == "gazetteer" and exact and ("<i>" not in l or "<i>Ort</i>" in l)
        )  # the settlement's own point: its centre
        return (
            0 if town else 1 if o == "gg25" and exact else 2 if o == "gg25" else 3 if exact else 4
        )

    best = min(res, key=rank)["attrs"]
    print(
        f"place: {re.sub(r'<[^>]+>', '', best['label']).strip()}  E{best['y']:.0f} N{best['x']:.0f}"
    )
    return best


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("area", nargs="?", help="a name for the area (default: taken from --near)")
    ap.add_argument("--bbox")
    ap.add_argument("--near")
    ap.add_argument("--size", type=float, default=6000)
    ap.add_argument("--step", type=float, default=10)
    ap.add_argument("--skip-tlm", action="store_true")
    ap.add_argument(
        "--fine",
        action="store_true",
        help="keep the 10 m relief in the game (cliffs and gorges; a bigger terrain file)",
    )
    a = ap.parse_args()
    if not a.area:
        if not a.near:
            sys.exit('give an area name, e.g.  fetch_swisstopo.py riviera  or  --near "Cully"')
        a.area = re.sub(
            r"[^a-z0-9]+",
            "_",
            unicodedata.normalize("NFKD", a.near).encode("ascii", "ignore").decode().lower(),
        ).strip("_")
    if a.bbox:
        bbox = tuple(float(v) for v in a.bbox.split(","))
    elif a.near:
        r = find_place(a.near)
        bbox = (r["y"] - a.size / 2, r["x"] - a.size / 2, r["y"] + a.size / 2, r["x"] + a.size / 2)
    elif a.area in PRESETS:
        bbox = PRESETS[a.area]
    else:
        sys.exit('give --bbox E0,N0,E1,N1 (LV95) or --near "<place>"')
    D = fetch_dem(bbox, a.step, a.area)
    if a.fine:
        fn = f"data/dem_{a.area}.json"
        m = json.load(open(fn))
        m["fine"] = True
        json.dump(m, open(fn, "w"), indent=1)
    if not a.skip_tlm:
        fetch_tlm(bbox, a.area, D)


if __name__ == "__main__":
    main()
