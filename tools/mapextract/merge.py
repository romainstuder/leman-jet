#!/usr/bin/env python3
"""
merge.py — gather every extracted area and write features.json, which the game loads at start.

  uv run python tools/mapextract/merge.py                     # maps/extracted/*.geojson  ->  features.json
  uv run python tools/mapextract/merge.py --in maps/extracted --geo geo.json --out features.json

Sources:
  swisstopo_<area>.geojson   official data from tools/swisstopo/fetch_swisstopo.py; inside its box it replaces the
                             game's own roads and generated houses
  <piece>.geojson            map pieces read by tools/mapextract/mapextract.py; they only add what is missing

Areas overlap: a road, railway, river, wood or building that several of them hold is written once.
The file is written gzipped under its plain name, as the game and render_map.py read it.

Coordinates become game metres (x east, z south of 6.55 E / 46.40 N, 1 unit = 1 m in the true-scale world).
"""

import argparse
import glob
import gzip
import json
import math
import os
from typing import Any


def P(lon, lat):
    return [round((lon - 6.55) * 76600, 1), round(-(lat - 46.40) * 111200, 1)]


# game road classes: 2 main road, 3 secondary, 4 path, 5 road 8 m, 6 road 6 m, 7 road 4 m, 8 road 10 m, 9 gravel track, 10 road 3 m
CLASS = dict(road10=8, road8=5, road6=6, road4=7, road3=10, track=9, path=4, road=3)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--in", dest="inp", default="maps/extracted")
    ap.add_argument("--geo", default="geo.json")
    ap.add_argument("--out", default="features.json")
    a = ap.parse_args()
    grid = {}
    if os.path.exists(a.geo):
        for r in json.load(open(a.geo))["roads"]:
            p = r["p"]
            for i in range(0, len(p), 2):
                x, z = p[i] * 20, p[i + 1] * 20
                grid.setdefault((int(x // 30), int(z // 30)), []).append((x, z))

    def near_road(x, z, d=12):
        i, j = int(x // 30), int(z // 30)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for q in grid.get((i + di, j + dj), ()):
                    if (q[0] - x) ** 2 + (q[1] - z) ** 2 < d * d:
                        return True
        return False

    out: dict[str, Any] = dict(
        v=2,
        sources=[],
        replace=[],
        roads=[],
        rails=[],
        buildings=[],
        rivers=[],
        lakes=[],
        runways=[],
        marsh=[],
        forests=[],
        contours=[],
        names=[],
        spots=[],
    )
    files = sorted(
        glob.glob(os.path.join(a.inp, "*.geojson")),
        key=lambda f: not os.path.basename(f).startswith("swisstopo_"),
    )

    def covered(x, z):
        return any(b[0] <= x <= b[2] and b[1] <= z <= b[3] for b in out["replace"])

    seen_b = {}
    seen_l = {}  # (list, outline) -> the first copy's record, its bridge and tunnel flags, how sure each flag is

    def once(kind, rec, flags=None):
        """Add a line or a wood, unless another area brought it already. Every area marks bridges and tunnels against its
        own terrain, which ends at its box: for each point the copy whose box it lies deepest in decides."""
        n = len(rec["p"]) // 2
        sure = [
            max(
                (min(x - b[0], b[2] - x, z - b[1], b[3] - z) for b in boxes),
                default=-math.inf,
            )
            for x, z in (zip(rec["p"][0::2], rec["p"][1::2]) if flags else ())
        ]
        key = (kind, tuple(rec["p"]))
        if key not in seen_l:
            seen_l[key] = (rec, flags, sure)
            out[kind].append(rec)
            return
        rec, f0, s0 = seen_l[key]
        if flags and f0:
            for i in range(n):
                if sure[i] > s0[i]:
                    f0[i], s0[i] = flags[i], sure[i]

    seen_n = []
    for f in files:
        gj = json.load(open(f))
        md = gj.get("metadata", {})
        official = bool(md.get("replaces"))
        out["sources"].append(
            dict(
                file=os.path.basename(f),
                source=md.get("source", "map piece"),
                bbox_wgs84=md.get("bbox_wgs84"),
            )
        )
        boxes = []
        if official:
            for lo0, la0, lo1, la1 in md.get("boxes") or [md["bbox_wgs84"]]:
                (x0, z1), (x1, z0) = P(lo0, la0), P(lo1, la1)
                boxes.append([x0, z0, x1, z1])
                out["replace"].append(
                    [x0 + 150, z0 + 150, x1 - 150, z1 - 150]
                )  # keep a margin where old and new meet
        for ft in gj["features"]:
            pr = ft["properties"]
            k = pr["kind"]
            geom = ft["geometry"]
            if geom["type"] == "Point":
                x, z = P(*geom["coordinates"])
                if not official and covered(x, z):
                    continue
            else:
                cs = geom["coordinates"][0] if geom["type"] == "Polygon" else geom["coordinates"]
                flat = [v for c in cs for v in P(*c)]
                pts = list(zip(flat[0::2], flat[1::2]))
                if not official and covered(*pts[0]):
                    continue  # the official data already covers this
            if k in CLASS:
                if not official and sum(near_road(x_, z_) for x_, z_ in pts) > 0.6 * len(pts):
                    continue
                r = dict(c=CLASS[k], p=flat, n=pr.get("name", "") or "")
                if "z" in pr:
                    r["y"] = [round(v, 1) for v in pr["z"]]
                    r["b"] = pr["b"]
                once("roads", r, r.get("b"))
                if not official:
                    for x_, z_ in pts:
                        grid.setdefault((int(x_ // 30), int(z_ // 30)), []).append((x_, z_))
            elif k == "rail":
                r = dict(p=flat, y=[round(v, 1) for v in pr["z"]], b=pr["b"])
                once("rails", r, r["b"])
            elif k == "building":
                xs, zs = flat[0::2], flat[1::2]
                if len(xs) > 3 and xs[0] == xs[-1] and zs[0] == zs[-1]:
                    xs, zs, flat = xs[:-1], zs[:-1], flat[:-2]
                cx, cz = sum(xs) / len(xs), sum(zs) / len(zs)
                key = (round(cx / 4), round(cz / 4))
                if key in seen_b:
                    continue
                seen_b[key] = 1
                area = (
                    pr.get("area")
                    or abs(sum(xs[i] * zs[i - 1] - xs[i - 1] * zs[i] for i in range(len(xs)))) / 2
                )
                h = (
                    4
                    if area < 45
                    else 7
                    if area < 120
                    else 9.5
                    if area < 260
                    else 13
                    if area < 700
                    else 17
                )
                out["buildings"].append(
                    dict(p=flat, h=h, **({"n": pr["name"]} if pr.get("name") else {}))
                )
            elif k == "river":
                once("rivers", dict(p=flat))
            elif k == "lake":
                out["lakes"].append(dict(p=flat, **({"y": pr["y"]} if "y" in pr else {})))
            elif k == "runway":
                out["runways"].append(dict(p=flat, w=pr["width"]))
            elif k == "marsh":
                out["marsh"].append(dict(p=flat))
            elif k in ("forest", "forest_open"):
                holes = (
                    [[v for c in h for v in P(*c)] for h in geom["coordinates"][1:]]
                    if geom["type"] == "Polygon"
                    else []
                )
                once(
                    "forests",
                    dict(p=flat, d=1 if k == "forest" else 0.35, **({"h": holes} if holes else {})),
                )
            elif k == "contour":
                out["contours"].append(dict(p=flat, e=pr.get("ele")))
            elif k == "name":
                if not pr.get("verified"):
                    continue  # map pieces: keep only names the swisstopo gazetteer confirmed
                if any(
                    n["t"] == pr["name"] and math.hypot(n["x"] - x, n["z"] - z) < 300
                    for n in seen_n
                ):
                    continue
                n = dict(x=x, z=z, t=pr["name"], **({"m": 1} if pr.get("major") else {}))
                seen_n.append(n)
                out["names"].append(n)
            elif k == "spot_height":
                out["spots"].append(dict(x=x, z=z, e=pr["ele"]))
    for r in out["roads"]:
        if not any(r.get("b", ())):
            r.pop("b", None)
    raw = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode()
    with open(a.out, "wb") as fo:
        fo.write(gzip.compress(raw, 9, mtime=0))
    print(
        f"{a.out} ({os.path.getsize(a.out) // 1024} KB): {len(files)} sources, "
        + ", ".join(
            f"{len(v)} {k}" for k, v in out.items() if isinstance(v, list) and k != "sources"
        )
    )


if __name__ == "__main__":
    main()
