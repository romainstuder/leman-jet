"""The game itself, in a headless Chromium (light mode). It needs the network: three.js comes from a CDN.

uv run playwright install chromium      once, for the browser
"""

import functools
import math
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
GPU = ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--enable-unsafe-webgpu"]
STATE = "[__leman.S.mode, __leman.S.veh]"


class Quiet(SimpleHTTPRequestHandler):
    cut = set()  # files that break off halfway, the first time they are asked for

    def do_GET(self):
        name = self.path.lstrip("/")
        if name not in self.cut:
            return super().do_GET()
        self.cut.remove(name)
        data = (ROOT / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data[: len(data) // 2])
        self.close_connection = True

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
            page.goto(
                f"http://127.0.0.1:{server.server_port}/index.html?lite&time=12",
                wait_until="commit",
            )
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


DRIVE = """([x, z, tx, tz, y]) => {
  const {S, C} = __leman;
  S.x = x; S.z = z; S.h = Math.atan2(tx - x, tz - z); C.v = 0; C.steer = 0; C.y = y; C.k = -1;
}"""


def test_road_right_beside_a_wall_is_open(page):
    road = [37972.2, 29526.1, 37967.4, 29517.5]  # along a wall, then through the house
    click(page, "carBtn")
    page.evaluate(DRIVE, [*road, page.evaluate("([x, z]) => __leman.heightAt(x, z)", road[:2])])
    page.keyboard.down("w")
    page.wait_for_timeout(2000)
    page.keyboard.up("w")
    assert page.evaluate("([x, z]) => Math.hypot(__leman.S.x - x, __leman.S.z - z)", road[:2]) > 14


def test_car_goes_into_a_tunnel_and_stays_there(page):
    click(page, "carBtn")
    start = page.evaluate(
        "() => {const R = __leman.ROAD; for (let k = 0; k < R.m; k++)"  # the portal at 24553, 4094
        " if (R.BR[k] === 2 && R.BR[R.PV[k]] !== 2 && Math.hypot(R.X[k] - 24553, R.Z[k] - 4094) < 25)"
        " {const p = R.PV[k]; return [R.X[p], R.Z[p], R.X[k], R.Z[k], R.Y[p]]}}"
    )
    page.evaluate(DRIVE, start)
    page.keyboard.down("w")
    page.wait_for_function(  # half-way; no steering: its walls lead the car round the bends
        "([x, z]) => Math.hypot(__leman.S.x - x, __leman.S.z - z) > 300",
        arg=start[:2],
        timeout=20000,
    )
    page.keyboard.up("w")
    depth, away = page.evaluate(
        "([x, z]) => {const {S, C, heightAt} = __leman;"
        " return [heightAt(S.x, S.z) - C.y, Math.hypot(S.x - x, S.z - z)]}",
        start[:2],
    )
    assert away < 635  # its length
    assert depth > 8


def test_fast_car_scraping_a_tunnel_wall_stays_on_the_road(page):
    click(page, "carBtn")
    k = page.evaluate(  # in the A9 tunnel near 29128, -2752
        "() => {const R = __leman.ROAD; for (let k = 0; k < R.m; k++) if (R.BR[k] === 2 && R.CL[k] === 0"
        " && Math.hypot(R.X[k] - 29128, R.Z[k] + 2752) < 60) return k}"
    )
    highest = page.evaluate(
        """k => new Promise(done => {
          const {S, C, ROAD: R} = __leman, n = R.NX[k];
          S.x = R.X[k]; S.z = R.Z[k]; S.h = Math.atan2(R.X[n] - S.x, R.Z[n] - S.z) + 0.5;
          C.y = R.Y[k]; C.k = k; C.v = 50; C.steer = 0;
          let top = 0, t0 = performance.now();
          const look = () => {
            const road = C.k < 0 ? -1e9 : Math.max(R.Y[C.k], R.Y[R.NX[C.k]] ?? -1e9);
            top = Math.max(top, C.y - road);
            performance.now() - t0 < 2000 ? requestAnimationFrame(look) : done(top)};
          requestAnimationFrame(look);
        })""",
        k,
    )
    assert highest < 2


def test_race_clock_keeps_time_when_frames_are_slow(page):
    click(page, "raceBtn")
    page.wait_for_function("__leman.S.lock <= 0", timeout=30000)
    wall, clock = page.evaluate(
        """() => new Promise(done => {
          const S = __leman.S, a = S.tRace, t0 = performance.now();
          const slow = () => {
            const until = performance.now() + 110;
            while (performance.now() < until);
            const t = performance.now() - t0;
            t < 3000 ? requestAnimationFrame(slow) : requestAnimationFrame(() =>
              done([(performance.now() - t0) / 1000, S.tRace - a]))};
          requestAnimationFrame(slow);
        })"""
    )
    assert abs(clock - wall) < 0.5


def test_buoy_counts_at_full_speed_on_slow_frames(page):
    click(page, "raceBtn")
    page.wait_for_function("__leman.S.lock <= 0", timeout=30000)
    assert (
        page.evaluate(
            """() => new Promise(done => {
          const S = __leman.S, c = __leman.CP[0], n = __leman.CP[1], l = Math.hypot(n.x - c.x, n.z - c.z);
          const ux = (n.x - c.x) / l, uz = (n.z - c.z) / l;
          S.x = c.x - ux * 100; S.z = c.z - uz * 100; S.h = Math.atan2(ux, uz);
          S.vx = ux * 1400; S.vz = uz * 1400;
          let i = 0;
          const slow = () => {
            const until = performance.now() + 150;
            while (performance.now() < until);
            ++i < 5 ? requestAnimationFrame(slow) : done(S.cp)};
          requestAnimationFrame(slow);
        })"""
        )
        >= 1
    )


def test_dragon_flies_as_the_dragonfly(page):
    click(page, "drakeBtn")
    assert page.evaluate(STATE) == ["free", "heli"]
    assert page.evaluate("__heli.HE.kind") == "drake"
    click(page, "vehBtn")
    assert page.evaluate("__leman.S.veh") == "plane"  # after the dragon comes the Blackbird
    click(page, "menuBtn")
    click(page, "dragonBtn")
    click(page, "vehBtn")
    assert page.evaluate("__heli.HE.kind") == "drake"


def test_dragon_starts_in_the_open(page):
    starts = []
    for i in range(page.evaluate("document.querySelectorAll('#cities button').length")):
        click(page, "menuBtn")
        page.evaluate("i => document.querySelectorAll('#cities button')[i].click()", i)
        click(page, "drakeBtn")
        starts.append(
            page.evaluate(
                """() => {const {S, shore} = __leman; let walls = 0;
                  for (let a = 0; a < 6.28; a += 0.5)
                    if (__fire.houseAt(S.x + Math.sin(a) * 12, S.z + Math.cos(a) * 12)) walls++;
                  return walls === 0 && shore(S.x, S.z).d > 0}"""
            )
        )
    page.evaluate("document.querySelector('#cities button[data-c=montreux]').click()")
    assert all(starts)


def test_dragon_fire_burns_on_without_it(page):
    click(page, "drakeBtn")
    page.evaluate("() => {__heli.HE.y += 60; __heli.HE.landed = false}")
    page.keyboard.down("b")
    page.wait_for_function("__fire.lit > 0", timeout=20000)
    page.keyboard.up("b")
    page.wait_for_function("!__fire.on")
    page.wait_for_timeout(2500)  # what is in the air still lands
    lit = page.evaluate("__fire.lit")
    click(page, "menuBtn")
    click(page, "carBtn")
    page.keyboard.down("b")  # only the dragon breathes fire
    page.wait_for_timeout(1000)
    page.keyboard.up("b")
    assert page.evaluate("[__fire.lit, __fire.on]") == [lit, False]


def test_what_burns(page):
    house, twice, water = page.evaluate(
        """() => {const F = __fire, {S, FEAT} = __leman;
          const b = FEAT.buildings.find(b => {const o = F.houseAt(b.p[0], b.p[1]); return o && o.p && !o.own && !o.fires});
          const o = F.houseAt(b.p[0], b.p[1]), n = F.houses, c = F.chars.length;
          const r = F.burn(b.p[0], b.p[1]), once = F.houses - n, black = F.chars.length - c;
          F.burn(b.p[0], b.p[1]);
          const lit = F.lit, w = F.burn(0, 0);
          return [[r, once, black], F.houses - n, [w, F.lit - lit]]}"""
    )
    assert house == ["house", 1, 1]
    assert twice == 1
    assert water == ["water", 0]


def test_burnt_out_house_can_be_lit_again(page):
    burning, out, again = page.evaluate(
        """() => {const F = __fire, {FEAT} = __leman, max = 160;
          const list = FEAT.buildings.filter(b => {const o = F.houseAt(b.p[0], b.p[1]); return o && o.p && !o.own && !o.fires});
          const b = list[0], o = F.houseAt(b.p[0], b.p[1]), alight = () => o.fires.filter(f => F.fires.includes(f)).length;
          F.burn(b.p[0], b.p[1]);
          const first = alight();
          for (let i = 1; alight() && i < max; i++) F.burn(list[i].p[0], list[i].p[1]);
          const out = alight();
          F.burn(b.p[0], b.p[1]);
          return [first, out, alight()]}"""
    )
    assert burning > 0
    assert out == 0
    assert again == burning


def test_chillon_burns_on_its_roofs(page):
    page.evaluate("() => {const v = __views[0].at(); __leman.S.x = v.x; __leman.S.z = v.z}")
    what, heights = page.evaluate(
        """() => {const F = __fire, v = __views[0].at(), {FEAT, heightAt} = __leman;
          const b = FEAT.buildings.find(b => {const o = F.houseAt(b.p[0], b.p[1]);
            return o && o.own && Math.hypot(b.p[0] - v.x, b.p[1] - v.z) < 60});
          if (!b) return ['no building', []];
          const o = F.houseAt(b.p[0], b.p[1]), r = F.burn(b.p[0], b.p[1]);
          return [r, o.fires.map(f => f.y - Math.max(0, heightAt(f.x, f.z)))]}"""
    )
    assert what == "house"
    assert heights and min(heights) > 3


def test_landmark_burns_on_its_roof(page):
    click(page, "free")
    low = page.evaluate(
        """() => {const F = __fire, {S, heightAt} = __leman, bad = [];
          let tall = 0;
          for (let x = -900; x <= 900; x += 6) for (let z = -900; z <= 900; z += 6) {
            const o = F.houseAt(S.x + x, S.z + z);
            if (!o || o.p || o.box || o.seen) continue;
            o.seen = true;
            const roof = F.tops([[o.x, o.z]])[0] - heightAt(o.x, o.z);
            if (!(roof > 16)) continue;
            tall++;
            F.burn(o.x, o.z);
            for (const f of o.fires) {
              const top = F.tops([[f.x, f.z]])[0];
              if (f.y < top - 3) bad.push([o.x, o.z, f.y, top]);
            }
          }
          return [tall, bad]}"""
    )
    assert low[0] > 0
    assert low[1] == []


BRIDGE = """() => {const F = __fire, {ROAD, heightAt, shore} = __leman;
  for (let k = 0; k < ROAD.m; k++) if (ROAD.BR[k] === 1 && ROAD.CL[k] <= 1 && shore(ROAD.X[k], ROAD.Z[k]).d > 20) {
    const x = ROAD.X[k], z = ROAD.Z[k], deck = F.deckAt(x, z), ground = heightAt(x, z);
    if (deck > ground + 15) return {k, x, z, deck, ground}}}"""

FAR = "d > 20 && Math.hypot(ROAD.X[k] - a.x, ROAD.Z[k] - a.z) > 200"


def test_fire_stays_on_a_bridge(page):
    b = page.evaluate(BRIDGE)
    over, under = page.evaluate(
        """b => [[__fire.burn(b.x, b.z), __fire.fires.at(-1)], [__fire.burn(b.x, b.z, b.ground + 1), 0]]
             .map(([r]) => r)""",
        b,
    )
    assert over == "bridge"
    assert under in ("land", "water", "house")  # flying below the deck
    # and the breath itself stops at the deck: hover over a bridge that does not burn yet and breathe along it
    b = page.evaluate(BRIDGE.replace("() =>", "a =>").replace("d > 20", FAR), b)
    click(page, "drakeBtn")
    page.evaluate(
        """b => {const {S, ROAD} = __leman, H = __heli.HE, n = ROAD.NX[b.k];
             S.h = Math.atan2(ROAD.X[n] - b.x, ROAD.Z[n] - b.z); S.x = b.x; S.z = b.z;
             H.y = b.deck + 25; H.landed = false; H.v = H.vy = 0}""",
        b,
    )
    page.keyboard.down("b")
    try:  # the fire itself, not __fire.last: with two flames in one frame that is already "lit"
        page.wait_for_function(
            """b => __fire.fires.some(f => Math.hypot(f.x - b.x, f.z - b.z) < 100 &&
                 Math.abs(f.y - __fire.deckAt(f.x, f.z)) < 1)""",
            arg=b,
            timeout=30000,
        )
    finally:
        page.keyboard.up("b")


def test_sound_off_silences_the_roar(page):
    click(page, "drakeBtn")
    page.evaluate("() => {__heli.HE.y += 60; __heli.HE.landed = false}")
    page.mouse.click(320, 200)  # a browser plays nothing before the first click
    if "off" in page.inner_text("#muteBtn"):
        click(page, "muteBtn")
    else:
        click(page, "muteBtn")
        click(page, "muteBtn")
    page.keyboard.down("b")
    page.wait_for_function("__fire.roar() > .2", timeout=10000)
    click(page, "muteBtn")
    page.wait_for_function("__fire.roar() < .01", timeout=10000)
    assert page.evaluate("__fire.on")
    click(page, "muteBtn")
    page.wait_for_function("__fire.roar() > .2", timeout=10000)
    page.keyboard.up("b")


def test_fire_button_lets_go_when_the_vehicle_changes(page):
    click(page, "drakeBtn")
    page.evaluate(
        """() => {const b = document.getElementById('fireBtn'); b.style.display = 'block';
             b.dispatchEvent(new PointerEvent('pointerdown', {pointerId: 1}))}"""
    )
    page.wait_for_function("__fire.on")
    page.evaluate("document.getElementById('fireBtn').style.display = 'none'")
    page.wait_for_function("!__fire.on && !__fire.touch", timeout=5000)
    page.evaluate("document.getElementById('fireBtn').style.display = ''")


def test_glow_changes_do_not_pile_up_by_day(page):
    click(page, "free")
    page.wait_for_timeout(300)
    waiting = page.evaluate(
        """() => {const F = __fire, {S} = __leman;
          for (let i = 0; i < 40; i++) F.burn(S.x + 300 + i * 12, S.z - 300 - i * 12);
          return F.waiting()}"""
    )
    assert waiting > 5
    assert not page.evaluate("__fire.glowing()")  # the tests play by day
    page.wait_for_function("__fire.waiting() === 0", timeout=5000)


def test_ktx2_photo_and_model(page):
    # a photo tile: half size leaves out the biggest copy, and it stays compressed
    size, copies, packed = page.evaluate(
        """async () => {const t = await __ktx2.orthoTex('tests/data/tile.ktx2', 32);
             return [t.image.width, t.mipmaps.length, t.isCompressedTexture]}"""
    )
    assert (size, copies, packed) == (32, 6, True)
    assert page.evaluate("__ktx2.orthoTex('tests/data/none.ktx2').then(t => t === null)")
    # Chillon's model has KTX2 inside
    page.evaluate("() => {document.getElementById('viewBtn').click(); __setView(0)}")
    page.wait_for_function("__ST.chillon && __ST.chillon.state === 'on'", timeout=30000)
    maps = page.evaluate(
        """() => {const kinds = new Set();
             __ST.chillon.g.traverse(o => {for (const m of [].concat(o.material || []))
               if (m.map) kinds.add(!!m.map.isCompressedTexture)});
             return [...kinds]}"""
    )
    assert maps == [True]


def test_big_ktx2_texture_is_halved_in_every_copy(page):
    sizes = page.evaluate(
        """async () => {const t = await __ktx2.orthoTex('tests/data/tile.ktx2', 64), c = t.clone();
             __ktx2.shrinkTex({traverse: f => f({material: [{map: t}, {map: c}]})}, 16);
             return [t, c].map(t => [t.image.width, t.mipmaps[0].width, t.mipmaps.length])}"""
    )
    assert sizes == [[16, 16, 5], [16, 16, 5]]


@pytest.fixture
def fails_once(page):
    """Opens the game again in a page where the first request for each of these files is refused."""
    pages = []

    def start(*names):
        p = page.context.browser.new_page(viewport={"width": 320, "height": 200})
        pages.append(p)
        asked = []

        def answer(route):
            url = route.request.url
            asked.append(url)
            route.fulfill(status=503, body="") if asked.count(url) == 1 else route.continue_()

        for name in names:
            p.route(f"**/{name}", answer)
        p.goto(page.url, wait_until="commit")
        p.wait_for_function("window.__ready === true", timeout=90000)
        return p, asked

    yield start
    for p in pages:
        p.close()


def test_photos_come_although_their_list_failed_once(fails_once):
    p, asked = fails_once("data/ortho.json")
    photos = []
    p.on("request", lambda r: photos.append(r.url) if "/data/ortho_" in r.url else None)
    click(p, "drakeBtn")
    p.evaluate(  # over Morges
        """() => {const {S, heightAt} = __leman; S.x = -3983; S.z = -12121;
             __heli.HE.y = heightAt(S.x, S.z) + 120; __heli.HE.landed = false}"""
    )
    p.wait_for_function(
        "performance.getEntriesByType('resource').some(r => /ortho_morges.*ktx2/.test(r.name))",
        timeout=30000,
    )
    assert len(asked) == 2
    assert not [u for u in photos if u.endswith(".jpg")]


def test_textures_come_although_the_decoder_failed_once(fails_once):
    p, asked = fails_once("basis_transcoder.wasm")
    loaded = p.evaluate(
        """async () => {for (let i = 0; i < 40; i++) {
             if (await __ktx2.orthoTex('tests/data/tile.ktx2', 32)) return true;
             await new Promise(r => setTimeout(r, 500))} return false}"""
    )
    assert loaded
    assert len(asked) == 2
    p.evaluate("() => {document.getElementById('viewBtn').click(); __setView(0)}")
    p.wait_for_function("window.__ST?.chillon?.state === 'on'", timeout=30000)


def test_the_world_is_whole_although_every_file_failed_once(fails_once):
    files = ["geo.json", "features.json", "hmap.json", "hmap_sion.bin", "montreux.glb"]
    files += [f"data/{n}.json" for n in ("realistic", "starts", "tracks")]
    p, asked = fails_once(*files)
    p.wait_for_function("Object.keys(window.__ST || {}).length > 10", timeout=30000)
    for _ in range(50):  # the last ones may still be in their pause
        if len(asked) >= 2 * len(files):
            break
        p.wait_for_timeout(200)
    for f in files:
        assert len([u for u in asked if u.endswith("/" + f)]) == 2, f
    assert p.evaluate("__leman.ROAD.m") > 1e6  # features.json
    assert p.evaluate("document.querySelectorAll('#cities [data-c]').length") > 3  # starts.json
    assert p.evaluate("__mine().runs.length") == 3  # tracks.json


def test_a_landed_plane_is_not_on_the_water(page):
    click(page, "srBtn")
    text = "document.getElementById('loc').textContent"
    put = """off => {const {S, FEAT, P, heightAt} = __leman, PL = __plane.PL, [sx, sz] = P(7.327, 46.219);
        let best = 1e18, q; for (const {p} of FEAT.runways) for (let i = 0; i + 3 < p.length; i += 2) {
          const x = (p[i] + p[i + 2]) / 2, z = (p[i + 1] + p[i + 3]) / 2, d = (x - sx) ** 2 + (z - sz) ** 2;
          if (d < best) {best = d; q = [x, z, Math.atan2(p[i + 2] - p[i], p[i + 3] - p[i + 1])]}}
        S.h = q[2]; S.x = q[0] + Math.cos(S.h) * off; S.z = q[1] - Math.sin(S.h) * off;
        PL.y = heightAt(S.x, S.z); PL.v = PL.pitch = PL.roll = 0; PL.air = false; PL.land = true}"""
    page.evaluate(put, 0)
    page.wait_for_function(f"{text}.startsWith('On the runway · Sion')", timeout=5000)
    page.evaluate(put, 120)
    page.wait_for_function(f"{text}.startsWith('On the ground · Sion')", timeout=5000)


def test_files_that_break_off_are_fetched_again(fails_once):
    Quiet.cut |= {"features.json", "hmap_sion.bin"}
    p, _ = fails_once()
    assert not Quiet.cut
    assert p.evaluate("__leman.ROAD.m") > 1e6


def test_reset_brings_the_jet_ski_back_to_its_town(page):
    where = "[__leman.S.x, __leman.S.z]"
    page.evaluate("document.querySelector('#cities [data-c=geneve]').click()")
    try:
        click(page, "free")
        x, z = page.evaluate(where)
        page.evaluate("() => {__leman.S.x += 3000}")
        page.keyboard.press("r")
        a, b = page.evaluate(where)
        assert math.hypot(a - x, b - z) < 100
    finally:
        page.evaluate("document.querySelector('#cities [data-c=montreux]').click()")


def test_menu_calls_off_the_countdown(page):
    click(page, "raceBtn")
    page.wait_for_function("document.getElementById('msg').textContent === '2'", timeout=5000)
    click(page, "menuBtn")
    assert page.evaluate("__leman.S.lock") == 0
    page.wait_for_timeout(300)
    assert page.inner_text("#msg") == "2"  # it counts no further


def fly_enola(page, height):
    click(page, "menuBtn")
    page.keyboard.press("o")
    click(page, "enolaBtn")
    page.evaluate("h => {Object.assign(__plane.PL, {air: true, y: h, v: 300})}", height)


def test_enola_gay_is_in_the_hidden_panel_and_flies_as_the_seaplane(page):
    speeds = []
    for button in ("planeBtn", "enolaBtn"):
        click(page, "menuBtn")
        click(page, button)
        speeds.append(
            page.evaluate(
                """() => {const {PL, S, step} = __plane; S.boost = 1;
                  Object.assign(PL, {air: true, y: 3000, v: 200, pitch: 0, roll: 0});
                  for (let i = 0; i < 300; i++) step(1 / 60, 0, 0, true);
                  return [PL.kind, Math.round(PL.v), Math.round(PL.y)]}"""
            )
        )
    assert [s[0] for s in speeds] == ["sea", "enola"]
    assert speeds[0][1:] == speeds[1][1:]
    click(page, "menuBtn")
    page.keyboard.press("o")
    assert page.is_visible("#enolaBtn")
    page.keyboard.press("Escape")
    assert not page.is_visible("#enolaBtn")


def test_only_the_enola_gay_in_the_air_drops_a_bomb(page):
    click(page, "menuBtn")
    click(page, "planeBtn")
    page.evaluate("() => {Object.assign(__plane.PL, {air: true, y: 2000, v: 300})}")
    page.keyboard.press("b")
    assert page.evaluate("__nuke.bomb") is None
    click(page, "menuBtn")
    click(page, "enolaBtn")  # still on the water
    page.keyboard.press("b")
    assert page.evaluate("__nuke.bomb") is None
    fly_enola(page, 2000)
    page.wait_for_function("document.body.classList.contains('nuke')")
    page.keyboard.press("b")
    assert page.evaluate("__nuke.bomb.air") is True


def test_bomb_flashes_and_its_cloud_keeps_growing(page):
    flashes = page.evaluate("__nuke.flashes")
    page.evaluate("() => {__nuke.bomb = null; __nuke.ready = 0}")
    fly_enola(page, 1500)
    page.keyboard.press("b")
    page.wait_for_function("n => __nuke.flashes > n", arg=flashes, timeout=30000)
    assert page.evaluate("+getComputedStyle(document.getElementById('flash')).opacity") > 0.5
    height, sizes = page.evaluate(
        """() => {const N = __nuke, c = N.clouds.at(-1), t0 = c.t0, r = [];
          for (const t of [5, 30, 120, 300]) {c.t0 = t0 - t; const s = N.shape(c); r.push([s.top, s.R])}
          c.t0 = t0; return [c.y - c.g, r]}"""
    )
    assert 540 < height <= 580
    assert sizes == sorted(sizes)
    assert [s[1] for s in sizes] == sorted(s[1] for s in sizes)
    page.wait_for_function("__nuke.puffs > 100", timeout=20000)
    # ten minutes on, nothing is left of it
    page.evaluate("() => {for (const c of __nuke.clouds) c.t0 -= 700}")
    page.wait_for_function("__nuke.clouds.length === 0", timeout=20000)
