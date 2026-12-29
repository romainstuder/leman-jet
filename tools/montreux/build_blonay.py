# Blonay: the castle on its rock and the village house types.  Run: python3.13 build_blonay.py
import math
import sys

import bpy

sys.path.insert(0, ".")
from lib import CUBE, ROOF, WALL, M, Part, box, cornice, gable, hip, join, lathe, prism, reset

reset()
OUT = {}


def finish(parts, name):
    o = join([p.finish() for p in parts], name)
    OUT[name] = o
    return o


def castle():
    """Château de Blonay: 12th-c. square keep, 15th-c. residential wings, enclosure and chapel, on a rock spur."""
    P = Part("castle")
    RF = M("roof_tile_old")
    PL = M("fac_castle")
    KP = M("fac_keep")
    KW = M("fac_keep_w")
    RK = M("stone_quay")
    # rock spur and terraces (front = -Y = towards the lake)
    box(P, -34, 30, -26, 24, -16, -2, RK, CUBE(4), top=False)
    box(P, -30, 26, -22, 20, -2, 0, RK, CUBE(4))
    box(P, -40, 36, -34, -22, -16, -5, RK, CUBE(4))  # lower garden terrace
    box(P, -40, 36, -34, -22, -5.3, -5, M("grass"), CUBE(3), top=True)
    # the keep (donjon), bare masonry, 30 m to the eaves, steep pyramid roof
    box(P, -6, 6, -2, 10, -2, 30, KP, WALL(4, 6, 0), top=False)
    for z in (12, 18, 24):  # a few real windows high up
        for y, s in ((-2.02, -1), (10.02, 1)):
            pts = [(-1, y, z), (1, y, z), (1, y, z + 2.6), (-1, y, z + 2.6)]
            P.face(pts if s < 0 else pts[::-1], M("glass"), CUBE(2))
    cornice(P, -6, 6, -2, 10, 30, 0.35, 0.5, KP)
    lathe(
        P, 0, 4, 30.5, [(9.2, 0), (6.5, 4), (0.4, 12.5), (0, 13)], 4, RF, ROOF(3), rot=math.pi / 4
    )
    lathe(P, 0, 4, 43.4, [(0.06, 0), (0.06, 2), (0, 2.1)], 4, M("iron"), CUBE(1))
    # residential wings round the courtyard: west (long, 4 storeys) and south (towards the lake)
    S = 3.4
    box(P, -28, -8, -6, 16, -2, 4 * S, PL, WALL(4.2, S, 0), top=False)
    gable(P, -28, -8, -6, 16, 4 * S, 10, RF, PL, WALL(4.2, S, 0), ROOF(3), over=0.8, along_x=False)
    box(P, -8, 20, -18, -6, -2, 3 * S, PL, WALL(4.2, S, 0), top=False)
    gable(P, -8, 20, -18, -6, 3 * S, 7.5, RF, PL, WALL(4.2, S, 0), ROOF(3), over=0.8, along_x=True)
    for x in (-2, 8):  # dormers on the lake-side roof
        box(
            P,
            x - 1.4,
            x + 1.4,
            -16.6,
            -14.8,
            3 * S + 0.4,
            3 * S + 2.6,
            PL,
            WALL(3, 2.4, 3 * S + 0.3),
            top=False,
        )
        gable(
            P,
            x - 1.4,
            x + 1.4,
            -16.6,
            -14.8,
            3 * S + 2.6,
            1.2,
            RF,
            PL,
            WALL(3, 2.4, 0),
            ROOF(2),
            over=0.2,
            along_x=False,
        )
    # round corner tower at the south-east angle with a conical roof
    prism(P, 20, -18, 4.2, -6, 15, 16, KW, WALL(3.3, 5, 0), top=False)
    lathe(P, 20, -18, 15, [(4.9, 0), (3.6, 2.5), (0.2, 9), (0, 9.5)], 16, RF, ROOF(2))
    # small stair turret where the west wing meets the keep
    prism(P, -8, 10.5, 2.2, -2, 17, 8, KW, WALL(3, 5, 0), top=False)
    lathe(P, -8, 10.5, 17, [(2.7, 0), (0.1, 5.5), (0, 5.8)], 8, RF, ROOF(1.5))
    # enclosure wall on the north and east sides, with the gate house
    box(P, 6, 24, 16, 17.2, -2, 5, KP, WALL(4, 6, 0))
    box(P, 23, 24.2, -6, 17.2, -2, 5, KP, WALL(4, 6, 0))
    box(P, 6, 24, 15.6, 17.6, 5, 5.4, RK, CUBE(2))
    box(P, 12, 18, 14, 20, -2, 9, KW, WALL(3, 4.5, 0), top=False)
    hip(P, 12, 18, 14, 20, 9, 4.5, RF, ROOF(2), over=0.5)
    P.face(
        [
            (13.6, 20.03, 0),
            (16.4, 20.03, 0),
            (16.4, 20.03, 3.6),
            (15, 20.03, 4.6),
            (13.6, 20.03, 3.6),
        ][::-1],
        M("wood"),
        CUBE(1),
    )
    # chapel with a little bell turret
    box(P, 20, 28, -2, 8, -2, 6.5, PL, WALL(4, 6.5, 0), top=False)
    gable(P, 20, 28, -2, 8, 6.5, 5, RF, PL, WALL(4, 6.5, 0), ROOF(2), over=0.5, along_x=False)
    box(P, 23.3, 24.7, -1, 0.4, 11.5, 13.5, M("wood"), CUBE(1))
    lathe(P, 24, -0.3, 13.5, [(1.2, 0), (0, 3)], 4, M("roof_slate"), ROOF(1), rot=math.pi / 4)
    # avenue of trees is added in the game; a few garden walls here
    box(P, -40, -39, -34, 24, -5, -1, RK, CUBE(2))
    return finish([P], "castle")


def farm(name, w, d, floors, fac, barn=True):
    """Vaudois farmhouse: dwelling and barn under one big half-hipped roof."""
    P = Part(name)
    S = 3.0
    top = floors * S
    box(P, -w / 2, w / 2, -d / 2, d / 2, -8, 0, M("stone_quay"), CUBE(3), top=False)
    xb = w / 2 - (w * 0.42 if barn else 0)
    box(
        P,
        -w / 2,
        xb,
        -d / 2,
        d / 2,
        0,
        top,
        M(fac),
        WALL(3.6, S, 0),
        top=False,
        sides=(1, 0 if barn else 1, 1, 1),
    )
    if barn:
        box(
            P, xb, w / 2, -d / 2, d / 2, 0, top, M("planks"), CUBE(4), top=False, sides=(1, 1, 1, 0)
        )
        P.face(
            [
                (xb + 1.2, -d / 2 - 0.02, 0),
                (w / 2 - 1.2, -d / 2 - 0.02, 0),
                (w / 2 - 1.2, -d / 2 - 0.02, 4.2),
                (xb + 1.2, -d / 2 - 0.02, 4.2),
            ],
            M("wood"),
            CUBE(2),
        )
    # half-hip: gable roof with small hips at both ends, deep eaves
    h = d * 0.55
    o = 1.2
    X0, X1, Y0, Y1 = -w / 2 - o, w / 2 + o, -d / 2 - o, d / 2 + o
    ym = 0
    hx = 2.4
    P.face(
        [(X0, Y0, top), (X1, Y0, top), (X1 - hx, ym, top + h), (X0 + hx, ym, top + h)],
        M("roof_tile_old"),
        ROOF(3),
    )
    P.face(
        [(X1, Y1, top), (X0, Y1, top), (X0 + hx, ym, top + h), (X1 - hx, ym, top + h)],
        M("roof_tile_old"),
        ROOF(3),
    )
    for xs, xe, sgn in ((X0, -w / 2, 1), (X1, w / 2, -1)):
        zc = top + h * 0.55
        yh = d / 2 * 0.45
        P.face(
            [(xe, -yh, zc), (xe, yh, zc), (xe, 0, top + h * 0.98)][::sgn], M(fac), WALL(3.6, S, 0)
        )
        P.face(
            [(xe, -d / 2, top), (xe, d / 2, top), (xe, yh, zc), (xe, -yh, zc)][::sgn],
            M(fac),
            WALL(3.6, S, 0),
        )
        P.face(
            [(xs, Y0, top), (xs + sgn * hx, ym, top + h), (xs, Y1, top)][::-sgn],
            M("roof_tile_old"),
            ROOF(3),
        )
    return finish([P], name)


def chalet(name, w, d):
    P = Part(name)
    box(P, -w / 2, w / 2, -d / 2, d / 2, -8, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -w / 2, w / 2, -d / 2, d / 2, 0, 3, M("fac_villa"), WALL(3.4, 3, 0), top=False)
    box(P, -w / 2, w / 2, -d / 2, d / 2, 3, 6, M("planks"), CUBE(4), top=False)
    box(
        P,
        -w / 2 - 0.2,
        w / 2 + 0.2,
        -d / 2 - 1.6,
        -d / 2,
        3.1,
        3.3,
        M("wood"),
        CUBE(2),
        bottom=True,
    )
    box(
        P,
        -w / 2 - 0.2,
        w / 2 + 0.2,
        -d / 2 - 1.65,
        -d / 2 - 1.5,
        3.3,
        4.3,
        M("wood"),
        CUBE(1),
        top=False,
        sides=(1, 1, 0, 1),
    )
    gable(
        P,
        -w / 2,
        w / 2,
        -d / 2,
        d / 2,
        6,
        w * 0.32,
        M("roof_tile_old"),
        M("planks"),
        CUBE(4),
        ROOF(3),
        over=1.4,
        along_x=False,
    )
    return finish([P], name)


def house(name, w, d, floors, fac):
    P = Part(name)
    S = 3.0
    top = floors * S
    box(P, -w / 2, w / 2, -d / 2, d / 2, -8, 0, M("stone_quay"), CUBE(3), top=False)
    box(P, -w / 2, w / 2, -d / 2, d / 2, 0, top, M(fac), WALL(3.5, S, 0), top=False)
    cornice(P, -w / 2, w / 2, -d / 2, d / 2, top, 0.4, 0.4)
    hip(
        P,
        -w / 2,
        w / 2,
        -d / 2,
        d / 2,
        top + 0.4,
        min(w, d) * 0.55,
        M("roof_tile_old"),
        ROOF(3),
        over=0.9,
    )
    return finish([P], name)


castle()
farm("b_farm1", 20, 14, 2, "fac_vigneron")
farm("b_farm2", 17, 12, 2, "fac_villa")
farm("b_farm3", 15, 12, 2, "fac_riviera", barn=False)
chalet("b_chalet", 10, 9)
house("b_house1", 12, 11, 3, "fac_vigneron")
house("b_house2", 13, 12, 3, "fac_riviera2")
house("b_house3", 11, 10, 2, "fac_villa")
bpy.ops.wm.save_as_mainfile(filepath="./blonay.blend")
print("built", len(OUT), sum(len(o.data.polygons) for o in OUT.values()), "faces")
