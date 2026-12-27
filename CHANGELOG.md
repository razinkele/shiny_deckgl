# Changelog

All notable changes to **shiny\_deckgl** are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and version numbers use [Semantic Versioning](https://semver.org/).

---
## [1.21.1] — 2026-12-27

### Fixed

- **A map built with an id already resolved ended its session.** Built in a module
  server with `MapWidget(module.resolve_id("map"))` or `MapWidget(session.ns("map"))`,
  the map read its browser's dark-mode and style-error reports (new in 1.21.0) under
  a plain-string name, `<module>-map_style_error`. The module's `input` put the module
  prefix in front of it a second time, and Shiny refused the name with a `ValueError`
  ("... is not a valid id") that ended the session at the first `set_dark_mode()`,
  `set_style()`, `current_style(session)` or `to_html(session=...)`. The same name
  broke, since earlier releases, an `update()` sent by HTTP (above
  `http_transport_threshold`), the bookmark excludes of `enable_bookmarking()` and the
  reply handler of `rpc()`, and an app could not use `input[widget.click_input_id]`
  for such a map. The input-id properties (`click_input_id`, `style_error_input_id`
  and the others), `rpc_reply_handler_name`, the HTTP route and the bookmark excludes
  now give such a map its full names as a `shiny.module.ResolvedId`, which every
  session takes as it is. A map built with a bare id keeps its bare names. An id
  Shiny refuses as bare (one with a hyphen) is the page id unchanged, so it gets full
  names too.
- **A bookmark of such a map is saved and found again in a module.** `enable_bookmarking()`
  saved its values under the plain id, which a module's bookmark refuses for an id with a
  hyphen, and looked them up on restore under the full name, while a module's restore state
  names them without the module's prefix: the style, layers and camera of a map built with
  `module.resolve_id()` were not restored. The key is saved as a full name now and looked up
  as the module names it.

## [1.21.0] — 2026-12-24

### Added

- `style_error_input_id` reports `kept`: the URL of the basemap a failed `set_style(diff=True)` left
  on the map, `None` after a failed full load or a style that hangs. It also reports `dark`: whether
  the style was for dark mode. A `set_style(diff=True)` that hangs and then fails for good is
  reported once more, with `kept`.

### Changed

- **Shiny 1.10.0 or later is required** (was 1.7.0), in `pyproject.toml` and the conda recipe.
  CI runs Shiny 1.10.0 and the latest release; Shiny 1.7 to 1.9 are no longer tested. An
  environment that installs this release gets Shiny upgraded with it, or refuses the install if
  Shiny is pinned lower.

### Removed

- Code that only Shiny older than 1.10 needed: `rpc()` no longer refuses to be awaited inside a
  reactive effect (that was the rule before Shiny 1.9), `enable_bookmarking()` no longer checks
  for Shiny 1.6.4, and the demo no longer tests whether `ui.sidebar()` takes `role` or the session
  has `allow_reconnect()`. The `TimeoutError` of `rpc()` no longer advises an `extended_task`.

### Fixed

- **After a failed `set_style(diff=True)` the old basemap is the one in force again.** It was still
  on the map, but the failed style came back with the next switch between light and dark and with a
  map rebuilt after a lost WebGL context, each time blanking the map, and `current_style()`, exports
  and bookmarks named it. The fallback shown for `style_error_input_id` therefore replaced a basemap
  that was fine; the example now acts only when `kept` is `None`, and calls `current_style()` for
  every report, which is when the server takes a report over. After a failed full load nothing
  changes: the map shows no basemap, and the style asked for stays the one in force.

### Documentation

- `reconnected_input_id`: the docstring covers the rebuild after a lost WebGL context, its `reason`,
  and that native MapLibre sources and layers have to be added again.

---
## [1.20.0] — 2026-12-24

### Added

- `style_error_input_id`: a basemap that cannot be loaded is reported as `{style, message}`, at once
  when the request fails or the style is invalid, and after 30 seconds when it hangs. `style` is the
  URL as the app gave it; query strings are left out of `message`.

### Changed

- **The library logs MapLibre's errors to the console.** MapLibre does that itself only while nobody
  listens for them, and the library now listens.

### Fixed

- **Native layers and controls sent while a basemap fails are kept** and applied when the next one
  loads. They were thrown away after 30 seconds. After a failed `set_style(diff=True)` they are
  applied at once, since the old basemap is still there.
- `set_style(diff=True)` with an unchanged basemap no longer holds later layer and control calls for
  30 seconds.
- **`map_view(id="maplibre")` no longer misplaces layers on a globe**; deck.gl's globe view takes
  its place until the map is flat again.

---
## [1.19.0] — 2026-12-24

### Changed

- **A view that would cover the map is left out.** deck.gl always draws the map's own view, so a view
  in `views=` without `x`, `y`, `width` or `height` drew every layer a second time over it, from
  another camera for `globe_view()`, `orbit_view()`, `orthographic_view()` and `first_person_view()`.
  Those now warn. A plain `map_view()` is dropped silently; semi-transparent layers under one get
  lighter. Views with a box still draw as insets. Use `set_projection(session, "globe")` for a globe.
- **`theme_widget()` switches the map.** The button only recoloured deck.gl's own widgets; it now
  does what `set_dark_mode()` does, so a map with a `dark_style` changes its basemap and loses its
  native layers (re-add them on `dark_mode_input_id`). It shows the map's mode instead of the
  browser's preference, and no longer replaces the map's widget theme.
- **`CoordinateSystem.IDENTITY` is `"cartesian"`, as in deck.gl.** It was `"default"`, which on a
  map means longitude and latitude. Use `CoordinateSystem.DEFAULT` for the old behaviour.

### Fixed

- **Exports keep the controls changed at run time.** `to_html()` and `to_json()` with `session=`
  follow `add_control()`, `remove_control()` and `set_controls()`.
- **Removed controls stay removed.** `remove_control()` right after `add_control()` while a basemap
  loads, or for the default navigation control while a zoom widget stands in for it.
- **An export of a dark session keeps its light basemap** for a later switch to light.
- **A layer legend's title is readable in dark mode.** It was dark grey on a dark bar.

---
## [1.18.0] — 2026-12-23

### Added

- `to_html()` and `to_json()` take `widgets=` and `views=`. Effects, widgets and views in a
  JSON spec are read from the spec itself; `from_json()` still returns `(widget, layers)`.

### Changed

- `dark_mode_input_id` is also set once at start-up when the page is dark already
  (unless `follow_dark_mode=False`).

### Fixed

- **A map rebuilt after a lost WebGL context keeps what the app changed.** The tooltip,
  controller, cooperative gestures, controls and the styles set with `set_style()` went back
  to the constructor's values.
- **A `partial_update()` right behind a large `update()` is no longer lost** when the map
  libraries load after the first messages. The patch ran while the large layer was still
  being fetched over HTTP, and the layer then overwrote it.
- **`current_style()`, exports and bookmarks follow automatic dark mode.** The server only
  knew about switches made with `set_dark_mode()`.
- **Bookmarks keep the light and the dark style apart.** Restoring one on a dark page
  replaced the map's dark style with its light one.
- On a page that starts dark, a map without `dark_style=` now gets dark widgets at once.
- `ease_to(duration=0)` jumps instead of animating for a second, and
  `add_cluster_layer()` accepts `0` for its numeric options.
- `to_html()` and `to_json()` use the widget themes set with `set_widget_theme()`, and
  `to_html()` shows the dark one when the session is dark.
- `add_control()` and `remove_control()` no longer bring back the default navigation control
  that a zoom or compass widget had replaced.

---
## [1.17.3] — 2026-12-23

### Changed

- **A zoom or compass widget replaces the default navigation control** instead of
  sitting under it. With `compass_widget()` alone that also removes the +/- buttons; add
  `zoom_widget()`, or pass `controls=` yourself: controls the app chose are left alone.
  The default control returns when the widgets are removed.
- `to_json()` writes `"controls": null` for a map with the default controls, so
  `from_json()` gives back a map that still has the default.
- `info_widget()`'s `placement` is the side of the feature the popup opens on, and its
  default is `"top"` (was `"top-left"`, a widget corner).

### Fixed

- **Map queries and bookmarks work inside Shiny modules.** `get_view_state()`, `get_features()`,
  `get_image()`, `image_loaded()` and `rpc()` raised `ValueError: ... is not a valid id`
  there, because the reply handler's name was namespaced twice. Bookmarking a map set up
  with `enable_bookmarking()` failed the same way.
- **`reset_view_widget()` resets the camera.** It did nothing unless given
  `initialViewState=`; it now goes back to the constructor's `view_state`.
- **`context_menu_widget()` opens.** Outside `interleaved=True` the right-click never
  reached it. `items=` now works, and the chosen `value` (by default the label) arrives
  through `widget_event_input_id` as `menuItemSelected`.
- **`info_widget()` shows something.** `text=` and the new `html=` are templates with
  `{name}` placeholders, filled from the hovered (or, with `mode="click"`, clicked)
  feature.
- **`enable_draw(default_mode="direct_select")`** failed in the browser and cost the app
  its draw events. It now warns and starts in `simple_select`.
- **`"@@d.a.b"` reads nested values.** Only a key named exactly `a.b` was found, so the
  layer stayed empty. Such a key still wins.
- **`clip_extension()` without `clipBounds` no longer hides the layer.** The client skips
  it with a console warning.
- Demo and docs: timeline, geocoder, context menu and info widgets used options deck.gl
  doesn't have; the API reference had wrong enum values and missed several helpers.

---
## [1.17.2] — 2026-12-23

### Fixed

- **Drawing works while the map is still loading.** After `enable_draw()` the draw buttons
  showed at once, but mapbox-gl-draw ignored clicks on the map until every tile had
  loaded, so the first corners of a polygon could go missing on a slow connection. It now
  starts listening as soon as the control is added, also with `default_mode=`.
- **Several layer legends on one map stay in step.** Unticking a layer in one
  `layer_legend_widget()` left it ticked in the others, and only the legend drawn last
  followed layer updates.

---
## [1.17.1] — 2026-12-22

### Fixed

- **Two `layer_legend_widget()`s without ids both appear.** 1.17.0 numbers widgets that
  have no id, but this helper always sent `id="deck-layer-legend"` itself, so deck.gl
  still dropped the second legend. It now leaves the id to the client; a single legend
  keeps `deck-layer-legend`.

---
## [1.17.0] — 2026-12-22

### Changed

- **CDN: deck.gl and its widgets 9.4.1 → 9.4.3, MapLibre GL JS 6.19.0 → 6.23.1,
  `@watergis/maplibre-gl-legend` 4.1.0 → 4.2.1.** `@luma.gl/effects` stays on 9.4.2,
  the luma.gl version deck.gl 9.4.3 embeds. Worth knowing:
  - deck.gl: `LineLayer`, `ArcLayer`, icons, text and `MVTLayer` tiles are fixed on the
    globe; a stale async data load can no longer replace newer data; `material: false`
    turns lighting off.
  - MapLibre: rounded fill corners (`fill-rounded-corner-distance`), data-driven
    `fill-extrusion-opacity`, `pitch`/`bearing` in filters, fog without terrain; removed
    maps and styles release their GPU memory. All reachable through the existing native
    layer methods.
  - Legend control: groups can be nested, and long labels wrap (panel at most 320px wide).
    It is now a `<ul>` tree instead of a `<table>`, so an app's own CSS or tests that
    target its table rows need `.maplibregl-legend-layer`.
  - deck.gl 9.4.3 was released today and MapLibre 6.23.1 yesterday, so watch for quick
    patch releases.
- **Default widget ids follow deck.gl 9.4.2.** A widget given no `id` reports its events
  under its class default, and three of those changed: `toggle_widget()` `"icon"` →
  `"toggle"`, `popup_widget()` `"info"` → `"popup"`, `scrollbar_widget()` `"widget"` →
  `"scrollbar"`. Apps that compare `widget_event["id"]` with an old default need the new
  one, or better, an explicit `id=`.
- Checked against Shiny 1.10.1 (conda-forge) and 1.11.0 (PyPI). The floor stays
  `shiny>=1.7.0`. Shiny 1.10 refuses WebSockets whose `Origin` doesn't match the host;
  see the README's prerequisites if your proxy rewrites `Host`.

### Fixed

- **Several widgets of one class without ids all appear.** deck.gl 9.4.2 mounts one widget
  per id and drops the others, so the second of two `icon_widget()`s or `toggle_widget()`s
  would have vanished with this upgrade. The client now numbers them (`icon`, `icon-2`,
  ...), which also tells their `widget_event`s apart. Ids set by the app are left alone.

---
## [1.16.1] — 2026-11-20

### Fixed

- **Drawing: the draw buttons could not be clicked, and had no background.**
  mapbox-gl-draw names its control for Mapbox GL (`mapboxgl-ctrl`,
  `mapboxgl-ctrl-group`), while MapLibre styles, and lets the pointer reach,
  only its own classes: the control corner is `pointer-events: none` and
  `.maplibregl-ctrl` opts back in. So the polygon, line, point and bin buttons
  were bare icons over the map and every click on them fell through to it.
  `enable_draw()` now gives mapbox-gl-draw MapLibre's class names before it
  creates the control. An app that worked around this in its own stylesheet
  (rules for `.mapboxgl-ctrl`) can drop them; they no longer match anything.

---
## [1.16.0] — 2026-11-18

### Added

- **deck.gl widget themes.** `MapWidget(widget_theme=..., dark_widget_theme=...)` and
  `set_widget_theme(session, theme, dark_theme=None)` apply deck.gl's built-in themes
  (`"light"`, `"dark"`, `"light-glass"`, `"dark-glass"`) or a dict of CSS variables to
  the map's widgets, the way deck.gl's `ThemeWidget` does. The dark theme follows the
  map's dark mode; without one, dark mode keeps the package's own dark widget colours.
  Included in `to_json()` / `from_json()`.
- **Demo: the 12 tab sidebars are ARIA landmarks on Shiny ≥ 1.9** (`role="complementary"`,
  rendered as `<aside>`, named "<tab> settings"), so screen readers can jump between a
  tab's settings and its map. Feature-detected: on older Shiny, which has no `role`,
  the sidebars build as before.
- **CI: an opt-in "deck.gl next" workflow** (`.github/workflows/deckgl-next.yml`, manual
  or weekly) runs the deck.gl-facing browser tests against the next major (npm dist-tag
  `beta`, currently 10.0.0-alpha.1) by pointing the CDN pin at it in its own checkout.
  Informational only: it never runs on pushes or PRs. Widget resolution, path styles
  and post-processing already pass on 10.0.0-alpha.1 locally.

### Changed

- **Standalone exports use MapLibre 6, and the pin moves to 6.19.0.** Exports stayed on
  MapLibre 5.24.1 because, before 6.17, MapLibre 6's tile worker died on a `file://`
  page and an export opened from disk never loaded its basemap. 6.17 fixed that
  (maplibre-gl-js#8912), so served pages and exports now share one pin and one config
  block (`MAPLIBRE_EXPORT_VERSION` and the classic-script export head are gone). Exports
  were checked loading their basemap from disk in Chromium and Firefox, and the
  existing `file://` browser test now runs against MapLibre 6. 6.19.0 was released
  today, so watch for a quick patch release.
- **`legend_control()` uses `@watergis/maplibre-gl-legend` 4.1.0** (was 2.0.7). 3.0
  dropped the UMD build and MapLibre 5, so 2.0.7 was frozen while exports ran on
  MapLibre 5. 4.x is ESM-only and about 3x the size, so it is no longer a `<script>`
  in every page: the client imports it (and its stylesheet) the first time a map asks
  for a legend control, in served pages and exports alike; the other controls don't
  wait for it, and a failed load leaves them in place. The control API is unchanged;
  4.x adds options such as `groups`, `groupBySourceLayer` and `showStyleEditor`, which
  pass through `legend_control(**kwargs)`.

- **Python 3.11 or newer is required** *(breaking)*; 3.10 is dropped. py-shiny's next
  release drops 3.10, and CI never tested it (it runs 3.11–3.13). `requires-python`,
  the conda recipe and the ruff/mypy targets move to 3.11; `rpc()` now catches the
  builtin `TimeoutError` (which `asyncio.TimeoutError` aliases on 3.11+).

- **Module namespacing uses Shiny's public `shiny.module.resolve_id`.** It came from
  the private `shiny._namespaces` with a silent fallback to the bare ID, so if that
  private module ever moved, every map inside a Shiny module would have lost its
  namespace without an error. The public name is the same function and exists in every
  supported Shiny; a missing one now fails at import.

---
## [1.15.3] — 2026-11-17

### Fixed

- **Leaving dark mode undid `set_style()`.** The client swapped back to the style the
  map was constructed with, even on maps without a `dark_style` (their light style was
  never updated). `set_style()` now replaces the style the map returns to: the dark one
  while the map is dark and has a `dark_style`, else the light one. `set_dark_mode()`
  likewise restores the session's chosen style instead of the constructed one.
- **Demo: the MapLibre tab's basemap dropdown follows dark mode.** It showed the old
  basemap in dark mode and after returning to light; it now tracks the style each swap
  reports, without the sync itself re-applying the style.

### Documentation

- README: feature sections for 1.14.0–1.15.2, the `uvicorn>=0.50` requirement, and
  `tools/demo_sweep.py` in the structure table and testing notes.
- API reference: `PostProcessShader` documented (loadable vs unavailable members), the
  `LightType` values corrected (they are `"ambient"`, `"point"`, ..., not
  `"AmbientLight"`), effects/views/widgets persistence (`None` keeps, `[]` clears), a
  dark-mode example that re-adds native layers, and the on-demand `@luma.gl/effects`
  note in `head_includes()`.

---
## [1.15.2] — 2026-11-17

Bugs found by an exploratory browser sweep of the demo (every tab and control).

### Fixed

- **Drawing: lines and polygon outlines never rendered.** mapbox-gl-draw 1.5.1's
  default theme put bare arrays in a `line-dasharray` `case` expression, which
  MapLibre 6 rejects, so `enable_draw()` logged two style errors and the
  `gl-draw-lines` layers were never added. CDN pin bumped to **1.5.2**, which wraps
  them in `["literal", ...]`.
- **`splitter_widget()` broke the whole map update on deck.gl 9.4.** 9.4 replaced the
  SplitterWidget props with a `viewLayout`; the constructor threw on the 9.3 props, and
  since widgets are built inside `deck_update`, the map lost its layers too. The helper
  now builds a `viewLayout` (`views=`, `orientation=`, `initial_split=`, `min_split=`,
  `max_split=`, `editable=`); `viewId1`/`viewId2`/`initialSplit` are translated with a
  `DeprecationWarning`. On a `MapWidget` the overlay manages deck.gl's views, so the
  widget draws its divider without splitting the map (documented).
- **One bad widget no longer fails a map's update.** A widget whose constructor throws is
  skipped with a console error; layers and the other widgets still apply.
- **An overtaken update no longer loses its effects, views or widgets.** When a newer
  update arrived while an older one was still waiting (icon atlases, or now a first-use
  effect module), the older render was dropped as stale, and with it any deck-level
  props the newer update had left out (`None` keeps them). They are now remembered on
  arrival and applied by whichever render runs.
- **`post_process_effect()` did nothing.** deck.gl's bundle has no `@luma.gl/effects`
  modules, so every post-process effect was skipped ("shader module not available"),
  including the demo's Brightness/Contrast switch. The client now `import()`s the
  module's file from `@luma.gl/effects` 9.4.2 on first use (served pages and
  standalone exports). Fifteen modules are supported; `tiltShift`, `triangleBlur`,
  `zoomBlur` and `edgeWork` need `@luma.gl/shadertools`, whose CDN build cannot load
  beside deck.gl's, and are documented as unavailable. `PostProcessShader` gains the
  missing members, and `HEX_PIXELATE` now holds luma.gl's name `"hexagonalPixelate"`
  (it said `"hexPixelate"`, which no module has).
- **Demo: the MapLibre tab's native layers vanished in dark mode.** The navbar's
  dark-mode switch swaps the basemap on the client, which removes native sources and
  layers; the demo re-added them after its basemap dropdown but not after a dark-mode
  swap, so the MPA polygons and port circles stayed gone in light mode too.

### Added

- `tools/demo_sweep.py` (with `tools/demo_serve.py`): the exploratory sweep that found
  these bugs. It drives every tab and control of the demo in Chromium and records
  console and page errors, failed requests, server tracebacks (including the websocket
  send failures Shiny swallows), disconnects and output errors per action, and checks
  each tab's maps for blankness when the tab is activated.

---
## [1.15.1] — 2026-11-17

### Fixed

- **`path_style_extension()` caught up with deck.gl 9.4.** `getOffset` had no effect:
  deck.gl only honours it when the extension is built with `offset: true`, which the
  helper never sent. New keyword arguments `offset=` and `dash_mode=` (`"segment"` /
  `"path"`). `high_precision=True` sent `highPrecisionDash`, which deck.gl 9.4
  deprecated; it now maps to `dash_mode="path"` with a `DeprecationWarning`. The
  docstring's `dashMode` / `dashUnits` values were wrong and are corrected. A browser
  test checks the offset and both dash modes in the pinned deck.gl.

### Documentation

- User manual: map calls that depend on each other (a source and the layer that uses
  it) belong in one effect, since Shiny 1.9 runs effects concurrently.

---
## [1.15.0] — 2026-11-17

Upstream status review (`docs/2026-11-17-upstream-review.md`), P1 items. Security
fix for standalone exports; runtime floors raised to `shiny>=1.7.0` and
`uvicorn>=0.50`. Unit and browser suites pass on Shiny 1.7.0 and 1.9.0.

### Security

- **Standalone `to_html()` exports now load MapLibre 5.24.1** (was 5.24.0), which
  fixes the critical `DOM.sanitize()` XSS bypass GHSA-jrc7-96c5-q579 /
  CVE-2026-85061 (affects `< 5.24.1`).

### Changed

- **Runtime floor raised to `shiny>=1.7.0`** (was `>=1.6.3`). The demo's export
  button uses `render.download_button`, added in Shiny 1.7.0, so `shiny_deckgl-demo`
  crashed on 1.6.x. The new floor also excludes 1.6.3, which still has the
  bookmark-restore path traversal fixed in 1.6.4. CI now runs the unit suite on
  Shiny 1.7.0, and a test keeps pyproject, the conda recipe, README and CI in agreement.
- **New requirement `uvicorn>=0.50`.** Shiny 1.9 can send on one websocket from
  several tasks at once. Before 0.50, uvicorn's default websocket backend
  (`websockets.legacy`) raises an `AssertionError` in `drain()` on concurrent sends;
  Shiny swallows it and closes the socket with code 1008, so the demo disconnected
  right after loading, with no server traceback. Shiny itself still declares only
  `uvicorn>=0.23`, so existing environments kept the broken version.
- **CDN: deck.gl 9.4.0 → 9.4.1, MapLibre GL JS (served) 6.11.2 → 6.18.0.** Note
  that deck.gl 9.4.1 draws `cartesian` z taller below zoom 12 in `MapView`
  (visgl/deck.gl#10790), so `terrain_layer()` / extruded `mvt_layer()` heights
  look larger at low zoom.

### Fixed

- **Shiny version detection read stale package metadata.** A pip-then-conda Shiny
  upgrade can leave an orphaned `shiny-1.6.0.dist-info` beside the real 1.9.0 one;
  `importlib.metadata` then reported 1.6.0 and `enable_bookmarking()` refused to run
  ("requires shiny >= 1.6.4"). The version now comes from the imported
  `shiny.__version__`, with metadata only as a fallback.

### Documentation

- Fixed the stale deck.gl / MapLibre versions in the conda recipe description and
  `.github/copilot-instructions.md`, and the broken "no UMD" wording in the README.

---
## [1.14.0] — 2026-11-03

Shiny for Python 1.9 (`docs/2026-11-02-shiny-1.9-improvements.md`). Runtime floor
stays `shiny>=1.6.3`. On 1.9.0 the unit suite and the browser tests for RPC, viewport
debounce, HTTP transport and bookmarking pass.

### Changed

- **`MapWidget.rpc()` (and `get_view_state()`, `get_features()`, `get_image()`,
  `image_loaded()`) can be awaited inside a plain reactive effect on Shiny ≥ 1.9.**
  1.9 dispatches `makeRequest` replies in their own task while effects run, so the
  deadlock the guard prevented no longer exists there. Detected per session through
  `session.run_once_when_idle` (new in 1.9); on older Shiny the call is still refused
  with a `RuntimeError` pointing to `reactive.extended_task`.

### Fixed

- A cancelled `rpc()` call left its future in the per-session pending table. Shiny
  1.9 cancels in-progress effects when their session or module scope is destroyed,
  so this could now happen in practice; the entry is removed in a `finally` that
  also covers a cancellation (or failure) during the request's websocket send.

### Documentation

- User manual: handing data from a background task or timer to the map with
  `session.run_once_when_idle()`, and the ordering of updates from different effects
  now that 1.9 runs effects concurrently.
- The "global reactive lock" rationale for `on_viewport_change`'s reschedule-not-sleep
  debounce now covers 1.9, where the lock is gone but the design is still needed.

## [1.13.1] — 2026-09-28

### Fixed

- **A map whose WebGL context the browser dropped went blank** (the demo's
  3-D tab after visiting enough other tabs). Chrome keeps at most 16 live
  WebGL contexts and silently drops the oldest; each map holds two (MapLibre
  and deck.gl). The runtime now listens for `webglcontextlost` on both
  canvases and rebuilds the map from what it recorded -- layers, widgets,
  effects, style, dark mode, camera -- at once when visible, otherwise when
  its tab is next shown. The app hears about it through
  `reconnected_input_id` (`reason: "webgl-context-lost"`), so a handler that
  re-adds native MapLibre layers after a reconnect covers this too.

## [1.13.0] — 2026-09-28

The Shiny 1.8 roadmap (`docs/2026-09-28-shiny-1.8-improvements.md`; plan in
`docs/superpowers/plans/2026-09-28-shiny-1.8-roadmap.md`): capabilities of
Shiny for Python 1.3–1.8 the package did not use yet. Runtime floor stays
`shiny>=1.6.3`; bookmarking needs 1.6.4, test-mode snapshots 1.7.

### Added

- **`MapWidget.rpc()`** — ask the browser and await its reply
  (`session.set_message_handler` + `Shiny.shinyapp.makeRequest`), with typed
  wrappers `get_view_state()`, `get_features()`, `get_image()` (PNG/JPEG/WebP
  bytes) and `image_loaded()`. Awaited from a `reactive.extended_task`; inside
  a plain effect it raises at once instead of deadlocking (the session loop
  waits for the flush).
- **Dark mode** — `MapWidget(dark_style=, follow_dark_mode=True)` follows
  Bootstrap's `data-bs-theme` (`ui.input_dark_mode()`): the basemap swaps,
  deck.gl widgets and the layer legend turn dark; `set_dark_mode()` switches
  from the server; `dark_mode_input_id` reports swaps. Demo: navbar switch,
  MapLibre and Events maps follow it.
- **`MapWidget.enable_bookmarking(session)`** — camera, style and layer
  visibility survive `App(bookmark_store=...)` bookmarks; transient inputs are
  excluded from the URL.
- **`update(transport="auto")`** — payloads of 2 MB or more
  (`http_transport_threshold`) go over HTTP via `session.dynamic_route()` and
  `fetch`, keeping them out of websocket frames; layer messages that arrive
  during the fetch apply after it, in order. `"ws"`/`"http"` force a transport.
- **`shiny_deckgl.testing.MapWidgetController`** — a Playwright controller
  on Shiny's `UiBase` (`wait_ready`, `expect_layers`, `expect_layer_visible`,
  `expect_widget`, `click_legend`, `view_state`, ...). Imports without a browser.
- **Test-mode snapshots** (`SHINY_TESTMODE=1`): the map's inputs are scrubbed
  (rounded camera, picked-object keys, no request ids / data URLs) and the
  layer ids/visibility and style are exported as `<id>_layers` / `<id>_style`.

### Fixed

- Per-session map state (layer snapshot, style, RPC and transport state) is
  freed when the session or module scope is destroyed (`session.on_destroy`).

## [1.12.3] — 2026-09-28

From the 2026-09-28 review (`docs/2026-09-28-app-review.md`): every blocker
and major; the minors are listed there with their suggested fixes.

### Fixed

- **`resend_last_update()` replays the session's state**, not the last
  `update()` call's delta: widgets/effects/views set earlier, later
  `partial_update()` patches, `set_layer_visibility()` toggles and
  `set_widgets()` all survive a reconnect, and the camera is not moved.
- **`CoordinateSystem.DEFAULT`** was the string `"-1"` (deck.gl 9 rejects it
  at draw time); it is now a true alias of `IDENTITY`.
- **`layer_legend_widget`** is exported from `shiny_deckgl.__all__`.
- **Runtime:** `set_style(diff=True)` no longer stalls every native-layer
  call for 30 s; MapLibre projections deck.gl 9.4 cannot handle (zoom
  expressions, `vertical-perspective`) are normalised to mercator/globe; the
  default navigation control is dropped when a Zoom or Compass widget would
  sit under it.
- **Demo:** spatial-query count (dict payload), blank readback cards before
  the first event, camera re-flying on every Layers-tab toggle, seal-overlay
  and HexSim sliders resending multi-MB payloads, SST colours changing on
  pan. The Widgets tab shows widget events; the gallery map resyncs after a
  reconnect; the MapLibre tab uses `map_options`.
- **Docs:** `docs/api_reference.md` no longer describes a
  `deck_legend_control()` that never shipped.

### Changed

- **CI runs the browser suite.** The 14 Playwright modules (94 tests) had
  never run in CI. A `browser` extra (`pip install -e ".[dev]"` now includes
  Playwright; run `playwright install chromium`), `browser` markers on every
  browser module, and a CI job that runs them one file at a time with
  `SHINY_DECKGL_REQUIRE_BROWSER=1`, so a browser that fails to launch is a
  failure rather than a skip. The unit suite runs before a PyPI publish.

## [1.12.2] — 2026-09-27

### Fixed

- **Layer legend checkboxes did nothing** (regression in 1.12.0). The
  `MapLibreOverlay` switch mounts deck.gl's widget container inside
  MapLibre's control corner, which MapLibre styles `pointer-events: none`;
  deck.gl's own widgets opt back in, the custom legend did not, so every
  click on a checkbox or the collapse header fell through to the map. The
  legend root now sets `pointer-events: auto`. A real-click browser test
  (`tests/test_e2e_legend_click.py`) guards it.

## [1.12.1] — 2026-09-27

Packaging only; no code changes.

### Added

- **PyPI publishing workflow** (`.github/workflows/pypi-publish.yml`): a
  published GitHub Release builds sdist and wheel, checks them, refuses a
  wheel without the browser runtime, and uploads through PyPI trusted
  publishing. Versions already on PyPI are skipped, as the conda workflow
  does for anaconda.org.

### Fixed

- **Classifiers:** `Framework :: Shiny` is not a trove classifier and made
  PyPI reject the 1.12.0 upload; removed.

## [1.12.0] — 2026-09-27

From `docs/2026-09-27-dependency-review.md`; plan in
`docs/superpowers/plans/2026-09-27-dependency-roadmap.md`.

### Added

- **`before_id=`** on every layer helper: interleaved ordering under a
  basemap layer (deck.gl's `beforeId`).
- **Widget helpers** `popup_widget()`, `icon_widget()`, `toggle_widget()`,
  `selector_widget()`, `scrollbar_widget()`; `zoom_widget(zoom_step=)`.
- **`MapWidget.widget_event_input_id`**: widget state changes (timeline,
  toggle, selector, icon, popup, stats, theme, geocoder, zoom, fullscreen,
  loading, reset view) arrive as `{"id", "widget", "event", "value"}`.
- **`MapWidget(map_options=)`**: extra MapLibre map options (`maxBounds`,
  `maxPitch`, `renderWorldCopies`, `antialias`, ...); exported as
  `mapOptions`.
- **`MapWidget.reconnected_input_id`** and **`resend_last_update()`** for
  `session.allow_reconnect()` (Shiny >= 1.8.0).
- **`pickable="3d"`** (depth picking) is passed through to deck.gl.
- **`tests/test_demo_headless.py`**: the demo's Colour Scales and Advanced
  tabs run under `shiny.testserver` (Shiny >= 1.8.0, `test`/`dev` extras).

### Changed

- **MapLibre GL JS 6.7.0 → 6.11.2** (served); exports stay on 5.24.0.
- **deck.gl integration is `MapLibreOverlay`**, the integration deck.gl
  recommends for MapLibre (was `MapboxOverlay`).
- **Demo** uses `ui.output_code()` (Shiny 1.8.0 deprecates
  `output_text_verbatim`); the Widget Gallery's View selector switch is gone
  (no such deck.gl class) and its FPS switch adds a `StatsWidget` (16 widgets).

### Deprecated

- **`fps_widget()`** returns a `StatsWidget` spec (deck.gl 9.3 merged the
  two) and **`view_selector_widget()`** returns an empty spec; both warn and
  go in 2.0.

### Not done

- **WebGPU opt-in**: the pinned umbrella bundle ships no WebGPU adapter, so
  it cannot be enabled without an extra `@luma.gl/webgpu` bundle. Deferred.

## [1.11.1] — 2026-09-27

Follow-ups from the review of the 1.11.0 pull requests.

### Fixed

- **`set_controller()` is recorded per session**, like the style and
  tooltip, so `to_html()` / `to_json()` export the interaction settings the
  session's map actually has rather than the constructor's.
- **Seal IBM demo:** a superseded simulation run (and any queued ones) is
  cancelled before a new one starts, so an older result no longer shows
  briefly before the newer one arrives.
- **`color_bins` / `color_quantiles`** treat an integer too large for a float
  (e.g. `10**400`) as missing instead of raising `OverflowError`.
- **Tests:** `tests/test_parsers.py` skipped every test when `pyproj` was
  absent; only the CRS tests skip now.

## [1.11.0] — 2026-09-26

From the 2026-09-26 codebase review (`docs/2026-09-26-codebase-review.md`).

### Security

- **Accessor expressions could run arbitrary code.** The `@@=` check missed the
  optional call `f?.(...)`, and a key assembled from strings
  (`d["con"+"structor"]`) slipped past the name filter; together they reached
  `new Function()`. A `(` after `.` is now a call, and a computed `[...]` key
  must be a number, a quoted string or a `d.a.b` path.
- **Sanitised HTML** strips SVG `<animate>`/`<animateMotion>`/`<animateTransform>`/`<set>`
  (which can rewrite an `href` to `javascript:` after the check) and `<math>`,
  and is re-sanitised until the output stops changing (mutation XSS).
- **Removed `shiny_deckgl._mixins`**, an unused copy of `MapWidget` code that
  still contained the `</script>` injection and unescaped attributes fixed
  earlier in `map_widget.py`.

### Added

- `layer_legend_widget(include_hidden=True)` lists layers the server hid.
- `MapWidget.legend_visibility_input_id`: legend checkbox toggles are reported
  to the server as `{"layer_id", "visible"}`.
- `parse_shyfem_grd(..., crs=)` / `parse_shyfem_mesh(..., crs=)` (EPSG code or
  pyproj string, e.g. `3346` for LKS94, `32634` for UTM 34N).
- `color_bins(..., missing_color=)` / `color_quantiles(..., missing_color=)`.
- `MapWidget.current_tooltip(session)` and `to_json(..., session=)`.

### Changed

- **`legend_control()` without `targets`** lists the app's own native layers
  (and follows them as they change) instead of every basemap layer; pass
  `targets={}` for the old behaviour. `reverse_order` now defaults to `True`
  (top-most layer first, the plugin's own default).
- **`update_tooltip()` and `set_cooperative_gestures()` are per session** and no
  longer change the shared widget attributes; read them back with
  `current_tooltip(session)`.
- **`to_json()` always writes `controls`**, plus controller, gestures, picking
  radius, device pixels, parameters, animate and interleaved when not default;
  `from_json()` restores them. `to_html()` emits the same `data-*` attributes
  as `ui()`, so an export keeps its controls and interaction settings.
- **GeoDataFrames in a projected CRS are reprojected to EPSG:4326**; a frame
  with no CRS whose coordinates cannot be lon/lat triggers a warning.
- A projected SHYFEM grid without `crs=` still assumes UTM 33N, now with a
  warning. `timeline_server(interval_ms<=0)` raises.
- `set_controls()` keeps controls whose spec is unchanged; `add_control()`
  waits for the style like `set_controls()`.

### Fixed

- **Layer legend widget:** unticked layers stay listed; toggles reach the
  server; the collapse state survives updates; a collapsed legend without a
  title can be opened; cleared props clear; aggregation layers show their real
  colour ramp; colour accessors are read through their own path; GeoJSON
  swatches follow the geometry.
- **MapLibre legend** shows a newly added layer without waiting for a pan.
- **Native layers added after the map loaded were queued forever**
  (`add_maplibre_layer()` straight after `add_source()`), and `set_style()`
  ignored `diff=False`, which removed re-added layers.
- **Maps inside `render.ui`** are disposed and re-created on re-render instead
  of staying blank.
- **JSON safety:** numpy scalars/arrays, pandas `Timestamp`/`NaT`/`NA`,
  `datetime64` and `Decimal` no longer crash the session.
- `update(effects=[])` / `views=[]` clear what an earlier update set.
- `on_viewport_change` really debounces and no longer blocks every session.
- `controller` dicts and `set_controller(True)` drive MapLibre's handlers.
- `terrain_extension()` works on deck.gl 9.4; `to_html()` loads h3-js.
- `color_bins`/`color_quantiles` accept NaN, None, Series and arrays.
- Updates made while icon atlases load are no longer painted over; messages
  for maps in hidden tabs are coalesced and capped.

### Performance

- **Each layer is resolved once and reused across renders**, so animation
  frames no longer rebuild accessors and binary data for every layer.
- **One animation loop per map**: trips and `@@animate` animations no longer
  fight, a paused animation keeps its time and head icons through re-renders,
  a layer update no longer restarts a playing animation, and animation frames
  no longer repaint the basemap (55 → 0 MapLibre renders/s on the seal demo).

### Demo

- Broken Widget Gallery scenarios, mismatched legends, lost Advanced-tab
  columns, clusters lost on basemap swap, the Tile3D toggle, camera re-flies,
  "range" colour mode and zero-length seal routes fixed; the seal IBM runs off
  the event loop with capped sliders; HTML export is a download.

## [1.10.1] — 2026-09-08

### Security

- **`data:` URIs are now restricted to raster images in sanitised HTML.**
  `isDangerousUri` only rejected `javascript:` and `vbscript:`, so a tooltip or
  popup template could emit `href="data:text/html;base64,..."`. Navigating to a
  `data:text/html` URI executes its markup, making it as usable as
  `javascript:`. Only `image/png`, `jpeg`, `gif`, `webp`, `bmp`, `avif` and
  `x-icon` remain allowed; `image/svg+xml` is deliberately excluded, because an
  SVG document runs its own `<script>` and event handlers when navigated to.
  This affects `href`, `src`, `action`, `formaction`, `srcdoc`, `data` and
  `xlink:href` in tooltip and popup HTML only — layer configuration such as
  `ICON_ATLAS` does not pass through the sanitiser and is unaffected.

### Fixed

- **The `python-package` CI workflow ran green for the first time since June.**
  `hypothesis`, `pytest-benchmark` and `pillow` were used by the suite but
  declared nowhere, so pytest aborted during collection. A `test` extra now
  covers the suite without the geospatial stack, and the workflow also runs on
  `release/**` and `fix/**` so a branch is tested before it reaches `main`.
  `tests/test_benchmarks.py` had never executed on any machine; its 36 tests
  pass.

### Documentation

- **README records 1.10.0 and 1.10.1.** The version history stopped at 1.9.2,
  so the MapLibre 6 / deck.gl 9.4 upgrade and the breaking `CoordinateSystem`
  and Python-floor changes were undocumented there.
- **Installation covers the published conda package** (`micromamba install -c
  razinka -c conda-forge shiny-deckgl`) and the `test` / `dev` extras. Note the
  conda package is `shiny-deckgl` with a hyphen while the import name is
  `shiny_deckgl` with an underscore.
- **Running Tests names the optional tools** — `node` for the JS helper tests,
  Playwright plus Chromium for the end-to-end suite — and the per-class advice
  for running the memory-hungry end-to-end file on a 16 GB machine.

---
## [1.10.0] — 2026-09-06

### Breaking changes

- **`CoordinateSystem` is now a string enum** — deck.gl 9 identifies coordinate
  systems by name (`"lnglat"`, `"meter-offsets"`, …); the enum still carried
  deck.gl 8's integers, and deck.gl 9 rejects those at draw time with
  `Invalid coordinateSystem`. Because `scatterplot_layer()` defaults to
  `LNGLAT`, **the default layer silently failed to render**. Members are now
  `str` rather than `int`, so Python-side comparisons such as
  `cs == 1` no longer hold. The JS client still accepts the legacy integers and
  maps them across, so existing app *behaviour* is unchanged.
- **Python ≥ 3.10 required** — every Shiny release since 1.6.2 requires 3.10,
  so the previous `>=3.9` floor made `shiny>=1.6.3` unsatisfiable on 3.9.
  `requires-python`, the conda recipe, and the ruff/mypy targets now agree.
- **`set_style()` no longer mutates the shared widget** — the demo's
  `MapWidget`s are module-level singletons, so writing `self.style` leaked one
  visitor's basemap into every other session. The style is recorded per
  session; read it with the new `current_style(session)`, and pass
  `to_html(..., session=...)` to export the style a given session is seeing.

### Changed

- **MapLibre GL JS 5.24.0 → 6.7.0 for served apps.** v6 is ESM-only — it ships
  no UMD/IIFE or CSP build — so it is loaded with a dynamic `import()` instead
  of a `<script src>` tag. The module URL is published in an inert
  `<script type="application/json" id="shiny-deckgl-cdn">` block, which a strict
  `script-src` Content-Security-Policy admits without `'unsafe-inline'`.
- **Standalone `to_html()` exports stay on MapLibre 5.24.0.** MapLibre 6 starts
  its tile worker as a *module* worker created from a blob URL; on a `file://`
  page the origin is opaque, so that worker cannot resolve its own imports and
  dies without raising a map error — deck.gl layers still draw but the basemap
  never loads. The pin lives in `_cdn.MAPLIBRE_EXPORT_VERSION`.
- **deck.gl 9.3.6 → 9.4.0** (and `@deck.gl/widgets`) — the first release
  declaring `maplibre-gl ^6.0.0` support.
- **`to_html()` accepts `session=`** to resolve the per-session basemap style.

### Fixed

- **Maps never initialised on the first tab** — the client listened for
  `shiny:connected` with `document.addEventListener`, but Shiny dispatches it
  through jQuery (`$(document).trigger(...)`), and a jQuery-triggered event
  never reaches a native listener. Only maps whose tab was switched to came up,
  because `shown.bs.tab` is a real DOM event. The handler is now registered
  through jQuery when present, with the native listener kept for standalone
  hosts and guarded against double-firing.
- **Six of eighteen widget helpers rendered nothing** — `buildWidgets` resolved
  a class as `deck[name] || deck['_' + name]`: it could *add* a leading
  underscore but never *strip* one. deck.gl has since promoted several widgets
  from experimental to stable (`_InfoWidget` → `InfoWidget`), so the helpers
  still emitting the underscored name silently resolved to nothing. This
  restores `context_menu_widget`, `info_widget`, `loading_widget` and
  `theme_widget`. (`fps_widget` and `view_selector_widget` have no counterpart
  in any deck.gl 9 release; their docstrings now say so.) Verified against
  deck.gl 9.3.6, 9.3.11 and 9.4.0, which export an identical widget set — this
  was never a version regression.
- **The demo raised an unhandled error on every page load** — it always built
  a `Tile3DLayer` pointing at Google's 3D Tiles endpoint, which answers 403
  without an API key. deck.gl fetches a layer's `data` even when
  `visible=False`, so the toggle being off did not help. The layer is now built
  only while its toggle is on, and the call site documents the key requirement.
- **Text labels could not render non-ASCII characters** — `TextLayer` built
  deck.gl's default ASCII font atlas, so "Klaipėda" logged
  `Missing character: ė` and rendered a gap. `characterSet="auto"` now builds
  the atlas from the labels actually supplied.
- **`grid_cell_layer()` used a deprecated accessor** — `getColor` is deprecated
  on `GridCellLayer` in deck.gl 9 and slated for removal; the default is now
  `getFillColor`. An explicit `getColor` is still passed through.
- **`ui` and `MapWidget` were never imported in `_app_server.py`** — used 22
  times and once respectively. Both sites sit inside `reactive.Effect`
  callbacks, so the `NameError` reached `Session._unhandled_error`, which
  closes the whole browser session. Every Widgets Gallery preset button, the
  HTML export and the JSON round-trip killed the demo.
- **`javascript:` URI filter was bypassable** — the guard was a substring regex,
  but browsers strip TAB/LF/CR and leading control bytes before parsing a
  scheme, so `java<TAB>script:` survived and executed from a MapLibre popup.
  Schemes are now normalised and compared exactly (`vbscript:` also blocked).
- **`update()` / `partial_update()` skipped `json_safe()`** — NaN/inf from a
  DataFrame reached the websocket as invalid JSON.
- **`to_html()` interpolated `view_state` into HTML attributes unescaped**,
  while neighbouring attributes on the same element were escaped.
- **`@@=` accessors were silently dropped** — the whitelist rejected every
  expression that was not a bare property chain, including the documented
  `"@@=d.depth_m * 5"`, and left the raw string in the layer props, which
  deck.gl coerces to a constant `NaN`. Three of the package's own accessors
  were dead. The permitted language is now arithmetic, comparison and ternary
  over `d`; rejected accessors are removed rather than passed through.
- **`deck_export_image` captured only the basemap** — outside interleaved mode
  deck.gl draws into its own canvas, so every layer was missing from the
  screenshot. Both canvases are now composited.
- **9 of 13 published easing functions did nothing** — `EasingFunction` listed
  13 names, the JS table implemented 4, and the rest fell back to linear.
- **`GlobeView` never resolved** — deck.gl 9 exports it as `deck._GlobeView`.
- **Partial `view_state` updates reset the camera** — omitted keys were filled
  with defaults (zoom 1, pitch/bearing 0) instead of being left alone.
- **`PostProcessEffect` threw and took the whole effects array down with it** —
  deck.gl expects `(module, props)`, not the spec dict. Unresolvable modules are
  now dropped with a warning. (Rendering post-processing still needs
  `@luma.gl/effects`, which is not shipped.)
- **`color_quantiles()` never emitted the top colour** — boundary values were
  binned one position low.
- **`normalize_rows()` produced unusable probability rows** — an all-zero row
  stayed all zeros, and `rng.choice(p=...)` rejects it. A zero row is an
  absorbing state and now normalises to a self-loop.
- **`custom_geometry()` required numpy** despite lists being documented input.
- **Bundled `bathy.asc` was never found** — four `.parent` hops resolved above
  the repository root.
- **Temperature grid depended on the viewport** — noise came from a sequential
  RNG placed after the bounds filter, so a cell's value changed with the
  visible area. It is now seeded by position, as its comment always claimed.
- **Seal IBM moved ~1.8× further north–south than east–west** — an isotropic
  step in degrees ignores that a degree of longitude is `111 km × cos(lat)`.
- **Timeline animation ignored `interval_ms`** — the effect read the input it
  also wrote, invalidating itself and cancelling its own timer.
- **Idle maps re-pushed every layer once a second for the whole session** — the
  viewport fallback re-armed `invalidate_later` unconditionally.
- **Two effect groups wiped each other's layers** on the Advanced tab, and the
  Widgets Gallery sent every update twice.
- **Stale trips animation and layer races** — paused animations resumed on any
  layer update, and an update awaiting its SVG atlas could paint over a newer one.

### Testing

- **`tests/test_maplibre_v6.py`** drives a real Chromium via Playwright, and
  asserts that basemap tiles actually load from `file://` — the regression the
  MapLibre version split exists to prevent, which otherwise fails silently.
- **`tests/_js_harness.py`** extracts named functions from `deckgl-init.js` and
  runs them under Node, giving the JavaScript its first unit coverage.
- **`tests/test_e2e_playwright.py`** launches the real demo again. It had four
  independent faults, none of which could ever have passed: it ran
  `examples/demo.py` (removed in v1.4.0), queried `#demo_map` (superseded by
  the per-tab widgets), waited on `networkidle` (which never fires while Shiny
  holds its websocket open), and passed no `PYTHONPATH`, so it would have
  tested whatever copy was installed in site-packages. Teardown now kills the
  whole process tree — terminating `shiny run` alone left uvicorn holding the
  port, and a stale listener would make the next run silently test old code —
  and the fixture refuses to start if the port is already in use.
- **The conda recipe now verifies the built package**, not just that it has a
  version string. It asserts the built version matches the recipe's, that the
  packaged client assets (`deckgl-init.js`, `styles.css`, the HELCOM GeoJSON)
  are present in the installed package rather than merely on disk in the source
  tree, that `head_includes()` resolves them, that the CLI entry point imports,
  and `pip check`. A package that installs without its JS bundle raises no
  import error -- every map simply fails at load -- so nothing previously would
  have caught it.
- **`tests/test_widgets_resolve.py`** checks that every widget helper resolves
  to a real deck.gl class, and pins the two that do not so a future deck.gl
  release adding them is noticed.
- Packaging metadata (`requires-python`, conda recipe, ruff/mypy targets) and
  the exactness of every CDN pin are now asserted, and the test suite runs
  against `src/` rather than whatever copy is installed in site-packages.

---
## [1.9.4] — 2026-07-16

### Changed

- **WebGL/CDN stack refresh** — Updated pinned CDN assets to deck.gl 9.3.6,
  @deck.gl/widgets 9.3.6, MapLibre GL JS 5.24.0, Mapbox Draw 1.5.1,
  maplibre-gl-legend 2.0.7, and h3-js 4.5.0.
- **Shiny for Python baseline** — Updated package metadata to require
  `shiny>=1.6.3`, matching the latest available PyPI release.

### Fixed

- **`point_cloud_layer` / `simple_mesh_layer` default accessor was unresolvable**
  — Default `getPosition="@@=position"` failed the client accessor whitelist
  (expressions must start with `d`), so deck.gl received a literal string.
  Changed the default to `"@@d.position"`.
- **Mapbox token leak via substring host match** — `transformRequest` matched
  `api.mapbox.com` anywhere in the URL, leaking the token to look-alike hosts
  (e.g. `api.mapbox.com.evil.tld`). Now parses the URL and matches the hostname
  exactly.
- **`to_html()` `</script>` breakout (XSS)** — Embedded layer/effect JSON now
  escapes `<` as `\u003c`, so data containing `</script>` cannot break out of
  the export's `<script>` block.
- **Invalid JSON from non-finite floats** — `to_html()` / `to_json()` now
  nullify `NaN`/`Infinity` via a shared `json_safe()` helper so the output is
  strict-parseable JSON.
- **`from_json()` double-namespaced widget IDs** — `to_json()` now stores the
  bare (un-namespaced) id, so round-tripping inside a Shiny module no longer
  mangles the id.
- **`encode_binary_attribute()` raised `ImportError` instead of `TypeError`** —
  Non-ndarray input is now rejected before numpy is imported.
- **TripsLayer animation could resurrect after stop** — A generation token,
  bumped on start/stop/pause, is checked before the async (SVG-atlas) kickoff.
- **Cluster layer handler leak on re-add** — Old click/hover handlers are now
  detached before the same cluster layer is re-added.
- **Live custom-message handlers lacked try/catch** — A throw in one handler no
  longer aborts the whole Shiny message callback.
- **Messages deferred during CDN load were never replayed** — Replay is now
  centralised into `safeInitMap`, covering the initial-connect path.
- **No teardown when a map's DOM node is removed** — A `MutationObserver` now
  disposes MapLibre/deck instances, RAF loops and animation globals when a
  `.deckgl-map` node is removed.
- **Demo Export tab crashed with `NameError`** — Export/JSON/round-trip handlers
  called an undefined `_gl_layers()`; they now use `_gl_build_all_layers()`.
- **Demo MapLibre / Layer-Gallery tabs re-sent full payloads on every toggle**
  — `_ml_init` / `_gl_init` now isolate their input reads so they run once.
- **Demo seal density grid inflated to ~69k points** — Grid weighting now uses
  colony population instead of the marker's pixel radius.
- **Cached demo factories used the global RNG** — `make_geohash_data`,
  `make_quadkey_data`, and `make_s2_data` now use local seeded `random.Random`
  instances.

### Removed

- **Dead `ts_cell_size` demo control** — Removed the Time & Space "Cell size"
  slider that was never read by the server.

---
## [1.9.2] — 2026-03-28

### Fixed

- **`partial_update()` mutated caller's layer dicts** — Replaced in-place
  `lyr["data"] = _serialise_data(...)` with shallow-copy pattern so callers
  retain their original DataFrames across repeated calls.
- **`to_html()` missed style-already-loaded case** — Standalone HTML export now
  checks `map.isStyleLoaded()` before `setProps`, falling back to
  `once('style.load')`. Prevents silent layer loss when the style is cached.
- **TripsLayer resume restarted from time 0** — `startTripsAnimation` now
  captures `pausedAt` before `stopTripsAnimation` nulls the animation object.
- **`whenStyleReady` dropped concurrent callbacks** — Replaced `map.once()`
  with a queue that drains all deferred callbacks when the style loads.
  `_clearStyleQueue` helper properly removes orphaned listeners on
  error/timeout.
- **`deck_set_style` stale timeout on rapid calls** — Timeout and
  `style.load` handler are now stored on the instance and cleared on re-entry.
- **`once('error')` fired on unrelated tile errors** — Removed the
  `once('error')` handler from `deck_set_style`; the 30-second timeout covers
  the style-load failure case without false positives.
- **`deck_partial_update` skipped SVG atlas preloading** — Now wraps
  `buildDeckLayers` in `Promise.all(svgAtlasPreloads)`, matching `deck_update`.
- **`decodeBinaryValue` slow loop** — Replaced manual `for` loop with
  `Uint8Array.from(atob(val.value), c => c.charCodeAt(0))`.
- **Mapbox API key leaked to non-Mapbox URLs** — `transformRequest` now only
  matches `mapbox://` protocol and `api.mapbox.com` hostname.
- **`parseFloat(...) || default` coerced valid zeroes** — All 7 view-state
  data attributes plus `flyTo`/`easeTo`/`deck_update` now use
  `isNaN(parseFloat(...))` guards.
- **`color_bins()` off-by-one** — Changed scaling from `n_bins - 1` to
  `n_bins` for correct equal-width binning; maximum value clamped to last bin.
- **`in_bounds()` failed at antimeridian** — Added `sw[0] > ne[0]` OR-logic
  for viewports straddling the 180°/-180° line.
- **Viewport debounce wasted computation** — Added generation check before
  (not just after) calling `fn()` so superseded calls are skipped.
- **`.grd` parser crash on malformed lines** — Added `len(parts)` guards;
  opened file with `encoding="utf-8", errors="replace"`.
- **`_load_mpa_geojson` encoding** — Added explicit `encoding="utf-8"`.
- **`random.seed()` global state mutation** — Demo data generators now use
  local `random.Random()` instances inside `lru_cache`-decorated functions.
- **Orphaned `TestUpdateLegend` tests** — Removed tests for the deleted
  `update_legend()` method (missed in the v1.9.0 legacy legend refactor).

---
## [1.9.1] — 2026-03-21

### Fixed

- **Critical: `cloneLayersData` destroyed array data** — `Object.assign({}, array)`
  converted data arrays to plain objects, causing all deck.gl layers to render
  blank. Added `!Array.isArray()` guard so only binary-transport data objects
  are deep-cloned, not regular record arrays.
- **Stale test assertions** — Updated `test_ibm.py` for 10-species PNG atlas
  (was asserting 3 species and SVG format).
- **Shiny 1.6.0 compatibility** — Verified all 1388 tests pass with Shiny 1.6.0.

---
## [1.9.0] — 2026-03-21

### Added

- **DOM-based HTML sanitizer (`sanitizeHtml`)** — Replaces the previous regex
  approach with a `DOMParser`-based sanitizer that strips 12 dangerous tag types
  (`script`, `iframe`, `object`, `embed`, `form`, `input`, `button`, `link`,
  `meta`, `base`, `style`, `svg`), all `on*` event-handler attributes, and
  `javascript:` URI schemes.  Applied to all three HTML injection paths: tooltip
  `innerHTML`, marker popup content, and native popup content.
- **Lazy map initialization per Bootstrap tab** — Maps inside hidden Bootstrap
  tabs defer WebGL context creation until the tab is first shown.  Deferred
  messages are queued and replayed automatically on tab activation, preventing
  wasted GPU contexts and invisible-canvas bugs.
- **Sprite library expanded to 10 dorsal silhouettes** — `ICON_ATLAS` and
  `ICON_MAPPING` now cover ten Baltic/North Sea species rendered as top-down
  PNG silhouettes: Grey seal, Ringed seal, Harbour seal, Harbour porpoise,
  Bottlenose dolphin, White-beaked dolphin, Atlantic cod, Baltic herring,
  Atlantic salmon, European smelt.  Species-specific scaling reflects real body
  size proportions.
- **`sprites/build_atlas.py` sprite build pipeline** — Drop source PNGs into
  `sprites/src/`, run `build_atlas.py`, and the script auto-generates a new
  atlas PNG and `ICON_MAPPING` dict.
- **Tooltip template support for hyphenated GeoJSON fields** — Template regex
  now matches `{iso-a3}` style placeholders in addition to plain `{field}` names.
- **`_validate_tooltip()` shared helper** — DRY validation used by both the
  `MapWidget` constructor and `update_tooltip()`.  Raises `ValueError` if the
  tooltip dict is missing the required `"html"` key.
- **10 XSS/validation tests in `test_tooltip_xss.py`** — Covers
  `sanitizeHtml` stripping, `javascript:` URI rejection, hyphenated placeholder
  expansion, and constructor/`update_tooltip` validation.
- **`_FakeSession` consolidated into `conftest.py`** — Shared test fixture
  replaces per-file duplicates across the test suite.

### Fixed

- **`initMap` now shows a visible error banner on failure** — Previously only
  logged `console.warn`; now surfaces a styled in-map error message.
- **CDN timeout shows visible error after 10 s** — Users see a clear message
  when CDN scripts fail to load rather than a blank map.
- **CDN race guard in `addDeferrable`** — If a deferrable message arrives before
  CDN libs are ready, it is deferred instead of crashing the message handler.
- **`replayDeferredMessages` per-handler try/catch** — A single failing handler
  no longer aborts the replay of subsequent queued messages.
- **`getOrCreateTooltipEl` returns `null` on missing container** — Prevents
  orphan DOM tooltip nodes when the map container has been removed.
- **`isInVisibleTab` walks the full ancestor chain** — Correctly handles maps
  nested inside multiple levels of Bootstrap tabs.
- **`cloneLayersData` performs a 2-level deep clone of transition specs** —
  Prevents shared-reference mutations when transitions are applied across
  multiple layer updates.
- **`tooltipConfig` read at hover time** — Tooltip configuration is now read
  from the widget instance at the moment of hover rather than being captured at
  layer-build time; eliminates unnecessary layer rebuilds when tooltip config
  changes.
- **Dead `tooltipConfig` parameter removed from `buildDeckLayers`** — Cleans up
  the internal API.
- **`Promise.all` `.catch()` handlers** added to `deck_update` and
  `startTripsAnimation` message handlers.
- **Cluster expansion zoom `.catch()` handler** added.
- **Legend color parse errors** demoted to `console.debug` to reduce noise.
- **Unknown `trips_control` actions** now log a `console.warn` listing valid
  values.
- **Tooltip inline style reset** before each new config is applied, preventing
  stale style properties from persisting across tooltip config changes.
- **Bottom-placed legend widget** now applies `marginBottom` to clear the
  MapLibre attribution bar.

### Changed

- **`ICON_ATLAS`** format changed from base64-encoded SVG to PNG for reliable
  WebGL texture upload across all browsers.
- **`update_tooltip()` validation** now matches constructor validation
  (uses shared `_validate_tooltip` helper).

---
## [1.8.0] — 2026-03-19

### Added

- **Binary mesh transport for SimpleMeshLayer CustomGeometry** — When numpy
  arrays are passed to `custom_geometry()`, vertex data (positions, normals,
  colors, indices) is automatically base64-encoded for efficient binary
  transfer. Plain lists still work unchanged for backward compatibility.
  ~43x faster Python encoding, ~12x faster JS decoding, ~60x less peak
  memory for 100k-vertex meshes.
- **`uint32` dtype support** in `encode_binary_attribute()` — mesh indices
  and other unsigned integer attributes now encode natively without
  lossy float32 coercion.
- **`decodeBinaryValue()` shared JS helper** — eliminates duplicated base64
  decode logic between general binary attributes and mesh-specific decoding.
- **Dynamic COLOR_0 size inference** — CustomGeometry mesh builder now infers
  color component count (RGB=3, RGBA=4) from the data instead of hardcoding 3.

### Fixed

- **Critical: `resolveBinaryAttributes()` stealing mesh props** — General
  binary attribute resolver no longer intercepts `_mesh*` keys, which are
  handled by the SimpleMeshLayer-specific decoder.
- **`@@CustomGeometry` spurious luma warning** — The luma geometry resolver
  now skips `@@CustomGeometry` instead of logging a misleading warning.
- **`getPosition` accessor prefix** — `custom_geometry()` now uses
  `@@d.position` (property accessor) instead of `@@=d.position` (binary
  accessor) matching the JSON data format.
- **Mesh build failure leaves invalid string** — On failure, `mesh` is set
  to `null` instead of leaving the raw `"@@CustomGeometry"` string that
  deck.gl would try to fetch as a URL.

### Removed

- **Legacy `DeckLegendControl`** — The old `deck_legend_control()` Python API,
  `DeckLegendControl` JS class, and `deck_update_legend` Shiny message handler
  are removed in favor of `layer_legend_widget()` (added in v1.7.0).

---
## [1.7.0] — 2026-03-10

### Added

- **`layer_legend_widget()` with auto-introspection** — New deck.gl widget that
  generates a legend panel from active layers at runtime. Detects layer type → swatch
  shape (circle, rect, line, arc, gradient) and extracts colors from layer props
  (`getFillColor`, `getSourceColor`/`getTargetColor`, `colorRange`), data items, or
  layer-type defaults. Supports manual entries, visibility checkboxes, collapsible
  header, `exclude_layers`, and `label_map` overrides.
- **Auto-introspect legend in Layer Gallery demo** — Tab 1 now uses
  `layer_legend_widget(auto_introspect=True)` instead of the old manual
  `deck_legend_control`, with live legend updates as layers are toggled.
- **Performance & visualization patterns guide** — New `docs/performance-patterns.md`
  documenting the static/dynamic layer split pattern (`update()` vs `partial_update()`)
  and categorical data visualization with `scatterplot_layer`. Docstrings on `update()`,
  `partial_update()`, and `patch_layer()` now include performance tips and cross-references.
  README links to the new guide.
- **Color ramp constants** — Five new palettes: `PALETTE_BLUES`, `PALETTE_GREENS`,
  `PALETTE_REDS`, `PALETTE_YELLOW_RED`, `PALETTE_BLUE_WHITE` (6-stop RGB, ColorBrewer-inspired).
  Seven short-name aliases: `VIRIDIS`, `OCEAN_DEPTH`, `BLUES`, `GREENS`, `REDS`,
  `YELLOW_RED`, `BLUE_WHITE`.
- **`update_legend()` method** — Dynamically update or create a deck.gl legend control
  without resending the full controls list. Useful for GIS editor patterns where users
  switch between layers with different color schemes.
- **Client-side animation API** — `animate_prop()` helper creates marker dicts that the
  JS widget recognises, starting a `requestAnimationFrame` loop for purely visual
  animations (e.g., rotating turbine blades) with zero server round-trips.
  `set_animation()` method starts/stops animations per layer.

---
## [1.6.2] — 2026-03-06

### Fixed

- **Security: accessor expression validation** — Added regex whitelist validation
  for `@@=expr` accessor expressions before `new Function()` to prevent code injection.
  Only safe patterns allowed: `d`, `d.prop`, `d[0]`, `d["key"]`, and combinations.
- **Error logging for JSON parse failures** — All silent `catch (_) {}` blocks now
  log `console.warn` with details: tooltip, controller, controls, useDevicePixels,
  parameters configurations.
- **WMS tile fetch failure logging** — Failed WMS tile requests now log warnings
  (excluding AbortError) for easier debugging.
- **Map instance lookup logging** — `ensureInstance()` now warns when map ID not
  found, helping diagnose silent Python-to-JS message failures.

### Changed

- **Consolidated COORDINATE_SYSTEM** — Removed duplicate definitions from `_types.py`
  and `layers.py`. Now uses `CoordinateSystem` enum from `enums.py` as single source
  of truth with `DEFAULT` alias for backwards compatibility.
- **Input validation for `encode_binary_attribute()`** — Raises `TypeError` with
  clear message when input is not a numpy array.
- **Updated `.gitignore`** — Added `.hypothesis/`, `run_mypy.py`, `_measure_payload.py`,
  `nul` artifacts.

---
## [1.6.1] — 2026-03-06

### Added

- **Demo update** — All 9 new layer types now showcased in the Layer Gallery tab
  with dedicated UI toggles, demo data generators, and layer creation logic.
- **Updated layer count badges** — Demo UI reflects "33 layer helpers" (was 24).

### Fixed

- **Demo data generator caching** — All new layer data generators use
  `@functools.lru_cache` for efficient reuse across reactive effects.

---
## [1.6.0] — 2026-03-06

### Added

- **9 new layer helpers** for complete deck.gl layer coverage (33 total):
  - **Core layers**: `grid_cell_layer()` (pre-aggregated grid cells),
    `solid_polygon_layer()` (fast polygon fills without stroke).
  - **Geo-spatial layers**: `a5_layer()` (A5 pentagon cells),
    `geohash_layer()` (Geohash cells), `h3_cluster_layer()` (clustered H3
    hexagons), `quadkey_layer()` (Bing Maps quadkeys), `s2_layer()` (Google S2
    cells).
  - **Tile layers**: `tile_3d_layer()` (OGC 3D Tiles / Esri I3S datasets).
  - **Mesh layers**: `scenegraph_layer()` (glTF/GLB 3D models).
- **LayerType enum expansion** — 9 new enum values in `enums.py` for type-safe
  layer type constants.
- **100% deck.gl layer coverage** — shiny_deckgl now provides typed helpers for
  all 33 deck.gl layer types.

### Changed

- **`__init__.py`** — exports 9 new layer helpers with categorized comments.
- **`components.py`** — re-exports new layers for backward compatibility.

---
## [1.5.0] — 2026-03-06

### Added

- **Enum types** (`enums.py`) — 12 new enum classes for type-safe constants:
  `ControlPosition`, `WidgetPlacement`, `EasingFunction`, `TransitionType`,
  `ControlType`, `Projection`, `CoordinateSystem`, `DrawMode`, `LayerType`,
  `ViewType`, `LightType`, `PostProcessShader`. All inherit from `str` for
  seamless use with existing APIs.
- **TypedDict definitions** (`_types.py`) — structured type hints for
  configuration dicts: `ControlSpec`, `WidgetSpec`, `ViewSpec`, `LayerSpec`,
  `EffectSpec`, `LightSpec`, `TooltipSpec`, `TransitionSpec`, `ViewState`.
- **Module docstring** — comprehensive package docstring in `__init__.py`
  documenting all major components and usage patterns.
- **API reference: Enum Types section** — documentation for all enum classes.
- **Test coverage expansion** — 214 new tests across 4 test files:
  - `test_widgets.py` (91 tests) — widget helper functions
  - `test_views.py` (49 tests) — view helper functions
  - `test_extensions.py` (41 tests) — extension helper functions
  - `test_app_modules.py` (33 tests) — app module integration

### Fixed

- **H3HexagonLayer not rendering** — added missing `h3-js` library (v4.1.0) to
  CDN imports. The H3HexagonLayer requires this library to convert H3 indices
  to polygon boundaries.
- **`wms_layer()` validation** — now requires `layers` parameter to be a
  non-empty list (previously accepted strings which caused silent failures).

### Changed

- **Validation helper refactoring** — introduced `_validate_choice()` helper
  function and pre-computed sorted constants to reduce code duplication and
  improve error message consistency in `MapWidget`.

---
## [1.4.0] — 2026-03-04

### Added

- **`partial_update()`** — new `MapWidget` method that pushes sparse layer
  patches (only changed properties) without resending the full layer stack.
  Automatically serialises DataFrames/GeoDataFrames in patched `data` fields.
- **`patch_layer()`** — convenience wrapper around `partial_update()` for the
  common case of tweaking a single layer's properties by `layer_id`.

### Fixed

- **TripsLayer animation after partial update** — `deck_partial_update` JS
  handler now calls `startTripsAnimation()` so TripsLayer continues animating
  after a partial update (previously the animation stopped).
- **Map tooltip stickiness** — added a map-level `mousemove` listener that
  uses `overlay.pickObject()` to dismiss tooltips when the cursor leaves all
  layer extents (previously tooltips stayed visible over empty map space).
- **Bootstrap switch tooltip persistence** — added a document-level click
  listener that removes `.tooltip.show` elements when a `.form-switch` is
  clicked, fixing Bootstrap 5 tooltips that persisted after toggling layers.

### Changed

- **JS: `structuredClone()` replaces `JSON.parse(JSON.stringify())`** — 4
  deep-clone call sites in `deckgl-init.js` upgraded for better performance
  and correctness (preserves `undefined`, `NaN`, `Infinity`).
- **JS: `var` → `const`/`let` modernisation** — all ~156 `var` declarations
  in `deckgl-init.js` converted to `const` (138) or `let` (18) following
  ES6+ best practices.
- **`Sealmove.py` renamed to `_sealmove.py`** — private module naming
  convention applied to the seal movement simulation.

---
## [1.3.0] — 2026-03-03

### Added

- **`parsers.py` module** — SHYFEM finite-element mesh parsers:
  - `parse_shyfem_grd()` — parse a `.grd` file into `PolygonLayer`-ready
    data (triangles with depth colours, auto-detects UTM → WGS84).
  - `parse_shyfem_mesh()` — parse a `.grd` file into `SimpleMeshLayer`
    geometry arrays (positions, normals, colours, indices in metre offsets).
- **`custom_geometry()`** — helper that converts `parse_shyfem_mesh()`
  output into `simple_mesh_layer()` keyword arguments, using the
  `@@CustomGeometry` mesh marker and `luma.Geometry` inline vertex arrays.
- **`COORDINATE_SYSTEM`** — enum-style class mirroring deck.gl's coordinate
  system constants (`DEFAULT`, `LNGLAT`, `METER_OFFSETS`,
  `LNGLAT_OFFSETS`, `CARTESIAN`).
- **`depth_color()`** — bathymetric blue-gradient RGBA colour function with
  configurable `max_depth` and `alpha` parameters.
- **Demo data factories** (in `_demo_data.py`):
  - `SHYFEM_VIEW` — pre-set view state for the Curonian Lagoon.
  - `make_shyfem_polygon_data()` / `make_shyfem_mesh_data()` — load
    SHYFEM `.grd` files with graceful fallback when files are absent.
  - `CURONIAN_GRD_PATH` / `POLYGON_GRD_PATH` — resolved `.grd` file paths.
  - `FISH_SPECIES_COLORS` / `fish_species_color()` — Baltic fish species
    RGBA colour mapping.
  - `make_gallery_port_data()`, `make_gallery_arc_data()`,
    `make_gallery_line_data()`, `make_gallery_path_data()`,
    `make_gallery_text_data()`, `make_gallery_icon_data()`,
    `make_gallery_column_data()` — 7 gallery data factory functions.
  - `LAYER_LEGEND_META` — dict mapping layer type names to colour/shape
    tuples for `deck_legend_control`.
- **`about_row()`** — small HTML helper for the demo About panel
  (`_demo_css.py`).
- **`python_version()`** / **`shiny_version()`** — runtime version queries
  (`_version.py`).
- **Demo Tab 4: Colour Scales** — interactive palette management tab with 5
  palettes, 3 colour modes, swatch preview, statistics, code examples, and
  live map with bathymetry columns coloured by selected scheme.

### Changed

- **Demo app** refactored from 9 → 10 tabs (new Colour Scales tab).
- **`app.py` cleaned up** — inline colour helpers, species colours, gallery
  data comprehensions, and legend metadata extracted from `server()` into
  library modules; `app.py` now imports them.
- **`__init__.py`** — exports `custom_geometry`, `COORDINATE_SYSTEM`,
  `depth_color`, `parse_shyfem_grd`, `parse_shyfem_mesh`,
  `make_shyfem_polygon_data`, `make_shyfem_mesh_data`, `SHYFEM_VIEW`.
- **`components.py`** — re-exports `depth_color` from `colors.py`.
- **CI workflow** — added Python 3.13 to test matrix.

---
## [1.2.0] — 2026-03-03

### Added

- **`effects.py` module** — 6 new helpers for deck.gl lighting and
  post-processing effects:
  - `ambient_light()` — uniform, direction-independent illumination.
  - `point_light()` — positional light source (like a light bulb).
  - `directional_light()` — parallel rays from a distant source.
  - `sun_light()` — directional light based on real sun position at a
    given timestamp.
  - `lighting_effect()` — combines ambient + point/directional/sun lights
    into a single `LightingEffect` spec.
  - `post_process_effect()` — screen-space pixel manipulation
    (brightness, contrast, vignette, blur, etc.).
- **`point_cloud_layer()`** — typed helper for deck.gl `PointCloudLayer`
  (3-D point clouds).
- **`simple_mesh_layer()`** — typed helper for `SimpleMeshLayer` (place
  3-D OBJ/PLY models on the map).
- **`terrain_layer()`** — typed helper for `TerrainLayer` (reconstruct 3-D
  mesh from Terrain-RGB height-map tiles).
- **`fp64_extension()`** — `Fp64Extension` for double-precision GPU
  rendering at extreme zoom levels.
- **`orbit_view()`** — `OrbitView` for orbiting around a 3-D target
  (meshes, point clouds).
- **54 new tests** — test suite now 1 051 tests total (was 997).

### Changed

- **Demo app refactored** from 14 → 11 tabs (10 refactored + 1 new Layer Gallery):
  - Tab 14 (Effects standalone) merged into Tab 11 (3D Visualisation) —
    directional light and post-processing now demonstrated alongside
    terrain and 3-D column layers.
  - Tab 10 (Clusters standalone) merged into Tab 2 (MapLibre Controls) —
    clustering is now a section in the controls tab.
  - Tab 9 (Extensions standalone) merged into Tab 5 (Advanced) —
    BrushingExtension and DataFilterExtension sit beside cooperative
    gestures.
  - Tab 8 (Animation) merged into Tab 9 (Seal IBM) — TripsLayer
    animation method documentation, GreatCircleLayer route arcs, and
    GridLayer haulout density added to the IBM tab.
- **4 `MapWidget` instances removed** — `effects_widget`, `v1_ml_widget`,
  `v1_deck_widget`, `anim_widget` eliminated during tab merges.
- **`_make_lighting_effects` helper removed** — replaced by the new
  `effects` module helpers (`lighting_effect`, `ambient_light`, etc.).
- **JS `buildEffects`** updated to support `SunLight` via `@@sunLight`
  marker in light specs.
- **Layer Gallery tab (Tab 11)** — new tab showcasing all 24 typed layer
  helpers with Baltic Sea sample data and per-layer toggle switches.
- **`app.py` docstring** updated to list 11 tabs.

---
## [1.1.0] — 2026-03-02

### Added

- **`format_trips()`** — data normaliser that converts raw `[lon, lat]` or
  `[lon, lat, time]` coordinate lists into the dict format `trips_layer()`
  expects, with auto-generated timestamps and per-trip property merging.
- **`trips_animation_ui()`** — reusable Shiny module UI fragment with
  Play / Pause / Reset buttons plus speed and trail-length sliders; drop into
  any sidebar to control a TripsLayer animation.
- **`trips_animation_server()`** — companion server logic that wires the
  animation buttons to `MapWidget.trips_control()` and exposes `speed` /
  `trail` reactive values back to the caller.
- **`Extension` type alias** — `str | list[str | dict]` exported from
  `extensions.py`; all 8 extension helpers now annotated `-> Extension`
  instead of the previous mix of `-> str` and `-> list`.
- **3 new test classes** — `TestFormatTrips` (12 tests), `TestTripsAnimationUI`
  (4 tests), `TestTripsAnimationServer` (4 tests); 672 tests total.

### Changed

- **`wms_layer()`** now raises `ValueError` when the required `layers` keyword
  argument is omitted (previously silently defaulted to an empty list,
  producing a blank WMS response).
- **`_demo_data.py`** — `make_seal_trips()` now delegates timestamp/path
  formatting to `format_trips()` instead of inline code; `format_trips` import
  moved to function top (was inside the loop body).
- **`_demo_data.py`** — HELCOM MPA cache replaced from `global` variable with
  `@functools.lru_cache(maxsize=1)` for thread-safe, one-shot caching.
- **Demo app Tab 12** — rewired to use `trips_animation_ui("seal_anim")` /
  `trips_animation_server()`, removing ~40 lines of inline boilerplate.
- **`app.py` module docstring** — now lists all 12 tabs (tabs 10–11 were
  missing).
- **`__init__.py`** — exports `format_trips`, `trips_animation_ui`,
  `trips_animation_server`; removed premature "v1.1.0" comment label.

---
## [1.0.1] â€” 2026-03-01

### Fixed

- **cli.py** â€” `run_app(app(default_provider))` crash replaced with
  `run_app(app)` (the `app` object is a Shiny `App` instance, not a factory).
- **conda.recipe/meta.yaml** â€” version bumped to 1.0.0 (was stuck at
  0.6.0); `htmltools` added to run requirements.

### Changed

- **`__init__.py`** â€” `__all__` now includes 7 missing v0.9.0 layer helpers
  (`trips_layer`, `great_circle_layer`, `contour_layer`, `grid_layer`,
  `screen_grid_layer`, `mvt_layer`, `wms_layer`).
- **`__all__`** added to all 8 split modules for explicit public API control.
- **`_demo_data.py`** â€” GeoJSON loading moved from import-time I/O to lazy
  `__getattr__` with module-level cache.
- **`pyproject.toml`** â€” classifier updated to
  `Development Status :: 5 - Production/Stable`.
- **CHANGELOG.md** â€” corrected dates and added comparison link references.
- **README.md** â€” codebase structure table updated for the 8-module split.
- **docs/api_reference.md** â€” bumped to v1.0.0; added Extension Helpers,
  Cluster Layers, Cooperative Gestures, Controller, and Style-Diff sections;
  updated `MapWidget` constructor docs with all v0.7â€“1.0 parameters.

---

## [1.0.0] â€” 2026-06-14

### Added

- **Module split** â€” The 3 000-line `components.py` monolith has been split
  into 8 focused modules: `colors`, `_data_utils`, `views`, `widgets`,
  `controls`, `_transitions`, `layers`, `map_widget`.  A backward-compatible
  re-export shim keeps all existing imports working.
- **Extension helpers** â€” New `extensions` module with convenience functions
  for deck.gl layer extensions: `brushing_extension()`,
  `collision_filter_extension()`, `data_filter_extension()`,
  `mask_extension()`, `clip_extension()`, `terrain_extension()`,
  `fill_style_extension()`, `path_style_extension()`.
- **Cluster layers** â€” `MapWidget.add_cluster_layer()` and
  `remove_cluster_layer()` create MapLibre GeoJSON clustered point
  visualisations with click-to-zoom, size-stepped circles, and count labels.
- **Cooperative gestures** â€” `MapWidget(cooperative_gestures=True)` and
  `set_cooperative_gestures()` require Ctrl+scroll to zoom and two-finger
  drag on touch devices, useful for maps embedded in scrollable pages.
- **Style diff** â€” `set_style(session, url, diff=True)` uses MapLibre's
  diff algorithm to preserve existing sources/layers across style changes.
- **Demo Tab 9** â€” Showcases v1.0.0 features: BrushingExtension,
  DataFilterExtension, MapLibre clustering, cooperative gestures.
- **33 new tests** (524 total).

### Changed

- `Development Status` classifier moved from `4 - Beta` to
  `5 - Production/Stable`.

---

## [0.9.0] â€” 2026-06-13

### Added

- **TripsLayer** â€” `trips_layer()` helper for animated vehicle/vessel tracks
  with `path`, `timestamps`, `trailLength`, and `currentTime` properties.
  Includes a client-side `_tripsAnimation` config (`loopLength`, `speed`) that
  drives a `requestAnimationFrame` loop in JavaScript for smooth animation
  without server-side polling.
- **GreatCircleLayer** â€” `great_circle_layer()` helper for geodesic arcs
  (shortest path on sphere), unlike `ArcLayer` parabolic arcs.
- **ContourLayer** â€” `contour_layer()` helper for isoline/isoband
  visualisations from point data with configurable thresholds.
- **GridLayer** â€” `grid_layer()` helper for rectangular spatial binning with
  elevation extrusion support.
- **ScreenGridLayer** â€” `screen_grid_layer()` helper for screen-space binning
  with configurable pixel cell size and colour range.
- **MVTLayer** â€” `mvt_layer()` helper for Mapbox Vector Tiles.
- **WMSLayer** â€” `wms_layer()` helper for deck.gl 9.x native WMS layer.
- **Interleaved rendering** â€” `MapWidget(interleaved=True)` to enable deck.gl
  interleaved rendering with MapLibre GL (layers interspersed with basemap
  labels).  JS reads `data-interleaved` attribute.
- **TripsLayer animation engine** â€” `startTripsAnimation()` /
  `stopTripsAnimation()` JavaScript functions with `requestAnimationFrame`
  loop.  Automatically started after `deck_update` when a TripsLayer with
  `_tripsAnimation` config is detected.
- **Demo Tab 7: Drawing** â€” showcases MapboxDraw tools (point/line/polygon),
  named markers with popups and drag, spatial query, live interaction log.
- **Demo Tab 8: Animation** â€” animated Baltic shipping tracks (TripsLayer),
  GreatCircleLayer route arcs, port scatterplot, GridLayer observation grid,
  with speed/trail-length controls.
- **Demo data** â€” `make_trips_data()` generator converts Baltic shipping
  routes into TripsLayer format; `SAMPLE_STUDY_AREA` GeoJSON polygon constant.
- **30 new tests** (491 total).

---

## [0.8.0] â€” 2026-06-13

### Added

- **deck.gl Widgets** â€” 12 widget helper functions: `zoom_widget`,
  `compass_widget`, `fullscreen_widget`, `scale_widget`, `gimbal_widget`,
  `reset_view_widget`, `screenshot_widget`, `fps_widget`, `loading_widget`,
  `timeline_widget`, `geocoder_widget`, `theme_widget`.  Each returns a spec
  dict with `@@widgetClass` resolved by the JS client.
- **`set_widgets()`** â€” async method to update widgets without resending layers.
- **`update()` widgets param** â€” optional `widgets` list passed through to
  `overlay.setProps({widgets})`.
- **`transition()` helper** â€” build transition specs for layer property
  animations with named easing functions (`ease-in-cubic`,
  `ease-out-cubic`, `ease-in-out-cubic`, `ease-in-out-sine`).
- **`fly_to()`** â€” smooth fly-to camera transitions via MapLibre `flyTo`.
- **`ease_to()`** â€” smooth ease-to camera transitions via MapLibre `easeTo`.
- **Widgets CDN** â€” `@deck.gl/widgets` JS + CSS added to CDN head fragment
  and standalone `to_html()` exports.
- **32 new tests** (410 total).

---

## [0.7.0] â€” 2026-06-12

### Added

- **Extension constructor options** â€” `layer()` now accepts mixed extension
  specs: plain strings (no-args) and `[name, options]` pairs, e.g.
  `extensions=[["DataFilterExtension", {"filterSize": 2}]]`.  JS
  `resolveExtensions()` handles both forms.
- **Deck-level props** â€” `MapWidget.__init__` accepts `picking_radius`,
  `use_device_pixels`, `animate`, `parameters`, and `controller`.  Passed
  through as `data-*` attributes and read by `initMap()` in JS.
- **`update()` deck props** â€” `update()` accepts `picking_radius`,
  `use_device_pixels`, `animate` overrides, applied via `overlay.setProps()`.
- **`set_controller()`** â€” new async method to dynamically enable/disable or
  fine-tune map controller behaviour.
- **10 new layer helpers** â€” `arc_layer`, `icon_layer`, `path_layer`,
  `line_layer`, `text_layer`, `column_layer`, `polygon_layer`,
  `heatmap_layer`, `hexagon_layer`, `h3_hexagon_layer`.
- **`globe_view()`** â€” convenience helper for `GlobeView` spec dicts.
- **68 new tests** (378 total).

---

## [0.6.1] â€” 2026-06-12

### Added

- **`deck_legend_control()`** â€” custom legend panel for deck.gl overlay layers.
  Five swatch shapes (`circle`, `rect`, `line`, `arc`, `gradient`), optional
  visibility checkboxes that toggle deck.gl layers, collapsible header, and
  fully configurable entries.  Implemented as a MapLibre `IControl` in JS with
  dedicated CSS.
- **`legend_control()`** â€” native MapLibre layer legend powered by
  `@watergis/maplibre-gl-legend`, with checkbox toggles and `targets` filter.
- **`opacity_control()`** â€” layer switcher / opacity slider control powered by
  `maplibre-gl-opacity`.
- **Custom map images** â€” `add_image()`, `remove_image()`, `has_image()` for
  loading icons (PNG, JPEG, WebP, SVG, data-URI) into the map style.  Supports
  SDF (signed-distance-field) recolouring and retina `pixel_ratio`.
- `has_image_input_id` reactive property â€” reports `{imageId, exists}` after
  `has_image()` check.

### Fixed

- **JS: tooltip re-render** â€” `deck_update_tooltip` now rebuilds layers so
  tooltip configuration changes take effect on existing layers.
- **JS: nativeLayers tracking** â€” `instance.nativeLayers` initialised to `{}`
  and tracked in add/remove handlers; `deck_set_style` warning no longer dead
  code.
- **JS: export\_image webp + idle** â€” `deck_export_image` supports webp format
  and waits for `map.idle` event before capture to ensure tiles are loaded.
- **Python: HTML-escape style** â€” `to_html()` escapes `self.style` in the
  `data-style` attribute to prevent malformed HTML from URLs containing `"` or
  `&`.
- **README:** escaped pipe characters in `export_image` table row.

### Changed

- All 35 async `session` parameters annotated as `session: Session` with
  `TYPE_CHECKING` guard import.
- `_serialise_data()` annotated as `(data: Any) -> Any`.
- `pyproject.toml` â€” added `htmltools` as explicit dependency, project URLs,
  classifiers (GIS, Science, Beta), `[tool.pytest.ini_options]`, and optional
  `[geopandas]` / `[dev]` extras.
- README â€” removed hardcoded machine-specific Python path; rewritten for
  portable installation instructions.

---

## [0.6.0] â€” 2026-03-01

### Changed

- Extracted CDN URLs into a shared `_cdn.py` module (single source of truth).
- `ui.py` now reads version from `_version.py` instead of hard-coding it (no
  more triple-sync on version bumps).
- Test file â€” moved `import asyncio` / `import pytest` to module level (71
  redundant in-method imports removed).
- README.md â€” full rewrite with accurate MapLibre v5.3.1 reference, 195 test
  count, and complete Phase 1â€“4 feature tables.
- Demo app (`app.py`) â€” comprehensive accordion sidebar covering all features.

### Fixed

- **Draw event listener leak** â€” repeated `enable_draw()` calls no longer
  accumulate orphaned `draw.create` / `draw.update` / `draw.delete` /
  `draw.modechange` listeners on the MapLibre map.
- `disable_draw()` now also removes map-level draw event listeners.
- `set_style()` emits a `console.warn` when native sources/layers exist,
  alerting that they will be destroyed by the style change.
- `query_at_lnglat()` no longer sends `"layers": null` when no layers are
  specified â€” the key is omitted entirely.
- `export_image()` docstring now documents `"webp"` as a supported format.
- `app.py` â€” removed unused `layer` import; corrected docstring version range.
- `components.py` â€” removed extraneous blank line between imports.
- `conda.recipe/meta.yaml` â€” version updated to 0.6.0; GitHub URL corrected
  from `arturas-baziukas/` to `razinkele/`.

---

## [0.5.0] â€” 2026-03-01

### Added

- **Drawing tools** â€” `enable_draw()`, `disable_draw()`, `get_drawn_features()`,
  `delete_drawn_features()` backed by MapboxDraw v1.4.3.
- **GeoPandas integration** â€” `add_geodataframe()` serialises a GeoDataFrame
  into a native MapLibre source + layer; `update_geodataframe()` replaces data
  in-place.
- **Feature state** â€” `set_feature_state()` and `remove_feature_state()` for
  interactive data-driven styling without redrawing layers.
- **Map export** â€” `export_image(format, quality)` captures a base64-encoded
  screenshot (PNG, JPEG, or WebP).
- Shiny inputs: `drawn_features_input_id`, `draw_mode_input_id`,
  `export_result_input_id`.

---

## [0.4.0] â€” 2026-03-01

### Added

- **Globe projection** â€” `set_projection("globe")` / `set_projection("mercator")`.
- **Terrain** â€” `set_terrain(source, exaggeration)` for 3D DEM rendering;
  `set_sky()` for atmosphere effects.
- **Popups** â€” `add_popup(layer_id, template)` with click-to-open popup on
  native MapLibre layers; `remove_popup()` to detach.
- **Spatial queries** â€” `query_rendered_features()` (pixel point or bounds) and
  `query_at_lnglat()` (geographic coordinates) with optional layer/filter
  restrictions; results delivered through `query_result_input_id`.
- **Multiple markers** â€” `add_marker()`, `remove_marker()`, `clear_markers()`
  with colour, draggable, and popup support.
- Shiny inputs: `marker_click_input_id`, `marker_drag_input_id`,
  `feature_click_input_id`.

---

## [0.3.0] â€” 2026-03-01

### Added

- **Native MapLibre sources** â€” `add_source()`, `remove_source()`,
  `set_source_data()` supporting GeoJSON, vector, raster, raster-dem, image, and
  video source types.
- **Native MapLibre layers** â€” `add_maplibre_layer()`, `remove_maplibre_layer()`
  for fill, line, circle, symbol, heatmap, fill-extrusion, raster, and hillshade
  layer types.
- **Style mutation** â€” `set_paint_property()`, `set_layout_property()`,
  `set_filter()` for runtime layer property changes.
- **Basemap switching** â€” `set_style()` replaces the entire basemap style at
  runtime.

---

## [0.2.0] â€” 2026-03-01

### Added

- **MapLibre GL JS v5.3.1** upgrade (from v3.6.2), with all breaking API changes
  handled in the JS init script.
- **Map controls** â€” `add_control()` and `remove_control()` for
  NavigationControl, ScaleControl, FullscreenControl, GeolocateControl,
  GlobeControl, TerrainControl, and AttributionControl.
- **Fit bounds** â€” `fit_bounds(bounds, padding, max_zoom, duration)` to fly/jump
  the camera to a geographic extent.
- **Map click events** â€” `map_click_input_id` fires on basemap clicks (even on
  empty areas).
- **Right-click events** â€” `map_contextmenu_input_id`.
- **`compute_bounds()`** static method to derive `[[sw, ne]]` from GeoJSON.
- Constants: `CONTROL_TYPES`, `CONTROL_POSITIONS`.

---

## [0.1.0] â€” 2026-02-28

### Added

- Initial release.
- `MapWidget` class with configurable view state, basemap style, tooltips, and
  Mapbox API key support.
- Layer helpers: `scatterplot_layer()`, `geojson_layer()`, `tile_layer()`,
  `bitmap_layer()`, generic `layer()`.
- WMS tile support via `{bbox-epsg-3857}` / `{bbox-epsg-4326}` placeholders
  with automatic CRS projection in the JS client.
- Click, hover, and viewport read-back reactive inputs.
- Draggable marker via `add_drag_marker()`.
- Layer visibility toggling via `set_layer_visibility()`.
- Tooltip configuration with `{field}` template interpolation.
- `update_tooltip()` for dynamic tooltip changes.
- Color utilities: `color_range()`, `color_bins()`, `color_quantiles()` with
  five built-in palettes (Viridis, Plasma, Ocean, Thermal, Chlorophyll).
- Binary data transport: `encode_binary_attribute()` for numpy arrays.
- View helpers: `map_view()`, `orthographic_view()`, `first_person_view()`.
- Lighting & effects support via `update(effects=[...])`.
- HTML export: `to_html()` for standalone browser-viewable maps.
- JSON serialisation: `to_json()` / `from_json()`.
- `@@` accessor syntax: identity (`@@d`), property (`@@d.prop`), expression
  (`@@=expr`).
- DataFrame / GeoDataFrame auto-serialisation in layer data.
- Extensions support: `layer(..., extensions=["DataFilterExtension"])`.
- Basemap constants: `CARTO_POSITRON`, `CARTO_DARK`, `CARTO_VOYAGER`,
  `OSM_LIBERTY`.
- `shiny_deckgl-demo` CLI entry point.
- Conda recipe (`conda.recipe/meta.yaml`).
- CDN-pinned assets: deck.gl 9.1.4, MapLibre GL JS 5.3.1.

[1.6.1]: https://github.com/razinkele/shiny_deckgl/compare/v1.6.0...HEAD
[1.6.0]: https://github.com/razinkele/shiny_deckgl/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/razinkele/shiny_deckgl/compare/70f8a45...v1.5.0
[1.4.0]: https://github.com/razinkele/shiny_deckgl/compare/70f8a45...70f8a45
[1.3.0]: https://github.com/razinkele/shiny_deckgl/compare/cd57ebf...70f8a45
[1.2.0]: https://github.com/razinkele/shiny_deckgl/compare/3980562...cd57ebf
[1.1.0]: https://github.com/razinkele/shiny_deckgl/compare/3980562...3980562
[1.0.1]: https://github.com/razinkele/shiny_deckgl/compare/f07585e...3980562
[1.0.0]: https://github.com/razinkele/shiny_deckgl/compare/fa75ff1...f07585e
[0.9.0]: https://github.com/razinkele/shiny_deckgl/compare/f3c7340...fa75ff1
[0.8.0]: https://github.com/razinkele/shiny_deckgl/compare/d8a3b2e...f3c7340
[0.7.0]: https://github.com/razinkele/shiny_deckgl/compare/b3cc3af...d8a3b2e
[0.6.1]: https://github.com/razinkele/shiny_deckgl/compare/b3cc3af...b3cc3af
[0.6.0]: https://github.com/razinkele/shiny_deckgl/compare/05bed3c...b3cc3af
[0.5.0]: https://github.com/razinkele/shiny_deckgl/compare/a0066d0...05bed3c
[0.4.0]: https://github.com/razinkele/shiny_deckgl/compare/9708b7a...a0066d0
[0.3.0]: https://github.com/razinkele/shiny_deckgl/compare/49afabb...9708b7a
[0.2.0]: https://github.com/razinkele/shiny_deckgl/compare/1d96b2d...49afabb
[0.1.0]: https://github.com/razinkele/shiny_deckgl/compare/1d96b2d...1d96b2d
