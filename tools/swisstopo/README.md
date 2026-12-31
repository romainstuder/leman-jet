# Official swisstopo data (tools/swisstopo)

`fetch_swisstopo.py` pulls official open data for an area, so nothing has to be read off map images:

- **swissALTI3D**: the real terrain. The 2 m tiles are averaged to a 10 m grid in game coordinates and written to `data/dem_<area>.json` and `.bin`. The tiles themselves, about 1 MB per km², are kept in `data/cache`.
- **swissTLM3D**: the landscape model, written to `maps/extracted/swisstopo_<area>.geojson`. It holds:
  - roads and paths with their real elevation at every vertex, plus bridges and tunnels (where the road leaves the ground)
  - railways
  - building footprints
  - streams
  - forest
  - place and local names

  It is read straight from the national geodatabase over HTTP, only for your area.

## Use

```
uv run python -m pip install pyogrio rasterio shapely pyproj numpy requests
uv run python tools/swisstopo/fetch_swisstopo.py riviera                 # preset: Vevey – Villeneuve – Les Pléiades
uv run python tools/swisstopo/fetch_swisstopo.py lavaux --near "Cully" --size 8000
uv run python tools/mapextract/merge.py                                  # -> features.json
node tools/bake.js geo.json . && mv hmap_lake.bin.gz hmap_lake.bin && mv hmap_region.bin.gz hmap_region.bin
```

## Aerial photos on the ground

```
uv run python tools/swisstopo/fetch_ortho.py dorigny --bbox 6.555,46.513,6.592,46.530     # lon/lat box
uv run python tools/swisstopo/fetch_ortho.py geneve --near "Genève" --size 3000          # or around a place
```

This reads swisstopo's aerial photos (SWISSIMAGE, 10 cm) straight from the cloud-optimised files, resamples them onto the game
grid at 0.5 m per pixel (`--res`) and writes `data/ortho_<area>/<i>_<j>.ktx2` plus `data/ortho.json`. The game drapes the tiles
over the terrain and fades them out at the edge of the area. About 2.5 MB per km²; needs `opencv-python` as well.

## Add a start town anywhere in Switzerland

```
uv run python tools/swisstopo/add_start.py "Delémont"
uv run python tools/swisstopo/add_start.py "Sion" --size 6000
```

One command: it finds the place, fetches its detailed area (as above), fetches coarse real terrain (swissALTIRegio, via
`fetch_regio.py`) for the land between it and the lake region, picks the start points from the official data (a main street
for the car, open squares for walking and the helicopter, a spot on Lake Geneva for towns on its shore), writes them to
`data/starts.json`, then runs the merge and the bake. Reload the page and the town is in "Start in". Inland towns have no
jet ski, and the seaplane starts in the air. `--no-fetch` reuses data already fetched; `--no-bake` stops before the merge.

## How the game uses it

- **Terrain**: the real heights replace the modelled ones on land, blended over about 700 m at the edge of the area.
- **Roads**: inside the area, the official roads replace the game's own and keep their real elevation. Bridges get decks on piers, and tunnels get tubes and portals.
- **Buildings**: the generated Montreux and Blonay houses give way to the real footprints. The Blender landmarks (Montreux Palace, Marché couvert, Blonay castle…) stay.
- **Map pieces**: pieces read with `tools/mapextract` only fill gaps outside the official areas.

Data © swisstopo, open government data: https://www.geo.admin.ch/terms-of-use
