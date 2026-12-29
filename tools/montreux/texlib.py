# Drawing helpers shared by tex.py and tex_dorigny.py. Each script sets its own random sequence: texlib.R = random.Random(n).
import os
import random

from PIL import Image, ImageDraw, ImageFilter

R = random.Random(7)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tex") + "/"
os.makedirs(OUT, exist_ok=True)


def noise_fill(im, base, amp, grain=1):
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            n = (R.random() - 0.5) * amp
            px[x, y] = tuple(max(0, min(255, int(c + n))) for c in base)


def speckle(d, w, h, cols, n, s=(1, 4)):
    for _ in range(n):
        x = R.randrange(w)
        y = R.randrange(h)
        r = R.uniform(*s)
        d.ellipse([x - r, y - r, x + r, y + r], fill=R.choice(cols))


def plaster(w, h, base, amp=10, stain=True):
    im = Image.new("RGB", (w, h), base)
    noise_fill(im, base, amp)
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    if stain:
        ov = Image.new("L", (w, h), 0)
        dd = ImageDraw.Draw(ov)
        for _ in range(14):
            x = R.randrange(w)
            dd.rectangle([x, 0, x + R.randrange(6, 30), h], fill=R.randrange(6, 22))
        ov = ov.filter(ImageFilter.GaussianBlur(10))
        dark = Image.new("RGB", (w, h), (60, 55, 48))
        im = Image.composite(dark, im, ov)
    return im


def window(
    d, x0, y0, x1, y1, frame=(242, 240, 232), glass=((40, 52, 62), (78, 96, 110)), mull=True, sash=6
):
    d.rectangle([x0, y0, x1, y1], fill=frame)
    gx0, gy0, gx1, gy1 = x0 + sash, y0 + sash, x1 - sash, y1 - sash
    for yy in range(gy0, gy1):
        t = (yy - gy0) / max(1, gy1 - gy0)
        c = tuple(int(glass[0][i] * (1 - t) + glass[1][i] * t) for i in range(3))
        d.line([gx0, yy, gx1, yy], fill=c)
    # sky reflection streak
    d.polygon(
        [(gx0, gy0), (gx0 + (gx1 - gx0) * 0.45, gy0), (gx0, gy0 + (gy1 - gy0) * 0.4)],
        fill=(120, 140, 155),
    )
    if mull:
        mx = (gx0 + gx1) // 2
        d.rectangle([mx - 3, gy0, mx + 3, gy1], fill=frame)
        for k in (1, 2):
            my = gy0 + (gy1 - gy0) * k // 3
            d.rectangle([gx0, my - 2, gx1, my + 2], fill=frame)


def shutters(d, x0, y0, x1, y1, col, w):
    for sx in (x0 - w - 4, x1 + 4):
        d.rectangle([sx, y0, sx + w, y1], fill=col)
        dk = tuple(int(c * 0.72) for c in col)
        for yy in range(y0 + 6, y1 - 4, 9):
            d.line([sx + 3, yy, sx + w - 3, yy + 3], fill=dk, width=2)


def railing(d, x0, y, x1, h, col=(28, 30, 32)):
    d.rectangle([x0, y, x1, y + 5], fill=col)
    d.rectangle([x0, y + h - 4, x1, y + h], fill=col)
    for xx in range(x0, x1, 10):
        d.line([xx, y, xx, y + h], fill=col, width=2)
    for xx in range(x0 + 5, x1, 20):
        d.ellipse([xx - 5, y + h // 2 - 7, xx + 5, y + h // 2 + 7], outline=col, width=2)


# ---- facade tiles: one bay x one storey (512 x 512)
def facade(
    name, base, trim, shut=None, balcony=False, french=True, keystone=True, quoin=False, arch=False
):
    W = H = 512
    im = plaster(W, H, base)
    d = ImageDraw.Draw(im)
    # string course at the floor line
    d.rectangle([0, 0, W, 14], fill=trim)
    d.rectangle([0, 14, W, 18], fill=tuple(int(c * 0.8) for c in trim))
    wx0, wx1 = W // 2 - 78, W // 2 + 78
    wy0, wy1 = (110, 470) if french else (150, 400)
    # stone surround
    d.rectangle([wx0 - 22, wy0 - 26, wx1 + 22, wy1 + 8], fill=trim)
    if arch:
        d.pieslice([wx0 - 22, wy0 - 110, wx1 + 22, wy0 + 60], 180, 360, fill=trim)
    if keystone:
        d.polygon(
            [
                (W // 2 - 16, wy0 - 44),
                (W // 2 + 16, wy0 - 44),
                (W // 2 + 10, wy0 - 10),
                (W // 2 - 10, wy0 - 10),
            ],
            fill=tuple(min(255, c + 8) for c in trim),
        )
    d.rectangle([wx0 - 34, wy0 - 40, wx1 + 34, wy0 - 26], fill=trim)  # pediment ledge
    if shut:
        shutters(d, wx0 - 6, wy0, wx1 + 6, wy1, shut, 70)
    window(d, wx0, wy0, wx1, wy1)
    if balcony:
        d.rectangle(
            [wx0 - 48, wy1 - 4, wx1 + 48, wy1 + 14], fill=tuple(int(c * 0.85) for c in trim)
        )
        railing(d, wx0 - 44, wy1 - 96, wx1 + 44, 92)
    else:
        d.rectangle([wx0 - 30, wy1 + 4, wx1 + 30, wy1 + 18], fill=trim)
    if quoin:
        for k, yy in enumerate(range(20, H, 46)):
            d.rectangle([0, yy, 40 if k % 2 else 60, yy + 40], fill=trim)
            d.rectangle([W - (40 if k % 2 else 60), yy, W, yy + 40], fill=trim)
    im = im.filter(ImageFilter.GaussianBlur(0.4))
    im.save(OUT + name + ".png")
