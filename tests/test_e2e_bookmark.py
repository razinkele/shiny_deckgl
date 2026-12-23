"""Bookmarking end to end: move the map, hide a layer, bookmark, reopen the URL.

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

PORT = 18781
MODULE_PORT = 18792

_READY = ("() => window.__deckgl_instances && window.__deckgl_instances['ID']"
          " && window.__deckgl_instances['ID'].overlay._deck.props.layers.length === 2")
_STATE = """() => { const i = window.__deckgl_instances['ID']; const c = i.map.getCenter();
  const b = i.overlay._deck.props.layers.find(l => l.id === 'buoys');
  return { lng: c.lng, lat: c.lat, zoom: i.map.getZoom(), buoys: b.props.visible !== false }; }"""


@pytest.mark.parametrize("app,port,ns", [("bookmark_app", PORT, ""), ("bookmark_module_app", MODULE_PORT, "mod-")])
def test_bookmark_restores_camera_and_hidden_layer(app, port, ns):
    ready, state, url_box = _READY.replace("ID", ns + "bmap"), _STATE.replace("ID", ns + "bmap"), f"document.getElementById('{ns}url')"
    with running_app(app, port):
        with browser_page(f"http://127.0.0.1:{port}/", f"#{ns}bmap .maplibregl-canvas") as pg:
            pg.wait_for_function(ready, timeout=30000)
            pg.evaluate(f"() => window.__deckgl_instances['{ns}bmap'].map.jumpTo({{center: [24.5, 58.2], zoom: 7.25}})")
            pg.wait_for_function(f"() => Math.abs(window.__deckgl_instances['{ns}bmap'].map.getZoom() - 7.25) < 0.01", timeout=5000)
            pg.click(f"#{ns}hide")
            pg.wait_for_function(f"() => ({state})().buoys === false", timeout=5000)
            pg.wait_for_timeout(500)                     # let the moveend view_state input land
            pg.click(f"#{ns}save")
            pg.wait_for_function(f"() => {url_box}.innerText.includes('_state_id_=')"
                                 f" || {url_box}.innerText.includes('_inputs_')", timeout=10000)
            url = pg.inner_text(f"#{ns}url")
            assert "bmap_view_state" in url and "bmap_click" not in url
            saved = pg.evaluate(state)

            # A fresh session at the bookmark URL (same page: a new page in the
            # implicit context is not allowed by Playwright).
            pg.goto(url)
            pg.wait_for_selector(f"#{ns}bmap .maplibregl-canvas", timeout=30000)
            pg.wait_for_function(ready, timeout=30000)
            pg.wait_for_function(f"() => Math.abs(({state})().zoom - 7.25) < 0.05", timeout=15000)
            pg.wait_for_function(f"() => ({state})().buoys === false", timeout=10000)
            restored = pg.evaluate(state)
            assert abs(restored["lng"] - saved["lng"]) < 0.01 and abs(restored["lat"] - saved["lat"]) < 0.01
