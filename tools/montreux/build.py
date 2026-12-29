# Montreux: landmarks, town variants, old town and quay props. Run: python3.13 build.py
import math
import sys

import bpy

sys.path.insert(0, ".")
from lib import (
    CUBE,
    ROOF,
    WALL,
    M,
    Part,
    box,
    cornice,
    gable,
    hip,
    join,
    lathe,
    mansard,
    prism,
    reset,
)

reset()
OUT = {}


def finish(parts, name):
    obs = [p.finish() for p in parts]
    o = join(obs, name)
    OUT[name] = o
    return o


# =============================================================== Montreux Palace (1906)
def palace():
    P = Part("palace")
    G = 4.8
    S = 3.6
    NF = 5
    TOP = G + NF * S  # 22.8 m eaves
    fac, gnd, roof = M("fac_palace"), M("fac_eden"), M("roof_slate")

    def wing(x0, x1, y0, y1, top, bay=3.7):
        box(P, x0, x1, y0, y1, -8, 0, M("stone_quay"), CUBE(3), top=False)  # plinth into the slope
        box(P, x0, x1, y0, y1, 0, G, gnd, WALL(bay, G, 0), top=False)
        box(P, x0, x1, y0, y1, G, top, fac, WALL(bay, S, G), top=False)
        cornice(P, x0, x1, y0, y1, G - 0.2, 0.25, 0.4)
        cornice(P, x0, x1, y0, y1, top, 0.7, 0.8)
        for k in range(1, int((top - G) / S)):
            if k % 2 == 0:
                cornice(P, x0, x1, y0, y1, G + k * S - 0.1, 0.12, 0.2, M("trim_w"))

    # main body
    wing(-60, 60, -9, 9, TOP)
    mansard(
        P,
        -60.7,
        60.7,
        -9.7,
        9.7,
        TOP + 0.8,
        4.6,
        2.2,
        2.4,
        roof,
        M("zinc"),
        ROOF(3),
        dorm=fac,
        dormm=M("zinc"),
        bay=3.7,
    )
    # central pavilion (one storey higher, projecting) with tall mansard and lantern
    wing(-15, 15, -13, 9.5, TOP + S)
    mansard(
        P,
        -15.7,
        15.7,
        -13.7,
        10.2,
        TOP + S + 0.8,
        7.5,
        3.2,
        2.5,
        roof,
        M("zinc"),
        ROOF(3),
        dorm=fac,
        dormm=M("zinc"),
        bay=4.2,
    )
    z = TOP + S + 0.8 + 10
    lathe(
        P,
        0,
        -1.7,
        z,
        [
            (2.6, 0),
            (2.6, 2.6),
            (2.9, 2.6),
            (2.0, 4.2),
            (1.0, 5.3),
            (0.25, 6.4),
            (0.05, 7.6),
            (0, 8.3),
        ],
        12,
        M("copper"),
        ROOF(1.5),
    )
    prism(P, 0, -1.7, 2.4, z - 0.1, z + 2.5, 12, M("glass"), CUBE(1), top=False)
    # end pavilions with imperial (square, curved) domes
    for sx in (-1, 1):
        cx = sx * 60
        wing(cx - 10, cx + 10, -12, 10, TOP + S)
        z0 = TOP + S + 0.8
        box(P, cx - 10.7, cx + 10.7, -12.7, 10.7, z0 - 0.1, z0 + 0.1, M("trim"), CUBE(2))
        lathe(
            P,
            cx,
            -1,
            z0,
            [
                (15.6, 0),
                (15.2, 3.5),
                (13.5, 7),
                (10, 10),
                (5.5, 12),
                (2.2, 12.9),
                (1.2, 13.2),
                (1.2, 15.5),
                (0, 17),
            ],
            4,
            roof,
            ROOF(3),
            rot=math.pi / 4,
        )
        lathe(P, cx, -1, z0 + 15.5, [(1.3, 0), (1.3, 0.3), (0, 2.4)], 8, M("copper"), ROOF(1))
    # lakeside terrace with balustrade + glass veranda on the ground floor
    box(P, -66, 66, -34, -9, -3, 0.2, M("pave"), CUBE(3), top=True)
    box(P, -66, 66, -34.4, -33.6, 0.2, 1.2, M("trim"), CUBE(1.2))
    box(P, -66, -65.2, -34, -9, 0.2, 1.2, M("trim"), CUBE(1.2))
    box(P, 65.2, 66, -34, -9, 0.2, 1.2, M("trim"), CUBE(1.2))
    box(P, -40, 40, -16, -9, 0, 4.2, M("glass"), CUBE(2), top=False, sides=(1, 0, 0, 0))
    box(P, -40.3, 40.3, -16.3, -9, 4.2, 4.6, M("zinc"), CUBE(2), bottom=True)
    box(P, -40, -39.6, -16, -9, 0, 4.2, M("iron"), CUBE(1))
    box(P, 39.6, 40, -16, -9, 0, 4.2, M("iron"), CUBE(1))
    for k in range(-10, 11):
        box(P, k * 4 - 0.15, k * 4 + 0.15, -16.2, -15.8, 0, 4.2, M("iron"), CUBE(1), top=False)
    # balcony slabs on the 2nd and 4th floors
    for f in (2, 4):
        zz = G + (f - 1) * S - 0.05
        for x0, x1 in ((-58, -16), (16, 58)):
            box(P, x0, x1, -10.3, -9, zz, zz + 0.25, M("trim_w"), CUBE(2), bottom=True)
            box(
                P,
                x0,
                x1,
                -10.35,
                -10.25,
                zz + 0.25,
                zz + 1.2,
                M("iron"),
                CUBE(1),
                top=False,
                sides=(1, 0, 0, 0),
            )
    return finish([P], "palace")


# =============================================================== Grand Hôtel Suisse Majestic (1870)
def majestic():
    P = Part("majestic")
    G = 4.5
    S = 3.4
    TOP = G + 6 * S
    fac, gnd = M("fac_majestic"), M("fac_shop")
    box(P, -36, 36, -8, 8, -8, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -36, 36, -8, 8, 0, G, gnd, WALL(4.5, G, 0), top=False)
    box(P, -36, 36, -8, 8, G, TOP, fac, WALL(3.6, S, G), top=False)
    cornice(P, -36, 36, -8, 8, G - 0.2, 0.25, 0.4)
    cornice(P, -36, 36, -8, 8, TOP, 0.6, 0.7)
    mansard(
        P,
        -36.6,
        36.6,
        -8.6,
        8.6,
        TOP + 0.7,
        4,
        1.9,
        2,
        M("roof_slate"),
        M("zinc"),
        ROOF(3),
        dorm=fac,
        dormm=M("zinc"),
        bay=3.6,
    )
    for cx in (-30, 30):  # corner risalits with little domes
        box(P, cx - 6, cx + 6, -9.5, 8, TOP, TOP + S, fac, WALL(3.6, S, TOP), top=False)
        cornice(P, cx - 6, cx + 6, -9.5, 8, TOP + S, 0.5, 0.6)
        lathe(
            P,
            cx,
            -0.75,
            TOP + S + 0.6,
            [(8.4, 0), (7.6, 2.4), (5.6, 4.2), (2.8, 5.4), (1, 6), (0, 7.6)],
            4,
            M("roof_slate"),
            ROOF(3),
            rot=math.pi / 4,
        )
        box(P, cx - 6, cx + 6, -9.5, -8, 0, TOP, fac, WALL(3.6, S, G), top=False)
    for k in range(-7, 8):  # yellow awnings over the ground floor
        x = k * 4.5
        P.face(
            [(x - 1.8, -8, 3.9), (x + 1.8, -8, 3.9), (x + 1.8, -9.6, 3.0), (x - 1.8, -9.6, 3.0)],
            M("awning"),
            CUBE(2),
        )
    for f in range(1, 6):
        zz = G + f * S - 0.05
        box(P, -34, 34, -8.9, -8, zz, zz + 0.2, M("trim_w"), CUBE(2), bottom=True)
        box(
            P,
            -34,
            34,
            -8.95,
            -8.85,
            zz + 0.2,
            zz + 1.1,
            M("iron"),
            CUBE(1),
            top=False,
            sides=(1, 0, 0, 0),
        )
    return finish([P], "majestic")


# =============================================================== Eden Palace au Lac (1894/1906)
def eden():
    P = Part("eden")
    G = 4.5
    S = 3.6
    TOP = G + 4 * S
    box(P, -24, 24, -8, 8, -8, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -24, 24, -8, 8, 0, G, M("fac_eden"), WALL(4, G, 0), top=False)
    box(P, -24, 24, -8, 8, G, TOP, M("fac_eden"), WALL(4, S, G), top=False)
    cornice(P, -24, 24, -8, 8, G - 0.2, 0.3, 0.4)
    cornice(P, -24, 24, -8, 8, TOP, 0.7, 0.9)
    hip(P, -24.7, 24.7, -8.7, 8.7, TOP + 0.9, 6, M("roof_slate"), ROOF(3), over=0)
    box(P, -8, 8, -9.5, -8, 0, TOP, M("fac_eden"), WALL(4, S, G), top=False)  # central avant-corps
    P.face(
        [(-8.8, -9.9, TOP + 0.9), (8.8, -9.9, TOP + 0.9), (0, -9.9, TOP + 5.2)], M("trim"), CUBE(2)
    )  # pediment
    P.face(
        [(-8.8, -9.9, TOP + 0.9), (0, -9.9, TOP + 5.2), (0, -6, TOP + 5.2), (-8.8, -6, TOP + 0.9)],
        M("roof_slate"),
        ROOF(2),
    )
    P.face(
        [(0, -9.9, TOP + 5.2), (8.8, -9.9, TOP + 0.9), (8.8, -6, TOP + 0.9), (0, -6, TOP + 5.2)],
        M("roof_slate"),
        ROOF(2),
    )
    box(P, -30, 30, -26, -8, -2, 0.2, M("pave"), CUBE(3))  # garden terrace
    for x in range(-26, 27, 6):
        box(P, x - 2, x + 2, -22, -12, 0.2, 0.5, M("grass"), CUBE(2))
    return finish([P], "eden")


# =============================================================== Casino (rebuilt 1975)
def casino():
    P = Part("casino")
    box(P, -40, 40, -18, 18, -4, 0, M("concrete"), CUBE(3), top=False)
    box(P, -40, 40, -18, 18, 0, 9, M("fac_casino"), WALL(5, 4.5, 0), top=False)
    box(P, -41, 41, -19, 19, 9, 10, M("plaster_w"), CUBE(2), bottom=True)
    box(P, -28, 28, -10, 14, 10, 15, M("fac_casino"), WALL(5, 5, 10), top=False)
    box(P, -29, 29, -11, 15, 15, 15.8, M("plaster_w"), CUBE(2), bottom=True)
    box(P, 16, 32, -4, 12, 15.8, 22, M("fac_modern"), WALL(4, 3.1, 15.8), top=False)
    box(P, 15.5, 32.5, -4.5, 12.5, 22, 22.6, M("plaster_w"), CUBE(2), bottom=True)
    box(P, -48, 48, -40, -18, -2, 0.15, M("pave"), CUBE(3))  # lakeside forecourt
    for x in (-36, -12, 12, 36):
        box(P, x - 7, x + 7, -34, -24, 0.15, 0.45, M("grass"), CUBE(2))
    return finish([P], "casino")


# =============================================================== Marché couvert (1891-92, cast iron)
def market():
    P = Part("market")
    box(P, -28, 28, -12, 20, -0.6, 0.15, M("pave"), CUBE(3))

    def hall(x0, x1, y0, y1, along_x):
        for ax, ay, bx, by in (
            (x0, y0, x1, y0),
            (x1, y0, x1, y1),
            (x1, y1, x0, y1),
            (x0, y1, x0, y0),
        ):
            L = math.hypot(bx - ax, by - ay)
            n = max(1, round(L / 4))
            for k in range(n + 1):
                x = ax + (bx - ax) * k / n
                y = ay + (by - ay) * k / n
                prism(P, x, y, 0.16, 0.15, 5.6, 8, M("iron"), CUBE(1), top=False)
                prism(P, x, y, 0.32, 0.15, 0.7, 8, M("iron"), CUBE(1))
            box(
                P,
                min(ax, bx) - 0.15,
                max(ax, bx) + 0.15,
                min(ay, by) - 0.15,
                max(ay, by) + 0.15,
                5.4,
                6.1,
                M("iron"),
                CUBE(1),
                bottom=True,
            )  # lattice girder
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # lower lean-to roof, glazed clerestory, upper gable roof
        i = 3.2
        for a, b in (
            (
                ((x0 - 0.8, y0 - 0.8), (x1 + 0.8, y0 - 0.8)),
                ((x1 + 0.8, y1 + 0.8), (x0 - 0.8, y1 + 0.8)),
            )
            if along_x
            else (
                ((x1 + 0.8, y0 - 0.8), (x1 + 0.8, y1 + 0.8)),
                ((x0 - 0.8, y1 + 0.8), (x0 - 0.8, y0 - 0.8)),
            )
        ):
            if along_x:
                s = 1 if a[1] < cy else -1
                P.face(
                    [
                        (a[0], a[1], 6.1),
                        (b[0], b[1], 6.1),
                        (b[0], b[1] + s * (i + 0.8), 7.6),
                        (a[0], a[1] + s * (i + 0.8), 7.6),
                    ],
                    M("zinc"),
                    ROOF(2),
                )
            else:
                s = -1 if a[0] > cx else 1
                P.face(
                    [
                        (a[0], a[1], 6.1),
                        (b[0], b[1], 6.1),
                        (b[0] + s * (i + 0.8), b[1], 7.6),
                        (a[0] + s * (i + 0.8), a[1], 7.6),
                    ],
                    M("zinc"),
                    ROOF(2),
                )
        if along_x:
            box(P, x0, x1, y0 + i, y1 - i, 7.6, 9.2, M("glass"), CUBE(2), top=False)
            gable(
                P,
                x0,
                x1,
                y0 + i,
                y1 - i,
                9.2,
                3.0,
                M("zinc"),
                M("glass"),
                CUBE(2),
                ROOF(2),
                over=0.6,
                along_x=True,
            )
        else:
            box(P, x0 + i, x1 - i, y0, y1, 7.6, 9.2, M("glass"), CUBE(2), top=False)
            gable(
                P,
                x0 + i,
                x1 - i,
                y0,
                y1,
                9.2,
                3.0,
                M("zinc"),
                M("glass"),
                CUBE(2),
                ROOF(2),
                over=0.6,
                along_x=False,
            )

    hall(-24, 24, -8, 8, True)
    hall(-8, 8, -8, 16, False)
    for x, y in ((-24, -8), (24, -8), (-24, 8), (24, 8)):
        box(P, x - 0.9, x + 0.9, y - 0.9, y + 0.9, 0.15, 6.1, M("stone_church"), CUBE(1.5))
    return finish([P], "market")


# =============================================================== bronze figure on a plinth (generic, no likeness)
def statue():
    P = Part("statue")
    box(P, -2.2, 2.2, -2.2, 2.2, 0, 0.5, M("stone_quay"), CUBE(1.5))
    box(P, -1.4, 1.4, -1.4, 1.4, 0.5, 2.6, M("stone_church"), CUBE(1.5))
    box(P, -1.6, 1.6, -1.6, 1.6, 2.6, 2.8, M("stone_quay"), CUBE(1.5))
    B = M("bronze")
    z = 2.8
    for sx in (-0.22, 0.22):
        lathe(
            P,
            sx,
            0,
            z,
            [(0.17, 0), (0.16, 0.5), (0.15, 0.9), (0.17, 1.3), (0.2, 1.5)],
            8,
            B,
            CUBE(0.5),
        )
    lathe(
        P,
        0,
        0,
        z + 1.45,
        [(0.42, 0), (0.38, 0.5), (0.46, 1.0), (0.5, 1.2), (0.2, 1.35), (0.1, 1.45)],
        10,
        B,
        CUBE(0.5),
    )
    lathe(
        P,
        0,
        0,
        z + 2.85,
        [(0.001, 0), (0.14, 0.05), (0.17, 0.2), (0.15, 0.32), (0.001, 0.4)],
        10,
        B,
        CUBE(0.5),
    )
    for sx in (-1, 1):
        a = [(sx * 0.5, 0, z + 2.55), (sx * 0.62, 0, z + 2.05), (sx * 0.66, -0.08, z + 1.6)]
        for p0, p1 in zip(a, a[1:]):
            x0, y0, z0 = p0
            x1, y1, z1 = p1
            for k in range(6):
                t0, t1 = 2 * math.pi * k / 6, 2 * math.pi * (k + 1) / 6
                c = lambda x, y, zz, t: (x + 0.09 * math.cos(t), y + 0.09 * math.sin(t), zz)
                P.face(
                    [c(x0, y0, z0, t0), c(x0, y0, z0, t1), c(x1, y1, z1, t1), c(x1, y1, z1, t0)],
                    B,
                    CUBE(0.5),
                )
    return finish([P], "statue")


# =============================================================== Temple Saint-Vincent (15th c. Gothic) on its tuff outcrop
def church():
    P = Part("church")
    ST = M("stone_church")
    RF = M("roof_tile_old")
    box(
        P, -30, 22, -14, 13, -14, 0, M("stone_quay"), CUBE(3), top=False
    )  # terrace wall on the rock
    box(P, -30, 22, -14, 13, -0.3, 0, M("pave"), CUBE(3))
    box(P, -30.3, 22.3, -14.3, -13.7, 0, 1.1, ST, CUBE(1.5))
    box(P, -14, 12, -6.5, 6.5, -1, 11, ST, CUBE(3), top=False)  # nave
    gable(P, -14, 12, -6.5, 6.5, 11, 8.5, RF, ST, CUBE(3), ROOF(3), over=0.7, along_x=True)
    for x in range(-11, 12, 5):  # buttresses + pointed windows
        for s in (-1, 1):
            y0, y1 = (-7.6, -6.5) if s < 0 else (6.5, 7.6)
            box(P, x - 0.6, x + 0.6, y0, y1, -1, 8.5, ST, CUBE(2))
            P.face(
                [
                    (x - 0.6, y0 if s < 0 else y1, 8.5),
                    (x + 0.6, y0 if s < 0 else y1, 8.5),
                    (x + 0.6, -6.5 * -s if False else (-6.5 if s < 0 else 6.5), 10.2),
                    (x - 0.6, (-6.5 if s < 0 else 6.5), 10.2),
                ],
                ST,
                CUBE(2),
            )
            wx = x + 2.5
            if wx < 11:
                yy = -6.52 if s < 0 else 6.52
                pts = [
                    (wx - 0.9, yy, 3.2),
                    (wx + 0.9, yy, 3.2),
                    (wx + 0.9, yy, 7.6),
                    (wx, yy, 9.0),
                    (wx - 0.9, yy, 7.6),
                ]
                P.face(pts if s < 0 else pts[::-1], M("glass"), CUBE(2))
    # polygonal apse (5/8) at the east end
    r = 6.5
    cx = 12
    pts = [
        (
            cx + r * math.cos(-math.pi / 2 + math.pi * k / 4),
            r * math.sin(-math.pi / 2 + math.pi * k / 4),
        )
        for k in range(5)
    ]
    for a, b in zip(pts, pts[1:]):
        P.face(
            [(a[0], a[1], -1), (b[0], b[1], -1), (b[0], b[1], 11), (a[0], a[1], 11)], ST, CUBE(3)
        )
    for a, b in zip(pts, pts[1:]):
        P.face(
            [
                (a[0] + (a[0] - cx) * 0.1, a[1] * 1.1, 11),
                (b[0] + (b[0] - cx) * 0.1, b[1] * 1.1, 11),
                (cx, 0, 19.5),
            ],
            RF,
            ROOF(3),
        )
    # west tower with octagonal spire and corner pinnacles
    box(P, -22, -14, -4, 4, -1, 30, ST, CUBE(3), top=False)
    cornice(P, -22, -14, -4, 4, 30, 0.3, 0.5, ST)
    for wz in (18, 25):
        for pp in (
            [
                (-18.6, -4.02, wz),
                (-17.4, -4.02, wz),
                (-17.4, -4.02, wz + 3),
                (-18, -4.02, wz + 3.8),
                (-18.6, -4.02, wz + 3),
            ],
        ):
            P.face(pp, M("glass"), CUBE(2))
    lathe(
        P,
        -18,
        0,
        30.5,
        [(4.6, 0), (3.6, 1.6), (2.2, 6), (1.1, 11), (0.35, 15), (0, 16.5)],
        8,
        RF,
        ROOF(2.5),
        rot=math.pi / 8,
    )
    for sx, sy in ((-21.5, -3.5), (-14.5, -3.5), (-21.5, 3.5), (-14.5, 3.5)):
        lathe(P, sx, sy, 30.5, [(0.6, 0), (0.6, 1.2), (0, 4)], 6, RF, ROOF(1))
    lathe(P, -18, 0, 47, [(0.05, 0), (0.05, 1.6), (0, 1.7)], 4, M("gold"), CUBE(1))
    return finish([P], "church")


# =============================================================== town variants (instanced in the game)
def house(
    name,
    w,
    d,
    floors,
    fac,
    roof,
    kind="hip",
    G=None,
    gnd=None,
    S=3.2,
    bay=3.4,
    rmat="roof_tile",
    top_m=None,
):
    P = Part(name)
    G = G or S
    gnd = gnd or fac
    TOP = G + (floors - 1) * S
    box(P, -w / 2, w / 2, -d / 2, d / 2, -10, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -w / 2, w / 2, -d / 2, d / 2, 0, G, M(gnd), WALL(bay, G, 0), top=False)
    if floors > 1:
        box(P, -w / 2, w / 2, -d / 2, d / 2, G, TOP, M(fac), WALL(bay, S, G), top=False)
    if kind == "flat":
        box(
            P,
            -w / 2 - 0.3,
            w / 2 + 0.3,
            -d / 2 - 0.3,
            d / 2 + 0.3,
            TOP,
            TOP + 0.7,
            M(top_m or "plaster_w"),
            CUBE(2),
            bottom=True,
        )
        box(P, -w / 4, w / 4, -d / 4, d / 4, TOP + 0.7, TOP + 3, M("plaster_w"), CUBE(2))
    else:
        cornice(P, -w / 2, w / 2, -d / 2, d / 2, TOP, 0.45, 0.5)
        if kind == "hip":
            hip(
                P,
                -w / 2,
                w / 2,
                -d / 2,
                d / 2,
                TOP + 0.5,
                min(w, d) * 0.36,
                M(rmat),
                ROOF(3),
                over=0.5,
            )
        elif kind == "gable":
            gable(
                P,
                -w / 2,
                w / 2,
                -d / 2,
                d / 2,
                TOP + 0.5,
                d * 0.38,
                M(rmat),
                M(fac),
                WALL(bay, S, G),
                ROOF(3),
                over=0.9,
                along_x=True,
            )
        elif kind == "gable_y":
            gable(
                P,
                -w / 2,
                w / 2,
                -d / 2,
                d / 2,
                TOP + 0.5,
                w * 0.45,
                M(rmat),
                M(fac),
                WALL(bay, S, G),
                ROOF(3),
                over=0.7,
                along_x=False,
            )
        elif kind == "mansard":
            mansard(
                P,
                -w / 2 - 0.5,
                w / 2 + 0.5,
                -d / 2 - 0.5,
                d / 2 + 0.5,
                TOP + 0.5,
                3.6,
                1.6,
                1.6,
                M(rmat),
                M("zinc"),
                ROOF(3),
                dorm=M(fac),
                dormm=M("zinc"),
                bay=bay,
            )
    return finish([P], name)


def variants():
    house("h_riv1", 18, 14, 5, "fac_riviera", "roof_tile", "hip", G=4.2, gnd="fac_shop", S=3.2)
    house(
        "h_riv2",
        22,
        14,
        6,
        "fac_riviera2",
        "roof_slate",
        "mansard",
        G=4.2,
        gnd="fac_shop",
        S=3.2,
        rmat="roof_slate",
    )
    house("h_villa1", 14, 12, 3, "fac_villa", "roof_tile", "hip", S=3.1)
    house("h_villa2", 12, 10, 2, "fac_villa", "roof_tile", "gable", S=3.0)
    house("h_mod1", 30, 14, 7, "fac_modern", None, "flat", S=3.0, bay=4.1)
    house("h_mod2", 24, 16, 5, "fac_modern2", None, "flat", S=3.0, bay=4.1)
    house(
        "h_hotel",
        32,
        15,
        6,
        "fac_palace",
        "roof_slate",
        "mansard",
        G=4.4,
        gnd="fac_eden",
        S=3.5,
        bay=3.7,
        rmat="roof_slate",
    )
    house("h_slab", 42, 12, 9, "fac_modern", None, "flat", S=2.9, bay=4.1)
    house("h_riv3", 16, 13, 4, "fac_riviera", "roof_tile", "hip", S=3.2)
    # old town (Les Planches): narrow vigneron houses, ridge perpendicular to the street
    house("o_1", 8, 12, 3, "fac_vigneron", None, "gable_y", S=2.9, bay=3.6, rmat="roof_tile_old")
    house("o_2", 9, 11, 4, "fac_vigneron", None, "gable_y", S=2.9, bay=3.6, rmat="roof_tile_old")
    house("o_3", 11, 10, 3, "fac_riviera", None, "gable", S=2.9, bay=3.6, rmat="roof_tile_old")
    house("o_4", 7, 13, 4, "fac_villa", None, "gable_y", S=2.8, bay=3.5, rmat="roof_tile_old")


# =============================================================== quay props
def props():
    P = Part("p_lamp")  # cast-iron promenade lamp, 4.6 m
    lathe(
        P,
        0,
        0,
        0,
        [(0.28, 0), (0.28, 0.5), (0.14, 0.7), (0.09, 1.2), (0.065, 3.9), (0.12, 4.0), (0, 4.02)],
        8,
        M("iron"),
        CUBE(0.5),
    )
    box(P, -0.23, 0.23, -0.23, 0.23, 4.0, 4.6, M("lamp"), CUBE(0.5), top=False)
    lathe(P, 0, 0, 4.6, [(0.36, 0), (0.2, 0.25), (0.02, 0.45), (0, 0.55)], 8, M("iron"), CUBE(0.5))
    finish([P], "p_lamp")
    P = Part("p_palm")  # Canary-palm style: thick trunk, drooping fronds
    prof = [(0.45, 0), (0.4, 1), (0.36, 3), (0.34, 5), (0.36, 6.2), (0.5, 6.6)]
    lathe(P, 0, 0, 0, prof, 8, M("trunk"), CUBE(0.6))
    for k in range(14):
        a = 2 * math.pi * k / 14 + (k % 2) * 0.2
        L = 3.6 + (k % 3) * 0.4
        pts = []
        for i in range(7):
            t = i / 6
            r = 0.3 + L * t
            z = 6.6 + 1.4 * math.sin(t * 2.4) - 1.1 * t * t - (k % 2) * 0.5 * t
            pts.append((r, z, 0.55 * math.sin(math.pi * min(1, t * 1.15))))
        for (r0, z0, w0), (r1, z1, w1) in zip(pts, pts[1:]):
            c, s = math.cos(a), math.sin(a)
            q = lambda r, z, w: (c * r - s * w, s * r + c * w, z)
            P.face(
                [q(r0, z0, -w0), q(r1, z1, -w1), q(r1, z1, w1), q(r0, z0, w0)], M("palm"), CUBE(1)
            )
            P.face(
                [q(r0, z0, w0), q(r1, z1, w1), q(r1, z1, -w1), q(r0, z0, -w0)], M("palm"), CUBE(1)
            )
    finish([P], "p_palm")
    P = Part("p_tree")  # pruned plane tree (platane), 9 m
    lathe(P, 0, 0, 0, [(0.32, 0), (0.26, 1.5), (0.22, 3.2), (0.05, 4)], 7, M("bark"), CUBE(0.6))
    for x, y, z, r in (
        (0, 0, 5.8, 2.6),
        (1.4, 0.6, 5.0, 1.9),
        (-1.3, -0.5, 5.2, 2.0),
        (0.3, -1.3, 6.6, 1.8),
        (-0.4, 1.2, 6.8, 1.7),
    ):
        prof = [
            (
                r * math.sin(math.pi * i / 6) * (1 + 0.06 * ((i * 7) % 3)),
                -r * math.cos(math.pi * i / 6),
            )
            for i in range(7)
        ]
        prof[0] = (0.001, -r)
        prof[-1] = (0, r)
        lathe(P, x, y, z, prof, 9, M("leaf"), CUBE(1), rot=x)
    finish([P], "p_tree")
    P = Part("p_bench")
    for x in (-0.8, 0.8):
        box(P, x - 0.05, x + 0.05, -0.25, 0.25, 0, 0.45, M("iron"), CUBE(0.5))
    box(P, -1, 1, -0.25, 0.25, 0.42, 0.48, M("wood"), CUBE(0.5), bottom=True)
    box(P, -1, 1, 0.22, 0.28, 0.5, 0.9, M("wood"), CUBE(0.5))
    finish([P], "p_bench")
    P = Part("p_bed")  # flower bed: stone kerb + mixed blooms
    box(P, -3, 3, -1.1, 1.1, 0, 0.35, M("stone_quay"), CUBE(1))
    F = M("flowers")
    P.face(
        [(-2.85, -0.95, 0.35), (2.85, -0.95, 0.35), (2.6, -0.5, 0.62), (-2.6, -0.5, 0.62)],
        F,
        CUBE(1.5),
    )
    P.face(
        [(2.85, 0.95, 0.35), (-2.85, 0.95, 0.35), (-2.6, 0.5, 0.62), (2.6, 0.5, 0.62)], F, CUBE(1.5)
    )
    P.face(
        [(-2.6, -0.5, 0.62), (2.6, -0.5, 0.62), (2.6, 0.5, 0.62), (-2.6, 0.5, 0.62)], F, CUBE(1.5)
    )
    P.face(
        [(-2.85, 0.95, 0.35), (-2.85, -0.95, 0.35), (-2.6, -0.5, 0.62), (-2.6, 0.5, 0.62)],
        F,
        CUBE(1.5),
    )
    P.face(
        [(2.85, -0.95, 0.35), (2.85, 0.95, 0.35), (2.6, 0.5, 0.62), (2.6, -0.5, 0.62)], F, CUBE(1.5)
    )
    finish([P], "p_bed")
    P = Part("p_rail")  # lakeside railing, 4 m segment
    box(P, -2, 2, -0.04, 0.04, 1.0, 1.08, M("iron"), CUBE(0.5), bottom=True)
    box(P, -2, 2, -0.03, 0.03, 0.2, 0.25, M("iron"), CUBE(0.5), bottom=True)
    for k in range(9):
        box(
            P,
            -2 + k * 0.5 - 0.02,
            -2 + k * 0.5 + 0.02,
            -0.02,
            0.02,
            0,
            1.0,
            M("iron"),
            CUBE(0.5),
            top=False,
        )
    box(P, -2.08, -1.92, -0.08, 0.08, 0, 1.15, M("iron"), CUBE(0.5))
    finish([P], "p_rail")


palace()
majestic()
eden()
casino()
market()
statue()
church()
variants()
props()
bpy.ops.wm.save_as_mainfile(filepath="./montreux.blend")
print("built", len(OUT), sum(len(o.data.polygons) for o in OUT.values()), "faces")
