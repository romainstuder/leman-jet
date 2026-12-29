# Map extraction (tools/mapextract)

Turns a piece of a topographic map (a swisstopo screenshot or scan) into georeferenced features and adds them to the game.

## Setup (once, on the Mac)

```
brew install tesseract tesseract-lang
uv run python -m pip install -r tools/mapextract/requirements.txt
```

## Use

1. Save map pieces as images in `maps/source/` (PNG or JPG, north up, any zoom).
2. Extract each piece:

```
uv run python tools/mapextract/mapextract.py maps/source/pleiades.png --near "Les Pléiades"
```

This writes `maps/extracted/<name>.geojson` (WGS84) and `<name>_debug.png`, which shows what was recognised drawn over the map. It also prints a report: metres per pixel, the corner coordinates, how the position was found and what was counted.

3. Merge every extracted piece into the game:

```
uv run python tools/mapextract/merge.py
```

This writes `features.json`, which `index.html` loads at start if it is there.

## How it works

- **Features**, by colour and shape:
  - buildings: filled black blocks
  - roads: solid or cased grey lines
  - paths: dashed lines
  - streams: blue lines; lakes: blue areas; marsh: blue hatching
  - forest: green areas
  - contours: brown lines, with their elevation where a brown label is close
  - names and spot heights: read by OCR (Tesseract)
- **Scale**, from whichever comes first:
  - the 1 km grid, when two lines are visible
  - the names, combined with a building fit
  - `--mpp`, or a scale borrowed from pieces already extracted at the same zoom
- **Position**:
  1. The OCR'd names are looked up in the swisstopo gazetteer.
  2. The position most names agree on is kept, and snapped to the kilometre grid.
  3. It is refined by fitting the map's buildings to swisstopo's official footprints (VECTOR25). On the test pieces this lands within 2–3 m.
- **Names**: only those the gazetteer confirms reach the game, with swisstopo's spelling.
- **Merging**: `merge.py` drops roads that the main map already has, and duplicates where pieces overlap.

## When it can't place a piece

Give it help:

- `--near "<place>"` narrows the name search.
- `--mpp 0.83` sets metres per pixel, for example taken from another piece at the same zoom.
- `--ctrl x,y,lon,lat` twice or more gives control points: pixel → longitude, latitude.
- `--scale 25000 --dpi 300` works for a scan at a known print scale.

## See what has been processed

```
uv run python tools/mapextract/render_map.py                              # everything in features.json
uv run python tools/mapextract/render_map.py --near "Genève" --size 4000  # a 4 km square around a place
uv run python tools/mapextract/render_map.py --bbox 6.13,46.19,6.17,46.215 --mpp 0.5 --out maps/rade.png
```

This draws `features.json` (and the lake shore, border and other roads from `geo.json`) as a flat map PNG in `maps/`:
lake, forests, rivers, buildings, roads at their real width with bridges and tunnels, railways, the border, the boxes
covered by official swisstopo data and the place names, with a legend, a scale bar and the sources. It needs only
Pillow (`pip install pillow`). `--mpp` sets metres per pixel; otherwise the longest side is `--max-px` (4000).

## In the game

| Feature   | How it is drawn                                            |
| --------- | ---------------------------------------------------------- |
| Roads     | drivable roads                                             |
| Paths     | narrow gravel tracks (drivable)                            |
| Buildings | walls and hipped roofs on the terrain, with car collisions |
| Streams   | water ribbons                                              |
| Lakes     | flat water                                                 |
| Forests   | trees                                                      |
| Names     | floating labels                                            |

Buildings inside the hand-modelled Montreux zone, or next to existing houses, are skipped. Contours, marsh and spot heights are kept in `features.json` for later use.

Map data © swisstopo (open government data), names from the swisstopo gazetteer.
