"""Castle walls in lime render (plaster): warm off-white, uneven, with faint stains and the odd patch of bare stone.
For castles that are rendered, not bare stone (Gruyères, Blonay): site.json "walls": "plaster". 6 m x 6 m, tiles.
    uv run --with opencv-python-headless python tools/castle/plaster_tex.py tools/castle/plaster.png
"""

import sys

import cv2
import numpy as np

S = 1024
rng = np.random.default_rng(11)


def wblur(a, s):
    p = 64
    return cv2.GaussianBlur(np.pad(a, p, mode="wrap"), (0, 0), s)[p:-p, p:-p]  # blur that wraps


img = np.zeros((S, S, 3), np.float32)
img[:] = (226, 219, 200)  # RGB
yy, xx = np.mgrid[0:S, 0:S] / S * 2 * np.pi
low = np.zeros((S, S), np.float32)
for fx, fy in ((1, 0), (0, 1), (1, 1), (2, 1), (1, 2), (3, 1), (2, 3)):
    low += np.sin(fx * xx + fy * yy + rng.uniform(0, 6.3)).astype(np.float32)
img += (low * 3.2)[..., None]
grain = (
    wblur(rng.normal(0, 1, (S, S)).astype(np.float32), 1.0) * 6
    + wblur(rng.normal(0, 1, (S, S)).astype(np.float32), 6) * 14
)
img += grain[..., None]
streak = wblur(rng.normal(0, 1, (S // 8, S)).astype(np.float32), 2.0)
streak = cv2.resize(streak, (S, S), interpolation=cv2.INTER_CUBIC)
img -= (np.clip(streak, 0, None) * 18)[..., None] * np.array(
    [1, 1.05, 1.2], np.float32
)  # faint grey-brown run-off
img = np.clip(img, 0, 255).astype(np.uint8)
cv2.imwrite(sys.argv[1], cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
