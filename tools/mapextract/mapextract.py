#!/usr/bin/env python3
"""
mapextract.py — turn a piece of a topographic map (swisstopo style, screenshot or scan) into georeferenced vector features.

  uv run python mapextract.py map.png                       # automatic: scale from the km grid, position from the place names
  uv run python mapextract.py map.png --near "Blonay"       # help the name search when names are ambiguous
  uv run python mapextract.py map.png --ctrl 412,388,6.9144,46.4969 --ctrl 1210,760,6.93,46.49   # pixel x,y -> lon,lat
  uv run python mapextract.py map.png --scale 25000 --dpi 96 # if there is no grid and you know the print scale
  uv run python mapextract.py map.png --mpp 0.85              # metres per pixel, e.g. from another screenshot at the same zoom

What it finds (by colour, shape and OCR):
  scale        metres per pixel, from the 1 km grid lines (or control points / names)
  coordinates  an affine transform pixel -> Swiss LV95 -> WGS84, from names looked up in the swisstopo gazetteer,
               then refined by fitting the map's buildings to swisstopo's official footprints
  buildings    filled black blocks            -> polygons
  roads        solid black lines / cased roads -> centre lines
  paths        dashed black lines             -> centre lines
  rivers       blue lines                     -> centre lines
  lakes        large blue areas               -> polygons
  marsh        blue hatching                  -> polygons
  forest       green areas                    -> polygons
  contours     brown lines (+ their labels)   -> lines with elevation where a label is found
  names        OCR'd words and lines          -> points with text
  spot heights OCR'd numbers next to points   -> points with elevation

Output: <out>/<stem>.geojson (WGS84) and <out>/<stem>_debug.png (what was recognised, drawn over the map).
Needs: pip install opencv-python numpy scikit-image pytesseract pyproj requests ; brew install tesseract tesseract-lang
"""

import argparse
import json
import math
import os
import re
from typing import Any

import cv2
import numpy as np
from skimage.morphology import skeletonize

try:
    import pytesseract
except ImportError:
    pytesseract = None
try:
    import requests
except ImportError:
    requests = None
from pyproj import Transformer

LV95_TO_WGS = Transformer.from_crs(2056, 4326, always_xy=True)
WGS_TO_LV95 = Transformer.from_crs(4326, 2056, always_xy=True)


# ------------------------------------------------------------------------------------------------ colour classes
def masks(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    H, S, V = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    black = (V < 100).astype(np.uint8)
    ink = (((V < 165) & (S < 32)) | (V < 90)).astype(np.uint8)  # grey road casings and dashed paths
    blue = ((H >= 92) & (H <= 118) & (S > 30) & (V > 90)).astype(np.uint8)
    brown = ((H >= 8) & (H <= 27) & (S > 28) & (V > 110) & (V < 240)).astype(np.uint8)
    green = ((H >= 30) & (H <= 62) & (S > 22) & (V > 110)).astype(np.uint8)
    return dict(black=black, ink=ink, blue=blue, brown=brown, green=green, gray=gray)


# ------------------------------------------------------------------------------------------------ OCR
def ocr(img, lang):
    if pytesseract is None:
        print("! pytesseract missing: names and heights are skipped")
        return []
    up = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    g = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
    # keep dark ink only, so hillshading and area colours don't confuse the OCR
    ink = np.where(g < 120, 0, 255).astype(np.uint8)
    d = pytesseract.image_to_data(
        ink, lang=lang, config="--psm 11", output_type=pytesseract.Output.DICT
    )
    words: list[dict[str, Any]] = []
    for i, t in enumerate(d["text"]):
        t = t.strip()
        c = float(d["conf"][i])
        if not t or c < 55:
            continue
        if not re.search(r"[A-Za-zÀ-ÿ]{2,}|\d{3,4}", t):
            continue
        x, y, w, h = d["left"][i] / 2, d["top"][i] / 2, d["width"][i] / 2, d["height"][i] / 2
        words.append(dict(t=t, x=x, y=y, w=w, h=h, c=c))
    # join words that sit on the same baseline into names ("Les Conversions", "Restaurant La Châ")
    words.sort(key=lambda w: (round(w["y"] / 6), w["x"]))
    lines: list[dict[str, Any]] = []
    for w in words:
        if re.fullmatch(r"\d{3,4}", w["t"]):
            lines.append(dict(w, kind="number"))
            continue
        for L in lines:
            if (
                L.get("kind") == "name"
                and abs(L["y"] - w["y"]) < 0.6 * w["h"]
                and 0 <= w["x"] - (L["x"] + L["w"]) < 1.4 * w["h"]
            ):
                L["t"] += " " + w["t"]
                L["w"] = w["x"] + w["w"] - L["x"]
                L["h"] = max(L["h"], w["h"])
                break
        else:
            lines.append(dict(w, kind="name"))
    names = [L for L in lines if L["kind"] == "name"]
    for L in sorted(names, key=lambda l: l["y"]):
        for M_ in names:
            if M_ is L or M_.get("gone") or L.get("gone"):
                continue
            if 0 < M_["y"] - (L["y"] + L["h"]) < 0.9 * L["h"] and abs(
                (M_["x"] + M_["w"] / 2) - (L["x"] + L["w"] / 2)
            ) < 0.6 * max(L["w"], M_["w"]):
                L["t"] += " " + M_["t"]
                L["w"] = max(L["x"] + L["w"], M_["x"] + M_["w"]) - min(L["x"], M_["x"])
                L["x"] = min(L["x"], M_["x"])
                L["h"] = M_["y"] + M_["h"] - L["y"]
                M_["gone"] = True
    return [L for L in lines if not L.get("gone")]


def ocr_brown_numbers(img, brown, lang):
    """Contour labels are printed in the contour colour; read them on their own."""
    if pytesseract is None:
        return []
    m = cv2.dilate(brown, np.ones((2, 2), np.uint8))
    im = np.where(m > 0, 0, 255).astype(np.uint8)
    im = cv2.resize(im, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    out = []
    for rot in (0, 90, 270):
        r = np.ascontiguousarray(np.rot90(im, k=rot // 90)) if rot else im
        d = pytesseract.image_to_data(
            r,
            lang=lang,
            config="--psm 11 -c tessedit_char_whitelist=0123456789",
            output_type=pytesseract.Output.DICT,
        )
        for i, t in enumerate(d["text"]):
            t = t.strip()
            if re.fullmatch(r"\d{3,4}", t) and float(d["conf"][i]) > 50:
                cx, cy = (
                    (d["left"][i] + d["width"][i] / 2) / 2,
                    (d["top"][i] + d["height"][i] / 2) / 2,
                )
                H, W = im.shape[0] / 2, im.shape[1] / 2
                if rot == 90:
                    cx, cy = W - cy, cx
                elif rot == 270:
                    cx, cy = cy, H - cx
                if int(t) % 10 == 0:
                    out.append(dict(e=int(t), x=cx, y=cy))
    return out


# ------------------------------------------------------------------------------------------------ geometry helpers
def trace(skel, min_len=6):
    """Skeleton pixels -> polylines (split at junctions)."""
    sk = (skel > 0).astype(np.uint8)
    H, W = sk.shape
    nb = cv2.filter2D(sk, -1, np.ones((3, 3), np.float32), borderType=cv2.BORDER_CONSTANT) - 1
    nb = nb * sk
    ys, xs = np.nonzero(sk)
    pts = set(zip(ys.tolist(), xs.tolist()))
    seen = set()
    lines = []

    def nbrs(p):
        y, x = p
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (dy or dx) and (y + dy, x + dx) in pts:
                    yield (y + dy, x + dx)

    starts = [p for p in pts if nb[p] != 2] + list(pts)
    for s in starts:
        for n0 in list(nbrs(s)):
            if (s, n0) in seen or (n0, s) in seen:
                continue
            line = [s, n0]
            seen.add((s, n0))
            prev, cur = s, n0
            while nb[cur] == 2:
                nx = [
                    q
                    for q in nbrs(cur)
                    if q != prev and (cur, q) not in seen and (q, cur) not in seen
                ]
                if not nx:
                    break
                q = nx[0]
                seen.add((cur, q))
                line.append(q)
                prev, cur = cur, q
            if len(line) >= min_len:
                lines.append([(x, y) for y, x in line])
    return lines


def simplify(line, eps=1.2):
    a = np.array(line, np.float32).reshape(-1, 1, 2)
    s = cv2.approxPolyDP(a, eps, False).reshape(-1, 2)
    return [tuple(map(float, p)) for p in s]


def length(line):
    return sum(math.dist(line[i], line[i + 1]) for i in range(len(line) - 1))


def join_dashes(segs, gap=14, ang=0.6):
    """Greedily chain short dashes end to end into paths."""
    segs = [list(s) for s in segs]
    changed = True
    while changed:
        changed = False
        for i in range(len(segs)):
            a = segs[i]
            if not a:
                continue
            for j in range(len(segs)):
                b = segs[j]
                if i == j or not b:
                    continue
                for (ea, da, fa), (eb, db, fb) in [
                    (
                        (
                            a[-1],
                            (a[-1][0] - a[-2][0], a[-1][1] - a[-2][1]) if len(a) > 1 else (0, 0),
                            1,
                        ),
                        (b[0], (b[1][0] - b[0][0], b[1][1] - b[0][1]) if len(b) > 1 else (0, 0), 1),
                    ),
                    (
                        (
                            a[-1],
                            (a[-1][0] - a[-2][0], a[-1][1] - a[-2][1]) if len(a) > 1 else (0, 0),
                            1,
                        ),
                        (
                            b[-1],
                            (b[-2][0] - b[-1][0], b[-2][1] - b[-1][1]) if len(b) > 1 else (0, 0),
                            -1,
                        ),
                    ),
                ]:
                    g = math.dist(ea, eb)
                    if g > gap:
                        continue
                    v = (eb[0] - ea[0], eb[1] - ea[1])
                    nv = math.hypot(*v) or 1
                    nd = math.hypot(*da) or 1
                    if (v[0] * da[0] + v[1] * da[1]) / (nv * nd) < math.cos(ang) and g > 3:
                        continue
                    segs[i] = a + (b if fb == 1 else b[::-1])
                    segs[j] = []
                    a = segs[i]
                    changed = True
                    break
    return [s for s in segs if s]


# ------------------------------------------------------------------------------------------------ feature extraction
def extract(img, args):
    M = masks(img)
    H, W = M["gray"].shape
    feats = []
    lines = ocr(img, args.lang)
    names = [L for L in lines if L["kind"] == "name" and len(L["t"]) >= 3]
    nums = [L for L in lines if L["kind"] == "number"]
    textmask = np.zeros((H, W), np.uint8)
    for L in lines:
        cv2.rectangle(
            textmask,
            (int(L["x"] - 2), int(L["y"] - 2)),
            (int(L["x"] + L["w"] + 2), int(L["y"] + L["h"] + 2)),
            1,
            -1,
        )
    black = M["black"] & (1 - textmask)

    # 1 km grid: long, perfectly straight, thin dark lines running across the map
    grid = dict(v=[], h=[])
    colsum = (M["gray"] < 140).sum(0)
    rowsum = (M["gray"] < 140).sum(1)
    for x in np.nonzero(colsum > 0.8 * H)[0]:
        grid["v"].append(int(x))
    for y in np.nonzero(rowsum > 0.8 * W)[0]:
        grid["h"].append(int(y))

    def merge_ids(v):
        out = []
        for x in sorted(v):
            if out and x - out[-1][-1] <= 2:
                out[-1].append(x)
            else:
                out.append([x])
        return [sum(g) / len(g) for g in out]

    grid = {k: merge_ids(v) for k, v in grid.items()}
    gm = np.zeros_like(black)
    for x in grid["v"]:
        cv2.line(gm, (int(round(x)), 0), (int(round(x)), H), 1, 3)
    for y in grid["h"]:
        cv2.line(gm, (0, int(round(y))), (W, int(round(y))), 1, 3)
    black = black & (1 - gm)

    # buildings: compact filled black blobs
    n, lab, st, _ = cv2.connectedComponentsWithStats(black, connectivity=8)
    bmask = np.zeros_like(black)
    dist = cv2.distanceTransform(black, cv2.DIST_L2, 3)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a < 14 or a > 6000:
            continue
        comp = (lab[y : y + h, x : x + w] == i).astype(np.uint8)
        if dist[y : y + h, x : x + w][comp > 0].max() < 2.2:
            continue
        cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        c = max(cnts, key=cv2.contourArea)
        hull = cv2.convexHull(c)
        sol = cv2.contourArea(c) / max(1, cv2.contourArea(hull))
        if sol < 0.7:
            continue
        poly = cv2.approxPolyDP(c, 1.0, True).reshape(-1, 2) + [x, y]
        bmask[y : y + h, x : x + w] |= comp
        feats.append(dict(kind="building", geom="Polygon", px=[tuple(map(float, p)) for p in poly]))
    black = black & (1 - cv2.dilate(bmask, np.ones((3, 3), np.uint8)))

    # roads and paths: grey/black line ink minus text, buildings and grid; close the double casing of wider roads,
    # thin to centre lines, chain the pieces, then tell solid roads from dashed paths by how much of the line is inked
    raw = M["ink"] & (1 - textmask) & (1 - gm) & (1 - cv2.dilate(bmask, np.ones((5, 5), np.uint8)))
    raw = raw & (1 - cv2.dilate(M["green"] & (M["ink"] == 0), np.ones((1, 1), np.uint8)))
    lm = cv2.morphologyEx(raw, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    segs = [simplify(s_) for s_ in trace(skeletonize(lm > 0).astype(np.uint8), 4)]
    near = cv2.dilate(raw, np.ones((3, 3), np.uint8))
    for s_ in join_dashes(segs, gap=12):
        L = length(s_)
        if L < 50:
            continue
        hit = tot = 0
        for i in range(len(s_) - 1):
            (x0, y0), (x1, y1) = s_[i], s_[i + 1]
            n_ = max(1, int(math.dist(s_[i], s_[i + 1])))
            for k in range(n_):
                x = int(round(x0 + (x1 - x0) * k / n_))
                y = int(round(y0 + (y1 - y0) * k / n_))
                if 0 <= y < H and 0 <= x < W:
                    tot += 1
                    hit += (
                        lm[y, x]
                        and near[y, x]
                        and raw[max(0, y - 1) : y + 2, max(0, x - 1) : x + 2].any()
                    )
        cov = hit / max(1, tot)
        # straight, evenly broken lines are paths; long continuous ones are roads
        feats.append(
            dict(
                kind="road" if cov > 0.9 and L > 70 else "path",
                geom="LineString",
                px=simplify(s_, 1.5),
            )
        )

    # water: lakes (big blue areas), marsh (blue hatching), rivers (blue lines)
    blue = M["blue"]
    n, lab, st, _ = cv2.connectedComponentsWithStats(blue, connectivity=8)
    hatch = np.zeros_like(blue)
    lines_b = np.zeros_like(blue)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a > 6000 and a / (w * h) > 0.6:
            cnts, _ = cv2.findContours(
                (lab == i).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            feats.append(
                dict(
                    kind="lake",
                    geom="Polygon",
                    px=[
                        tuple(map(float, p))
                        for p in cv2.approxPolyDP(
                            max(cnts, key=cv2.contourArea), 1.5, True
                        ).reshape(-1, 2)
                    ],
                )
            )
        elif max(w, h) < 16 and h <= 4:
            hatch[lab == i] = 1
        else:
            lines_b[lab == i] = 1
    hz = cv2.morphologyEx(hatch, cv2.MORPH_CLOSE, np.ones((21, 21), np.uint8))
    for c in cv2.findContours(hz, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        if cv2.contourArea(c) > 2500:
            feats.append(
                dict(
                    kind="marsh",
                    geom="Polygon",
                    px=[tuple(map(float, p)) for p in cv2.approxPolyDP(c, 3, True).reshape(-1, 2)],
                )
            )
    for s in trace(
        skeletonize(cv2.dilate(lines_b, np.ones((2, 2), np.uint8)) > 0).astype(np.uint8), 8
    ):
        s = simplify(s)
        if length(s) > 40:
            feats.append(dict(kind="river", geom="LineString", px=s))

    # forest
    g = cv2.morphologyEx(M["green"], cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    g = cv2.morphologyEx(g, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    for c in cv2.findContours(g, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        if cv2.contourArea(c) > 4000:
            feats.append(
                dict(
                    kind="forest",
                    geom="Polygon",
                    px=[tuple(map(float, p)) for p in cv2.approxPolyDP(c, 3, True).reshape(-1, 2)],
                )
            )

    # contours, with elevations from the nearest brown label
    labels = ocr_brown_numbers(img, M["brown"], args.lang) if not args.no_contour_labels else []
    br = cv2.morphologyEx(M["brown"] & (1 - textmask), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    for s in trace(skeletonize(br > 0).astype(np.uint8), 10):
        s = simplify(s, 1.5)
        if length(s) < 60:
            continue
        e = None
        for L in labels:
            d = min(math.dist((L["x"], L["y"]), p) for p in s)
            if d < 18:
                e = L["e"]
                break
        feats.append(dict(kind="contour", geom="LineString", px=s, ele=e))

    # names and spot heights
    for L in names:
        feats.append(
            dict(
                kind="name",
                geom="Point",
                px=[(L["x"] + L["w"] / 2, L["y"] + L["h"] / 2)],
                name=L["t"],
                box=[L["x"], L["y"], L["w"], L["h"]],
            )
        )
    for L in nums:
        v = int(L["t"])
        if 190 <= v <= 4700:
            feats.append(
                dict(
                    kind="spot_height", geom="Point", px=[(L["x"] - 3, L["y"] + L["h"] / 2)], ele=v
                )
            )
    return feats, grid, names, M


# ------------------------------------------------------------------------------------------------ georeferencing
GENERIC = {
    "restaurant",
    "hôtel",
    "hotel",
    "chemin",
    "route",
    "rue",
    "avenue",
    "les",
    "la",
    "le",
    "de",
    "des",
    "du",
    "gare",
    "eglise",
    "église",
    "temple",
    "château",
    "chateau",
    "pont",
    "ruisseau",
}


def clean_name(t):
    t = re.sub(r"^[^A-Za-zÀ-ÿ]+|[^A-Za-zÀ-ÿ]+$", "", t.replace("’", "'").replace("‘", "'"))
    return t


GEOCACHE = {}


def geocode(name, near=None):
    import difflib

    if requests is None:
        return []
    name = clean_name(name)
    if (name, near) in GEOCACHE:
        return GEOCACHE[(name, near)]
    GEOCACHE[(name, near)] = res = _geocode(name, near, difflib)
    return res


def _geocode(name, near, difflib):
    assert requests is not None  # geocode checks
    if len(name) < 4 or name.lower() in GENERIC:
        return []
    q = {"searchText": name, "type": "locations", "sr": "2056", "limit": "6"}
    if near:
        q["bbox"] = ",".join(str(v) for v in near)
    try:
        r = requests.get(
            "https://api3.geo.admin.ch/rest/services/api/SearchServer", params=q, timeout=15
        )
        r.raise_for_status()
        r = r.json()
    except Exception as e:
        print("! gazetteer not reachable:", e)
        return []
    out = []
    for it in r.get("results", []):
        a = it["attrs"]
        lab = re.sub("<[^>]+>", "", a.get("label", ""))
        core = re.sub(
            r"<[^>]+>",
            "",
            next(iter(re.findall(r"<b>(.*?)</b>", a.get("label", ""))), lab),
        )
        if (
            difflib.SequenceMatcher(None, name.lower(), core.lower()).ratio() < 0.72
            and name.lower() not in core.lower()
        ):
            continue
        out.append(dict(E=a["y"], N=a["x"], label=lab, cls=a.get("objectclass", "")))
    return out


def footprints(e0, n0, e1, n1):
    if requests is None:
        return np.zeros((0, 2))
    try:
        r = requests.get(
            "https://api3.geo.admin.ch/rest/services/api/MapServer/identify",
            timeout=40,
            params=dict(
                geometryType="esriGeometryEnvelope",
                geometry=f"{e0:.0f},{n0:.0f},{e1:.0f},{n1:.0f}",
                layers="all:ch.swisstopo.vec25-gebaeude",
                tolerance=0,
                returnGeometry="true",
                geometryFormat="geojson",
                sr=2056,
                limit=5000,
            ),
        )
        r.raise_for_status()
        r = r.json()
    except Exception as e:
        print("! building footprints not reachable:", e)
        return np.zeros((0, 2))
    return np.array(
        [
            [(b["bbox"][0] + b["bbox"][2]) / 2, (b["bbox"][1] + b["bbox"][3]) / 2]
            for b in r.get("results", [])
        ]
    ).reshape(-1, 2)


def centroids(feats):
    return np.array([np.array(f["px"]).mean(0) for f in feats if f["kind"] == "building"]).reshape(
        -1, 2
    )


def icp(cen, ref, s, E0, N0):
    xs, ys = cen[:, 0], cen[:, 1]
    if len(ref) < 5:
        return s, E0, N0, 0, 1e9
    for thr in (60, 40, 25, 15, 10, 10):
        P_ = np.c_[E0 + s * xs, N0 - s * ys]
        d = np.linalg.norm(P_[:, None, :] - ref[None, :, :], axis=2)
        j = d.argmin(1)
        m = d[np.arange(len(P_)), j] < thr
        if m.sum() < 5:
            return s, E0, N0, int(m.sum()), 1e9
        A = np.r_[
            np.c_[xs[m], np.ones(m.sum()), np.zeros(m.sum())],
            np.c_[-ys[m], np.zeros(m.sum()), np.ones(m.sum())],
        ]
        b = np.r_[ref[j[m], 0], ref[j[m], 1]]
        s, E0, N0 = map(float, np.linalg.lstsq(A, b, rcond=None)[0])
    d = np.linalg.norm(np.c_[E0 + s * xs, N0 - s * ys][:, None, :] - ref[None, :, :], axis=2).min(1)
    return s, E0, N0, int((d < 10).sum()), float(np.median(d))


def refine_with_buildings(feats, s, E0, N0, how):
    """Fit scale and position to the official building footprints (swisstopo VECTOR25) round the first guess."""
    cen = centroids(feats)
    if len(cen) < 5 or requests is None:
        return s, E0, N0
    xs, ys = cen[:, 0], cen[:, 1]
    ref = footprints(
        E0 + s * xs.min() - 300,
        N0 - s * ys.max() - 300,
        E0 + s * xs.max() + 300,
        N0 - s * ys.min() + 300,
    )
    s2, E2, N2, n, med = icp(cen, ref, s, E0, N0)
    if n >= max(5, 0.3 * len(cen)) and med < 15:
        how.append(
            f"refined on {n} of {len(cen)} buildings against swisstopo VECTOR25, median error {med:.1f} m"
        )
        return s2, E2, N2
    how.append(f"building check weak ({n} of {len(cen)} matched): position from names only")
    return s, E0, N0


def scan(feats, pts, grid, W, H, how):
    """Too few names agree: try each name with a range of scales, keep the fit that lines up the most buildings."""
    cen = centroids(feats)
    if len(cen) < 6:
        raise SystemExit(
            "Could not georeference: too few names and buildings. Give two --ctrl points or --mpp."
        )
    best = None
    refs = {}
    for p in pts[:8]:
        key = (round(p[2] / 3000), round(p[3] / 3000))
        if key not in refs:
            refs[key] = footprints(p[2] - 4000, p[3] - 4000, p[2] + 4000, p[3] + 4000)
        ref = refs[key]
        for s in np.geomspace(0.2, 8, 70):
            E0, N0 = p[2] - s * p[0], p[3] + s * p[1]
            r = icp(cen, ref, s, E0, N0)
            if r[3] >= 6 and (not best or r[3] > best[3] or (r[3] == best[3] and r[4] < best[4])):
                best = r + (p[4],)
    if not best or best[3] < max(6, 0.35 * len(cen)):
        raise SystemExit(
            "Could not georeference: names and buildings do not agree. Give two --ctrl points or --mpp."
        )
    how.append(
        f"scale and position found by matching {best[3]} of {len(cen)} buildings to swisstopo VECTOR25 (median error {best[4]:.1f} m), starting from {best[5]}"
    )
    return best[0], best[1], best[2]


class NeedScan(Exception):
    def __init__(self, pts, how):
        self.pts, self.how = pts, how


def fit(args, grid, names, W, H):
    """Return (scale m/px, E0, N0): E = E0 + s*px ; N = N0 - s*py  (north-up maps)."""
    s = None
    how = []
    if args.mpp:
        s = args.mpp
        how.append(f"{s} m per pixel given")
    if s is None and args.scale and args.dpi:
        s = args.scale * 0.0254 / args.dpi
        how.append(f"scale 1:{args.scale} at {args.dpi} dpi")
    for k in ("v", "h"):
        g = grid[k]
        if s is None and len(g) >= 2:
            d = np.diff(g)
            sp = float(np.median(d))
            s = 1000 / sp
            how.append(f"1 km grid, {sp:.1f} px per km")
    ctrl = []
    for c in args.ctrl or []:
        px, py, lo, la = map(float, c.split(","))
        E, N = WGS_TO_LV95.transform(lo, la)
        ctrl.append((px, py, E, N, "control point"))
    near = None
    if args.near:
        g = geocode(args.near)
        if g:
            near = (g[0]["E"] - 15000, g[0]["N"] - 15000, g[0]["E"] + 15000, g[0]["N"] + 15000)
            how.append(f"search near {g[0]['label']}")
    cands = []
    if not ctrl:
        for L in names:
            for c in geocode(L["t"], near):
                cands.append(
                    (
                        L["x"] + L["w"] / 2,
                        L["y"] + L["h"] / 2,
                        c["E"],
                        c["N"],
                        f"{L['t']} → {c['label']}",
                    )
                )
    pts = ctrl or cands
    if len(ctrl) >= 2:
        A = np.array([[p[0], 1, 0] for p in ctrl] + [[-p[1], 0, 1] for p in ctrl], float)
        b = np.array([p[2] for p in ctrl] + [p[3] for p in ctrl], float)
        sol = np.linalg.lstsq(A, b, rcond=None)[0]
        return float(sol[0]), float(sol[1]), float(sol[2]), how + ["control points"], ctrl
    if not pts:
        raise SystemExit(
            'Could not georeference: no names found in the gazetteer and no --ctrl points. Try --near "<place>" or give two --ctrl points.'
        )
    best = None
    if s is not None:  # one name fixes the position; vote for the translation most names agree with
        for p in pts:
            E0, N0 = p[2] - s * p[0], p[3] + s * p[1]
            inl = [
                q for q in pts if math.hypot(q[2] - (E0 + s * q[0]), q[3] - (N0 - s * q[1])) < 250
            ]
            names_in = len({q[4].split(" → ")[0] for q in inl})
            if not best or names_in > best[0]:
                best = (names_in, inl)
        assert best is not None  # every point agrees at least with itself
        inl = best[1]
        E0 = float(np.mean([q[2] - s * q[0] for q in inl]))
        N0 = float(np.mean([q[3] + s * q[1] for q in inl]))
    else:  # no grid: pairs of names give scale and position
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                p, q = pts[i], pts[j]
                dp = math.hypot(q[0] - p[0], q[1] - p[1])
                if dp < 80:
                    continue
                ss = math.hypot(q[2] - p[2], q[3] - p[3]) / dp
                if not (0.15 < ss < 12):
                    continue
                E0, N0 = p[2] - ss * p[0], p[3] + ss * p[1]
                inl = [
                    r
                    for r in pts
                    if math.hypot(r[2] - (E0 + ss * r[0]), r[3] - (N0 - ss * r[1])) < 40 * ss + 80
                ]
                n_ = len({r[4].split(" → ")[0] for r in inl})
                if not best or n_ > best[0]:
                    best = (n_, inl, ss)
        ok = best and best[0] >= 3
        if best and best[0] == 2 and (grid["v"] or grid["h"]):
            # two names are enough when the kilometre grid confirms the fit (lines must land near whole kilometres)
            inl = best[1]
            A = np.array([[r[0], 1, 0] for r in inl] + [[-r[1], 0, 1] for r in inl], float)
            b = np.array([r[2] for r in inl] + [r[3] for r in inl], float)
            s_, E_, N_ = np.linalg.lstsq(A, b, rcond=None)[0]
            offs = [abs(((E_ + s_ * x) + 500) % 1000 - 500) for x in grid["v"]] + [
                abs(((N_ - s_ * y) + 500) % 1000 - 500) for y in grid["h"]
            ]
            ok = max(offs) < 160
            how.append(f"two names, grid check {max(offs):.0f} m")
        if not ok:
            raise NeedScan(pts, how)
        assert best is not None
        inl = best[1]
        A = np.array([[r[0], 1, 0] for r in inl] + [[-r[1], 0, 1] for r in inl], float)
        b = np.array([r[2] for r in inl] + [r[3] for r in inl], float)
        s, E0, N0 = map(float, np.linalg.lstsq(A, b, rcond=None)[0])
        how.append("scale from names")
    # snap to the kilometre grid: grid lines fall on whole kilometres
    if grid["v"]:
        e = E0 + s * grid["v"][0]
        d = round(e / 1000) * 1000 - e
        if abs(d) < 400:
            E0 += d
            how.append("snapped to km grid (E)")
    if grid["h"]:
        n_ = N0 - s * grid["h"][0]
        d = round(n_ / 1000) * 1000 - n_
        if abs(d) < 400:
            N0 += d
            how.append("snapped to km grid (N)")
    how.append("names: " + "; ".join(q[4] for q in inl))
    return s, E0, N0, how, inl


# ------------------------------------------------------------------------------------------------ output
def to_geojson(feats, s, E0, N0, meta):
    def ll(p):
        lo, la = LV95_TO_WGS.transform(E0 + s * p[0], N0 - s * p[1])
        return [round(lo, 7), round(la, 7)]

    out = []
    for f in feats:
        c = [ll(p) for p in f["px"]]
        if f["geom"] == "Point":
            geom = dict(type="Point", coordinates=c[0])
        elif f["geom"] == "Polygon":
            geom = dict(type="Polygon", coordinates=[c + [c[0]]])
        else:
            geom = dict(type="LineString", coordinates=c)
        props = {
            k: v for k, v in f.items() if k in ("kind", "name", "ele", "verified") and v is not None
        }
        out.append(dict(type="Feature", geometry=geom, properties=props))
    return dict(type="FeatureCollection", metadata=meta, features=out)


def debug(img, feats, path):
    o = img.copy()
    col = dict(
        building=(0, 0, 255),
        road=(0, 160, 255),
        path=(255, 0, 255),
        river=(255, 80, 0),
        lake=(255, 150, 0),
        marsh=(200, 200, 0),
        forest=(0, 140, 0),
        contour=(30, 90, 160),
        name=(0, 0, 0),
        spot_height=(0, 0, 200),
    )
    for f in feats:
        p = np.array(f["px"], np.int32)
        c = col[f["kind"]]
        if f["geom"] == "Polygon":
            ov = o.copy()
            cv2.fillPoly(ov, [p], c)
            o = cv2.addWeighted(
                ov,
                0.35 if f["kind"] in ("forest", "marsh", "lake") else 0.8,
                o,
                0.65 if f["kind"] in ("forest", "marsh", "lake") else 0.2,
                0,
            )
        elif f["geom"] == "LineString":
            cv2.polylines(o, [p], False, c, 3 if f["kind"] in ("road", "path", "river") else 1)
        else:
            cv2.circle(o, tuple(p[0]), 4, c, -1)
            if f["kind"] == "name":
                cv2.putText(
                    o,
                    f["name"],
                    (int(p[0][0]) + 5, int(p[0][1]) - 5),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 0, 200),
                    1,
                    cv2.LINE_AA,
                )
    cv2.imwrite(path, o)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("image")
    ap.add_argument("--out", default="maps/extracted")
    ap.add_argument("--near")
    ap.add_argument("--ctrl", action="append")
    ap.add_argument("--scale", type=float)
    ap.add_argument("--mpp", type=float, help="metres per pixel, if known")
    ap.add_argument("--dpi", type=float)
    ap.add_argument("--lang", default="fra+deu+eng")
    ap.add_argument("--no-contour-labels", action="store_true")
    ap.add_argument(
        "--no-refine", action="store_true", help="skip the fit to swisstopo building footprints"
    )
    args = ap.parse_args()
    img = cv2.imread(args.image)
    if img is None:
        raise SystemExit(f"cannot read {args.image}")
    H, W = img.shape[:2]
    feats, grid, names, M = extract(img, args)
    try:
        s, E0, N0, how, used = fit(args, grid, names, W, H)
        if not args.no_refine:
            s, E0, N0 = refine_with_buildings(feats, s, E0, N0, how)
    except NeedScan as e:
        try:
            how = e.how
            s, E0, N0 = scan(feats, e.pts, grid, W, H, how)
        except SystemExit as err:
            # last resort: screenshots taken at the same zoom share their metres per pixel; borrow it from pieces already done
            import glob

            prev = sorted(
                {
                    round(json.load(open(g_))["metadata"]["metres_per_pixel"], 3)
                    for g_ in glob.glob(os.path.join(args.out, "*.geojson"))
                    if os.path.basename(g_)
                    != os.path.splitext(os.path.basename(args.image))[0] + ".geojson"
                }
            )
            if not prev:
                raise err
            args.mpp = prev[len(prev) // 2]
            s, E0, N0, how, used = fit(args, grid, names, W, H)
            how.insert(0, f"scale borrowed from earlier pieces ({args.mpp} m/px)")
            if not args.no_refine:
                s, E0, N0 = refine_with_buildings(feats, s, E0, N0, how)
    c0 = LV95_TO_WGS.transform(E0, N0)
    c1 = LV95_TO_WGS.transform(E0 + s * W, N0 - s * H)
    meta = dict(
        source=os.path.basename(args.image),
        metres_per_pixel=round(s, 4),
        approx_scale=f"1:{round(s / (0.0254 / 96)):,}" + " at 96 dpi",
        lv95=dict(E0=round(E0, 1), N0=round(N0, 1)),
        bbox_wgs84=[round(c0[0], 6), round(c1[1], 6), round(c1[0], 6), round(c0[1], 6)],
        method=how,
        size_px=[W, H],
        counts={k: sum(f["kind"] == k for f in feats) for k in sorted({f["kind"] for f in feats})},
    )
    for f in feats:
        if f["kind"] == "name":
            hits = [v for (n_, _), v in GEOCACHE.items() if n_ == clean_name(f["name"]) and v]
            if hits:
                lab = hits[0][0]["label"]
                m_ = re.search(r"swisstopo\s+(.*?)\s+\(", lab) or re.search(
                    r"^(?:\w+\s+)?(.*?)\s+\(", lab
                )
                f["verified"] = True
                f["name"] = (m_.group(1) if m_ else clean_name(f["name"])).strip()
    os.makedirs(args.out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(args.image))[0]
    gj = to_geojson(feats, s, E0, N0, meta)
    json.dump(gj, open(os.path.join(args.out, stem + ".geojson"), "w"), ensure_ascii=False)
    debug(img, feats, os.path.join(args.out, stem + "_debug.png"))
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
