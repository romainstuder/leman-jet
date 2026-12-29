> **Superseded by `tools/castle/`**, which builds any castle the same way (`castle.py chillon` rebuilds this one,
> with its bridge, flag and photo marks in `tools/castle/sites/chillon/`). These scripts are kept for reference.
> The model in `data/` is built by `tools/castle/`, so put photo marks on it with
> `uv run python tools/castle/apply_marks.py chillon`. The `apply_marks.py` here only works on a model from
> `build_chillon.py`, and stops with a message on any other.

# Château de Chillon from the survey

The castle is built from swisstopo's measurements, as clean architectural shapes:

- **Outline**: where the surveyed surface (swissSURFACE3D, 0.5 m) stands 3 m above the ground. swissTLM3D's building
  outlines sit up to 2.5 m off the surveyed walls here (the round towers fall outside them), so they only say where to look.
- **Roofs**: the surveyed surface is split into flat faces (two passes: clear faces first, then smaller and rougher ones),
  each fitted with an exact plane. Where two faces meet at a ridge or a hip the roof is the lower of their planes, at a
  valley the higher, so ridges and hips come out sharp instead of rounded. Where no face fits (about 70 m²), the survey
  itself is used.
- **Towers**: a cone fitted to each round tower; an exact pyramid or hipped roof fitted to each square tower (the keep,
  the Tour du Duc and one at the north-west end), found as peaks the roof falls away from on every side.
- **Walls**: vertical, along the outline and wherever one roof steps down to another, with eaves (0.45 m overhang, dark
  underside), rows of windows and arrow slits on the towers.
- **Defences**: machicolation galleries (a band standing 0.5 m out on two-step corbels, dark openings below) round the
  round towers under their flared roofs, round the Tour du Duc, and along the tall land-side walls. Battlements are added
  on open, level wall-walks; Chillon's are roofed, so it has none.
- **Details**: 13 chimneys (small peaks standing clear above the fitted roofs), the covered wooden bridge over the moat
  to the gate (traced from the aerial photo and the survey), and the Vaud flag on the keep.
- **Colours**: roofs and courtyards from the 10 cm aerial photo (SWISSIMAGE, shifted onto the survey), a little warmer for
  the roofs; walls in a generated limestone texture (`stone_tex.py`); toned for the game's bright light.

To rebuild it (Blender for step 6; the extra packages come with `--with`):

```
mkdir -p build/chillon && cd build/chillon
W="--with opencv-python-headless --with scipy --with triangle"
uv run $W python ../../tools/chillon/fetch_chillon.py ../../maps/extracted/swisstopo_riviera.geojson
uv run $W python ../../tools/chillon/outline_dsm.py
uv run $W python ../../tools/chillon/facets.py
uv run $W python ../../tools/chillon/cones.py          # round and square towers (about a minute)
uv run $W python ../../tools/chillon/fit_chillon.py
blender -b --python ../../tools/chillon/build_chillon.py -- chillon_mesh3.json ortho_roof.jpg ../../tools/chillon ../../data/real_chillon_base.glb
uv run $W python ../../tools/chillon/walls_plan.py ../../tools/chillon/walls_plan.json
cd ../.. && uv run python tools/chillon/apply_marks.py tools/chillon/marks.json
```

The last step puts the photos marked on walls onto the model (below) and writes `data/real_chillon.glb`, which the game
loads (`data/realistic.json`, entry `chillon`), hiding its older hand-built castle. `prep_chillon.py` (the first version,
which draped the raw survey and looked melted) is no longer used.

## Photos on the walls

Public photos don't record where the camera was precisely enough to project them by themselves (`chillon_photos.py` tried:
2 of 160 wall panels came out clean). So you show the computer where each wall is in a photo, by clicking its four corners.

1. Serve the repository folder and open the marking page:

   ```
   uv run python -m http.server 8000
   ```

   then http://localhost:8000/tools/chillon/mark.html in your browser.

2. Pick a photo on the left. The list shows the photos from `data/photos_chillon` that look at the castle, Commons
   first. The plan on the right shows where the camera stood, or on the plan's edge, in its direction.
3. Click the wall you see on the plan. The orange dot is its left end as you face it from outside.
4. Click its four corners on the photo, in order: bottom-left, bottom-right, top-right, top-left. Bottom is where the
   wall meets the water, the rock or a lower roof; top is where the roof or the walkway starts. Scroll to zoom, drag to
   move, drag a corner to adjust. The "Straightened" box shows the result: windows should come out square.
5. If one end is hidden (trees, a boat), mark the part you see and say which part it is with the width and height
   fields (in % of the width from the left end, in metres above the lake).
6. "Save this wall", then the next wall. Your marks are kept in the browser; "Download marks.json" and move it to
   `tools/chillon/marks.json`.
7. Put them on the model:

   ```
   uv run python tools/chillon/apply_marks.py tools/chillon/marks.json
   ```

   This writes `data/real_chillon.glb` (starting each time from `data/real_chillon_base.glb`, the model without photos)
   and adds the photo authors to `data/realistic.json`, which the game shows on its start screen, and to
   `tools/chillon/CREDITS_photos.md`. Reload the game.

### Or name landmarks instead of clicking corners

`solve_photo.py` places the corners for you. Give the pixel position of five or more landmarks from `landmarks.json`
(tower tops, turrets, the keep's and the Tour du Duc's roof apexes) in a photo; it works out where the camera stood and
its focal length, draws every wall facing it on `check_<photo>.jpg`, and with `--walls` adds the walls you pick:

```
W="--with opencv-python-headless"
uv run $W python tools/chillon/solve_photo.py commons_87770.jpg tower_south=836,322 tower_middle=1068,368 \
    tower_north=1157,405 turret_south=328,388 duc_apex=600,255
uv run $W python tools/chillon/solve_photo.py commons_87770.jpg ... --walls 15,14,13,12,11,10,9
```

Pick walls that are clear of trees, boats and the bridge in that photo. A mean error under about 5 px is a good fit.

Walls not marked keep the stone. A wall marked on several photos gets them in the order saved, the last on top, so a
photo of one end and another of the other end combine. `marks.json` holds the lake-side walls 16 to 19 (photo by Pmau, CC BY-SA 4.0) and the south front with the
fresco, the turret and the Tour du Duc, walls 9 to 15 (photo by Benjamin Gimmel, CC BY-SA 3.0, placed with
`solve_photo.py`). The model's own windows are removed where a photo covers the wall.

Only openly licensed photos are in `data/photos_chillon` (Wikimedia Commons with a free licence, Mapillary under CC BY-SA
4.0), and each one used is credited.

`walls_plan.json` (the 48 walls) comes from `walls_plan.py`, run in the build folder after `fit_chillon.py`. The wall ids
stay the same as long as the survey does; if you rebuild from newer survey data, check your marks on the page.

Data © swisstopo (open government data). Photos © their authors, under the licences listed in `photos.json`.
