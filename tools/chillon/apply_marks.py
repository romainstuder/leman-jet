"""Château de Chillon: put the walls marked on photos (mark.html) onto the castle model.

For every marked wall, the four corners clicked on a photo give a homography: the photo is straightened into a texture of
that wall (32 px per metre), on top of the stone texture, so a wall marked only in part keeps stone on the rest. All walls
go into one atlas, and the wall faces of data/real_chillon.glb that lie on a marked wall get that atlas instead of the
stone. The photo credits are written into data/realistic.json (the game lists them). Run from the repository folder:

    uv run python tools/chillon/apply_marks.py tools/chillon/marks.json

The first run keeps the model without photos as data/real_chillon_base.glb, and every run starts from that copy, so you can
add marks and run it again. Only numpy and Pillow are needed (no Blender).
"""

import io
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageOps

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ktx2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MARKS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "marks.json")
PHOTOS = os.path.join(ROOT, "data", "photos_chillon")
GLB = os.path.join(ROOT, "data", "real_chillon.glb")
BASE = os.path.join(ROOT, "data", "real_chillon_base.glb")
PPM = 32  # texture pixels per metre of wall
BELOW, ABOVE, SIDE = (
    4.0,
    0.6,
    0.4,
)  # metres of stone kept around each wall: the model's walls go into the lake and up to the roof
STONE_TILE = 6.0  # the stone texture covers 6 m, as on the rest of the model

plan = json.load(open(os.path.join(HERE, "walls_plan.json")))
W = {w["id"]: w for w in plan["walls"]}
marks = json.load(open(MARKS))
photos = {p["file"]: p for p in json.load(open(os.path.join(PHOTOS, "photos.json")))}
stone = Image.open(os.path.join(HERE, "chillon_stone.png")).convert("RGB")


def solve_h(src, dst):
    """The 8 Pillow PERSPECTIVE coefficients mapping src points (output image) to dst points (photo)."""
    A, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    return np.linalg.solve(np.array(A, float), np.array(b, float)).tolist()


# ---------- one texture per marked wall
tex = {}
for wid in sorted({m["wall"] for m in marks}):
    w = W[wid]
    Wm = w["len"] + 2 * SIDE
    Hm = w["top"] - w["bot"] + BELOW + ABOVE
    ppm = min(PPM, 2048 / max(Wm, Hm))
    cw, ch = max(8, round(Wm * ppm)), max(8, round(Hm * ppm))
    t = round(STONE_TILE * ppm)
    st = stone.resize((t, t), Image.Resampling.LANCZOS)
    im = Image.new("RGB", (cw, ch))
    for y in range(0, ch, t):
        for x in range(0, cw, t):
            im.paste(st, (x, y))
    for m in [m for m in marks if m["wall"] == wid]:
        p = photos.get(m["photo"])
        if p is None or not os.path.exists(os.path.join(PHOTOS, m["photo"])):
            print("  missing photo", m["photo"])
            continue
        src = ImageOps.exif_transpose(Image.open(os.path.join(PHOTOS, m["photo"]))).convert(
            "RGB"
        )  # as the browser shows it
        sx, sy = src.width / m["size"][0], src.height / m["size"][1]  # in case the file was resized
        quad = [
            (x * sx, y * sy) for x, y in m["pts"]
        ]  # bottom-left, bottom-right, top-right, top-left
        u0, u1 = m["u"]
        h0, h1 = m["h"]
        x0 = (SIDE + u0 * w["len"]) * ppm
        x1 = (SIDE + u1 * w["len"]) * ppm
        y0 = (ABOVE + w["top"] - h1) * ppm
        y1 = (ABOVE + w["top"] - h0) * ppm  # image rows: top of the wall first
        bx, by = int(math.floor(x0)), int(math.floor(y0))
        bw, bh = int(math.ceil(x1)) - bx, int(math.ceil(y1)) - by
        rect = [(x0 - bx, y1 - by), (x1 - bx, y1 - by), (x1 - bx, y0 - by), (x0 - bx, y0 - by)]
        co = solve_h(rect, quad)
        part = src.transform((bw, bh), Image.Transform.PERSPECTIVE, co, Image.Resampling.BICUBIC)
        mask = Image.new("L", src.size, 255).transform(
            (bw, bh), Image.Transform.PERSPECTIVE, co, Image.Resampling.BILINEAR
        )
        im.paste(part, (bx, by), mask)
    tex[wid] = (im, ppm)
    print(f"wall {wid}: {w['len']:.1f} m × {w['top'] - w['bot']:.1f} m, {im.width}×{im.height} px")
if not tex:
    sys.exit("no marks")

# ---------- atlas (shelves, tallest first)
AW = 4096
order = sorted(tex, key=lambda k: -tex[k][0].height)
place = {}
x = y = sh = 0
for k in order:
    im = tex[k][0]
    if x + im.width > AW:
        x, y, sh = 0, y + sh + 4, 0
    place[k] = (x, y)
    x += im.width + 4
    sh = max(sh, im.height)
AH = y + sh
atlas = Image.new("RGB", (AW, AH), (128, 120, 110))
for k, (px, py) in place.items():
    atlas.paste(tex[k][0], (px, py))
if AH > 8192:
    sys.exit("too many walls for one atlas: lower PPM at the top of this script")
print(f"atlas {AW}×{AH}")


# ---------- the model
def ensure_base():
    """The model without photos is not in the repository: take it from the built model, unless that one has photos already."""
    if os.path.exists(BASE):
        return
    raw = open(GLB, "rb").read()
    names = [
        m["name"]
        for m in json.loads(raw[20 : 20 + struct.unpack("<I", raw[12:16])[0]])["materials"]
    ]
    if any(n.endswith("_facades") for n in names):
        sys.exit(
            f"{os.path.relpath(BASE, ROOT)} is missing and {os.path.basename(GLB)} already has photos on it: rebuild it with build_chillon.py (see README.md)"
        )
    ktx2.plain(GLB, BASE)  # the base keeps JPEGs: Blender and this tool read them


ensure_base()
raw = open(BASE, "rb").read()
jl = struct.unpack("<I", raw[12:16])[0]
J = json.loads(raw[20 : 20 + jl])
bl = struct.unpack("<I", raw[20 + jl : 24 + jl])[0]
BIN = bytearray(raw[28 + jl : 28 + jl + bl])
CT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}


def read(ai):
    a = J["accessors"][ai]
    v = J["bufferViews"][a["bufferView"]]
    dt = CT[a["componentType"]]
    n = NC[a["type"]]
    off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    return (
        np.frombuffer(bytes(BIN[off : off + a["count"] * n * np.dtype(dt).itemsize]), dt).reshape(
            a["count"], n
        )
        if n > 1
        else np.frombuffer(bytes(BIN[off : off + a["count"] * np.dtype(dt).itemsize]), dt)
    )


def add(data, target=None, kind=None, comp=5126, minmax=False):
    """Append a buffer view (and an accessor if kind is given); returns the accessor or view index."""
    while len(BIN) % 4:
        BIN.append(0)
    b = data.tobytes()
    v = dict(buffer=0, byteOffset=len(BIN), byteLength=len(b))
    if target:
        v["target"] = target
    BIN.extend(b)
    J["bufferViews"].append(v)
    vi = len(J["bufferViews"]) - 1
    if kind is None:
        return vi
    a = dict(bufferView=vi, componentType=comp, count=len(data), type=kind)
    if minmax:
        a["min"] = data.min(0).tolist()
        a["max"] = data.max(0).tolist()
    J["accessors"].append(a)
    return len(J["accessors"]) - 1


assert not any(k in J["nodes"][0] for k in ("matrix", "rotation", "scale", "translation")), (
    "model node is transformed"
)
mi = next((i for i, m in enumerate(J["materials"]) if m["name"] == "chillon_wall"), None)
if mi is None:
    sys.exit(
        f"{os.path.relpath(BASE, ROOT)} was built by tools/castle, whose walls are numbered differently: use  uv run python tools/castle/apply_marks.py chillon"
    )
prim = next(p for p in J["meshes"][0]["primitives"] if p["material"] == mi)
P = read(prim["attributes"]["POSITION"])
N = read(prim["attributes"]["NORMAL"])
I = read(prim["indices"]).reshape(-1, 3)

# each marked wall in model coordinates (x east, z south, y up): its outline from the left end, with the distance along it
walls = []
for k in tex:
    g = np.array(W[k]["gpts"], float)
    seg = np.diff(g, axis=0)
    sl = np.linalg.norm(seg, axis=1)
    cum = (
        np.r_[0, np.cumsum(sl)] * W[k]["len"] / max(sl.sum(), 1e-9)
    )  # scaled to the wall's measured width
    walls.append((k, g, seg, sl, cum))


def on_wall(xz, wi):
    """Distance from points to a wall's outline, the distance along it from its left end, and the normal there."""
    k, g, seg, sl, cum = walls[wi]
    best = np.full(len(xz), np.inf)
    along = np.zeros(len(xz))
    nrm = np.zeros((len(xz), 2))
    for i in range(len(seg)):
        if sl[i] < 1e-6:
            continue
        t = np.clip(((xz - g[i]) @ seg[i]) / sl[i] ** 2, 0, 1)
        d = np.linalg.norm(xz - (g[i] + t[:, None] * seg[i]), axis=1)
        m = d < best
        best[m] = d[m]
        along[m] = cum[i] + t[m] * (cum[i + 1] - cum[i])
        nrm[m] = [seg[i][1] / sl[i], -seg[i][0] / sl[i]]
    return best, along, nrm


def match(P, I, span=False):
    """For each triangle, the marked wall it lies on (-1 if none); with span, only on the part covered by photos."""
    tri = P[I]
    c = tri.mean(1)
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    fh = fn[:, [0, 2]]
    fh = fh / np.maximum(np.linalg.norm(fh, axis=1, keepdims=True), 1e-9)
    steep = np.abs(fn[:, 1]) < 0.5 * np.linalg.norm(fn, axis=1)
    best = np.full(len(I), -1)
    bd = np.full(len(I), 1.0)
    for wi, (k, *_) in enumerate(walls):
        dist, s, nrm = on_wall(c[:, [0, 2]], wi)
        ln = W[k]["len"]
        u0 = min(m["u"][0] for m in marks if m["wall"] == k) * ln
        u1 = max(m["u"][1] for m in marks if m["wall"] == k) * ln
        if not span:
            u0, u1 = 0, ln
        ok = (
            (dist < bd)
            & (s > u0 - 0.3)
            & (s < u1 + 0.3)
            & (np.abs((fh * nrm).sum(1)) > 0.8)
            & steep
        )
        best[ok] = wi
        bd[ok] = dist[ok]
    return best


best = match(P, I)
hit = best >= 0
# the model's own windows on those walls go: the photo has the real ones
wins = [
    p
    for p in J["meshes"][0]["primitives"]
    if J["materials"][p["material"]]["name"] == "chillon_window"
]
for wp in wins:
    WP = read(wp["attributes"]["POSITION"])
    WI = read(wp["indices"]).reshape(-1, 3)
    # a window sits 4 cm in front of its wall, so test it as if on the wall
    wb = match(WP, WI, span=True)
    keepw = WI[wb < 0].astype(WI.dtype).ravel()
    print(f"{(wb >= 0).sum() // 2} model windows removed from photographed walls")
    wp["indices"] = add(keepw, 34963, "SCALAR", 5125 if keepw.dtype == np.uint32 else 5123)
print(f"{hit.sum()} of {len(I)} wall triangles get a photo")

# the faces on marked walls: their own vertices, with atlas coordinates
vp, vn, vu = [], [], []
for f in np.nonzero(hit)[0]:
    wi = best[f]
    k = walls[wi][0]
    w = W[k]
    im, ppm = tex[k]
    px, py = place[k]
    _, along, _ = on_wall(P[I[f]][:, [0, 2]], wi)
    for vi, s in zip(I[f], along):
        p = P[vi]
        s = float(np.clip(s, -SIDE, w["len"] + SIDE))
        h = float(np.clip(p[1], w["bot"] - BELOW, w["top"] + ABOVE))
        vp.append(p)
        vn.append(N[vi])
        vu.append(((px + (SIDE + s) * ppm) / AW, (py + (ABOVE + w["top"] - h) * ppm) / AH))
vp = np.array(vp, np.float32)
vn = np.array(vn, np.float32)
vu = np.array(vu, np.float32)

# stone faces keep the old vertices with fewer indices; photo faces get a new primitive
keep = I[~hit].astype(I.dtype).ravel()
prim["indices"] = add(keep, 34963, "SCALAR", 5125 if keep.dtype == np.uint32 else 5123)
buf = io.BytesIO()
atlas.save(buf, "JPEG", quality=88, optimize=False)
iv = add(np.frombuffer(buf.getvalue(), np.uint8))
J["images"].append(dict(bufferView=iv, mimeType="image/jpeg", name="chillon_facades"))
J["textures"].append(dict(sampler=0, source=len(J["images"]) - 1))
# photos already hold their sunlight, and the game lights them again: a little darker
J["materials"].append(
    dict(
        name="chillon_facades",
        doubleSided=True,
        pbrMetallicRoughness=dict(
            baseColorTexture=dict(index=len(J["textures"]) - 1),
            baseColorFactor=[0.66, 0.65, 0.63, 1],
            metallicFactor=0,
            roughnessFactor=0.9,
        ),
    )
)
J["meshes"][0]["primitives"].append(
    dict(
        attributes=dict(
            POSITION=add(vp, 34962, "VEC3", minmax=True),
            NORMAL=add(vn, 34962, "VEC3"),
            TEXCOORD_0=add(vu, 34962, "VEC2"),
        ),
        material=len(J["materials"]) - 1,
    )
)
while len(BIN) % 4:
    BIN.append(0)
J["buffers"][0]["byteLength"] = len(BIN)
js = json.dumps(J, separators=(",", ":")).encode()
while len(js) % 4:
    js += b" "
out = (
    struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(BIN))
    + struct.pack("<II", len(js), 0x4E4F534A)
    + js
    + struct.pack("<II", len(BIN), 0x004E4942)
    + BIN
)
open(GLB, "wb").write(out)
ktx2.model(GLB)

# ---------- credits, shown in the game
used = []
for m in marks:
    p = photos.get(m["photo"])
    if p and m["wall"] in tex and p["file"] not in [u["file"] for u in used]:
        used.append(p)
cred = [
    f"{p.get('author') or 'Mapillary contributor'} ({p.get('license') or 'CC BY-SA 4.0'}, {'Wikimedia Commons' if p['src'] == 'commons' else 'Mapillary'})"
    for p in used
]
rp = os.path.join(ROOT, "data", "realistic.json")
R = json.load(open(rp))
if "chillon" in R:
    R["chillon"]["credits"] = "Château de Chillon walls from photos by " + "; ".join(cred) + "."
    json.dump(R, open(rp, "w"), indent=1, ensure_ascii=False)
with open(os.path.join(HERE, "CREDITS_photos.md"), "w") as f:
    f.write("# Photos used on the Château de Chillon walls\n\n")
    for p in used:
        f.write(
            f"- {p.get('title') or p['file']} by {p.get('author') or 'Mapillary contributor'}, {p.get('license') or 'CC BY-SA 4.0'}: {p.get('link') or p.get('url')}\n"
        )
print(len(used), "photos credited in data/realistic.json and tools/chillon/CREDITS_photos.md")
