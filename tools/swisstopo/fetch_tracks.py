#!/usr/bin/env python3
"""
fetch_tracks.py: the mine-cart runs, traced along real railway lines of swissTLM3D (shortest way over the rails between two points).

  uv run python tools/swisstopo/fetch_tracks.py            # writes data/tracks.json
Each run: name, from, to, and points [x, y, z] in game metres every ~4 m (y above the lake) with 1 = bridge, 2 = tunnel.
Data (c) swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).
"""

import heapq
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_swisstopo as F

RUNS = [
    dict(id="pleiades", a="Les Pléiades", b="Vevey", pa=(6.9120, 46.4850), pb=(6.8437, 46.4628)),
    dict(
        id="chamby",
        a="Chamby",
        b="Vevey",
        pa=(6.9130, 46.4500),
        pb=(6.8437, 46.4628),
        via=(6.8960, 46.4640),
    ),
    dict(id="jaman", a="Jaman", b="Montreux", pa=(6.9760, 46.4480), pb=(6.9106, 46.4358)),
]


def main():
    import pyogrio
    from shapely import from_wkb

    os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")
    url = F.latest_asset(
        "ch.swisstopo.swisstlm3d", [5.9, 45.8, 10.5, 47.8], lambda k: k.endswith(".gdb.zip")
    )
    box = (2553500, 1141500, 2567500, 1151000)
    src = "/vsizip//vsicurl/" + url
    r = pyogrio.raw.read(
        src,
        layer="TLM_EISENBAHN",
        bbox=box,
        columns=[
            "OBJEKTART",
            "KUNSTBAUTE",
            "STUFE",
            "ZAHNRADBAHN",
            "AUSSER_BETRIEB",
            "STANDSEILBAHN",
            "ACHSE_DKM",
        ],
    )
    n = list(r[0]["fields"])
    G = {}
    pts = {}
    ob = {}
    for k, g in enumerate(r[2]):
        a = {c: r[3][i][k] for i, c in enumerate(n)}
        g = from_wkb(g)
        if int(a.get("STANDSEILBAHN") or 0) == 2:
            continue
        for l in g.geoms if g.geom_type.startswith("Multi") else [g]:
            c = list(l.coords)
            ka, kb = (tuple(round(v) for v in c[i][:2]) for i in (0, -1))
            L = l.length
            ku = int(a["KUNSTBAUTE"] or 0)
            ob[ku] = ob.get(ku, 0) + 1
            w = L * (1.6 if int(a["OBJEKTART"]) == 0 else 1)
            G.setdefault(ka, []).append((kb, w, c, ku, int(a["STUFE"] or 0)))
            G.setdefault(kb, []).append((ka, w, c[::-1], ku, int(a["STUFE"] or 0)))
            pts[ka] = c[0]
            pts[kb] = c[-1]
    # ends a metre or two apart belong together
    ks = np.array(list(pts))
    names = list(pts)
    for i, k in enumerate(names):
        for j in np.nonzero(np.hypot(*(ks - ks[i]).T) < 4)[0]:
            if j != i:
                G[k].append((names[j], 1, [pts[k], pts[names[j]]], 0, 0))
    print("structures", ob, "nodes", len(G))

    def near(ll):
        e, m = F.WGS2LV.transform(*ll)
        d = np.hypot(ks[:, 0] - e, ks[:, 1] - m)
        i = int(d.argmin())
        print("   node", round(d[i]), "m away, alt", round(pts[names[i]][2]))
        return names[i]

    def way(a, b):
        D = {a: 0}
        P = {}
        q = [(0, a)]
        while q:
            d, u = heapq.heappop(q)
            if u == b:
                break
            if d > D[u]:
                continue
            for v, w, c, ku, st in G[u]:
                if d + w < D.get(v, 1e18):
                    D[v] = d + w
                    P[v] = (u, c, ku, st)
                    heapq.heappush(q, (d + w, v))
        if b not in P:
            return None
        out = []
        u = b
        while u != a:
            p = P[u]
            out.append(p)
            u = p[0]
        return out[::-1]

    res = []
    for R in RUNS:
        print(R["a"], "->", R["b"])
        stops = [near(R["pa"])] + ([near(R["via"])] if "via" in R else []) + [near(R["pb"])]
        W = []
        for a, b in zip(stops, stops[1:]):
            w = way(a, b)
            if w is None:
                print("   no way")
                break
            W += w
        X = []
        for _, c, ku, st in W:
            for e in c:
                x, z = F.game(*F.LV2WGS.transform(e[0], e[1]))
                t = 2 if st < 0 else 1 if st > 0 else 0
                if not X or math.hypot(x - X[-1][0], z - X[-1][2]) > 0.5:
                    X.append([x, e[2] - F.LAKE, z, t])
        P = np.array(X)
        s = np.r_[0, np.cumsum(np.hypot(np.diff(P[:, 0]), np.diff(P[:, 2])))]
        t = np.arange(0, s[-1], 4.0)
        Q = [np.interp(t, s, P[:, i]) for i in range(3)]
        k = P[np.clip(np.searchsorted(s, t), 0, len(P) - 1), 3]
        print(
            f"   {s[-1] / 1000:.1f} km, {Q[1][0] + 372:.0f} -> {Q[1][-1] + 372:.0f} m, highest {Q[1].max() + 372:.0f}, steepest {np.max(-np.gradient(np.convolve(Q[1], np.ones(15) / 15, 'valid'), 4)):.0%}, tunnels {np.sum(k == 2) * 4} m, bridges {np.sum(k == 1) * 4} m, climbs {np.clip(np.diff(Q[1]), 0, None).sum():.0f} m"
        )
        res.append(
            dict(
                id=R["id"],
                a=R["a"],
                b=R["b"],
                x=[round(v, 1) for v in Q[0]],
                y=[round(v, 1) for v in Q[1]],
                z=[round(v, 1) for v in Q[2]],
                k="".join(str(int(v)) for v in k),
            )
        )
    json.dump(res, open("data/tracks.json", "w"), separators=(",", ":"), ensure_ascii=False)
    print(os.path.getsize("data/tracks.json") // 1024, "KB")


if __name__ == "__main__":
    main()
