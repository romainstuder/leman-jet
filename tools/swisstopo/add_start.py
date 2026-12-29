#!/usr/bin/env python3
"""
add_start.py — add any Swiss town or village to the start menu, with its real terrain, roads and buildings.

  uv run python tools/swisstopo/add_start.py "Delémont"
  uv run python tools/swisstopo/add_start.py "Gruyères" --size 6000
  uv run python tools/swisstopo/add_start.py "Sion" --no-bake          # fetch only; merge and bake later yourself

Run from the repository root. It:
  1. finds the place in swisstopo's gazetteer (towns first; English names such as Geneva work);
  2. fetches its detailed area with fetch_swisstopo.py (10 m terrain, roads, buildings, streams, forest, names);
  3. if the place lies beyond the lake region, fetches coarse real terrain (swissALTIRegio) for the land between,
     so you can fly or drive there over real hills;
  4. picks the start points from the official data: a main street for the car, open squares for walking and for the
     helicopter (at least 15–18 m from any building), and a spot on Lake Geneva when the town is on its shore
     (only Lake Geneva is looked for: other towns, even on a lake, start the seaplane in the air and have no jet ski);
  5. writes them to data/starts.json, which index.html reads at start;
  6. runs tools/mapextract/merge.py and node tools/bake.js (skip with --no-bake).

Data © swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LON0, LAT0, KX, KZ = 6.55, 46.40, 76600, 111200
CORE = (
    -60000,
    -45000,
    130000,
    70000,
)  # the lake region the game was built on (game metres x0, z0, x1, z1)


def P(lon, lat):
    return ((lon - LON0) * KX, -(lat - LAT0) * KZ)


def LL(x, z):
    return [round(LON0 + x / KX, 6), round(LAT0 - z / KZ, 6)]


def slug(s):
    return re.sub(
        r"[^a-z0-9]+",
        "",
        unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().split("(")[0],
    )


def run(*cmd):
    print("»", " ".join(cmd), flush=True)
    r = subprocess.run(cmd)
    if r.returncode:
        sys.exit(f"failed: {' '.join(cmd)}")


def seg_dist(x, z, p):
    best = 1e9
    n = len(p) // 2
    for i in range(n):
        ax, az, bx, bz = p[2 * i], p[2 * i + 1], p[(2 * i + 2) % len(p)], p[(2 * i + 3) % len(p)]
        ex, ez = bx - ax, bz - az
        l2 = ex * ex + ez * ez or 1
        t = max(0, min(1, ((x - ax) * ex + (z - az) * ez) / l2))
        best = min(best, math.hypot(x - ax - ex * t, z - az - ez * t))
    return best


def inside(x, z, p):
    c = False
    n = len(p) // 2
    for i in range(n):
        j = (i - 1) % n
        xi, zi, xj, zj = p[2 * i], p[2 * i + 1], p[2 * j], p[2 * j + 1]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi:
            c = not c
    return c


def open_spot(x0, z0, blds, clear, reach=250, step=5):
    """The nearest point to (x0, z0) at least `clear` metres from every building outline.

    In a dense centre with no such point within `reach`, settle for less room, but never for a spot inside a building."""
    for c in (clear, clear / 2, clear / 4, 1):
        p = clear_spot(x0, z0, blds, c, reach, step)
        if p:
            if c < clear:
                print(f"no spot {clear} m clear of the buildings: using one {c:g} m clear")
            return p
    sys.exit(f"no open spot within {reach} m of the centre")


def clear_spot(x0, z0, blds, clear, reach, step):
    near = [b for b in blds if abs(b[0] - x0) < reach + 100 and abs(b[1] - z0) < reach + 100]
    for r in range(0, reach + 1, step):
        for k in range(max(1, int(2 * math.pi * r / step))):
            a = 2 * math.pi * k / max(1, int(2 * math.pi * r / step))
            x, z = x0 + r * math.cos(a), z0 + r * math.sin(a)
            if all(
                abs(b[0] - x) > b[3] + clear
                or abs(b[1] - z) > b[3] + clear
                or (not inside(x, z, b[2]) and seg_dist(x, z, b[2]) >= clear)
                for b in near
            ):
                return x, z
    return None


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("place")
    ap.add_argument(
        "--size",
        type=float,
        default=8000,
        help="side of the detailed area in metres (default 8000)",
    )
    ap.add_argument("--name", help="name shown in the menu (default: the gazetteer name)")
    ap.add_argument("--no-fetch", action="store_true", help="reuse data already fetched")
    ap.add_argument("--no-bake", action="store_true")
    a = ap.parse_args()
    import fetch_swisstopo as FS

    r = FS.find_place(a.place)
    from pyproj import Transformer

    lon, lat = Transformer.from_crs(2056, 4326, always_xy=True).transform(r["y"], r["x"])
    bold = re.search(r"<b>(.*?)</b>", r["label"], re.S)
    name = (
        a.name
        or (bold.group(1) if bold else re.sub(r"<[^>]+>", "", r["label"]))
        .split("(")[0]
        .split("|")[0]
        .strip()
    )
    key = slug(name)
    cx, cz = P(lon, lat)
    print(f"{name}: {lon:.5f} E, {lat:.5f} N  ->  game x {cx:.0f}, z {cz:.0f}", flush=True)

    # 2. detailed area, 3. coarse terrain between it and the lake region
    if not a.no_fetch:
        run(
            sys.executable,
            os.path.join(HERE, "fetch_swisstopo.py"),
            key,
            "--near",
            a.place,
            "--size",
            str(int(a.size)),
        )
        X0, Z0, X1, Z1 = CORE
        m = 20000
        bx0, bz0, bx1, bz1 = (
            cx - a.size / 2 - m,
            cz - a.size / 2 - m,
            cx + a.size / 2 + m,
            cz + a.size / 2 + m,
        )
        if bx1 < X0 or bx0 > X1 or bz1 < Z0 or bz0 > Z1:
            # reach back to the lake region along the way, but stop at its edge: inside it the game keeps its own relief
            nx, nz = min(max(cx, X0), X1), min(max(cz, Z0), Z1)
            bx0, bx1, bz0, bz1 = min(bx0, nx), max(bx1, nx), min(bz0, nz), max(bz1, nz)
            if cz < Z0:
                bz1 = min(bz1, Z0)
            elif cz > Z1:
                bz0 = max(bz0, Z1)
            if cx < X0:
                bx1 = min(bx1, X0)
            elif cx > X1:
                bx0 = max(bx0, X1)
            run(
                sys.executable,
                os.path.join(HERE, "fetch_regio.py"),
                "regio_" + key,
                f"--game={bx0:.0f},{bz0:.0f},{bx1:.0f},{bz1:.0f}",
                "--step",
                "90",
            )

    # 4. start points from the official data
    gj = json.load(open(os.path.join("maps", "extracted", f"swisstopo_{key}.geojson")))
    blds, roads = [], []
    for f in gj["features"]:
        k = f["properties"]["kind"]
        g = f["geometry"]
        if k == "building" and g["type"] == "Polygon":
            p = [v for c in g["coordinates"][0] for v in P(*c[:2])]
            xs, zs = p[0::2], p[1::2]
            blds.append(
                (
                    (min(xs) + max(xs)) / 2,
                    (min(zs) + max(zs)) / 2,
                    p,
                    max(max(xs) - min(xs), max(zs) - min(zs)) / 2,
                )
            )
        elif k in ("road10", "road8", "road6") and g["type"] == "LineString":
            roads.append(
                (k, f["properties"].get("name") or "", [P(*c[:2]) for c in g["coordinates"]])
            )
    # the gazetteer gives the middle of the municipality; the map's own name label sits on the town centre, so prefer it
    fold = lambda t: (
        unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().strip()
    )
    for f in gj["features"]:
        p = f["properties"]
        if (
            p["kind"] == "name"
            and p.get("major")
            and any(fold(n) == fold(name) for n in (p.get("name") or "").split("|"))
        ):
            cx, cz = P(*f["geometry"]["coordinates"][:2])
            lon, lat = f["geometry"]["coordinates"][:2]
            print(f"town centre from the map label: {lon:.5f} E, {lat:.5f} N")
            break
    walk = open_spot(cx, cz, blds, 15)
    heli = open_spot(cx, cz, blds, 18, step=6)
    best = None
    big = [
        r
        for r in roads
        if r[0] in ("road10", "road8") and min(math.hypot(x - cx, z - cz) for x, z in r[2]) < 400
    ]
    for k, nm, pts in big or roads:  # a proper street if there is one near the centre, not an alley
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            d = (
                math.hypot((ax + bx) / 2 - cx, (az + bz) / 2 - cz)
                * (1 if nm else 1.4)
                * (
                    2
                    if re.match(r"(Ruelle|Chemin|Passage|Impasse|Sentier|Gässli|Weg|Gasse)\b", nm)
                    else 1
                )
                * {"road10": 0.7, "road8": 1.0, "road6": 1.6}[k]
            )
            if best is None or d < best[0]:
                best = (d, (ax + bx) / 2, (az + bz) / 2, math.atan2(bx - ax, bz - az), nm)
    road = best[1:3] if best else walk
    rh = best[3] if best else 0
    rname = best[4] if best and best[4] else "the town centre"

    # Lake Geneva nearby? (the game's shoreline, stored at 1:20 in geo.json)
    water, wh = None, 0
    try:
        from shapely.geometry import Point, Polygon

        lk = json.load(open("geo.json"))["lake"]
        lake = Polygon([(lk[i] * 20, lk[i + 1] * 20) for i in range(0, len(lk), 2)]).buffer(0)
        pt = Point(cx, cz)
        if lake.distance(pt) < 4000:
            q = lake.exterior.interpolate(lake.exterior.project(pt))
            dx, dz = q.x - cx, q.y - cz
            l = math.hypot(dx, dz) or 1
            wx, wz = q.x + dx / l * 300, q.y + dz / l * 300
            if lake.contains(Point(wx, wz)):
                water, wh = LL(wx, wz), math.atan2(dx, dz)
    except Exception as e:
        print("lake check skipped:", e)

    entry = dict(
        name=name,
        center=[round(lon, 6), round(lat, 6)],
        walk=LL(*walk),
        heli=LL(*heli),
        road=LL(*road),
        rh=round(rh, 3),
        water=water,
        wh=round(wh, 3),
        ph=round(wh, 3),
        t=dict(
            free=f"Off {name}" if water else f"No lake at {name}",
            plane=f"Take off from the water off {name}"
            if water
            else f"Start in the air over {name}",
            car=f"{rname}, {name}" if rname != "the town centre" else f"The centre of {name}",
            walk=f"The centre of {name}",
            heli=f"Lift off in {name}",
        ),
    )
    os.makedirs("data", exist_ok=True)
    fn = os.path.join("data", "starts.json")
    S = json.load(open(fn)) if os.path.exists(fn) else {}
    S[key] = entry
    json.dump(S, open(fn, "w"), indent=1, ensure_ascii=False)
    print(f'start "{name}" -> {fn}: car on {rname}', flush=True)
    for k in ("walk", "heli", "road", "water"):
        print(f"  {k:5s} {entry[k]}")

    # 6. into the game
    if not a.no_bake:
        run(sys.executable, os.path.join("tools", "mapextract", "merge.py"))
        run("node", os.path.join("tools", "bake.js"), "geo.json", ".")
    print("done: reload the page and pick", name, 'in "Start in"')


if __name__ == "__main__":
    main()
