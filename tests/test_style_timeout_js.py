"""A basemap request that hangs: applyStyle()'s 30-second timer reports it."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _js_harness import extract_function, extract_var, requires_node, run_js  # noqa: E402

_NAMES = ("isStyleReady", "styleIsLoaded", "whenStyleReady", "styleIsForDark", "reportStyleError",
          "settleStyleChange", "applyStyle", "applyDarkMode",
          "onMapError", "isStyleRequestError", "noteShownStyle", "keepShownStyle")
_FAKES = r"""
console.warn = console.error = function () {};
var document = { baseURI: 'https://app.test/' };
var timers = [], reports = [], ran = [], micro = [], hangs = false;
function queueMicrotask(fn) { micro.push(fn); }
function setTimeout(fn, ms) { timers.push([fn, ms]); return timers.length; }
function clearTimeout(id) { if (id) timers[id - 1] = null; }
var Shiny = { setInputValue: function (n, v) { reports.push([n, v]); } };
function resetNativeLayers() {}
function syncThemeButtons() {}
function applyWidgetTheme() {}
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
var mapInstances = { m: inst };
var A = 'https://ok.test/a.json', B = 'https://x.test/b.json';
// What deck_set_style does around applyStyle(), for a diff on a map that shows A.
function diffToB() {
  inst.currentStyle = inst.lightStyle = inst.shownStyle = A;
  map.setStyle = function (s, o) { map.opts = o; };
  inst.lightStyle = B;
  applyStyle(inst, B, true, 'lightStyle');
}
function notFound() { var e = new Error('Not Found (404): ' + B); e.url = B; return { error: e }; }
function state() { return { current: inst.currentStyle, light: inst.lightStyle, shown: inst.shownStyle, reports: reports }; }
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


# The basemap in force after a diff that failed is the one still on the map.

A, B = "https://ok.test/a.json", "https://x.test/b.json"


@requires_node
def test_a_diff_whose_request_fails_leaves_the_basemap_on_the_map_in_force():
    got = _js("diffToB(); onMapError('m', map, notFound()); return state();")
    assert got["current"] == got["light"] == got["shown"] == A
    assert [r[1]["style"] for r in got["reports"]] == [B] and got["reports"][0][1]["kept"] == A


@requires_node
def test_a_diff_that_is_invalid_leaves_the_basemap_on_the_map_in_force():
    got = _js("""
        diffToB();
        map.opts.transformStyle({}, {});
        onMapError('m', map, { style: map.style, error: new Error('layers: array expected') });
        micro.splice(0).forEach(function (f) { f(); });
        return state();""")
    assert got["current"] == got["light"] == got["shown"] == A and got["reports"][0][1]["kept"] == A


@requires_node
def test_a_diff_that_is_applied_is_the_basemap_on_the_map_also_when_nothing_changed():
    got = _js("""
        diffToB();
        map.opts.transformStyle({}, {});
        micro.splice(0).forEach(function (f) { f(); });
        return state();""")
    assert got["current"] == got["light"] == got["shown"] == B and got["reports"] == []


@requires_node
def test_a_diff_on_its_way_is_not_yet_the_basemap_on_the_map():
    got = _js("diffToB(); noteShownStyle(inst, map); var early = inst.shownStyle;"
              " map.opts.transformStyle({}, {}); noteShownStyle(inst, map); return [early, inst.shownStyle];")
    assert got == [A, B]


@requires_node
def test_a_hanging_diff_may_still_arrive_and_stays_the_style_asked_for():
    got = _js("diffToB(); expire(); return state();")
    assert got["current"] == got["light"] == B and got["shown"] == A
    assert got["reports"][0][1]["kept"] is None


@requires_node
def test_a_full_load_that_fails_leaves_no_basemap():
    got = _js("""
        inst.currentStyle = inst.lightStyle = inst.shownStyle = A;
        inst.lightStyle = B;
        applyStyle(inst, B, false, 'lightStyle');
        onMapError('m', map, { style: map.style, error: new Error('Not Found') });
        return state();""")
    assert got["current"] == got["light"] == B and got["reports"][0][1]["kept"] is None


@requires_node
def test_a_diff_maplibre_gave_up_and_loaded_whole_leaves_no_basemap_when_it_fails():
    got = _js("""
        diffToB();
        map.opts.transformStyle({}, {});
        map.style = { _loaded: false };                     // the rebuild, still inside setState()
        micro.splice(0).forEach(function (f) { f(); });
        var shown = inst.shownStyle;
        map.opts.transformStyle({}, {});
        onMapError('m', map, { style: map.style, error: new Error('layers: array expected') });
        return [shown, state()];""")
    assert got[0] == A                                      # not on the map before it has loaded
    assert got[1]["current"] == B and got[1]["reports"][0][1]["kept"] is None


@requires_node
def test_a_basemap_given_as_a_dict_stays_in_force_without_a_name():
    got = _js("""
        diffToB();
        var dict = inst.currentStyle = inst.shownStyle = { version: 8 };
        inst.currentStyle = B;
        onMapError('m', map, notFound());
        return { same: inst.currentStyle === dict, kept: reports[0][1].kept };""")
    assert got == {"same": True, "kept": None}


@requires_node
def test_a_diff_that_fails_for_good_after_it_was_reported_as_hanging_is_reported_once_more():
    """Else the failed style stayed in force on both sides, with the old basemap on the map."""
    got = _js("""
        diffToB(); expire();
        onMapError('m', map, notFound()); onMapError('m', map, notFound());
        return state();""")
    assert got["current"] == got["light"] == A
    assert [r[1]["kept"] for r in got["reports"]] == [None, A]


@requires_node
def test_a_full_load_that_hangs_and_then_fails_is_reported_once():
    got = _js("""
        inst.currentStyle = inst.shownStyle = A;
        applyStyle(inst, B, false, 'lightStyle');
        expire();
        onMapError('m', map, { style: map.style, error: new Error('Not Found') });
        return reports.length;""")
    assert got == 1


@requires_node
def test_the_report_names_the_mode_the_style_was_chosen_for():
    got = _js("""
        diffToB(); onMapError('m', map, notFound());
        inst._styleErrorReported = false;
        inst.currentStyle = inst.darkStyle = inst.shownStyle = A;
        inst.darkStyle = B; applyStyle(inst, B, true, 'darkStyle');
        onMapError('m', map, notFound());
        return reports.map(function (r) { return r[1].dark; });""")
    assert got == [False, True]


@requires_node
def test_the_mode_is_also_named_for_a_style_that_hangs_or_comes_with_the_theme():
    got = _js("""
        var C = 'https://x.test/c.json';
        inst.currentStyle = inst.lightStyle = inst.shownStyle = A; inst.darkStyle = B;
        applyDarkMode(inst, 'm', true);                             // the theme switch loads B whole
        onMapError('m', map, { style: map.style, error: new Error('Not Found') });
        map.style = { _loaded: true }; hangs = true;
        applyStyle(inst, C, true, 'darkStyle'); expire();           // set_style() in dark mode
        inst._styleChange = undefined; inst._styleErrorReported = false;
        reportStyleError(inst, 'm', 'the first basemap of a dark page');
        inst.dark = false; inst._styleErrorReported = false;
        reportStyleError(inst, 'm', 'the first basemap of a light page');
        return reports.filter(function (r) { return r[0] === 'm_style_error'; })
                      .map(function (r) { return r[1].dark; });""")
    assert got == [True, True, True, False]


@requires_node
def test_a_basemap_without_a_url_also_stays_after_a_diff_that_hung_and_failed():
    """As when the diff fails at once: the report cannot name it, the client keeps it."""
    got = _js("""
        var D = { version: 8, sources: {}, layers: [] };
        inst.currentStyle = inst.lightStyle = inst.shownStyle = D;
        map.setStyle = function (s, o) { map.opts = o; };
        inst.lightStyle = B; applyStyle(inst, B, true, 'lightStyle');
        expire(); onMapError('m', map, notFound());
        return [inst.currentStyle === D, inst.lightStyle === D,
                reports.map(function (r) { return r[1].kept; })];""")
    assert got == [True, True, [None, None]]
