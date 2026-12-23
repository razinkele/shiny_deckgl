"""Exports follow the controls a session changed at run time."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import _FakeSession  # noqa: E402

from shiny_deckgl import MapWidget  # noqa: E402


def _types(spec):
    return None if spec["controls"] is None else [c["type"] for c in spec["controls"]]


def _spec(w, session=None):
    return json.loads(w.to_json([], session=session))


def test_add_replace_and_remove_follow_the_client_rule():
    w, s = MapWidget("m"), _FakeSession()
    asyncio.run(w.add_control(s, "scale", "bottom-left"))
    assert _types(_spec(w, s)) == ["navigation", "scale"]
    asyncio.run(w.add_control(s, "scale", "bottom-right", options={"unit": "metric"}))
    assert _spec(w, s)["controls"][1] == {"type": "scale", "position": "bottom-right", "options": {"unit": "metric"}}
    asyncio.run(w.remove_control(s, "scale"))
    assert _types(_spec(w, s)) is None                      # back to the default
    asyncio.run(w.set_controls(s, []))
    assert _types(_spec(w, s)) == []


def test_other_sessions_and_the_widget_keep_their_controls():
    w, a, b = MapWidget("m"), _FakeSession(), _FakeSession()
    asyncio.run(w.set_controls(a, [{"type": "fullscreen"}]))
    assert _types(_spec(w, a)) == ["fullscreen"]
    assert _types(_spec(w, b)) is None and _types(_spec(w)) is None


def test_our_navigation_control_stays_ours_through_json():
    w, s = MapWidget("m"), _FakeSession()
    asyncio.run(w.add_control(s, "scale"))
    text = w.to_json([], session=s)
    again, _ = MapWidget.from_json(text)
    assert again.to_json([]) == text
    assert 'data-implicit-navigation="true"' in str(again.ui())


def test_a_navigation_control_the_app_added_is_its_own():
    w, s = MapWidget("m"), _FakeSession()
    asyncio.run(w.add_control(s, "navigation", "top-right"))
    assert "data_implicit_navigation" not in w._map_data_attrs(s)
    assert _types(_spec(w, s)) == ["navigation"]
