#!/usr/bin/env python3
"""
fetch_photos.py — openly licensed photos of a realistic area, with where they were taken from and which way they look.

  uv run python tools/realistic/fetch_photos.py delemont                 # after make_realistic.py has made data/real_delemont.json
  MAPILLARY_TOKEN='MLY|…' uv run python tools/realistic/fetch_photos.py delemont

Sources (only free licences, so the photos can be turned into textures that ship with the game):
  - Wikimedia Commons: geotagged photos within the square (CC0, public domain, CC BY, CC BY-SA). The camera position comes
    from the file's location, the direction from its {{Location|…|heading:…}} or the EXIF compass, the field of view from
    the EXIF focal length (35 mm equivalent).
  - Mapillary (only with MAPILLARY_TOKEN, free account): street-level photos, CC BY-SA 4.0, with positions and directions
    refined by Mapillary's own reconstruction, the best source for facades.
Writes data/photos_<area>/<n>.jpg and data/photos_<area>/photos.json (pose, size, licence, author, link for every photo).
Uses only the Python standard library. Wikimedia asks for a descriptive User-Agent and polite pacing; both are built in.
"""

import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

UA = "LemanJet-map-builder/1.0 (https://github.com/romainstuder/leman-jet; open data game map)"
API = "https://commons.wikimedia.org/w/api.php"
LON0, LAT0, KX, KZ = 6.55, 46.40, 76600, 111200
FREE = re.compile(
    r"^(cc0|public domain|pd|cc[- ]by(-sa)?[- ]?\d|cc[- ]by(-sa)?$|attribution|gfdl)", re.I
)


def get(url, params=None, tries=6):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for k in range(tries):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60
            ) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and k < tries - 1:
                time.sleep(5 * 2**k)
                continue
            raise
        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
        ):  # dropped connections: wait and try again
            if k < tries - 1:
                time.sleep(3 * 2**k)
                continue
            raise
    raise RuntimeError("unreachable")


def api(**p):
    p.update(format="json", formatversion=2)
    for k in range(7):
        time.sleep(0.4)
        r = json.loads(get(API, p))
        if "error" not in r:
            return r
        if "busy" in r["error"].get("code", "") or "ratelimit" in r["error"].get("code", ""):
            time.sleep(5 * 2**k)
            continue
        raise RuntimeError(r["error"].get("info"))
    raise RuntimeError("Wikimedia Commons stayed busy; try again later")


def strip(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h or "")).strip()


def commons(lat, lon, half):
    """Files within the square: geosearch from a grid of points (it caps at 10 km radius and 500 results per query)."""
    seen = {}

    def search(la, lo, r_):
        r = api(
            action="query",
            list="geosearch",
            gscoord=f"{la}|{lo}",
            gsradius=int(min(10000, r_)),
            gslimit=500,
            gsnamespace=6,
        )["query"]["geosearch"]
        if len(r) >= 500 and r_ > 300:  # full: split into four smaller circles
            for di in (-1, 1):
                for dj in (-1, 1):
                    search(la + dj * r_ / 2 / KZ, lo + di * r_ / 2 / KX, r_ * 0.72)
        for g in r:
            seen[g["pageid"]] = g

    search(lat, lon, half * 1.42)
    print(f"  Commons: {len(seen)} geotagged files in the square", flush=True)
    out = []
    ids = list(seen)
    for k in range(0, len(ids), 50):
        r = api(
            action="query",
            pageids="|".join(map(str, ids[k : k + 50])),
            prop="imageinfo|coordinates|revisions",
            rvprop="content",
            rvslots="main",
            iiprop="url|size|mime|extmetadata|commonmetadata",
            iiurlwidth=1280,
            coprop="type",
            colimit="max",
        )
        for p in r["query"]["pages"]:
            ii = (p.get("imageinfo") or [{}])[0]
            if ii.get("mime") not in ("image/jpeg", "image/png"):
                continue
            em = {k_: v.get("value") for k_, v in (ii.get("extmetadata") or {}).items()}
            lic = strip(em.get("LicenseShortName"))
            if not FREE.match(lic):
                continue
            cm = {
                m["name"]: m["value"]
                for m in (ii.get("commonmetadata") or [])
                if isinstance(m, dict)
            }
            cam = (
                next((c for c in p.get("coordinates", []) if c.get("type") == "camera"), None)
                or (p.get("coordinates") or [None])[0]
            )
            if not cam:
                continue
            text = (
                (p.get("revisions") or [{}])[0].get("slots", {}).get("main", {}).get("content", "")
            )
            mh = re.search(
                r"\{\{\s*(?:Location|Camera location)[^}]*?heading:\s*([\d.]+|[NESW]{1,3})",
                text,
                re.I,
            )
            heading = None
            if mh:
                v = mh.group(1).upper()
                C = {
                    "N": 0,
                    "NNE": 22.5,
                    "NE": 45,
                    "ENE": 67.5,
                    "E": 90,
                    "ESE": 112.5,
                    "SE": 135,
                    "SSE": 157.5,
                    "S": 180,
                    "SSW": 202.5,
                    "SW": 225,
                    "WSW": 247.5,
                    "W": 270,
                    "WNW": 292.5,
                    "NW": 315,
                    "NNW": 337.5,
                }
                heading = C.get(v, None) if v[0].isalpha() else float(v)
            elif cm.get("GPSImgDirection") not in (None, ""):
                try:
                    heading = float(str(cm["GPSImgDirection"]).split("/")[0]) / (
                        float(str(cm["GPSImgDirection"]).split("/")[1])
                        if "/" in str(cm["GPSImgDirection"])
                        else 1
                    )
                except Exception:
                    heading = None
            f35 = cm.get("FocalLengthIn35mmFilm")
            try:
                f35 = float(f35) if f35 else None
            except Exception:
                f35 = None
            url = re.sub(
                r"^https://thumb\.wikimedia\.org/",
                "https://upload.wikimedia.org/",
                (ii.get("thumburl") or ii.get("url") or "").split("?")[0],
            )  # same file, the usual host
            out.append(
                dict(
                    src="commons",
                    id=p["pageid"],
                    title=p["title"],
                    url=url,
                    w=ii.get("thumbwidth") or ii.get("width"),
                    h=ii.get("thumbheight") or ii.get("height"),
                    lat=cam["lat"],
                    lon=cam["lon"],
                    heading=heading,
                    f35=f35,
                    date=(em.get("DateTimeOriginal") or "")[:10],
                    author=strip(em.get("Artist")) or "unknown",
                    license=lic,
                    link=ii.get("descriptionurl"),
                )
            )
    return out


def mapillary(lat, lon, half, token):
    lo0, lo1, la0, la1 = lon - half / KX, lon + half / KX, lat - half / KZ, lat + half / KZ
    out: list[dict[str, Any]] = []
    # the API serves at most 2000 per call: walk the square in 500 m cells
    n = max(1, math.ceil(2 * half / 500))
    for i in range(n):
        for j in range(n):
            b = (
                lo0 + (lo1 - lo0) * i / n,
                la0 + (la1 - la0) * j / n,
                lo0 + (lo1 - lo0) * (i + 1) / n,
                la0 + (la1 - la0) * (j + 1) / n,
            )
            r = json.loads(
                get(
                    "https://graph.mapillary.com/images",
                    dict(
                        access_token=token,
                        bbox=",".join(f"{v:.6f}" for v in b),
                        limit=2000,
                        fields="id,computed_geometry,geometry,computed_compass_angle,compass_angle,thumb_1024_url,camera_type,camera_parameters,captured_at,creator,width,height",
                    ),
                )
            )
            for d in r.get("data", []):
                if d.get("camera_type") not in (None, "perspective", "fisheye") or not d.get(
                    "thumb_1024_url"
                ):
                    continue
                g = (d.get("computed_geometry") or d.get("geometry"))["coordinates"]
                cp = d.get("camera_parameters") or []
                w, h = d.get("width") or 1024, d.get("height") or 768
                out.append(
                    dict(
                        src="mapillary",
                        id=d["id"],
                        title=f"Mapillary {d['id']}",
                        url=d["thumb_1024_url"],
                        w=1024,
                        h=round(1024 * h / w),
                        lat=g[1],
                        lon=g[0],
                        heading=d.get("computed_compass_angle", d.get("compass_angle")),
                        f_norm=cp[0] if cp else None,
                        date=time.strftime(
                            "%Y-%m-%d", time.gmtime((d.get("captured_at") or 0) / 1000)
                        ),
                        author=(d.get("creator") or {}).get("username", "Mapillary contributor"),
                        license="CC BY-SA 4.0",
                        link=f"https://www.mapillary.com/app/?pKey={d['id']}",
                    )
                )
    # thin out: one photo per 12 m cell and quarter of the compass, so streets are covered from every side without thousands of near-duplicates
    seen = {}
    out.sort(key=lambda p: p["date"], reverse=True)
    for p in out:
        x, z = (p["lon"] - LON0) * KX, -(p["lat"] - LAT0) * KZ
        key = (int(x // 12), int(z // 12), int(((p["heading"] or 0) % 360) // 90))
        seen.setdefault(key, p)
    print(f"  Mapillary: {len(out)} street-level photos, {len(seen)} kept", flush=True)
    return list(seen.values())


def main():
    import argparse

    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("area")
    ap.add_argument(
        "--max",
        type=int,
        default=600,
        help="most photos to keep (default 600): those with a known direction and nearest the middle first",
    )
    a = ap.parse_args()
    area = a.area
    spec = json.load(open(f"data/real_{area}.json"))
    x0, z0, x1, z1 = spec["box"]
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    lat, lon = LAT0 - cz / KZ, LON0 + cx / KX
    half = (x1 - x0) / 2
    print(f"{spec['name']}: photos within {2 * half:.0f} m of {lat:.5f} N, {lon:.5f} E", flush=True)
    P = commons(lat, lon, half)
    tok = os.environ.get("MAPILLARY_TOKEN")
    if tok:
        P += mapillary(lat, lon, half, tok)

    def rank(p):
        x, z = (p["lon"] - LON0) * KX, -(p["lat"] - LAT0) * KZ
        return (p.get("heading") is None, math.hypot(x - cx, z - cz))

    P = sorted(P, key=rank)[: a.max]
    od = f"data/photos_{area}"
    os.makedirs(od, exist_ok=True)
    keep = []
    import concurrent.futures as cf

    def dl(p):
        fn = f"{p['src']}_{p['id']}.jpg"
        path = os.path.join(od, fn)
        if not os.path.exists(path):
            try:
                data = get(p["url"])
                open(path + ".part", "wb").write(data)
                os.replace(path + ".part", path)
            except Exception as e:
                print("   skipped", p["title"], e, flush=True)
                return None
        p["file"] = fn
        return p

    with cf.ThreadPoolExecutor(4) as ex:  # Commons asks for gentle parallelism; 4 at a time
        for k, p in enumerate(ex.map(dl, P)):
            if p:
                keep.append(p)
            if k % 100 == 0:
                print(f"  {k + 1}/{len(P)}", flush=True)
    json.dump(keep, open(os.path.join(od, "photos.json"), "w"), indent=1, ensure_ascii=False)
    nh = sum(1 for p in keep if p.get("heading") is not None)
    print(f"{len(keep)} photos in {od} ({nh} with a known direction)")


if __name__ == "__main__":
    main()
