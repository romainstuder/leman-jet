"""Chillon's walls: coursed limestone rubble, light grey-beige with ochre stones, lighter mortar, weathering.
The texture covers 6 m x 6 m and tiles.
    uv run --with opencv-python-headless python tools/chillon/stone_tex.py tools/chillon/chillon_stone.png
"""

import sys

import cv2
import numpy as np

S = 1024
ppm = S / 6.0
rng = np.random.default_rng(7)
img = np.zeros((S, S, 3), np.float32)
mortar = np.array([190, 186, 176], np.float32)
img[:] = mortar
pal = np.array(
    [
        [176, 168, 152],
        [160, 154, 142],
        [186, 176, 156],
        [150, 142, 128],
        [170, 158, 132],
        [196, 188, 172],
        [140, 136, 128],
        [182, 164, 130],
    ],
    np.float32,
)
y = 0
while y < S:
    h = int(rng.uniform(0.18, 0.38) * ppm)
    x = -int(rng.uniform(0, 0.6) * ppm)
    while x < S:
        w = int(rng.uniform(0.25, 0.9) * ppm)
        col = pal[rng.integers(len(pal))] * rng.uniform(0.92, 1.06)
        pts = np.array(
            [
                [x + rng.integers(2, 6), y + rng.integers(2, 5)],
                [x + w - rng.integers(2, 6), y + rng.integers(2, 5)],
                [x + w - rng.integers(2, 6), y + h - rng.integers(2, 5)],
                [x + rng.integers(2, 6), y + h - rng.integers(2, 5)],
            ],
            np.int32,
        )
        for dx in (-S, 0, S):  # wrap so it tiles
            cv2.fillConvexPoly(img, pts + [dx, 0], col.tolist(), cv2.LINE_AA)
        x += w
    y += h
img = img[:S, :S]
mean = img.reshape(-1, 3).mean(0)
img = mean + (img - mean) * 0.38  # seen from afar the wall reads as one even stone


# grain and stone surface variation
def wblur(a, s):
    p = 16
    return cv2.GaussianBlur(np.pad(a, p, mode="wrap"), (0, 0), s)[p:-p, p:-p]  # blur that wraps


n1 = wblur(rng.normal(0, 1, (S, S)).astype(np.float32), 1.2) * 10
yy, xx = np.mgrid[0:S, 0:S] / S * 2 * np.pi
n2 = np.zeros((S, S), np.float32)  # weathering patches that wrap
for fx, fy in ((1, 2), (2, 1), (3, 2), (2, 3), (1, 1)):
    n2 += np.sin(fx * xx + fy * yy + rng.uniform(0, 6.3)).astype(np.float32) * 2.4
img += (n1 + n2)[..., None]
# a little shade on the lower edge of each stone (relief)
g = cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
edge = cv2.Sobel(wblur(g, 1.5), cv2.CV_32F, 0, 1, ksize=3)
img -= np.clip(edge, 0, None)[..., None] * 0.12
img = np.clip(img, 0, 255).astype(np.uint8)
cv2.imwrite(sys.argv[1], cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
