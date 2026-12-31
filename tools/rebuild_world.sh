#!/usr/bin/env bash
# rebuild_world.sh: every generated part of the world again, with the squares and settings the game uses today.
#
#   bash tools/rebuild_world.sh map        # real terrain, roads, buildings, names  -> hmap*.bin, features.json, data/tracks.json
#   bash tools/rebuild_world.sh towns      # towns with aerial photos and real houses, trees of Tanay (needs Blender)
#   bash tools/rebuild_world.sh castles    # castles and villages (needs Blender)
#   bash tools/rebuild_world.sh models     # the hand-built Montreux, Blonay, Geneva and Dorigny (needs $BPY, see below)
#   bash tools/rebuild_world.sh all        # map, castles, towns
#
# What is already there is kept: a stopped run carries on where it was. To start from nothing, move these away first:
#   map:   data/dem_*  maps/extracted      towns: data/ortho_<area>
# Never delete these, no script makes them: geo.json, data/starts.json, tools/geo_core.js, tools/castle/sites,
# tools/realistic/protect.json and index.html.
# The squares are given as coordinates, not names: a name search can answer with another point than last time.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-uv run python}
S=tools/swisstopo

area()  { [ -s "data/dem_$1.json" ] && [ -s "maps/extracted/swisstopo_$1.geojson" ] || { echo "== $1"; $PY $S/fetch_swisstopo.py "$1" --bbox "$2" ${3:-}; }; }
regio() { [ -s "data/dem_$1.json" ] || { echo "== $1"; $PY $S/fetch_regio.py "$1" --game="$2" --step "$3"; }; }

map() {
  mkdir -p data maps/extracted
  # coarse relief under everything
  regio regio_base     -60000,-46000,129990,69920    90
  regio regio_leman    -42000,-20000,44000,27000     40
  regio regio_lacote   -41000,-19000,-4000,9000      40
  regio regio_sion     51661,9241,70051,27751        30
  regio regio_tanay    15770,-1172,35240,12448       30
  regio regio_delemont 35831,-132048,83801,-45018    90
  # detailed squares (LV95 metres)
  area riviera   2551500,1138500,2562500,1152000
  area geneva    2495959,1113840,2503959,1121840
  area lausanne  2534618,1149347,2542618,1157347
  area ecublens  2528383,1149414,2536383,1157414
  area dorigny   2531639,1150910,2535667,1154312
  area morges    2524829,1149016,2530329,1154516
  area cully     2541456,1144888,2549456,1152888
  area grandvaux 2542410,1147522,2547910,1153022
  area chardonne 2550912,1145239,2555612,1149939
  area gruyeres  2568714,1154900,2576714,1162900
  area delemont  2587878,1242763,2595878,1250763
  area vouvry    2553725,1127888,2561725,1135888
  area tanay     2551434,1130663,2555934,1135163 --fine
  area sion      2589371,1116172,2595871,1122672
  # terrain only: it closes the gap between Cully and Chardonne
  [ -s data/dem_chexbres.json ] || { echo "== chexbres"; $PY $S/fetch_swisstopo.py chexbres --bbox 2546614.5,1145338.75,2552114.5,1150838.75 --skip-tlm; }
  # the valley comes last: it leaves out what the squares above already hold
  [ -s maps/extracted/swisstopo_chablais.geojson ] || $PY $S/fetch_valley.py chablais --to 7.085,46.122
  $PY $S/fetch_tracks.py
  bake
}

bake() { $PY tools/mapextract/merge.py; node tools/bake.js geo.json .; }

town() { echo "== $1"; $PY tools/realistic/make_realistic.py "$2" --slug "$1" --name "$3" --center "$4" --size "$5" --res "$6"; }
towns() {
  town delemont  "Delémont"  "Delémont"     7.34983,47.36345 2500 0.5
  town riviera   "Blonay"    "Blonay"       6.89410,46.46607 6000 0.75
  town grandvaux "Grandvaux" "Grandvaux"    6.71645,46.49380 4000 0.5
  town chardonne "Chardonne" "Chardonne"    6.82749,46.47672 3200 0.5
  town morges    "Morges"    "Morges"       6.49858,46.50926 4000 0.5
  town sion      "Sion"      "Sion"         7.34300,46.22620 5000 0.6
  town tanay     "Vouvry"    "Lac de Tanay" 6.83700,46.34600 3000 0.5
  # the coarser photos round it; ortho.json has "fine" for Tanay once they are there
  $PY -c 'import json, sys; sys.exit("fine" not in json.load(open("data/ortho.json"))["tanay"])' ||
    $PY $S/fetch_ortho.py tanay --bbox 6.7907,46.3126,6.8841,46.3769 --tile 512 --res 1 --ring
  $PY tools/realistic/trees.py tanay --grow 600
  $PY -c 'import sys; sys.path.append("tools"); import ktx2; sys.exit(not ktx2.fetched("dorigny"))' ||
    $PY $S/fetch_ortho.py dorigny --bbox 6.555,46.513,6.592,46.530
}

castles() {   # settings: tools/castle/sites/<castle>/site.json
  for c in aigle blonay gruyeres valere gruyeres_village tanay_hamlet; do echo "== $c"; $PY tools/castle/castle.py $c; done
  # these two have photos on their walls; without the photos the walls would come out bare
  for c in chillon tourbillon; do echo "== $c"; $PY tools/castle/castle.py $c --photos; done
}

models() {   # a Python that has Blender inside:  python3.13 -m pip install bpy pillow
  local B=${BPY:-python3.13}
  ( cd tools/montreux
    $B build.py;         $B bake_export.py                                 # writes ../../montreux.glb itself
    $B build_blonay.py;  $B bake_blonay.py;  mv blonay.glb ../../
    $B build_geneva.py;  $B bake_geneva.py;  mv geneva.glb ../../
    $B build_dorigny.py; $B bake_dorigny.py; mv dorigny.glb ../../ )
}

case "${1:-}" in
  map|towns|castles|models|bake) "$1" ;;
  all) map; castles; towns; bake ;;
  *) sed -n '2,16p' "$0"; exit 1 ;;
esac
echo "done: reload the page"
