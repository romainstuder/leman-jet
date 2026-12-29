"""Castle tool: mark walls on a photo by naming a few landmarks instead of clicking corners.

Give the pixel position of at least five landmarks (sites/<slug>/landmarks.json: tower tops, from towers.py) in a photo
from data/photos_<slug>/. The script works out where the camera stood and its focal length, reports how well that fits,
draws every wall facing the camera on the photo (sites/<slug>/check_<photo>.jpg), and, with --walls, adds those walls
to sites/<slug>/marks.json with their corners projected into the photo. Then run castle.py again, or apply_marks.py.

    uv run --with opencv-python-headless python tools/castle/solve_photo.py chillon commons_87770.jpg \\
        round_1=836,322 round_2=1068,368 round_3=1157,405 turret_1=328,388 square_1=600,255
    (look at check_commons_87770.jpg, pick the walls that are clear of trees, boats and bridges; --replace forgets
     this photo's earlier marks)
    uv run --with opencv-python-headless python tools/castle/solve_photo.py chillon commons_87770.jpg ... --walls 15,14,13

A mean error under about 5 px is a good fit. Pixel positions are on the photo as shown (rotated upright). If two towers
look alike, check landmarks.json: the numbers run from south to north.
"""

import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
slug, photo = sys.argv[1], sys.argv[2]
args = sys.argv[3:]
walls_arg = None
SITE = os.path.join(HERE, "sites", slug)
if "--walls" in args:
    i = args.index("--walls")
    walls_arg = [int(x) for x in args[i + 1].split(",")]
    args = args[:i] + args[i + 2 :]
fresh = "--replace" in args
args = [x for x in args if x != "--replace"]  # --replace: forget this photo's earlier marks
LM = json.load(open(os.path.join(SITE, "landmarks.json")))
plan = json.load(open(os.path.join(SITE, "walls_plan.json")))
obj, img = [], []
for a in args:
    k, v = a.split("=")
    obj.append(LM[k])
    img.append([float(x) for x in v.split(",")])
if len(obj) < 5:
    sys.exit("give at least five landmarks")
path = os.path.join(ROOT, "data", f"photos_{slug}", photo)
im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
w, h = im.size
O = np.array(
    [*plan["centre_lv95"], np.mean([v[2] for k, v in LM.items() if not k.startswith("_")])]
)
obj = np.array(obj, float) - O
img = np.array(img, float)
best = None
rec = (
    {
        p["file"]: p
        for p in json.load(open(os.path.join(ROOT, "data", f"photos_{slug}", "photos.json")))
    }.get(photo, {})
    if os.path.exists(os.path.join(ROOT, "data", f"photos_{slug}", "photos.json"))
    else {}
)
f35 = rec.get("f35")
fn = rec.get("f_norm")
if f35:
    fr = (
        np.linspace(0.85, 1.15, 31) * f35 / 36 * w
    )  # recorded lens (35 mm equivalent): search near it
elif fn:
    fr = np.linspace(0.85, 1.15, 31) * fn * max(w, h)
else:
    fr = np.linspace(0.5, 4.0, 141) * w  # not recorded: search it
for f in fr:
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]])
    ok, rv, tv = cv2.solvePnP(obj, img, K, None, flags=cv2.SOLVEPNP_SQPNP)
    if not ok:
        continue
    ok, rv, tv = cv2.solvePnP(obj, img, K, None, rv, tv, True, cv2.SOLVEPNP_ITERATIVE)
    pr, _ = cv2.projectPoints(obj, rv, tv, K, None)
    err = float(np.sqrt(((pr.reshape(-1, 2) - img) ** 2).sum(1)).mean())
    if best is None or err < best[0]:
        best = (err, f, rv, tv, K)
assert best is not None, "no camera fits these points"
err, f, rv, tv, K = best
R, _ = cv2.Rodrigues(rv)
C = (-R.T @ tv).ravel() + O
print(
    f"mean error {err:.1f} px, focal {f:.0f} px, camera at E {C[0]:.1f} N {C[1]:.1f}, {C[2]:.1f} m above sea level"
)
pr, _ = cv2.projectPoints(obj, rv, tv, K, None)
for a, p in zip(args, pr.reshape(-1, 2)):
    print(f"  {a.split('=')[0]}: given {a.split('=')[1]}, fits {p[0]:.0f},{p[1]:.0f}")
ce, cn = plan["centre_lv95"]
d = ImageDraw.Draw(im)
quads = {}
for wl in plan["walls"]:
    L = np.array(wl["left"]) + [ce, cn]
    Rr = np.array(wl["right"]) + [ce, cn]
    v = C[:2] - (L + Rr) / 2
    if (v @ wl["n"]) / np.linalg.norm(v) < 0.25:
        continue  # faces away
    q, _ = cv2.projectPoints(
        np.array(
            [
                (*L, 372 + wl["bot"]),
                (*Rr, 372 + wl["bot"]),
                (*Rr, 372 + wl["top"]),
                (*L, 372 + wl["top"]),
            ]
        )
        - O,
        rv,
        tv,
        K,
        None,
    )
    q = q.reshape(-1, 2)
    if (q[:, 0] < 0).all() or (q[:, 0] > w).all():
        continue
    quads[wl["id"]] = q
    d.polygon([(float(x), float(y)) for x, y in q], outline=(255, 40, 40))
    d.text(tuple(q.mean(0) - 6), str(wl["id"]), fill=(255, 255, 0))
for p in img:
    d.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], outline=(0, 255, 255), width=2)
out = os.path.join(SITE, "check_" + os.path.splitext(photo)[0] + ".jpg")
im.save(out, quality=88)
print("walls facing the camera:", sorted(quads), "->", out)
if walls_arg:
    mp = os.path.join(SITE, "marks.json")
    marks = json.load(open(mp)) if os.path.exists(mp) else []
    if fresh:
        marks = [m for m in marks if m["photo"] != photo]
    W = {wl["id"]: wl for wl in plan["walls"]}
    for k in walls_arg:
        if k not in quads:
            print("  wall", k, "does not face this camera")
            continue
        marks = [m for m in marks if not (m["wall"] == k and m["photo"] == photo)]
        wl = W[k]
        lv = [
            round(wl["left"][0] + ce, 2),
            round(wl["left"][1] + cn, 2),
            round(wl["right"][0] + ce, 2),
            round(wl["right"][1] + cn, 2),
            wl["bot"],
            wl["top"],
        ]
        marks.append(
            dict(
                wall=k,
                photo=photo,
                size=[w, h],
                pts=quads[k].round(1).tolist(),
                u=[0, 1],
                h=[wl["bot"], wl["top"]],
                lv=lv,
            )
        )  # lv: where the wall is, so the mark survives a rebuild
    json.dump(marks, open(mp, "w"), indent=1)
    print(len(walls_arg), "walls added to", mp)
