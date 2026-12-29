#!/usr/bin/env python3
"""
render_map.py — draw what the game has taken from the topographic data as a flat 2D map (PNG).

  uv run python tools/mapextract/render_map.py                              # everything in features.json
  uv run python tools/mapextract/render_map.py --near "Genève" --size 4000  # 4 km square around a place
  uv run python tools/mapextract/render_map.py --center 6.9107,46.4312 --size 2500 --mpp 0.5
  uv run python tools/mapextract/render_map.py --bbox 6.13,46.19,6.17,46.215 --out maps/rade.png

It reads features.json (written by merge.py) and, for the lake, the border and the roads outside the official
areas, geo.json. Nothing is downloaded, except the place lookup for --near when the name is not in the map.

Drawn: lake, forests, rivers, buildings (named landmarks darker), roads by class and real width, bridges and
tunnels, railways, the national border, the boxes covered by official swisstopo data, place names, a legend,
a scale bar and the sources. Coordinates are game metres: x east, z south of 6.55 E / 46.40 N.
"""

import argparse
import gzip
import json
import math
import os
import sys
import unicodedata

from PIL import Image, ImageDraw, ImageFont

LON0, LAT0, KX, KZ = 6.55, 46.40, 76600, 111200


def P(lon, lat):
    return (lon - LON0) * KX, -(lat - LAT0) * KZ


def LL(x, z):
    return LON0 + x / KX, LAT0 - z / KZ


# game road classes -> (label, half width in metres, fill, casing)
ROADS = {
    0: ("Motorway", 7, (232, 130, 50), (150, 70, 20)),
    1: ("Main road", 7, (245, 200, 80), (150, 110, 30)),
    2: ("Main road", 6.5, (245, 200, 80), (150, 110, 30)),
    3: ("Secondary road", 5.5, (255, 236, 150), (150, 130, 70)),
    8: ("Road 10 m", 5, (255, 255, 255), (120, 120, 120)),
    5: ("Road 8 m", 4, (255, 255, 255), (120, 120, 120)),
    6: ("Road 6 m", 3, (255, 255, 255), (130, 130, 130)),
    7: ("Road 4 m", 2, (255, 255, 255), (140, 140, 140)),
    10: ("Road 3 m", 1.6, (255, 255, 255), (150, 150, 150)),
    9: ("Track", 1.8, (225, 205, 170), None),
    4: ("Path", 1.4, (170, 120, 80), None),
}
DRAW_ORDER = [4, 9, 10, 7, 6, 5, 8, 3, 2, 1, 0]
C = dict(
    land=(244, 241, 232),
    lake=(170, 207, 236),
    lake_edge=(90, 150, 200),
    river=(80, 145, 210),
    forest=(200, 223, 172),
    forest_edge=(150, 185, 120),
    bld=(196, 182, 165),
    bld_edge=(120, 105, 90),
    landmark=(170, 110, 90),
    rail=(60, 60, 60),
    border=(200, 40, 60),
    box=(40, 120, 200),
    text=(30, 30, 30),
)


def font(size, bold=False):
    names = (
        ["Arial Bold.ttf", "Arial Bold", "DejaVuSans-Bold.ttf", "Helvetica.ttc"]
        if bold
        else ["Arial.ttf", "Arial", "DejaVuSans.ttf", "Helvetica.ttc"]
    )
    dirs = [
        "",
        "/System/Library/Fonts/Supplemental/",
        "/System/Library/Fonts/",
        "/Library/Fonts/",
        "/usr/share/fonts/truetype/dejavu/",
        "C:/Windows/Fonts/",
    ]
    for n in names:
        for d in dirs:
            try:
                return ImageFont.truetype(d + n, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


def fold(s):
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def find_place(name, feat):
    want = fold(name)
    aliases = {"geneva": "geneve", "genf": "geneve", "lake geneva": "lac leman"}
    want = aliases.get(want, want)
    hits = [n for n in feat.get("names", []) if fold(n["t"]) == want] or [
        n for n in feat.get("names", []) if fold(n["t"]).startswith(want)
    ]
    if hits:
        n = max(hits, key=lambda n: n.get("m", 0))
        print(f"place: {n['t']} (from the map)")
        return n["x"], n["z"]
    try:
        import requests

        r = requests.get(
            "https://api3.geo.admin.ch/rest/services/api/SearchServer",
            params=dict(searchText=name, type="locations", sr=4326, limit=5),
            timeout=20,
        )
        r.raise_for_status()
        r = r.json()["results"]
        a = min(r, key=lambda r: r["attrs"]["origin"] != "gg25")["attrs"]
        print(f"place: {a['label']} (gazetteer)")
        return P(a["lon"], a["lat"])
    except Exception as e:
        sys.exit(
            f'place "{name}" not found in the map names, and the gazetteer lookup failed ({e})'
        )


def load_json(path):
    """Read plain or gzipped JSON, like the game does (features.json is shipped gzipped under its plain name)."""
    with open(path, "rb") as f:
        b = f.read()
    return json.loads(gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b)


def pts(flat):
    return list(zip(flat[0::2], flat[1::2]))


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--features", default="features.json")
    ap.add_argument("--geo", default="geo.json")
    ap.add_argument("--out", default=None, help="PNG to write (default maps/map_<area>.png)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--near", help="centre on a place name")
    g.add_argument("--center", help="lon,lat")
    g.add_argument("--bbox", help="lon0,lat0,lon1,lat1")
    ap.add_argument(
        "--size",
        type=float,
        default=3000,
        help="width and height in metres with --near/--center (default 3000)",
    )
    ap.add_argument("--mpp", type=float, help="metres per pixel (default: fit --max-px)")
    ap.add_argument(
        "--max-px",
        type=int,
        default=4000,
        help="longest side in pixels when --mpp is not given (default 4000)",
    )
    ap.add_argument("--no-labels", action="store_true")
    ap.add_argument("--no-legend", action="store_true")
    a = ap.parse_args()
    if a.near:
        a.near = a.near.strip(
            " \"'“”„«»‘’"
        )  # typographic quotes pasted into a shell are not removed by it

    if not os.path.exists(a.features):
        sys.exit(f"{a.features} not found: run tools/mapextract/merge.py first")
    F = load_json(a.features)
    G = load_json(a.geo) if os.path.exists(a.geo) else {}

    # ---- area in game metres
    if a.bbox:
        lo0, la0, lo1, la1 = map(float, a.bbox.split(","))
        (x0, z1), (x1, z0) = P(lo0, la0), P(lo1, la1)
        tag = "bbox"
    elif a.near or a.center:
        cx, cz = find_place(a.near, F) if a.near else P(*map(float, a.center.split(",")))
        x0, x1, z0, z1 = cx - a.size / 2, cx + a.size / 2, cz - a.size / 2, cz + a.size / 2
        tag = fold(a.near).replace(" ", "_") if a.near else "center"
    else:
        bs = [s["bbox_wgs84"] for s in F.get("sources", []) if s.get("bbox_wgs84")]
        if not bs:
            sys.exit("features.json has no source boxes: give --near, --center or --bbox")
        x0 = min(P(b[0], b[1])[0] for b in bs)
        x1 = max(P(b[2], b[3])[0] for b in bs)
        z0 = min(P(b[2], b[3])[1] for b in bs)
        z1 = max(P(b[0], b[1])[1] for b in bs)
        tag = "all"
    W_m, H_m = x1 - x0, z1 - z0
    mpp = a.mpp or max(W_m, H_m) / a.max_px
    W, H = max(1, round(W_m / mpp)), max(1, round(H_m / mpp))
    if W * H > 120e6:
        sys.exit(f"{W}×{H} px is too big: raise --mpp or shrink the area")
    ss = 2 if W * H <= 16e6 else 1  # draw twice as large and shrink, for smooth edges
    S = ss / mpp

    def T(x, z):
        return ((x - x0) * S, (z - z0) * S)

    def inside(p, pad=50):
        xs, zs = p[0::2], p[1::2]
        return not (
            max(xs) < x0 - pad or min(xs) > x1 + pad or max(zs) < z0 - pad or min(zs) > z1 + pad
        )

    px = lambda metres, lo=1: max(lo * ss, round(metres * S))

    img = Image.new("RGB", (W * ss, H * ss), C["land"])
    d = ImageDraw.Draw(img)
    counts = {}

    # ---- lake (the game's shoreline, stored at 1:20)
    if G.get("lake"):
        lk = [v * 20 for v in G["lake"]]
        d.polygon(
            [T(x, z) for x, z in pts(lk)], fill=C["lake"], outline=C["lake_edge"], width=px(2)
        )
    # ---- forests
    for f in F.get("forests", []):
        if not inside(f["p"]):
            continue
        d.polygon(
            [T(x, z) for x, z in pts(f["p"])],
            fill=C["forest"],
            outline=C["forest_edge"] if mpp < 4 else None,
        )
        counts["forests"] = counts.get("forests", 0) + 1
        for hole in f.get("h", []):
            d.polygon([T(x, z) for x, z in pts(hole)], fill=C["land"])
    # ---- rivers and streams, left out where they run through the lake (swisstopo draws flow lines across it)
    riv = Image.new("L", img.size, 0)
    rd = ImageDraw.Draw(riv)
    for r in F.get("rivers", []):
        if not inside(r["p"]):
            continue
        rd.line([T(x, z) for x, z in pts(r["p"])], fill=255, width=px(r.get("w", 4)), joint="curve")
        counts["rivers"] = counts.get("rivers", 0) + 1
    if G.get("lake"):
        wet = Image.new("L", img.size, 0)
        ImageDraw.Draw(wet).polygon([T(x, z) for x, z in pts(lk)], fill=255)
        from PIL import ImageChops

        riv = ImageChops.subtract(riv, wet)
    img.paste(Image.new("RGB", img.size, C["river"]), (0, 0), riv)
    d = ImageDraw.Draw(img)
    # ---- inland lakes and ponds
    for l in F.get("lakes", []):
        if not inside(l["p"], 0):
            continue
        d.polygon(
            [T(x, z) for x, z in pts(l["p"])], fill=C["lake"], outline=C["lake_edge"], width=px(2)
        )
        counts["lakes"] = counts.get("lakes", 0) + 1
    # ---- buildings
    edge = mpp < 2.5
    for b in F.get("buildings", []):
        if not inside(b["p"], 0):
            continue
        d.polygon(
            [T(x, z) for x, z in pts(b["p"])],
            fill=C["landmark"] if b.get("n") else C["bld"],
            outline=C["bld_edge"] if edge else None,
        )
        counts["buildings"] = counts.get("buildings", 0) + 1

    # ---- roads: casings first, then fills, by class; tunnels dashed on top
    roads = [r for r in F.get("roads", []) if inside(r["p"])]
    boxes = F.get("replace", [])
    covered = lambda x, z: any(b[0] <= x <= b[2] and b[1] <= z <= b[3] for b in boxes)
    for r in G.get("roads", []):  # the game's own roads outside the official areas
        p = [v * 20 for v in r["p"]]
        if r["c"] in ROADS and inside(p) and not covered(p[0], p[1]):
            roads.append(dict(c=r["c"], p=p, n=""))

    def segs(r, want):  # runs of points whose flag (0 open, 1 bridge, 2 tunnel) matches
        b = r.get("b")
        P2 = pts(r["p"])
        if not b:
            return [P2] if want == 0 else []
        out, cur = [], []
        for i in range(len(P2) - 1):
            f = max(b[i], b[i + 1]) if i + 1 < len(b) else b[i]
            if f == want:
                cur = cur or [P2[i]]
                cur.append(P2[i + 1])
            elif cur:
                out.append(cur)
                cur = []
        if cur:
            out.append(cur)
        return out

    for stage in ("case", "fill"):
        for c in DRAW_ORDER:
            lab, hw, fill, case = ROADS[c]
            w = px(2 * hw, 1)
            for r in roads:
                if r["c"] != c:
                    continue
                for flag in (0, 1):
                    for s in segs(r, flag):
                        xy = [T(x, z) for x, z in s]
                        if stage == "case":
                            if flag == 1:
                                d.line(
                                    xy, fill=(40, 40, 40), width=w + 4 * ss, joint="curve"
                                )  # bridge: dark edges
                            elif case and w >= 3 * ss:
                                d.line(xy, fill=case, width=w + 2 * ss, joint="curve")
                        else:
                            d.line(xy, fill=fill, width=w, joint="curve")
            if stage == "fill":
                counts.setdefault("roads", 0)
    counts["roads"] = len(roads)
    for r in roads:  # tunnels: thin dashes
        for s in segs(r, 2):
            xy = [T(x, z) for x, z in s]
            dash(d, xy, (110, 110, 110), max(ss, px(ROADS[r["c"]][1]) // 2), 6 * ss, 5 * ss)
    # ---- railways: black with white dashes (tunnels left out)
    for r in F.get("rails", []):
        if not inside(r["p"]):
            continue
        for s in segs(r, 0) + segs(r, 1):
            xy = [T(x, z) for x, z in s]
            w = px(3, 2)
            d.line(xy, fill=C["rail"], width=w + 2 * ss, joint="curve")
            dash(d, xy, (255, 255, 255), w, 10 * ss, 10 * ss)
        counts["rails"] = counts.get("rails", 0) + 1
    # ---- national border
    for line in (G.get("border") or {}).get("line", []):
        p = [v * 20 for v in line]
        if inside(p):
            dash(d, [T(x, z) for x, z in pts(p)], C["border"], 3 * ss, 14 * ss, 8 * ss)
    # ---- where official swisstopo data replaces the game's own
    for b in boxes:
        d.rectangle([T(b[0], b[1]), T(b[2], b[3])], outline=C["box"], width=2 * ss)

    # ---- place names, biggest first, no overlaps
    if not a.no_labels:
        taken = []
        names = sorted(
            (
                n
                for n in F.get("names", [])
                if x0 <= n["x"] <= x1 and z0 <= n["z"] <= z1 and (mpp < 6 or n.get("m"))
            ),
            key=lambda n: -n.get("m", 0),
        )
        k = min(2.0, max(1.0, W / 2000))  # bigger names on big pictures
        fb, fs = font(round(15 * k * ss), True), font(round(11 * k * ss))
        for n in names:
            f = fb if n.get("m") else fs
            cx, cy = T(n["x"], n["z"])
            bb = d.textbbox((cx, cy), n["t"], font=f, anchor="mm", stroke_width=2 * ss)
            if any(
                not (bb[2] < t[0] or bb[0] > t[2] or bb[3] < t[1] or bb[1] > t[3]) for t in taken
            ):
                continue
            d.text(
                (cx, cy),
                n["t"],
                font=f,
                fill=C["text"],
                anchor="mm",
                stroke_width=2 * ss,
                stroke_fill=(255, 255, 255),
            )
            taken.append(bb)
        counts["names"] = len(taken)

    if ss > 1:
        img = img.resize((W, H), Image.Resampling.LANCZOS)
    if not a.no_legend:
        img = legend(img, mpp, (x0, z0, x1, z1), counts, F)
    out = a.out or os.path.join("maps", f"map_{tag}.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    img.save(out)
    lo0, la1 = LL(x0, z0)
    lo1, la0 = LL(x1, z1)
    print(
        f"{out}: {img.width}×{img.height} px, {mpp:.2f} m/px, {W_m / 1000:.1f} × {H_m / 1000:.1f} km, "
        f"lon {lo0:.4f}–{lo1:.4f}, lat {la0:.4f}–{la1:.4f}"
    )
    print("  " + ", ".join(f"{v} {k}" for k, v in counts.items()))


def dash(d, xy, fill, width, on, off):
    """Dashed polyline (Pillow has none)."""
    run, draw = 0.0, True
    for (ax, ay), (bx, by) in zip(xy, xy[1:]):
        L = math.hypot(bx - ax, by - ay)
        t = 0.0
        while t < L:
            step = min((on if draw else off) - run, L - t)
            if draw:
                k0, k1 = t / L, (t + step) / L
                d.line(
                    [
                        (ax + (bx - ax) * k0, ay + (by - ay) * k0),
                        (ax + (bx - ax) * k1, ay + (by - ay) * k1),
                    ],
                    fill=fill,
                    width=width,
                )
            t += step
            run += step
            if run >= (on if draw else off) - 1e-6:
                run, draw = 0.0, not draw


def legend(img, mpp, box, counts, F):
    """Panel under the map: legend, scale bar, north arrow, counts and sources."""
    W = img.width
    k = max(1.0, W / 1600)
    q = lambda v: round(v * k)
    ph = q(150)
    out = Image.new("RGB", (W, img.height + ph), (255, 255, 255))
    out.paste(img, (0, 0))
    d = ImageDraw.Draw(out)
    y0 = img.height
    f, fb = font(q(13)), font(q(15), True)
    d.line([(0, y0), (W, y0)], fill=(180, 180, 180), width=1)
    items = [
        ("Lake", "poly", C["lake"]),
        ("Forest", "poly", C["forest"]),
        ("Building", "poly", C["bld"]),
        ("Landmark", "poly", C["landmark"]),
        ("River", "line", C["river"]),
        ("Motorway", "line", ROADS[0][2]),
        ("Main road", "line", ROADS[2][2]),
        ("Road", "line", (255, 255, 255)),
        ("Path / track", "line", ROADS[4][2]),
        ("Railway", "rail", C["rail"]),
        ("Border", "line", C["border"]),
        ("Official data", "box", C["box"]),
    ]
    x, y = q(16), y0 + q(14)
    for lab, kind, col in items:
        if kind == "poly":
            d.rectangle([x, y + q(2), x + q(22), y + q(14)], fill=col, outline=(120, 120, 120))
        elif kind == "box":
            d.rectangle([x, y + q(2), x + q(22), y + q(14)], outline=col, width=q(2))
        elif kind == "rail":
            d.line([(x, y + q(8)), (x + q(22), y + q(8))], fill=col, width=q(5))
            d.line([(x + q(6), y + q(8)), (x + q(14), y + q(8))], fill=(255, 255, 255), width=q(3))
        else:
            d.line([(x, y + q(8)), (x + q(22), y + q(8))], fill=(120, 120, 120), width=q(7))
            d.line([(x, y + q(8)), (x + q(22), y + q(8))], fill=col, width=q(5))
        d.text((x + q(30), y + q(8)), lab, font=f, fill=C["text"], anchor="lm")
        y += q(22)
        if y > y0 + ph - q(30):
            x += q(150)
            y = y0 + q(14)
    # scale bar: a round length near a fifth of the width (capped at 300 px before scaling)
    target = min(W * 0.2, q(300)) * mpp
    L = max(
        v
        for v in (10, 20, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 50000)
        if v <= max(target, 10)
    )
    bl = L / mpp
    bx, by = W - bl - q(70), y0 + q(40)
    for i in range(4):
        d.rectangle(
            [bx + bl * i / 4, by, bx + bl * (i + 1) / 4, by + q(8)],
            fill=(30, 30, 30) if i % 2 == 0 else (255, 255, 255),
            outline=(30, 30, 30),
        )
    d.text((bx, by + q(14)), "0", font=f, fill=C["text"], anchor="mt")
    d.text(
        (bx + bl, by + q(14)),
        f"{L / 1000:g} km" if L >= 1000 else f"{L:g} m",
        font=f,
        fill=C["text"],
        anchor="mt",
    )
    nx, ny = W - q(30), y0 + q(30)  # north arrow
    d.polygon(
        [(nx, ny - q(14)), (nx - q(8), ny + q(10)), (nx, ny + q(4)), (nx + q(8), ny + q(10))],
        fill=(30, 30, 30),
    )
    d.text((nx, ny + q(14)), "N", font=fb, fill=C["text"], anchor="mt")
    x0, z0, x1, z1 = box
    lo0, la1 = LL(x0, z0)
    lo1, la0 = LL(x1, z1)
    info = [
        f"{(x1 - x0) / 1000:.1f} × {(z1 - z0) / 1000:.1f} km · {mpp:.2f} m/px · lon {lo0:.4f}–{lo1:.4f} · lat {la0:.4f}–{la1:.4f}",
        " · ".join(f"{v:,} {k}" for k, v in counts.items()),
        "Sources: "
        + ", ".join(
            sorted(
                {
                    (s.get("source") or "").split(",")[0]
                    if (s.get("source") or "").startswith("swiss")
                    else "topographic map pieces"
                    for s in F.get("sources", [])
                }
            )
        )
        + " · Lake shore and other roads: OpenStreetMap contributors",
    ]
    for i, t in enumerate(info):
        d.text((W - q(16), y0 + q(78) + i * q(20)), t, font=f, fill=(80, 80, 80), anchor="rm")
    return out


if __name__ == "__main__":
    main()
