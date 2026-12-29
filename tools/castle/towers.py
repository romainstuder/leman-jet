"""Castle tool, step 4: find the towers. Round ones: peaks in the survey that a cone fits (apex, slope, radius).
Square ones: peaks the roof falls away from on every side, that a pyramid or hipped roof fits (orientation, size, eaves).
Writes cones.json and hips.json, and landmarks.json in the castle's folder (tops to name on photos, for solve_photo.py)."""

import json
import os
import pickle

import cv2
import numpy as np
from common import site, site_dir
from shapely.geometry import Point

CASTLE0 = pickle.load(open("outline.pkl", "rb"))
from scipy import ndimage as ndi

B = json.load(open("box.json"))
top = np.load("top.npy")
H, W = top.shape
res = 0.5
dtm = np.load("dtm.npy")
z = np.where(np.isfinite(top), top, dtm).astype(float)
G = ndi.minimum_filter(dtm, size=41)  # the ground round about
E = B["e0"] + (np.arange(W) + 0.5) * res
N = B["n1"] - (np.arange(H) + 0.5) * res
EE, NN = np.meshgrid(E, N)
mx = ndi.maximum_filter(z, size=7)
peaks = np.argwhere((z == mx) & (z - G > 8))
cones = []
for r, c in peaks:
    best = None
    # refine the apex position to sub-cell by fitting, for growing radii
    for R in np.arange(1.0, 6.01, 0.25):
        m = (EE - EE[r, c]) ** 2 + (NN - NN[r, c]) ** 2 <= (R + 0.6) ** 2
        rr, cc = np.nonzero(m)
        pts = np.c_[EE[rr, cc], NN[rr, cc], z[rr, cc]]
        # cone: h = a - s * hypot(e - x0, n - y0); search x0,y0 on a small grid, solve a,s by least squares
        fit = None
        for dx in np.linspace(-0.75, 0.75, 7):
            for dy in np.linspace(-0.75, 0.75, 7):
                x0, y0 = EE[r, c] + dx, NN[r, c] + dy
                d = np.hypot(pts[:, 0] - x0, pts[:, 1] - y0)
                k = d <= R
                if k.sum() < 8:
                    continue
                A = np.c_[np.ones(k.sum()), -d[k]]
                (a, s), *_ = np.linalg.lstsq(A, pts[k, 2], rcond=None)
                rms = float(np.sqrt(np.mean((A @ [a, s] - pts[k, 2]) ** 2)))
                if fit is None or rms < fit[0]:
                    fit = (rms, x0, y0, a, s, int(k.sum()))
        if fit is None:
            continue
        rms, x0, y0, a, s, n = fit
        # the edge: the surface just outside R must drop clearly below the cone (a wall), or meet a lower roof
        ring = np.abs(np.hypot(EE - x0, NN - y0) - (R + 0.75)) < 0.3
        drop = float(np.median(a - s * (R + 0.75) - z[ring])) if ring.any() else 0
        if rms < 0.45 and 1.0 < s < 4.5:
            best = dict(x=x0, y=y0, apex=a, s=s, R=R, rms=rms, drop=drop, n=n)
        elif best is not None:
            break
    if best and best["R"] >= 1.0 and best["drop"] > 1.0:
        cones.append({k: float(v) for k, v in best.items()})
# keep the strongest of overlapping candidates
cones = [
    c for c in cones if CASTLE0.buffer(3).contains(Point(c["x"], c["y"]))
]  # turrets can stand on the edge
cones.sort(key=lambda c: -c["R"])
out = []
for c in cones:
    if all(np.hypot(c["x"] - o["x"], c["y"] - o["y"]) > max(c["R"], o["R"]) for o in out):
        out.append(c)
json.dump(out, open("cones.json", "w"), indent=1)
for c in out:
    print(
        f"tower at {c['x']:.1f}, {c['y']:.1f}: radius {c['R']:.2f} m, eaves {c['apex'] - c['s'] * c['R']:.1f} m, top {c['apex']:.1f} m above sea level"
    )

# ---------- square towers with pyramid or hipped roofs (the keep, the Tour du Duc): the same idea with a rectangle
TOWER_C = [(c["x"], c["y"], c["R"]) for c in out]
import pickle

from shapely.geometry import Point

CASTLE = pickle.load(open("outline.pkl", "rb"))
zo = ndi.grey_opening(z, size=3)  # no flagpoles or finials
mxl = ndi.maximum_filter(zo, size=15)
hips = []
for r, c in np.argwhere((zo == mxl) & (zo - G > 12)):
    x0, y0, a0 = EE[r, c], NN[r, c], zo[r, c]
    if any(np.hypot(x0 - cx, y0 - cy) < cr + 3 for cx, cy, cr in TOWER_C):
        continue
    if any(np.hypot(x0 - h_["x"], y0 - h_["y"]) < 4 for h_ in hips):
        continue
    if not CASTLE.contains(Point(x0, y0)):
        continue
    ring6 = np.abs(np.hypot(EE - x0, NN - y0) - 6) < 0.4
    if (zo[ring6] < a0 - 4).mean() < 0.7:
        continue  # a tower roof falls away all round; a wing's ridge runs on
    win = (np.abs(EE - x0) < 10) & (np.abs(NN - y0) < 10)
    Ew, Nw, Zw = EE[win], NN[win], zo[win]
    best = None
    for th in np.radians(np.arange(0, 90, 3)):  # search the roof: orientation, size, eaves
        du0 = np.abs((Ew - x0) * np.cos(th) + (Nw - y0) * np.sin(th))
        dv0 = np.abs(-(Ew - x0) * np.sin(th) + (Nw - y0) * np.cos(th))
        for a in np.arange(3, 9.01, 0.5):
            for b in np.arange(3, a + 0.01, 0.5):
                m = (du0 < a - 0.3) & (dv0 < b - 0.3)
                if m.sum() < 20:
                    continue
                for eave in np.arange(a0 - 10, a0 - 3.9, 0.5):
                    sl = (a0 - eave) / b
                    mod = a0 - sl * np.maximum(dv0[m], du0[m] - (a - b))
                    rms = float(np.sqrt(np.mean((mod - Zw[m]) ** 2)))
                    # prefer the biggest roof that still fits: the walls around it must drop below the eaves
                    ring = (du0 < a + 1.2) & (dv0 < b + 1.2) & ~((du0 < a + 0.2) & (dv0 < b + 0.2))
                    drop = float(np.median(eave - Zw[ring])) if ring.any() else 0
                    score = rms - 0.15 * min(drop, 4)
                    if drop > 0.8 and (best is None or score < best[0]):
                        best = (score, rms, th, a, b, eave, drop)
    if best is None or best[1] > 1.6:
        continue
    _, rms, th, a, b, eave, drop = best
    hips.append(
        dict(
            x=float(x0),
            y=float(y0),
            a=float(a),
            b=float(b),
            th=float(th),
            apex=float(a0),
            eave=float(eave),
            rms=rms,
        )
    )
    print(
        f"square tower at {x0:.1f}, {y0:.1f}: {2 * a:.1f} x {2 * b:.1f} m, eaves {eave:.1f} m, top {a0:.1f} m (fit {rms:.2f} m)"
    )
# the fit often finds only the clean top of a tower roof (dormers, a lopsided apex). The tower's footprint is clearer:
# grow from the apex over the roof until the surface drops off a cliff (the tower's walls), and fit the roof to that.
from collections import deque

for h_ in hips:
    r0, c0 = int((B["n1"] - h_["y"]) / 0.5), int((h_["x"] - B["e0"]) / 0.5)
    seen = np.zeros((H, W), bool)
    seen[r0, c0] = True
    q = deque([(r0, c0)])
    cells = []
    while q and len(cells) < 1200:
        r_, c_ = q.popleft()
        cells.append((r_, c_))
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a_, b_ = r_ + dr, c_ + dc
            if (
                0 <= a_ < H
                and 0 <= b_ < W
                and not seen[a_, b_]
                and zo[a_, b_] > zo[r_, c_] - 1.6
                and zo[a_, b_] > h_["apex"] - 12
            ):
                seen[a_, b_] = True
                q.append((a_, b_))
    if len(cells) >= 1200:
        continue  # ran on into other roofs: keep the fit
    pts = np.array([[EE[r_, c_], NN[r_, c_]] for r_, c_ in cells], np.float32)
    (cx, cy), (w_, hh), ang = cv2.minAreaRect(pts)
    w_ += 0.5
    hh += 0.5
    a2, b2 = max(w_, hh) / 2, min(w_, hh) / 2
    th2 = np.radians(ang if w_ >= hh else ang + 90)
    if not (b2 > h_["b"] + 0.75 and b2 < 9 and a2 < 14) or len(cells) * 0.25 < 0.75 * 4 * a2 * b2:
        continue
    edge = [
        zo[r_, c_]
        for r_, c_ in cells
        if not all(seen[r_ + dr, c_ + dc] for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    ]
    eave2 = float(np.median(edge))
    s2 = (h_["apex"] - eave2) / b2
    du = np.abs((pts[:, 0] - cx) * np.cos(th2) + (pts[:, 1] - cy) * np.sin(th2))
    dv = np.abs(-(pts[:, 0] - cx) * np.sin(th2) + (pts[:, 1] - cy) * np.cos(th2))
    rms2 = float(
        np.sqrt(
            np.mean(
                (
                    h_["apex"]
                    - s2 * np.maximum(dv, du - (a2 - b2))
                    - np.array([zo[r_, c_] for r_, c_ in cells])
                )
                ** 2
            )
        )
    )
    if rms2 > 2.0 or eave2 > h_["apex"] - 2:
        continue
    print(
        f"  square tower at {h_['x']:.1f}, {h_['y']:.1f}: footprint from its walls {2 * a2:.1f} x {2 * b2:.1f} m (was {2 * h_['a']:.1f} x {2 * h_['b']:.1f}), eaves {eave2:.1f} m, fit {rms2:.2f} m"
    )
    h_.update(
        x=float(cx), y=float(cy), a=float(a2), b=float(b2), th=float(th2), eave=eave2, rms=rms2
    )
json.dump(hips, open("hips.json", "w"), indent=1)

# ---------- landmarks for solve_photo.py: every tower top, named from south to north
lm = {
    "_about": "Tops that are easy to recognise on photos of the castle, in Swiss coordinates (LV95, metres) and height "
    "above sea level, from the survey (towers.py). Round towers and square towers are numbered from south to north."
}
for i, c in enumerate(sorted([c for c in out if c["R"] >= 1.5], key=lambda c: c["y"])):
    lm[f"round_{i + 1}"] = [round(c["x"], 2), round(c["y"], 2), round(c["apex"], 2)]
for i, c in enumerate(sorted([c for c in out if c["R"] < 1.5], key=lambda c: c["y"])):
    lm[f"turret_{i + 1}"] = [round(c["x"], 2), round(c["y"], 2), round(c["apex"], 2)]
for i, h_ in enumerate(sorted(hips, key=lambda h_: h_["y"])):
    lm[f"square_{i + 1}"] = [round(h_["x"], 2), round(h_["y"], 2), round(h_["apex"], 2)]
os.makedirs(site_dir(site()), exist_ok=True)
lp = os.path.join(site_dir(site()), "landmarks.json")
old = json.load(open(lp)) if os.path.exists(lp) else {}
lm.update(
    {k: v for k, v in old.items() if not k.startswith(("round_", "turret_", "square_", "_about"))}
)  # keep names added by hand
json.dump(lm, open(lp, "w"), indent=1)
print(len(lm) - 1, "landmarks in", lp)
