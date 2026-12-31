# Léman Jet

A 3D browser game on Lake Geneva: ride a jet ski, drive a supercar on the lakeside roads, fly a seaplane up the Rhône valley and over Gruyères, and go snowshoeing at Les Pléiades in winter.

The region is a 1:4 model in true proportions: the real shoreline and roads, mountain heights from the Jura to the Valais, and landmarks at their true size. Vehicles cover ground four times faster than their real counterparts, and the speedometer shows model km/h.

Open `index.html` through a web server (GitHub Pages works). Opening the file straight from disk won't work, because the page loads its data with `fetch`:

- `geo.json`: shoreline, roads and the Swiss–French border.
- `hmap.json`, `hmap_lake.bin`, `hmap_region.bin`: terrain height grids (25 m round the lake, 90 m for the wider region), gzip-compressed 16-bit heights decoded in the browser.
- `features.json` (optional): official swisstopo roads, railways, buildings, streams, forests and names (`tools/swisstopo`), plus anything read from topographic map pieces (`tools/mapextract`).
- `data/dem_*.json`, `data/dem_*.bin`: real terrain (swissALTI3D) used when baking the height grids with `tools/bake.js`. Not in the repository, like `maps/extracted/` (the map data behind `features.json`): the game does not need them, only the build tools do. Recreate them with `tools/swisstopo` and `tools/mapextract`.
- `hmap_*.bin` (the others): finer terrain grids for the towns, valleys and castles listed in `hmap.json`.
- `montreux.glb`, `blonay.glb`, `geneva.glb`, `dorigny.glb`: hand-built models, made in Blender with ambient occlusion baked in Cycles.
- `data/starts.json`: the start towns added with `tools/swisstopo/add_start.py`.
- `data/realistic.json`, `data/real_*.glb`, `data/trees_*.bin`: towns, castles and surveyed trees (`tools/realistic`, `tools/castle`).
- `data/ortho.json`, `data/ortho_*/`: aerial photos draped on the ground (`tools/swisstopo/fetch_ortho.py`).
- `data/tracks.json`: the mine-cart runs (`tools/swisstopo/fetch_tracks.py`).

## Montreux

The lakefront and town of Montreux are modelled in Blender from photographs and plans, at true size: the Montreux Palace (1906) with its domed end pavilions, the Grand Hôtel Suisse Majestic (1870), the Eden Palace, the Casino, the cast-iron Marché couvert (1891–92) with a bronze figure on its plinth, and the Gothic church of Saint-Vincent above the old village of Les Planches. Thirteen town and old-town building types are instanced across the slope, and the quays get railings, lamps, palms, flower beds, plane trees and benches. Pick **Montreux** in _Views_ to orbit it.

## Blonay and the A9

Blonay sits above Vevey with its castle on a rock spur: the square 12th-century keep, the 15th-century wings, a corner tower, the enclosure with its gate house and the chapel, plus the village's farmhouses and orchards. The road up from Montreux follows the real route through Chailly and Brent, taken from OpenStreetMap.

The A9 motorway from Lausanne-Vennes to Villeneuve and the Rhône plain uses the full OpenStreetMap geometry with its bridge and tunnel tags. Bridges are concrete decks on twin-column piers (the Viaduc de Chillon is about 2 km long), and tunnels have portals, a lit tube and a hill raised over them in the terrain. Pick **Blonay** or **A9** in _Views_, or drive them.

To rebuild `montreux.glb` you need Python 3.13 with `pip install bpy pillow`, then, from `tools/montreux`:

```
uv run python tex.py           # draws the facade, roof and stone textures into tex/
python3.13 build.py      # models everything into montreux.blend
python3.13 bake_export.py # bakes AO in Cycles and writes ../../montreux.glb
python3.13 render.py quay 64  # optional: Cycles preview render
python3.13 build_blonay.py && python3.13 bake_blonay.py   # Blonay castle and village (writes blonay.glb here)
```

`tools/bake.js` and `tools/geo_core.js` rebuild the terrain grids (`node tools/bake.js geo.json .`, which writes `hmap.json` and the `hmap_*.bin` files the game loads).

Runs on WebGPU where the browser supports it, with an automatic WebGL 2 fallback. Uses [three.js](https://threejs.org) r187 from the jsDelivr CDN.

## The dragon

It flies exactly like the dragonfly: it hovers, lands on ground or water and reaches 1500 km/h. Hold B (or the FIRE button) to breathe fire on what lies ahead. The higher it flies, the steeper it aims; from more than about 400 m up the flames die out before the ground. Houses burn and turn black, fields and roads are scorched, and the lake only steams. Fires and smoke last until the page is reloaded, up to 360 seats of fire at once (160 in light mode); past that the oldest go out.

## The Enola Gay

Press O to open the hidden panel, which holds the mine cart and the Enola Gay, a B-29 that flies exactly like the seaplane. In the air, B (or the BOMB button) drops the bomb. From more than about 1100 m up it bursts 580 m above the ground, from lower down where it lands. After the white flash the pressure wave travels at the speed of sound, so the bang comes late, and houses and fields below catch fire as it passes. The mushroom cloud grows for several minutes and is gone after ten. The next bomb is ready 12 seconds after a burst, and up to three clouds (two in light mode) stand at once.

## Textures

New textures are KTX2: about the size of a JPEG, but they stay compressed in video memory and take an eighth of it there.
The tools write them through `tools/ktx2.py`, which fetches Khronos' `ktx` program once into `build/ktx`. All the models
and aerial photos hold KTX2. The game still reads JPEGs too; to convert a model, or an area's photos:

```
uv run python tools/ktx2.py model.glb data/ortho_sion
```

## Tests

```
uv run playwright install chromium   # once: the browser that plays the game
uv run pytest
```

`tests/test_tools.py` checks the map and castle tools on made-up data; `tests/test_game.py` plays the game in light mode in a headless browser. GitHub runs the linters and the tool tests on every push to `main`; the game's tests need a graphics card, so there they run only when started by hand (Actions > Tests > Run workflow).

## Controls

- Touch: drag on the left to steer or walk, drag on the right to look, BOOST button, FIRE on the dragon, and BOMB on the Enola Gay.
- Keyboard: W A S D or the arrows, Shift to boost, C to switch vehicle, B to breathe fire on the dragon or drop the bomb of the Enola Gay, O for the hidden panel, R to reset, Esc for the menu.

## Credits

- Shoreline and roads: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the Open Database Licence (ODbL).
- Swiss–French border traced from the Lake Geneva map at mapsgallery.com.
- Terrain, roads, buildings, streams, forests and names on the Riviera: © swisstopo (swissALTI3D, swissTLM3D), open government data.
- three.js © three.js authors, MIT licence.
