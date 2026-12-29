# Wall textures for Chillon from openly licensed photos (Wikimedia Commons, Mapillary).
# For every wall panel of the castle (a straight run of a part's outline, up to 12 m) it looks for the photo that sees it
# best: in front of the camera, facing it, not hidden behind another part, wholly in the frame and large in it. The panel is
# cut out of that photo and straightened into a texture; panels nobody photographed keep the stone texture.
# A Commons photo without a recorded direction is assumed to look at the castle (most of them do).
#   uv run python chillon_photos.py <photos dir> chillon_mesh2.json walls.json atlas_dir
import json
import math
import os
import pickle
import sys
from typing import Any

import cv2
import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

PH, MESH, OUT, ATL = sys.argv[1:5]
LON0, LAT0, KX, KZ, LAKE = 6.55, 46.40, 76600, 111200, 372.0
B = json.load(open("box.json"))
dtm = np.load("dtm.npy")
H, W = dtm.shape
parts = [p for p, *_ in pickle.load(open("parts.pkl", "rb"))]
TO = Transformer.from_crs(4326, 2056, always_xy=True)
TL = Transformer.from_crs(2056, 4326, always_xy=True)


def ground(e, n):
    c = int((e - B["e0"]) / 0.5)
    r = int((B["n1"] - n) / 0.5)
    return float(dtm[r, c]) if 0 <= r < H and 0 <= c < W else LAKE + 2


def game(e, n):
    lo, la = TL.transform(e, n)
    return (lo - LON0) * KX, -(la - LAT0) * KZ


CEN = unary_union(parts).centroid

# panels: straight runs along each part's outline
panels: list[dict[str, Any]] = []
for pi, p in enumerate(parts):
    for ring in [p.exterior, *p.interiors]:
        cs = list(ring.coords)[:-1]
        n = len(cs)
        orient = Polygon(cs).exterior.is_ccw
        k = 0
        while k < n:
            a = cs[k]
            j = k + 1
            d0 = None
            while j <= n:
                b = cs[j % n]
                dx, dy = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dy)
                if L > 12:
                    break
                ang = math.atan2(dy, dx)
                if d0 is None:
                    d0 = ang
                elif abs((ang - d0 + math.pi) % (2 * math.pi) - math.pi) > math.radians(12):
                    break
                j += 1
            j = max(k + 1, j - 1)
            b = cs[j % n]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L > 1.5:
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L
                if p.contains(Point(mx + nx * 0.4, my + ny * 0.4)):
                    nx, ny = -nx, -ny
                panels.append(dict(part=pi, a=a, b=b, n=(nx, ny), L=L))
            k = j
# heights of the panels: from the ground outside to the top of the part along that edge (the LiDAR surface)
top = np.load("top.npy")


def top_at(e, n):
    c = int((e - B["e0"]) / 0.5)
    r = int((B["n1"] - n) / 0.5)
    return float(top[r, c]) if 0 <= r < H and 0 <= c < W else LAKE


for P_ in panels:
    (ax, ay), (bx, by), (nx, ny) = P_["a"], P_["b"], P_["n"]
    tops = [
        top_at(ax + (bx - ax) * t - nx * 0.8, ay + (by - ay) * t - ny * 0.8)
        for t in np.linspace(0.1, 0.9, 6)
    ]
    P_["top"] = float(np.median(tops))
    P_["bot"] = max(LAKE, ground(ax / 2 + bx / 2 + nx * 1.5, ay / 2 + by / 2 + ny * 1.5))
print(len(panels), "wall panels")
others = {
    pi: unary_union([q for qi, q in enumerate(parts) if qi != pi]).buffer(-0.3)
    for pi in range(len(parts))
}

photos = json.load(open(os.path.join(PH, "photos.json")))
best = {}
for ph in photos:
    img_path = os.path.join(PH, ph["file"])
    if not os.path.exists(img_path):
        continue
    ce, cn = TO.transform(ph["lon"], ph["lat"])
    if math.hypot(ce - CEN.x, cn - CEN.y) > 220:
        continue
    hd = ph.get("heading")
    guessed = hd is None
    if guessed:
        hd = math.degrees(math.atan2(CEN.x - ce, CEN.y - cn)) % 360
    w, h = ph["w"], ph["h"]
    if ph.get("f_norm"):
        f = ph["f_norm"] * max(w, h)
    elif ph.get("f35"):
        f = ph["f35"] / 36 * w
    else:
        f = (w / 2) / math.tan(math.radians(32))
    cy = ground(ce, cn) + (2.0 if ph["src"] == "mapillary" else 1.6)
    fwd = (math.sin(math.radians(hd)), math.cos(math.radians(hd)))
    rgt = (fwd[1], -fwd[0])

    def proj(e, n, z):
        dx, dy = e - ce, n - cn
        d = dx * fwd[0] + dy * fwd[1]
        if d < 3:
            return None
        return (w / 2 + f * (dx * rgt[0] + dy * rgt[1]) / d, h / 2 - f * (z - cy) / d, d)

    for k, P_ in enumerate(panels):
        (ax, ay), (bx, by), (nx, ny) = P_["a"], P_["b"], P_["n"]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        vx, vy = ce - mx, cn - my
        dist = math.hypot(vx, vy)
        facing = (vx * nx + vy * ny) / dist
        if facing < 0.35 or dist > 160:
            continue
        if LineString([(ce, cn), (mx + nx * 0.5, my + ny * 0.5)]).intersects(others[P_["part"]]):
            continue
        if LineString([(ce, cn), (mx + nx * 0.5, my + ny * 0.5)]).crosses(
            parts[P_["part"]].buffer(-0.3)
        ):
            continue
        q = [
            proj(ax, ay, P_["bot"]),
            proj(bx, by, P_["bot"]),
            proj(bx, by, P_["top"]),
            proj(ax, ay, P_["top"]),
        ]
        if None in q:
            continue
        us = [c[0] for c in q]
        vs = [c[1] for c in q]
        if min(us) < 4 or max(us) > w - 4 or min(vs) < 4 or max(vs) > h - 4:
            continue
        size = (max(us) - min(us)) * (max(vs) - min(vs)) / (w * h)
        score = (
            size * facing * (0.4 if guessed else 1.0) * (1.3 if ph["src"] == "mapillary" else 1.0)
        )
        if size < 0.01:
            continue
        if k not in best or score > best[k][0]:
            best[k] = (score, ph, q)
print(len(best), "panels seen in a photo")

# cut out and straighten, reject the ones that turned out to be sky or water (a camera direction that was off)
os.makedirs(ATL, exist_ok=True)
tiles = []
cache = {}
for k, (score, ph, q) in best.items():
    P_ = panels[k]
    ppm = 24
    tw = int(min(512, max(32, P_["L"] * ppm)))
    th = int(min(1024, max(32, (P_["top"] - P_["bot"]) * ppm)))
    if ph["file"] not in cache:
        cache[ph["file"]] = cv2.imread(os.path.join(PH, ph["file"]))
    im = cache[ph["file"]]
    if im is None:
        continue
    sx, sy = im.shape[1] / ph["w"], im.shape[0] / ph["h"]
    src = np.array([[c[0] * sx, c[1] * sy] for c in q], np.float32)
    dst = np.array([[0, th], [tw, th], [tw, 0], [0, 0]], np.float32)
    t = cv2.warpPerspective(
        im, cv2.getPerspectiveTransform(src, dst), (tw, th), flags=cv2.INTER_AREA
    )
    hsv = cv2.cvtColor(t, cv2.COLOR_BGR2HSV)
    b, g, r = [t[..., i].astype(int) for i in range(3)]
    stone = (
        (hsv[..., 1] < 70)
        & (hsv[..., 2] > 70)
        & (hsv[..., 2] < 225)
        & ~(b > r + 18)
        & ~((g > r + 10) & (g > b + 4))
    ).mean()
    if stone < 0.7:
        continue  # mostly sky, roofs, trees or water: the camera pose was off
    tiles.append((k, t, ph))
print(len(tiles), "wall textures kept")
# pack into 2048 px atlas pages (shelves)
S = 2048
pages = []
place = {}
x = y = sh = 0
page = np.full((S, S, 3), 200, np.uint8)
for k, t, ph in sorted(tiles, key=lambda z: -z[1].shape[0]):
    th, tw = t.shape[:2]
    if x + tw > S:
        x = 0
        y += sh
        sh = 0
    if y + th > S:
        pages.append(page)
        page = np.full((S, S, 3), 200, np.uint8)
        x = y = sh = 0
    page[y : y + th, x : x + tw] = t
    place[k] = (len(pages), x / S, 1 - (y + th) / S, (x + tw) / S, 1 - y / S, ph)
    x += tw
    sh = max(sh, th)
pages.append(page)
for i, pg in enumerate(pages):
    cv2.imwrite(os.path.join(ATL, f"chillon_walls_{i}.jpg"), pg, [cv2.IMWRITE_JPEG_QUALITY, 88])
# the panels in game coordinates, with their atlas rectangle, and the credits
out = []
for k, P_ in enumerate(panels):
    if k not in place:
        continue
    pg, u0, v0, u1, v1, ph = place[k]
    a = game(*P_["a"])
    b = game(*P_["b"])
    out.append(
        dict(
            a=a,
            b=b,
            bot=P_["bot"] - LAKE,
            top=P_["top"] - LAKE,
            page=pg,
            uv=[u0, v0, u1, v1],
            photo=ph["file"],
        )
    )
used = {o["photo"] for o in out}
credits = [
    dict(title=p["title"], author=p["author"], license=p["license"], link=p["link"])
    for p in photos
    if p.get("file") in used
]
json.dump(
    dict(pages=len(pages), panels=out, credits=credits),
    open(OUT, "w"),
    indent=1,
    ensure_ascii=False,
)
print(f"{len(out)} panels textured from {len(used)} photos, {len(pages)} atlas pages")

# real Chillon stone for the other walls: the most wall-like squares found in the photos, made seamless
cands = []
for ph in photos:
    fpath = os.path.join(PH, ph["file"])
    if not os.path.exists(fpath):
        continue
    ce, cn = TO.transform(ph["lon"], ph["lat"])
    if math.hypot(ce - CEN.x, cn - CEN.y) > 120:
        continue
    im = cv2.imread(fpath)
    if im is None:
        continue
    sc = 1024 / max(im.shape[:2])
    im = cv2.resize(im, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    S_ = 192
    for y in range(0, im.shape[0] - S_, 64):
        for x in range(0, im.shape[1] - S_, 64):
            h_ = hsv[y : y + S_, x : x + S_]
            p = im[y : y + S_, x : x + S_].astype(int)
            stone = (
                (h_[..., 1] < 60)
                & (h_[..., 2] > 100)
                & (h_[..., 2] < 220)
                & ~(p[..., 0] > p[..., 2] + 15)
            ).mean()
            if stone < 0.93:
                continue
            detail = float(
                cv2.Laplacian(
                    cv2.cvtColor(im[y : y + S_, x : x + S_], cv2.COLOR_BGR2GRAY), cv2.CV_32F
                ).var()
            )
            if 20 < detail < 600:
                cands.append(
                    (stone * min(detail, 300), ph["file"], im[y : y + S_, x : x + S_].copy(), ph)
                )
cands.sort(key=lambda c: -c[0])
picked = []
seen = set()
for c in cands:
    if c[1] in seen:
        continue
    seen.add(c[1])
    picked.append(c)
    if len(picked) == 4:
        break


def seamless(t):
    t = cv2.resize(t, (512, 512), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    s = np.roll(np.roll(t, 256, 0), 256, 1)
    w = (
        np.minimum(np.minimum(np.arange(512), 511 - np.arange(512)) / 128, 1)[None, :]
        * np.minimum(np.minimum(np.arange(512), 511 - np.arange(512)) / 128, 1)[:, None]
    )
    return (t * w[..., None] + s * (1 - w[..., None])).astype(np.uint8)


for i, c in enumerate(picked):
    cv2.imwrite(
        os.path.join(ATL, f"chillon_stone_{i}.jpg"), seamless(c[2]), [cv2.IMWRITE_JPEG_QUALITY, 90]
    )
D_ = json.load(open(OUT))
D_["stones"] = len(picked)
D_["credits"] += [
    dict(title=c[3]["title"], author=c[3]["author"], license=c[3]["license"], link=c[3]["link"])
    for c in picked
    if c[3]["file"] not in used
]
json.dump(D_, open(OUT, "w"), indent=1, ensure_ascii=False)
print(len(picked), "stone samples from", [c[1] for c in picked])
