"""Shared bits for the castle tool: the site settings (site.json in the build folder) and small helpers."""
import json, os

DATUM = 372.0           # the game's height zero: Lake Geneva's level (y = altitude - 372 everywhere in the game)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def site():
    """The settings of the castle being built (written by castle.py into the build folder)."""
    return json.load(open('site.json'))


def site_dir(s): return os.path.join(HERE, 'sites', s['slug'])


# flags on the keep (site.json "flag"): rectangles along 0-1 from the pole, up 0-1, colour; fields and stripes, no emblems
FLAGS = {  # rectangles (along 0-1 from the pole, up 0-1, colour)
    'swiss': [(0, 0, 1, 1, (.75, .02, .03)), (.4, .2, .6, .8, (.9, .9, .9)), (.2, .4, .8, .6, (.9, .9, .9))],
    'vaud': [(0, .5, 1, 1, (.85, .85, .82)), (0, 0, 1, .5, (.02, .30, .08))],
    'fribourg': [(0, .5, 1, 1, (.03, .03, .03)), (0, 0, 1, .5, (.88, .88, .86))],
    'valais': [(0, 0, .5, 1, (.88, .88, .86)), (.5, 0, 1, 1, (.75, .02, .03))],
    'geneva': [(0, 0, .5, 1, (.85, .7, .05)), (.5, 0, 1, 1, (.75, .02, .03))],
    'ticino': [(0, .5, 1, 1, (.75, .02, .03)), (0, 0, 1, .5, (.02, .15, .55))],
    'solothurn': [(0, .5, 1, 1, (.75, .02, .03)), (0, 0, 1, .5, (.88, .88, .86))],
    'zug': [(0, .67, 1, 1, (.88, .88, .86)), (0, .33, 1, .67, (.05, .3, .65)), (0, 0, 1, .33, (.88, .88, .86))],
}
