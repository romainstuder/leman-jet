# Castles from the survey

`castle.py` builds any Swiss castle for the game from swisstopo's open data, the way Château de Chillon was built:
give it a name, and about a minute later the castle is in `data/realistic.json` and in the game (reload the page).

```
W="--with opencv-python-headless --with scipy --with triangle"
uv run $W python tools/castle/castle.py "Château d'Aigle"
uv run $W python tools/castle/castle.py "Château de Gruyères" --walls plaster --render
uv run $W python tools/castle/castle.py "Schloss Thun" --flag none
uv run $W python tools/castle/castle.py "Grandson château" --slug grandson
uv run $W python tools/castle/castle.py chillon                  # rebuild one already set up
```

It needs Blender (found on the Mac in /Applications, or set `BLENDER=/path/to/blender`) and node (for the terrain).

## What it does

0. **Finds the castle** with swisstopo's place search: it looks for a _Historisches Areal_ (historic site) of that name,
   also trying "<town> château", "schloss", "castello", "burg". If the name is not found, give `--lonlat lon,lat`.
1. **Fetches** swissSURFACE3D (surface with buildings, 0.5 m), swissALTI3D (ground, 0.5 m) and SWISSIMAGE (10 cm aerial
   photo) for a square round it (`--size`, 240 m). The photo is shifted onto the survey; trees are taken out.
2. **Outline**: where the surface stands 3 m above the ground: the buildings reaching within `--core` metres (25) of the
   point, cut to `--radius` (80), so a town's houses stay out. If nothing is that close (the point is often the middle
   of the castle's grounds), the most massive building near it. swissTLM3D's outlines can sit metres off the walls.
   2b. **swisstopo's building model** (`lod2.py`): swissBUILDINGS3D 3.0 models every Swiss building with its real roofs
   (hips, dormers, pyramids, cones), measured from stereo aerial photos. The map-sheet tile is downloaded into the
   build folder (`sb3d/`, about 20 MB) and the buildings standing on the outline are taken (trees and neighbours stay
   out). If they cover at least 75 % of the surveyed castle, they **are** the castle: steps 3 and 4 are skipped and
   `fit_lod2.py` adds walls into the ground, eaves, chimneys, courtyards, bridges and the flag to them, and windows in
   regular rows with stone surrounds, sills and cross mullions (quoins on the corners of plaster walls).
   Otherwise (at Aigle the model lacks the main wings' roofs) the castle is fitted to the survey, steps 3 to 5.
   `--roof lod2` uses the model anyway, `--roof planes` never. It is read with `gdb3d.py` (pyogrio's own GDAL; nothing
   else to install).
3. **Roof faces**: the surface split into flat faces, each an exact plane. Where two faces meet at a ridge or hip the
   roof is the lower plane, at a valley the higher, so ridges are sharp. Where no face fits, the survey itself.
4. **Towers**: round towers get a cone on a cylinder; square towers (peaks the roof falls away from on every side) get an
   exact pyramid or hipped roof, their footprint traced from where the survey drops off their walls.
5. **Fit**: walls along the outline and wherever roofs step down; eaves with a dark underside; windows and arrow slits;
   machicolation galleries round the towers and along tall walls; battlements on open wall-walks; chimneys; covered
   bridges from `site.json`; a flag on the keep. Walls reach 6 m below the ground, so the castle never floats on the
   game's coarser terrain.
6. **Model** in Blender: roofs from the aerial photo (warmed up), walls in a generated limestone texture (`stone.png`,
   `stone_tex.py`) or lime render (`plaster.png`, `plaster_tex.py`, with `--walls plaster`), colours toned for the game's light: `data/real_<slug>_base.glb`.
7. **Walls list** for photos (`sites/<slug>/walls_plan.json`) and **landmarks** (`landmarks.json`: tower tops).
8. **Photos** marked on walls, if any: `data/real_<slug>.glb`.
9. **Terrain**: where the game has no real elevation data it uses made-up hills (at Aigle they stood 750 m too high), so
   it fetches swissALTI3D for 2 km round the castle (`data/dem_castle_<slug>`) and re-bakes the height maps
   (`node tools/bake.js`). Skip with `--no-terrain`.

10. **Pictures** (`--render`, or `castle.py <slug> --from render`): the castle in its setting, rendered in Blender
    (Cycles): 2 km of terrain with the aerial photo, a 3 km horizon, swisstopo's buildings of the town, trees from the
    survey, the lake, a physical sky and afternoon sun, a light haze. Six views: four round it, one from above and one at
    eye level from the most open spot 35-150 m from its walls that sees it. `--render quick` (about 2 min),
    `--render good` (default, 1920x1200), `--render best` (3200x2000, slow). Pictures in `build/castles/<slug>/render/`,
    all six on `<slug>_all.jpg`. The terrain tiles (about 60 MB) are downloaded once into the same folder.

## Villages and towns

```
uv run $W python tools/castle/castle.py "Gruyères" --slug gruyeres_village --village --lonlat 7.0817,46.5839 --radius 260 --size 640
```

`--village` builds every building within `--radius` of the point from swisstopo's model instead of one castle: walls
rendered in seven house colours, windows with white frames, a cross and (two houses in three) painted shutters, a door
and shop windows on the ground floor of walls that face a street, eaves and chimneys. The aerial photo is laid on the
ground (`tools/swisstopo/fetch_ortho.py`, `data/ortho_<slug>/`), people walk the paths, and castles built with this tool
inside the area keep their own models (`tools/realistic/protect.json`). `site.json` can add:

- `"replaces": "gruyeres"`: hide the game's hand-built town there (and its collision boxes),
- `"signs": [{"text": "...", "address": "Rue ..., 1663 Gruyères"}]`: a painted signboard on an iron bracket over the
  door of the house at that address (found with swisstopo's address search), lettered on both sides,
- `"area_lonlat": [[lon, lat], ...]`: a polygon instead of the circle.

Gruyères is set up this way (`sites/gruyeres_village`), with signs for the HR Giger Museum (Château St-Germain) and the
HR Giger Bar opposite. Only their buildings and signs: Giger's sculptures and the bar's interior are his artworks and are
not reproduced. `--render` gives the village from all round, one view down its main street and one of each sign.

It also writes the castle into `tools/realistic/protect.json`, so a town rebuilt with `make_realistic.py` leaves it out.

Run a single step again with `--from` (fetch, outline, facets, towers, fit, build, walls, marks, render); `--refetch` downloads
the survey and terrain again.

## Settings: `sites/<slug>/site.json`

Everything given on the command line is kept there; edit it and run `castle.py <slug>` again.

- `name`, `lon`, `lat`: the castle and its point.
- `size` (m), or `half`: `[east-west, north-south]` half-sizes for a box that is not square.
- `radius`, `core`: see the outline step.
- `flag`: `swiss`, `vaud`, `fribourg`, `valais`, `geneva`, `ticino`, `solothurn`, `zug` or `none` (fields and
  stripes only, no emblems). Left out, it is the canton's, from the place search, else `swiss`.
- `walls`: `stone` (default) or `plaster` (Gruyères, Blonay).
- `roof`: `auto` (default), `lod2` or `planes`: see step 2b. Chillon keeps `planes`, its photos were marked on those walls.
- `machicolations`: `true` adds galleries under tall eaves to a castle built from swisstopo's model.
- `replaces`: a hand-built model the game should hide: `chillon` or `blonay`.
- `bridges`: covered wooden bridges, traced from the aerial photo: ends `a`, `b` (LV95), `half` width, `ridge`, `eave`
  and `deck` heights above sea level, `pier` (true/false). Chillon's is the example.

## Photos on the walls

First get openly licensed photos: `castle.py <slug> --photos` (or `tools/realistic/fetch_photos.py <slug>`), into
`data/photos_<slug>/`. Then either:

- **Name landmarks** (quickest): give the pixel positions of five or more tower tops from `landmarks.json` in a photo;
  `solve_photo.py` works out where the camera stood and draws every wall facing it on `sites/<slug>/check_<photo>.jpg`:

  ```
  uv run --with opencv-python-headless python tools/castle/solve_photo.py chillon commons_87770.jpg \
      round_1=836,322 round_2=1068,368 round_3=1157,405 turret_1=328,388 square_3=600,255
  uv run ... solve_photo.py chillon commons_87770.jpg ... --walls 22,21,20,19,17
  ```

  The towers are numbered from south to north. A mean error under about 5 px is a good fit.

- **Click corners**: serve the repository (`uv run python -m http.server 8000`) and open
  http://localhost:8000/tools/castle/mark.html?castle=chillon. Pick a photo, a wall on the plan, click its four corners;
  download `marks.json` into `sites/<slug>/`.

Then `castle.py <slug> --from marks` puts them on the model and credits the authors in the game and in
`sites/<slug>/CREDITS_photos.md`. Marks remember where their wall was, so they survive a rebuild that changes the walls.

## Castles built so far

| slug     | castle              | notes                                                                                         |
| -------- | ------------------- | --------------------------------------------------------------------------------------------- |
| chillon  | Château de Chillon  | covered bridge, Vaud flag, south front and lake side from two Commons photos                  |
| aigle    | Château d'Aigle     | keep, corner towers, real terrain round it (fitted: swisstopo's model lacks the wings' roofs) |
| blonay   | Château de Blonay   | swisstopo's model, plaster, Vaud flag, hides the hand-built castle                            |
| gruyeres | Château de Gruyères | swisstopo's model, plaster, Fribourg flag                                                     |

Data © swisstopo (open government data: swissSURFACE3D, swissALTI3D, SWISSIMAGE, swissBUILDINGS3D 3.0). Photos © their authors, under the licences in `photos.json`.
