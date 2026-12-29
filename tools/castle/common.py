"""Shared bits for the castle tool: the site settings (site.json in the build folder) and small helpers."""

import json
import os

DATUM = (
    372.0  # the game's height zero: Lake Geneva's level (y = altitude - 372 everywhere in the game)
)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def site():
    """The settings of the castle being built (written by castle.py into the build folder)."""
    return json.load(open("site.json"))


def site_dir(s):
    return os.path.join(HERE, "sites", s["slug"])


# flags on the keep (site.json "flag"): rectangles along 0-1 from the pole, up 0-1, colour; fields and stripes, no emblems
FLAGS = {  # rectangles (along 0-1 from the pole, up 0-1, colour)
    "swiss": [
        (0, 0, 1, 1, (0.75, 0.02, 0.03)),
        (0.4, 0.2, 0.6, 0.8, (0.9, 0.9, 0.9)),
        (0.2, 0.4, 0.8, 0.6, (0.9, 0.9, 0.9)),
    ],
    "vaud": [(0, 0.5, 1, 1, (0.85, 0.85, 0.82)), (0, 0, 1, 0.5, (0.02, 0.30, 0.08))],
    "fribourg": [(0, 0.5, 1, 1, (0.03, 0.03, 0.03)), (0, 0, 1, 0.5, (0.88, 0.88, 0.86))],
    "valais": [(0, 0, 0.5, 1, (0.88, 0.88, 0.86)), (0.5, 0, 1, 1, (0.75, 0.02, 0.03))],
    "geneva": [(0, 0, 0.5, 1, (0.85, 0.7, 0.05)), (0.5, 0, 1, 1, (0.75, 0.02, 0.03))],
    "ticino": [(0, 0.5, 1, 1, (0.75, 0.02, 0.03)), (0, 0, 1, 0.5, (0.02, 0.15, 0.55))],
    "solothurn": [(0, 0.5, 1, 1, (0.75, 0.02, 0.03)), (0, 0, 1, 0.5, (0.88, 0.88, 0.86))],
    "zug": [
        (0, 0.67, 1, 1, (0.88, 0.88, 0.86)),
        (0, 0.33, 1, 0.67, (0.05, 0.3, 0.65)),
        (0, 0, 1, 0.33, (0.88, 0.88, 0.86)),
    ],
}
