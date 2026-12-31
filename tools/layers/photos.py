#!/usr/bin/env python3
"""
photos.py: one small overview (2 m per pixel) of every area's aerial photos, for layers.html.

  uv run python tools/layers/photos.py            # the areas whose photos are newer than their overview
  uv run python tools/layers/photos.py --force    # all of them

Reads data/ortho.json and data/ortho_<area>/ (KTX2 or JPEG), writes data/layers/<area>.ktx2 with tools/ktx2.py.
Photos: SWISSIMAGE (c) swisstopo.
"""

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import ktx2  # noqa: E402

RES = 2.0  # metres per pixel


def mosaic(a):
    """All tiles of an area in one picture; black where there is none."""
    ii, jj = [t[0] for t in a["tiles"]], [t[1] for t in a["tiles"]]
    n = round(a["size"] / RES / 4) * 4  # block compression works in squares of 4 pixels
    im = Image.new("RGB", ((max(ii) - min(ii) + 1) * n, (max(jj) - min(jj) + 1) * n))
    for i, j in a["tiles"]:
        t = ktx2.read_tile(ROOT / a["dir"], i, j)
        if t is None:
            print(f"  {a['dir']}/{i}_{j} is missing")
            continue
        im.paste(t.resize((n, n), Image.Resampling.BOX), ((i - min(ii)) * n, (j - min(jj)) * n))
    return im


def main():
    out = ROOT / "data" / "layers"
    out.mkdir(parents=True, exist_ok=True)
    for k, a in json.loads((ROOT / "data" / "ortho.json").read_text()).items():
        dst = out / f"{k}.ktx2"
        if "--force" not in sys.argv and dst.exists():
            if max(f.stat().st_mtime for f in (ROOT / a["dir"]).iterdir()) < dst.stat().st_mtime:
                continue
        im = mosaic(a)
        dst.write_bytes(ktx2.encode(im))
        print(f"{k}: {im.width} x {im.height} px, {dst.stat().st_size / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main()
