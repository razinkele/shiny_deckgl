"""Demo sidebars are ARIA landmarks."""
from __future__ import annotations

import re


def test_every_demo_sidebar_is_a_labelled_landmark():
    from shiny_deckgl._app_ui import build_ui
    html = str(build_ui())
    labels = re.findall(r'<aside[^>]*aria-label="([^"]+)"', html)
    assert len(labels) == 12, labels
    assert all(label.endswith(" settings") for label in labels)
    assert len(set(labels)) == 12   # one name per tab


def test_a_sidebar_does_not_look_at_what_shiny_accepts(monkeypatch):
    """`role` and `aria_label` are passed always: every supported Shiny takes them."""
    import shiny.ui

    from shiny_deckgl import _app_ui
    seen: list[dict] = []
    monkeypatch.setattr(shiny.ui, "sidebar", lambda *children, **kwargs: seen.append(kwargs))
    _app_ui._sidebar("Layers", "x")
    assert seen == [{"role": "complementary", "aria_label": "Layers settings"}]
