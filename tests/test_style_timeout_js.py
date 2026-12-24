"""A basemap request that hangs: applyStyle()'s 30-second timer reports it."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _js_harness import extract_function, extract_var, requires_node, run_js  # noqa: E402

_NAMES = ("isStyleReady", "styleIsLoaded", "whenStyleReady", "reportStyleError", "settleStyleChange", "applyStyle")
_FAKES = r"""
console.warn = function () {};
var timers = [], reports = [], ran = [], micro = [], hangs = false;
function queueMicrotask(fn) { micro.push(fn); }
function setTimeout(fn, ms) { timers.push([fn, ms]); return timers.length; }
function clearTimeout(id) { if (id) timers[id - 1] = null; }
var Shiny = { setInputValue: function (n, v) { reports.push([n, v]); } };
function resetNativeLayers() {}
var handlers = {};
var map = {
  style: { _loaded: true },
  on: function (e, f) { (handlers[e] = handlers[e] || []).push(f); },
  once: function (e, f) { this.on(e, f); },
  off: function (e, f) { handlers[e] = (handlers[e] || []).filter(function (g) { return g !== f; }); },
  setStyle: function (s, o) {
    if (!o.diff) this.style = { _loaded: false };
    else if (!hangs) { o.transformStyle({}, {}); micro.splice(0).forEach(function (f) { f(); }); }
  },
  getContainer: function () { return { id: 'm' }; },
};
function fire(e) { (handlers[e] || []).slice().forEach(function (f) { f({}); }); }
var inst = { map: map };
function expire() { var t = timers.pop(); if (t) t[0](); return t && t[1]; }
"""


def _js(body: str):
    prelude = "\n".join([_FAKES, extract_var("STYLE_DRAIN_EVENTS"), *[extract_function(n) for n in _NAMES]])
    return run_js(prelude, "(function () {" + body + "})()")


@requires_node
def test_a_hanging_basemap_is_reported_and_its_calls_run_when_it_arrives_late():
    got = _js("""
        applyStyle(inst, 'https://slow.test/s.json?access_token=secret', false);
        whenStyleReady(map, function () { ran.push('layer'); });
        var ms = expire(), before = ran.length;
        map.style._loaded = true; fire('style.load');
        return { ms: ms, reports: reports, before: before, ran: ran };""")
    assert got["ms"] == 30000 and got["before"] == 0 and got["ran"] == ["layer"]
    assert [r[0] for r in got["reports"]] == ["m_style_error"]
    assert "30 seconds" in got["reports"][0][1]["message"]


@requires_node
def test_a_basemap_that_loads_in_time_is_not_reported():
    got = _js("""
        applyStyle(inst, 'https://ok.test/s.json', false);
        whenStyleReady(map, function () { ran.push('layer'); });
        map.style._loaded = true; fire('style.load');
        return { left: timers.filter(Boolean).length, reports: reports, ran: ran };""")
    assert got == {"left": 0, "reports": [], "ran": ["layer"]}


@requires_node
def test_the_message_does_not_repeat_the_query_of_a_url():
    got = _js("reportStyleError(inst, 'm', 'Not Found (404): https://x.test/s?key=secret&a=1 again'); return reports[0][1].message;")
    assert got == "Not Found (404): https://x.test/s again"
    got = _js("reportStyleError(inst, 'm', 'Why? /a/s.json?key=secret //x.test/s?k=1 s.json?k=2'); return reports[0][1].message;")
    assert got == "Why? /a/s.json //x.test/s s.json"


@requires_node
def test_calls_that_waited_for_a_diff_run_after_its_validation():
    """Else an error of theirs counts as an error of the new basemap."""
    got = _js("""
        var opts; map.setStyle = function (s, o) { opts = o; };
        applyStyle(inst, 'https://ok.test/s.json', true);
        var seen = [];
        whenStyleReady(map, function () { seen.push(inst._styleChange.validating); });
        opts.transformStyle({}, {}); fire('style.load');
        return seen;""")
    assert got == [False]


@requires_node
def test_a_diff_that_ends_quietly_is_not_a_failure():
    """An unchanged style brings no event at all, and the map is fine."""
    got = _js("""
        applyStyle(inst, 'https://ok.test/s.json', true);
        var changing = map._deckStyleChanging;
        expire();
        return { reports: reports, changing: changing };""")
    assert got == {"reports": [], "changing": False}


@requires_node
def test_a_diff_that_hangs_is_reported_and_waiting_calls_run_on_the_old_basemap():
    got = _js("""
        hangs = true;
        applyStyle(inst, 'https://slow.test/s.json', true);
        whenStyleReady(map, function () { ran.push('layer'); });
        var before = ran.length;
        expire();
        return { before: before, ran: ran, reports: reports.length };""")
    assert got == {"before": 0, "ran": ["layer"], "reports": 1}


@requires_node
def test_a_diff_maplibre_rebuilds_from_scratch_is_validated_once():
    """It cannot apply the diff, loads the style whole and asks transformStyle again."""
    got = _js("""
        var opts; map.setStyle = function (s, o) { opts = o; };
        applyStyle(inst, 'https://ok.test/s.json', true);
        opts.transformStyle({}, {}); micro.splice(0).forEach(function (f) { f(); });
        map.style = { _loaded: false };
        var seen = [];
        whenStyleReady(map, function () { seen.push(inst._styleChange.validating); });
        opts.transformStyle({}, {});
        map.style._loaded = true; fire('style.load');
        return seen;""")
    assert got == [False]
