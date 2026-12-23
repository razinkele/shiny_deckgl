"""Run-time state that got lost or ignored in the browser before 1.18.0.

Needs chromium and network access for the CDN bundles.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright")
pytestmark = pytest.mark.browser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _e2e_app import browser_page, running_app  # noqa: E402

PORT = 18793
URL = f"http://127.0.0.1:{PORT}/"

_READY = ("() => ['smap', 'dmap'].every(id => { const i = (window.__deckgl_instances || {})[id];"
          " return i && i.map.isStyleLoaded() && i.overlay._deck.props.layers.length === 1; })")
_STYLE = "(n) => (window.__deckgl_instances.smap.map.getStyle() || {}).name === n"
_LOSE = """(id) => { const c = document.querySelector('#' + id + ' canvas.maplibregl-canvas');
  (c.getContext('webgl2') || c.getContext('webgl')).getExtension('WEBGL_lose_context').loseContext(); }"""


@pytest.fixture(scope="module")
def server():
    with running_app("state_app", PORT):
        yield


@pytest.fixture
def open_page(server):
    """A fresh session per test: these tests change the theme and the style."""
    from contextlib import ExitStack
    with ExitStack() as stack:
        def _open(query=""):
            pg = stack.enter_context(browser_page(URL + query, "#smap .maplibregl-canvas"))
            pg.wait_for_function(_READY, timeout=30000)
            return pg
        yield _open


def _theme(page, value):
    page.evaluate("(v) => document.documentElement.setAttribute('data-bs-theme', v)", value)


def _choose(page):
    page.click("#choose")
    page.wait_for_function(_STYLE, arg="chosen", timeout=10000)


def _server_style(page):
    n = page.evaluate("() => window.__asked = (window.__asked || 0) + 1")
    page.wait_for_timeout(300)                  # let a pending input value land first
    page.click("#ask")
    page.wait_for_function("(n) => document.getElementById('answer').innerText.startsWith(n + ':')", arg=n, timeout=10000)
    text = page.inner_text("#answer")
    return next(s for s in ("light", "dark", "chosen") if f"%22{s}%22" in text)


def _lose(page, id):
    page.evaluate(_LOSE, id)
    page.wait_for_function("(id) => (window.__deckgl_instances[id] || {})._rebuilds === 1", arg=id, timeout=20000)
    page.wait_for_function(_READY, timeout=20000)


def test_context_loss_keeps_tooltip_controller_gestures_and_controls(open_page):
    page = open_page()
    page.click("#setup")
    page.wait_for_function("() => document.querySelector('#smap .maplibregl-ctrl-scale')", timeout=10000)
    state = """() => { const i = window.__deckgl_instances.smap; return {
      tooltip: i.tooltipConfig && i.tooltipConfig.html, drag: i.map.dragPan.isEnabled(),
      scroll: i.map.scrollZoom.isEnabled(), gestures: i.map.cooperativeGestures.isEnabled(),
      controls: Object.keys(i.controls) }; }"""
    want = {"tooltip": "new", "drag": False, "scroll": True, "gestures": True, "controls": ["scale"]}
    assert page.evaluate(state) == want
    _lose(page, "smap")
    assert page.evaluate(state) == want


def test_context_loss_keeps_added_controls_and_the_replaced_default(open_page):
    page = open_page()
    page.click("#setup")
    page.wait_for_function("() => document.querySelector('#dmap .maplibregl-ctrl-scale')", timeout=10000)
    controls = "() => Object.keys(window.__deckgl_instances.dmap.controls)"
    assert page.evaluate(controls) == ["scale"]            # the zoom widget replaced the navigation control
    _lose(page, "dmap")
    page.wait_for_function("() => document.querySelector('#dmap .deck-widget-zoom')", timeout=10000)
    assert page.evaluate(controls) == ["scale"]
    page.click("#drop")
    page.wait_for_function("() => document.querySelector('#dmap .maplibregl-ctrl-zoom-in')", timeout=10000)


def test_context_loss_in_dark_mode_keeps_the_chosen_light_style(open_page):
    page = open_page()
    _choose(page)
    _theme(page, "dark")
    page.wait_for_function(_STYLE, arg="dark", timeout=10000)
    _lose(page, "smap")
    page.wait_for_function(_STYLE, arg="dark", timeout=10000)
    _theme(page, "light")
    page.wait_for_function(_STYLE, arg="chosen", timeout=10000)


def test_server_knows_the_style_after_an_automatic_switch(open_page):
    page = open_page()
    assert _server_style(page) == "light"
    _theme(page, "dark")
    page.wait_for_function(_STYLE, arg="dark", timeout=10000)
    assert _server_style(page) == "dark"
    _choose(page)                                          # now the dark choice
    assert _server_style(page) == "chosen"
    _theme(page, "light")
    page.wait_for_function(_STYLE, arg="light", timeout=10000)
    assert _server_style(page) == "light"


def test_automatic_switch_is_known_inside_a_module(open_page):
    page = open_page()
    page.wait_for_function("() => (window.__deckgl_instances || {})['mod-m']", timeout=15000)
    _theme(page, "dark")
    page.wait_for_function("() => window.__deckgl_instances['mod-m'].dark", timeout=10000)
    page.wait_for_timeout(300)
    page.click("#mod-ask")
    page.wait_for_function("() => document.getElementById('mod-answer').innerText.includes('%22dark%22')", timeout=10000)


def test_page_that_starts_dark(open_page):
    page = open_page("?theme=dark")
    page.wait_for_function(_STYLE, arg="dark", timeout=10000)
    assert _server_style(page) == "dark"
    # Without a dark style the widgets turn dark all the same.
    assert page.evaluate("() => document.getElementById('dmap').classList.contains('deckgl-dark')")


def test_bookmark_made_in_dark_mode_keeps_both_styles(open_page):
    page = open_page()
    _choose(page)
    _theme(page, "dark")
    page.wait_for_function(_STYLE, arg="dark", timeout=10000)
    page.wait_for_timeout(500)
    page.click("#save")
    page.wait_for_function("() => document.getElementById('url').innerText.includes('_state_id_=')"
                           " || document.getElementById('url').innerText.includes('_inputs_')", timeout=10000)
    page.goto(page.inner_text("#url"))
    page.wait_for_selector("#smap .maplibregl-canvas", timeout=30000)
    page.wait_for_function(_READY, timeout=30000)
    page.wait_for_timeout(1500)                            # the restore messages
    _theme(page, "dark")
    page.wait_for_function(_STYLE, arg="dark", timeout=10000)
    _theme(page, "light")
    page.wait_for_function(_STYLE, arg="chosen", timeout=10000)


def test_zero_duration_and_zero_cluster_options(open_page):
    page = open_page()
    page.evaluate("""() => { const m = window.__deckgl_instances.smap.map;
      m.once('movestart', () => { window.__t0 = performance.now(); });
      m.once('moveend', () => { window.__took = performance.now() - window.__t0; }); }""")
    page.click("#ease")
    page.wait_for_function("() => window.__took !== undefined", timeout=10000)
    assert page.evaluate("() => window.__took") < 300      # was animated over 1000 ms

    page.click("#cluster")
    page.wait_for_function("() => window.__deckgl_instances.dmap.map.getLayer('c-unclustered')", timeout=10000)
    assert page.evaluate("""() => { const m = window.__deckgl_instances.dmap.map; return [
      m.getPaintProperty('c-clusters', 'circle-stroke-width'),
      m.getPaintProperty('c-unclustered', 'circle-stroke-width'),
      m.getStyle().sources.c.clusterMaxZoom]; }""") == [0, 0, 0]


def test_html_export_shows_widgets_and_views(tmp_path):
    from shiny_deckgl import MapWidget, layer_legend_widget, map_view, scatterplot_layer, zoom_widget
    out = tmp_path / "export.html"
    MapWidget("xmap", view_state={"longitude": 21.1, "latitude": 55.7, "zoom": 6}).to_html(
        [scatterplot_layer("pts", [[21.1, 55.7]], getPosition="@@d")], path=out,
        widgets=[zoom_widget(), layer_legend_widget(auto_introspect=True)], views=[map_view(id="inset", x=0, y=0, width=80, height=80)])
    with browser_page(out.as_uri(), "#xmap .deck-widget-zoom") as pg:
        assert pg.locator("#xmap .maplibregl-ctrl-zoom-in").count() == 0     # replaced, as in an app
        assert pg.evaluate("() => window.__deckgl_instances.xmap.overlay._deck.props.layers.length") == 1
        views = pg.evaluate("() => [].concat(window.__deckgl_instances.xmap.overlay._deck.props.views).map(v => v.id)")
        legend = "() => document.querySelector('#xmap .deck-layer-legend-widget').innerText.includes('pts')"
        pg.wait_for_function(legend, timeout=5000)
        pg.click("#xmap .deck-legend-cb")
        pg.wait_for_function("() => window.__deckgl_instances.xmap.overlay._deck.props.layers[0].props.visible === false", timeout=5000)
        assert views == ["maplibre", "inset"]             # deck.gl adds the map's own view


def test_patch_survives_when_the_map_libraries_load_late():
    """Messages queued until the CDN bundles are there keep their order.

    A patch sent right behind an update that goes over HTTP was replayed while
    that update was still being fetched, and the fetched layer overwrote it.
    """
    def _hold(route):
        time.sleep(3)
        route.continue_()

    layer = ("() => { const i = (window.__deckgl_instances || {}).hmap;"
             " const l = ((i && i.lastLayers) || []).find(l => l.id === 'big'); return (l && l.data) ? l : {}; }")
    with running_app("http_transport_app", PORT + 1):
        with browser_page(f"http://127.0.0.1:{PORT + 1}/", "#hmap .maplibregl-canvas",
                          before_load=lambda pg: pg.route(re.compile(r"maplibre-gl.*js$"), _hold)) as pg:
            pg.wait_for_function(f"() => (({layer})().data || []).length === 200000", timeout=60000)
            pg.wait_for_function(f"() => ({layer})().getRadius === 999", timeout=5000)


def test_html_export_survives_context_loss(tmp_path):
    from shiny_deckgl import MapWidget, map_view, scatterplot_layer, zoom_widget
    out = tmp_path / "export.html"
    MapWidget("xmap", view_state={"longitude": 21.1, "latitude": 55.7, "zoom": 6}).to_html(
        [scatterplot_layer("pts", [[21.1, 55.7]], getPosition="@@d")], path=out,
        widgets=[zoom_widget()], views=[map_view(id="inset", x=0, y=0, width=80, height=80)])
    with browser_page(out.as_uri(), "#xmap .deck-widget-zoom") as pg:
        pg.evaluate(_LOSE, "xmap")
        pg.wait_for_function("() => (window.__deckgl_instances.xmap || {})._rebuilds === 1", timeout=20000)
        pg.wait_for_selector("#xmap .deck-widget-zoom", timeout=10000)
        props = pg.evaluate("() => { const p = window.__deckgl_instances.xmap.overlay._deck.props;"
                            " return [p.layers.length, [].concat(p.views).map(v => v.id).includes('inset')]; }")
        assert props == [1, True]


def test_html_export_of_a_dark_session_is_dark(tmp_path):
    import asyncio

    from conftest import _FakeSession

    from shiny_deckgl import MapWidget, zoom_widget
    w = MapWidget("xmap", view_state={"longitude": 21.1, "latitude": 55.7, "zoom": 6}, follow_dark_mode=False)
    session, out = _FakeSession(), tmp_path / "export.html"

    async def _go_dark():
        await w.set_widget_theme(session, {"--button-background": "rgb(1, 1, 1)"}, {"--button-background": "rgb(2, 2, 2)"})
        await w.set_dark_mode(session, True)
    asyncio.run(_go_dark())
    w.to_html([], path=out, widgets=[zoom_widget()], session=session)
    with browser_page(out.as_uri(), "#xmap .deck-widget-zoom") as pg:
        pg.wait_for_timeout(500)
        assert pg.evaluate("() => getComputedStyle(document.querySelector('#xmap .deck-widget-container'))"
                           ".getPropertyValue('--button-background').trim()") == "rgb(2, 2, 2)"
        assert pg.evaluate("() => document.getElementById('xmap').classList.contains('deckgl-dark')")
