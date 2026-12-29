"""Château de Chillon: mark walls on a photo by naming a few landmarks instead of clicking corners.

Give the pixel position of at least five landmarks (landmarks.json: tower tops, turrets, the keep's and the Tour du Duc's
roof apexes) in a photo. The script works out where the camera stood and its focal length, reports how well that fits,
draws every wall facing the camera on the photo (check_<photo>.jpg), and, with --walls, adds those walls to marks.json
with their corners projected into the photo. Then run apply_marks.py as usual.

    uv run --with opencv-python-headless python tools/chillon/solve_photo.py commons_87770.jpg \\
        tower_south=836,322 tower_middle=1068,368 tower_north=1157,405 turret_south=328,388 duc_apex=600,255
    (look at tools/chillon/check_commons_87770.jpg, pick the walls that are clear of trees, boats and bridges)
    uv run --with opencv-python-headless python tools/chillon/solve_photo.py commons_87770.jpg ... --walls 15,14,13,12,11,10,9

A mean error under about 5 px is a good fit. Pixel positions are on the photo as shown (rotated upright).
"""

import json
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
photo = sys.argv[1]
args = sys.argv[2:]
walls_arg = None
if "--walls" in args:
    i = args.index("--walls")
    walls_arg = [int(x) for x in args[i + 1].split(",")]
    args = args[:i] + args[i + 2 :]
LM = json.load(open(os.path.join(HERE, "landmarks.json")))
plan = json.load(open(os.path.join(HERE, "walls_plan.json")))
obj, img = [], []
for a in args:
    k, v = a.split("=")
    obj.append(LM[k])
    img.append([float(x) for x in v.split(",")])
if len(obj) < 5:
    sys.exit("give at least five landmarks")
path = os.path.join(ROOT, "data", "photos_chillon", photo)
im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
w, h = im.size
O = np.array([2560715.0, 1140440.0, 372.0])
obj = np.array(obj, float) - O
img = np.array(img, float)
best = None
for f in np.linspace(0.5, 4.0, 141) * w:  # the focal length is rarely recorded: search it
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
    f"mean error {err:.1f} px, focal {f:.0f} px, camera at E {C[0]:.1f} N {C[1]:.1f}, {C[2] - 372:.1f} m above the lake"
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
out = os.path.join(HERE, "check_" + os.path.splitext(photo)[0] + ".jpg")
im.save(out, quality=88)
print("walls facing the camera:", sorted(quads), "->", out)
if walls_arg:
    mp = os.path.join(HERE, "marks.json")
    marks = json.load(open(mp)) if os.path.exists(mp) else []
    W = {wl["id"]: wl for wl in plan["walls"]}
    for k in walls_arg:
        if k not in quads:
            print("  wall", k, "does not face this camera")
            continue
        marks = [m for m in marks if not (m["wall"] == k and m["photo"] == photo)]
        marks.append(
            dict(
                wall=k,
                photo=photo,
                size=[w, h],
                pts=quads[k].round(1).tolist(),
                u=[0, 1],
                h=[W[k]["bot"], W[k]["top"]],
            )
        )
    json.dump(marks, open(mp, "w"), indent=1)
    print(len(walls_arg), "walls added to", mp)
