"""Castle tool, renders, part 1: the scene round the castle, for render_blender.py.

Gathers, in build/castles/<slug>/render/:
  - terrain for 2 km round the castle (swissALTI3D, 2 m) with the 2 m aerial photo (SWISSIMAGE) on it, and coarser
    out to 3 km all round for the horizon (RENDER_HORIZON=metres; about 150 MB of tiles, downloaded once),
  - the box round the castle at 1 m with the 10 cm photo already fetched (fit steps),
  - every other building within 1 km from swissBUILDINGS3D 3.0 (the castle left out), roofs coloured from the photos,
  - trees in the box, from the survey (canopy above ground, green in the photo): position, height, crown,
  - the lake, if there is one, and cameras: four views round the castle, one from above and one at eye level from
    the most open spot 35-150 m from its walls that sees the castle.
Everything is in metres round the castle: x east, y north, z above the lake (372 m), so Blender needs no projections.
    uv run python tools/castle/render_prep.py       (castle.py --render runs it, in build/castles/<slug>)
"""

import json
import math
import os
import pickle
import re
import sys
import urllib.request
from typing import Any

import cv2
import numpy as np
import rasterio
from common import DATUM, HERE, ROOT, site
from pyproj import Transformer
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from scipy import ndimage as ndi
from shapely.geometry import Point, Polygon
from shapely.geometry import box as sbox
from shapely.ops import unary_union
from shapely.prepared import prep

sys.path.insert(0, HERE)
sys.path.append(os.path.dirname(HERE))
import gdb3d
import ktx2

S = site()
B = json.load(open("box.json"))
slug = S["slug"]
R = float(os.environ.get("RENDER_RADIUS", 1000))
FAR = 4.0
os.makedirs("render", exist_ok=True)
os.makedirs("render/src", exist_ok=True)
outline = pickle.load(open("outline.pkl", "rb"))
ce, cn = outline.centroid.x, outline.centroid.y
E0, N0, E1, N1 = ce - R, cn - R, ce + R, cn + R
STAC = "https://data.geo.admin.ch/api/stac/v0.9/collections/"
TL = Transformer.from_crs(2056, 4326, always_xy=True)


def stac_tiles(coll, suffix, bounds):
    e0, n0, e1, n1 = bounds
    lo0, la0 = TL.transform(e0, n0)
    lo1, la1 = TL.transform(e1, n1)
    items = []
    url = f"{STAC}{coll}/items?bbox={lo0},{la0},{lo1},{la1}&limit=100"
    while url:  # several pages for a wide horizon
        d = json.load(urllib.request.urlopen(url, timeout=60))
        items += d["features"]
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
    best = {}
    for it in items:
        m = re.search(r"_(\d{4})_(\d{4}-\d{4})", it["id"])
        if m and (m.group(2) not in best or m.group(1) > best[m.group(2)][0]):
            best[m.group(2)] = (m.group(1), it)
    paths = []
    for _, (yr, it) in sorted(best.items()):
        href = next((a["href"] for a in it["assets"].values() if a["href"].endswith(suffix)), None)
        if not href:
            continue
        p = os.path.join("render/src", os.path.basename(href))
        if not os.path.exists(p):
            print("downloading", os.path.basename(href), flush=True)
            urllib.request.urlretrieve(href, p + ".part")
            os.replace(p + ".part", p)
        paths.append(p)
    return paths


def mosaic(paths, bounds, res, bands, resamp):
    e0, n0, e1, n1 = bounds
    W = int(round((e1 - e0) / res))
    out = np.full((bands, W, W), np.nan, np.float32)
    dst_t = from_origin(e0, n1, res, res)
    for p in paths:
        with rasterio.open(p) as src:
            tmp = np.full((bands, W, W), np.nan, np.float32)
            for b in range(bands):
                reproject(
                    rasterio.band(src, b + 1),
                    tmp[b],
                    dst_transform=dst_t,
                    dst_crs="EPSG:2056",
                    resampling=resamp,
                    dst_nodata=np.nan,
                )
            ok = np.isfinite(tmp)
            out[ok] = tmp[ok]
    return out


def terrain(bounds, step, photo_res, name):
    dem = mosaic(
        stac_tiles("ch.swisstopo.swissalti3d", "_2_2056_5728.tif", bounds),
        bounds,
        step,
        1,
        Resampling.average,
    )[0]
    dem = np.where(np.isfinite(dem), dem, np.nanmin(dem) if np.isfinite(dem).any() else DATUM)
    img = mosaic(
        stac_tiles("ch.swisstopo.swissimage-dop10", "_2_2056.tif", bounds),
        bounds,
        photo_res,
        3,
        Resampling.average,
    )
    img = np.nan_to_num(img, nan=90).transpose(1, 2, 0)
    cv2.imwrite(
        f"render/{name}_photo.jpg",
        cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR),
        [cv2.IMWRITE_JPEG_QUALITY, 90],
    )
    np.save(f"render/{name}_dem.npy", (dem - DATUM).astype(np.float32))
    return dem


# ---------- terrain and photo: 2 km at 4 m, and a horizon out to RENDER_HORIZON (3 km) at 16 m
dem = terrain((E0, N0, E1, N1), FAR, 2.0, "far")
R2 = float(os.environ.get("RENDER_HORIZON", 3000))
if R2 > R:
    terrain((ce - R2, cn - R2, ce + R2, cn + R2), 16.0, 8.0, "horizon")

# ---------- the box at 1 m, its 10 cm photo
dtm = np.load("dtm.npy")
dsm = np.load("dsm.npy")
H, W = dtm.shape
res = 0.5
np.save("render/near_dtm.npy", (dtm[::2, ::2] - DATUM).astype(np.float32))
ortho = cv2.imread("ortho_aligned.jpg")
assert ortho is not None, "ortho_aligned.jpg is missing"
cv2.imwrite("render/near_photo.jpg", ortho, [cv2.IMWRITE_JPEG_QUALITY, 92])

# ---------- the other castles and villages built with this tool nearby: their own models, not swisstopo's plain ones
ALLR = json.load(open(os.path.join(ROOT, "data", "realistic.json")))
TF = Transformer.from_crs(4326, 2056, always_xy=True)
gce = ((TL.transform(ce, cn)[0] - 6.55) * 76600, -(TL.transform(ce, cn)[1] - 46.40) * 111200)
others, zones = [], [outline.buffer(1.5)]
for k2, e2 in ALLR.items():
    if k2 == slug or not os.path.exists(os.path.join(HERE, "sites", k2, "site.json")):
        continue
    bx_ = e2["box"]
    mx_, mz_ = (bx_[0] + bx_[2]) / 2, (bx_[1] + bx_[3]) / 2
    if math.hypot(mx_ - gce[0], mz_ - gce[1]) > R * 0.8:
        continue
    corners = [
        TF.transform(6.55 + x_ / 76600, 46.40 - z_ / 111200)
        for x_, z_ in ((bx_[0], bx_[1]), (bx_[2], bx_[1]), (bx_[2], bx_[3]), (bx_[0], bx_[3]))
    ]
    zone2 = Polygon(corners).buffer(-4)
    ob_ = os.path.join(ROOT, "build", "castles", k2, "outline.pkl")
    if os.path.exists(ob_):
        zone2 = pickle.load(open(ob_, "rb")).buffer(1.5)  # its outline, if it was built here
    zones.append(zone2)
    others.append((k2, e2))
castle_zone = prep(unary_union(zones))
gdbs, years = gdb3d.tiles(E0, N0, E1, N1, "sb3d")
blds = {}
for g in gdbs:
    for layer in ("Roof", "Wall"):
        for props, polys in gdb3d.read(
            g, layer, (E0, N0, E1, N1), ("UUID", "GEBAEUDEEINHEIT", "OBJEKTART")
        ):
            if props.get("OBJEKTART") == "Unterirdisches Gebaeude":
                continue
            b = blds.setdefault(
                props.get("GEBAEUDEEINHEIT") or props.get("UUID"), {"Roof": [], "Wall": []}
            )
            b[layer] += [p[:-1] for p in polys if len(p) >= 4]
# walls with no roof of their own (ids differ in some tiles) are drawn with the rest; what counts is position
V, faces, kinds = [], [], []
nb = 0
for k, b in blds.items():
    pts = [(x, y) for f in b["Roof"] + b["Wall"] for x, y, _ in f]
    if not pts:
        continue
    inside = sum(castle_zone.contains(Point(p)) for p in pts[:: max(1, len(pts) // 40)])
    if inside > 0.2 * len(pts[:: max(1, len(pts) // 40)]):
        continue
    nb += 1
    for layer, kind in (("Roof", 0), ("Wall", 1)):
        for f in b[layer]:
            o = len(V)
            V += [(x - ce, y - cn, z - DATUM) for x, y, z in f]
            faces.append((o, len(f)))
            kinds.append(kind)
np.savez_compressed(
    "render/buildings.npz",
    v=np.array(V, np.float32),
    f=np.array(faces, np.int32),
    k=np.array(kinds, np.int8),
)
print(
    nb,
    "buildings round the castle,",
    len(faces),
    "faces" + (", with " + ", ".join(k for k, _ in others) if others else ""),
)

# ---------- trees in the box: canopy at least 2.5 m above ground, green in the photo, away from buildings
small = cv2.resize(ortho, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)
b_, g_, r_ = small[..., 0], small[..., 1], small[..., 2]
green = ((2 * g_ - r_ - b_) > 8) | (
    (g_ < 70) & (g_ >= r_) & (g_ >= b_ - 5)
)  # shaded trees are dark, not grey
chm = np.nan_to_num(dsm - dtm, nan=0)
rs = from_origin(B["e0"], B["n1"], res, res)
import rasterio.features

fps = [
    Polygon([(x, y) for x, y, _ in f]).buffer(0)
    for b in blds.values()
    for f in b["Roof"]
    if len(f) >= 3
]
fps = [p for p in fps if p.area > 0.5 and p.intersects(sbox(B["e0"], B["n0"], B["e1"], B["n1"]))]
bmask = (
    rasterio.features.geometry_mask(
        [outline.buffer(2)] + [p.buffer(1.0) for p in fps], (H, W), rs, invert=True
    )
    if fps
    else rasterio.features.geometry_mask([outline.buffer(2)], (H, W), rs, invert=True)
)
veg = (chm > 2.5) & ndi.binary_opening(green, iterations=1) & ~bmask
veg = ndi.binary_opening(veg, iterations=2)
dist = ndi.distance_transform_edt(veg) * res
peak = (chm == ndi.maximum_filter(np.where(veg, chm, 0), size=7)) & veg & (chm > 3)
trees = []
E = B["e0"] + (np.arange(W) + 0.5) * res
N = B["n1"] - (np.arange(H) + 0.5) * res
for r, c in zip(*np.nonzero(peak)):
    h = float(chm[r, c])
    cr = float(np.clip(max(dist[r, c] * 1.1, h * 0.22), 1.2, 7.0))
    trees.append(
        [
            round(E[c] - ce, 2),
            round(N[r] - cn, 2),
            round(float(dtm[r, c]) - DATUM, 2),
            round(h, 2),
            round(cr, 2),
        ]
    )
print(len(trees), "trees")

# ---------- the castle: where it is, how big; the glb's frame (game metres) to ours
RJ = ALLR[slug]


def glb_matrix(origin):
    # glTF in Blender: (gx, -gz, y) round the model's origin. Ours: (e - ce, n - cn, h - 372). x, y: an affine map of (gx, -gz).
    ox, oz = origin
    pe, pn = np.meshgrid(np.linspace(ce - 300, ce + 300, 7), np.linspace(cn - 300, cn + 300, 7))
    pe, pn = pe.ravel(), pn.ravel()
    lon, lat = TL.transform(pe, pn)
    gx = (np.array(lon) - 6.55) * 76600 - ox
    gz = -(np.array(lat) - 46.40) * 111200 - oz
    A = np.c_[gx, -gz, np.ones_like(gx)]
    cx_, *_ = np.linalg.lstsq(A, pe - ce, rcond=None)
    cy_, *_ = np.linalg.lstsq(A, pn - cn, rcond=None)
    return [[cx_[0], cx_[1], 0, cx_[2]], [cy_[0], cy_[1], 0, cy_[2]], [0, 0, 1, 0], [0, 0, 0, 1]]


def for_blender(glb):
    """Blender cannot read KTX2: it gets a copy with JPEGs, next to the renders."""
    if not os.path.exists(os.path.join(ROOT, glb)):
        return os.path.join(ROOT, glb)
    out = os.path.abspath(os.path.join("render", os.path.basename(glb)))
    os.makedirs("render", exist_ok=True)
    ktx2.plain(os.path.join(ROOT, glb), out)
    return out


M = glb_matrix(RJ["origin"])
extras = [dict(glb=for_blender(e2["glb"]), matrix=glb_matrix(e2["origin"])) for _, e2 in others]
top = np.load("top.npy")
inm = rasterio.features.geometry_mask([outline], (H, W), rs, invert=True)
zmax = float(np.nanmax(np.where(inm, top, np.nan))) - DATUM
zg = float(np.nanmin(np.where(inm, dtm, np.nan))) - DATUM
x0, y0, x1, y1 = outline.bounds
ext = max(x1 - x0, y1 - y0)
zmid = zg + (zmax - zg) * 0.45


def ground(x, y):
    c = int((x + ce - B["e0"]) / res)
    r = int((B["n1"] - (y + cn)) / res)
    if 0 <= r < H and 0 <= c < W:
        return float(dtm[r, c]) - DATUM
    c = int((x + ce - E0) / FAR)
    r = int((N1 - (y + cn)) / FAR)
    return float(dem[np.clip(r, 0, dem.shape[0] - 1), np.clip(c, 0, dem.shape[1] - 1)]) - DATUM


def surface(x, y):
    c = int((x + ce - B["e0"]) / res)
    r = int((B["n1"] - (y + cn)) / res)
    if 0 <= r < H and 0 <= c < W and (S.get("area") or not inm[r, c]):
        return float(np.nan_to_num(dsm[r, c], nan=dtm[r, c])) - DATUM  # a castle: see through it
    return ground(x, y)


AREA = bool(S.get("area"))
cams: list[dict[str, Any]] = []
d = max(70.0, ext * (1.05 if AREA else 1.9))
for i, az in enumerate(
    (210, 120, 30, 300)
):  # from the south-west first: the light comes from there
    a = math.radians(az)
    el = math.radians(24)
    cams.append(
        dict(
            name=f"view{i + 1}",
            loc=[
                d * math.sin(a) * math.cos(el),
                d * math.cos(a) * math.cos(el),
                zmid + d * math.sin(el),
            ],
            target=[0, 0, zmid],
            lens=35,
        )
    )
cams.append(
    dict(name="above", loc=[-d * 0.35, -d * 0.55, zmid + d * 1.15], target=[0, 0, zg], lens=35)
)
_ext = (
    max(outline.geoms, key=lambda g: g.area).exterior
    if hasattr(outline, "geoms")
    else outline.exterior
)
EDGE = np.array([_ext.interpolate(t).coords[0] for t in np.arange(0, _ext.length, 3.0)])
# eye level: the most open spot 35-150 m from the walls (about 60 m best) that sees the castle's upper half
best = None
for az in range(0, 360, 6):
    a = math.radians(az)
    for dist_ in range(40, 241, 6):
        x, y = dist_ * math.sin(a), dist_ * math.cos(a)
        gap = outline.distance(Point(x + ce, y + cn))
        if not 35 <= gap <= 150:
            continue  # far enough to see it whole
        if not (B["e0"] + 8 < x + ce < B["e1"] - 8 and B["n0"] + 8 < y + cn < B["n1"] - 8):
            continue  # on the fine terrain
        ez = ground(x, y) + 1.7
        if (
            max(
                surface(x + ox_, y + oy_) - ground(x + ox_, y + oy_)
                for ox_ in (-5, 0, 5)
                for oy_ in (-5, 0, 5)
            )
            > 1.5
        ):
            continue  # a wall or tree at hand
        # how much of the castle's near side it sees: rays to points along the walls, at half height and at the eaves
        cam = np.array([x + ce, y + cn])
        dd = np.hypot(*(EDGE - cam).T)
        near_ = EDGE[dd < dd.min() + 20][::2][:14]
        seen, tot = 0, 0
        for pe_, pn_ in near_:
            tx, ty = pe_ - ce, pn_ - cn
            rr, cc = int((B["n1"] - pn_) / res), int((pe_ - B["e0"]) / res)
            ztop = (
                float(
                    np.nan_to_num(
                        top[min(max(rr, 0), H - 1), min(max(cc, 0), W - 1)], nan=zmax + DATUM
                    )
                )
                - DATUM
            )
            for tz in (zg + (ztop - zg) * 0.5, ztop - 0.8):
                ok = True
                tot += 1
                for t in np.linspace(0.01, 0.96, 70):
                    px, py = x + (tx - x) * t, y + (ty - y) * t
                    pz = ez + (tz - ez) * t
                    if surface(px, py) > pz:
                        ok = False
                        break
                seen += ok
        vis = seen / max(tot, 1)
        score = (
            vis * 10 - abs(gap - 60) / 40 - abs(((az - 210 + 180) % 360) - 180) / 120
        )  # sees much of it, ~60 m off, sunny side
        if best is None or score > best[0]:
            best = (score, x, y, ez)
if best and best[0] >= 3:
    _, x, y, ez = best
    cams.append(
        dict(name="street", loc=[x, y, ez], target=[0, 0, zg + (zmax - zg) * 0.55], lens=28)
    )
if AREA:
    # in the streets: the spot with the longest open view between houses on both sides
    from shapely.prepared import prep as _prep

    fp_all = _prep(outline.buffer(3.5))
    fp_house = _prep(outline)
    hull = outline.convex_hull.buffer(-4)
    bestv = None
    for gxp in np.arange(x0, x1, 4.0):
        for gyp in np.arange(y0, y1, 4.0):
            P_ = Point(gxp, gyp)
            if not hull.contains(P_) or fp_all.contains(P_):
                continue
            x, y = gxp - ce, gyp - cn
            ez = ground(x, y) + 1.7
            if (
                max(
                    surface(x + a_, y + b_) - ground(x + a_, y + b_)
                    for a_ in (-3, 0, 3)
                    for b_ in (-3, 0, 3)
                )
                > 1.5
            ):
                continue
            for az in range(0, 360, 15):
                a = math.radians(az)
                dx, dy = math.sin(a), math.cos(a)
                free = 0
                for t in np.arange(2, 140, 2):
                    if surface(x + dx * t, y + dy * t) > ez + 0.2 + t * 0.05:
                        break
                    free = t
                side = sum(
                    1
                    for sgn in (1, -1)
                    if any(
                        fp_house.contains(Point(x + ce + dy * sgn * w, y + cn - dx * sgn * w))
                        for w in range(3, 22, 2)
                    )
                )
                if side < 2 or free < 25:
                    continue  # a street: houses on both sides
                sc = min(free, 120)
                if bestv is None or sc > bestv[0]:
                    bestv = (sc, x, y, ez, dx, dy)
    if bestv:
        _, x, y, ez, dx, dy = bestv
        cams.append(
            dict(
                name="in_the_street",
                loc=[x, y, ez],
                target=[x + dx * 40, y + dy * 40, ez + 2.5],
                lens=24,
            )
        )
    # each signboard, from a few metres along its wall
    try:
        MJ = json.load(open("mesh.json"))
    except Exception:
        MJ = {}
    for i, sg in enumerate(MJ.get("sign_geo", [])):
        o_, u_ = np.array(sg["o"][:2]), np.array(sg["u"])
        L_ = np.linalg.norm(u_)
        un = u_ / L_
        w_ = np.array([-un[1], un[0]])
        c_ = o_ + u_ / 2
        hz = sg["o"][2] - DATUM + 0.2
        bestc = None
        for sgn in (1, -1):
            for dd_ in (12, 10, 8, 6, 4):
                for off in (1.5, 3, 5, 8):
                    p_ = c_ + w_ * sgn * dd_ + un * off
                    x, y = p_[0] - ce, p_[1] - cn
                    ok = (
                        max(
                            surface(x + a_, y + b_) - ground(x + a_, y + b_)
                            for a_ in (-0.8, 0, 0.8)
                            for b_ in (-0.8, 0, 0.8)
                        )
                        < 1.2
                    )
                    sc = dd_ - off * 0.3
                    if ok and (bestc is None or sc > bestc[0]):
                        bestc = (sc, x, y)
        if bestc:
            _, x, y = bestc
            cams.append(
                dict(
                    name=f"sign{i + 1}",
                    loc=[x, y, ground(x, y) + 1.7],
                    target=[c_[0] - ce, c_[1] - cn, hz],
                    lens=35,
                )
            )
lake = bool((dem < DATUM + 0.6).mean() > 0.01)
json.dump(
    dict(
        slug=slug,
        name=S["name"],
        centre=[ce, cn],
        radius=R,
        horizon=R2 if R2 > R else 0,
        far=dict(step=FAR),
        near=dict(box=[B["e0"] - ce, B["n0"] - cn, B["e1"] - ce, B["n1"] - cn], step=1.0),
        castle_glb=for_blender(RJ["glb"]),
        castle_matrix=M,
        extras=extras,
        trees=trees,
        cams=cams,
        lake=lake,
        zmax=zmax,
        zground=zg,
        credits="Terrain, buildings and aerial photos © swisstopo (swissALTI3D, swissBUILDINGS3D 3.0, SWISSIMAGE).",
    ),
    open("render/scene.json", "w"),
)
print("cameras:", ", ".join(c["name"] for c in cams), "| lake" if lake else "")
