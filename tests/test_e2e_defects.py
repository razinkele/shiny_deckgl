"""Defects found while using 1.18.0: dark legends, exported controls, theme button, views.

Most run on a ``to_html()`` page, which uses the same client code as an app.
Needs chromium and network access for the CDN bundles.
"""
from __future__ import annotations

import asyncio
import json
import sys
import warnings
from pathlib import Path
from urllib.parse import quote

import pytest

pytest.importorskip("playwright")
pytestmark = pytest.mark.browser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _e2e_app import browser_page, running_app  # noqa: E402
from conftest import _FakeSession  # noqa: E402

from shiny_deckgl import (  # noqa: E402
    MapWidget, first_person_view, globe_view, layer_legend_widget, map_view, orbit_view,
    orthographic_view, scatterplot_layer, theme_widget, zoom_widget,
)

PORT = 18795


def _style(name, colour="#88bbee"):
    return "data:application/json," + quote(json.dumps({
        "version": 8, "name": name, "sources": {},
        "layers": [{"id": "bg", "type": "background", "paint": {"background-color": colour}}]}))


VIEW = {"longitude": 21.1, "latitude": 55.7, "zoom": 6}


def _widget(**kwargs):
    return MapWidget("m", view_state=dict(VIEW), **{"style": _style("light"), **kwargs})


def _points():
    return [scatterplot_layer("pts", [[21.1, 55.7]], getPosition="@@d", getRadius=20000)]


def _open(tmp_path, widget, layers=None, before_load=None, **kwargs):
    out = tmp_path / "page.html"
    widget.to_html(_points() if layers is None else layers, path=out, **kwargs)
    return browser_page(out.as_uri(), "#m .maplibregl-canvas", before_load=before_load)


# Lowest WCAG contrast between text and what is behind it, over the legend.
_CONTRAST = """() => {
  const rgb = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const behind = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c[3] !== 0) return c.slice(0, 3); } };
  const out = {};
  for (const e of document.querySelectorAll('.deck-legend-title, .deck-legend-arrow, .deck-legend-label')) {
    const a = lum(rgb(getComputedStyle(e).color).slice(0, 3)), b = lum(behind(e));
    out[e.className] = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); }
  return out; }"""


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("collapsed", [False, True])
def test_legend_text_is_readable(tmp_path, dark, collapsed):
    session = _FakeSession()
    w = _widget()
    asyncio.run(w.set_dark_mode(session, dark))
    legend = layer_legend_widget(auto_introspect=True, title="Points", collapsed=collapsed)
    with _open(tmp_path, w, widgets=[legend], session=session) as pg:
        pg.wait_for_selector("#m .deck-legend-title", timeout=10000)
        got = pg.evaluate(_CONTRAST)
        assert {"deck-legend-title", "deck-legend-arrow", "deck-legend-label"} <= set(got)
        assert min(got.values()) >= 4.5, got


def test_export_has_the_controls_added_at_run_time(tmp_path):
    session, w = _FakeSession(), _widget()
    asyncio.run(w.add_control(session, "scale", "bottom-left"))
    with _open(tmp_path, w, session=session) as pg:
        pg.wait_for_selector("#m .maplibregl-ctrl-scale", state="attached", timeout=5000)
        assert pg.locator("#m .maplibregl-ctrl-zoom-in").count() == 1


def test_exported_default_navigation_still_gives_way_to_a_zoom_widget(tmp_path):
    session, w = _FakeSession(), _widget()
    asyncio.run(w.add_control(session, "scale", "bottom-left"))
    with _open(tmp_path, w, session=session, widgets=[zoom_widget()]) as pg:
        pg.wait_for_selector("#m .deck-widget-zoom", timeout=10000)
        assert pg.evaluate("() => Object.keys(window.__deckgl_instances.m.controls)") == ["scale"]


_BUTTON = "#m .deck-widget-theme button"
_MODE = """() => { const i = window.__deckgl_instances.m, el = document.getElementById('m');
  return { dark: el.classList.contains('deckgl-dark'), style: JSON.parse(decodeURIComponent(i.currentStyle.split(',').slice(1).join(','))).name,
    moon: !!el.querySelector('.deck-widget-theme .deck-widget-moon'),
    background: getComputedStyle(el.querySelector('.deck-widget-container')).getPropertyValue('--button-background').trim() }; }"""
_LIGHT_THEME, _DARK_THEME = {"--button-background": "rgb(1, 1, 1)"}, {"--button-background": "rgb(2, 2, 2)"}
_IS_LIGHT = {"dark": False, "style": "light", "moon": False, "background": "rgb(1, 1, 1)"}
_IS_DARK = {"dark": True, "style": "dark", "moon": True, "background": "rgb(2, 2, 2)"}


def _themed(tmp_path, session=None, **kwargs):
    w = _widget(dark_style=_style("dark", "#112233"), widget_theme=_LIGHT_THEME, dark_widget_theme=_DARK_THEME)
    if session is not None:
        asyncio.run(w.set_dark_mode(session, True))
    return _open(tmp_path, w, widgets=[theme_widget(**kwargs)], session=session)


def test_theme_button_switches_the_map_both_ways(tmp_path):
    with _themed(tmp_path) as pg:
        pg.wait_for_selector(_BUTTON, timeout=10000)
        assert pg.evaluate(_MODE) == _IS_LIGHT
        pg.click(_BUTTON)
        pg.wait_for_timeout(300)
        assert pg.evaluate(_MODE) == _IS_DARK
        pg.click(_BUTTON)
        pg.wait_for_timeout(300)
        assert pg.evaluate(_MODE) == _IS_LIGHT


def test_theme_button_shows_a_mode_the_page_or_an_update_brings(tmp_path):
    with _themed(tmp_path) as pg:
        pg.wait_for_selector(_BUTTON, timeout=10000)
        pg.evaluate("() => document.documentElement.setAttribute('data-bs-theme', 'dark')")
        pg.wait_for_timeout(300)
        assert pg.evaluate(_MODE) == _IS_DARK
        # deck.gl is handed the same widgets again, then rebuilt ones
        pg.evaluate("""() => { const i = window.__deckgl_instances.m; i.overlay.setProps({pickingRadius: 3});
          i.overlay.setProps({widgets: window.__deckgl_buildWidgets([{'@@widgetClass': '_ThemeWidget'}], 'm')}); }""")
        pg.wait_for_timeout(300)
        assert pg.evaluate(_MODE)["moon"]
        pg.click(_BUTTON)
        pg.wait_for_timeout(300)
        assert pg.evaluate(_MODE)["dark"] is False and not pg.evaluate(_MODE)["moon"]
        pg.click(_BUTTON)                       # an outdated button would ask for light again
        pg.wait_for_timeout(300)
        assert pg.evaluate(_MODE)["dark"] and pg.evaluate(_MODE)["moon"]


def test_theme_button_starts_in_the_mode_of_a_dark_map(tmp_path):
    with _themed(tmp_path, session=_FakeSession()) as pg:
        pg.wait_for_selector(_BUTTON, timeout=10000)
        assert pg.evaluate(_MODE)["moon"] and pg.evaluate(_MODE)["dark"]


def test_theme_button_reaches_the_server():
    with running_app("dark_mode_app", PORT):
        with browser_page(f"http://127.0.0.1:{PORT}/", "#dmap .deck-widget-theme button") as pg:
            pg.click("#dmap .deck-widget-theme button")
            pg.wait_for_function("() => document.getElementById('reported').innerText.startsWith('dark=True')", timeout=5000)
            pg.wait_for_function("() => /dark-matter/.test(document.getElementById('server_style').innerText)", timeout=5000)


_VIEWPORTS = """() => window.__deckgl_instances.m.overlay._deck.getViewports()
  .map(v => [v.id, v.x, v.y, v.width, v.height, v.project([21.1, 55.7]).slice(0, 2).map(Math.round)])"""


@pytest.mark.parametrize(("view", "hint"), [
    (map_view(controller=True), None),
    (globe_view(controller=True), 'set_projection(session, "globe")'),
    (orbit_view(target=[0, 0, 0], zoom=4), "OrbitView"),
    (orthographic_view(), "OrthographicView"),
    (first_person_view(), "FirstPersonView"),
], ids=["map", "globe", "orbit", "orthographic", "first-person"])
def test_a_view_that_would_cover_the_map_is_left_out(tmp_path, view, hint):
    """It drew every layer a second time, from its own camera, over the map."""
    said = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        page = _open(tmp_path, _widget(), views=[view],
                     before_load=lambda pg: pg.on("console", lambda m: said.append(m.text)))
    with page as pg:
        pg.wait_for_timeout(500)
        assert [v[0] for v in pg.evaluate(_VIEWPORTS)] == ["maplibre"]
    messages = [str(w.message) for w in caught]
    if hint is None:
        assert messages == [] and not [t for t in said if "covers the map" in t]
    else:
        assert len(messages) == 1 and hint in messages[0]
        assert any("covers the map" in t for t in said)


def test_a_boxed_view_is_drawn_as_an_inset(tmp_path):
    """The example in the API reference."""
    inset = map_view(id="overview", x="70%", y="5%", width="25%", height="25%", clear=True,
                     viewState={"id": "maplibre", "zoom": 3})
    with _open(tmp_path, _widget(), views=[inset]) as pg:
        pg.wait_for_timeout(500)
        views = {v[0]: v[1:] for v in pg.evaluate(_VIEWPORTS)}
        assert set(views) == {"maplibre", "overview"}
        _, _, width, height, centre = views["overview"]
        assert width < views["maplibre"][2] / 3 and centre == [round(width / 2), round(height / 2)]


def test_export_of_a_dark_session_can_go_back_to_light(tmp_path):
    session = _FakeSession()
    w = _widget(dark_style=_style("dark", "#112233"), widget_theme=_LIGHT_THEME, dark_widget_theme=_DARK_THEME)
    asyncio.run(w.set_dark_mode(session, True))
    with _open(tmp_path, w, widgets=[theme_widget()], session=session) as pg:
        pg.wait_for_selector(_BUTTON, timeout=10000)
        assert pg.evaluate(_MODE) == _IS_DARK
        for expected in (_IS_LIGHT, _IS_DARK):
            pg.click(_BUTTON)
            pg.wait_for_timeout(300)
            assert pg.evaluate(_MODE) == expected


def test_messages_in_a_live_app():
    """Control order, a removed default control, and a button the app takes over."""
    send = "([name, msg]) => window.Shiny.shinyapp.dispatchMessage(JSON.stringify({custom: {[name]: {id: 'dmap', ...msg}}}))"
    with running_app("state_app", PORT):
        with browser_page(f"http://127.0.0.1:{PORT}/", "#dmap .maplibregl-canvas") as pg:
            pg.wait_for_function("() => window.__deckgl_instances?.dmap?.map.isStyleLoaded()", timeout=30000)
            controls = "() => Object.keys(window.__deckgl_instances.dmap.controls)"

            # the default navigation control, displaced by the app's zoom widget, then removed
            pg.wait_for_selector("#dmap .deck-widget-zoom", timeout=5000)
            pg.evaluate(send, ["deck_remove_control", {"controlType": "navigation"}])
            pg.evaluate(send, ["deck_set_widgets", {"widgets": []}])
            pg.wait_for_selector("#dmap .deck-widget-zoom", state="detached", timeout=5000)
            assert pg.evaluate(controls) == []

            # added and removed while a basemap loads
            pg.evaluate(f"(messages) => {{ messages.forEach({send}); }}", [
                ["deck_set_style", {"style": _style("next")}],
                ["deck_add_control", {"controlType": "scale"}],
                ["deck_remove_control", {"controlType": "scale"}]])
            pg.wait_for_timeout(1500)
            assert pg.evaluate(controls) == []

            # a button that followed the map, now set by the app
            theme = {"@@widgetClass": "_ThemeWidget"}
            pg.evaluate(send, ["deck_set_widgets", {"widgets": [theme]}])
            pg.wait_for_selector("#dmap .deck-widget-sun", timeout=5000)
            pg.evaluate(send, ["deck_set_widgets", {"widgets": [{**theme, "themeMode": "light"}]}])
            pg.evaluate(send, ["deck_set_dark_mode", {"dark": True}])
            pg.wait_for_function("() => window.__deckgl_instances.dmap.dark", timeout=5000)
            assert pg.locator("#dmap .deck-widget-sun").count() == 1
