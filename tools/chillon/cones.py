"""Château de Chillon, step 4: find the round towers: peaks in the survey that a cone fits (apex, slope, radius).
Writes cones.json. Run in the build folder after facets.py."""

import json

import numpy as np
from scipy import ndimage as ndi

B = json.load(open("box.json"))
top = np.load("top.npy")
H, W = top.shape
res = 0.5
z = np.nan_to_num(top, nan=372.0).astype(float)
E = B["e0"] + (np.arange(W) + 0.5) * res
N = B["n1"] - (np.arange(H) + 0.5) * res
EE, NN = np.meshgrid(E, N)
mx = ndi.maximum_filter(z, size=7)
peaks = np.argwhere((z == mx) & (z > 372 + 8))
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
cones.sort(key=lambda c: -c["R"])
out = []
for c in cones:
    if all(np.hypot(c["x"] - o["x"], c["y"] - o["y"]) > max(c["R"], o["R"]) for o in out):
        out.append(c)
json.dump(out, open("cones.json", "w"), indent=1)
for c in out:
    print(
        f"tower at {c['x']:.1f}, {c['y']:.1f}: radius {c['R']:.2f} m, eaves {c['apex'] - c['s'] * c['R'] - 372:.1f} m, top {c['apex'] - 372:.1f} m above the lake"
    )

# ---------- square towers with pyramid or hipped roofs (the keep, the Tour du Duc): the same idea with a rectangle
TOWER_C = [(c["x"], c["y"], c["R"]) for c in out]
import os
import pickle

from shapely.geometry import Point

CASTLE = (
    pickle.load(open("outline_dsm.pkl", "rb"))
    if os.path.exists("outline_dsm.pkl")
    else pickle.load(open("castle.pkl", "rb"))
)
zo = ndi.grey_opening(z, size=3)  # no flagpoles or finials
mxl = ndi.maximum_filter(zo, size=15)
hips = []
for r, c in np.argwhere((zo == mxl) & (zo > 372 + 12)):
    x0, y0, a0 = EE[r, c], NN[r, c], zo[r, c]
    if any(np.hypot(x0 - cx, y0 - cy) < cr + 3 for cx, cy, cr in TOWER_C):
        continue
    if any(np.hypot(x0 - h_["x"], y0 - h_["y"]) < 4 for h_ in hips):
        continue
    if not CASTLE.contains(Point(x0, y0)):
        continue
    ring6 = np.abs(np.hypot(EE - x0, NN - y0) - 6) < 0.4
    if (zo[ring6] < a0 - 4).mean() < 0.9:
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
        f"square tower at {x0:.1f}, {y0:.1f}: {2 * a:.1f} x {2 * b:.1f} m, eaves {eave - 372:.1f} m, top {a0 - 372:.1f} m (fit {rms:.2f} m)"
    )
json.dump(hips, open("hips.json", "w"), indent=1)
