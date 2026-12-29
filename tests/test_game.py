"""The game itself, in a headless Chromium (light mode). It needs the network: three.js comes from a CDN.

uv run playwright install chromium      once, for the browser
"""

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
GPU = ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-unsafe-webgpu"]
STATE = "[__leman.S.mode, __leman.S.veh]"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def game():
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(args=GPU)
            except Error as ex:
                if "Executable doesn't exist" not in str(ex):
                    raise
                pytest.skip("no browser: uv run playwright install chromium")
            page = browser.new_page(viewport={"width": 640, "height": 400})
            page.goto(f"http://127.0.0.1:{server.server_port}/index.html?lite", wait_until="commit")
            page.wait_for_function("window.__ready === true", timeout=90000)
            yield page
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def page(game):
    """The game at its menu; an error on the page during the test fails it."""
    errors = []
    listen = lambda e: errors.append(str(e))
    game.on("pageerror", listen)
    click(game, "menuBtn")
    yield game
    game.remove_listener("pageerror", listen)
    assert not errors


def click(page, name):
    page.evaluate("id => document.getElementById(id).click()", name)


def test_snow_left_before_it_is_built(page):  # first: later the mountain is there
    assert not page.evaluate("__snow.built")
    click(page, "snowBtn")
    click(page, "menuBtn")
    page.wait_for_timeout(500)
    assert not page.evaluate("__snow.built")
    click(page, "free")
    assert page.inner_text("#spd").endswith("km/h")


def test_ride_from_every_landmark(page):
    wrong = []
    for i in range(page.evaluate("__views.length")):
        click(page, "viewBtn")
        page.evaluate("i => __setView(i)", i)
        click(page, "vRide")
        name, mode, away = page.evaluate(
            "i => {const S = __leman.S, a = __views[i].at();"
            "return [__views[i].k, S.mode, Math.hypot(S.x - a.x, S.z - a.z)]}",
            i,
        )
        if (
            mode != "free" or away > 1000 and name != "Rhône"
        ):  # that ride starts at the river's mouth
            wrong.append((name, mode, round(away)))
        click(page, "menuBtn")
    assert not wrong


def test_space_presses_a_menu_button_but_not_in_play(page):
    page.focus("#free")
    page.keyboard.press("Space")
    assert page.evaluate(STATE) == ["free", "ski"]
    page.focus("#menuBtn")
    page.keyboard.press("Space")
    assert page.evaluate(STATE) == ["free", "ski"]


def test_c_changes_vehicle_once(page):
    click(page, "free")
    for _ in range(4):  # held down: the key repeats
        page.keyboard.down("c")
    page.keyboard.up("c")
    assert page.evaluate(STATE) == ["free", "car"]
    page.keyboard.press("Meta+c")
    page.keyboard.press("Control+c")
    assert page.evaluate(STATE) == ["free", "car"]


def test_race_start_is_locked(page):
    click(page, "raceBtn")
    start = page.evaluate("[__leman.S.x, __leman.S.z, __leman.S.h]")
    page.keyboard.down("a")
    page.keyboard.down("w")
    page.wait_for_timeout(1000)
    during = page.evaluate("[__leman.S.x, __leman.S.z, __leman.S.h, __leman.S.lock]")
    page.wait_for_function("__leman.S.lock <= 0", timeout=20000)
    page.wait_for_timeout(700)
    after = page.evaluate("__leman.S.h")
    page.keyboard.up("a")
    page.keyboard.up("w")
    assert 0 < during[3] < 3.2
    assert during[:3] == pytest.approx(start, abs=0.01)
    assert after != pytest.approx(start[2], abs=0.05)  # and it steers once the race is on


PLACE = """([x, z]) => new Promise(done => {
  const {S, C, heightAt} = __leman;
  S.x = x; S.z = z; C.v = 0; C.y = heightAt(x, z);
  setTimeout(() => done(Math.hypot(S.x - x, S.z - z)), 400);
})"""


def test_road_through_a_building_is_open(page):
    click(page, "carBtn")
    assert page.evaluate(PLACE, [21886, -7336]) < 0.5  # it used to be thrown 13 m aside


INDOORS = """() => {
  const {S, FEAT} = __leman;
  return FEAT.buildings.some(({p}) => {
    let c = false;
    for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2)
      if (p[i + 1] > S.z !== p[j + 1] > S.z
          && S.x < (p[j] - p[i]) * (S.z - p[i + 1]) / (p[j + 1] - p[i + 1]) + p[i]) c = !c;
    return c});
}"""


def test_houses_that_touch_let_you_out(page):
    click(page, "carBtn")
    page.evaluate(PLACE, [23812, -8538.1])  # they used to push you to and fro
    assert not page.evaluate(INDOORS)
