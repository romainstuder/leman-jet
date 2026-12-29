"""Chalet walls: weathered horizontal boards, neutral so each house can be tinted (site.json "walls": "wood"). 6 m x 6 m, tiles.
uv run --with opencv-python-headless python tools/castle/planks_tex.py tools/castle/planks.png
"""

import sys

import cv2
import numpy as np

S = 1024
N = 32
h = S // N
rng = np.random.default_rng(5)


def hblur(a, sx, sy):
    p = 128
    return cv2.GaussianBlur(np.pad(a, p, mode="wrap"), (0, 0), sigmaX=sx, sigmaY=sy)[p:-p, p:-p]


grain = hblur(rng.normal(0, 1, (S, S)).astype(np.float32), 40, 0.8)
grain /= grain.std()
fine = hblur(rng.normal(0, 1, (S, S)).astype(np.float32), 12, 0.6)
fine /= fine.std()
v = np.full((S, S), 178, np.float32) + grain * 13 + fine * 7
for k in range(N):  # each board its own shade, a dark joint, butt ends
    y = k * h
    x0 = int(rng.integers(0, S))
    for a, b in ((0, x0), (x0, S)):
        v[y : y + h, a:b] += rng.normal(0, 13)
    v[y : y + 3] *= 0.42
    v[y + 3 : y + 6] *= 0.8
    v[y + h - 2 : y + h] *= 1.1
    v[y : y + h, max(0, x0 - 1) : x0 + 2] *= 0.5
    for _ in range(int(rng.integers(1, 5))):  # knots
        cv2.ellipse(
            v,
            (int(rng.integers(10, S - 10)), y + int(rng.integers(9, h - 7))),
            (int(rng.integers(4, 8)), int(rng.integers(2, 5))),
            0,
            0,
            360,
            float(rng.integers(70, 115)),
            -1,
            cv2.LINE_AA,
        )
v = cv2.GaussianBlur(v, (0, 0), 0.7)
img = np.dstack([v * 1.03, v * 0.985, v * 0.93]).clip(0, 255).astype(np.uint8)
cv2.imwrite(sys.argv[1], cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
