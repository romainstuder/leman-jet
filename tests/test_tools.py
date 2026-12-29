"""The map and castle tools, on small made-up data: no download."""

import ast
import gzip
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
