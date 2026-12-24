"""After a failed set_style(diff=True) the old basemap stays in force.

The browser reports it through style_error_input_id with ``kept``, the URL of
the basemap still on the map; a failed full load has none.
"""
from __future__ import annotations

import asyncio
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import _FakeSession  # noqa: E402

from shiny_deckgl import MapWidget  # noqa: E402

A, B, C, DARK = ("https://x.test/a.json", "https://x.test/b.json", "https://x.test/c.json",
                 "https://x.test/dark.json")


class _Input:
    def __init__(self):
        self.value = None

    def is_set(self):
        return self.value is not None

    def __call__(self):
        return self.value


def _session():
    s = _FakeSession()
    s.input = {"m_style_error": _Input(), "m_dark_mode": _Input()}
    return s, s.input["m_style_error"], s.input["m_dark_mode"]


def _failed(style, kept):
    return {"style": style, "message": "Not Found (404)", "kept": kept}


def test_a_failed_diff_goes_back_to_the_basemap_that_stays():
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))
    assert w.current_style(s) == B
    error.value = _failed(B, A)
    assert w.current_style(s) == A
    assert json.loads(w.to_json([], session=s))["style"] == A
    html = w.to_html([], session=s)
    assert A in html and B not in html


def test_going_back_stays_in_the_session_that_was_told():
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    other = _session()[0]
    for session in (s, other):
        asyncio.run(w.set_style(session, C))
        asyncio.run(w.set_style(session, B, diff=True))
    error.value = _failed(B, C)                         # not the constructed style
    assert w.current_style(s) == C
    assert w.current_style(other) == B and w.current_style() == A


def test_a_failed_full_load_stays_the_style_in_force():
    """The map shows no basemap then, and the documented fallback compares with this."""
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B))
    error.value = _failed(B, None)
    assert w.current_style(s) == B
    error.value = {"style": B, "message": "an older client"}
    assert w.current_style(s) == B


def test_a_report_counts_once_and_does_not_undo_a_newer_request():
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = _failed(B, A)
    asyncio.run(w.set_style(s, B, diff=True))           # tried again before anyone asked
    assert w.current_style(s) == B
    asyncio.run(w.set_style(s, C))
    assert w.current_style(s) == C
    error.value = _failed(B, A)                         # late, about a request that is history
    assert w.current_style(s) == C


def test_a_failed_diff_does_not_come_back_with_dark_mode():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = _failed(B, A)
    asyncio.run(w.set_dark_mode(s, True))
    assert w.current_style(s) == DARK
    asyncio.run(w.set_dark_mode(s, False))
    assert w.current_style(s) == A


def test_a_failed_diff_reported_after_the_browser_went_dark():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, dark = _session()
    asyncio.run(w.set_style(s, B, diff=True))
    dark.value = {"dark": True, "style": DARK}
    error.value = _failed(B, A)
    assert w.current_style(s) == DARK
    dark.value = {"dark": False, "style": A}
    assert w.current_style(s) == A


def test_the_dark_style_is_not_touched_by_a_failed_light_one():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, dark = _session()
    asyncio.run(w.set_style(s, DARK, diff=True))        # the same URL, asked for in light mode
    error.value = _failed(DARK, A)
    assert w.current_style(s) == A
    dark.value = {"dark": True, "style": DARK}
    assert w.current_style(s) == DARK


def test_a_bookmark_after_a_failed_diff_names_the_basemap_that_stays():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, _ = _session()
    hooks = []
    s.bookmark = types.SimpleNamespace(exclude=[], store="url", on_bookmark=hooks.append,
                                       on_restored=lambda fn: None)
    w.enable_bookmarking(s)
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = _failed(B, A)
    state = types.SimpleNamespace(input={}, values={})
    hooks[0](state)
    assert state.values["m"]["style"] == A
    assert state.values["m"]["styles"] == {"light": A, "dark": DARK}


# The report names the mode the style was chosen for: the session may be in the other one by now.

def test_a_late_report_repairs_its_own_mode_after_a_request_in_the_other():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))           # for light mode
    asyncio.run(w.set_dark_mode(s, True))
    asyncio.run(w.set_style(s, C))                      # for dark mode
    error.value = {**_failed(B, A), "dark": False}
    assert w.current_style(s) == C
    asyncio.run(w.set_dark_mode(s, False))
    assert w.current_style(s) == A


def test_a_late_report_leaves_the_same_url_alone_in_the_other_mode():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))           # for light mode: fails
    asyncio.run(w.set_dark_mode(s, True))
    asyncio.run(w.set_style(s, B))                      # for dark mode: the app's choice
    error.value = {**_failed(B, A), "dark": False}
    assert w.current_style(s) == B
    asyncio.run(w.set_dark_mode(s, False))
    assert w.current_style(s) == A
    asyncio.run(w.set_dark_mode(s, True))
    assert w.current_style(s) == B


def test_a_failed_dark_style_goes_back_in_dark_mode_only():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, _ = _session()
    asyncio.run(w.set_dark_mode(s, True))
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = {**_failed(B, DARK), "dark": True}
    assert w.current_style(s) == DARK
    asyncio.run(w.set_dark_mode(s, False))
    assert w.current_style(s) == A


def test_the_browser_cannot_name_a_basemap_the_app_never_chose():
    """Exports and bookmarks carry the style on to other readers."""
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = _failed(B, "https://elsewhere.test/style.json")
    assert w.current_style(s) == B
    asyncio.run(w.set_style(s, C, diff=True))
    error.value = _failed(C, B)                         # B was the app's own choice before
    assert w.current_style(s) == B


# What the server remembers about the styles it sent must not get in its own way.

def test_a_session_that_cannot_be_weakly_referenced_can_change_style_twice():
    async def _send(handler, payload):
        sent.append(payload["style"])

    sent = []
    s = types.SimpleNamespace(send_custom_message=_send)
    w = MapWidget("m", style=A)
    asyncio.run(w.set_style(s, B))
    asyncio.run(w.set_style(s, C, diff=True))
    assert sent == [B, C] and callable(w._styles_sent)
    asyncio.run(MapWidget("m", style=A).set_style(_FakeSession(), B))


def test_a_basemap_given_as_a_dict_is_still_sent():
    style = {"version": 8, "sources": {}, "layers": []}
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, style))
    assert s.messages[-1][1]["style"] == style and w.current_style(s) == style
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = _failed(B, None)                      # the browser cannot name a dict
    assert w.current_style(s) == B
    asyncio.run(w.set_style(s, C, diff=True))
    error.value = _failed(C, B)
    assert w.current_style(s) == B


def test_a_basemap_restored_from_a_bookmark_can_be_the_one_that_stays():
    w = MapWidget("m", style=A, dark_style=DARK)
    s, error, _ = _session()
    asyncio.run(w._restore_styles(s, {"light": C, "dark": DARK}, False))
    assert w.current_style(s) == C
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = _failed(B, C)
    assert w.current_style(s) == C


def test_only_the_last_few_styles_are_remembered():
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, C))
    for n in range(40):
        asyncio.run(w.set_style(s, f"https://x.test/{n}.json", diff=True))
    error.value = _failed("https://x.test/39.json", C)          # C was sent too long ago
    assert w.current_style(s) == "https://x.test/39.json"
    error.value = _failed("https://x.test/39.json", "https://x.test/30.json")
    assert w.current_style(s) == "https://x.test/30.json"


def test_a_diff_that_hung_and_then_failed_goes_back_with_the_second_report():
    w = MapWidget("m", style=A)
    s, error, _ = _session()
    asyncio.run(w.set_style(s, B, diff=True))
    error.value = {"style": B, "message": "Not loaded within 30 seconds", "kept": None, "dark": False}
    assert w.current_style(s) == B
    error.value = _failed(B, A)
    assert w.current_style(s) == A
