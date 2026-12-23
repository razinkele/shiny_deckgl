"""Features that did nothing, or failed, in the browser before 1.17.3.

Needs chromium and network access for the CDN bundles.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("playwright")
pytestmark = pytest.mark.browser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _e2e_app import browser_page, running_app  # noqa: E402

PORT = 18791


@pytest.fixture(scope="module")
def page():
    with running_app("widget_fixes_app", PORT):
        with browser_page(f"http://127.0.0.1:{PORT}/", "#wmap .maplibregl-canvas") as pg:
            pg.wait_for_function(
                "() => ['wmap', 'navmap', 'mod-m'].every(id => {"
                " const i = (window.__deckgl_instances || {})[id];"
                " return i && i.lastLayers && i.lastLayers.length === 1; })", timeout=30000)
            pg.wait_for_function("() => document.querySelector('#wmap .deck-widget-reset-focus')", timeout=15000)
            pg.wait_for_timeout(1000)
            yield pg


def _centre(page, id):
    page.locator(id).scroll_into_view_if_needed()
    b = page.locator(id).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def test_rpc_answers_inside_a_shiny_module(page):
    page.wait_for_function("() => document.getElementById('mod-answer').innerText === 'zoom=6.0'", timeout=15000)


def test_info_widget_shows_the_hovered_feature(page):
    """Also proves the nested accessor and the unbounded clip draw the layer."""
    x, y = _centre(page, "#wmap")
    page.mouse.move(x - 150, y)
    page.mouse.move(x, y, steps=5)
    page.wait_for_function(
        "() => { const e = document.querySelector('#wmap .deck-widget-info b');"
        " return e && e.innerText === 'Nida'; }", timeout=10000)


def test_context_menu_opens_and_reports_the_choice(page):
    x, y = _centre(page, "#wmap")
    page.mouse.click(x + 100, y + 60, button="right")
    page.locator("#wmap .deck-widget-context-menu li", has_text="Alpha").click(timeout=10000)
    page.wait_for_function(
        "() => document.getElementById('event').innerText === 'ContextMenuWidget:menuItemSelected:a'", timeout=10000)
    page.wait_for_function("() => !document.querySelector('#wmap .deck-widget-context-menu li')", timeout=5000)


def test_reset_view_returns_to_the_initial_camera(page):
    page.evaluate("() => window.__deckgl_instances.wmap.map.jumpTo({zoom: 9, center: [25, 57], bearing: 40})")
    page.click("#wmap .deck-widget-reset-focus")
    page.wait_for_function(
        "() => { const m = window.__deckgl_instances.wmap.map, c = m.getCenter();"
        " return Math.abs(m.getZoom() - 6) < 1e-6 && Math.abs(c.lng - 21.1) < 1e-6 && m.getBearing() === 0; }",
        timeout=10000)


def test_zoom_widget_replaces_the_default_navigation_control(page):
    page.wait_for_function("() => document.querySelector('#navmap .deck-widget-zoom')", timeout=10000)
    assert page.locator("#navmap .maplibregl-ctrl-zoom-in").count() == 0

    # Without the widget the map must not be left with no zoom control.
    page.click("#drop")
    page.wait_for_function("() => document.querySelector('#navmap .maplibregl-ctrl-zoom-in')", timeout=10000)
    before = page.evaluate("() => window.__deckgl_instances.navmap.map.getZoom()")
    page.click("#navmap .maplibregl-ctrl-zoom-in")
    page.wait_for_function(f"() => window.__deckgl_instances.navmap.map.getZoom() > {before}", timeout=5000)
