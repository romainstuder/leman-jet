# Procedural facade, roof and material textures for Montreux (no photos copied: drawn from scratch).
import random

import texlib
from PIL import Image, ImageDraw, ImageFilter
from texlib import OUT, facade, noise_fill, plaster, railing, speckle, window

R = texlib.R = random.Random(7)

facade("fac_palace", (226, 201, 143), (236, 228, 210), balcony=True)
facade("fac_majestic", (236, 229, 214), (246, 242, 232), balcony=True)
facade("fac_eden", (232, 214, 160), (244, 236, 218), balcony=False, arch=True)
facade("fac_riviera", (232, 196, 176), (242, 232, 220), shut=(64, 98, 72))
facade("fac_riviera2", (222, 210, 186), (240, 234, 222), shut=(120, 62, 44), balcony=True)
facade("fac_villa", (214, 212, 204), (236, 234, 228), shut=(70, 104, 84), french=False, quoin=True)
facade(
    "fac_vigneron",
    (196, 182, 158),
    (214, 204, 186),
    shut=(110, 72, 40),
    french=False,
    keystone=False,
)


# modern block: ribbon windows and balcony slab
def modern(name, base, glass_band=True):
    W = H = 512
    im = plaster(W, H, base, 6, False)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 330, W, 370], fill=tuple(int(c * 0.92) for c in base))
    window(d, 20, 90, W - 20, 320, frame=(70, 72, 76), mull=False, sash=4)
    for x in range(20, W - 20, 123):
        d.rectangle([x - 3, 90, x + 3, 320], fill=(70, 72, 76))
    railing(d, 0, 250, W, 80, col=(200, 204, 208))
    im.save(OUT + name + ".png")


modern("fac_modern", (232, 232, 228))
modern("fac_modern2", (214, 206, 194))
# casino: dark glazing with white concrete bands
im = Image.new("RGB", (512, 512), (222, 222, 218))
d = ImageDraw.Draw(im)
noise_fill(im, (222, 222, 218), 8)
d = ImageDraw.Draw(im)
window(
    d, 0, 120, 512, 470, frame=(40, 42, 44), glass=((25, 32, 40), (60, 72, 84)), mull=False, sash=0
)
for x in range(0, 512, 128):
    d.rectangle([x, 120, x + 5, 470], fill=(40, 42, 44))
im.save(OUT + "fac_casino.png")


# shopfront ground floor
def shop(name, base):
    W = H = 512
    im = plaster(W, H, base, 8, False)
    d = ImageDraw.Draw(im)
    window(d, 40, 120, W - 40, 500, frame=(52, 54, 58), mull=False, sash=10)
    d.rectangle([20, 70, W - 20, 112], fill=(150, 30, 34) if R.random() < 0.5 else (36, 60, 92))
    im.save(OUT + name + ".png")


shop("fac_shop", (230, 222, 206))


# ---- roofs
def tiles(name, cols, rows=8, slate=False):
    W = H = 512
    im = Image.new("RGB", (W, H), (40, 40, 40))
    d = ImageDraw.Draw(im)
    rh = H // rows
    for r in range(rows):
        off = (r % 2) * (32 if slate else 24)
        tw = 64 if slate else 48
        for k in range(-1, W // tw + 1):
            c = R.choice(cols)
            x = k * tw + off
            y = r * rh
            if slate:
                d.rectangle([x + 1, y + 1, x + tw - 2, y + rh + 6], fill=c)
            else:
                d.rounded_rectangle([x + 1, y, x + tw - 2, y + rh + 8], radius=10, fill=c)
                d.line(
                    [x + tw // 2, y + 4, x + tw // 2, y + rh],
                    fill=tuple(int(v * 0.85) for v in c),
                    width=3,
                )
            d.line([x, y + rh + 6, x + tw, y + rh + 6], fill=(30, 30, 30), width=3)
    im = im.filter(ImageFilter.GaussianBlur(0.5))
    im.save(OUT + name + ".png")


tiles("roof_slate", [(70, 76, 84), (82, 88, 96), (62, 68, 76), (90, 94, 100)], rows=10, slate=True)
tiles(
    "roof_tile", [(150, 74, 48), (164, 86, 56), (136, 66, 44), (176, 98, 64), (122, 60, 42)], rows=8
)
tiles("roof_tile_old", [(128, 82, 60), (112, 74, 56), (140, 94, 70), (104, 70, 52)], rows=8)


# stone (church, quay walls, old town), copper, cast iron paint, bronze, pavement
def stone(name, base, var, bw=(40, 90), bh=(26, 44)):
    W = H = 512
    im = Image.new("RGB", (W, H), tuple(int(c * 0.7) for c in base))
    d = ImageDraw.Draw(im)
    y = 0
    while y < H:
        h = R.randint(*bh)
        x = -R.randint(0, 40)
        while x < W:
            w = R.randint(*bw)
            dv = R.randint(-var, var)
            c = tuple(max(0, min(255, b + dv + R.randint(-3, 3))) for b in base)
            d.rectangle([x + 2, y + 2, x + w - 2, y + h - 2], fill=c)
            x += w
        y += h
    im = im.filter(ImageFilter.GaussianBlur(0.7))
    im.save(OUT + name + ".png")


stone("stone_church", (176, 168, 150), 18)
stone("stone_quay", (150, 146, 138), 14, (60, 120), (30, 50))
stone("pave", (148, 146, 140), 12, (30, 50), (30, 50))
im = Image.new("RGB", (256, 256), (70, 128, 112))
noise_fill(im, (70, 128, 112), 24)
im.save(OUT + "copper.png")
im = Image.new("RGB", (256, 256), (46, 66, 60))
noise_fill(im, (46, 66, 60), 10)
im.save(OUT + "iron.png")
im = Image.new("RGB", (256, 256), (96, 72, 44))
noise_fill(im, (96, 72, 44), 26)
im = im.filter(ImageFilter.GaussianBlur(1.2))
im.save(OUT + "bronze.png")
print("textures ok")

# flower bed: dense blooms over leaves
im = Image.new("RGB", (512, 512), (34, 70, 22))
noise_fill(im, (34, 70, 22), 30)
d = ImageDraw.Draw(im)
speckle(d, 512, 512, [(48, 96, 30), (26, 58, 18)], 3000, (2, 5))
speckle(
    d,
    512,
    512,
    [(196, 22, 34), (214, 40, 52), (236, 186, 30), (240, 236, 226), (170, 60, 140), (226, 110, 40)],
    2600,
    (2, 4),
)
im.save(OUT + "flowers.png")


# ---- Blonay: castle plaster with small stone-framed windows, bare keep masonry with slits, barn planks
def castle(name, base, trim, win=True, slit=False, stonewall=False):
    W = H = 512
    if stonewall:
        im = Image.new("RGB", (W, H), tuple(int(c * 0.7) for c in base))
        d = ImageDraw.Draw(im)
        y = 0
        while y < H:
            h = R.randint(22, 40)
            x = -R.randint(0, 30)
            while x < W:
                w = R.randint(30, 80)
                dv = R.randint(-20, 20)
                c = tuple(max(0, min(255, b + dv + R.randint(-3, 3))) for b in base)
                d.rectangle([x + 2, y + 2, x + w - 2, y + h - 2], fill=c)
                x += w
            y += h
    else:
        im = plaster(W, H, base, 14)
        d = ImageDraw.Draw(im)
    if win:
        x0, x1, y0, y1 = W // 2 - 50, W // 2 + 50, 170, 390
        d.rectangle([x0 - 16, y0 - 16, x1 + 16, y1 + 16], fill=trim)
        window(d, x0, y0, x1, y1, frame=(214, 206, 190), mull=True, sash=5)
        d.rectangle([x0 - 16, (y0 + y1) // 2 - 6, x1 + 16, (y0 + y1) // 2 + 6], fill=trim)
        d.rectangle([W // 2 - 6, y0 - 16, W // 2 + 6, y1 + 16], fill=trim)
    if slit:
        for sx in (W // 2,):
            d.rectangle([sx - 10, 150, sx + 10, 380], fill=trim)
            d.rectangle([sx - 4, 160, sx + 4, 370], fill=(20, 18, 16))
    im.filter(ImageFilter.GaussianBlur(0.5)).save(OUT + name + ".png")


castle("fac_castle", (196, 186, 166), (160, 150, 132))
castle("fac_keep", (160, 150, 132), (130, 122, 108), win=False, slit=True, stonewall=True)
castle("fac_keep_w", (160, 150, 132), (130, 122, 108), win=True, stonewall=True)
im = Image.new("RGB", (512, 512), (104, 70, 40))
d = ImageDraw.Draw(im)
for x in range(0, 512, 32):
    c = tuple(max(0, v + R.randint(-14, 14)) for v in (104, 70, 40))
    d.rectangle([x, 0, x + 30, 512], fill=c)
    d.line([x + 31, 0, x + 31, 512], fill=(50, 32, 18), width=2)
noise_fill  # keep
im.filter(ImageFilter.GaussianBlur(0.6)).save(OUT + "planks.png")
print("blonay textures ok")


# ---- Chillon: lime-rendered stone with patches of bare masonry, one small window per tile
def chillon_wall(name, win):
    W = H = 512
    im = plaster(W, H, (186, 180, 166), 18)
    d = ImageDraw.Draw(im)
    for _ in range(9):
        x = R.randrange(W)
        y = R.randrange(H)
        w = R.randint(40, 140)
        h = R.randint(20, 70)
        for yy in range(y, y + h, 14):
            for xx in range(x + R.randint(0, 10), x + w, 24):
                d.rectangle(
                    [xx, yy, xx + 20, yy + 11], fill=tuple(R.randint(140, 175) for _ in range(3))
                )
    if win:
        x0 = R.randint(140, 300)
        y0 = 200
        d.rectangle([x0 - 8, y0 - 8, x0 + 58, y0 + 98], fill=(170, 162, 146))
        window(d, x0, y0, x0 + 50, y0 + 90, frame=(60, 50, 40), mull=True, sash=3)
    im.filter(ImageFilter.GaussianBlur(0.8)).save(OUT + name + ".png")


chillon_wall("fac_chillon", True)
chillon_wall("chillon_plain", False)
print("chillon textures ok")

im = Image.new("RGB", (256, 256), (92, 78, 60))
d = ImageDraw.Draw(im)
for y in range(0, 256, 10):
    for x in range(-10, 256, 18):
        xx = x + (y // 10 % 2) * 9
        c = tuple(max(0, v + R.randint(-18, 18)) for v in (92, 78, 60))
        d.polygon([(xx, y), (xx + 16, y), (xx + 8, y + 12)], fill=c)
im.filter(ImageFilter.GaussianBlur(0.7)).save(OUT + "bark_palm.png")
print("palm bark ok")
# ---- Geneva: flower-clock dial, striped awning, pale limestone
import math as _m

W = H = 1024
im = Image.new("RGB", (W, H), (40, 92, 30))
d = ImageDraw.Draw(im)
c = W / 2
speckle(d, W, H, [(52, 110, 36), (30, 76, 22)], 9000, (2, 5))
for r, col in (
    (500, (214, 40, 52)),
    (470, (46, 104, 34)),
    (300, (240, 236, 226)),
    (250, (236, 186, 30)),
    (120, (170, 60, 140)),
    (70, (46, 104, 34)),
):
    d.ellipse([c - r, c - r, c + r, c + r], fill=col)
    if col != (46, 104, 34):
        for _ in range(int(r * 6)):
            a = R.random() * 6.283
            rr = r * _m.sqrt(R.random())
            x = c + rr * _m.cos(a)
            y = c + rr * _m.sin(a)
            s = R.uniform(2, 4)
            d.ellipse(
                [x - s, y - s, x + s, y + s],
                fill=tuple(max(0, min(255, v + R.randint(-30, 30))) for v in col),
            )
for k in range(12):
    a = k / 12 * 6.283 - 1.5708
    x = c + 390 * _m.cos(a)
    y = c + 390 * _m.sin(a)
    s = 34 if k % 3 == 0 else 22
    d.ellipse([x - s, y - s, x + s, y + s], fill=(250, 250, 245) if k % 3 else (30, 30, 120))
im.filter(ImageFilter.GaussianBlur(0.6)).save(OUT + "clock_dial.png")
im = Image.new("RGB", (256, 256), (250, 250, 250))
d = ImageDraw.Draw(im)
for x in range(0, 256, 64):
    d.rectangle([x, 0, x + 31, 256], fill=(30, 70, 150))
im.save(OUT + "awning_bw.png")
stone("stone_geneva", (196, 190, 176), 10, (50, 110), (30, 46))
print("geneva textures ok")
