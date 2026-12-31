#!/usr/bin/env python3
"""
make_realistic.py — the Dorigny treatment for any Swiss place: aerial-photo ground, every building at its real height with
its real roof seen from the air, facades with relief and shine, and people walking the paths.

  uv run python tools/realistic/make_realistic.py "Delémont"
  uv run python tools/realistic/make_realistic.py "Vevey" --size 2000
  uv run python tools/realistic/make_realistic.py "Sion" --center 7.3430,46.2262 --size 5000   # the town and its airport in one square
  uv run python tools/realistic/make_realistic.py "Ecublens" --size 3000 --slug dorigny      # reuse an area already fetched

Run from the repository root. Steps (each is skipped if its output already exists, unless --force):
  1. the place (swisstopo place-name search, town centre) and its official data (tools/swisstopo/fetch_swisstopo.py);
  2. aerial photos for the square (tools/swisstopo/fetch_ortho.py, SWISSIMAGE 10 cm at 0.5 m);
  3. building heights: swissSURFACE3D (the surface model: roofs, 0.5 m, read at 1 m) minus the ground (swissALTI3D), for every
     official footprint in the square; a roof is pitched when its top is well above its eaves, flat otherwise;
  4. the models (tools/realistic/build_realistic.py, in Blender): walls with facade textures chosen by height and size,
     relief and shine maps, hipped roofs on rectangular pitched buildings, flat roofs elsewhere; every roof is textured with
     the aerial photo, so its real colour, tiles, skylights and solar panels show from above;
  5. data/realistic.json, read by index.html: the game loads the models, hides its plain footprints there (collisions stay)
     and sends people out on the paths.
Then reload the page. Hand-made landmarks (Dorigny, Genève, Montreux) keep their place: their footprints are left out.

Needs: pip install rasterio pyproj numpy opencv-python requests shapely pillow, and Blender 4.2+ (the `blender` command,
/Applications/Blender.app, $BLENDER, or the bpy module).
Data © swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import argparse
import concurrent.futures as cf
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from typing import Any

import cv2
import numpy as np
import rasterio
import requests
from pyproj import Transformer
from rasterio.enums import Resampling
from shapely.geometry import Polygon

HERE = os.path.dirname(os.path.abspath(__file__))
SWT = os.path.join(os.path.dirname(HERE), "swisstopo")
sys.path.insert(0, SWT)
sys.path.append(os.path.dirname(HERE))
import ktx2

LON0, LAT0, KX, KZ, LAKE = 6.55, 46.40, 76600, 111200, 372.0
STAC: str = (
    "https://data.geo.admin.ch/api/stac/v1/collections/ch.swisstopo.swisssurface3d-raster/items"
)
TO_LV, TO_LL = (
    Transformer.from_crs(4326, 2056, always_xy=True),
    Transformer.from_crs(2056, 4326, always_xy=True),
)


def P(lon, lat):
    return ((lon - LON0) * KX, -(lat - LAT0) * KZ)


def slug(s):
    return re.sub(
        r"[^a-z0-9]+",
        "",
        unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().split("(")[0],
    )


def run(*cmd):
    print("»", " ".join(cmd), flush=True)
    if subprocess.run(cmd).returncode:
        sys.exit("failed: " + " ".join(cmd))


def dsm_mosaic(e0, n0, e1, n1, res=1.0):
    """swissSURFACE3D over an LV95 box, newest sheet per km, read at `res` metres from the cloud-optimised files."""
    lo0, la0 = TO_LL.transform(e0, n0)
    lo1, la1 = TO_LL.transform(e1, n1)
    best = {}
    url = f"{STAC}?bbox={lo0},{la0},{lo1},{la1}&limit=100"
    while url:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        d = r.json()
        for f in d["features"]:
            yr, key = f["id"].split("_")[1], f["id"].split("_")[2]
            href = next((a["href"] for k, a in f["assets"].items() if k.endswith(".tif")), None)
            if href and (key not in best or yr > best[key][0]):
                best[key] = (yr, href)
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
    W, H = int((e1 - e0) / res), int((n1 - n0) / res)
    mos = np.full((H, W), np.nan, np.float32)
    n = int(1000 / res)

    def get(item):
        key, (yr, href) = item
        with rasterio.open("/vsicurl/" + href) as s:
            return key, s.read(1, out_shape=(n, n), resampling=Resampling.average)

    with cf.ThreadPoolExecutor(8) as ex:
        for key, a in ex.map(get, best.items()):
            ke, kn = (int(v) * 1000 for v in key.split("-"))
            c0, r0 = int((ke - e0) / res), int((n1 - (kn + 1000)) / res)
            ra, rb, ca, cb = max(0, r0), min(H, r0 + n), max(0, c0), min(W, c0 + n)
            if ra < rb and ca < cb:
                mos[ra:rb, ca:cb] = a[ra - r0 : rb - r0, ca - c0 : cb - c0]
    print(f"  surface model: {len(best)} sheets, {W} × {H} at {res:g} m", flush=True)
    return mos


def dem_sampler(area):
    m = json.load(open(f"data/dem_{area}.json"))
    h = np.fromfile(f"data/dem_{area}.bin", np.float32).reshape(m["H"], m["W"])

    def at(x, z):
        fx, fz = (x - m["x0"]) / m["st"], (z - m["z0"]) / m["st"]
        i, j = int(fx), int(fz)
        if not (0 <= i < m["W"] - 1 and 0 <= j < m["H"] - 1):
            return None
        u, v = fx - i, fz - j
        a, b, c, d = h[j, i], h[j, i + 1], h[j + 1, i], h[j + 1, i + 1]
        r = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
        return None if not np.isfinite(r) else float(r)

    return at


def ensure_textures():
    """Facade textures come from tools/montreux/tex.py and tex_dorigny.py; relief and shine maps are added here when missing."""
    mdir = os.path.join(os.path.dirname(HERE), "montreux")
    tdir = os.path.join(mdir, "tex")
    if not os.path.exists(os.path.join(tdir, "fac_villa.png")):
        run(sys.executable, os.path.join(mdir, "tex.py"))
    if not os.path.exists(os.path.join(tdir, "dor_unil2.png")):
        run(sys.executable, os.path.join(mdir, "tex_dorigny.py"))
    from PIL import Image, ImageFilter

    if not os.path.exists(
        os.path.join(tdir, "real_tiles.png")
    ):  # neutral roof textures, tinted per building in the game
        rng = np.random.default_rng(3)
        im = np.full((512, 512), 170, np.uint8)
        for r in range(8):
            for k in range(-1, 12):
                x0 = k * 48 + (r % 2) * 24
                v = int(rng.integers(140, 200))
                cv2.rectangle(im, (x0 + 1, r * 64), (x0 + 46, r * 64 + 70), v, -1)
            cv2.line(im, (0, r * 64 + 62), (512, r * 64 + 62), 90, 3)
        cv2.imwrite(os.path.join(tdir, "real_tiles.png"), cv2.GaussianBlur(im, (3, 3), 0))
        g = (rng.normal(160, 18, (512, 512))).clip(0, 255).astype(np.uint8)
        cv2.imwrite(os.path.join(tdir, "real_gravel.png"), cv2.GaussianBlur(g, (3, 3), 0))
    for n in (
        "fac_villa",
        "fac_riviera",
        "fac_riviera2",
        "fac_vigneron",
        "fac_modern",
        "fac_modern2",
        "fac_casino",
    ):
        src = os.path.join(tdir, n + ".png")
        if not os.path.exists(src) or os.path.exists(os.path.join(tdir, n + "_n.png")):
            continue
        a = np.asarray(Image.open(src).convert("RGB")).astype(np.float32) / 255
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        lum = a.mean(2)
        glass = (b > r + 0.05) & (lum < 0.5)  # the panes drawn by tex.py are dark and bluish
        grown = (
            np.asarray(
                Image.fromarray((glass * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(13))
            )
            > 0
        )
        frame = grown & ~glass
        H = np.where(glass, 0.0, np.where(frame, 0.55, 0.4 + lum * 0.12))
        H = (
            np.asarray(
                Image.fromarray((H * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
            ).astype(np.float32)
            / 255
        )
        k = 0.15 / (4.0 / a.shape[1])
        gy, gx = np.gradient(H)
        nrm = np.dstack([-gx * k, gy * k, np.ones_like(H)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        Image.fromarray(((nrm * 0.5 + 0.5) * 255).astype(np.uint8)).save(
            os.path.join(tdir, n + "_n.png")
        )
        rough = np.where(glass, 0.08, np.where(frame, 0.45, 0.9))
        metal = np.where(glass, 0.0, np.where(frame, 0.5, 0.0))
        Image.fromarray(
            (np.dstack([np.zeros_like(rough), rough, metal]) * 255).astype(np.uint8)
        ).save(os.path.join(tdir, n + "_r.png"))
        print("  relief maps for", n, flush=True)


def find_blender():
    for c in (
        os.environ.get("BLENDER"),
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
    ):
        if c and os.path.exists(c):
            return [c, "-b", "--python"]
    try:
        for py in ("python3.13", "python3.12", "python3.11", sys.executable):
            exe = shutil.which(py) or py
            if subprocess.run([exe, "-c", "import bpy"], capture_output=True).returncode == 0:
                return [exe]
    except Exception:
        pass
    sys.exit("Blender not found: install it, or set BLENDER=/path/to/blender")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("place")
    ap.add_argument(
        "--size", type=float, default=2500, help="side of the square in metres (default 2500)"
    )
    ap.add_argument(
        "--slug",
        help="area name (default: from the place); reuses data/dem_<slug> and maps/extracted/swisstopo_<slug>",
    )
    ap.add_argument(
        "--res", type=float, help="aerial photo metres per pixel (default 0.5, or 0.75 above 3 km)"
    )
    ap.add_argument(
        "--center",
        help="lon,lat of the middle of the square (default: the place itself), e.g. to take in a town and its airport",
    )
    ap.add_argument("--name", help="name shown in the game (default: from the place)")
    ap.add_argument("--force", action="store_true", help="redo every step")
    a = ap.parse_args()
    import fetch_swisstopo as FS

    r = FS.find_place(a.place)
    lon, lat = TO_LL.transform(r["y"], r["x"])
    bold = re.search(r"<b>(.*?)</b>", r["label"], re.S)
    name = (bold.group(1) if bold else a.place).split("(")[0].split("|")[0].strip()
    name = a.name or name
    key = a.slug or slug(name)
    half = a.size / 2
    if a.center:
        lon, lat = map(float, a.center.split(","))
    cx, cz = P(lon, lat)

    # 1. official data around the place (a bigger square, so roads and terrain carry on beyond the realistic part)
    gjf = f"maps/extracted/swisstopo_{key}.geojson"
    if a.force or not os.path.exists(gjf):
        S = int(max(4000, a.size + 1500))
        e, n = TO_LV.transform(lon, lat)
        area = (
            ["--bbox", f"{e - S / 2:.0f},{n - S / 2:.0f},{e + S / 2:.0f},{n + S / 2:.0f}"]
            if a.center
            else ["--near", a.place, "--size", str(S)]
        )
        run(sys.executable, os.path.join(SWT, "fetch_swisstopo.py"), key, *area)
    gj = json.load(open(gjf))
    # centre on the town's own label when the map has one
    fold = lambda t: (
        unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().strip()
    )
    for f in gj["features"] if not a.center else []:
        p = f["properties"]
        if (
            p["kind"] == "name"
            and p.get("major")
            and any(fold(n) == fold(name) for n in (p.get("name") or "").split("|"))
        ):
            lon, lat = f["geometry"]["coordinates"][:2]
            cx, cz = P(lon, lat)
            break
    x0, x1, z0, z1 = cx - half, cx + half, cz - half, cz + half
    lo0, la1 = LON0 + x0 / KX, LAT0 - z0 / KZ
    lo1, la0 = LON0 + x1 / KX, LAT0 - z1 / KZ
    print(
        f'{name}: realistic square {a.size:.0f} m round {lon:.5f} E, {lat:.5f} N (area "{key}")',
        flush=True,
    )

    # 2. aerial photos
    if a.force or not os.path.exists(f"data/ortho_{key}"):
        res = a.res or (
            0.5 if a.size <= 3000 else 0.75
        )  # big squares: a coarser photo keeps the download reasonable
        run(
            sys.executable,
            os.path.join(SWT, "fetch_ortho.py"),
            key,
            "--bbox",
            f"{lo0:.6f},{la0:.6f},{lo1:.6f},{la1:.6f}",
            "--res",
            str(res),
        )
    orth = json.load(open("data/ortho.json"))[key]

    # 3. heights from the surface model
    skip = []
    protect = (
        json.load(open(os.path.join(HERE, "protect.json")))
        if os.path.exists(os.path.join(HERE, "protect.json"))
        else []
    )
    for q in protect:  # hand-made landmarks: a circle round each
        px, pz = P(q["lon"], q["lat"])
        skip.append(
            [
                (px + q["r"] * math.cos(t / 8 * math.pi), pz + q["r"] * math.sin(t / 8 * math.pi))
                for t in range(16)
            ]
        )
    for fn in glob.glob(
        os.path.join(os.path.dirname(HERE), "montreux", "*_footprints.json")
    ):  # hand-made landmarks keep their place
        for v in json.load(open(fn)).values():
            pts = v["polys"][0]
            skip.append([(v["x"] + px, v["z"] - py) for px, py in pts])

    def in_poly(x, z, poly):
        c = False
        for i in range(len(poly)):
            (ax, az), (bx, bz) = poly[i], poly[i - 1]
            if (az > z) != (bz > z) and x < (bx - ax) * (z - az) / (bz - az) + ax:
                c = not c
        return c

    blds = []
    for f in gj["features"]:
        if f["properties"]["kind"] != "building" or f["geometry"]["type"] != "Polygon":
            continue
        ll = f["geometry"]["coordinates"][0]
        g = [P(*c[:2]) for c in ll]
        mx, mz = sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)
        if not (x0 < mx < x1 and z0 < mz < z1) or any(in_poly(mx, mz, s) for s in skip):
            continue
        sp = (
            Polygon(g).buffer(0).simplify(0.45)
        )  # outlines lose the sub-half-metre wiggles: far fewer faces
        if sp.geom_type != "Polygon" or sp.area < 6:
            continue
        g = list(sp.exterior.coords)[:-1]
        ll = [[LON0 + x / KX, LAT0 - z / KZ] for x, z in g]
        blds.append((ll, g, f["properties"].get("name")))
    if not blds:
        sys.exit("no buildings on the map in this square")
    lvs = [TO_LV.transform(*c[:2]) for b in blds for c in b[0]]
    E0, E1 = min(p[0] for p in lvs) - 20, max(p[0] for p in lvs) + 20
    N0, N1 = min(p[1] for p in lvs) - 20, max(p[1] for p in lvs) + 20
    dsm = dsm_mosaic(E0, N0, E1, N1)
    ground = dem_sampler(key)
    out = []
    flat_n = 0
    TS, odir = orth["size"], orth["dir"]
    tiles = {}

    def photo(i, j):
        if (i, j) not in tiles:
            im = ktx2.read_tile(odir, i, j)
            tiles[(i, j)] = None if im is None else np.asarray(im)
        return tiles[(i, j)]

    def roof_colour(g):
        poly = Polygon(g).buffer(-1.5)
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda q: q.area)
        if poly.is_empty:
            poly = Polygon(g).buffer(0)
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda q: q.area)
        mx, mz = poly.centroid.x, poly.centroid.y
        i, j = math.floor(mx / TS), math.floor(mz / TS)
        im = photo(i, j)
        if im is None:
            return None
        res = TS / im.shape[1]
        px = np.array(
            [((x - i * TS) / res, (z - j * TS) / res) for x, z in poly.exterior.coords], np.int32
        )
        m = np.zeros(im.shape[:2], np.uint8)
        cv2.fillPoly(m, [px], 1)
        v = im[m > 0]
        return None if len(v) < 6 else [int(c) for c in np.median(v, 0)]

    for ll, g, nm in blds:
        lv = np.array([TO_LV.transform(*c[:2]) for c in ll])
        px = np.stack([(lv[:, 0] - E0), (N1 - lv[:, 1])], 1).astype(np.int32)
        mask = np.zeros(dsm.shape, np.uint8)
        bx0, by0 = np.maximum(px.min(0) - 2, 0)
        bx1, by1 = px.max(0) + 3
        sub = mask[by0:by1, bx0:bx1]
        cv2.fillPoly(sub, [px - [bx0, by0]], 1)
        vals = dsm[by0:by1, bx0:bx1][sub > 0]
        vals = vals[np.isfinite(vals)]
        gs = [ground(*p) for p in g]
        gs = [v for v in gs if v is not None]
        if not gs:
            continue
        base = min(gs)
        if vals.size < 4:
            top, eave = base + LAKE + 6, base + LAKE + 6
        else:
            top, eave = np.percentile(vals, 92), np.percentile(vals, 35)
        h_top = float(top - LAKE - base)
        h_eave = float(eave - LAKE - base)
        if h_top < 2.2:
            continue  # carports, shelters, demolished: nothing standing there
        h_top = min(h_top, 150)
        pitch = h_top - h_eave
        flat = pitch < 1.6 or h_top > 30
        if flat:
            flat_n += 1
        wall = h_top if flat else max(2.4, h_top - min(pitch * 1.6, h_top * 0.55))
        out.append(
            dict(
                p=[round(v, 2) for q in g for v in q],
                base=round(base, 2),
                wall=round(wall, 2),
                top=round(h_top, 2),
                flat=flat,
                name=nm,
                rc=roof_colour(g),
            )
        )
    print(
        f"  {len(out)} buildings ({flat_n} flat roofs, {len(out) - flat_n} pitched), heights {min(b['top'] for b in out):.0f}–{max(b['top'] for b in out):.0f} m",
        flush=True,
    )
    os.makedirs("data", exist_ok=True)
    spec: dict[str, Any] = dict(
        area=key,
        name=name,
        origin=[round(cx, 1), round(cz, 1)],
        box=[x0, z0, x1, z1],
        ortho=dict(dir=orth["dir"], size=orth["size"]),
        buildings=out,
    )
    json.dump(spec, open(f"data/real_{key}.json", "w"))

    # 4. models
    ensure_textures()
    run(
        *find_blender(),
        os.path.join(HERE, "build_realistic.py"),
        "--",
        os.path.abspath(f"data/real_{key}.json"),
        os.path.abspath(f"data/real_{key}.glb"),
    )

    ktx2.model(f"data/real_{key}.glb")

    # 5. the game's list of realistic areas
    fn = "data/realistic.json"
    R = json.load(open(fn)) if os.path.exists(fn) else {}
    R.setdefault(key, {}).update(  # keep what other tools noted here, such as trees.py's trees
        name=name,
        glb=f"data/real_{key}.glb",
        origin=spec["origin"],
        box=[round(v, 1) for v in spec["box"]],
        ortho=orth["dir"],
        tile=orth["size"],
    )
    json.dump(R, open(fn, "w"), indent=1, ensure_ascii=False)
    print(
        f'done: {fn} updated. Reload the page; if {name} is not a start town yet: uv run python tools/swisstopo/add_start.py "{a.place}" --no-fetch'
    )


if __name__ == "__main__":
    main()
