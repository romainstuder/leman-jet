#!/usr/bin/env python3
"""Cut the outlines of the Dorigny landmarks out of the official swissTLM3D data, for build_dorigny.py.

  uv run python tools/swisstopo/fetch_swisstopo.py dorigny --bbox 2531639,1150910,2535667,1154312
  uv run python tools/montreux/dorigny_footprints.py maps/extracted/swisstopo_dorigny.geojson tools/montreux/dorigny_footprints.json

Each landmark is found from a point (UNIL's published building coordinates, EPFL addresses); the outlines that touch it
are merged. Output per building: centroid in game metres (x east, z south) and the outline relative to it (x east, y north),
plus its minimum rectangle, the Unithèque split into building and covered walkways, and the ArtLab roof width along its axis.
"""

import json
import math
import sys

from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union

LON0, LAT0 = 6.55, 46.40


def P(lo, la):
    return ((lo - LON0) * 76600, -(la - LAT0) * 111200)


L = {
    "rlc": (6.56837, 46.51831, 30),
    "artlab": (6.56579, 46.51877, 30),
    "stcc": (6.56424, 46.52318, 20),
    "vortex": (6.5752, 46.52446, 40),
    "unitheque": (6.57958, 46.52275, 60),
    "amphimax": (6.57422, 46.52137, 15),
    "anthropole": (6.58430, 46.52367, 15),
    "internef": (6.58414, 46.52231, 15),
    "geopolis": (6.57924, 46.52656, 15),
    "chateau": (6.58216, 46.52335, 15),
    "amphipole": (6.57548, 46.52175, 15),
}


def rect(poly):
    r = poly.minimum_rotated_rectangle
    c = list(r.exterior.coords)[:4]
    e = [(c[i + 1][0] - c[i][0], c[i + 1][1] - c[i][1]) for i in range(2)]
    l = [math.hypot(*v) for v in e]
    i = 0 if l[0] >= l[1] else 1
    return dict(
        cx=r.centroid.x, cy=r.centroid.y, L=max(l), Wd=min(l), ang=math.atan2(e[i][1], e[i][0])
    )


def main(src, dst):
    g = json.load(open(src))
    B = [
        affine_transform(shape(f["geometry"]), [76600, 0, 0, -111200, -LON0 * 76600, LAT0 * 111200])
        for f in g["features"]
        if f["properties"]["kind"] == "building"
    ]
    out = {}
    for k, (lo, la, r) in L.items():
        pt = Point(*P(lo, la))
        parts = (
            [b for b in B if b.distance(pt) < 40 and b.area > 300]
            if k == "unitheque"
            else [b for b in B if b.intersects(pt.buffer(r))]
        )
        u = unary_union(parts)
        if u.geom_type == "MultiPolygon":
            u = max(u.geoms, key=lambda q: q.area)
        c = u.centroid
        loc = [[round(x - c.x, 2), round(-(y - c.y), 2)] for x, y in u.exterior.coords[:-1]]
        v = dict(x=round(c.x, 1), z=round(c.y, 1), area=round(u.area), polys=[loc], holes=[])
        p = Polygon(loc).buffer(0)
        v["rect"] = rect(p)
        if k == "unitheque":
            main_ = p.buffer(-2.5).buffer(2.5)
            main_ = (
                max(main_.geoms, key=lambda q: q.area)
                if main_.geom_type == "MultiPolygon"
                else main_
            )
            thin = p.difference(main_.buffer(0.3))
            th = [
                q
                for q in (thin.geoms if thin.geom_type == "MultiPolygon" else [thin])
                if q.area > 20
            ]
            v["main"] = [
                [round(x, 2), round(y, 2)] for x, y in main_.simplify(0.3).exterior.coords[:-1]
            ]
            v["thin"] = [
                [[round(x, 2), round(y, 2)] for x, y in q.simplify(0.2).exterior.coords[:-1]]
                for q in th
            ]
        if k == "artlab":
            r_ = v["rect"]
            ux, uy = math.cos(r_["ang"]), math.sin(r_["ang"])
            if uy < 0:
                ux, uy = -ux, -uy
            ex, ey = uy, -ux
            st = []
            for kk in range(-62, 63):
                uu = kk * 2
                cx, cy = r_["cx"] + ux * uu, r_["cy"] + uy * uu
                i = LineString(
                    [(cx - ex * 40, cy - ey * 40), (cx + ex * 40, cy + ey * 40)]
                ).intersection(p)
                if i.is_empty:
                    continue
                pts = (
                    list(i.coords)
                    if i.geom_type == "LineString"
                    else [q for gg in i.geoms for q in gg.coords]
                )
                vs = [(x - cx) * ex + (y - cy) * ey for x, y in pts]
                st.append([uu, round(min(vs), 2), round(max(vs), 2)])
            v["axis"] = dict(cx=r_["cx"], cy=r_["cy"], ux=ux, uy=uy, st=st)
        out[k] = v
        print(f"{k:11s} {v['area']:6d} m²  at x {v['x']}, z {v['z']}")
    json.dump(out, open(dst, "w"))


if __name__ == "__main__":
    main(
        *(
            sys.argv[1:3]
            if len(sys.argv) > 2
            else (
                "maps/extracted/swisstopo_dorigny.geojson",
                "tools/montreux/dorigny_footprints.json",
            )
        )
    )
