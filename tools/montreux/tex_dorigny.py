# Procedural textures for the Dorigny campus (EPFL + UNIL). Drawn from scratch; photos were only looked at for colours and rhythm.
#   python3 tex_dorigny.py      (reuses the helpers of tex.py without regenerating its textures)
from PIL import Image, ImageDraw, ImageFilter
import random, math
import os as _os; HERE = _os.path.dirname(_os.path.abspath(__file__))
src = open(_os.path.join(HERE, 'tex.py')).read()
exec(src.split("facade('fac_palace'")[0])            # noise_fill, speckle, plaster, window, shutters, railing, facade
R = random.Random(23)
OUT = _os.path.join(HERE, 'tex') + '/'
W = H = 512

# ---- relief and shine: every texture gets a normal map (<name>_n.png) and a glTF roughness/metal map (<name>_r.png, G = roughness,
# B = metal). Glass is set back 15 cm behind its frame, frames stand 6 cm proud of the wall, and the wall keeps the grain of its colour.
import numpy as np
GLASS = []
KIND = {}                                  # per texture: (wall roughness, wall metal)
def finish(im, name, wall=(.88, 0.), depth=.15, tile_m=4., glass_rough=.06):
    a = np.asarray(im.convert('RGB')).astype(np.float32) / 255; h, w = a.shape[:2]
    lum = a.mean(2); r, g, b = a[..., 0], a[..., 1], a[..., 2]
    glass = np.zeros((h, w), bool)
    for x0, y0, x1, y1 in GLASS: glass[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = True
    glass |= (b > r + .05) & (lum < .5)                                      # bluish dark panes drawn by window()
    frame = np.zeros((h, w), bool)
    if glass.any():
        from PIL import ImageFilter as F_
        gm = Image.fromarray((glass * 255).astype(np.uint8)); grown = np.asarray(gm.filter(F_.MaxFilter(13))) > 0
        frame = grown & ~glass
    H = np.where(glass, 0., np.where(frame, .55, .4 + lum * .12))           # metres / depth
    Hm = Image.fromarray((H * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)); H = np.asarray(Hm).astype(np.float32) / 255
    k = depth / (tile_m / w)                                                 # height units per pixel step
    gy, gx = np.gradient(H)
    n = np.dstack([-gx * k, gy * k, np.ones_like(H)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    Image.fromarray(((n * .5 + .5) * 255).astype(np.uint8)).save(OUT + name + '_n.png')
    rough = np.where(glass, glass_rough, np.where(frame, .45, wall[0])); metal = np.where(glass, 0., np.where(frame, .6, wall[1]))
    Image.fromarray(np.dstack([np.zeros_like(rough), rough, metal]).__mul__(255).astype(np.uint8)).save(OUT + name + '_r.png')
    im.save(OUT + name + '.png'); GLASS.clear()

def glass_grad(d, x0, y0, x1, y1, top=(46, 60, 72), bot=(92, 112, 126)):
    GLASS.append((x0, y0, x1, y1))
    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - y0); d.line([x0, y, x1, y], fill=tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3)))
    d.polygon([(x0, y0), (x0 + (x1 - x0) * .4, y0), (x0, y0 + (y1 - y0) * .35)], fill=(128, 146, 160))

def concrete(base=(176, 174, 168), amp=12):
    im = Image.new('RGB', (W, H), base); noise_fill(im, base, amp); im = im.filter(ImageFilter.GaussianBlur(.8))
    d = ImageDraw.Draw(im)
    for _ in range(6):                                    # formwork joints and a few stains
        y = R.randrange(H); d.line([0, y, W, y], fill=tuple(int(c * .9) for c in base), width=1)
    return im

# EPFL 1970s–80s blocks: brown-grey metal panels under a continuous band of windows, slim mullions
def epfl(name, panel=(118, 104, 92), frame=(60, 58, 56)):
    im = Image.new('RGB', (W, H), panel); noise_fill(im, panel, 8); d = ImageDraw.Draw(im)
    for x in range(0, W, 64): d.line([x, 300, x, H], fill=tuple(int(c * .82) for c in panel), width=2)   # panel joints
    d.rectangle([0, 60, W, 290], fill=frame); glass_grad(d, 0, 66, W, 284)
    for x in range(0, W + 1, 128): d.rectangle([x - 5, 60, x + 5, 290], fill=frame)
    d.rectangle([0, 290, W, 300], fill=(200, 196, 188))                                                   # sill
    d.rectangle([0, 0, W, 60], fill=tuple(int(c * .9) for c in panel))
    finish(im.filter(ImageFilter.GaussianBlur(.5)), name)
epfl('dor_epfl')
epfl('dor_epfl2', panel=(150, 152, 150), frame=(70, 74, 78))

# UNIL (Guido Cocchi's family of buildings): exposed concrete bands, bronze-tinted ribbon windows
def unil(name, base=(178, 174, 164), glass=((58, 52, 40), (104, 92, 70)), deep=True):
    im = concrete(base); d = ImageDraw.Draw(im)
    if deep: d.rectangle([0, 92, W, 336], fill=tuple(int(c * .55) for c in base))                          # reveal shadow
    d.rectangle([0, 100, W, 330], fill=(54, 46, 36)); glass_grad(d, 0, 106, W, 324, *glass)
    for x in range(0, W + 1, 102): d.rectangle([x - 4, 100, x + 4, 330], fill=(54, 46, 36))
    finish(im.filter(ImageFilter.GaussianBlur(.5)), name)
unil('dor_unil'); unil('dor_unil2', base=(196, 188, 172)); unil('dor_unil3', base=(160, 158, 154), glass=((40, 48, 56), (86, 100, 112)))

# Amphimax: pale concrete fins and tall dark glazing
im = concrete((196, 194, 188)); d = ImageDraw.Draw(im)
d.rectangle([40, 40, W - 40, H - 20], fill=(30, 34, 38)); glass_grad(d, 46, 46, W - 46, H - 26, (30, 38, 46), (70, 84, 96))
d.rectangle([W // 2 - 6, 40, W // 2 + 6, H - 20], fill=(196, 194, 188))
finish(im, 'dor_amphimax')

# Géopolis: white vertical aluminium fins in front of glass
im = Image.new('RGB', (W, H), (36, 44, 52)); d = ImageDraw.Draw(im); glass_grad(d, 0, 0, W, H, (40, 50, 60), (84, 100, 112))
for x in range(0, W, 42): d.rectangle([x, 0, x + 14, H], fill=(232, 232, 228)); d.line([x + 14, 0, x + 14, H], fill=(150, 150, 148), width=3)
d.rectangle([0, 0, W, 24], fill=(220, 220, 216))
finish(im, 'dor_geopolis')

# SwissTech Convention Center: dark metal curtain wall; the west face carries the dye-solar cells in reds, oranges and greens
im = Image.new('RGB', (W, H), (52, 56, 60)); d = ImageDraw.Draw(im); glass_grad(d, 0, 0, W, H, (34, 40, 46), (74, 86, 96))
for x in range(0, W + 1, 128): d.rectangle([x - 6, 0, x + 6, H], fill=(60, 62, 66))
for y in (0, 256): d.rectangle([0, y, W, y + 10], fill=(60, 62, 66))
finish(im, 'dor_stcc', wall=(.45, .5))
im = Image.new('RGB', (W, H), (60, 40, 30)); d = ImageDraw.Draw(im)
COLS = [(196, 66, 34), (222, 120, 40), (164, 40, 36), (120, 150, 60), (236, 160, 60)]
for y in range(0, H, 36):
    for x in range(0, W, 26): d.rectangle([x + 2, y + 2, x + 24, y + 34], fill=R.choice(COLS))
for x in range(0, W + 1, 128): d.rectangle([x - 4, 0, x + 4, H], fill=(70, 72, 76))
finish(im.filter(ImageFilter.GaussianBlur(.6)), 'dor_gratzel')

# Rolex Learning Center: floor-to-ceiling glass, thin white mullions
im = Image.new('RGB', (W, H), (40, 50, 58)); d = ImageDraw.Draw(im); glass_grad(d, 0, 0, W, H, (54, 70, 82), (120, 140, 150))
for x in range(0, W + 1, 256): d.rectangle([x - 5, 0, x + 5, H], fill=(236, 236, 232))
finish(im, 'dor_rlc_glass')
im = Image.new('RGB', (256, 256), (236, 236, 232)); noise_fill(im, (236, 236, 232), 6); finish(im, 'dor_white')

# ArtLab: slate roof, glazed walls with timber mullions, timber soffit
im = Image.new('RGB', (W, H), (40, 50, 58)); d = ImageDraw.Draw(im); glass_grad(d, 0, 0, W, H, (50, 62, 70), (110, 126, 132))
for x in range(0, W + 1, 64): d.rectangle([x - 6, 0, x + 6, H], fill=(150, 112, 72))
finish(im, 'dor_artlab_glass')
im = Image.new('RGB', (W, H), (164, 124, 82)); d = ImageDraw.Draw(im)
for x in range(0, W, 16): d.rectangle([x, 0, x + 11, H], fill=tuple(max(0, min(255, c + R.randint(-14, 14))) for c in (172, 130, 86)))
finish(im.filter(ImageFilter.GaussianBlur(.6)), 'dor_timber')

# Vortex: concrete floor slabs, larch-clad room boxes with windows (outside); open ramp gallery with glass rails (inside)
im = concrete((186, 184, 178), 10); d = ImageDraw.Draw(im)
d.rectangle([0, 70, W, H], fill=(146, 110, 72))
for x in range(0, W, 12): d.line([x, 70, x, H], fill=(126, 94, 60), width=2)
for x0 in (70, 326): d.rectangle([x0 - 6, 150, x0 + 116, 440], fill=(60, 50, 40)); glass_grad(d, x0, 156, x0 + 110, 434, (38, 46, 54), (90, 104, 112))
d.rectangle([0, 0, W, 70], fill=(190, 188, 182))
finish(im.filter(ImageFilter.GaussianBlur(.4)), 'dor_vortex_out', glass_rough=.3)
im = concrete((180, 178, 172), 10); d = ImageDraw.Draw(im)
d.rectangle([0, 70, W, H], fill=(72, 64, 54))
for x0 in range(10, W, 128): d.rectangle([x0, 150, x0 + 70, H], fill=(150, 112, 74)); d.rectangle([x0 + 80, 150, x0 + 120, 420], fill=(50, 60, 68))
d.rectangle([0, 300, W, 306], fill=(210, 214, 216)); d.rectangle([0, 0, W, 70], fill=(188, 186, 180))
finish(im, 'dor_vortex_in')

# roofs: grey membrane with gravel, PV panels, green roof
im = Image.new('RGB', (W, H), (128, 128, 124)); noise_fill(im, (128, 128, 124), 26); finish(im.filter(ImageFilter.GaussianBlur(.9)), 'dor_roof')
im = Image.new('RGB', (W, H), (150, 150, 146)); d = ImageDraw.Draw(im)
for y in range(0, H, 64):
    for x in range(0, W, 128): d.rectangle([x + 4, y + 4, x + 122, y + 58], fill=(26, 38, 70)); d.line([x + 4, y + 30, x + 122, y + 30], fill=(60, 72, 100))
finish(im, 'dor_pv')
im = Image.new('RGB', (256, 256), (88, 110, 56)); noise_fill(im, (88, 110, 56), 30); finish(im, 'dor_greenroof')

# Château de Dorigny: white-fronted 1770s manor with grey shutters
facade('dor_chateau', (238, 234, 224), (246, 242, 234), shut=(140, 146, 150), french=True, keystone=False)
finish(Image.open(OUT + 'dor_chateau.png'), 'dor_chateau')
print('dorigny textures ok')
