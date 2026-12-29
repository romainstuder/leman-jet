"""Château de Chillon, step 3: split the surveyed roofs (swissSURFACE3D, 0.5 m) into flat faces by growing regions of
equal slope. Writes lab.npy (the face of each cell) and planes.json. Run in the build folder after outline_dsm.py."""

import json
import pickle

import cv2
import numpy as np
from scipy import ndimage as ndi
from shapely.ops import unary_union

B = json.load(open("box.json"))
dsm = np.load("dsm.npy")
top = np.load("top.npy")
H, W = top.shape
res = 0.5
parts = [p for p, *_ in pickle.load(open("parts.pkl", "rb"))]
u = unary_union([p.buffer(0.05) for p in parts]).buffer(-0.05)
import os

if os.path.exists("outline_dsm.pkl"):
    u = pickle.load(open("outline_dsm.pkl", "rb"))  # the surveyed outline (outline_dsm.py)
mask = np.zeros((H, W), np.uint8)
for g in u.geoms if hasattr(u, "geoms") else [u]:
    cv2.fillPoly(
        mask,
        [
            np.array(
                [[(e - B["e0"]) / res, (B["n1"] - n) / res] for e, n in g.exterior.coords], np.int32
            )
        ],
        1,
    )
    for r in g.interiors:
        cv2.fillPoly(
            mask,
            [np.array([[(e - B["e0"]) / res, (B["n1"] - n) / res] for e, n in r.coords], np.int32)],
            0,
        )
z = np.where(np.isfinite(top), top, np.nanmedian(top)).astype(float)
zs = ndi.gaussian_filter(z, 0.8)
gy, gx = np.gradient(zs, res)  # rows go south: gy is d/d(south)
nrm = np.dstack([-gx, gy, np.ones_like(gx)])
nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
E = B["e0"] + (np.arange(W) + 0.5) * res
N = B["n1"] - (np.arange(H) + 0.5) * res
EE, NN = np.meshgrid(E, N)
lab = np.zeros((H, W), int)
planes = []
# curvature: how far the cell is from the plane of its 3x3 neighbourhood (low on planar roofs)
lap = np.abs(ndi.laplace(z))


def grow(lap_max, seed_dot, seed_d, dot, d, min_cells):
    """Grow flat faces from the smoothest free cells: a neighbour joins if its slope and height fit the face."""
    order = np.argsort(np.where((mask > 0) & (lab == 0), lap, 1e9), axis=None)
    for s in order:
        r, c = divmod(s, W)
        if mask[r, c] == 0 or lab[r, c] or lap[r, c] > lap_max:
            continue
        k = len(planes) + 1
        reg = [(r, c)]
        lab[r, c] = k
        n0 = nrm[r, c].copy()
        p0 = np.array([EE[r, c], NN[r, c], z[r, c]])
        pl = None
        i = 0
        while i < len(reg):
            rr, cc = reg[i]
            i += 1
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = rr + dr, cc + dc
                if 0 <= a < H and 0 <= b < W and mask[a, b] and not lab[a, b]:
                    q = np.array([EE[a, b], NN[a, b], z[a, b]])
                    if pl is None:
                        ok = nrm[a, b] @ n0 > seed_dot and abs((q - p0) @ n0) < seed_d
                    else:
                        ok = nrm[a, b] @ pl[:3] > dot and abs(q @ pl[:3] + pl[3]) < d
                    if ok:
                        lab[a, b] = k
                        reg.append((a, b))
            if len(reg) in (8, 12, 40, 150, 600):  # refit the plane as the region grows
                P = np.array([[EE[a, b], NN[a, b], z[a, b]] for a, b in reg])
                m = P.mean(0)
                _, _, vt = np.linalg.svd(P - m)
                n = vt[2] * np.sign(vt[2][2])
                pl = np.r_[n, -n @ m]
        if len(reg) < min_cells:
            for a, b in reg:
                lab[a, b] = -1
            continue
        P = np.array([[EE[a, b], NN[a, b], z[a, b]] for a, b in reg])
        m = P.mean(0)
        _, _, vt = np.linalg.svd(P - m)
        n = vt[2] * np.sign(vt[2][2])
        planes.append(
            dict(
                n=n.tolist(),
                d=float(-n @ m),
                cnt=len(reg),
                slope=float(np.degrees(np.arccos(n[2]))),
            )
        )


grow(0.6, 0.97, 0.35, 0.95, 0.3, 10)  # strict: the clear roof faces
n1 = len(planes)
lab[lab < 0] = 0
grow(1.2, 0.93, 0.5, 0.92, 0.45, 6)  # looser, on what is left: small and rougher faces
print(len(planes) - n1, "more faces on the second pass")
lab[lab < 0] = 0
np.save("lab.npy", lab)
json.dump(planes, open("planes.json", "w"))
print(len(planes), "facets; cells covered", (lab > 0).sum(), "of", mask.sum())
