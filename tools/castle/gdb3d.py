"""gdb3d.py: read 3D surfaces (TIN / multipatch) from a file geodatabase, such as swissBUILDINGS3D 3.0.

pyogrio refuses these geometry types, but the GDAL library it ships with reads them fine, so this calls that library
directly (or GDAL's own Python bindings, if they are installed). No extra install beyond pyogrio:

    uv run python -c "import gdb3d; print(len(gdb3d.read('x.gdb', 'Roof', (e0, n0, e1, n1))))"

read() returns a list of (fields, polygons): each polygon is a list of (x, y, z) points (closed rings, outer ring only).
"""

import ctypes
import glob
import json
import os
import re
import struct
import urllib.request
import zipfile


def _lib():
    try:
        import pyogrio

        d = os.path.dirname(pyogrio.__file__)
        for pat in (
            "../pyogrio.libs/libgdal*",
            "../pyogrio/.dylibs/libgdal*",
            ".dylibs/libgdal*",
            "../pyogrio.libs/gdal*.dll",
            "*.dll",
        ):
            hits = sorted(glob.glob(os.path.join(d, pat)))
            if hits:
                return ctypes.CDLL(hits[0])
    except ImportError:
        pass
    for name in (
        "libgdal.so",
        "libgdal.dylib",
        "/opt/homebrew/lib/libgdal.dylib",
        "/usr/local/lib/libgdal.dylib",
    ):
        try:
            return ctypes.CDLL(name)
        except OSError:
            continue
    raise SystemExit("gdb3d: no GDAL library found (uv add pyogrio, or brew install gdal)")


def _parse_wkb(b):
    """ISO WKB of (multi)polygons, TINs, polyhedral surfaces and collections -> list of outer rings [(x, y, z)]."""
    out = []

    def geom(o):
        bo = "<" if b[o] == 1 else ">"
        t = struct.unpack(bo + "I", b[o + 1 : o + 5])[0]
        o += 5
        base, dim = t % 1000, (3 if t // 1000 in (1, 3) else 2) + (1 if t // 1000 in (2, 3) else 0)
        if base == 3 or base == 17:  # polygon, triangle
            nr = struct.unpack(bo + "I", b[o : o + 4])[0]
            o += 4
            for r in range(nr):
                n = struct.unpack(bo + "I", b[o : o + 4])[0]
                o += 4
                pts = struct.unpack(bo + "d" * (n * dim), b[o : o + 8 * n * dim])
                o += 8 * n * dim
                if r == 0:
                    out.append(
                        [
                            tuple(pts[i * dim : i * dim + 3])
                            if dim >= 3
                            else (pts[i * dim], pts[i * dim + 1], 0.0)
                            for i in range(n)
                        ]
                    )
            return o
        if base in (6, 7, 15, 16):  # multipolygon, collection, polyhedral surface, TIN
            n = struct.unpack(bo + "I", b[o : o + 4])[0]
            o += 4
            for _ in range(n):
                o = geom(o)
            return o
        raise ValueError(f"gdb3d: geometry type {t}")

    geom(0)
    return out


def read(path, layer, bbox=None, fields=("UUID", "OBJEKTART", "EGID", "DACH_MAX", "DACH_MIN")):
    try:
        from osgeo import ogr

        ds = ogr.Open(path)
        L = ds.GetLayerByName(layer)
        if bbox:
            L.SetSpatialFilterRect(*bbox)
        res = []
        for f in L:
            g = f.GetGeometryRef()
            if g is None:
                continue
            res.append(
                (
                    {k: f.GetField(k) for k in fields if f.GetFieldIndex(k) >= 0},
                    _parse_wkb(bytes(g.ExportToIsoWkb())),
                )
            )
        return res
    except ImportError:
        pass
    g = _lib()
    vp = ctypes.c_void_p
    for fn, rt, at in (
        ("GDALAllRegister", None, []),
        ("GDALOpenEx", vp, [ctypes.c_char_p, ctypes.c_uint, vp, vp, vp]),
        ("GDALDatasetGetLayerByName", vp, [vp, ctypes.c_char_p]),
        ("OGR_L_SetSpatialFilterRect", None, [vp] + [ctypes.c_double] * 4),
        ("OGR_L_GetNextFeature", vp, [vp]),
        ("OGR_F_GetGeometryRef", vp, [vp]),
        ("OGR_G_WkbSize", ctypes.c_int, [vp]),
        ("OGR_G_ExportToIsoWkb", ctypes.c_int, [vp, ctypes.c_int, ctypes.c_char_p]),
        ("OGR_F_GetFieldIndex", ctypes.c_int, [vp, ctypes.c_char_p]),
        ("OGR_F_GetFieldAsString", ctypes.c_char_p, [vp, ctypes.c_int]),
        ("OGR_F_Destroy", None, [vp]),
        ("GDALClose", None, [vp]),
    ):
        f_ = getattr(g, fn)
        f_.restype = rt
        f_.argtypes = at
    g.GDALAllRegister()
    ds = g.GDALOpenEx(path.encode(), 0x04, None, None, None)  # GDAL_OF_VECTOR
    if not ds:
        raise SystemExit(f"gdb3d: cannot open {path}")
    L = g.GDALDatasetGetLayerByName(ds, layer.encode())
    if not L:
        raise SystemExit(f"gdb3d: no layer {layer} in {path}")
    if bbox:
        g.OGR_L_SetSpatialFilterRect(L, *map(float, bbox))
    res = []
    while True:
        f = g.OGR_L_GetNextFeature(L)
        if not f:
            break
        gm = g.OGR_F_GetGeometryRef(f)
        if gm:
            n = g.OGR_G_WkbSize(gm)
            buf = ctypes.create_string_buffer(n)
            g.OGR_G_ExportToIsoWkb(gm, 1, buf)  # 1: little-endian
            props = {}
            for k in fields:
                i = g.OGR_F_GetFieldIndex(f, k.encode())
                if i >= 0:
                    props[k] = g.OGR_F_GetFieldAsString(f, i).decode("utf-8", "replace")
            res.append((props, _parse_wkb(buf.raw)))
        g.OGR_F_Destroy(f)
    g.GDALClose(ds)
    return res


def tiles(e0, n0, e1, n1, folder):
    """Download (once) the swissBUILDINGS3D 3.0 map-sheet tiles covering an LV95 box into `folder`, unzipped.
    Returns ([.gdb paths], ['<year> <sheet>', ...]). The newest tile of each sheet; the country-wide files are too big."""
    from pyproj import Transformer

    tl = Transformer.from_crs(2056, 4326, always_xy=True)
    lo0, la0 = tl.transform(e0, n0)
    lo1, la1 = tl.transform(e1, n1)
    url = "https://data.geo.admin.ch/api/stac/v0.9/collections/ch.swisstopo.swissbuildings3d_3_0/items"
    items = json.load(
        urllib.request.urlopen(f"{url}?bbox={lo0},{la0},{lo1},{la1}&limit=100", timeout=60)
    )["features"]
    sheets = {}
    for it in items:
        m = re.search(r"_(\d{4})_(\d{4}-\d{2})$", it["id"])
        if m and (m.group(2) not in sheets or m.group(1) > sheets[m.group(2)][0]):
            sheets[m.group(2)] = (m.group(1), it)
    os.makedirs(folder, exist_ok=True)
    gdbs = []
    for sh, (yr, it) in sorted(sheets.items()):
        href = next(a["href"] for a in it["assets"].values() if a["href"].endswith(".gdb.zip"))
        zp = os.path.join(folder, os.path.basename(href))
        if not os.path.exists(zp):
            print("downloading", os.path.basename(href))
            urllib.request.urlretrieve(href, zp + ".part")
            os.replace(zp + ".part", zp)
        with zipfile.ZipFile(zp) as z:
            names = {n.split("/")[0] for n in z.namelist() if ".gdb" in n}
            if not all(os.path.isdir(os.path.join(folder, n)) for n in names):
                z.extractall(folder)
        gdbs += [os.path.join(folder, n) for n in sorted(names) if n.endswith(".gdb")]
    return gdbs, [f"{yr} {sh}" for sh, (yr, _) in sorted(sheets.items())]
