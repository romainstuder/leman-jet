"""Castle tool, step 2b: swisstopo's own 3D building model (swissBUILDINGS3D 3.0) for the castle, where there is one.

swisstopo models every building in Switzerland with its real roof shapes (hipped, pyramid, conical towers), measured
from stereo aerial photos. That is far cleaner than any roof fitted to the survey, so the castle tool uses it when it
covers the castle. This step:
  - downloads the map-sheet tile(s) of swissBUILDINGS3D 3.0 that cover the box (file geodatabase, ~20 MB each; kept in
    the build folder's sb3d/),
  - takes the buildings that stand on the surveyed outline (outline.pkl from outline.py: at least 40 % of a building's
    footprint inside it), so trees and the neighbours' houses stay out,
  - writes lod2.json (their roofs and walls, 3D polygons in LV95) and replaces outline.pkl with their footprints
    (the survey's outline is kept as outline_dsm.pkl), so the walls, windows and photo marks follow the model.

With no tile, no building on the outline, or buildings covering less than 75 % of it, it writes nothing and the castle
is fitted to the survey as before (site.json "roof": "lod2" uses the model anyway, "planes" never).
Data: swissBUILDINGS3D 3.0 © swisstopo (open data, free use with attribution). Reads with gdb3d.py (pyogrio's GDAL).
    uv run python tools/castle/lod2.py        (castle.py runs it, in build/castles/<slug>)
"""

import json
import os
import pickle
import shutil
import sys

from common import HERE, ROOT, site
from shapely.geometry import Point, Polygon
from shapely.geometry import box as box_
from shapely.ops import unary_union

sys.path.insert(0, HERE)
import gdb3d

S = site()
B = json.load(open("box.json"))
MODE = S.get("roof", "auto")  # auto, lod2 (always), planes (never) or model (a ruin: see below)
if MODE == "planes":
    if os.path.exists("lod2.json"):
        os.remove("lod2.json")
    print('site.json "roof": "planes" - survey fit only')
    sys.exit(0)


def no_model(why):
    """No model here: a village has nothing else to be built from; a castle is fitted to the survey, without what an earlier run left."""
    if S.get("area"):
        sys.exit(f"swissBUILDINGS3D: {why} - a village needs it, stopping")
    print(f"swissBUILDINGS3D: {why} - survey fit only")
    if os.path.exists("lod2.json"):
        os.remove("lod2.json")
    if os.path.exists("outline_dsm.pkl"):
        shutil.copyfile("outline_dsm.pkl", "outline.pkl")
    sys.exit(0)


try:
    gdbs, years = gdb3d.tiles(B["e0"], B["n0"], B["e1"], B["n1"], "sb3d")
except Exception as ex:
    no_model(f"search failed, {ex}")
if not gdbs:
    no_model("no tile here")

bbox = (B["e0"], B["n0"], B["e1"], B["n1"])
bld = {}
for g in gdbs:
    for layer, key in (("Roof", "roofs"), ("Wall", "walls"), ("Floor", "floors")):
        try:
            rows = gdb3d.read(g, layer, bbox, ("UUID", "GEBAEUDEEINHEIT", "OBJEKTART"))
        except SystemExit as ex:
            print(ex)
            rows = []
        for props, polys in rows:
            if props.get("OBJEKTART") == "Unterirdisches Gebaeude":
                continue  # underground
            # one building: its unit (newer tiles have a feature per face), or the feature itself (2020 tiles)
            b = bld.setdefault(
                props.get("GEBAEUDEEINHEIT") or props.get("UUID"),
                dict(roofs=[], walls=[], floors=[], kind=props.get("OBJEKTART"), year=None),
            )
            b[key] += [
                [tuple(round(c, 3) for c in p) for p in poly[:-1] if True]
                for poly in polys
                if len(poly) >= 4
            ]


# some tiles give a building's walls another id than its roofs: give such walls to the building they stand round
from shapely.prepared import prep

roofed = {k: b for k, b in bld.items() if b["roofs"]}
from shapely.strtree import STRtree

rkeys = list(roofed)
rfps = [
    unary_union(
        [Polygon([(x, y) for x, y, _ in f]).buffer(0) for f in roofed[k]["roofs"] if len(f) >= 3]
    ).buffer(1.0)
    for k in rkeys
]
tree = STRtree(rfps) if rfps else None
rprep = [prep(f) for f in rfps]
for k, b in list(bld.items()):
    if b["roofs"] or not b["walls"] or tree is None:
        continue
    pts = [(x, y) for w in b["walls"] for x, y, _ in w]
    sample = pts[:: max(1, len(pts) // 200)]
    xs, ys = zip(*pts)
    cand = tree.query(box_(min(xs), min(ys), max(xs), max(ys)))
    best, bn = None, 0
    for i in cand:
        n = sum(rprep[i].contains(Point(p)) for p in sample)
        if n > bn:
            best, bn = rkeys[i], n
    if best is not None:
        roofed[best]["walls"] += b["walls"]
        del bld[k]


def footprint(b):
    # the roofs seen from above (a floor can be a whole walled garden: its wall's ring, filled in)
    ps = [Polygon([(x, y) for x, y, _ in f]).buffer(0) for f in b["roofs"] if len(f) >= 3]
    return unary_union([p for p in ps if p.area > 0.01]).buffer(0.05).buffer(-0.05)


if S.get("area"):
    # a village or town: every building within the radius of the point (or inside site.json "area_lonlat"), but not those
    # of landmarks built on their own (tools/realistic/protect.json circles of other castles)
    from pyproj import Transformer

    tf = Transformer.from_crs(4326, 2056, always_xy=True)
    if S.get("area_lonlat"):
        zone = Polygon([tf.transform(lo, la) for lo, la in S["area_lonlat"]])
    else:
        zone = Point(*tf.transform(S["lon"], S["lat"])).buffer(S["radius"])
    pj = os.path.join(ROOT, "tools", "realistic", "protect.json")
    skip = [
        Point(*tf.transform(p["lon"], p["lat"])).buffer(p["r"])
        for p in (json.load(open(pj)) if os.path.exists(pj) else [])
        if p.get("slug") and p.get("slug") != S["slug"] and not p.get("area")
    ]
    take = []
    for uid, b in bld.items():
        if not b["roofs"]:
            continue
        fp = footprint(b)
        if fp.is_empty or fp.area < 4:
            continue
        c = fp.representative_point()
        if zone.contains(c) and not any(k.contains(c) for k in skip):
            take.append((uid, b, fp))
    u = unary_union([fp for *_, fp in take]).buffer(0.15).buffer(-0.15)
    pickle.dump(u, open("outline.pkl", "wb"))
    json.dump(
        dict(
            source="swissBUILDINGS3D 3.0 © swisstopo",
            tiles=years,
            area=True,
            buildings=[
                dict(uuid=uid, kind=b["kind"], roofs=b["roofs"], walls=b["walls"])
                for uid, b, _ in take
            ],
        ),
        open("lod2.json", "w"),
    )
    print(
        f"swissBUILDINGS3D: {len(take)} buildings in the area ({len(skip)} landmark(s) left to their own models), {u.area:.0f} m² of roofs"
    )
    sys.exit(0)

dsm_outline = pickle.load(
    open("outline_dsm.pkl" if os.path.exists("outline_dsm.pkl") else "outline.pkl", "rb")
)
if not os.path.exists("outline_dsm.pkl"):
    pickle.dump(dsm_outline, open("outline_dsm.pkl", "wb"))
take = []
for uid, b in bld.items():
    if not b["roofs"]:
        continue
    fp = footprint(b)
    if fp.is_empty or fp.area < 6:
        continue
    # "model": bare walls with no roof (Tourbillon) are filtered out of the survey, so every building within `core` metres counts
    if (
        fp.distance(Point(*S["centre"])) <= S["core"]
        if MODE == "model"
        else fp.intersection(dsm_outline).area >= 0.4 * fp.area
    ):
        take.append((uid, b, fp))
if not take:
    print("swissBUILDINGS3D: no building on the castle outline - survey fit only")
    if os.path.exists("lod2.json"):
        os.remove("lod2.json")
    pickle.dump(dsm_outline, open("outline.pkl", "wb"))
    sys.exit(0)
u = (
    unary_union([fp for *_, fp in take]).buffer(0.15).buffer(-0.15)
)  # neighbouring parts meet: one outline
u = unary_union([g for g in (u.geoms if hasattr(u, "geoms") else [u]) if g.area > 6])
cover = u.intersection(dsm_outline).area / dsm_outline.area
if cover < 0.75 and MODE not in ("lod2", "model"):
    # the model misses part of the castle (at Aigle, the main wings' roofs): the survey fit is the better of the two
    print(
        f"swissBUILDINGS3D covers only {cover:.0%} of the surveyed castle - survey fit (force it: --roof lod2)"
    )
    if os.path.exists("lod2.json"):
        os.remove("lod2.json")
    pickle.dump(dsm_outline, open("outline.pkl", "wb"))
    sys.exit(0)
pickle.dump(u, open("outline.pkl", "wb"))
json.dump(
    dict(
        source="swissBUILDINGS3D 3.0 © swisstopo",
        tiles=years,
        buildings=[
            dict(uuid=uid, kind=b["kind"], roofs=b["roofs"], walls=b["walls"]) for uid, b, _ in take
        ],
    ),
    open("lod2.json", "w"),
)
nr = sum(len(b["roofs"]) for _, b, _ in take)
nw = sum(len(b["walls"]) for _, b, _ in take)
print(
    f"swissBUILDINGS3D: {len(take)} building(s), {nr} roof and {nw} wall faces; outline {u.area:.0f} m² (survey: {dsm_outline.area:.0f} m²)"
)
