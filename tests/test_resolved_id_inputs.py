"""A map built with an id already resolved reads its own inputs by their full names.

Apps build a map inside a module server with ``module.resolve_id("map")`` or
``session.ns("map")``: a :class:`shiny.module.ResolvedId`, which the module's
``input`` takes as it is. The input names the map adds a suffix to must stay
resolved: as a plain string the module's ``input`` puts its prefix in front a
second time and Shiny refuses the name ("... is not a valid id"), which ended
the session at the first ``set_dark_mode`` or ``set_style`` (1.21.0).

The sessions here use Shiny's own ``Inputs``, scoped the way Shiny scopes a
module session, so the name check is Shiny's.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from shiny import reactive
from shiny._namespaces import namespace_context
from shiny.module import ResolvedId, current_namespace, resolve_id
from shiny.session import Inputs

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import _FakeSession  # noqa: E402

from shiny_deckgl import MapWidget  # noqa: E402

A, B, DARK = "https://x.test/a.json", "https://x.test/b.json", "https://x.test/dark.json"


def _sessions(ns: str = ""):
    """A root input map, and a session whose input is scoped to module *ns*."""
    root: dict = {}
    s = _FakeSession()
    s.input = Inputs(root, ns=ResolvedId(ns))
    return s, root


def _module_map(**kwargs):
    """The map as an app builds it in a nested module server."""
    with namespace_context("outer"), namespace_context("inner"):
        map_id = resolve_id("map")
        assert current_namespace() == "outer-inner"
    return MapWidget(map_id, **kwargs)


def _set(root: dict, name: str, value) -> None:
    root[name] = reactive.Value(value)


def _read(session, name: str):
    with reactive.isolate():
        return session.input[name]()


def test_set_dark_mode_in_a_module_with_a_resolved_id():
    w = _module_map(style=A, dark_style=DARK)
    s, _ = _sessions("outer-inner")
    asyncio.run(w.set_dark_mode(s, True))               # 1.21.0: ValueError
    assert w.current_style(s) == DARK
    assert s.messages, "the map was told"


def test_set_style_in_a_module_with_a_resolved_id():
    w = _module_map(style=A)
    s, _ = _sessions("outer-inner")
    asyncio.run(w.set_style(s, B, diff=True))
    assert w.current_style(s) == B


def test_the_browser_reports_are_read_under_the_full_names():
    """Not only no error: the reports the browser set are the ones read."""
    w = _module_map(style=A, dark_style=DARK)
    s, root = _sessions("outer-inner")
    asyncio.run(w.set_style(s, B, diff=True))
    _set(root, "outer-inner-map_style_error", {"style": B, "message": "404", "kept": A})
    assert w.current_style(s) == A
    _set(root, "outer-inner-map_dark_mode", {"dark": True, "style": DARK})
    assert w.current_style(s) == DARK


@pytest.mark.parametrize(
    "prop",
    ["click_input_id", "view_state_input_id", "dark_mode_input_id",
     "style_error_input_id", "reconnected_input_id", "drawn_features_input_id"],
)
def test_an_app_reads_an_input_id_through_the_module_input(prop):
    w = _module_map()
    s, root = _sessions("outer-inner")
    name = getattr(w, prop)
    assert name == f"outer-inner-map_{prop.removesuffix('_input_id')}"
    _set(root, name, 7)
    assert _read(s, name) == 7


def test_a_bare_id_still_gives_bare_names():
    """Built with a bare id in a module, the module's input adds the prefix."""
    with namespace_context("mod"):
        w = MapWidget("x", style=A, dark_style=DARK)
    assert w.click_input_id == "x_click" and not isinstance(w.click_input_id, ResolvedId)
    s, root = _sessions("mod")
    _set(root, "mod-x_click", 3)
    assert _read(s, w.click_input_id) == 3
    asyncio.run(w.set_dark_mode(s, True))
    assert w.current_style(s) == DARK


def test_an_id_shiny_refuses_as_bare_is_a_full_name():
    """A plain string with a hyphen (a resolved id passed through str()) is used
    as the page id unchanged, so its inputs carry that name too."""
    with namespace_context("mod"):
        w = MapWidget("mod-map", style=A, dark_style=DARK)
    assert w.id == "mod-map"
    for ns in ("mod", ""):
        s, root = _sessions(ns)
        asyncio.run(w.set_dark_mode(s, True))
        _set(root, "mod-map_click", 5)
        assert _read(s, w.click_input_id) == 5


class _RoutingSession(_FakeSession):
    """dynamic_route and set_message_handler resolve the name the way a
    module's session does (shiny.session.SessionProxy)."""

    def __init__(self, ns: str):
        super().__init__()
        self.input = Inputs({}, ns=ResolvedId(ns))
        self.names: list[str] = []

    def dynamic_route(self, name, handler):
        self.names.append(self.input._ns(name))
        return f"session/x/dynamic_route/{self.names[-1]}?w="

    def set_message_handler(self, name, handler, *, _handler_session=None):
        self.names.append(self.input._ns(name))


def test_a_large_update_goes_by_a_route_named_in_full():
    w = _module_map(style=A)
    s = _RoutingSession("outer-inner")
    w.http_transport_threshold = 1
    asyncio.run(w.update(s, [{"type": "ScatterplotLayer", "id": "p", "data": [[0, 0]]}]))
    assert s.names == ["outer-inner-map_payload"]
    assert "url" in s.messages[-1][1]


def test_bookmark_excludes_are_full_names():
    """A module's bookmark resolves each excluded name at bookmark time
    (shiny.bookmark BookmarkProxy: ``str(self._ns(name))``)."""
    import types

    w = _module_map()
    s = _RoutingSession("outer-inner")
    s.bookmark = types.SimpleNamespace(
        exclude=[], store="url", on_bookmark=lambda fn: None, on_restored=lambda fn: None
    )
    w.enable_bookmarking(s)
    resolved = [str(s.input._ns(name)) for name in s.bookmark.exclude]   # 1.21.0: ValueError
    assert "outer-inner-map_click" in resolved and "outer-inner-map_style_error" in resolved


def test_rpc_handler_is_a_full_name():
    w = _module_map()
    assert w.rpc_reply_handler_name == "outer-inner-map_rpc_reply"
    s = _RoutingSession("outer-inner")
    s.set_message_handler(w.rpc_reply_handler_name, None)
    assert s.names == ["outer-inner-map_rpc_reply"]
    with namespace_context("mod"):
        bare = MapWidget("x")
    assert bare.rpc_reply_handler_name == "x_rpc_reply"


def _bookmark_session(ns: str):
    import types

    s = _RoutingSession(ns)
    s.ns = ResolvedId(ns)
    s.saved, s.restored = [], []
    s.bookmark = types.SimpleNamespace(
        exclude=[], store="url", on_bookmark=s.saved.append, on_restored=s.restored.append
    )
    return s


@pytest.mark.parametrize(
    "build, ns, page_id",
    [
        (lambda: _module_map(style=A), "outer-inner", "outer-inner-map"),
        (lambda: MapWidget("mod-map", style=A), "mod", "mod-map"),
        (lambda: MapWidget("map", style=A), "", "map"),
    ],
)
def test_a_bookmark_saves_and_restores_through_a_module(build, ns, page_id):
    """Save and restore scoped the way Shiny scopes a module's bookmark:
    BookmarkProxy puts the module's prefix in front of each value key (it
    refused the plain "mod-map"), and RestoreState._state_within_namespace keeps
    the module's own names without the prefix (the full name was not found)."""
    import types

    from shiny.bookmark import RestoreState

    w = build()
    assert w.id == page_id
    one = _bookmark_session(ns)
    w.enable_bookmarking(one)
    asyncio.run(w.set_style(one, B))
    scoped = types.SimpleNamespace(values={}, input={})
    for fn in one.saved:
        fn(scoped)
    root_values = {str(ResolvedId(ns)(k)): v for k, v in scoped.values.items()}
    assert list(root_values) == [page_id]
    root_input = {f"{page_id}_view_state": {"longitude": 21.0, "latitude": 55.5, "zoom": 9}}
    restore = RestoreState(input=root_input, values=root_values, dir=None)
    if ns:
        restore = restore._state_within_namespace(ResolvedId(ns))

    two = _bookmark_session(ns)
    w.enable_bookmarking(two)
    for fn in two.restored:
        asyncio.run(fn(restore))
    assert w.current_style(two) == B
    sent = two.messages
    assert any(h == "deck_set_style" and p["id"] == page_id and p.get("style") == B
               for h, p in sent), sent
    assert any(h == "deck_fly_to" and p["id"] == page_id
               and (p.get("viewState") or {}).get("longitude") == 21.0 for h, p in sent), sent
