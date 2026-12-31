"""The map and castle tools, on small made-up data: no download."""

import ast
import gzip
import io
import json
import pickle
import runpy
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
for folder in ("castle", "swisstopo"):
    sys.path.append(str(TOOLS / folder))


def test_every_request_has_a_timeout_and_a_status_check():
    bad = []
    for f in sorted(TOOLS.rglob("*.py")):
        text = f.read_text()
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func)
            if name == "requests.get" and not any(k.arg == "timeout" for k in node.keywords):
                bad.append(f"{f.name}:{node.lineno} has no timeout")
            if name.startswith("requests.get(") and name.endswith(".json"):
                bad.append(f"{f.name}:{node.lineno} reads the answer without checking its status")
        if text.count("requests.get(") > text.count(".raise_for_status()"):
            bad.append(f"{f.name}: fewer status checks than requests")
    assert not bad


def test_a_server_error_is_reported_as_one(monkeypatch):
    import fetch_ortho

    class Down(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b"<html>down</html>")

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Down)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(fetch_ortho, "STAC", f"http://127.0.0.1:{server.server_port}/items")
        with pytest.raises(requests.HTTPError, match="503"):
            fetch_ortho.sheets((2560000, 1140000, 2560100, 1140100))
    finally:
        server.shutdown()
        server.server_close()


def area(path, bbox, flags):
    """An official map piece holding one road, the same in every piece but for its bridge flags."""
    road = dict(
        type="Feature",
        properties=dict(kind="road10", name="Rue", z=[400, 401, 402], b=flags),
        geometry=dict(type="LineString", coordinates=[[6.90, 46.45], [6.91, 46.45], [6.92, 46.45]]),
    )
    meta = dict(replaces=True, source="test", bbox_wgs84=bbox)
    path.write_text(json.dumps(dict(metadata=meta, features=[road])))


def test_merge_writes_a_shared_road_once(tmp_path):
    area(tmp_path / "swisstopo_a.geojson", [6.80, 46.40, 6.905, 46.50], [1, 0, 0])
    area(tmp_path / "swisstopo_b.geojson", [6.895, 46.40, 7.00, 46.50], [0, 0, 1])
    out = tmp_path / "features.json"
    subprocess.run(
        [sys.executable, TOOLS / "mapextract" / "merge.py", "--in", tmp_path, "--out", out]
        + ["--geo", tmp_path / "none.json"],
        check=True,
        capture_output=True,
    )
    roads = json.loads(gzip.decompress(out.read_bytes()))["roads"]
    assert len(roads) == 1
    assert roads[0]["b"][2] == 1  # the piece that holds the point well inside decides


@pytest.mark.parametrize("village", [False, True])
@pytest.mark.parametrize("answer", ["error", "no tile"])
def test_no_building_model(tmp_path, monkeypatch, village, answer):
    """Without a model from swisstopo a castle goes back to the survey; a village stops and keeps its files."""
    import gdb3d

    def tiles(*_):
        if answer == "error":
            raise OSError("offline")
        return [], []

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gdb3d, "tiles", tiles)
    Path("site.json").write_text(json.dumps(dict(slug="x", name="x", area=village)))
    Path("box.json").write_text(json.dumps(dict(e0=0, n0=0, e1=1, n1=1)))
    Path("lod2.json").write_text("{}")
    Path("outline.pkl").write_bytes(pickle.dumps("old model"))
    Path("outline_dsm.pkl").write_bytes(pickle.dumps("survey"))
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(TOOLS / "castle" / "lod2.py"), run_name="__main__")
    outline = pickle.loads(Path("outline.pkl").read_bytes())
    if village:
        assert "stopping" in str(stop.value.code)
        assert (Path("lod2.json").exists(), outline) == (True, "old model")
    else:
        assert stop.value.code == 0
        assert (Path("lod2.json").exists(), outline) == (False, "survey")


def test_no_matching_file_is_said_so(monkeypatch):
    import fetch_swisstopo

    monkeypatch.setattr(fetch_swisstopo, "stac_items", lambda coll, bbox: [])
    with pytest.raises(SystemExit, match="no matching file in some.collection"):
        fetch_swisstopo.latest_asset("some.collection", [6, 46, 7, 47], lambda k: True)


@pytest.fixture
def ktx2():
    sys.path.append(str(TOOLS))
    import ktx2

    if not ktx2.find(fetch=False):
        pytest.skip("no ktx program: any use of tools/ktx2.py fetches it")
    return ktx2


def flag(size=(64, 64)):
    """Red above, blue below."""
    im = Image.new("RGB", size, (200, 30, 30))
    im.paste((30, 30, 200), (0, size[1] // 2, size[0], size[1]))
    return im


def test_ktx2_tile_comes_back_the_right_way_up(ktx2, tmp_path):
    folder = tmp_path / "ortho_x"
    folder.mkdir()
    flag().save(folder / "1_-2.jpg", quality=95)
    man = tmp_path / "ortho.json"
    man.write_text(json.dumps({"x": {"dir": "data/ortho_x", "tiles": [[1, -2]]}}))
    ktx2.tiles(folder)
    assert [f.name for f in folder.iterdir()] == ["1_-2.ktx2"]
    assert json.loads(man.read_text())["x"]["ext"] == "ktx2"
    im = ktx2.read_tile(folder, 1, -2)
    assert im.getpixel((32, 8))[0] > 150 and im.getpixel((32, 56))[2] > 150
    assert ktx2.read_tile(folder, 5, 5) is None


def test_half_fetched_photos_are_fetched_again(ktx2, tmp_path, monkeypatch):
    monkeypatch.setattr(ktx2, "ROOT", tmp_path)
    (tmp_path / "data" / "ortho_x").mkdir(parents=True)
    assert not ktx2.fetched("x")  # broken off: the folder is there, the area is not listed
    (tmp_path / "data" / "ortho.json").write_text(json.dumps({"x": {}, "y": {}}))
    assert ktx2.fetched("x")
    assert not ktx2.fetched("y")  # listed, but the photos are gone


def test_ktx2_model_and_its_jpeg_copy(ktx2, tmp_path):
    buf = io.BytesIO()
    flag((62, 33)).save(buf, "JPEG")  # sides that are no multiple of 4
    J = dict(
        asset=dict(version="2.0"),
        images=[dict(bufferView=1, mimeType="image/jpeg")],
        textures=[dict(source=0, sampler=0)],
        materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))],
        bufferViews=[dict(buffer=0), dict(buffer=0)],
    )
    glb, copy = tmp_path / "a.glb", tmp_path / "b.glb"
    ktx2._write(glb, J, [b"mesh", buf.getvalue()])
    ktx2.model(glb)
    once = glb.read_bytes()
    J, B = ktx2._read(glb)
    assert J["images"][0]["mimeType"] == "image/ktx2"
    assert J["textures"] == [dict(sampler=0, extensions={ktx2.EXT: dict(source=0)})]
    assert J["extensionsRequired"] == [ktx2.EXT]
    assert B[:4] == b"mesh"
    ktx2.model(glb)
    assert glb.read_bytes() == once
    ktx2.plain(glb, copy)
    J, B = ktx2._read(copy)
    v = J["bufferViews"][1]
    im = Image.open(io.BytesIO(B[v["byteOffset"] : v["byteOffset"] + v["byteLength"]]))
    assert (im.format, im.size) == ("JPEG", (64, 32))
    assert J["textures"] == [dict(sampler=0, source=0)] and "extensionsRequired" not in J
