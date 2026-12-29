# Geneva landmarks for the game, true size, front = -Y.   python3.13 build_geneva.py
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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
    mat,
    prism,
    reset,
)

reset()
OUT = {}


def finish(parts, name):
    o = join([p.finish() for p in parts], name)
    OUT[name] = o
    return o


ST, MAR, CU, SL = None, None, None, None


def robed_figure(P, x, y, z, h=5.0, m=None):
    """A generic standing robed figure holding a book: no portrait, just the silhouette of a 16th-c. preacher."""
    m = m or M("stone_geneva")
    s = h / 5.0
    lathe(
        P,
        x,
        y,
        z,
        [
            (0.95 * s, 0),
            (0.9 * s, 0.6 * s),
            (0.75 * s, 2.0 * s),
            (0.62 * s, 3.2 * s),
            (0.7 * s, 3.7 * s),
            (0.55 * s, 4.05 * s),
            (0.2 * s, 4.15 * s),
        ],
        12,
        m,
        CUBE(1),
    )
    lathe(
        P,
        x,
        y,
        z + 4.1 * s,
        [
            (0.001, 0),
            (0.26 * s, 0.12 * s),
            (0.3 * s, 0.4 * s),
            (0.24 * s, 0.7 * s),
            (0.001, 0.82 * s),
        ],
        10,
        m,
        CUBE(1),
    )
    box(
        P,
        x - 0.35 * s,
        x + 0.35 * s,
        y - 0.75 * s,
        y - 0.5 * s,
        z + 2.6 * s,
        z + 3.1 * s,
        m,
        CUBE(1),
    )


# 1 ------------------------------------------------------------------ Cathédrale Saint-Pierre (12th–13th c., portico 1752–55, spire 1895)
def cathedral():
    P = Part("gva_cathedral")
    S_ = M("stone_geneva")
    RF = M("roof_slate")
    C_ = M("copper")
    box(P, -9, 9, -34, 34, -4, 24, S_, CUBE(4), top=False)  # nave, 70 m long
    gable(P, -9, 9, -34, 34, 24, 7, RF, S_, CUBE(4), ROOF(3), over=0.5, along_x=False)
    for sx in (-1, 1):  # aisles and buttresses
        box(
            P,
            sx * 9 if sx > 0 else -16,
            16 if sx > 0 else -9,
            -30,
            26,
            -4,
            13,
            S_,
            CUBE(4),
            top=False,
        )
        P.face(
            [(sx * 9, -30, 18), (sx * 9, 26, 18), (sx * 16.6, 26, 13), (sx * 16.6, -30, 13)][
                :: (1 if sx > 0 else -1)
            ],
            RF,
            ROOF(3),
        )
        for y in range(-26, 26, 7):
            box(
                P,
                sx * 16 - (1 if sx > 0 else 0),
                sx * 16 + (1 if sx < 0 else 0) + (1 if sx > 0 else 0) - (0 if sx > 0 else 0),
                y - 0.7,
                y + 0.7,
                -4,
                15,
                S_,
                CUBE(2),
            ) if False else box(
                P,
                min(sx * 16, sx * 17.5),
                max(sx * 16, sx * 17.5),
                y - 0.7,
                y + 0.7,
                -4,
                14,
                S_,
                CUBE(2),
            )
            yy = y + 3.5
            xx = sx * 16.02
            pts = [
                (xx, yy - 1, 3),
                (xx, yy + 1, 3),
                (xx, yy + 1, 9),
                (xx, yy, 10.5),
                (xx, yy - 1, 9),
            ]
            P.face(pts if sx > 0 else pts[::-1], M("glass"), CUBE(2))
    box(P, -22, 22, 8, 18, -4, 22, S_, CUBE(4), top=False)  # transept
    gable(P, -22, 22, 8, 18, 22, 6.5, RF, S_, CUBE(4), ROOF(3), over=0.5, along_x=True)
    r = 9
    cy = 34  # polygonal choir apse
    pts = [
        (
            r * math.cos(-math.pi / 2 + math.pi * k / 4 + math.pi / 2) * 0
            + r * math.sin(math.pi * k / 4 - math.pi / 2) * 0,
            0,
        )
        for k in range(5)
    ]
    pts = [
        (r * math.cos(math.pi * k / 4 + math.pi), cy + r * math.sin(math.pi * k / 4 + math.pi) * -1)
        for k in range(5)
    ]
    for a, b in zip(pts, pts[1:]):
        P.face(
            [(a[0], a[1], -4), (b[0], b[1], -4), (b[0], b[1], 24), (a[0], a[1], 24)], S_, CUBE(4)
        )
        P.face(
            [
                (a[0] * 1.06, cy + (a[1] - cy) * 1.06, 24),
                (b[0] * 1.06, cy + (b[1] - cy) * 1.06, 24),
                (0, cy, 31),
            ],
            RF,
            ROOF(3),
        )
    # the north and south towers, square and plain, with low pyramid roofs; the green copper spire between them
    for sx in (-1, 1):
        x0, x1 = (-21, -9) if sx < 0 else (9, 21)
        box(P, x0, x1, -6, 6, -4, 44, S_, CUBE(4), top=False)
        cornice(P, x0, x1, -6, 6, 44, 0.4, 0.7, S_)
        hip(P, x0, x1, -6, 6, 44.7, 2.2, RF, ROOF(2), over=0.4)
        for z in (30, 37):
            for px, py, s_ in ((x0 + 6, -6.02, -1), (x0 + 6, 6.02, 1)):
                pp = [
                    (px - 1.2, py, z),
                    (px + 1.2, py, z),
                    (px + 1.2, py, z + 4),
                    (px, py, z + 5.4),
                    (px - 1.2, py, z + 4),
                ]
                P.face(pp if s_ < 0 else pp[::-1], M("glass"), CUBE(2))
    lathe(
        P,
        0,
        13,
        30.5,
        [(4.2, 0), (4.2, 5), (3.4, 6.5), (1.2, 24), (0.35, 34), (0, 37)],
        8,
        C_,
        ROOF(2),
        rot=math.pi / 8,
    )
    lathe(P, 0, 13, 67.5, [(0.08, 0), (0.08, 2.8), (0, 3)], 4, M("gold"), CUBE(1))
    # neoclassical portico: six smooth Corinthian columns, pediment, and a low copper dome behind it
    box(P, -13, 13, -44, -34, -4, 0.6, S_, CUBE(3))  # steps
    for k in range(4):
        box(
            P, -13, 13, -45.5 + k * 0.4, -44 + k * 0.4, -4, 0.3 - (3 - k) * 0.3 + 0, S_, CUBE(2)
        ) if False else None
    for k in range(6):
        x = -10.5 + k * 4.2
        lathe(
            P,
            x,
            -41,
            0.6,
            [(0.95, 0), (0.95, 0.8), (0.8, 1), (0.72, 13.5), (1.05, 14.6), (1.15, 15.2)],
            14,
            S_,
            CUBE(1),
        )
    box(P, -12.6, 12.6, -43, -34, 15.8, 17.8, S_, CUBE(2))  # entablature
    P.face([(-13, -43.05, 17.8), (13, -43.05, 17.8), (0, -43.05, 23.5)], S_, CUBE(2))  # pediment
    P.face([(-13, -43, 17.8), (0, -43, 23.5), (0, -34, 23.5), (-13, -34, 17.8)], RF, ROOF(2))
    P.face([(0, -43, 23.5), (13, -43, 17.8), (13, -34, 17.8), (0, -34, 23.5)], RF, ROOF(2))
    lathe(P, 0, -30, 23, [(7.5, 0), (7.2, 2.2), (5.6, 4.6), (3, 6.3), (0, 7)], 16, C_, ROOF(2))
    lathe(P, 0, -30, 30, [(1, 0), (1, 1.6), (0, 3.2)], 8, C_, ROOF(1))
    # Chapelle des Macchabées, flamboyant Gothic, on the south side near the front
    box(P, 16, 26, -34, -20, -4, 17, S_, CUBE(3), top=False)
    gable(P, 16, 26, -34, -20, 17, 6, RF, S_, CUBE(3), ROOF(2), over=0.4, along_x=False)
    for y in (-31, -27, -23):
        pp = [
            (26.02, y - 0.9, 4),
            (26.02, y + 0.9, 4),
            (26.02, y + 0.9, 12),
            (26.02, y, 14),
            (26.02, y - 0.9, 12),
        ]
        P.face(pp[::-1], M("glass"), CUBE(2))
    box(P, -40, 40, -60, 55, -4.5, -3.9, M("pave"), CUBE(3))  # the square round it
    return finish([P], "gva_cathedral")


# 2 ------------------------------------------------------------------ Mur des Réformateurs (1909–17), 100 m long against the old rampart
def reformation():
    P = Part("gva_reformation")
    S_ = M("stone_geneva")
    box(P, -50, 50, 0, 5, -1, 9, S_, CUBE(4), top=True)  # the wall
    cornice(P, -50, 50, 0, 5, 9, 0.3, 0.6, S_)
    box(
        P, -60, 60, 5, 30, -1, 14, M("stone_quay"), CUBE(4), top=True, sides=(0, 1, 1, 1)
    )  # the old rampart behind
    box(P, -16, 16, -2.5, 0, -1, 1.6, S_, CUBE(2))  # central plinth
    for k, x in enumerate((-10.5, -3.5, 3.5, 10.5)):
        robed_figure(P, x, -1.2, 1.6, 5.0)
    for x in list(range(-46, -18, 7)) + list(range(20, 48, 7)):  # smaller figures and relief panels
        box(P, x - 2.6, x + 2.6, -0.25, 0, 2.2, 6.8, S_, CUBE(2))
        robed_figure(P, x, -0.9, 1.0, 3.0)
    box(P, -48, 48, -0.12, 0, 7.4, 8.4, M("fac_keep"), CUBE(2))  # carved inscription band
    # the moat (old fortification ditch) in front, and the lawn
    box(P, -55, 55, -16, -6, -3.2, -1.0, S_, CUBE(3), top=False)
    box(P, -55, 55, -16, -6, -2.0, -1.9, mat("moat", color=(0.05, 0.12, 0.1), rough=0.05), CUBE(3))
    box(P, -55, 55, -60, -16, -1.2, -0.95, M("grass"), CUBE(4))
    box(P, -55, 55, -6, -2.5, -1.2, -0.95, M("pave"), CUBE(3))
    return finish([P], "gva_reformation")


# 3 ------------------------------------------------------------------ Horloge fleurie (1955), Jardin Anglais; the hands are separate objects so the game can turn them
def flower_clock():
    P = Part("gva_clock")
    R_ = 4.5
    tilt = math.radians(28)
    n = 48
    rim = [
        (R_ * math.cos(2 * math.pi * k / n), R_ * math.sin(2 * math.pi * k / n)) for k in range(n)
    ]

    def pt(u, v, lift=0.0):
        return (
            (u, v * math.cos(tilt) - 0.0, 0.6 + (v + R_) * math.sin(tilt) * 0.5 + lift)
            if False
            else (u, v * math.cos(tilt), 1.4 + v * math.sin(tilt) + lift)
        )

    for k in range(n):  # the planted dial on a tilted bank
        a, b = rim[k], rim[(k + 1) % n]
        P.face([pt(0, 0), pt(*a), pt(*b)], M("clock_dial"), ("wall", 1, 1, 0))
    for k in range(n):
        a, b = rim[k], rim[(k + 1) % n]
        P.face(
            [pt(*a), pt(*b), (b[0], b[1] * math.cos(tilt), 0), (a[0], a[1] * math.cos(tilt), 0)],
            M("grass"),
            CUBE(2),
        )
    box(P, -9, 9, -8, 7, -0.3, 0, M("grass"), CUBE(3))
    box(P, -9, 9, -10.5, -8, -0.3, 0.05, M("pave"), CUBE(2))
    o = finish([P], "gva_clock")
    # fix the dial UVs to the disc
    me = o.data
    uv = me.uv_layers["UVMap"]
    for poly in me.polygons:
        if me.materials[poly.material_index].name.startswith("clock_dial"):
            for li in poly.loop_indices:
                v = me.vertices[me.loops[li].vertex_index].co
                vv = v.y / math.cos(tilt)
                uv.data[li].uv = (0.5 + v.x / (2 * R_), 0.5 + vv / (2 * R_))
    for nm, L_, w in (
        ("gva_clock_h", 2.2, 0.22),
        ("gva_clock_m", 3.4, 0.16),
        ("gva_clock_s", 2.5, 0.06),
    ):
        H_ = Part(nm)
        box(
            H_,
            -w,
            w,
            -0.4,
            L_,
            0,
            0.12,
            M("iron")
            if nm != "gva_clock_s"
            else mat("redhand", color=(0.7, 0.05, 0.05), rough=0.4),
            CUBE(1),
        )
        h = H_.finish()
        OUT[nm] = h
    return o


# 4 ------------------------------------------------------------------ Bains des Pâquis (1872/1932) and the Pâquis lighthouse (1896)
def paquis():
    P = Part("gva_paquis")
    CON = M("concrete")
    WD = M("wood")
    box(P, -4, 4, -220, 0, -2, 0.9, CON, CUBE(3))  # jetty from the quay (local +Y = shore)
    box(P, -40, 40, -140, -90, -2, 0.9, CON, CUBE(3))  # the bathing platform
    for x0, x1, y0, y1 in ((-40, -30, -140, -90), (30, 40, -140, -90), (-40, 40, -140, -132)):
        box(P, x0, x1, y0, y1, 0.9, 4.2, M("plaster_w"), WALL(4, 3.3, 0.9), top=False)
        box(
            P,
            x0 - 0.5,
            x1 + 0.5,
            y0 - 0.5,
            y1 + 0.5,
            4.2,
            4.5,
            M("plaster_w"),
            CUBE(2),
            bottom=True,
        )
        P.face(
            [
                (x0 - 0.5, y0 - 2, 3.6),
                (x1 + 0.5, y0 - 2, 3.6),
                (x1 + 0.5, y0, 4.2),
                (x0 - 0.5, y0, 4.2),
            ],
            M("awning_bw"),
            CUBE(2),
        )
    box(P, -30, 30, -132, -90, 0.2, 0.4, mat("pool", color=(0.1, 0.35, 0.4), rough=0.05), CUBE(3))
    for x in range(-28, 29, 8):
        box(P, x - 1.5, x + 1.5, -128, -122, 0.9, 1.1, WD, CUBE(1))  # sun decks
    box(P, -6, 6, -236, -220, -2, 1.2, M("stone_quay"), CUBE(2))  # the lighthouse pier head
    lathe(
        P,
        0,
        -228,
        1.2,
        [(2.6, 0), (2.2, 1.2), (1.6, 13), (2.0, 13.4), (2.0, 14), (1.3, 14)],
        8,
        M("plaster_w"),
        CUBE(1),
    )
    prism(P, 0, -228, 1.1, 14, 16, 8, M("glass"), CUBE(1), top=False)
    lathe(
        P,
        0,
        -228,
        16,
        [(1.5, 0), (0.2, 1.6), (0, 2.1)],
        8,
        mat("lampgreen", color=(0.1, 0.4, 0.2), rough=0.4),
        CUBE(1),
    )
    return finish([P], "gva_paquis")


# 5 ------------------------------------------------------------------ Monument Brunswick (1879), after the Scaliger tombs in Verona
def brunswick():
    P = Part("gva_brunswick")
    MB = mat("marble", color=(0.86, 0.84, 0.8), rough=0.35)
    PK = mat("veronapink", color=(0.72, 0.55, 0.5), rough=0.45)
    box(P, -14, 14, -18, 14, -1, 0.5, M("pave"), CUBE(3))
    for k, (w, z) in enumerate(((12, 0.5), (10.5, 1.3), (9, 2.1))):
        box(P, -w, w, -w * 0.9, w * 0.9, z, z + 0.8, PK, CUBE(2))
    box(P, -6, 6, -5, 5, 2.9, 6.5, MB, CUBE(2))  # the base storey
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(
                P, sx * 6 - 0.9, sx * 6 + 0.9, sy * 5 - 0.9, sy * 5 + 0.9, 2.9, 16, MB, CUBE(1)
            )  # corner piers
            for k in range(3):
                lathe(
                    P,
                    sx * 6,
                    sy * 5,
                    16 + k * 2.4,
                    [(0.7, 0), (0.5, 1.6), (0, 2.4)],
                    6,
                    MB,
                    CUBE(1),
                )
    for sy in (-1, 1):  # open Gothic canopy over the sarcophagus
        for x in (-3, 0, 3):
            lathe(P, x, sy * 4.2, 6.5, [(0.3, 0), (0.3, 5.5), (0.5, 6)], 8, PK, CUBE(1))
    box(P, -3.2, 3.2, -1.6, 1.6, 6.5, 8.4, MB, CUBE(1))  # sarcophagus
    box(P, -6.5, 6.5, -5.5, 5.5, 12.4, 13.2, MB, CUBE(2), bottom=True)
    lathe(
        P,
        0,
        0,
        13.2,
        [(5.6, 0), (4.6, 2.5), (2.2, 7.5), (0.9, 9.5), (0.9, 10.5)],
        4,
        MB,
        ROOF(2),
        rot=math.pi / 4,
    )
    box(
        P, -1.2, 1.2, -1.8, 1.8, 23.7, 25.0, MB, CUBE(1)
    )  # plinth of the crowning rider (left plain)
    for sx in (-1, 1):  # the two lions at the entrance
        box(P, sx * 9 - 1.2, sx * 9 + 1.2, -17, -13, -1, 1.2, MB, CUBE(1))
        box(P, sx * 9 - 0.9, sx * 9 + 0.9, -16.5, -13.8, 1.2, 2.6, MB, CUBE(1))
        box(P, sx * 9 - 0.7, sx * 9 + 0.7, -17.4, -16.2, 2.2, 3.3, MB, CUBE(1))
    return finish([P], "gva_brunswick")


# 6 ------------------------------------------------------------------ Île Rousseau with its statue (1835) and the footbridge
def rousseau():
    P = Part("gva_rousseau")
    RK = M("stone_quay")
    pts = [(-45, -8), (-10, -14), (35, -10), (48, 0), (35, 10), (-10, 14), (-45, 8)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        P.face(
            [(a[0], a[1], -3), (b[0], b[1], -3), (b[0], b[1], 1.6), (a[0], a[1], 1.6)], RK, CUBE(3)
        )
    P.face([(x, y, 1.6) for x, y in pts], M("grass"), CUBE(3))
    box(P, -6, 6, -4, 4, 1.6, 1.8, M("pave"), CUBE(2))
    box(P, -1.6, 1.6, -1.3, 1.3, 1.8, 4.6, M("stone_geneva"), CUBE(1))
    box(
        P, -1.1, 1.1, -0.9, 0.9, 4.6, 5.6, M("bronze"), CUBE(1)
    )  # seated figure, kept as a simple block
    lathe(
        P,
        0,
        0,
        5.6,
        [(0.8, 0), (0.6, 1.2), (0.28, 1.5), (0.3, 1.9), (0, 2.2)],
        8,
        M("bronze"),
        CUBE(0.5),
    )
    box(P, -48, -44, -2, 2, 1.0, 1.4, M("wood"), CUBE(1))
    box(P, -80, -48, -2, 2, 1.2, 1.5, M("iron"), CUBE(1))  # footbridge to the Pont des Bergues
    return finish([P], "gva_rousseau")


# 7 ------------------------------------------------------------------ Hôtel de Ville (16th–17th c.) with the Tour Baudet, and the old Arsenal opposite
def hotel_de_ville():
    P = Part("gva_hdv")
    S_ = M("stone_geneva")
    FAC = M("fac_vigneron")
    box(P, -22, 22, -14, 14, -3, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -22, 22, -14, 14, 0, 4.2, M("fac_eden"), WALL(4.4, 4.2, 0), top=False)
    box(P, -22, 22, -14, 14, 4.2, 14.2, FAC, WALL(3.8, 3.4, 4.2), top=False)
    cornice(P, -22, 22, -14, 14, 14.2, 0.5, 0.6, S_)
    hip(P, -22, 22, -14, 14, 14.8, 6, M("roof_tile_old"), ROOF(3), over=0.8)
    box(P, 14, 22, 6, 14, 0, 27, S_, CUBE(3), top=False)  # Tour Baudet (1455)
    hip(P, 14, 22, 6, 14, 27, 6.5, M("roof_tile_old"), ROOF(2), over=0.5)
    # the old Arsenal: an open arcade with five cannons
    box(P, -18, 18, -32, -22, 0, 3.6, S_, CUBE(2), top=False, sides=(0, 1, 1, 1))
    for x in range(-18, 19, 6):
        box(P, x - 0.6, x + 0.6, -32.4, -31.6, 0, 4.4, S_, CUBE(1))
    box(P, -18.5, 18.5, -32.5, -21.5, 4.4, 8.6, FAC, WALL(3.8, 3.4, 4.4), top=False)
    gable(
        P,
        -18.5,
        18.5,
        -32.5,
        -21.5,
        8.6,
        4.5,
        M("roof_tile_old"),
        FAC,
        WALL(3.8, 3.4, 4.4),
        ROOF(3),
        over=0.7,
        along_x=True,
    )
    for x in (-12, -6, 0, 6, 12):
        lathe(
            P,
            x,
            -27,
            0.9,
            [(0.3, -1.8), (0.32, 0), (0.22, 2.2), (0.25, 2.4)],
            10,
            M("bronze"),
            CUBE(0.5),
        ) if False else None
        box(P, x - 0.5, x + 0.5, -28.5, -25.5, 0.1, 0.7, M("wood"), CUBE(1))
        box(P, x - 0.25, x + 0.25, -29.8, -25.6, 0.75, 1.25, M("bronze"), CUBE(0.5))
    box(P, -26, 26, -36, -14, -0.25, 0, M("pave"), CUBE(3))
    return finish([P], "gva_hdv")


# 8 ------------------------------------------------------------------ Bâtiment des Forces Motrices (1886–92), in the Rhône
def bfm():
    P = Part("gva_bfm")
    S_ = M("stone_geneva")
    C_ = M("copper")
    box(P, -60, 60, -11, 11, -4, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -60, 60, -11, 11, 0, 5, M("fac_eden"), WALL(5, 5, 0), top=False)
    box(P, -60, 60, -11, 11, 5, 14, M("fac_majestic"), WALL(5, 4.5, 5), top=False)
    cornice(P, -60, 60, -11, 11, 14, 0.6, 0.8, S_)
    mansard(P, -60.5, 60.5, -11.5, 11.5, 14.8, 3, 1.6, 1.4, C_, C_, ROOF(3))
    box(P, -12, 12, -13, 13, 0, 18, S_, CUBE(3), top=False)  # central pavilion
    P.face([(-12.5, -13.05, 18), (12.5, -13.05, 18), (0, -13.05, 23)], S_, CUBE(2))
    P.face([(12.5, 13.05, 18), (-12.5, 13.05, 18), (0, 13.05, 23)], S_, CUBE(2))
    gable(
        P, -12, 12, -13, 13, 18, 5, C_, S_, CUBE(2), ROOF(2), over=0.5, along_x=False
    ) if False else gable(
        P, -12.5, 12.5, -13.5, 13.5, 18, 5, C_, S_, CUBE(2), ROOF(2), over=0.3, along_x=False
    )
    for cx in (-55, 55):
        box(P, cx - 6, cx + 6, -12, 12, 0, 16, S_, CUBE(3), top=False)
        lathe(
            P, cx, 0, 16, [(9, 0), (7.5, 2.4), (4, 4.6), (0, 5.4)], 4, C_, ROOF(2), rot=math.pi / 4
        )
    return finish([P], "gva_bfm")


# 9 ------------------------------------------------------------------ the little lighthouse at the end of the Jetée des Eaux-Vives
def phare_ev():
    P = Part("gva_phare_ev")
    lathe(
        P,
        0,
        0,
        0,
        [(3, 0), (3, 1.4), (1.6, 1.6), (1.3, 7.5), (1.8, 7.8), (1.8, 8.2), (1, 8.2)],
        10,
        M("stone_geneva"),
        CUBE(1),
    )
    prism(P, 0, 0, 0.8, 8.2, 9.6, 8, M("glass"), CUBE(1), top=False)
    lathe(
        P,
        0,
        0,
        9.6,
        [(1.2, 0), (0.2, 1.3), (0, 1.7)],
        8,
        mat("lampgreen", color=(0.1, 0.4, 0.2), rough=0.4),
        CUBE(1),
    )
    return finish([P], "gva_phare_ev")


# 10 ----------------------------------------------------------------- Place des Nations: the avenue of flags in front of the Palais (flags kept as plain colour fields)
def flags():
    P = Part("gva_flags")
    cols = [
        (0.8, 0.1, 0.1),
        (0.1, 0.2, 0.6),
        (0.95, 0.8, 0.1),
        (0.1, 0.5, 0.2),
        (0.9, 0.9, 0.9),
        (0.1, 0.1, 0.1),
        (0.9, 0.4, 0.1),
        (0.3, 0.6, 0.9),
    ]
    for row in (-1, 1):
        for k in range(24):
            y = -60 + k * 5
            x = row * 9
            lathe(P, x, y, 0, [(0.07, 0), (0.05, 12), (0, 12.2)], 6, M("iron"), CUBE(0.5))
            c = cols[(k * 3 + (row > 0) * 5) % len(cols)]
            m = mat(f"flag{(k * 3 + (row > 0) * 5) % len(cols)}", color=c, rough=0.8)
            P.face([(x, y, 10.2), (x, y + 2.6, 10.2), (x, y + 2.6, 11.9), (x, y, 11.9)], m, CUBE(2))
    box(P, -12, 12, -64, 62, -0.2, 0.02, M("pave"), CUBE(3))
    return finish([P], "gva_flags")


cathedral()
reformation()
flower_clock()
paquis()
brunswick()
rousseau()
hotel_de_ville()
bfm()
phare_ev()
flags()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "geneva.blend"))
print("built", len(OUT), sum(len(o.data.polygons) for o in OUT.values()), "faces")
