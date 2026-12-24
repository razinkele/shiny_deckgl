"""A basemap that cannot be loaded is reported, and waiting calls are kept.

Also the map's own view (id "maplibre") under the globe projection.
Needs chromium and network access for the CDN bundles.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

pytest.importorskip("playwright")
pytestmark = pytest.mark.browser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _e2e_app import browser_page, running_app  # noqa: E402

from shiny_deckgl import MapWidget, map_view, scatterplot_layer  # noqa: E402

PORT = 18796
HOST = "https://basemap.test/"
GOOD = {"version": 8, "name": "good", "sources": {},
        "layers": [{"id": "bg", "type": "background", "paint": {"background-color": "#88bbee"}}]}
RASTER = {"version": 8, "name": "raster", "sprite": HOST + "sprite",
          "sources": {"r": {"type": "raster", "tiles": [HOST + "{z}/{x}/{y}.png"], "tileSize": 256}},
          "layers": [{"id": "r", "type": "raster", "source": "r"}]}
REPAINTED = {**GOOD, "name": "repainted",
             "layers": [{"id": "bg", "type": "background", "paint": {"background-color": "#eebb88"}}]}
REPLIES = {"good.json": (200, json.dumps(GOOD)), "raster.json": (200, json.dumps(RASTER)),
           "repainted.json": (200, json.dumps(REPAINTED)),
           "broken.json": (200, "<html>"), "invalid.json": (200, '{"version": 7, "layers": "x"}')}


def _reply(route):
    if route.request.url.endswith("never.json"):
        return
    status, body = REPLIES.get(route.request.url.removeprefix(HOST), (500, "no"))
    route.fulfill(status=status, body=body, headers={"access-control-allow-origin": "*"})


# Collects what the client reports, whatever it is called with.
_WATCH = """() => { window.reports = []; const set = Shiny.setInputValue;
  Shiny.setInputValue = function (name, value) { if (/_style_error$/.test(name)) window.reports.push([name, value]); return set.apply(this, arguments); }; }"""
_SEND = "(messages) => messages.forEach(([name, msg]) => window.Shiny.shinyapp.dispatchMessage(JSON.stringify({custom: {[name]: {id: 'dmap', ...msg}}})))"
_NAME = "() => { const m = window.__deckgl_instances.dmap.map; return m.style && m.style._loaded ? m.getStyle().name : null; }"


@pytest.fixture(scope="module")
def app():
    with running_app("state_app", PORT):
        yield f"http://127.0.0.1:{PORT}/"


@pytest.fixture
def page(app):
    with browser_page(app, "#dmap .maplibregl-canvas", before_load=lambda pg: pg.route(HOST + "**", _reply)) as pg:
        pg.wait_for_function("() => window.__deckgl_instances?.dmap?.map.isStyleLoaded()", timeout=30000)
        pg.evaluate(_WATCH)
        yield pg


def _style(name, **kwargs):
    return ["deck_set_style", {"style": name if name.startswith("/") else HOST + name, **kwargs}]


@pytest.mark.parametrize("name", ["missing.json", "broken.json", "invalid.json"])
def test_a_basemap_that_fails_is_reported_once(page, name):
    page.evaluate(_SEND, [_style(name)])
    page.wait_for_function("() => window.reports.length", timeout=5000)
    page.wait_for_timeout(500)
    reports = page.evaluate("() => window.reports")
    assert len(reports) == 1 and reports[0][0] == "dmap_style_error"
    assert reports[0][1]["style"] == HOST + name and reports[0][1]["message"]


@pytest.mark.parametrize("name", ["missing.json", "broken.json", "invalid.json", "/missing-style.json"])
def test_a_failed_diff_keeps_the_old_basemap_and_runs_waiting_calls(page, name):
    before = page.evaluate(_NAME)
    page.evaluate(_SEND, [_style(name, diff=True), ["deck_add_control", {"controlType": "scale"}]])
    page.wait_for_selector("#dmap .maplibregl-ctrl-scale", state="attached", timeout=5000)
    assert page.evaluate(_NAME) == before
    assert len(page.evaluate("() => window.reports")) == 1


def test_calls_waiting_for_a_failed_basemap_run_on_the_next(page):
    page.evaluate(_SEND, [_style("missing.json"), ["deck_add_control", {"controlType": "scale"}]])
    page.wait_for_function("() => window.reports.length", timeout=5000)
    page.evaluate(_SEND, [_style("good.json")])
    page.wait_for_selector("#dmap .maplibregl-ctrl-scale", state="attached", timeout=5000)
    assert page.evaluate(_NAME) == "good"


def test_other_errors_are_logged_but_not_reported(page):
    """Tiles and sprites that fail, and a basemap already replaced by another."""
    logged = []
    page.on("console", lambda m: logged.append(m.text) if m.type == "error" else None)
    page.evaluate(_SEND, [_style("raster.json")])
    page.wait_for_function(f"() => ({_NAME})() === 'raster'", timeout=5000)
    page.wait_for_timeout(1500)
    assert any("AJAXError" in t and ".png" in t for t in logged)       # MapLibre's own log is kept
    page.evaluate(_SEND, [_style("missing.json"), _style("good.json")])
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)
    page.wait_for_timeout(500)
    assert page.evaluate("() => window.reports") == []


def test_the_first_basemap_can_fail_too(tmp_path):
    out = tmp_path / "page.html"
    MapWidget("m", style=HOST + "missing.json").to_html([], path=out)
    hook = "window.reports = []; Object.defineProperty(window, 'Shiny', {configurable: true, get() { return this._s; }, set(v) { const f = v.setInputValue; v.setInputValue = function (n, x) { if (/_style_error$/.test(n)) window.reports.push([n, x.style]); return f && f.apply(this, arguments); }; this._s = v; }});"

    def _before(pg):
        pg.route(HOST + "**", _reply)
        pg.add_init_script(hook)
    with browser_page(out.as_uri(), "#m .maplibregl-canvas", before_load=_before) as pg:
        pg.wait_for_function("() => window.reports.length", timeout=10000)
        assert pg.evaluate("() => window.reports") == [["m_style_error", HOST + "missing.json"]]


def test_the_maps_own_view_steps_aside_on_a_globe(tmp_path):
    out = tmp_path / "page.html"
    MapWidget("m", view_state={"longitude": 21, "latitude": 55, "zoom": 2},
              style="data:application/json," + quote(json.dumps(GOOD))).to_html(
        [scatterplot_layer("p", [[60, 40]], getPosition="@@d", getRadius=90000)], path=out,
        views=[map_view(id="maplibre", repeat=True)])
    state = """() => { const i = window.__deckgl_instances.m, v = i.overlay._deck.getViewports(), m = i.map.project([60, 40]);
      const p = v[0].project([60, 40]);
      return [v.length, [].concat(i.overlay._deck.props.views)[0].props.repeat === true, Math.hypot(p[0] - m.x, p[1] - m.y) < 2]; }"""
    with browser_page(out.as_uri(), "#m .maplibregl-canvas") as pg:
        pg.wait_for_function("() => window.__deckgl_instances?.m?.overlay._deck?.props.layers.length === 1", timeout=30000)
        for projection, repeat in (("mercator", True), ("globe", False), ("mercator", True)):
            pg.evaluate("(type) => window.__deckgl_instances.m.map.setProjection({type})", projection)
            pg.wait_for_timeout(1200)
            assert pg.evaluate(state) == [1, repeat, True], projection


def test_the_same_basemap_as_a_diff_is_no_failure(page):
    page.evaluate(_SEND, [_style("good.json")])
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)
    page.evaluate(_SEND, [_style("good.json", diff=True)])
    page.wait_for_timeout(1000)
    page.evaluate("() => window.__deckgl_instances.dmap.map.fire('error', {error: new Error('not a basemap')})")
    assert page.evaluate("() => window.reports") == []


def test_a_first_basemap_that_hangs_is_reported(tmp_path):
    out = tmp_path / "page.html"
    MapWidget("m", style=HOST + "never.json").to_html([], path=out)

    def _before(pg):
        pg.route(HOST + "**", lambda route: None)           # never answered
        pg.clock.install()
    with browser_page(out.as_uri(), "#m .maplibregl-canvas", before_load=_before) as pg:
        pg.wait_for_function("() => window.__deckgl_instances?.m", timeout=20000)
        pg.evaluate(_WATCH)
        pg.clock.fast_forward(29000)
        assert pg.evaluate("() => window.reports") == []
        pg.clock.fast_forward(2000)
        assert [r[1]["message"] for r in pg.evaluate("() => window.reports")] == ["Not loaded within 30 seconds"]


def _hold(page):
    """A diff whose request is left open; returns the list its route arrives in."""
    held = []
    page.route(HOST + "held.json", lambda route: held.append(route))
    page.evaluate(_SEND, [_style("held.json", diff=True)])
    for _ in range(50):
        if held:
            return held
        page.wait_for_timeout(100)
    raise AssertionError("the basemap was not requested")


def test_other_events_do_not_hide_a_diff_that_fails_later(page):
    held = _hold(page)
    page.evaluate("() => window.__deckgl_instances.dmap.map.fire('styledata')")     # e.g. a late sprite
    held[0].fulfill(status=404, body="no", headers={"access-control-allow-origin": "*"})
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)


def test_errors_of_the_old_basemap_are_not_blamed_on_a_waiting_diff(page):
    held = _hold(page)
    page.evaluate("""() => { const m = window.__deckgl_instances.dmap.map;
      m.style.fire('error', {error: new Error('sprite of the old basemap')});
      m.fire('error', {error: new Error('something else')}); }""")
    page.wait_for_timeout(300)
    assert page.evaluate("() => window.reports") == []
    held[0].fulfill(status=200, body=json.dumps(GOOD), headers={"access-control-allow-origin": "*"})
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)
    assert page.evaluate("() => window.reports") == []


def test_a_failing_call_that_waited_for_a_diff_is_not_a_failed_basemap(page):
    """MapLibre fires 'style.load' while it applies the diff, and the waiting calls run in it."""
    logged = []
    page.on("console", lambda message: logged.append(message.text))
    page.evaluate(_SEND, [_style("good.json")])
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)
    page.evaluate(_SEND, [_style("repainted.json", diff=True), ["deck_add_maplibre_layer", {
        "layerSpec": {"id": "extra", "type": "background"}, "beforeId": "absent"}]])
    page.wait_for_function(f"() => ({_NAME})() === 'repainted'", timeout=5000)
    page.wait_for_timeout(300)
    assert any("non-existing layer" in text for text in logged), logged
    assert page.evaluate("() => window.reports") == []


def test_the_message_leaves_out_the_query_of_a_relative_url(page):
    page.evaluate(_SEND, [_style("/missing-style.json?key=secret")])
    page.wait_for_function("() => window.reports.length", timeout=5000)
    report = page.evaluate("() => window.reports[0][1]")
    assert report["style"] == "/missing-style.json?key=secret"
    assert "missing-style.json" in report["message"] and "secret" not in report["message"], report


def test_an_unchanged_diff_does_not_hold_later_calls(page):
    page.evaluate(_SEND, [_style("good.json")])
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)
    page.evaluate(_SEND, [_style("good.json", diff=True), ["deck_add_control", {"controlType": "scale"}]])
    page.wait_for_selector("#dmap .maplibregl-ctrl-scale", state="attached", timeout=5000)      # took 30 s


def test_a_diff_after_a_failed_basemap_loads(page):
    page.evaluate(_SEND, [_style("missing.json")])
    page.wait_for_function("() => window.reports.length", timeout=5000)
    page.evaluate(_SEND, [_style("good.json", diff=True)])
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)


def test_a_diff_that_hangs_is_reported_and_keeps_the_old_basemap(page):
    page.clock.install()
    before = page.evaluate(_NAME)
    page.evaluate(_SEND, [_style("never.json", diff=True), ["deck_add_control", {"controlType": "scale"}]])
    page.wait_for_function("() => window.__deckgl_instances.dmap._styleChangeTimeout", timeout=5000)
    page.clock.fast_forward(31000)
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    page.wait_for_selector("#dmap .maplibregl-ctrl-scale", state="attached", timeout=5000)
    assert page.evaluate(_NAME) == before


# After a failed diff the old basemap is still on the map: it stays the one in force.

_LOSE = """(id) => { const c = document.querySelector('#' + id + ' canvas.maplibregl-canvas');
  (c.getContext('webgl2') || c.getContext('webgl')).getExtension('WEBGL_lose_context').loseContext(); }"""
_NAME_OF = "(id) => { const m = window.__deckgl_instances[id].map; return m.style && m.style._loaded ? m.getStyle().name : null; }"
_STYLES = "(id) => { const i = window.__deckgl_instances[id]; return [i.currentStyle, i.lightStyle]; }"


def _server_style(page):
    """What the server exports for smap, as the state tests ask for it."""
    n = page.evaluate("() => window.__asked = (window.__asked || 0) + 1")
    page.wait_for_timeout(300)
    page.click("#ask")
    page.wait_for_function("(n) => document.getElementById('answer').innerText.startsWith(n + ':')", arg=n, timeout=10000)
    text = page.inner_text("#answer")
    return next((s for s in ("light", "dark", "chosen", "missing") if s in text), text)


def test_the_report_names_the_basemap_that_stays(page):
    light = page.evaluate("() => window.__deckgl_instances.dmap.currentStyle")
    page.evaluate(_SEND, [_style("missing.json", diff=True)])
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    assert page.evaluate("() => window.reports[0][1].kept") == light
    assert page.evaluate("() => window.reports[0][1].dark") is False
    assert page.evaluate(_STYLES, "dmap") == [light, light]
    page.evaluate(_SEND, [_style("missing.json")])                  # a full load leaves no basemap
    page.wait_for_function("() => window.reports.length === 2", timeout=5000)
    assert page.evaluate("() => window.reports[1][1].kept") is None
    assert page.evaluate(_STYLES, "dmap") == [HOST + "missing.json"] * 2


def test_an_invalid_diff_also_leaves_the_old_basemap_in_force(page):
    light = page.evaluate("() => window.__deckgl_instances.dmap.currentStyle")
    page.evaluate(_SEND, [_style("invalid.json", diff=True)])
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    assert page.evaluate("() => window.reports[0][1].kept") == light
    assert page.evaluate(_STYLES, "dmap") == [light, light]


def test_a_diff_that_loads_becomes_the_basemap_that_stays(page):
    page.evaluate(_SEND, [_style("good.json", diff=True)])
    page.wait_for_function(f"() => ({_NAME})() === 'good'", timeout=5000)
    page.evaluate(_SEND, [_style("missing.json", diff=True)])
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    assert page.evaluate("() => window.reports[0][1].kept") == HOST + "good.json"
    assert page.evaluate(_STYLES, "dmap") == [HOST + "good.json"] * 2


def test_a_failed_diff_does_not_come_back_with_the_theme(page):
    """The module's map has a dark style, and no handler that would replace the basemap."""
    page.wait_for_function("(id) => window.__deckgl_instances[id]?.map.isStyleLoaded()", arg="mod-m", timeout=30000)
    page.evaluate(_SEND, [["deck_set_style", {"id": "mod-m", "style": HOST + "missing.json", "diff": True}]])
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    page.evaluate("() => document.documentElement.setAttribute('data-bs-theme', 'dark')")
    page.wait_for_function(f"() => ({_NAME_OF})('mod-m') === 'dark'", timeout=10000)
    page.evaluate("() => document.documentElement.setAttribute('data-bs-theme', 'light')")
    page.wait_for_function(f"() => ({_NAME_OF})('mod-m') === 'light'", timeout=10000)
    assert len(page.evaluate("() => window.reports")) == 1


def test_a_rebuilt_map_keeps_the_basemap_a_failed_diff_left(page):
    page.evaluate(_SEND, [_style("missing.json", diff=True)])
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    page.evaluate(_LOSE, "dmap")
    page.wait_for_function("() => window.__deckgl_instances.dmap._rebuilds === 1", timeout=20000)
    page.wait_for_function(f"() => ({_NAME})() === 'light'", timeout=10000)
    page.wait_for_timeout(500)
    assert len(page.evaluate("() => window.reports")) == 1


def test_after_a_failed_diff_the_server_names_the_basemap_that_stays(page):
    page.click("#diffbad")
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    page.wait_for_timeout(1000)                     # the app's fallback has had its chance
    assert page.evaluate(_NAME_OF, "smap") == "light"      # and rightly left the old basemap alone
    assert _server_style(page) == "light"


def test_after_a_failed_full_load_the_fallback_of_the_docs_takes_over(page):
    page.click("#fullbad")
    page.wait_for_function(f"() => ({_NAME_OF})('smap') === 'chosen'", timeout=10000)
    assert _server_style(page) == "chosen"
    assert len(page.evaluate("() => window.reports")) == 1


def test_a_failed_diff_to_the_basemap_already_shown_is_left_alone(page):
    """The report then names the same URL twice, and the fallback of the docs must not act."""
    answers = [(200, json.dumps(GOOD)), (404, "no")]

    def _flaky(route):
        status, body = answers.pop(0) if len(answers) > 1 else answers[0]
        route.fulfill(status=status, body=body, headers={"access-control-allow-origin": "*"})

    page.route(HOST + "flaky.json", _flaky)
    page.click("#flaky")
    page.wait_for_function(f"() => ({_NAME_OF})('smap') === 'good'", timeout=10000)
    page.click("#flakydiff")
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    page.wait_for_timeout(1000)
    report = page.evaluate("() => window.reports[0][1]")
    assert report["style"] == report["kept"] == HOST + "flaky.json"
    assert page.evaluate(_NAME_OF, "smap") == "good"


def test_a_second_report_does_not_hide_a_failed_diff_from_the_server(page):
    """The input holds one report: the app's handler has to read each as it comes."""
    page.click("#diffbad")
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    page.wait_for_timeout(500)
    page.evaluate("() => Shiny.setInputValue('smap_style_error', {style: 'https://basemap.test/other.json',"
                  " message: 'another failure', kept: null, dark: false}, {priority: 'event'})")
    page.wait_for_timeout(500)
    assert _server_style(page) == "light"


def test_a_failed_diff_in_dark_mode_names_its_mode(page):
    page.evaluate("() => document.documentElement.setAttribute('data-bs-theme', 'dark')")
    page.wait_for_function(f"() => ({_NAME_OF})('smap') === 'dark'", timeout=10000)
    dark = page.evaluate("() => window.__deckgl_instances.smap.currentStyle")
    page.wait_for_timeout(500)                              # the server hears of the switch
    page.click("#diffbad")
    page.wait_for_function("() => window.reports.length === 1", timeout=5000)
    report = page.evaluate("() => window.reports[0][1]")
    assert report["dark"] is True and report["kept"] == dark
    page.wait_for_timeout(1000)
    assert page.evaluate(_NAME_OF, "smap") == "dark" and _server_style(page) == "dark"
    page.evaluate("() => document.documentElement.setAttribute('data-bs-theme', 'light')")
    page.wait_for_function(f"() => ({_NAME_OF})('smap') === 'light'", timeout=10000)
