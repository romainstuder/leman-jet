#!/usr/bin/env python3
"""
fetch_valley.py: official map data for a whole valley, along its river.

  uv run python tools/swisstopo/fetch_valley.py chablais --to 7.085,46.122     # Lake Geneva to Martigny, 3.4 km either side
  uv run python tools/swisstopo/fetch_valley.py rhone                          # on to Brig
  uv run python tools/swisstopo/fetch_valley.py sarine --river "%Sarine%" --from 7.07,46.55 --to 7.15,46.80 --half 2500
then  uv run python tools/mapextract/merge.py  and  node tools/bake.js geo.json .

Like fetch_swisstopo.py, but for a corridor round a river of swissTLM3D instead of a square: the terrain (swissALTI3D, one grid
every ~8 km, data/dem_<name>_01 ...) and roads, railways, buildings, streams, lakes, runways, woods and names in one
maps/extracted/swisstopo_<name>.geojson. What lies in areas fetched before (their geojson is there) is left to them.
Data (c) swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_swisstopo as F


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("name")
    ap.add_argument(
        "--river",
        default="Le Rh%ne |%;Rotten%;%| Rotten%",
        help="name in swissTLM3D (% = anything; several with ;)",
    )
    ap.add_argument("--from", dest="a", default="6.858,46.396")
    ap.add_argument("--to", dest="b", default="8.02,46.33")
    ap.add_argument("--half", type=float, default=3400, help="metres either side")
    ap.add_argument("--piece", type=float, default=8000)
    ap.add_argument("--step", type=float, default=20)
    a = ap.parse_args()
    import pyogrio
    import shapely
    from shapely import from_wkb
    from shapely.geometry import Point, box
    from shapely.ops import linemerge, substring, unary_union

    p, q = (F.WGS2LV.transform(float(x), float(y)) for x, y in (v.split(",") for v in (a.a, a.b)))
    big = (
        min(p[0], q[0]) - 12000,
        min(p[1], q[1]) - 32000,
        max(p[0], q[0]) + 6000,
        max(p[1], q[1]) + 32000,
    )
    url = F.latest_asset(
        "ch.swisstopo.swisstlm3d", [5.9, 45.8, 10.5, 47.8], lambda k: k.endswith(".gdb.zip")
    )
    os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")
    os.environ.setdefault("CPL_VSIL_CURL_CHUNK_SIZE", "2097152")
    r = pyogrio.raw.read(
        "/vsizip//vsicurl/" + url,
        layer="TLM_FLIESSGEWAESSER",
        bbox=big,
        columns=["NAME"],
        where=" OR ".join(f"NAME LIKE '{v}'" for v in a.river.split(";")),
    )
    L = [
        l
        for g in map(from_wkb, r[2])
        for l in (g.geoms if g.geom_type.startswith("Multi") else [g])
    ]
    m = linemerge(L)
    line = max(m.geoms, key=lambda g: g.length) if m.geom_type.startswith("Multi") else m
    line = shapely.force_2d(line)
    s = sorted(line.project(Point(*v)) for v in (p, q))
    line = substring(line, *s)
    zone = line.buffer(a.half)
    n = max(1, round(line.length / a.piece))
    pieces = [
        substring(line, line.length * i / n, line.length * (i + 1) / n).buffer(a.half)
        for i in range(n)
    ]
    wins = [tuple(round(v) for v in g.bounds) for g in pieces]
    print(
        f"{a.name}: {line.length / 1000:.0f} km of river, {zone.area / 1e6:.0f} km², {n} pieces",
        flush=True,
    )
    bbox = tuple(round(v) for v in zone.bounds)
    D = F.fetch_dem(bbox, a.step, a.name, zone)
    dems = []
    for i, w in enumerate(wins):
        dems.append(f"{a.name}_{i + 1:02d}")
        F.save_dem(D, w, a.step, dems[-1])
    others = []
    for f in glob.glob("maps/extracted/swisstopo_*.geojson"):
        if f.endswith(f"_{a.name}.geojson"):
            continue
        head = json.load(open(f))["metadata"]
        others += [
            box(*[c - d * 150 for c, d in zip(o, (-1, -1, 1, 1))])
            for o in ([head["lv95"]] if head.get("lv95") and not head.get("boxes") else [])
        ]
    others = unary_union([o for o in others if o.intersects(zone)])
    print(
        f"left to areas already there: {others.intersection(zone).area / 1e6:.0f} km²", flush=True
    )
    shapely.prepare(others)
    F.fetch_tlm(
        bbox,
        a.name,
        D,
        zone,
        wins,
        dems,
        lambda g: others.contains(g.representative_point()) if g.area < 2e6 else False,
    )


if __name__ == "__main__":
    main()
