#!/usr/bin/env python3
"""
ktx2.py — the game's textures as KTX2: they stay compressed in video memory (an eighth of a JPEG's) and bring their own
smaller copies for the distance. Every tool that writes a texture for the game goes through here.

  uv run python tools/ktx2.py data/real_sion.glb      # the pictures inside a model, in place
  uv run python tools/ktx2.py data/ortho_sion         # an area's aerial photos (<i>_<j>.jpg -> .ktx2) and data/ortho.json

Colours are stored as ETC1S (about the size of a JPEG), normal maps as UASTC, which keeps their fine slopes.
The work is done by Khronos' own `ktx` program: from $KTX, from the PATH, or fetched once into build/ktx.
Needs: Pillow (also runs in the Python that has Blender inside).
"""

import hashlib
import io
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
VERSION = "4.4.2"
RELEASE = {  # system: file, sha256
    ("Darwin", "arm64"): (
        "Darwin-arm64.pkg",
        "500bd8f9d63358c3f3a0d83b724c8574436a72c37dc0e4bad90ec1ca38032c3c",
    ),
    ("Darwin", "x86_64"): (
        "Darwin-x86_64.pkg",
        "efecc685ab891a6e119a9fdc8cbe038e135f9a367eb2f5d8a059553f947f1fea",
    ),
    ("Linux", "aarch64"): (
        "Linux-arm64.tar.bz2",
        "60382e7b842177b8048bd58ccdc770383f8ef65b94452a25d3afdb55f2405c5a",
    ),
    ("Linux", "x86_64"): (
        "Linux-x86_64.tar.bz2",
        "a8781bad05f9624edbf910b7f258cd0a4ba7d3e63b49ecc0a0ab440bf6a0a245",
    ),
}
COLOUR = ["--encode", "basis-lz", "--clevel", "2", "--qlevel", "255"]
NORMAL = [
    *("--encode", "uastc", "--uastc-quality", "2"),
    *("--uastc-rdo", "--uastc-rdo-l", "1", "--zstd", "18"),
]
EXT = "KHR_texture_basisu"


def find(fetch=True):
    """The ktx program; None if there is none and it may not be fetched."""
    own = ROOT / "build" / "ktx" / "ktx"
    for c in (os.environ.get("KTX"), shutil.which("ktx"), str(own)):
        if c and os.path.exists(c):
            return c
    return _fetch(own) if fetch else None


def _fetch(own):
    system = (platform.system(), platform.machine())
    if system not in RELEASE:
        sys.exit("install KTX-Software (https://github.com/KhronosGroup/KTX-Software) or set KTX")
    name, sha = RELEASE[system]
    base = "https://github.com/KhronosGroup/KTX-Software/releases/download"
    url = f"{base}/v{VERSION}/KTX-Software-{VERSION}-{name}"
    print(f"fetching {url}", flush=True)
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit(f"{url}: not the expected file")
    with tempfile.TemporaryDirectory() as t:
        f = Path(t, name)
        f.write_bytes(data)
        if name.endswith(".pkg"):
            subprocess.run(["pkgutil", "--expand-full", f, Path(t, "x")], check=True)
        else:
            with tarfile.open(f) as tar:
                tar.extractall(Path(t, "x"), filter="data")
        own.parent.mkdir(parents=True, exist_ok=True)
        # the library first: the program is what find() looks for. On a Mac it looks for it next to itself
        for part in [*Path(t, "x").rglob("libktx.*4*"), *Path(t, "x").rglob("bin/ktx")]:
            shutil.copy(part, own.parent / part.name)
    return str(own)


def _ktx(*args):
    exe = find()
    env = dict(os.environ)
    if platform.system() == "Linux":
        env["LD_LIBRARY_PATH"] = os.path.dirname(exe) + ":" + env.get("LD_LIBRARY_PATH", "")
    r = subprocess.run([exe, *map(str, args)], capture_output=True, text=True, env=env)
    if r.returncode:
        raise RuntimeError(f"ktx {args[0]}: {r.stderr.strip()[-400:]}")


def encode(im, kind="colour", tile=False):
    """A Pillow image as the bytes of a KTX2 file. kind: colour, data (not a colour: roughness, shade) or normal.
    tile: stored upside down, as the game's photo tiles want it (a compressed texture cannot be turned later)."""
    im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
    if im.getbands()[-1] == "A" and im.getchannel("A").getextrema() == (255, 255):
        im = im.convert("RGB")
    w, h = (max(4, round(v / 4) * 4) for v in im.size)  # compressed in blocks of 4 x 4 pixels
    if (w, h) != im.size:
        im = im.resize((w, h), Image.Resampling.LANCZOS)
    im.info.clear()  # a colour profile from a camera or Blender: the encoder wants none
    srgb = kind == "colour"
    fmt = "R8G8B8" + ("A8" if im.mode == "RGBA" else "") + ("_SRGB" if srgb else "_UNORM")
    with tempfile.TemporaryDirectory() as t:
        src, out = Path(t, "a.png"), Path(t, "a.ktx2")
        im.save(src, compress_level=1)
        _ktx(
            *("create", "--format", fmt, "--assign-tf", "srgb" if srgb else "linear"),
            *("--assign-primaries", "bt709", "--generate-mipmap", "--threads", "2"),
            *(("--convert-texcoord-origin", "bottom-left") if tile else ()),
            *(NORMAL if kind == "normal" else COLOUR),
            *(src, out),
        )
        return out.read_bytes()


def decode(data, tile=False):
    """The picture in a KTX2 file, as a Pillow image."""
    with tempfile.TemporaryDirectory() as t:
        src, out = Path(t, "a.ktx2"), Path(t, "a.png")
        src.write_bytes(data)
        _ktx("extract", "--transcode", "rgba8", src, out)
        im = Image.open(out).convert("RGBA")
    if im.getchannel("A").getextrema() == (255, 255):
        im = im.convert("RGB")
    return im.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if tile else im


def many(work, items):
    """work(item) for every item, a few at a time (each runs its own program)."""
    find()  # once, before the threads
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 4) // 2)) as ex:
        return list(ex.map(work, items))


# ---------- aerial photos
def fetched(area):
    """Whether an area's photos are all there: fetch_ortho.py lists them in data/ortho.json once the last is written."""
    man = ROOT / "data" / "ortho.json"
    listed = man.exists() and area in json.loads(man.read_text())
    return listed and (ROOT / "data" / f"ortho_{area}").is_dir()


def read_tile(folder, i, j):
    """The photo <i>_<j> of an area, KTX2 or JPEG; None if there is none."""
    f = Path(folder, f"{i}_{j}.ktx2")
    if f.exists():
        return decode(f.read_bytes(), tile=True).convert("RGB")
    f = f.with_suffix(".jpg")
    return Image.open(f).convert("RGB") if f.exists() else None


def tiles(folder):
    """An area's JPEG photos become KTX2. The JPEGs go once every one of them has been written and listed."""
    folder = Path(folder)
    old = sorted(folder.glob("*_*.jpg"))

    def one(f):
        f.with_suffix(".ktx2").write_bytes(encode(Image.open(f), tile=True))

    many(one, old)
    man = folder.parent / "ortho.json"
    M = json.loads(man.read_text())
    for area in M.values():
        if Path(area["dir"]).name == folder.name:
            area["ext"] = "ktx2"
    man.write_text(json.dumps(M, indent=1))
    for f in old:
        f.unlink()
    print(f"{folder}: {len(old)} photos are now KTX2")


# ---------- models
def _read(path):
    raw = Path(path).read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    return json.loads(raw[20 : 20 + n]), raw[28 + n :]


def _write(path, J, views):
    BIN = bytearray()
    for v, data in zip(J["bufferViews"], views):
        v["byteOffset"], v["byteLength"] = len(BIN), len(data)
        BIN += data
        BIN += b"\0" * (-len(BIN) % 8)
    J["buffers"] = [dict(byteLength=len(BIN))]
    js = json.dumps(J, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    head = struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(BIN))
    js = struct.pack("<II", len(js), 0x4E4F534A) + js
    Path(path).write_bytes(head + js + struct.pack("<II", len(BIN), 0x004E4942) + BIN)


def _kinds(J):
    """What each picture is for: colour unless a material uses it as something else."""
    kind = {}

    def use(tex, k):
        if tex is not None:
            t = J["textures"][tex["index"]]
            kind.setdefault(t.get("extensions", {}).get(EXT, t).get("source"), k)

    for m in J.get("materials", []):
        p = m.get("pbrMetallicRoughness", {})
        use(p.get("baseColorTexture"), "colour")
        use(m.get("emissiveTexture"), "colour")
        use(m.get("normalTexture"), "normal")
        use(p.get("metallicRoughnessTexture"), "data")
        use(m.get("occlusionTexture"), "data")
    return kind


def _repack(src, out, change):
    J, B = _read(src)
    views = [
        B[v.get("byteOffset", 0) : v.get("byteOffset", 0) + v["byteLength"]]
        for v in J.get("bufferViews", [])
    ]
    kind = _kinds(J)
    todo = [(k, im) for k, im in enumerate(J.get("images", [])) if change(im)]

    def one(job):
        k, im = job
        data = views[im["bufferView"]]
        if im["mimeType"] != "image/ktx2":
            return encode(Image.open(io.BytesIO(data)), kind.get(k, "colour"))
        buf = io.BytesIO()
        decode(data).convert("RGB").save(buf, "JPEG", quality=92)
        return buf.getvalue()

    for (_, im), data in zip(todo, many(one, todo) if todo else []):
        views[im["bufferView"]] = data
        im["mimeType"] = "image/jpeg" if im["mimeType"] == "image/ktx2" else "image/ktx2"
    is_ktx = [im.get("mimeType") == "image/ktx2" for im in J.get("images", [])]
    for t in J.get("textures", []):
        s = t.get("extensions", {}).pop(EXT, t).get("source")
        t.pop("source", None)
        if not t.get("extensions"):
            t.pop("extensions", None)
        if is_ktx[s]:
            t.setdefault("extensions", {})[EXT] = dict(source=s)
        else:
            t["source"] = s
    for key in ("extensionsUsed", "extensionsRequired"):
        names = [n for n in J.get(key, []) if n != EXT] + ([EXT] if any(is_ktx) else [])
        J.pop(key, None)
        if names:
            J[key] = names
    _write(out, J, views)
    return len(todo)


def model(path):
    """The pictures inside a .glb become KTX2, in place. Those that are already stay as they are."""
    before = os.path.getsize(path)
    n = _repack(path, path, lambda im: im["mimeType"] != "image/ktx2")
    print(f"{path}: {n} pictures to KTX2, {before // 1024} -> {os.path.getsize(path) // 1024} KB")


def plain(path, out):
    """A copy with JPEGs inside, for programs that cannot read KTX2, such as Blender."""
    _repack(path, out, lambda im: im["mimeType"] == "image/ktx2")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for arg in sys.argv[1:]:
        tiles(arg) if os.path.isdir(arg) else model(arg)
