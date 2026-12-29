# Realistic areas

Turn any Swiss place into the kind of scene Dorigny has: aerial-photo ground, every building at its real height with its
real roof colour, facades with relief and shine, and people walking the paths.

```
uv run python tools/realistic/make_realistic.py "Delémont"
uv run python tools/realistic/make_realistic.py "Vevey" --size 2000
```

Run it from the repository root, then reload the page. To start there, also run
`uv run python tools/swisstopo/add_start.py "<place>" --no-fetch`.

## What it does

1. Finds the place and fetches its official data, if not already there (`tools/swisstopo/fetch_swisstopo.py`).
2. Fetches the aerial photos for the square (`tools/swisstopo/fetch_ortho.py`, SWISSIMAGE 10 cm, at 0.5 m).
3. Measures every building: the surface model (swissSURFACE3D, roofs included) minus the ground (swissALTI3D) gives its
   height; a roof whose top stands well above its eaves is pitched, otherwise flat.
4. Builds one model in Blender (`build_realistic.py`): walls with facade textures chosen by height and size; hipped roofs
   on pitched buildings; low flat roofs textured with the aerial photo itself; pitched and tall roofs in their own colour,
   measured on the photo (a tall building leans in an aerial photo, so its photo would not sit on its roof).
5. Lists the area in `data/realistic.json`. The game loads the model, keeps the plain footprints as solid walls but stops
   drawing them, and sends people out on the paths.

Hand-made landmarks keep their place: buildings inside any `tools/montreux/*_footprints.json` outline are left out.

## Options

- `--size` side of the square in metres (default 2500). About 2 000 buildings per km² in a town centre; 2.5 km is ~10 MB.
- `--slug` reuse an area fetched under another name (e.g. `--slug dorigny` for Ecublens).
- `--force` redo every step.

Needs Blender 4.2 or later (`blender` on the PATH, `/Applications/Blender.app`, or `BLENDER=/path/to/blender`), plus
`rasterio pyproj numpy opencv-python requests shapely pillow`.

Data © swisstopo, open government data (https://www.geo.admin.ch/terms-of-use).

## A town with its airport, real forests, chalets

- `--center lon,lat` puts the middle of the square where you like; `--name` sets the name shown:
  `make_realistic.py "Sion" --center 7.3430,46.2262 --size 5000 --res 0.6` takes in the town and its airport.
- `trees.py <area> [--grow 600]` plants every tree of the laser survey where it stands, at its real height
  (`data/trees_<area>.bin`), in place of the scattered ones.
- `fetch_ortho.py <area> --bbox ... --tile 512 --res 1 --ring` adds coarser aerial photos round an area, for the mountains.
- `fetch_swisstopo.py ... --fine` keeps the 10 m relief in the game (cliffs). It also reads lakes, ponds and hard runways;
  the seaplane lands on both.
- Chalets: `tools/castle/castle.py "Hameau de Tanay" --slug tanay_hamlet --village --walls wood --lonlat ...`;
  ruins with bare walls (Tourbillon): `--roof model --core 48`.
- Terrain: `data/dem_regio_base` (90 m) and `data/dem_regio_leman` (40 m) are real relief for the whole region, under all
  detailed areas (`fetch_regio.py`); `tools/bake.js` blends neighbouring areas into each other.
