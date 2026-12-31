#!/usr/bin/env python3
"""
castle.py: build any Swiss castle for the game from swisstopo's survey, the way Château de Chillon was built.

    uv run --with opencv-python-headless --with scipy --with triangle python tools/castle/castle.py "Château d'Aigle"
    uv run ... tools/castle/castle.py "Schloss Thun" --flag none
    uv run ... tools/castle/castle.py "Grandson château" --slug grandson --radius 60
    uv run ... tools/castle/castle.py chillon                      # rebuild one already set up (sites/chillon/site.json)

What it does (each step is its own script in tools/castle/, run in build/castles/<slug>/):
  0. finds the castle: swisstopo's place search ("Historisches Areal ..." first), or --lonlat
  1. fetch.py      surface and ground models (0.5 m) and the 10 cm aerial photo for a box round it
  2. outline.py    the castle's outline: where the surface stands 3 m above the ground, near the point
  2b. lod2.py      swisstopo's 3D building model (swissBUILDINGS3D 3.0) for it; if it covers the castle, steps 3-4 are
                   skipped and 5 is fit_lod2.py (walls into the ground, eaves, windows, flag on swisstopo's roofs)
  3. facets.py     the roofs split into flat faces
  4. towers.py     round towers (cones) and square towers (pyramid and hipped roofs); landmarks for photos
  5. fit.py        clean shapes: exact roof planes with sharp ridges, towers, walls, eaves, windows, machicolations,
                   chimneys, bridges (from site.json) and a flag on the keep
  6. build.py      the model, in Blender: data/real_<slug>_base.glb
  7. walls_plan.py the walls that can take a photo (for mark.html and solve_photo.py)
  8. apply_marks.py the photos marked on walls, if any: data/real_<slug>.glb
  --village: every building within --radius instead of one castle (see the README), the aerial photo on the ground.
  9. with --render: render_prep.py + render_blender.py, pictures of the castle in its town and landscape (2 km of
                   terrain, aerial photos, swisstopo's buildings, trees, lake, sky): build/castles/<slug>/render/
  and adds the castle to data/realistic.json, so the game loads it (reload the page).

Settings are kept in tools/castle/sites/<slug>/site.json; edit it and run again. Options given on the command line are
saved there too. Bridges, for example, are traced by hand from the aerial photo (see Chillon's).
With --photos it also fetches openly licensed photos of the castle (tools/realistic/fetch_photos.py, needs internet
access to Wikimedia Commons) into data/photos_<slug>/, for marking walls (README.md).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))
import ktx2

WORDS = ("chateau", "schloss", "castello", "burg", "chasté", "chaste")


CANTON_FLAGS = dict(
    VD="vaud", FR="fribourg", VS="valais", GE="geneva", TI="ticino", SO="solothurn", ZG="zug"
)


def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(
        r"\b(chateau|schloss|castello|burg|de|du|des|d|von|la|le|les|di)\b",
        " ",
        s.replace("'", " "),
    )
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "castle"


def search(text):
    q = urllib.parse.urlencode(dict(searchText=text, type="locations", limit=8, sr=4326))
    with urllib.request.urlopen(
        "https://api3.geo.admin.ch/rest/services/api/SearchServer?" + q, timeout=30
    ) as r:
        return [x["attrs"] for x in json.load(r).get("results", [])]


def locate(name):
    """The castle's point: a 'Historisches Areal' (historic site) from swisstopo's names if there is one."""
    plain = re.sub("<[^>]+>", "", name)
    town = slugify(plain).replace("_", " ")
    tries = [plain, f"{town} château", f"{town} schloss", f"{town} castello", f"{town} burg"]
    seen = []
    for t in tries:
        for a in search(t):
            label = re.sub("<[^>]+>", "", a["label"])
            seen.append(label)
            if (
                a.get("objectclass") == "TLM_NUTZUNGSAREAL"
                and label.startswith("Historisches Areal")
                and town.split()[0][:4] in slugify(label)
            ):
                return a["lon"], a["lat"], label
    # some castles are only named as the hill they stand on or as a church (Valère, Tourbillon): the name must match exactly
    for a in search(town):
        label = re.sub("<[^>]+>", "", a["label"])
        seen.append(label)
        m = re.match(
            r"<i>(Huegel|Sakrales Gebaeude|Historisches Areal)</i>\s*<b>(.*?)</b>", a["label"]
        )
        if m and slugify(m.group(2)).replace("_", " ") == town:
            return a["lon"], a["lat"], label
    raise SystemExit(
        f'could not find "{name}" as a historic site; give --lonlat lon,lat (seen: {", ".join(seen[:6])})'
    )


def find_blender():
    for c in (
        os.environ.get("BLENDER"),
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
    ):
        if c and os.path.exists(c):
            return [c, "-b", "--python"]
    for py in ("python3.13", "python3.12", "python3.11", sys.executable):
        exe = shutil.which(py) or py
        try:
            if subprocess.run([exe, "-c", "import bpy"], capture_output=True).returncode == 0:
                return [exe]
        except OSError:
            pass
    sys.exit("Blender not found: install it, or set BLENDER=/path/to/blender")


def contact_sheet(bd, slug):
    import cv2
    import numpy as np

    rd = os.path.join(bd, "render")
    names = json.load(open(os.path.join(rd, "scene.json")))["cams"]
    ims = [cv2.imread(os.path.join(rd, f"{slug}_{c['name']}.jpg")) for c in names]
    ims = [i for i in ims if i is not None]
    if not ims:
        return
    w = 800
    ims = [cv2.resize(i, (w, int(i.shape[0] * w / i.shape[1]))) for i in ims]
    rows = [
        np.hstack(ims[k : k + 2] + [np.zeros_like(ims[0])] * (2 - len(ims[k : k + 2])))
        for k in range(0, len(ims), 2)
    ]
    p = os.path.join(rd, f"{slug}_all.jpg")
    cv2.imwrite(p, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(
        "renders:", os.path.relpath(rd, ROOT), f"({len(ims)} views, all on {os.path.basename(p)})"
    )


def run(cmd, cwd):
    print(">", " ".join(os.path.basename(c) if i < 2 else c for i, c in enumerate(cmd)), flush=True)
    r = subprocess.run(cmd, cwd=cwd)
    if r.returncode:
        sys.exit(f"step failed: {' '.join(cmd)}")


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "place",
        help='castle name ("Château d\'Aigle", "Schloss Thun") or the slug of one already set up',
    )
    ap.add_argument("--slug", help="short name for files (default: from the name)")
    ap.add_argument("--lonlat", help="the castle's point, lon,lat, if the name is not found")
    ap.add_argument(
        "--size", type=float, help="side of the square fetched round it, metres (default 240)"
    )
    ap.add_argument(
        "--radius",
        type=float,
        help="the castle lies within this many metres of its point (default 80)",
    )
    ap.add_argument(
        "--core",
        type=float,
        help="its buildings reach within this many metres of the point (default 25)",
    )
    ap.add_argument(
        "--flag",
        help="flag on the keep: swiss, vaud, fribourg, valais, geneva, ticino, solothurn, zug or none (default: the canton's, from the place search; else swiss)",
    )
    ap.add_argument(
        "--walls",
        help="stone (default), plaster (walls rendered in lime, as at Gruyères) or wood (chalets, as at Tanay)",
    )
    ap.add_argument(
        "--roof",
        help="auto (default: swisstopo's building model if it covers the castle, else fitted to the survey), lod2, planes, or model (ruins: every building of the model within --core metres of the point)",
    )
    ap.add_argument("--replaces", help="hand-built model the game should hide: chillon or blonay")
    ap.add_argument(
        "--photos",
        action="store_true",
        help="also fetch openly licensed photos (Wikimedia Commons, Mapillary)",
    )
    ap.add_argument(
        "--refetch",
        action="store_true",
        help="download the survey again even if it is in the build folder",
    )
    ap.add_argument(
        "--no-terrain",
        action="store_true",
        help="do not fetch real terrain round the castle for the game (see below)",
    )
    ap.add_argument(
        "--from",
        dest="start",
        default="fetch",
        help="start at this step: fetch, outline, facets, towers, fit, build, walls, marks, render",
    )
    ap.add_argument(
        "--village",
        action="store_true",
        help="a whole village or town: every building within --radius (default 250 m) of the point, from swisstopo's model, "
        "with plastered walls, shutters, doors and shop windows on the streets, and the aerial photo on the ground",
    )
    ap.add_argument(
        "--render",
        nargs="?",
        const="good",
        choices=("quick", "good", "best"),
        help="also make pictures of the castle in its setting (Blender, Cycles): quick, good (default) or best",
    )
    a = ap.parse_args()

    known = os.path.join(HERE, "sites", a.place, "site.json")
    S = json.load(open(known)) if os.path.exists(known) else {}
    slug = a.slug or S.get("slug") or slugify(a.place)
    sp = os.path.join(HERE, "sites", slug, "site.json")
    if not S and os.path.exists(sp):
        S = json.load(open(sp))
    S.setdefault("name", a.place if not os.path.exists(known) else slug)
    S["slug"] = slug
    for k in ("size", "radius", "core", "flag", "walls", "roof", "replaces"):
        if getattr(a, k) is not None:
            S[k] = getattr(a, k)
    if a.village:
        S["area"] = True
        for k, v in (
            ("size", 600.0),
            ("radius", 250.0),
            ("flag", "none"),
            ("walls", "plaster"),
            ("roof", "lod2"),
        ):
            S.setdefault(k, v)
    S.setdefault("size", 240.0)
    S.setdefault("radius", 80.0)
    S.setdefault("core", 25.0)
    if a.lonlat:
        S["lon"], S["lat"] = map(float, a.lonlat.split(","))
    if "lon" not in S and S.get("area"):
        r = search(S["name"])
        if not r:
            sys.exit(f'could not find "{S["name"]}"; give --lonlat lon,lat')
        S["lon"], S["lat"], label = r[0]["lon"], r[0]["lat"], re.sub("<[^>]+>", "", r[0]["label"])
        print(f"found: {label}")
    if "lon" not in S:
        S["lon"], S["lat"], label = locate(S["name"])
        print(f"found: {label} at {S['lon']:.5f} E, {S['lat']:.5f} N")
        m = re.search(r"\((\w\w)\)", re.sub("<[^>]+>", "", label))
        if "flag" not in S and m and m.group(1).upper() in CANTON_FLAGS:
            S["flag"] = CANTON_FLAGS[m.group(1).upper()]  # the canton's flag
    S.setdefault("flag", "swiss")
    from pyproj import Transformer

    E, N = Transformer.from_crs(4326, 2056, always_xy=True).transform(S["lon"], S["lat"])
    hx, hy = S.get("half") or (
        S["size"] / 2,
        S["size"] / 2,
    )  # "half": [east-west, north-south] for a box that is not square
    S["centre"] = [round(E, 2), round(N, 2)]
    S["box"] = [round(E - hx, 2), round(N - hy, 2), round(E + hx, 2), round(N + hy, 2)]
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    json.dump(S, open(sp, "w"), indent=1, ensure_ascii=False)
    bd = os.path.join(ROOT, "build", "castles", slug)
    os.makedirs(bd, exist_ok=True)
    json.dump(S, open(os.path.join(bd, "site.json"), "w"), indent=1, ensure_ascii=False)
    print(
        f"{S['name']} ({slug}): {S['box'][2] - S['box'][0]:.0f} x {S['box'][3] - S['box'][1]:.0f} m, castle within {S['radius']:.0f} m, build folder {os.path.relpath(bd, ROOT)}"
    )

    steps = ["fetch", "outline", "facets", "towers", "fit", "build", "walls", "marks", "render"]
    if a.start == "render":
        a.render = a.render or "good"
    if a.start not in steps:
        sys.exit(f"--from: one of {', '.join(steps)}")
    todo = steps[steps.index(a.start) :]
    py = sys.executable
    T = lambda f: os.path.join(HERE, f)
    if "fetch" in todo and (
        a.refetch
        or not os.path.exists(os.path.join(bd, "top.npy"))  # the last file fetch.py writes
        or json.load(open(os.path.join(bd, "box.json")))
        != dict(zip(("e0", "n0", "e1", "n1"), S["box"]))
    ):
        run([py, T("fetch.py")], bd)
    for sg in S.get("signs", []):  # signs: found by their street address
        if "lv" not in sg:
            r = [x for x in search(sg["address"]) if x.get("origin") == "address"] or search(
                sg["address"]
            )
            if r:
                sg["lv"] = [
                    round(c, 2)
                    for c in Transformer.from_crs(4326, 2056, always_xy=True).transform(
                        r[0]["lon"], r[0]["lat"]
                    )
                ]
                print("sign", sg["text"], "at", re.sub("<[^>]+>", "", r[0]["label"]))
            else:
                print("sign", sg["text"], ": address not found")
    json.dump(S, open(sp, "w"), indent=1, ensure_ascii=False)
    json.dump(S, open(os.path.join(bd, "site.json"), "w"), indent=1, ensure_ascii=False)
    if "outline" in todo:
        if not S.get("area"):
            run([py, T("outline.py")], bd)
        if os.path.exists(os.path.join(bd, "outline_dsm.pkl")):
            os.remove(os.path.join(bd, "outline_dsm.pkl"))
        run([py, T("lod2.py")], bd)  # swisstopo's building model, where it covers the castle
    lod2 = os.path.exists(os.path.join(bd, "lod2.json")) and S.get("roof", "auto") != "planes"
    for st, f in (
        ("facets", "facets.py"),
        ("towers", "towers.py"),
        ("fit", "fit_lod2.py" if lod2 else "fit.py"),
    ):
        if st in todo and not (lod2 and st in ("facets", "towers")):
            run([py, T(f)], bd)
    base = os.path.join(ROOT, "data", f"real_{slug}_base.glb")
    glb = os.path.join(ROOT, "data", f"real_{slug}.glb")
    if "build" in todo:
        if not os.path.exists(T("stone.png")):
            run([py, T("stone_tex.py"), T("stone.png")], bd)
        if not os.path.exists(T("plaster.png")):
            run([py, T("plaster_tex.py"), T("plaster.png")], bd)
        run(find_blender() + [T("build.py"), "--", "mesh.json", "ortho_roof.jpg", HERE, base], bd)
    if "walls" in todo:
        run([py, T("walls_plan.py")], bd)

    # the game: data/realistic.json (what to load and where), data/real_<slug>.json (the area, for fetch_photos.py)
    mesh = json.load(open(os.path.join(bd, "mesh.json")))
    ox, oz = mesh["origin"]
    xs, zs = [x + ox for x in mesh["x"]], [z + oz for z in mesh["z"]]
    gbox = [
        round(min(xs) - 5, 1),
        round(min(zs) - 5, 1),
        round(max(xs) + 5, 1),
        round(max(zs) + 5, 1),
    ]
    rp = os.path.join(ROOT, "data", "realistic.json")
    R = json.load(open(rp)) if os.path.exists(rp) else {}
    e = R.get(slug, {})
    e.update(
        name=S["name"],
        glb=f"data/real_{slug}.glb",
        origin=[round(ox, 1), round(oz, 1)],
        box=gbox,
        landmark=not S.get("area"),
    )
    if S.get("replaces"):
        e["replaces"] = S["replaces"]
    e.pop("signs", None)
    R[slug] = e
    json.dump(R, open(rp, "w"), indent=1, ensure_ascii=False)
    pad = max(40, S["radius"] * 0.6)
    json.dump(
        dict(name=S["name"], box=[gbox[0] - pad, gbox[1] - pad, gbox[2] + pad, gbox[3] + pad]),
        open(os.path.join(ROOT, "data", f"real_{slug}.json"), "w"),
    )
    # towns built with tools/realistic must leave this castle out when they are rebuilt
    pj = os.path.join(ROOT, "tools", "realistic", "protect.json")
    if os.path.exists(pj):
        P = json.load(open(pj))
        gx, gz = (
            (gbox[0] + gbox[2]) / 2,
            (gbox[1] + gbox[3]) / 2,
        )  # round the castle itself, not its point
        circle = dict(
            name=S["name"],
            slug=slug,
            lon=round(6.55 + gx / 76600, 6),
            lat=round(46.40 - gz / 111200, 6),
            r=round(((gbox[2] - gbox[0]) ** 2 + (gbox[3] - gbox[1]) ** 2) ** 0.5 / 2 + 3),
        )
        if S.get("area"):
            circle["area"] = True
        if not any(
            p.get("name") == S["name"] and "slug" not in p for p in P
        ):  # one set up by hand stays as it is
            P = [p for p in P if p.get("slug") != slug] + [circle]
            json.dump(P, open(pj, "w"), indent=1, ensure_ascii=False)
    # the game's terrain: where no real elevation data covers its 25 m grid, it uses smooth made-up hills, and a castle
    # there floats or sinks. Fetch swissALTI3D for 2 km round the castle (10 m) and bake it into the game's height maps.
    dem = os.path.join(ROOT, "data", f"dem_castle_{slug}.json")
    hm = os.path.join(ROOT, "hmap.json")
    cx_, cz_ = (gbox[0] + gbox[2]) / 2, (gbox[1] + gbox[3]) / 2
    covered = os.path.exists(hm) and any(
        m["name"] not in ("hmap_lake", "hmap_region")
        and m["x0"] + 600 < cx_ < m["x0"] + (m["W"] - 1) * m["st"] - 600
        and m["z0"] + 600 < cz_ < m["z0"] + (m["H"] - 1) * m["st"] - 600
        for m in json.load(open(hm))["maps"]
    )
    if covered and not os.path.exists(dem):
        print("the game already has real terrain here")
    if (
        not a.no_terrain
        and not covered
        and a.start != "render"
        and (a.refetch or not os.path.exists(dem))
    ):
        fs_ = os.path.join(ROOT, "tools", "swisstopo", "fetch_swisstopo.py")
        E, N = S["centre"]
        if os.path.exists(fs_):
            run(
                [
                    py,
                    fs_,
                    f"castle_{slug}",
                    "--bbox",
                    f"{E - 1000:.0f},{N - 1000:.0f},{E + 1000:.0f},{N + 1000:.0f}",
                    "--skip-tlm",
                    "--step",
                    "10",
                ],
                ROOT,
            )
            if shutil.which("node") and os.path.exists(os.path.join(ROOT, "tools", "bake.js")):
                run(["node", os.path.join("tools", "bake.js"), "geo.json", "."], ROOT)
            else:
                print(
                    "node not found: run  node tools/bake.js geo.json .  to put the terrain into the game"
                )
        else:
            print("tools/swisstopo/fetch_swisstopo.py not found: the game keeps its terrain here")
    fo = os.path.join(ROOT, "tools", "swisstopo", "fetch_ortho.py")
    if (
        S.get("area")
        and a.start != "render"
        and os.path.exists(fo)
        and (a.refetch or not ktx2.fetched(slug))
    ):
        tl = Transformer.from_crs(2056, 4326, always_xy=True)
        b_ = S["box"]  # the aerial photo on the ground
        lo0, la0 = tl.transform(b_[0], b_[1])
        lo1, la1 = tl.transform(b_[2], b_[3])
        run(
            [py, fo, slug, "--bbox", f"{lo0:.6f},{la0:.6f},{lo1:.6f},{la1:.6f}", "--res", "0.25"],
            ROOT,
        )
    if a.photos:
        fp = os.path.join(ROOT, "tools", "realistic", "fetch_photos.py")
        if os.path.exists(fp):
            run([py, fp, slug, "--max", "300"], ROOT)
        else:
            print("tools/realistic/fetch_photos.py not found: no photos")
    if a.start != "render" and ("marks" in todo or os.path.exists(base)):
        run([py, T("apply_marks.py"), slug], ROOT)
    if a.render:
        q = dict(quick=("16", "960x600"), good=("64", "1920x1200"), best=("256", "3200x2000"))[
            a.render
        ]
        run([py, T("render_prep.py")], bd)
        run(
            find_blender() + [T("render_blender.py"), "--", bd, "--samples", q[0], "--size", q[1]],
            ROOT,
        )
        contact_sheet(bd, slug)
    print(
        f"\ndone: data/real_{slug}.glb ({os.path.getsize(glb) // 1024} KB) is in data/realistic.json; reload the game."
    )
    print(
        f"Photos on the walls: tools/castle/README.md (mark.html?castle={slug}, or solve_photo.py {slug} ...)."
    )


if __name__ == "__main__":
    main()
