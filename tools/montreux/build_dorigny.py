# Dorigny campus landmarks (EPFL + UNIL) for the game, true size, built on swissTLM3D footprints.
# Local axes: x east, y north, z up, origin = footprint centroid, so the game places them with no rotation.
#   blender -b -P build_dorigny.py      (python3.13 with bpy also works)
import json
import math
import os as _os
import sys

import bpy
from mathutils import Matrix

HERE = _os.path.dirname(_os.path.abspath(__file__))
sys.path.insert(0, HERE)
from lib import CUBE, ROOF, WALL, M, Part, box, cornice, hip, join, lathe, prism, reset

reset()
FP = json.load(open(_os.path.join(HERE, "dorigny_footprints.json")))
OUT = {}
BASE = -5.0  # walls reach below ground so slopes never show a gap


def ccw(poly):
    a = sum(
        poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
        for i in range(len(poly))
    )
    return poly if a > 0 else poly[::-1]


def extrude(P, poly, z0, z1, wall, roof, bay=4.0, st=3.6, wall_for=None, top=True):
    """Walls on every edge (material chosen per edge if wall_for is given) and a flat roof."""
    poly = ccw(poly)
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        if math.hypot(bx - ax, by - ay) < 0.05:
            continue
        nx, ny = (by - ay), -(bx - ax)
        l = math.hypot(nx, ny)
        nx /= l
        ny /= l
        m = wall_for(nx, ny) if wall_for else wall
        P.face([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], m, WALL(bay, st, 0.0))
    if top:
        P.face([(x, y, z1) for x, y in poly], roof, CUBE(6))


def parapet(P, poly, z, h, m, inset=0.4):
    """A low upstand around a flat roof, so it reads as a roof edge and not a cut-off box."""
    poly = ccw(poly)
    n = len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        P.face(
            [(bx, by, z), (ax, ay, z), (ax, ay, z + h), (bx, by, z + h)], m, CUBE(2)
        )  # inner face
    extrude(P, poly, z, z + h, m, m, top=False)


RND = __import__("random").Random(5)


def inside(poly, x, y):
    c = False
    for i in range(len(poly)):
        (ax, ay), (bx, by) = poly[i], poly[i - 1]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            c = not c
    return c


def edge_dist(poly, x, y):
    d = 1e9
    for i in range(len(poly)):
        (ax, ay), (bx, by) = poly[i], poly[i - 1]
        ex, ey = bx - ax, by - ay
        l2 = ex * ex + ey * ey or 1
        t = max(0, min(1, ((x - ax) * ex + (y - ay) * ey) / l2))
        d = min(d, math.hypot(x - ax - ex * t, y - ay - ey * t))
    return d


def roof_kit(P, poly, z, n):
    """Plant rooms, ventilation units and skylights scattered on a flat roof, kept 3 m in from the edge."""
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    k = 0
    tries = 0
    while k < n and tries < n * 40:
        tries += 1
        x = RND.uniform(min(xs), max(xs))
        y = RND.uniform(min(ys), max(ys))
        if not inside(poly, x, y) or edge_dist(poly, x, y) < 4:
            continue
        w, d, h = RND.uniform(2, 6), RND.uniform(2, 5), RND.uniform(1.2, 3.2)
        if RND.random() < 0.3:
            box(
                P, x - w / 2, x + w / 2, y - 0.9, y + 0.9, z, z + 0.6, M("glass"), CUBE(2)
            )  # skylight
        else:
            box(P, x - w / 2, x + w / 2, y - d / 2, y + d / 2, z, z + h, M("zinc"), CUBE(2))
        k += 1


def tree(P, x, y, z, h=8.0, r=3.0):
    prism(P, x, y, 0.22, z, z + h * 0.45, 7, M("bark"), CUBE(1))
    lathe(
        P,
        x,
        y,
        z + h * 0.35,
        [
            (0.01, 0),
            (r * 0.8, h * 0.12),
            (r, h * 0.3),
            (r * 0.85, h * 0.45),
            (r * 0.45, h * 0.6),
            (0.01, h * 0.66),
        ],
        10,
        M("leaf"),
        CUBE(2),
    )


def done(name, parts, rot=0.0):
    o = join([p.finish() for p in parts], name)
    if rot:
        o.data.transform(Matrix.Rotation(rot, 4, "Z"))
    OUT[name] = o
    return o


# 1 ---------------------------------------------------------------- Rolex Learning Center (SANAA, 2010): one undulating floor and roof, 14 patios
def rlc():
    P = Part("dor_rlc")
    WH = M("dor_white")
    GL = M("dor_rlc_glass")
    r = FP["rlc"]["rect"]
    hx, hy = r["L"] / 2, r["Wd"] / 2

    def f(x, y):  # the two "hills" of the floor; the roof follows 4.2 m above
        return (
            6.0
            * math.exp(
                -((x - 45) ** 2 / (2 * 30**2) + (y + 48) ** 2 / (2 * 14**2))
            )  # the arch over the south-east entrance
            + 4.0 * math.exp(-((x + 30) ** 2 / (2 * 26**2) + (y - 8) ** 2 / (2 * 18**2)))
        )  # the rise in the west half

    # the 14 patios, measured on swisstopo's aerial photo (centre x, y, radii), in metres from the middle of the building
    PAT = [
        (-50, 34, 10, 10),
        (-9, 44, 3.5, 3.5),
        (15, 35, 9, 7),
        (47, 37, 3.5, 3.5),
        (-58, 18, 3.5, 3.5),
        (-26, 8, 19, 11),
        (32, 6, 14, 9.5),
        (50, 12, 3.5, 3.5),
        (-46, -16, 11, 9.5),
        (4, -18, 4.5, 4.5),
        (-75, -26, 5, 6),
        (52, -38, 21, 21),
        (-36, -45, 9, 9),
        (3, -46, 12, 5),
    ]
    inp = lambda x, y: any(((x - a) / rx) ** 2 + ((y - b) / ry) ** 2 < 1 for a, b, rx, ry in PAT)
    s = 1.5
    nx, ny = int(2 * hx / s), int(2 * hy / s)
    X = lambda i: -hx + i * s
    Y = lambda j: -hy + j * s
    on = [[not inp(X(i) + s / 2, Y(j) + s / 2) for j in range(ny)] for i in range(nx)]
    T = 4.2
    for i in range(nx):
        for j in range(ny):
            if not on[i][j]:
                continue
            c = [(X(i), Y(j)), (X(i + 1), Y(j)), (X(i + 1), Y(j + 1)), (X(i), Y(j + 1))]
            P.face([(x, y, f(x, y) + T + 0.5) for x, y in c], WH, CUBE(4))  # roof
            if f(X(i) + s / 2, Y(j) + s / 2) > 0.35:
                P.face(
                    [(x, y, f(x, y) - 0.7) for x, y in c[::-1]], WH, CUBE(4)
                )  # underside of a raised floor
            # edges: glass between floor and roof, white slab edges above and below
            for di, dj, a, b in (
                (1, 0, c[1], c[2]),
                (-1, 0, c[3], c[0]),
                (0, 1, c[2], c[3]),
                (0, -1, c[0], c[1]),
            ):
                ii, jj = i + di, j + dj
                if 0 <= ii < nx and 0 <= jj < ny and on[ii][jj]:
                    continue
                fa, fb = f(*a), f(*b)
                P.face(
                    [
                        (a[0], a[1], fa),
                        (b[0], b[1], fb),
                        (b[0], b[1], fb + T),
                        (a[0], a[1], fa + T),
                    ],
                    GL,
                    WALL(4.8, T, 0.0),
                )
                P.face(
                    [
                        (a[0], a[1], fa + T),
                        (b[0], b[1], fb + T),
                        (b[0], b[1], fb + T + 0.5),
                        (a[0], a[1], fa + T + 0.5),
                    ],
                    WH,
                    CUBE(2),
                )
                lo = BASE if fa < 0.35 else fa - 0.7
                P.face(
                    [
                        (a[0], a[1], lo),
                        (b[0], b[1], (BASE if fb < 0.35 else fb - 0.7)),
                        (b[0], b[1], fb),
                        (a[0], a[1], fa),
                    ],
                    WH,
                    CUBE(2),
                )
    # the patios: lawn at ground level and trees in the larger ones
    for a, b, rx, ry in PAT:
        ring = [
            (a + rx * math.cos(t * math.pi / 12), b + ry * math.sin(t * math.pi / 12), 0.06)
            for t in range(24)
        ]
        P.face(ring, M("grass"), CUBE(4))
        for _ in range(int(rx * ry / 45)):
            t = RND.uniform(0, 6.283)
            q = math.sqrt(RND.random()) * 0.6
            tree(
                P,
                a + rx * q * math.cos(t),
                b + ry * q * math.sin(t),
                0,
                RND.uniform(6, 10),
                RND.uniform(2, 3.2),
            )
    # slender columns under the raised parts
    for x in range(-80, 81, 9):
        for y in range(-58, 59, 9):
            if f(x, y) > 1.2 and not inp(x, y):
                prism(P, x, y, 0.18, 0, f(x, y) - 0.7, 8, WH, CUBE(1))
    done("dor_rlc", [P], rot=r["ang"])


# 2 ---------------------------------------------------------------- ArtLab / EPFL Pavilions (Kengo Kuma, 2016): 235 m slate roof over three glass pavilions
def artlab():
    P = Part("dor_artlab")
    SL = M("roof_slate")
    TB = M("dor_timber")
    GL = M("dor_artlab_glass")
    ax = FP["artlab"]["axis"]
    ux, uy = ax["ux"], ax["uy"]
    ex, ey = uy, -ux
    W_ = lambda u, v, z: (ax["cx"] + ux * u + ex * v, ax["cy"] + uy * u + ey * v, z)
    st = ax["st"]

    def prof(v0, v1):  # roof section: low on the west where it folds down, eaves on the east
        ridge = v0 + (v1 - v0) * 0.38
        return [(v0 - 0.4, 2.2), (ridge, 6.6), (v1 + 1.2, 3.4)]

    for (u0, a0, b0), (u1, a1, b1) in zip(st, st[1:]):
        p0, p1 = prof(a0, b0), prof(a1, b1)
        for k in range(2):
            (va, za), (vb, zb) = p0[k], p0[k + 1]
            (vc, zc), (vd, zd) = p1[k], p1[k + 1]
            P.face(
                [W_(u0, va, za), W_(u0, vb, zb), W_(u1, vd, zd), W_(u1, vc, zc)][::-1], SL, ROOF(4)
            )
            P.face(
                [
                    W_(u0, va, za - 0.35),
                    W_(u0, vb, zb - 0.35),
                    W_(u1, vd, zd - 0.35),
                    W_(u1, vc, zc - 0.35),
                ],
                TB,
                CUBE(3),
            )
        (va, za), (vc, zc) = p0[0], p1[0]
        P.face(
            [W_(u0, va, za - 0.35), W_(u1, vc, zc - 0.35), W_(u1, vc, zc), W_(u0, va, za)],
            TB,
            CUBE(1),
        )
        (va, za), (vc, zc) = p0[2], p1[2]
        P.face(
            [W_(u0, va, za), W_(u1, vc, zc), W_(u1, vc, zc - 0.35), W_(u0, va, za - 0.35)],
            TB,
            CUBE(1),
        )
    for u0, u1 in (
        (-108, -52),
        (-36, 28),
        (44, 104),
    ):  # the three pavilions: glass boxes under the roof
        sts = [s for s in st if u0 <= s[0] <= u1]
        v0 = max(s[1] for s in sts) + 1.0
        v1 = min(s[2] for s in sts) - 1.0
        if v1 - v0 < 3:
            v0, v1 = v0 - 1.5, v0 + 3
        c = [W_(u0, v0, 0)[:2], W_(u1, v0, 0)[:2], W_(u1, v1, 0)[:2], W_(u0, v1, 0)[:2]]
        extrude(P, [list(p) for p in c], BASE, 3.1, GL, TB, bay=2.4, st=3.1)
    for s in st[::5]:  # timber posts carrying the eaves
        for v in (s[1] + 0.2, s[2] + 0.6):
            x, y, _ = W_(s[0], v, 0)
            prism(P, x, y, 0.12, 0, 3.0, 6, TB, CUBE(1))
    done("dor_artlab", [P])


# 3 ---------------------------------------------------------------- SwissTech Convention Center (Richter Dahl Rocha, 2014): dark curtain wall, dye-solar west face
def stcc():
    P = Part("dor_stcc")
    poly = FP["stcc"]["polys"][0]
    extrude(
        P,
        poly,
        BASE,
        17,
        M("dor_stcc"),
        M("dor_roof"),
        bay=6,
        st=4.4,
        wall_for=lambda nx, ny: M("dor_gratzel") if nx < -0.6 else M("dor_stcc"),
    )
    parapet(P, poly, 17, 0.8, M("zinc"))
    roof_kit(P, ccw(poly), 17, 14)
    # the tilted auditorium roof over the north-west wing
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1 = min(xs) + 4, min(xs) + 70
    y0, y1 = max(ys) - 70, max(ys) - 4
    P.face([(x0, y0, 17.6), (x1, y0, 17.6), (x1, y1, 26), (x0, y1, 26)], M("zinc"), CUBE(4))
    for a, b in (((x0, y0), (x0, y1)), ((x1, y1), (x1, y0))):
        za, zb = (
            (17.6 + (26 - 17.6) * (a[1] - y0) / (y1 - y0)),
            (17.6 + (26 - 17.6) * (b[1] - y0) / (y1 - y0)),
        )
        P.face(
            [(a[0], a[1], 17), (b[0], b[1], 17), (b[0], b[1], zb), (a[0], a[1], za)],
            M("dor_stcc"),
            WALL(6, 4.4),
        )
    P.face([(x1, y1, 17), (x0, y1, 17), (x0, y1, 26), (x1, y1, 26)], M("dor_stcc"), WALL(6, 4.4))
    done("dor_stcc", [P])


# 4 ---------------------------------------------------------------- Vortex (Dürig + Itten+Brechbühl, 2019): 137 m ring rising in one spiral of nine storeys
def vortex():
    P = Part("dor_vortex")
    OUTM = M("dor_vortex_out")
    INM = M("dor_vortex_in")
    PV = M("dor_pv")
    Ro, Ri, n = 68.4, 41.0, 120
    top = lambda k: 24 + 3.0 * k / n
    pt = lambda r, k: (r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n))
    for k in range(n):
        a, b = pt(Ro, k), pt(Ro, k + 1)
        ia, ib = pt(Ri, k), pt(Ri, k + 1)
        za, zb = top(k), top(k + 1)
        P.face(
            [(a[0], a[1], BASE), (b[0], b[1], BASE), (b[0], b[1], zb), (a[0], a[1], za)],
            OUTM,
            WALL(3.6, 3.0, 0.0),
        )
        P.face(
            [(ib[0], ib[1], BASE), (ia[0], ia[1], BASE), (ia[0], ia[1], za), (ib[0], ib[1], zb)],
            INM,
            WALL(3.6, 3.0, 0.0),
        )
        P.face(
            [(a[0], a[1], za), (b[0], b[1], zb), (ib[0], ib[1], zb), (ia[0], ia[1], za)][::-1][
                ::-1
            ],
            PV,
            CUBE(8),
        )
    a, ia = pt(Ro, 0), pt(Ri, 0)  # the spiral's step
    P.face(
        [(a[0], a[1], 24), (ia[0], ia[1], 24), (ia[0], ia[1], 27), (a[0], a[1], 27)],
        OUTM,
        WALL(3.6, 3.0, 0.0),
    )
    P.face(
        [(ia[0], ia[1], 24), (a[0], a[1], 24), (a[0], a[1], 27), (ia[0], ia[1], 27)],
        OUTM,
        WALL(3.6, 3.0, 0.0),
    )
    # courtyard lawn, a few trees, and the two curved footbridges that lead south towards the campus
    prism(P, 0, 0, Ri - 0.2, -0.1, 0.05, 48, M("grass"), CUBE(4))
    for _ in range(14):
        t = RND.uniform(0, 6.283)
        q = RND.uniform(0, Ri - 8)
        tree(P, q * math.cos(t), q * math.sin(t), 0, RND.uniform(7, 11), RND.uniform(2.5, 3.5))
    for side in (-1, 1):
        pts = []
        for k in range(25):
            t = k / 24
            x = side * (4 + 9 * math.sin(t * math.pi))
            y = -Ro + 1 - 70 * t
            pts.append((x, y, 6.5 - 5.5 * t))
        for (x0, y0, z0), (x1, y1, z1) in zip(pts, pts[1:]):
            for dz, m in ((0, M("concrete")),):
                P.face(
                    [
                        (x0 - 1.4, y0, z0),
                        (x1 - 1.4, y1, z1),
                        (x1 + 1.4, y1, z1),
                        (x0 + 1.4, y0, z0),
                    ][::-1],
                    m,
                    CUBE(2),
                )
                P.face(
                    [
                        (x0 - 1.4, y0, z0 - 0.6),
                        (x0 + 1.4, y0, z0 - 0.6),
                        (x1 + 1.4, y1, z1 - 0.6),
                        (x1 - 1.4, y1, z1 - 0.6),
                    ][::-1],
                    m,
                    CUBE(2),
                )
                for sx in (-1.4, 1.4):
                    P.face(
                        [
                            (x0 + sx, y0, z0 - 0.6),
                            (x1 + sx, y1, z1 - 0.6),
                            (x1 + sx, y1, z1 + 1.1),
                            (x0 + sx, y0, z0 + 1.1),
                        ],
                        M("glass"),
                        CUBE(2),
                    )
        for x, y, z in pts[4:-2:5]:
            prism(P, x, y, 0.35, 0, z - 0.6, 8, M("concrete"), CUBE(1))
    done("dor_vortex", [P])


# 5..11 ------------------------------------------------------------- UNIL buildings and the château, on their real outlines
def simple(name, poly, h, wall, bay=4.2, st=3.6, roof="dor_roof", par=True):
    P = Part(name)
    extrude(P, poly, BASE, h, M(wall), M(roof), bay=bay, st=st)
    if par:
        parapet(P, poly, h, 0.7, M("concrete"))
    if roof != "dor_greenroof":
        roof_kit(
            P,
            ccw(poly),
            h,
            max(
                3,
                int(
                    abs(
                        sum(
                            poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1]
                            for i in range(len(poly))
                        )
                    )
                    / 2
                    / 600
                ),
            ),
        )
    return P


def unitheque():
    v = FP["unitheque"]
    P = simple("dor_unitheque", v["main"], 13.5, "dor_unil", st=3.4)
    for t in v["thin"]:  # the curved covered walkways: a thin roof on posts
        extrude(P, t, 3.6, 4.1, M("concrete"), M("dor_roof"), bay=4, st=0.5)
        for x, y in t[::6]:
            prism(P, x, y, 0.15, 0, 3.6, 6, M("concrete"), CUBE(1))
    done("dor_unitheque", [P])


def amphimax():
    v = FP["amphimax"]
    P = simple("dor_amphimax", v["polys"][0], 17.5, "dor_amphimax", bay=5, st=5.8, par=False)
    xs = [p[0] for p in v["polys"][0]]
    ys = [p[1] for p in v["polys"][0]]
    box(
        P,
        min(xs) - 2.5,
        max(xs) + 2.5,
        min(ys) - 2.5,
        max(ys) + 2.5,
        17.5,
        18.8,
        M("concrete"),
        CUBE(3),
        bottom=True,
    )  # overhanging roof plate
    done("dor_amphimax", [P])


def chateau():
    v = FP["chateau"]
    r = v["rect"]
    L, Wd = r["L"], r["Wd"]
    P = Part("dor_chateau")
    box(
        P,
        -L / 2,
        L / 2,
        -Wd / 2,
        Wd / 2,
        BASE,
        9.2,
        M("dor_chateau"),
        WALL(L / 5, 4.4, 0.0),
        top=False,
    )
    cornice(P, -L / 2, L / 2, -Wd / 2, Wd / 2, 9.2, out=0.45, h=0.5, m=M("trim_w"))
    hip(
        P,
        -L / 2 - 0.5,
        L / 2 + 0.5,
        -Wd / 2 - 0.5,
        Wd / 2 + 0.5,
        9.7,
        6.5,
        M("roof_tile_old"),
        ROOF(3),
        over=0.2,
    )
    for sx in (-1, 1):
        box(
            P, sx * L / 4 - 0.6, sx * L / 4 + 0.6, -0.6, 0.6, 13, 17.5, M("plaster_w"), CUBE(1)
        )  # chimneys
    done("dor_chateau", [P], rot=r["ang"])


def unil_rest():
    for name, h, tex in (
        ("anthropole", 16, "dor_unil2"),
        ("internef", 14, "dor_unil"),
        ("amphipole", 14.5, "dor_unil3"),
    ):
        done("dor_" + name, [simple("dor_" + name, FP[name]["polys"][0], h, tex, st=3.5)])
    v = FP["geopolis"]
    P = simple(
        "dor_geopolis", v["polys"][0], 19.5, "dor_geopolis", bay=3, st=3.9, roof="dor_greenroof"
    )
    done("dor_geopolis", [P])


rlc()
artlab()
stcc()
vortex()
unitheque()
amphimax()
chateau()
unil_rest()
tot = 0
for n, o in OUT.items():
    tot += len(o.data.polygons)
    print(f"{n:16s} {len(o.data.polygons):6d} faces")
print("total", tot)
bpy.ops.wm.save_as_mainfile(filepath=_os.path.join(HERE, "dorigny.blend"))
