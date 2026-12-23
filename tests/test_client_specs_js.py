"""Client-side handling of specs that used to fail without a word (1.17.3).

propertyAccessor: "@@d.a.b" read a key named "a.b" only.
resolveExtensions: ClipExtension without clipBounds hid the layer.
buildWidgets: InfoWidget needs a function, ResetViewWidget a view state.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import asyncio

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _js_harness import extract_function, extract_var, requires_node, run_js  # noqa: E402
from conftest import _FakeSession  # noqa: E402

_FAKES = r"""
var warned = [];
var console = { warn: function (m) { warned.push(m); }, error: function (m) { warned.push(m); } };
var EL = { dataset: { initialLongitude: '21', initialLatitude: '55', initialZoom: '6' } };
var document = { getElementById: function () { return EL; } };
function W(props) { this.props = props; }
function E(opts) { this.opts = opts; }
var deck = { InfoWidget: W, ResetViewWidget: W, ClipExtension: E, MaskExtension: E };
function sanitizeHtml(h) { return h; }
"""
_NAMES = ["escapeHtml", "interpolateTemplate", "propertyAccessor", "resolveWidgetClass", "resolveExtensions",
          "readInitialViewState", "infoTooltip", "attachWidgetEvents", "assignWidgetIds", "buildWidgets"]


def _js(body):
    prelude = "\n".join([_FAKES, extract_var("WIDGET_EVENTS")] + [extract_function(n) for n in _NAMES])
    return run_js(prelude, "(function(){" + body + "})()")


@requires_node
def test_dotted_accessor_reads_the_exact_key_first_then_the_path():
    assert _js("""
        var f = propertyAccessor('a.b');
        return [f({a: {b: 1}}), f({'a.b': 2, a: {b: 1}}), f({a: null}) === undefined, propertyAccessor('a')({a: 3})];
    """) == [1, 2, True, 3]


@requires_node
def test_clip_extension_without_bounds_is_skipped_with_a_warning():
    assert _js("""
        var a = {id: 'x', '@@extensions': ['ClipExtension', 'MaskExtension']};
        var b = {id: 'y', clipBounds: [0, 0, 1, 1], '@@extensions': ['ClipExtension']};
        resolveExtensions(a); resolveExtensions(b);
        return [a.extensions.length, b.extensions.length, warned.length, /clipBounds/.test(warned[0])];
    """) == [1, 1, 1, True]


@requires_node
def test_info_widget_templates_become_a_tooltip_function():
    assert _js("""
        var t = buildWidgets([{'@@widgetClass': '_InfoWidget', id: 'a', text: '{name} {n.m}'}], 'm')[0].props;
        var h = buildWidgets([{'@@widgetClass': '_InfoWidget', id: 'b', html: '<b>{name}</b>'}], 'm')[0].props;
        var o = {name: 'a<b', n: {m: 0}};
        return [t.getTooltip({object: o}), h.getTooltip({object: {properties: o}}), t.getTooltip({object: null}), 'text' in t,
                t.getTooltip({object: {}})];
    """) == [{"text": "a<b 0"}, {"html": "<b>a&lt;b</b>"}, None, False, None]


@requires_node
def test_reset_view_goes_back_to_the_constructor_view_state():
    assert _js("""
        var d = buildWidgets([{'@@widgetClass': 'ResetViewWidget', id: 'a'}], 'm')[0];
        var z = buildWidgets([{'@@widgetClass': 'ResetViewWidget', id: 'b', initialViewState: {zoom: 9}}], 'm')[0];
        return [d.props.initialViewState, z.props.initialViewState];
    """) == [
        {"longitude": 21, "latitude": 55, "zoom": 6, "pitch": 0, "bearing": 0},
        {"longitude": 21, "latitude": 55, "zoom": 9, "pitch": 0, "bearing": 0},
    ]


def test_direct_select_warns_and_falls_back():
    from shiny_deckgl import MapWidget
    s = _FakeSession()
    with pytest.warns(UserWarning, match="direct_select"):
        asyncio.run(MapWidget("m").enable_draw(s, default_mode="direct_select"))
    assert s.messages[-1][1]["defaultMode"] == "simple_select"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        asyncio.run(MapWidget("m").enable_draw(s, default_mode="draw_polygon"))
    assert s.messages[-1][1]["defaultMode"] == "draw_polygon"
