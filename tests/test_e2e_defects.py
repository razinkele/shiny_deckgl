"""Defects found while using 1.18.0: dark legends, exported controls, theme button, views.

Most run on a ``to_html()`` page, which uses the same client code as an app.
Needs chromium and network access for the CDN bundles.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

pytest.importorskip("playwright")
pytestmark = pytest.mark.browser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _e2e_app import browser_page, running_app  # noqa: E402
from conftest import _FakeSession  # noqa: E402

from shiny_deckgl import (  # noqa: E402
    MapWidget, layer_legend_widget, scatterplot_layer, theme_widget, zoom_widget,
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


def _open(tmp_path, widget, layers=None, **kwargs):
    out = tmp_path / "page.html"
    widget.to_html(_points() if layers is None else layers, path=out, **kwargs)
    return browser_page(out.as_uri(), "#m .maplibregl-canvas")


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
