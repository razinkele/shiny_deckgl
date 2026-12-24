"""MapWidget — the core reusable deck.gl map widget for Shiny for Python."""

from __future__ import annotations

import asyncio
import base64
import html as _html_mod
import copy
import json
import pathlib
import warnings
from functools import lru_cache
from importlib import resources as impresources
from shiny import reactive, ui
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from shiny import Session

from ._cdn import (
    CDN_CONFIG_JSON,
    H3_JS,
    DECKGL_JS,
    DECKGL_WIDGETS_JS,
    DECKGL_WIDGETS_CSS,
    MAPLIBRE_JS,
    MAPLIBRE_CSS,
    MAPBOX_DRAW_JS,
    MAPBOX_DRAW_CSS,
    MAPLIBRE_OPACITY_JS,
    MAPLIBRE_OPACITY_CSS,
)
from .colors import CARTO_POSITRON
from .controls import CONTROL_TYPES, CONTROL_POSITIONS
from weakref import WeakKeyDictionary

from ._data_utils import _serialise_data, json_safe

__all__ = ["MapWidget"]

# Pre-computed sorted constants for validation error messages (avoid sorting on every error)
_CONTROL_TYPES_SORTED: tuple[str, ...] = tuple(sorted(CONTROL_TYPES))
_CONTROL_POSITIONS_SORTED: tuple[str, ...] = tuple(sorted(CONTROL_POSITIONS))


def _covers_the_map(view: dict) -> bool:
    """Whether the client leaves *view* out; ``buildMapViews()`` is the same rule."""
    return view.get("id") != "maplibre" and all(
        view.get(k) is None for k in ("x", "y", "width", "height"))


def _warn_covering_views(views: list[dict] | None) -> None:
    """Warn about views that would cover the map, for the caller's caller."""
    for view in views or []:
        kind = view.get("@@type", "MapView")
        if not _covers_the_map(view) or (kind == "MapView" and not view.get("viewState")):
            continue        # a plain map_view() is the view the map already has
        hint = ('Use set_projection(session, "globe") for a globe.' if kind == "GlobeView"
                else "Give it x, y, width and height to draw it as an inset.")
        warnings.warn(f"{kind} covers the map and is left out. {hint}", UserWarning, stacklevel=3)


def _validate_tooltip(tooltip: dict | None) -> None:
    """Validate tooltip config — shared by constructor and update_tooltip."""
    if tooltip is None:
        return
    if not isinstance(tooltip, dict):
        raise TypeError(
            f"tooltip must be a dict or None, got {type(tooltip).__name__!r}"
        )
    if "html" not in tooltip:
        raise ValueError(
            "tooltip dict must contain an 'html' key with a template string, "
            f"got keys: {list(tooltip.keys())}"
        )


def _validate_choice(value: str, valid_values: set[str], name: str, sorted_values: tuple[str, ...]) -> None:
    """Validate that value is in valid_values, raising ValueError if not.

    Parameters
    ----------
    value
        The value to validate.
    valid_values
        Set of valid values.
    name
        Human-readable name for error messages (e.g., "control type").
    sorted_values
        Pre-sorted tuple of valid values for error message.

    Raises
    ------
    ValueError
        If value is not in valid_values.
    """
    if value not in valid_values:
        raise ValueError(
            f"Unknown {name} {value!r}. "
            f"Valid {name}s: {sorted_values}"
        )

# The public resolver (shiny.module.resolve_id, in every supported Shiny).
# It used to come from the private shiny._namespaces with a silent fallback
# to the bare ID, so a moved private module would have quietly broken every
# map inside a Shiny module; a missing public name now fails at import.
from shiny.module import resolve_id as _shiny_resolve_id


def _resolve_ns(raw_id: str) -> str:
    """Resolve *raw_id* through the current Shiny module namespace.

    Inside a ``@module.ui`` or ``@module.server`` context this returns
    the fully-qualified (namespaced) ID, e.g. ``"mod-my_map"``.
    Outside any module the raw ID is returned unchanged.
    """
    try:
        return str(_shiny_resolve_id(raw_id))
    except (TypeError, ValueError):  # pragma: no cover — defensive
        return raw_id


# ---------------------------------------------------------------------------
# Cached resource reader (O2 – avoid re-reading on every to_html call)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _read_bundled_resources() -> tuple[str, str]:
    """Read and cache the bundled JS and CSS files."""
    res = impresources.files("shiny_deckgl.resources")
    js_src = (res / "deckgl-init.js").read_text(encoding="utf-8")
    css_src = (res / "styles.css").read_text(encoding="utf-8")
    return js_src, css_src


# (JSON key, attribute / constructor argument, default) for the widget
# settings to_json() writes when they differ from the default.
_JSON_WIDGET_SETTINGS = (
    ("pickingRadius", "picking_radius", 0),
    ("useDevicePixels", "use_device_pixels", True),
    ("animate", "animate", False),
    ("parameters", "parameters", None),
    ("controller", "controller", True),
    ("interleaved", "interleaved", False),
    ("cooperativeGestures", "cooperative_gestures", False),
    ("mapOptions", "map_options", None),
    ("darkStyle", "dark_style", None),
    ("followDarkMode", "follow_dark_mode", True),
    ("widgetTheme", "widget_theme", None),
    ("darkWidgetTheme", "dark_widget_theme", None),
)

# deck.gl's built-in widget themes (@deck.gl/widgets >= 9.2), by the names
# widget_theme= accepts; the client looks them up on the `deck` global.
WIDGET_THEMES = ("light", "dark", "light-glass", "dark-glass")


def _check_widget_theme(name: str, theme: Any) -> None:
    if theme is None or theme in WIDGET_THEMES:
        return
    if isinstance(theme, dict):
        bad = [k for k in theme if not (isinstance(k, str) and k.startswith("--"))]
        if bad:
            raise ValueError(f"{name} keys must be CSS variables starting with '--', got {bad!r}")
        return
    raise ValueError(
        f"{name} must be one of {WIDGET_THEMES}, a dict of CSS variables, or None; "
        f"got {theme!r}"
    )


def _shiny_version() -> tuple[int, ...]:
    """The installed Shiny version as a tuple of ints (pre-release tags dropped)."""
    from ._version import shiny_version

    parts: list[int] = []
    for piece in shiny_version().split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


#: What ``MapWidget(controls=None)`` shows; the client has the same default.
_DEFAULT_CONTROLS: tuple[dict, ...] = ({"type": "navigation", "position": "top-right"},)

_BOOKMARK_TRANSIENT_INPUTS = (
    "_click", "_hover", "_map_click", "_map_contextmenu", "_query_result",
    "_export_result", "_has_image", "_widget_event", "_reconnected",
    "_dark_mode", "_drag", "_style_error",
)


# -- Test mode (v1.13.0) -----------------------------------------------------
# With SHINY_TESTMODE=1 Shiny dumps every input at /session/{id}/dataobj/shinytest.
# The map's inputs are noisy (float camera, whole picked objects, request
# ids, data URLs); these scrubbers keep the snapshot diffable. They only
# affect snapshots, never the live inputs, and are no-ops off test mode.

def _round_floats(value: Any, ndigits: int = 4) -> Any:
    if isinstance(value, float):
        return round(value, ndigits)
    if isinstance(value, list):
        return [_round_floats(v, ndigits) for v in value]
    if isinstance(value, tuple):
        return [_round_floats(v, ndigits) for v in value]
    if isinstance(value, dict):
        return {k: _round_floats(v, ndigits) for k, v in value.items()}
    return value


def _scrub_view_state(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    return _round_floats({k: v for k, v in value.items() if k != "bounds"})


def _scrub_pick(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    out = {k: v for k, v in value.items() if k != "object"}
    if "object" in value:
        obj = value["object"]
        out["object_keys"] = sorted(obj) if isinstance(obj, dict) else type(obj).__name__
    return _round_floats(out)


def _scrub_query_result(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    feats = value.get("features")
    return {"features": len(feats) if isinstance(feats, list) else feats}


def _scrub_export_result(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    out = {k: v for k, v in value.items() if k not in ("requestId", "dataUrl")}
    if "dataUrl" in value:
        out["dataUrl_length"] = len(value["dataUrl"] or "")
    return out


def _export_test_values(**values: Any) -> None:
    """``shiny.testmode.export_test_values`` when available and a session is current."""
    try:
        from shiny.testmode import export_test_values
    except ImportError:  # Shiny < 1.7
        return
    try:
        export_test_values(**values)
    except Exception:  # no current session (plain coroutine, tests): nothing to export to
        return


def _refuse_rpc_inside_flush(session: "Session") -> None:
    """Raise when called from a reactive context that would deadlock an RPC.

    Before Shiny 1.9 the session loop awaits the reactive flush inline, so a
    coroutine that awaits the browser's reply from inside an
    effect/calc/render can never receive it: the reply message is read only
    after the flush ends. ``reactive.extended_task`` runs its coroutine in
    its own asyncio task under a ``DenialContext``, which is the supported
    call site there.

    Shiny 1.9 runs effects concurrently and dispatches ``makeRequest``
    replies in their own task while effects run, so the call is safe. It is
    detected by ``session.run_once_when_idle`` (new in 1.9, on root and
    module sessions alike).
    """
    if hasattr(session, "run_once_when_idle"):
        return  # Shiny >= 1.9: replies are read while effects run
    from shiny import reactive

    try:
        ctx = reactive.get_current_context()
    except RuntimeError:
        return  # no reactive context: a plain coroutine, fine
    try:
        from shiny.reactive._extended_task import DenialContext
    except ImportError:  # pragma: no cover - older Shiny
        return
    if isinstance(ctx, DenialContext):
        return  # inside an extended_task: fine
    raise RuntimeError(
        "MapWidget.rpc() cannot be awaited inside a reactive effect, calc or "
        "render on Shiny < 1.9: the session loop waits for the flush, so the "
        "browser's reply could never be read (deadlock). Call it from a "
        "reactive.extended_task and read task.result(), or upgrade to Shiny >= 1.9."
    )


class MapWidget:
    """Reusable deck.gl map widget for Shiny for Python.

    Parameters
    ----------
    id
        Unique HTML element ID for this map instance.
    view_state
        Initial map view state with ``longitude``, ``latitude``, ``zoom``,
        and optionally ``pitch``, ``bearing``, ``minZoom``, ``maxZoom``.
        Defaults to the Baltic Sea (Klaipeda region).
    style
        MapLibre style URL.  Use one of the ``CARTO_*`` / ``OSM_*``
        constants or pass any MapLibre-compatible style URL.
        Defaults to ``CARTO_POSITRON``.
    tooltip
        Tooltip configuration dict with:

        - ``html`` – template string with ``{field}`` placeholders, e.g.
          ``"<b>{name}</b><br/>depth: {depth} m"``
        - ``style`` (optional) – CSS dict, e.g.
          ``{"backgroundColor": "#222", "color": "#fff"}``

        Set to ``None`` (default) to disable tooltips.
    controls
        List of initial controls to add, each a dict with ``type``,
        ``position`` (optional, default ``"top-right"``), and ``options``
        (optional). Defaults to ``[{"type": "navigation"}]``.
    picking_radius
        Extra pixels around the pointer for picking (click/hover).
        Higher values make small objects easier to select.  Default ``0``.
    use_device_pixels
        Whether to use high-resolution rendering on HiDPI displays.
        ``True`` (default) uses the full device pixel ratio; ``False``
        renders at CSS pixels (faster).  An ``int`` value sets an explicit
        ratio.
    animate
        When ``True``, enables the deck.gl animation loop (required for
        ``TripsLayer`` and other time-based layers).  Default ``False``.
    parameters
        WebGL parameters dict, e.g. ``{"depthTest": False}``.
    controller
        Map controller configuration.  ``True`` (default) enables all
        interaction; ``False`` disables it.  A dict enables everything
        except the options set to ``False``: ``dragPan``, ``dragRotate``,
        ``scrollZoom``, ``doubleClickZoom``, ``keyboard``, ``boxZoom``,
        ``touchZoom``, ``touchRotate`` -- e.g.
        ``{"doubleClickZoom": False, "touchRotate": False}``.  They are
        applied to MapLibre's handlers, which do the interaction.
    cooperative_gestures
        When ``True``, requires Ctrl+scroll to zoom and two-finger drag
        on touch devices.  Useful when the map is embedded in a scrollable
        page.  Default ``False``.
    map_options
        Extra MapLibre ``Map`` constructor options, e.g.
        ``{"maxBounds": [[20, 54], [23, 57]], "maxPitch": 60,
        "renderWorldCopies": False, "antialias": True}``. They override the
        view-state-derived defaults; ``container`` and ``style`` cannot be set
        here (use ``style=``).
    dark_style
        Basemap style URL to use while the app is in dark mode (Bootstrap's
        ``data-bs-theme="dark"``, e.g. from ``ui.input_dark_mode()``); the
        constructor ``style`` is the light one. With or without it, dark mode
        also darkens the deck.gl widgets and the layer legend. Swaps report
        through :attr:`dark_mode_input_id`; :meth:`set_dark_mode` switches
        from the server.
    follow_dark_mode
        Whether the map follows ``data-bs-theme`` on its own (default
        ``True``). ``False`` leaves the switching to :meth:`set_dark_mode`.
    widget_theme
        deck.gl widget theme: ``"light"``, ``"dark"``, ``"light-glass"``,
        ``"dark-glass"`` (deck.gl's built-in themes) or a dict of CSS
        variables, e.g. ``{"--button-size": "32px"}``. ``None`` (default)
        keeps deck.gl's stylesheet. Change it with :meth:`set_widget_theme`.
    dark_widget_theme
        The widget theme while the map is in dark mode. ``None`` (default)
        uses the package's own dark widget colours in dark mode.
    """

    def __init__(
        self,
        id: str,
        view_state: dict | None = None,
        style: str = CARTO_POSITRON,
        tooltip: dict | None = None,
        mapbox_api_key: str | None = None,
        controls: list[dict] | None = None,
        # Deck-level props (v0.7.0)
        picking_radius: int = 0,
        use_device_pixels: bool | int = True,
        animate: bool = False,
        parameters: dict | None = None,
        controller: bool | dict = True,
        # Rendering mode (v0.9.0)
        interleaved: bool = False,
        # Cooperative gestures (v1.0.0)
        cooperative_gestures: bool = False,
        # Extra MapLibre Map options (v1.12.0)
        map_options: dict | None = None,
        # Dark mode (v1.13.0)
        dark_style: str | None = None,
        follow_dark_mode: bool = True,
        # deck.gl widget themes (v1.16)
        widget_theme: str | dict | None = None,
        dark_widget_theme: str | dict | None = None,
    ):
        # Resolve through the current Shiny module namespace so the
        # widget works identically inside and outside @module.ui /
        # @module.server — no manual module.resolve_id() needed.
        self._bare_id: str = id
        self.id: str = _resolve_ns(id)
        self.view_state = view_state or {
            "longitude": 21.1,
            "latitude": 55.7,
            "zoom": 8,
        }
        self.style = style
        # Demo widgets are module-level singletons shared by every
        # session, so a style change must be recorded against the
        # session that made it rather than on the shared object.
        self._session_styles: "WeakKeyDictionary[Any, str]" = WeakKeyDictionary()
        # Same for other settings a session can change at run time
        # (tooltip, cooperative gestures): {session: {name: value}}.
        self._session_state: "WeakKeyDictionary[Any, dict]" = WeakKeyDictionary()
        # Fallbacks for _recall() before a session recorded anything.
        self.last_update: dict | None = None
        self.rpc_state: dict | None = None
        self.http_state: dict | None = None
        self.testmode_registered: bool = False
        #: Serialised update() payloads at least this many bytes go over HTTP
        #: (session.dynamic_route + fetch) instead of the websocket when
        #: ``transport="auto"`` (v1.13.0).
        self.http_transport_threshold: int = 2_000_000
        _validate_tooltip(tooltip)
        self.tooltip = tooltip
        self.mapbox_api_key = mapbox_api_key
        self._default_controls = controls is None
        self.controls = controls if controls is not None else [dict(c) for c in _DEFAULT_CONTROLS]
        self.picking_radius = picking_radius
        self.use_device_pixels = use_device_pixels
        self.animate = animate
        self.parameters = parameters
        self.controller = controller
        self.interleaved = interleaved
        self.cooperative_gestures = cooperative_gestures
        if map_options and ({"container", "style"} & set(map_options)):
            raise ValueError("map_options cannot set 'container' or 'style'; use style=")
        self.map_options = dict(map_options) if map_options else None
        if dark_style is not None and not isinstance(dark_style, str):
            raise TypeError(f"dark_style must be a style URL string or None, got {type(dark_style).__name__!r}")
        self.dark_style = dark_style
        self.follow_dark_mode = bool(follow_dark_mode)
        _check_widget_theme("widget_theme", widget_theme)
        _check_widget_theme("dark_widget_theme", dark_widget_theme)
        self.widget_theme = widget_theme
        self.dark_widget_theme = dark_widget_theme

    # -- Shiny input property helpers -----------------------------------------

    @property
    def click_input_id(self) -> str:
        """The Shiny input name for click events on this map.

        Returns the *bare* (un-namespaced) name so it can be used
        directly with the module ``input`` object, which auto-prepends
        the namespace.
        """
        return f"{self._bare_id}_click"

    @property
    def hover_input_id(self) -> str:
        """The Shiny input name for hover events on this map."""
        return f"{self._bare_id}_hover"

    @property
    def view_state_input_id(self) -> str:
        """The Shiny input name for the current viewport state."""
        return f"{self._bare_id}_view_state"

    @property
    def drag_input_id(self) -> str:
        """The Shiny input name for drag-marker events on this map."""
        return f"{self._bare_id}_drag"

    @property
    def map_click_input_id(self) -> str:
        """Shiny input for map-level click events (fires even on empty areas).

        Returns ``{longitude, latitude, point: {x, y}}``.
        """
        return f"{self._bare_id}_map_click"

    @property
    def map_contextmenu_input_id(self) -> str:
        """Shiny input for right-click / context-menu events on the map."""
        return f"{self._bare_id}_map_contextmenu"

    @property
    def legend_visibility_input_id(self) -> str:
        """Shiny input for layer toggles made in a :func:`layer_legend_widget`.

        Returns ``{layer_id, visible}`` each time the user ticks or unticks
        a legend checkbox.
        """
        return f"{self._bare_id}_legend_visibility"

    @property
    def widget_event_input_id(self) -> str:
        """Shiny input for state changes made in deck.gl widgets.

        Set (with event priority) each time a widget fires one of its
        callbacks, as ``{"id", "widget", "event", "value"}``: the widget's
        ``id`` (deck.gl's default is the class's own id, e.g. ``"timeline"``,
        so set ``id=`` when you add two of a kind), its class name
        (``"TimelineWidget"``), the event (``"timeChange"``,
        ``"playingChange"``, ``"change"``, ``"click"``, ``"openChange"``,
        ``"expandedChange"``, ``"themeModeChange"``, ``"geocode"``,
        ``"zoom"``, ``"fullscreenChange"``, ``"loadingChange"``, ``"reset"``,
        ``"menuItemSelected"``)
        and the callback's argument: a value, an object for ``geocode``,
        ``zoom`` and ``reset``, or ``None`` for ``click``.
        """
        return f"{self._bare_id}_widget_event"

    @property
    def dark_mode_input_id(self) -> str:
        """Shiny input set when the map switches between light and dark.

        Also set once at start-up on a page that is dark already, unless
        ``follow_dark_mode=False``.

        Value: ``{"dark": bool, "style": str | None}`` -- the style now in
        force, so an app that added native layers can re-add them (a style
        swap removes them, as with :meth:`set_style`).
        """
        return f"{self._bare_id}_dark_mode"

    @property
    def style_error_input_id(self) -> str:
        """Shiny input set when a basemap cannot be loaded.

        Value: ``{"style": url, "message": str, "kept": url | None,
        "dark": bool}``, with the URL exactly as the app gave it (an access
        key in it included). Reported once per basemap: at once when the
        request fails or the style is invalid, after 30 seconds when it
        hangs. ``dark`` says that the style was for dark mode.

        * **A full load that fails** leaves the map blank, and native layers
          and controls wait, until another style loads. ``kept`` is ``None``,
          and :meth:`current_style`, exports and bookmarks go on naming the
          style asked for.
        * **A** ``set_style(diff=True)`` **that fails** leaves the old basemap
          on the map, and native layers and controls are added to it at once.
          ``kept`` is that basemap's URL, and it is the style in force again:
          for :meth:`current_style`, exports, bookmarks, a later switch
          between light and dark and a rebuilt map.
        * **A style that hangs** may still arrive: ``kept`` is ``None`` and
          the style asked for stays the one in force, with or without
          ``diff``. A ``set_style(diff=True)`` that fails for good after
          that is reported once more, with ``kept``.

        The input holds the last report only. The server takes a report over
        when the app next calls :meth:`current_style`, :meth:`set_style`,
        :meth:`set_dark_mode` or an export, or saves a bookmark, so a handler
        like the one below should call :meth:`current_style` for every
        report. Without one, a second failure can replace the report of a
        failed diff before the server has read it.

        Typical use::

            @reactive.effect
            @reactive.event(input[widget.style_error_input_id])
            async def _fallback():
                report = input[widget.style_error_input_id]()
                failed = report["style"]
                current = widget.current_style(session)   # for every report
                # Not after a failed diff (the old basemap is still there),
                # not if the app moved on, and not if the fallback failed too
                # (offline).
                if report.get("kept") is None and failed == current and failed != CARTO_POSITRON:
                    await widget.set_style(session, CARTO_POSITRON)
        """
        return f"{self._bare_id}_style_error"

    @property
    def reconnected_input_id(self) -> str:
        """Shiny input set after a reconnect, and after the map was rebuilt.

        * **The browser reconnects to its session.** Needs
          ``session.allow_reconnect(True)`` (Shiny >= 1.8.0) and a host that
          keeps sessions alive. Value: ``{"count": n}``. Messages sent while
          the connection was down are lost; :meth:`resend_last_update` sends
          the deck.gl state again.
        * **The map is rebuilt because the browser dropped its WebGL
          context.** Needs nothing. Value:
          ``{"count": n, "reason": "webgl-context-lost"}``. The client puts
          back the deck.gl layers and widgets, the controls, the basemap and
          the camera itself. Native MapLibre sources and layers are gone:
          add them again. So is every call that was still waiting for a
          basemap to load, one for a control included: repeat it.

        ``count`` goes up with each of these on the page. Typical use::

            @reactive.effect
            @reactive.event(input[widget.reconnected_input_id])
            async def _resync():
                await widget.resend_last_update(session)
                # Never replayed. One that is still there is replaced.
                await widget.add_source(session, "zones", zones)
                await widget.add_maplibre_layer(session, zones_layer)
        """
        return f"{self._bare_id}_reconnected"

    # -- UI -------------------------------------------------------------------

    def ui(self, width: str = "100%", height: str = "400px") -> ui.Tag:
        """Return a Shiny ``ui.Tag`` div for this map widget.

        Parameters
        ----------
        width
            CSS width (default ``"100%"``).
        height
            CSS height (default ``"400px"``).
        """
        return ui.div(
            id=self.id,
            class_="deckgl-map",
            style=f"width:{width};height:{height};",
            **self._map_data_attrs(),
        )

    def _map_data_attrs(self, session: "Session | None" = None) -> dict:
        """The ``data-*`` attributes the client reads to build the map.

        Shared by :meth:`ui` and :meth:`to_html`, so an export configures the
        map exactly like the live widget.  With *session*, the style, tooltip
        and cooperative gestures that session set at run time are used.
        """
        vs = self.view_state
        attrs: dict = {
            "data_initial_longitude": str(vs.get("longitude", 0)),
            "data_initial_latitude": str(vs.get("latitude", 0)),
            "data_initial_zoom": str(vs.get("zoom", 1)),
            "data_initial_pitch": str(vs.get("pitch", 0)),
            "data_initial_bearing": str(vs.get("bearing", 0)),
            "data_initial_min_zoom": str(vs.get("minZoom", 0)),
            "data_initial_max_zoom": str(vs.get("maxZoom", 24)),
            "data_style": self.current_style(session),
        }
        tooltip = self.current_tooltip(session)
        if tooltip is not None:
            attrs["data_tooltip"] = json.dumps(tooltip)
        if self.mapbox_api_key is not None:
            attrs["data_mapbox_api_key"] = self.mapbox_api_key
        # Absent means "our default": the client then drops the navigation
        # control when a zoom/compass widget takes its place. Controls the app
        # chose, [] included, are always written.
        controls = self._recall(session, "controls")
        if not self._has_default_controls(session):
            attrs["data_controls"] = json.dumps(controls)
            if self._navigation_is_default(session):
                attrs["data_implicit_navigation"] = "true"
        # Deck-level props (v0.7.0)
        if self.picking_radius != 0:
            attrs["data_picking_radius"] = str(self.picking_radius)
        if self.use_device_pixels is not True:
            attrs["data_use_device_pixels"] = json.dumps(self.use_device_pixels)
        if self.animate:
            attrs["data_animate"] = "true"
        if self.parameters is not None:
            attrs["data_parameters"] = json.dumps(self.parameters)
        controller = self._recall(session, "controller")
        if controller is not True:
            attrs["data_controller"] = json.dumps(controller)
        if self.interleaved:
            attrs["data_interleaved"] = "true"
        if self.map_options:
            attrs["data_map_options"] = json.dumps(self.map_options)
        if self.dark_style:
            attrs["data_dark_style"] = self.dark_style
        if not self.follow_dark_mode:
            attrs["data_follow_dark_mode"] = "false"
        for key in ("widget_theme", "dark_widget_theme"):
            theme = self._recall(session, key)
            if theme is not None:
                attrs[f"data_{key}"] = json.dumps(theme)
        if self._recall(session, "cooperative_gestures"):
            attrs["data_cooperative_gestures"] = "true"
        return attrs

    # -- Server helpers -------------------------------------------------------

    async def update(
        self,
        session: "Session",
        layers: list[dict],
        view_state: dict | None = None,
        transition_duration: int = 0,
        effects: list[dict] | None = None,
        views: list[dict] | None = None,
        # Deck-level props (v0.7.0)
        picking_radius: int | None = None,
        use_device_pixels: bool | int | None = None,
        animate: bool | None = None,
        # Widgets (v0.8.0)
        widgets: list[dict] | None = None,
        # Transport (v1.13.0)
        transport: str = "auto",
    ) -> None:
        """Push a new set of deck.gl layers to this map.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layers
            List of layer dicts (use the ``*_layer()`` helpers or ``layer()``).
        view_state
            Optional new view state to fly/jump to.
        transition_duration
            Milliseconds for a ``flyTo`` animation.  ``0`` (default) uses
            ``jumpTo`` for an instant move.
        effects
            Optional list of lighting/effect dicts, e.g.
            ``[{"type": "LightingEffect", "ambientLight": {...}, "pointLights": [...]}]``.
            ``None`` (default) keeps the current effects; ``[]`` removes them.
        views
            Optional list of views to draw besides the map's own, e.g.
            ``map_view(x="70%", y="5%", width="25%", height="25%")``. A view
            without ``x``, ``y``, ``width`` or ``height`` would cover the map
            and is left out, with a warning unless it is a plain ``map_view()``.
            ``None`` (default) keeps the current views; ``[]`` removes them.
        picking_radius
            Override picking radius for this update.
        use_device_pixels
            Override device pixel setting for this update.
        animate
            Override animation loop setting for this update.
        widgets
            Optional list of deck.gl widget dicts (e.g. from
            ``zoom_widget()``, ``compass_widget()``).  When provided the
            JS client passes them to ``overlay.setProps({widgets})``.
        transport
            ``"auto"`` (default) sends payloads of at least
            :attr:`http_transport_threshold` bytes over HTTP -- the message
            carries a session URL (``session.dynamic_route``) that the client
            fetches -- and smaller ones over the websocket; ``"ws"`` and
            ``"http"`` force one or the other. HTTP keeps multi-MB layer
            data out of the websocket frames and lets the browser fetch it
            while rendering.

        .. tip::
           ``update()`` serialises **every** layer to JSON on each call.
           For apps that mix infrequently-changing static layers (e.g.
           bathymetry heatmap) with rapidly-updating dynamic layers (e.g.
           agent positions every 100 ms), prefer :meth:`partial_update`
           for the dynamic layers — it only serialises the layers you
           pass and merges by ``id`` on the JS side, reducing
           serialisation cost by 80–90 %.

        See Also
        --------
        partial_update : Sparse layer patches (dynamic layers only).
        patch_layer : Convenience wrapper for patching a single layer.
        set_layer_visibility : Toggle visibility without resending data.
        """
        payload: dict = {
            "id": self.id,
            "layers": layers,
        }
        if view_state is not None:
            payload["viewState"] = view_state
            if transition_duration > 0:
                payload["transitionDuration"] = transition_duration
        # `is not None`, not truthiness: an explicit [] must reach the client
        # to clear what an earlier update set.
        if effects is not None:
            payload["effects"] = effects
        if views is not None:
            _warn_covering_views(views)
            payload["views"] = views
        # Deck-level props
        if picking_radius is not None:
            payload["pickingRadius"] = picking_radius
        if use_device_pixels is not None:
            payload["useDevicePixels"] = use_device_pixels
        if animate is not None:
            payload["_animate"] = animate
        # Widgets
        if widgets is not None:
            payload["widgets"] = widgets
        self._register_testmode(session)
        self._record_full_update(session, payload)
        await self._send_update(session, payload, transport)

    def _register_testmode(self, session: "Session") -> None:
        """Scrub this map's inputs in test-mode snapshots and export its layer state.

        Once per session, from the first :meth:`update`. Harmless off test mode
        (Shiny ignores the registrations) and on sessions without the API.
        """
        if self._recall(session, "testmode_registered"):
            return
        self._remember(session, "testmode_registered", True)
        set_pre = getattr(session, "set_snapshot_preprocess", None)
        if set_pre is not None:
            set_pre(self.view_state_input_id, _scrub_view_state)
            set_pre(self.click_input_id, _scrub_pick)
            set_pre(self.hover_input_id, _scrub_pick)
            set_pre(self.query_result_input_id, _scrub_query_result)
            set_pre(self.export_result_input_id, _scrub_export_result)

        def _layers() -> list[dict]:
            snap = self._recall(session, "last_update") or {}
            return [
                {"id": lyr["id"], "visible": lyr.get("visible", True) is not False}
                for lyr in snap.get("layers", []) if "id" in lyr
            ]

        _export_test_values(**{
            f"{self._bare_id}_layers": _layers,
            f"{self._bare_id}_style": lambda: self.current_style(session),
        })

    # -- Transport (v1.13.0) -----------------------------------------------------

    async def _send_update(self, session: "Session", payload: dict, transport: str = "auto") -> None:
        """Send a ``deck_update`` inline or as a URL the client fetches."""
        if transport not in ("auto", "ws", "http"):
            raise ValueError(f"transport must be 'auto', 'ws' or 'http', got {transport!r}")
        body = json_safe(payload)
        if transport == "ws" or not hasattr(session, "dynamic_route"):
            await session.send_custom_message("deck_update", body)
            return
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        if transport == "auto" and len(data) < self.http_transport_threshold:
            await session.send_custom_message("deck_update", body)
            return
        state = self._recall(session, "http_state")
        if state is None:
            state = {"route": None, "seq": 0, "data": b""}
            self._remember(session, "http_state", state)
        state["seq"] += 1
        state["data"] = data
        if state["route"] is None:
            # One route per map and session; it always serves the latest payload.
            def _serve(request: Any) -> Any:
                from starlette.responses import Response

                return Response(content=state["data"], media_type="application/json")

            state["route"] = session.dynamic_route(f"{self._bare_id}_payload", _serve)
        await session.send_custom_message("deck_update", {
            "id": self.id,
            "url": f"{state['route']}&v={state['seq']}",
            "seq": state["seq"],
            "bytes": len(data),
        })

    # -- Reconnect snapshot ---------------------------------------------------
    # resend_last_update() must replay the session's *state*, not the last
    # update() call's delta: effects/views/widgets sent by an earlier call
    # (None means "keep" on the client), later partial_update() patches,
    # set_layer_visibility() toggles and set_widgets() all have to survive a
    # reconnect. Each state-changing call merges into one per-session
    # snapshot; viewState/transitionDuration are left out so a replay never
    # moves the user's camera.

    _SNAPSHOT_DECK_KEYS = (
        "effects", "views", "widgets", "pickingRadius", "useDevicePixels", "_animate",
    )

    def _snapshot(self, session: "Session") -> dict:
        snap = self._recall(session, "last_update")
        snap = dict(snap) if snap else {"id": self.id, "layers": []}
        # Copy the layer dicts so a caller's later in-place edits, or our own
        # patch merging, never change what was recorded.
        snap["layers"] = [dict(lyr) for lyr in snap.get("layers", [])]
        return snap

    def _record_full_update(self, session: "Session", payload: dict) -> None:
        snap = self._snapshot(session)
        snap["layers"] = [dict(lyr) for lyr in payload["layers"]]
        for key in self._SNAPSHOT_DECK_KEYS:
            if key in payload:
                snap[key] = payload[key]
        self._remember(session, "last_update", snap)

    def _record_layer_patches(self, session: "Session", patches: list[dict]) -> None:
        snap = self._snapshot(session)
        index = {lyr.get("id"): i for i, lyr in enumerate(snap["layers"])}
        for patch in patches:
            i = index.get(patch.get("id"))
            if i is None:                      # new id: the client appends it
                index[patch.get("id")] = len(snap["layers"])
                snap["layers"].append(dict(patch))
            else:
                snap["layers"][i].update(patch)
        self._remember(session, "last_update", snap)

    def _record_visibility(self, session: "Session", visibility: dict[str, bool]) -> None:
        snap = self._snapshot(session)
        for lyr in snap["layers"]:
            if lyr.get("id") in visibility:
                lyr["visible"] = bool(visibility[lyr["id"]])
        self._remember(session, "last_update", snap)

    def _record_widgets(self, session: "Session", widgets: list[dict]) -> None:
        snap = self._snapshot(session)
        snap["widgets"] = list(widgets)
        self._remember(session, "last_update", snap)

    async def resend_last_update(self, session: "Session") -> bool:
        """Send this session's current deck.gl state again as one ``update``.

        Custom messages sent while the websocket was down are lost; after a
        reconnect (:attr:`reconnected_input_id`) this restores the layers
        (including later :meth:`partial_update` patches and
        :meth:`set_layer_visibility` toggles), the widgets, effects, views
        and deck-level props the session has set, without touching the
        camera. Native MapLibre layers, controls and styles are not
        replayed. Returns ``False`` when nothing was recorded yet.
        """
        snap = self._recall(session, "last_update")
        if not snap:
            return False
        await self._send_update(session, snap)
        return True

    # -- Bookmarking (v1.13.0) -----------------------------------------------

    def enable_bookmarking(
        self,
        session: "Session",
        *,
        view: bool = True,
        layers: bool = True,
        style: bool = True,
    ) -> None:
        """Make this map part of Shiny's bookmarks (``App(bookmark_store=...)``).

        Shiny stores every input in a bookmark. This excludes the map's
        transient inputs (clicks, hovers, query/export results, widget
        events, ...) so they do not bloat the URL, records the layer
        visibility and the basemap style in the bookmark's values, and on
        restore flies to the saved camera, swaps the style and re-applies the
        visibility. Needs Shiny >= 1.6.4 (bookmark path-traversal fix).

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        view, layers, style
            Which parts to restore. ``view=False`` also stops the view-state
            input from being stored.
        """
        bookmark = getattr(session, "bookmark", None)
        if bookmark is None:
            raise RuntimeError(
                "enable_bookmarking() needs a Shiny session with bookmark support "
                "(shiny >= 1.6.4 and App(bookmark_store='url' | 'server'))."
            )
        if _shiny_version() < (1, 6, 4):
            raise RuntimeError(
                "enable_bookmarking() requires shiny >= 1.6.4 (earlier bookmark "
                "restores had a path-traversal bug, CWE-22)."
            )
        if getattr(bookmark, "store", None) == "disable":
            warnings.warn(
                "enable_bookmarking(): the app has bookmark_store='disable'; pass "
                "App(bookmark_store='url') (or 'server') for bookmarks to work.",
                UserWarning, stacklevel=2,
            )
        exclude = [self._bare_id + suffix for suffix in _BOOKMARK_TRANSIENT_INPUTS]
        if not view:
            exclude.append(self.view_state_input_id)
        bookmark.exclude.extend(x for x in exclude if x not in bookmark.exclude)

        def _on_bookmark(state: Any) -> None:
            snap = self._recall(session, "last_update") or {}
            visible = {
                lyr["id"]: lyr.get("visible", True) is not False
                for lyr in snap.get("layers", []) if "id" in lyr
            }
            values = {"visible": visible, "style": self.current_style(session)}
            if self.dark_style:
                # The style of each mode: the page may reopen in the other one.
                values["styles"] = {
                    "light": self._session_value(session, "_light_choice", self.style),
                    "dark": self._session_value(session, "_dark_choice", self.dark_style),
                }
                values["dark"] = bool(self._session_value(session, "_dark", False))
            state.values[self._bare_id] = values

        async def _on_restored(state: Any) -> None:
            vals = (state.values or {}).get(self._bare_id) or {}
            vs = (state.input or {}).get(self.view_state_input_id) if view else None
            saved_style = vals.get("style") if style else None
            if saved_style and self.dark_style and "styles" in vals:
                await self._restore_styles(session, vals["styles"], bool(vals.get("dark")))
            elif saved_style and saved_style != self.current_style(session):
                await self.set_style(session, saved_style)
            if vs and vs.get("longitude") is not None and vs.get("latitude") is not None:
                await self.fly_to(
                    session, vs["longitude"], vs["latitude"],
                    zoom=vs.get("zoom"), pitch=vs.get("pitch"), bearing=vs.get("bearing"),
                    duration=0,
                )
            visible = vals.get("visible") if layers else None
            if visible:
                await self.set_layer_visibility(session, dict(visible))

        bookmark.on_bookmark(_on_bookmark)
        bookmark.on_restored(_on_restored)

    async def _restore_styles(self, session: Session, styles: dict, dark: bool) -> None:
        for key, default in (("light", self.style), ("dark", self.dark_style)):
            chosen = styles.get(key)
            if not chosen or chosen == self._session_value(session, f"_{key}_choice", default):
                continue
            self._remember(session, f"_{key}_choice", chosen)
            self._styles_sent(session, chosen)
            await session.send_custom_message("deck_set_style", {
                "id": self.id, "style": chosen, "diff": False, "forDark": key == "dark",
            })
        self._sync_browser(session)
        self._record_dark_mode(session, bool(self._session_value(session, "_dark", False)))
        # A map that follows the page takes the mode from there.
        if dark and not self.follow_dark_mode:
            await self.set_dark_mode(session, True)

    def _has_default_controls(self, session: Session | None = None) -> bool:
        """Whether the controls are still the ones ``controls=None`` gives."""
        return (self._recall(session, "_default_controls")
                and self._recall(session, "controls") == list(_DEFAULT_CONTROLS))

    def _navigation_is_default(self, session: Session | None = None) -> bool:
        """Whether the navigation control is our default among other controls.

        Such a control still gives way to a zoom or compass widget.
        """
        return (self._recall(session, "_default_controls")
                and _DEFAULT_CONTROLS[0] in self._recall(session, "controls"))

    def _record_control(self, session: Session, control_type: str, spec: dict | None) -> None:
        """Keep this session's controls as the client does: one of each type."""
        kept = [c for c in self._recall(session, "controls") if c.get("type") != control_type]
        self._remember(session, "controls", kept + ([copy.deepcopy(spec)] if spec else []))
        if control_type == "navigation":
            self._remember(session, "_default_controls", False)     # now the app's choice

    # -- RPC: ask the browser and await its answer (v1.13.0) ------------------
    # Python sends deck_request {id, requestId, method, params}; the runtime
    # runs RPC_METHODS[method] and answers through Shiny.shinyapp.makeRequest()
    # to the handler registered below with session.set_message_handler().

    @property
    def rpc_reply_handler_name(self) -> str:
        """Name of the client message handler that receives RPC replies.

        The bare id: inside a Shiny module ``session.set_message_handler``
        adds the namespace itself, and rejects a name that already has it.
        """
        return f"{self._bare_id}_rpc_reply"

    def _rpc_state(self, session: "Session") -> dict:
        st = self._recall(session, "rpc_state")
        if st is None:
            st = {"pending": {}, "seq": 0, "handler": False}
            self._remember(session, "rpc_state", st)
        return st

    async def rpc(
        self,
        session: "Session",
        method: str,
        params: dict | None = None,
        *,
        timeout: float = 10.0,
    ) -> Any:
        """Run *method* in the browser for this map and return its result.

        Methods (see ``RPC_METHODS`` in the runtime): ``getViewState``,
        ``queryFeatures``, ``exportImage``, ``hasImage`` -- wrapped by
        :meth:`get_view_state`, :meth:`get_features`, :meth:`get_image` and
        :meth:`image_loaded`.

        On Shiny >= 1.9 it can also be awaited inside a reactive effect,
        calc or render::

            @reactive.effect
            @reactive.event(input.ask)
            async def _():
                vs = await widget.get_view_state(session)

        While the effect awaits the reply the session is busy and its input
        changes queue, so prefer a :func:`shiny.reactive.extended_task` for
        slow methods such as ``exportImage``.

        On Shiny < 1.9 it must be awaited from an ``extended_task`` (or any
        coroutine outside the reactive flush)::

            @reactive.extended_task
            async def features_at_centre():
                vs = await widget.get_view_state(session)
                return await widget.get_features(session, lnglat=[vs["longitude"], vs["latitude"]])

        There, awaiting it inside a reactive effect raises ``RuntimeError``
        at once: the session loop waits for the flush, so the reply could
        never be read. Raises ``TimeoutError`` when no reply arrives within
        *timeout* seconds and ``RuntimeError`` when the browser reports an
        error.
        """
        _refuse_rpc_inside_flush(session)
        st = self._rpc_state(session)
        if not st["handler"]:
            pending = st["pending"]

            async def _on_reply(request_id: str, result: Any = None, error: Any = None) -> None:
                fut = pending.pop(request_id, None)
                if fut is None or fut.done():
                    return None  # stale: timed out, or not ours
                if error:
                    fut.set_exception(RuntimeError(str(error)))
                else:
                    fut.set_result(result)
                return None

            session.set_message_handler(self.rpc_reply_handler_name, _on_reply)
            st["handler"] = True
        st["seq"] += 1
        request_id = f"{self._bare_id}-{st['seq']}"
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        st["pending"][request_id] = fut
        try:
            # Inside the try: the send is itself an await, so a cancellation
            # can land there too.
            await session.send_custom_message("deck_request", json_safe({
                "id": self.id,
                "requestId": request_id,
                "method": method,
                "params": params or {},
            }))
            return await asyncio.wait_for(fut, timeout)
        except TimeoutError:   # asyncio.TimeoutError is this builtin on Python >= 3.11
            raise TimeoutError(
                f"{method}: no reply from the browser within {timeout}s. On Shiny "
                "< 1.9 rpc() must be awaited from a reactive.extended_task (or "
                "outside the reactive flush); see MapWidget.rpc."
            ) from None
        finally:
            # Also on cancellation: Shiny 1.9 cancels an in-progress effect
            # when its session or module scope is destroyed.
            st["pending"].pop(request_id, None)

    async def get_view_state(self, session: "Session") -> dict:
        """The map's current camera: ``{longitude, latitude, zoom, pitch,
        bearing, bounds: {sw, ne}}`` -- on demand, without waiting for a
        ``moveend``. See :meth:`rpc` for the call-site rule."""
        return await self.rpc(session, "getViewState")

    async def get_features(
        self,
        session: "Session",
        *,
        point: list[float] | None = None,
        bounds: list[list[float]] | None = None,
        lnglat: list[float] | None = None,
        layers: list[str] | None = None,
        filter_expr: list | None = None,
    ) -> list[dict]:
        """Rendered MapLibre features at a pixel *point*, pixel *bounds* or a
        *lnglat*, returned directly (compare :meth:`query_rendered_features`,
        which reports through an input). See :meth:`rpc` for the call-site
        rule."""
        params: dict = {}
        if point is not None:
            params["point"] = list(point)
        elif bounds is not None:
            params["bounds"] = [list(b) for b in bounds]
        elif lnglat is not None:
            params["lnglat"] = list(lnglat)
        if layers is not None:
            params["layers"] = list(layers)
        if filter_expr is not None:
            params["filter"] = filter_expr
        return await self.rpc(session, "queryFeatures", params)

    async def get_image(
        self,
        session: "Session",
        *,
        format: str = "png",
        quality: float = 0.92,
    ) -> bytes:
        """A screenshot of the map (basemap + deck.gl layers) as image bytes.
        See :meth:`rpc` for the call-site rule."""
        out = await self.rpc(session, "exportImage", {"format": format, "quality": quality})
        data_url = out["dataUrl"]
        return base64.b64decode(data_url.split(",", 1)[1])

    async def image_loaded(self, session: "Session", image_id: str) -> bool:
        """Whether the MapLibre style has an image named *image_id*. See
        :meth:`rpc` for the call-site rule."""
        return bool(await self.rpc(session, "hasImage", {"imageId": image_id}))

    async def partial_update(
        self,
        session: "Session",
        layers: list[dict],
    ) -> None:
        """Push sparse layer patches — only changed **layer** properties are sent.

        Each dict in *layers* must contain an ``"id"`` key matching a
        previously-sent layer.  Only the properties present in the patch
        are overwritten; all other properties (including binary-encoded
        positions) are preserved from the JS-side cache.

        New layer IDs (not in the cache) are appended.

        .. note::
           This method patches **layer** properties only.  Deck-level
           props (``effects``, ``views``, ``widgets``, ``picking_radius``,
           etc.) are not affected — use :meth:`update` for those.

        .. tip::
           **When to use:** Call ``partial_update()`` for layers whose
           data changes frequently (e.g. per simulation tick), while
           keeping static layers untouched.  Only the layers you include
           are serialised and sent over the WebSocket.

        See Also
        --------
        update : Full layer-stack replacement (use for initial load or
            when the entire landscape changes).
        patch_layer : Single-layer convenience wrapper.
        """
        # Serialise any DataFrames / GeoDataFrames in patch data fields
        # Use shallow copies so the caller's original dicts are not mutated.
        serialised = []
        for lyr in layers:
            if "data" in lyr:
                lyr = {**lyr, "data": _serialise_data(lyr["data"])}
            serialised.append(lyr)
        self._record_layer_patches(session, serialised)
        await session.send_custom_message("deck_partial_update", json_safe({
            "id": self.id,
            "layers": serialised,
        }))

    async def patch_layer(
        self,
        session: "Session",
        layer_id: str,
        **props: Any,
    ) -> None:
        """Patch a single layer's properties without resending the full stack.

        Convenience wrapper around :meth:`partial_update` for the common
        case of tweaking one layer at a time.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The ``id`` of the layer to patch (must match a previously-sent layer).
        **props
            Layer properties to overwrite, e.g. ``radiusPixels=50``,
            ``getFillColor=[255, 0, 0]``, ``visible=False``.

        Example
        -------
        ::

            await widget.patch_layer(session, "heatmap",
                                     radiusPixels=50, intensity=2.0)
        """
        await self.partial_update(session, [{"id": layer_id, **props}])

    async def trips_control(
        self,
        session: "Session",
        action: str = "pause",
    ) -> None:
        """Pause, resume, or reset a TripsLayer animation.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        action
            One of ``"pause"`` (freeze at current time), ``"resume"``
            (continue from paused time), or ``"reset"`` (restart from
            time 0).
        """
        if action not in ("pause", "resume", "reset"):
            raise ValueError(f"action must be 'pause', 'resume', or 'reset', got {action!r}")
        await session.send_custom_message("deck_trips_control", {
            "id": self.id,
            "action": action,
        })

    async def set_layer_visibility(
        self,
        session: "Session",
        visibility: dict[str, bool],
    ) -> None:
        """Toggle layer visibility without resending data.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        visibility
            Mapping of ``{layer_id: True/False}``.
        """
        self._record_visibility(session, visibility)
        await session.send_custom_message("deck_layer_visibility", {
            "id": self.id,
            "visibility": visibility,
        })

    async def set_controller(
        self,
        session: "Session",
        options: bool | dict,
    ) -> None:
        """Configure map controller behaviour.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        options
            ``True`` enables all map interaction, ``False`` disables it,
            and a dict disables only the options set to ``False`` (see the
            ``controller`` constructor argument for the keys).
        """
        # Per session, like the style and tooltip, so exports match what
        # this session's map does.
        self._remember(session, "controller", options)
        await session.send_custom_message("deck_set_controller", {
            "id": self.id,
            "controller": options,
        })

    async def set_widget_theme(
        self,
        session: "Session",
        theme: str | dict | None,
        dark_theme: str | dict | None = None,
    ) -> None:
        """Change the deck.gl widget theme (light mode, and dark mode).

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        theme
            ``"light"``, ``"dark"``, ``"light-glass"``, ``"dark-glass"``, a
            dict of CSS variables, or ``None`` for deck.gl's stylesheet.
        dark_theme
            The theme while the map is in dark mode; ``None`` uses the
            package's own dark widget colours.
        """
        _check_widget_theme("theme", theme)
        _check_widget_theme("dark_theme", dark_theme)
        self._remember(session, "widget_theme", theme)
        self._remember(session, "dark_widget_theme", dark_theme)
        await session.send_custom_message("deck_set_widget_theme", {
            "id": self.id,
            "theme": theme,
            "darkTheme": dark_theme,
        })

    async def set_dark_mode(self, session: "Session", dark: bool) -> None:
        """Switch this map to dark (or light) mode from the server.

        With a ``dark_style`` the basemap swaps (recorded per session, so
        :meth:`current_style` and exports follow); with or without one the
        deck.gl widgets and the legend turn dark. Typical use with
        ``ui.input_dark_mode(id="mode")`` and ``follow_dark_mode=False``::

            @reactive.effect
            async def _theme():
                await widget.set_dark_mode(session, input.mode() == "dark")
        """
        dark = bool(dark)
        self._sync_browser(session)        # what the browser said before this call is history
        self._record_dark_mode(session, dark)
        await session.send_custom_message("deck_set_dark_mode", {
            "id": self.id,
            "dark": dark,
        })

    def _record_dark_mode(self, session: Session, dark: bool) -> None:
        self._remember(session, "_dark", dark)
        if self.dark_style:
            # Back to the style this session chose with set_style(), not the
            # constructed one.
            style = (self._session_value(session, "_dark_choice", self.dark_style) if dark
                     else self._session_value(session, "_light_choice", self.style))
            try:
                self._session_styles[session] = style
            except TypeError:
                pass

    def _sync_dark_mode(self, session: Session | None) -> None:
        """Take over a light/dark switch the browser made by itself.

        The map follows the page's theme without asking the server and reports
        it through :attr:`dark_mode_input_id`. Each report counts once, so a
        later :meth:`set_dark_mode` is not undone by an older one.
        """
        inputs = getattr(session, "input", None)
        if inputs is None:
            return
        try:
            # Isolated: asking for the style must not make the caller depend on it.
            with reactive.isolate():
                value = inputs[self.dark_mode_input_id]
                report = value() if value.is_set() else None
        except (TypeError, KeyError, AttributeError):   # a stand-in session
            return
        if not isinstance(report, dict) or report is self._session_value(session, "_dark_report", None):
            return
        self._remember(session, "_dark_report", report)
        self._record_dark_mode(session, bool(report.get("dark")))

    def _sync_style_error(self, session: Session | None) -> None:
        """Take over a ``set_style(diff=True)`` the browser could not apply.

        The old basemap is still on the map then, and the report names it
        (``kept``): it is the style in force again, also for the mode it was
        chosen for. Each report counts once, so it does not undo a later
        request. A failed full load leaves no basemap and changes nothing.
        """
        inputs = getattr(session, "input", None)
        if inputs is None:
            return
        try:
            with reactive.isolate():
                value = inputs[self.style_error_input_id]
                report = value() if value.is_set() else None
        except (TypeError, KeyError, AttributeError):   # a stand-in session
            return
        if not isinstance(report, dict) or report is self._session_value(session, "_style_report", None):
            return
        self._remember(session, "_style_report", report)
        failed, kept = report.get("style"), report.get("kept")
        # Only back to a basemap this session was sent: exports and bookmarks
        # carry the style on to other readers.
        if not (isinstance(failed, str) and isinstance(kept, str) and kept in self._styles_sent(session)):
            return
        # The report names the mode the style was chosen for; the session may
        # be in the other one by now, with the same URL chosen there.
        for_dark = bool(report.get("dark")) and bool(self.dark_style)
        choice = "_dark_choice" if for_dark else "_light_choice"
        if self._session_value(session, choice, None) == failed:
            self._remember(session, choice, kept)
        in_dark = bool(self._session_value(session, "_dark", False)) and bool(self.dark_style)
        try:
            if in_dark == for_dark and self._session_styles.get(session) == failed:
                self._session_styles[session] = kept
        except TypeError:
            pass

    def _styles_sent(self, session: Session, style: Any = None) -> set:
        """The URLs of the basemaps *session* may show; *style* is added to them."""
        # Not under this method's name: for a session that cannot be weakly
        # referenced, _remember() sets an attribute of the widget.
        sent = list(self._session_value(session, "_sent_styles", ()))
        if isinstance(style, str):
            # The last few will do: a failed diff goes back to a recent one.
            sent = [s for s in sent if s != style][-31:] + [style]
            self._remember(session, "_sent_styles", sent)
        # A basemap given as a dict has no name a report could go back to.
        return {s for s in (self.style, self.dark_style, *sent) if isinstance(s, str)}

    def _sync_browser(self, session: Session | None) -> None:
        """What the browser did by itself since the server last looked."""
        self._sync_style_error(session)
        self._sync_dark_mode(session)

    async def set_cooperative_gestures(
        self,
        session: "Session",
        enabled: bool,
    ) -> None:
        """Toggle cooperative gestures on the map.

        When cooperative gestures are enabled, the user must hold **Ctrl**
        (or **⌘** on macOS) while scrolling to zoom, and two-finger drag
        is required on touch devices.  This is useful when the map is
        embedded in a scrollable page.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        enabled
            ``True`` to enable cooperative gestures, ``False`` to disable.
        """
        self._remember(session, "cooperative_gestures", enabled)
        await session.send_custom_message("deck_set_cooperative_gestures", {
            "id": self.id,
            "enabled": enabled,
        })

    async def set_widgets(
        self,
        session: "Session",
        widgets: list[dict],
    ) -> None:
        """Update the deck.gl widget set without resending layers.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        widgets
            List of widget dicts (use the ``*_widget()`` helpers).
        """
        self._record_widgets(session, widgets)
        await session.send_custom_message("deck_set_widgets", {
            "id": self.id,
            "widgets": widgets,
        })

    @staticmethod
    def _build_view_state(
        longitude: float,
        latitude: float,
        zoom: float | None = None,
        pitch: float | None = None,
        bearing: float | None = None,
    ) -> dict:
        """Build a partial view-state dict, omitting ``None`` values."""
        vs: dict = {"longitude": longitude, "latitude": latitude}
        if zoom is not None:
            vs["zoom"] = zoom
        if pitch is not None:
            vs["pitch"] = pitch
        if bearing is not None:
            vs["bearing"] = bearing
        return vs

    async def fly_to(
        self,
        session: "Session",
        longitude: float,
        latitude: float,
        zoom: float | None = None,
        pitch: float | None = None,
        bearing: float | None = None,
        speed: float = 1.2,
        duration: int | str = "auto",
    ) -> None:
        """Smooth fly-to camera transition using MapLibre ``flyTo``.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        longitude
            Target longitude.
        latitude
            Target latitude.
        zoom
            Target zoom level (optional).
        pitch
            Target pitch in degrees (optional).
        bearing
            Target bearing in degrees (optional).
        speed
            Fly speed multiplier (default ``1.2``).
        duration
            Duration in ms, or ``"auto"`` for MapLibre-calculated duration.
        """
        await session.send_custom_message("deck_fly_to", {
            "id": self.id,
            "viewState": self._build_view_state(longitude, latitude, zoom, pitch, bearing),
            "speed": speed,
            "duration": duration,
        })

    async def ease_to(
        self,
        session: "Session",
        longitude: float,
        latitude: float,
        zoom: float | None = None,
        pitch: float | None = None,
        bearing: float | None = None,
        duration: int = 1000,
    ) -> None:
        """Smooth ease-to camera transition using MapLibre ``easeTo``.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        longitude
            Target longitude.
        latitude
            Target latitude.
        zoom
            Target zoom level (optional).
        pitch
            Target pitch in degrees (optional).
        bearing
            Target bearing in degrees (optional).
        duration
            Duration in milliseconds (default ``1000``).
        """
        await session.send_custom_message("deck_ease_to", {
            "id": self.id,
            "viewState": self._build_view_state(longitude, latitude, zoom, pitch, bearing),
            "duration": duration,
        })

    async def add_drag_marker(
        self,
        session: "Session",
        longitude: float | None = None,
        latitude: float | None = None,
    ) -> None:
        """Place a draggable marker on the map.

        When the user finishes dragging, the new ``[lng, lat]`` is sent to
        ``input[widget.drag_input_id]()``.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        longitude
            Initial longitude (defaults to the centre of the current view).
        latitude
            Initial latitude (defaults to the centre of the current view).
        """
        await session.send_custom_message("deck_add_drag_marker", {
            "id": self.id,
            "longitude": longitude,
            "latitude": latitude,
        })

    async def set_style(
        self,
        session: "Session",
        style: str,
        *,
        diff: bool = False,
    ) -> None:
        """Change the basemap style dynamically.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        style
            URL of the new map style JSON (e.g. a CARTO or MapLibre style).
        diff
            When ``True``, MapLibre computes a diff between the current
            and new style and only applies the changes.  This preserves
            existing sources and layers that are unchanged.  Default
            ``False`` (full style replacement).

        A style that cannot be loaded is reported through
        :attr:`style_error_input_id`. Native layers and controls sent after
        it wait until another style loads; with ``diff=True`` the old basemap
        stays, they are added to that, and it is the style in force again.
        """
        self._sync_browser(session)        # a failure reported before this call is history
        try:
            self._session_styles[session] = style
        except TypeError:
            # Session object is not weak-referenceable; fall back to the
            # shared default rather than losing the change entirely.
            self.style = style
        # The style a later set_dark_mode() switches back to (the client does
        # the same): the dark one while this session is dark, else the light one.
        dark = bool(self._session_value(session, "_dark", False))
        self._remember(session, "_dark_choice" if dark and self.dark_style else "_light_choice",
                       style)
        self._styles_sent(session, style)
        await session.send_custom_message("deck_set_style", {
            "id": self.id,
            "style": style,
            "diff": diff,
        })

    def current_style(self, session: "Session | None" = None) -> str:
        """The basemap style in force for *session*.

        Falls back to the style the widget was constructed with when the
        session has not changed it (or when no session is given). Follows
        the switches between light and dark that the browser makes. After a
        failed ``set_style(diff=True)`` it is the old style again, which is
        still on the map; after a failed full load it stays the style asked
        for (see :attr:`style_error_input_id`).
        """
        if session is not None:
            self._sync_browser(session)
            try:
                return self._session_styles.get(session, self.style)
            except TypeError:
                pass
        return self.style

    def _forget(self, session: "Session") -> None:
        """Drop everything recorded for *session* (its scope was destroyed)."""
        for store in (self._session_state, self._session_styles):
            try:
                store.pop(session, None)
            except TypeError:
                pass

    def _remember(self, session: "Session", name: str, value: Any) -> None:
        """Record a run-time setting against *session*, not the shared widget."""
        try:
            state = self._session_state.setdefault(session, {})
            state[name] = value
            # Free the state when the session or module scope is destroyed
            # (Shiny >= 1.6.1); a destroyed module would otherwise keep its
            # layer snapshot until the root session ends.
            on_destroy = getattr(session, "on_destroy", None)
            if on_destroy is not None and not state.get("_destroy_hooked"):
                state["_destroy_hooked"] = True
                on_destroy(lambda: self._forget(session))
        except TypeError:
            # Session object is not weak-referenceable; fall back to the
            # shared attribute rather than losing the change entirely.
            setattr(self, name, value)

    def _session_value(self, session: "Session | None", name: str, default: Any) -> Any:
        """A run-time value *session* recorded with :meth:`_remember`, else *default*."""
        if session is not None:
            try:
                state = self._session_state.get(session)
            except TypeError:
                state = None
            if state is not None and name in state:
                return state[name]
        return default

    def _recall(self, session: "Session | None", name: str) -> Any:
        """A setting as *session* last set it, else the constructed value."""
        if session is not None:
            try:
                state = self._session_state.get(session)
            except TypeError:
                state = None
            if state is not None and name in state:
                return state[name]
        return getattr(self, name)

    def current_tooltip(self, session: "Session | None" = None) -> dict | None:
        """The tooltip configuration in force for *session*."""
        return self._recall(session, "tooltip")

    async def update_tooltip(
        self,
        session: "Session",
        tooltip: dict | None = None,
    ) -> None:
        """Update the tooltip configuration dynamically.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        tooltip
            New tooltip configuration dict (same format as the constructor's
            ``tooltip`` parameter), or ``None`` to disable tooltips.
        """
        _validate_tooltip(tooltip)
        self._remember(session, "tooltip", tooltip)
        await session.send_custom_message("deck_update_tooltip", {
            "id": self.id,
            "tooltip": tooltip,
        })

    async def set_animation(
        self,
        session: "Session",
        layer_id: str,
        enabled: bool = True,
    ) -> None:
        """Start or stop a client-side property animation.

        Targets a layer whose properties include :func:`animate_prop`
        markers.  Stopping freezes the animated value at its current
        position; restarting resumes from where it stopped.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The ``id`` of the layer containing animated properties.
        enabled
            ``True`` to start/resume, ``False`` to freeze.
        """
        await session.send_custom_message("deck_set_animation", {
            "id": self.id,
            "layerId": layer_id,
            "enabled": enabled,
        })

    # -- Controls (v0.2.0) ---------------------------------------------------

    async def add_control(
        self,
        session: "Session",
        control_type: str,
        position: str = "top-right",
        *,
        options: dict | None = None,
    ) -> None:
        """Add a MapLibre control to the map.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        control_type
            One of: ``"navigation"``, ``"scale"``, ``"fullscreen"``,
            ``"geolocate"``, ``"globe"``, ``"terrain"``, ``"attribution"``,
            ``"legend"``, ``"opacity"``.
        position
            Corner position: ``"top-left"``, ``"top-right"`` (default),
            ``"bottom-left"``, ``"bottom-right"``.
        options
            Optional dict of control-specific options, e.g.
            ``{"maxWidth": 200, "unit": "metric"}`` for ScaleControl,
            ``{"source": "terrain-dem", "exaggeration": 1.5}`` for TerrainControl.
        """
        _validate_choice(control_type, CONTROL_TYPES, "control type", _CONTROL_TYPES_SORTED)
        _validate_choice(position, CONTROL_POSITIONS, "position", _CONTROL_POSITIONS_SORTED)
        self._record_control(session, control_type, {
            "type": control_type, "position": position, "options": options or {},
        })
        await session.send_custom_message("deck_add_control", {
            "id": self.id,
            "controlType": control_type,
            "position": position,
            "options": options or {},
        })

    async def remove_control(
        self,
        session: "Session",
        control_type: str,
    ) -> None:
        """Remove a previously added MapLibre control.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        control_type
            The control type string to remove (e.g. ``"scale"``).
        """
        self._record_control(session, control_type, None)
        await session.send_custom_message("deck_remove_control", {
            "id": self.id,
            "controlType": control_type,
        })

    async def set_controls(
        self,
        session: "Session",
        controls: list[dict],
    ) -> None:
        """Replace **all** MapLibre controls on the map at once.

        Existing controls are removed before the new set is applied.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        controls
            A list of control dicts, each containing ``type``,
            ``position`` (default ``"top-right"``), and ``options``
            (default ``{}``).  Use the ``*_control()`` helpers or
            build dicts manually.

        Examples
        --------
        ::

            await widget.set_controls(session, [
                {"type": "navigation", "position": "top-right"},
                legend_control(show_default=True),
                geolocate_control(),
            ])
        """
        payload_controls = []
        for ctrl in controls:
            ct = ctrl.get("type", "")
            _validate_choice(ct, CONTROL_TYPES, "control type", _CONTROL_TYPES_SORTED)
            pos = ctrl.get("position", "top-right")
            _validate_choice(pos, CONTROL_POSITIONS, "control position", _CONTROL_POSITIONS_SORTED)
            payload_controls.append({
                "type": ct,
                "position": pos,
                "options": ctrl.get("options", {}),
            })
        first: dict[str, dict] = {}
        for ctrl in payload_controls:           # the client mounts one of each type
            first.setdefault(ctrl["type"], ctrl)
        self._remember(session, "controls", copy.deepcopy(list(first.values())))
        self._remember(session, "_default_controls", False)
        await session.send_custom_message("deck_set_controls", {
            "id": self.id,
            "controls": payload_controls,
        })

    # -- Bounds & Navigation (v0.2.0) ----------------------------------------

    async def fit_bounds(
        self,
        session: "Session",
        bounds: list[list[float]],
        *,
        padding: int | dict[str, int] = 50,
        max_zoom: float | None = None,
        duration: int = 0,
    ) -> None:
        """Fly/jump the map to fit the given bounds.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        bounds
            ``[[sw_lng, sw_lat], [ne_lng, ne_lat]]`` in WGS 84.
            Example: ``[[10.0, 54.0], [30.0, 66.0]]`` for the Baltic Sea.
        padding
            Pixels of padding around the bounds. Can be an ``int`` (uniform)
            or a dict ``{"top": 10, "bottom": 10, "left": 10, "right": 10}``.
        max_zoom
            Maximum zoom level to use (prevents over-zooming on small areas).
        duration
            Animation duration in milliseconds. ``0`` (default) = instant.
        """
        payload: dict = {
            "id": self.id,
            "bounds": bounds,
            "padding": padding,
        }
        if max_zoom is not None:
            payload["maxZoom"] = max_zoom
        if duration > 0:
            payload["duration"] = duration
        await session.send_custom_message("deck_fit_bounds", payload)

    @staticmethod
    def compute_bounds(geojson: dict) -> list[list[float]]:
        """Compute ``[[sw_lng, sw_lat], [ne_lng, ne_lat]]`` from GeoJSON.

        Parameters
        ----------
        geojson
            A GeoJSON ``FeatureCollection``, ``Feature``, or geometry dict.

        Returns
        -------
        list[list[float]]
            ``[[min_lng, min_lat], [max_lng, max_lat]]``.
            Returns ``[[-180, -90], [180, 90]]`` if no coordinates found.
        """
        coords: list[list[float]] = []

        def _extract(geom: dict) -> None:
            gtype = geom.get("type", "")
            if gtype == "Point":
                coords.append(geom["coordinates"][:2])
            elif gtype in ("MultiPoint", "LineString"):
                coords.extend(c[:2] for c in geom["coordinates"])
            elif gtype in ("MultiLineString", "Polygon"):
                for ring in geom["coordinates"]:
                    coords.extend(c[:2] for c in ring)
            elif gtype == "MultiPolygon":
                for poly in geom["coordinates"]:
                    for ring in poly:
                        coords.extend(c[:2] for c in ring)
            elif gtype == "GeometryCollection":
                for g in geom.get("geometries", []):
                    _extract(g)

        if geojson.get("type") == "FeatureCollection":
            for f in geojson.get("features", []):
                if f.get("geometry"):
                    _extract(f["geometry"])
        elif geojson.get("type") == "Feature":
            if geojson.get("geometry"):
                _extract(geojson["geometry"])
        elif geojson.get("type"):
            _extract(geojson)

        if not coords:
            return [[-180, -90], [180, 90]]

        lngs = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        return [[min(lngs), min(lats)], [max(lngs), max(lats)]]

    # -- Native MapLibre Sources & Layers (v0.3.0) ----------------------------

    async def add_source(
        self,
        session: "Session",
        source_id: str,
        source_spec: dict,
    ) -> None:
        """Add a native MapLibre source.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            Unique source identifier.
        source_spec
            MapLibre source specification dict. Must include ``"type"``
            (``"geojson"``, ``"raster"``, ``"vector"``, ``"raster-dem"``,
            ``"image"``).
        """
        await session.send_custom_message("deck_add_source", json_safe({
            "id": self.id,
            "sourceId": source_id,
            "spec": source_spec,
        }))

    async def add_maplibre_layer(
        self,
        session: "Session",
        layer_spec: dict,
        *,
        before_id: str | None = None,
    ) -> None:
        """Add a native MapLibre rendering layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_spec
            MapLibre layer specification dict with at minimum ``"id"``,
            ``"type"``, and ``"source"``.
        before_id
            Insert this layer before the given layer ID in the stack.
            ``None`` adds on top of all MapLibre layers.
        """
        payload: dict = {
            "id": self.id,
            "layerSpec": layer_spec,
        }
        if before_id is not None:
            payload["beforeId"] = before_id
        await session.send_custom_message("deck_add_maplibre_layer", payload)

    async def remove_maplibre_layer(
        self,
        session: "Session",
        layer_id: str,
    ) -> None:
        """Remove a native MapLibre layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The ``id`` of the MapLibre layer to remove.
        """
        await session.send_custom_message("deck_remove_maplibre_layer", {
            "id": self.id,
            "layerId": layer_id,
        })

    async def remove_source(
        self,
        session: "Session",
        source_id: str,
    ) -> None:
        """Remove a native MapLibre source.

        All layers using this source must be removed first.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            The source identifier to remove.
        """
        await session.send_custom_message("deck_remove_source", {
            "id": self.id,
            "sourceId": source_id,
        })

    async def set_source_data(
        self,
        session: "Session",
        source_id: str,
        data: dict | str,
    ) -> None:
        """Update the data of an existing GeoJSON source.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            The source identifier (must be a GeoJSON source).
        data
            New GeoJSON dict or URL string.
        """
        serialised = _serialise_data(data)
        await session.send_custom_message("deck_set_source_data", json_safe({
            "id": self.id,
            "sourceId": source_id,
            "data": serialised,
        }))

    # -- Cluster Layers (v1.0.0) ----------------------------------------------

    async def add_cluster_layer(
        self,
        session: "Session",
        source_id: str,
        data: dict | str | list,
        *,
        cluster_radius: int = 50,
        cluster_max_zoom: int = 14,
        cluster_color: str = "#51bbd6",
        cluster_stroke_color: str = "#ffffff",
        cluster_stroke_width: int = 1,
        cluster_text_color: str = "#ffffff",
        cluster_text_size: int = 12,
        point_color: str = "#11b4da",
        point_radius: int = 5,
        point_stroke_color: str = "#ffffff",
        point_stroke_width: int = 1,
        size_steps: list | None = None,
        cluster_properties: dict | None = None,
    ) -> None:
        """Add clustered GeoJSON points with click-to-zoom.

        Creates a GeoJSON source with ``cluster: true`` plus three MapLibre
        layers (cluster circles, count labels, and unclustered points).
        Clicking a cluster zooms in to expand it.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            Unique source identifier.  Three layers will be created:
            ``{source_id}-clusters``, ``{source_id}-count``, and
            ``{source_id}-unclustered``.
        data
            GeoJSON ``FeatureCollection`` (dict), URL string, or list of
            ``[lon, lat]`` pairs (auto-wrapped into a FeatureCollection).
        cluster_radius
            Pixel radius within which points are merged.
        cluster_max_zoom
            Maximum zoom level at which clusters are generated.
        cluster_color
            Fill color for cluster circles.
        cluster_stroke_color
            Stroke color for cluster circles.
        cluster_stroke_width
            Stroke width for cluster circles.
        cluster_text_color
            Color for cluster count labels.
        cluster_text_size
            Font size for cluster count labels.
        point_color
            Fill color for unclustered point circles.
        point_radius
            Radius for unclustered point circles.
        point_stroke_color
            Stroke color for unclustered point circles.
        point_stroke_width
            Stroke width for unclustered point circles.
        size_steps
            List of ``[count_threshold, circle_radius]`` pairs for
            interpolating cluster circle size.  Defaults to
            ``[[0, 18], [100, 24], [750, 32]]``.
        cluster_properties
            MapLibre ``clusterProperties`` for aggregate computations.
        """
        # Auto-wrap a list of [lon, lat] into a GeoJSON FeatureCollection
        if isinstance(data, list) and data and isinstance(data[0], (list, tuple)):
            data = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": pt[:2]},
                        "properties": pt[2] if len(pt) > 2 and isinstance(pt[2], dict) else {},
                    }
                    for pt in data
                ],
            }

        serialised = _serialise_data(data)

        options: dict = {
            "clusterRadius": cluster_radius,
            "clusterMaxZoom": cluster_max_zoom,
            "clusterColor": cluster_color,
            "clusterStrokeColor": cluster_stroke_color,
            "clusterStrokeWidth": cluster_stroke_width,
            "clusterTextColor": cluster_text_color,
            "clusterTextSize": cluster_text_size,
            "pointColor": point_color,
            "pointRadius": point_radius,
            "pointStrokeColor": point_stroke_color,
            "pointStrokeWidth": point_stroke_width,
        }
        if size_steps is not None:
            options["sizeSteps"] = size_steps
        if cluster_properties is not None:
            options["clusterProperties"] = cluster_properties

        await session.send_custom_message("deck_add_cluster_layer", json_safe({
            "id": self.id,
            "sourceId": source_id,
            "data": serialised,
            "options": options,
        }))

    async def remove_cluster_layer(
        self,
        session: "Session",
        source_id: str,
    ) -> None:
        """Remove a cluster layer group created by :meth:`add_cluster_layer`.

        Removes the three MapLibre layers (``-clusters``, ``-count``,
        ``-unclustered``) and the underlying GeoJSON source.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            The source identifier used in :meth:`add_cluster_layer`.
        """
        await session.send_custom_message("deck_remove_cluster_layer", {
            "id": self.id,
            "sourceId": source_id,
        })

    # -- Custom Images / Icons ------------------------------------------------

    async def add_image(
        self,
        session: "Session",
        image_id: str,
        url: str,
        *,
        pixel_ratio: float = 1,
        sdf: bool = False,
    ) -> None:
        """Load an image into the map for use with symbol layers.

        The image is fetched by the browser from *url* and registered under
        *image_id*.  Once loaded it can be referenced by a ``symbol`` layer's
        ``layout["icon-image"]`` property.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        image_id
            Unique name to register the image under.
        url
            HTTP(S) URL or data-URI of the image (PNG, JPEG, WebP, SVG).
        pixel_ratio
            Device pixel ratio for retina displays (default ``1``).
        sdf
            If ``True`` the image is treated as a signed-distance-field icon
            that can be recolored at runtime with ``icon-color`` paint
            property.
        """
        await session.send_custom_message("deck_add_image", {
            "id": self.id,
            "imageId": image_id,
            "url": url,
            "pixelRatio": pixel_ratio,
            "sdf": sdf,
        })

    async def remove_image(
        self,
        session: "Session",
        image_id: str,
    ) -> None:
        """Remove a previously loaded image from the map style.

        Any symbol layer still referencing this image will lose its icon.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        image_id
            The image name passed to :meth:`add_image`.
        """
        await session.send_custom_message("deck_remove_image", {
            "id": self.id,
            "imageId": image_id,
        })

    async def has_image(
        self,
        session: "Session",
        image_id: str,
    ) -> None:
        """Check whether *image_id* is loaded and report back via input.

        The result is delivered asynchronously through
        ``input[widget.has_image_input_id]()`` as
        ``{"imageId": str, "exists": bool}``.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        image_id
            The image name to check.
        """
        await session.send_custom_message("deck_has_image", {
            "id": self.id,
            "imageId": image_id,
        })

    # -- Runtime Style Mutation (v0.3.0) --------------------------------------

    async def set_paint_property(
        self,
        session: "Session",
        layer_id: str,
        name: str,
        value: Any,
    ) -> None:
        """Set a paint property on a native MapLibre layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The MapLibre layer id.
        name
            Paint property name (e.g. ``"fill-opacity"``, ``"line-color"``).
        value
            New value (number, string, array, or MapLibre expression).
        """
        await session.send_custom_message("deck_set_paint_property", {
            "id": self.id,
            "layerId": layer_id,
            "name": name,
            "value": value,
        })

    async def set_layout_property(
        self,
        session: "Session",
        layer_id: str,
        name: str,
        value: Any,
    ) -> None:
        """Set a layout property on a native MapLibre layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The MapLibre layer id.
        name
            Layout property name (e.g. ``"visibility"``).
        value
            New value (e.g. ``"visible"`` or ``"none"``).
        """
        await session.send_custom_message("deck_set_layout_property", {
            "id": self.id,
            "layerId": layer_id,
            "name": name,
            "value": value,
        })

    async def set_filter(
        self,
        session: "Session",
        layer_id: str,
        filter_expr: list | None = None,
    ) -> None:
        """Set a data-driven filter on a native MapLibre layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The MapLibre layer id.
        filter_expr
            A MapLibre filter expression, e.g.
            ``[">=", ["get", "depth"], 100]``. Pass ``None`` to clear.
        """
        await session.send_custom_message("deck_set_filter", {
            "id": self.id,
            "layerId": layer_id,
            "filter": filter_expr,
        })

    # -- Globe Projection (v0.4.0) -------------------------------------------

    async def set_projection(
        self,
        session: "Session",
        projection: str = "mercator",
    ) -> None:
        """Set the map projection.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        projection
            ``"mercator"`` (default flat map) or ``"globe"`` (3D sphere).
            Requires MapLibre GL JS v4+.
        """
        if projection not in ("mercator", "globe"):
            raise ValueError(
                f"Unknown projection {projection!r}. Use 'mercator' or 'globe'."
            )
        await session.send_custom_message("deck_set_projection", {
            "id": self.id,
            "projection": projection,
        })

    # -- 3D Terrain & Sky (v0.4.0) -------------------------------------------

    async def set_terrain(
        self,
        session: "Session",
        source: str | None = None,
        exaggeration: float = 1.0,
    ) -> None:
        """Enable or disable 3D terrain rendering.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source
            The id of a ``raster-dem`` source previously added via
            ``add_source()``. Pass ``None`` to disable terrain.
        exaggeration
            Vertical exaggeration factor (default 1.0 = real scale).
        """
        terrain = None
        if source is not None:
            terrain = {"source": source, "exaggeration": exaggeration}
        await session.send_custom_message("deck_set_terrain", {
            "id": self.id,
            "terrain": terrain,
        })

    async def set_sky(
        self,
        session: "Session",
        sky: dict | None = None,
    ) -> None:
        """Set the sky/atmosphere properties (works best with terrain).

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        sky
            Sky specification dict. Pass ``None`` to reset to default.
        """
        await session.send_custom_message("deck_set_sky", {
            "id": self.id,
            "sky": sky,
        })

    # -- Native Popups (v0.4.0) ----------------------------------------------

    async def add_popup(
        self,
        session: "Session",
        layer_id: str,
        template: str,
        *,
        close_button: bool = True,
        close_on_click: bool = True,
        max_width: str = "300px",
        anchor: str | None = None,
    ) -> None:
        """Attach a click popup to a native MapLibre layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The MapLibre layer id to attach the popup to.
        template
            HTML template string with ``{property}`` placeholders.
        close_button
            Show a close button (default True).
        close_on_click
            Close when clicking elsewhere on the map (default True).
        max_width
            CSS max-width of the popup container (default ``"300px"``).
        anchor
            Popup anchor position relative to the coordinate, or ``None``.
        """
        payload: dict = {
            "id": self.id,
            "layerId": layer_id,
            "template": template,
            "closeButton": close_button,
            "closeOnClick": close_on_click,
            "maxWidth": max_width,
        }
        if anchor is not None:
            payload["anchor"] = anchor
        await session.send_custom_message("deck_add_popup", payload)

    async def remove_popup(
        self,
        session: "Session",
        layer_id: str,
    ) -> None:
        """Remove a previously attached popup handler from a native layer.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        layer_id
            The MapLibre layer id whose popup handler should be removed.
        """
        await session.send_custom_message("deck_remove_popup", {
            "id": self.id,
            "layerId": layer_id,
        })

    @property
    def feature_click_input_id(self) -> str:
        """Shiny input for native layer feature clicks (with popup).

        Returns ``{layerId, properties, longitude, latitude}``.
        """
        return f"{self._bare_id}_feature_click"

    # -- Spatial Queries (v0.4.0) ---------------------------------------------

    async def query_rendered_features(
        self,
        session: "Session",
        *,
        point: list[float] | None = None,
        bounds: list[list[float]] | None = None,
        layers: list[str] | None = None,
        filter_expr: list | None = None,
        request_id: str = "default",
    ) -> None:
        """Query visible features at a point or within a bounding box.

        The result is delivered asynchronously as a Shiny input
        ``input.{id}_query_result()``.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        point
            ``[x, y]`` pixel coordinates on the map canvas.
        bounds
            ``[[x1, y1], [x2, y2]]`` pixel bounding box.
        layers
            Optional list of layer ids to restrict the query.
        filter_expr
            Optional MapLibre filter expression.
        request_id
            Identifier included in the result for request matching.
        """
        payload: dict = {
            "id": self.id,
            "requestId": request_id,
        }
        if point is not None:
            payload["point"] = point
        elif bounds is not None:
            payload["bounds"] = bounds
        if layers is not None:
            payload["layers"] = layers
        if filter_expr is not None:
            payload["filter"] = filter_expr
        await session.send_custom_message("deck_query_features", payload)

    async def query_at_lnglat(
        self,
        session: "Session",
        longitude: float,
        latitude: float,
        *,
        layers: list[str] | None = None,
        request_id: str = "default",
    ) -> None:
        """Query features at a geographic coordinate.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        longitude, latitude
            Geographic coordinates (WGS 84).
        layers
            Optional list of layer ids to restrict the query.
        request_id
            Identifier included in the result for request matching.
        """
        msg: dict[str, Any] = {
            "id": self.id,
            "longitude": longitude,
            "latitude": latitude,
            "requestId": request_id,
        }
        if layers is not None:
            msg["layers"] = layers
        await session.send_custom_message("deck_query_at_lnglat", msg)

    @property
    def query_result_input_id(self) -> str:
        """Shiny input for spatial query results.

        Returns ``{requestId: str, features: [GeoJSON features]}``.
        """
        return f"{self._bare_id}_query_result"

    # -- Multiple Markers (v0.4.0) --------------------------------------------

    async def add_marker(
        self,
        session: "Session",
        marker_id: str,
        longitude: float,
        latitude: float,
        *,
        color: str = "#3FB1CE",
        draggable: bool = False,
        popup_html: str | None = None,
    ) -> None:
        """Add a named marker to the map.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        marker_id
            Unique identifier for this marker.
        longitude, latitude
            Marker position in WGS 84.
        color
            CSS color string for the default marker pin.
        draggable
            Whether the marker can be dragged by the user.
        popup_html
            HTML content for a popup shown when the marker is clicked.
            The JS client strips ``<script>`` tags and ``on*`` event
            handlers, but callers should still avoid interpolating
            untrusted user input directly into this string.
        """
        await session.send_custom_message("deck_add_marker", {
            "id": self.id,
            "markerId": marker_id,
            "longitude": longitude,
            "latitude": latitude,
            "color": color,
            "draggable": draggable,
            "popupHtml": popup_html,
        })

    async def remove_marker(
        self,
        session: "Session",
        marker_id: str,
    ) -> None:
        """Remove a named marker from the map.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        marker_id
            The marker identifier to remove.
        """
        await session.send_custom_message("deck_remove_marker", {
            "id": self.id,
            "markerId": marker_id,
        })

    async def clear_markers(
        self,
        session: "Session",
    ) -> None:
        """Remove all named markers from the map."""
        await session.send_custom_message("deck_clear_markers", {
            "id": self.id,
        })

    @property
    def marker_click_input_id(self) -> str:
        """Shiny input for named marker click events.

        Returns ``{markerId, longitude, latitude}``.
        """
        return f"{self._bare_id}_marker_click"

    @property
    def marker_drag_input_id(self) -> str:
        """Shiny input for named marker drag-end events.

        Returns ``{markerId, longitude, latitude}``.
        """
        return f"{self._bare_id}_marker_drag"

    # -- Drawing Tools (v0.5.0) -----------------------------------------------

    async def enable_draw(
        self,
        session: "Session",
        *,
        modes: list[str] | None = None,
        controls: dict[str, bool] | None = None,
        default_mode: str = "simple_select",
    ) -> None:
        """Enable drawing tools on the map.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        modes
            Which drawing modes to enable. Defaults to all:
            ``["draw_point", "draw_line_string", "draw_polygon"]``.
        controls
            Override individual control visibility.
        default_mode
            Initial mode: ``"simple_select"``, ``"draw_point"``,
            ``"draw_line_string"`` or ``"draw_polygon"``. ``"direct_select"``
            edits one existing feature, so it cannot be the initial mode; it
            warns and starts in ``"simple_select"``.
        """
        if default_mode == "direct_select":
            warnings.warn(
                "enable_draw(default_mode='direct_select') is not possible: that "
                "mode needs a drawn feature to edit. Starting in 'simple_select'.",
                UserWarning, stacklevel=2,
            )
            default_mode = "simple_select"
        payload: dict = {
            "id": self.id,
            "defaultMode": default_mode,
        }
        if modes is not None:
            payload["modes"] = modes
        if controls is not None:
            payload["controls"] = controls
        await session.send_custom_message("deck_enable_draw", payload)

    async def disable_draw(
        self,
        session: "Session",
    ) -> None:
        """Remove drawing tools from the map."""
        await session.send_custom_message("deck_disable_draw", {
            "id": self.id,
        })

    async def get_drawn_features(
        self,
        session: "Session",
    ) -> None:
        """Request the current set of drawn features.

        Result is delivered as ``input.{id}_drawn_features()``.
        """
        await session.send_custom_message("deck_get_drawn_features", {
            "id": self.id,
        })

    async def delete_drawn_features(
        self,
        session: "Session",
        feature_ids: list[str] | None = None,
    ) -> None:
        """Delete drawn features.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        feature_ids
            List of feature IDs to delete. If ``None``, deletes all.
        """
        await session.send_custom_message("deck_delete_drawn", {
            "id": self.id,
            "featureIds": feature_ids,
        })

    @property
    def drawn_features_input_id(self) -> str:
        """Shiny input for drawn GeoJSON features."""
        return f"{self._bare_id}_drawn_features"

    @property
    def draw_mode_input_id(self) -> str:
        """Shiny input for the current drawing mode."""
        return f"{self._bare_id}_draw_mode"

    # -- GeoPandas Integration (v0.5.0) ---------------------------------------

    async def add_geodataframe(
        self,
        session: "Session",
        source_id: str,
        gdf,
        *,
        layer_type: str = "fill",
        paint: dict | None = None,
        layout: dict | None = None,
        before_id: str | None = None,
        popup_template: str | None = None,
    ) -> None:
        """Add a GeoPandas GeoDataFrame as a native MapLibre layer.

        Convenience method that serialises, adds source + layer, and
        optionally attaches a popup.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            Unique source/layer identifier.
        gdf
            A ``geopandas.GeoDataFrame``.
        layer_type
            MapLibre layer type (default ``"fill"``).
        paint
            Paint properties dict.
        layout
            Layout properties dict.
        before_id
            Insert layer before this layer id.
        popup_template
            If provided, attach a popup with this HTML template.
        """
        geojson = _serialise_data(gdf)

        await self.add_source(session, source_id, {
            "type": "geojson",
            "data": geojson,
        })

        default_paint = {
            "fill": {"fill-color": "#088", "fill-opacity": 0.5},
            "line": {"line-color": "#333", "line-width": 2},
            "circle": {"circle-radius": 5, "circle-color": "#088"},
        }
        final_paint = paint or default_paint.get(layer_type, {})

        layer_id = f"{source_id}-layer"
        layer_spec: dict = {
            "id": layer_id,
            "type": layer_type,
            "source": source_id,
            "paint": final_paint,
        }
        if layout:
            layer_spec["layout"] = layout

        await self.add_maplibre_layer(session, layer_spec, before_id=before_id)

        if popup_template:
            await self.add_popup(session, layer_id, popup_template)

    async def update_geodataframe(
        self,
        session: "Session",
        source_id: str,
        gdf,
    ) -> None:
        """Update the data of an existing GeoDataFrame source.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            The source identifier.
        gdf
            New ``geopandas.GeoDataFrame``.
        """
        geojson = _serialise_data(gdf)
        await self.set_source_data(session, source_id, geojson)

    # -- Feature State Management (v0.5.0) ------------------------------------

    async def set_feature_state(
        self,
        session: "Session",
        source_id: str,
        feature_id: str | int,
        state: dict,
        *,
        source_layer: str | None = None,
    ) -> None:
        """Set the state of a feature in a source.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            The source containing the feature.
        feature_id
            The feature's unique identifier.
        state
            State properties to set, e.g. ``{"hover": True}``.
        source_layer
            Required for vector tile sources.
        """
        payload: dict = {
            "id": self.id,
            "sourceId": source_id,
            "featureId": feature_id,
            "state": state,
        }
        if source_layer is not None:
            payload["sourceLayer"] = source_layer
        await session.send_custom_message("deck_set_feature_state", payload)

    async def remove_feature_state(
        self,
        session: "Session",
        source_id: str,
        feature_id: str | int | None = None,
        *,
        key: str | None = None,
        source_layer: str | None = None,
    ) -> None:
        """Remove feature state.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        source_id
            The source containing the feature(s).
        feature_id
            Feature to clear state for. ``None`` clears all features.
        key
            Specific state key to remove. ``None`` removes all.
        source_layer
            Required for vector tile sources.
        """
        payload: dict = {
            "id": self.id,
            "sourceId": source_id,
        }
        if feature_id is not None:
            payload["featureId"] = feature_id
        if key is not None:
            payload["key"] = key
        if source_layer is not None:
            payload["sourceLayer"] = source_layer
        await session.send_custom_message("deck_remove_feature_state", payload)

    # -- Map Export / Screenshot (v0.5.0) -------------------------------------

    async def export_image(
        self,
        session: "Session",
        *,
        format: str = "png",
        quality: float = 0.92,
        request_id: str = "default",
    ) -> None:
        """Request a screenshot of the map.

        The base64-encoded image is returned asynchronously as
        ``input.{id}_export_result()``.

        Parameters
        ----------
        session
            The active Shiny ``Session``.
        format
            Image format: ``"png"`` (default), ``"jpeg"``, or ``"webp"``.
        quality
            JPEG/WebP quality (0.0–1.0). Ignored for PNG.
        request_id
            Identifier included in the result for request matching.
        """
        await session.send_custom_message("deck_export_image", {
            "id": self.id,
            "format": format,
            "quality": quality,
            "requestId": request_id,
        })

    @property
    def export_result_input_id(self) -> str:
        """Shiny input for map export results.

        Returns ``{requestId: str, dataUrl: str, width: int, height: int}``.
        """
        return f"{self._bare_id}_export_result"

    @property
    def has_image_input_id(self) -> str:
        """Shiny input for :meth:`has_image` results.

        Returns ``{imageId: str, exists: bool}``.
        """
        return f"{self._bare_id}_has_image"

    # -- Serialisation --------------------------------------------------------

    def to_json(
        self,
        layers: list[dict],
        effects: list[dict] | None = None,
        *,
        session: "Session | None" = None,
        widgets: list[dict] | None = None,
        views: list[dict] | None = None,
    ) -> str:
        """Serialise the map spec (view state, style, layers, effects) to JSON.

        Parameters
        ----------
        layers
            List of layer dicts produced by ``layer()`` / ``*_layer()``
            helpers.
        effects
            Optional list of effects dicts.
        session
            When given, use the settings this session changed at run time
            (style, tooltip, controller, gestures, controls, widget themes).
        widgets, views
            Optional lists of widget and view dicts, as for :meth:`update`.

        Returns
        -------
        str
            A JSON string with keys ``id``, ``viewState``, ``style``,
            ``tooltip``, ``layers``, and optionally ``effects``,
            ``widgets`` and ``views``.
        """
        spec: dict = {
            "id": self._bare_id,
            "viewState": self.view_state,
            "style": self.current_style(session),
            "layers": layers,
        }
        tooltip = self.current_tooltip(session)
        if tooltip is not None:
            spec["tooltip"] = tooltip
        if self.mapbox_api_key is not None:
            spec["mapboxApiKey"] = self.mapbox_api_key
        # Always written: [] (no controls) must not come back as the default,
        # and null (our default) must not come back as the app's own choice.
        spec["controls"] = (None if self._has_default_controls(session)
                            else self._recall(session, "controls"))
        if spec["controls"] is not None and self._navigation_is_default(session):
            spec["implicitNavigation"] = True
        # Other settings only when they differ from the constructor default.
        for key, attr, default in _JSON_WIDGET_SETTINGS:
            value = self._recall(session, attr)
            if value != default:
                spec[key] = value
        for key, value in (("effects", effects), ("widgets", widgets), ("views", views)):
            if value:
                spec[key] = value
        return json.dumps(json_safe(spec), indent=2)

    @classmethod
    def from_json(cls, spec_json: str) -> tuple["MapWidget", list[dict]]:
        """Reconstruct a ``MapWidget`` and layer list from a JSON spec.

        Parameters
        ----------
        spec_json
            JSON string previously produced by ``to_json()``.

        Returns
        -------
        tuple[MapWidget, list[dict]]
            ``(widget, layers)`` ready for ``widget.update(session, layers)``.
            Effects, widgets and views belong to an update, not to the
            widget, so read them from the spec itself::

                spec = json.loads(spec_json)
                await widget.update(session, layers, effects=spec.get("effects"),
                                    widgets=spec.get("widgets"), views=spec.get("views"))
        """
        spec = json.loads(spec_json)
        widget = cls(
            id=spec["id"],
            view_state=spec.get("viewState"),
            style=spec.get("style", CARTO_POSITRON),
            tooltip=spec.get("tooltip"),
            mapbox_api_key=spec.get("mapboxApiKey"),
            controls=spec.get("controls"),
            **{attr: spec[key] for key, attr, _ in _JSON_WIDGET_SETTINGS if key in spec},
        )
        widget._default_controls = widget._default_controls or bool(spec.get("implicitNavigation"))
        layers = spec.get("layers", [])
        return widget, layers

    def to_html(
        self,
        layers: list[dict],
        path: str | pathlib.Path | None = None,
        effects: list[dict] | None = None,
        title: str = "shiny_deckgl Map",
        session: "Session | None" = None,
        *,
        widgets: list[dict] | None = None,
        views: list[dict] | None = None,
    ) -> str:
        """Export the map as a standalone HTML file.

        The HTML file embeds CDN links for deck.gl and MapLibre, inlines
        the layer data, and can be opened in any browser without Shiny.

        Parameters
        ----------
        layers
            List of layer dicts.
        path
            Optional file path to write.  If ``None`` the HTML string is
            returned but not written to disk.
        effects
            Optional list of effects dicts.
        title
            HTML ``<title>`` content.
        session
            When given, use the settings this session changed at run time
            (style, tooltip, controller, gestures, controls, widget themes).
        widgets, views
            Optional lists of widget and view dicts, as for :meth:`update`.

        Returns
        -------
        str
            The full HTML document.
        """
        _warn_covering_views(views)
        js_src, css_src = _read_bundled_resources()

        # Same data-* attributes as ui(); htmltools escapes every value.
        map_div = str(ui.div(
            id=self.id,
            class_="deckgl-map",
            style="width:100%;height:100vh;",
            **self._map_data_attrs(session),
        ))

        # NaN/inf → null for valid JSON, and escape "<" so a value containing
        # "</script>" cannot break out of the embedding <script> block (XSS).
        def _embed(value: Any) -> str:
            return json.dumps(json_safe(value), indent=2).replace("<", "\\u003c")

        layers_json, effects_json = _embed(layers), _embed(effects or [])
        widgets_json, views_json = _embed(widgets or None), _embed(views or None)
        self._sync_browser(session)
        dark_json = _embed(bool(self._session_value(session, "_dark", False)))
        light_style_json = _embed(self._session_value(session, "_light_choice", self.style))
        dark_style_json = _embed(self._session_value(session, "_dark_choice", self.dark_style)
                                 if self.dark_style else None)

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{_html_mod.escape(title)}</title>
<script src="{H3_JS}"></script>
<script src="{DECKGL_JS}"></script>
<script src="{DECKGL_WIDGETS_JS}"></script>
<link rel="stylesheet" href="{DECKGL_WIDGETS_CSS}"/>
{CDN_CONFIG_JSON}
<link rel="stylesheet" href="{MAPLIBRE_CSS}"/>
<script src="{MAPBOX_DRAW_JS}"></script>
<link rel="stylesheet" href="{MAPBOX_DRAW_CSS}"/>
<script src="{MAPLIBRE_OPACITY_JS}"></script>
<link rel="stylesheet" href="{MAPLIBRE_OPACITY_CSS}"/>
<style>{css_src}</style>
</head>
<body>
{map_div}
<script>
// Shim: standalone pages have no Shiny runtime
if (typeof Shiny === 'undefined') {{
  window.Shiny = {{
    setInputValue: function() {{}},
    addCustomMessageHandler: function() {{}}
  }};
}}
</script>
<script>{js_src}</script>
<script>
(function() {{
  // MapLibre v6 is an ES module, so it resolves asynchronously. Standalone
  // pages init synchronously (no shiny:connected poll), so wait for it here.
  window.__deckgl_loadMapLibre().then(function () {{
  var initMap = window.__deckgl_initMap;
  var instances = window.__deckgl_instances;
  var buildDeckLayers = window.__deckgl_buildDeckLayers;
  var buildEffects = window.__deckgl_buildEffects;
  var cloneLayersData = window.__deckgl_cloneLayersData;

  // Trigger init manually (no shiny:connected event in standalone mode)
  document.querySelectorAll('.deckgl-map').forEach(initMap);

  // Push layers & effects into the already-initialised overlay
  var layersData = {layers_json};
  var effectsData = {effects_json};
  var widgetsData = {widgets_json};
  var viewsData = {views_json};

  Object.keys(instances).forEach(function(mapId) {{
    var inst = instances[mapId];
    // Recorded for the layer legend and for a rebuild after WebGL context loss.
    inst.lastLayers = layersData;
    inst.lastDeckSpecs = {{ effects: effectsData }};
    if (widgetsData) inst.lastDeckSpecs.widgets = widgetsData;
    if (viewsData) inst.lastDeckSpecs.views = viewsData;
    // The styles the exporting session goes back to; its current one is on the map.
    inst.lightStyle = {light_style_json};
    inst.darkStyle = {dark_style_json};
    if ({dark_json}) {{
      inst.dark = true;
      inst.el.classList.add('deckgl-dark');
    }}
    var deckLayers = buildDeckLayers(
      cloneLayersData(layersData), mapId
    );
    var overlayProps = {{ layers: deckLayers }};
    // Capture style readiness now: style.load can fire while the effect
    // modules load, and isStyleLoaded() is false again while tiles load, so
    // checking only afterwards could wait for a style.load that never comes.
    var styleReady = new Promise(function(resolve) {{
      if (inst.map.isStyleLoaded()) resolve();
      else inst.map.once('style.load', resolve);
    }});
    // PostProcessEffect shader modules load on demand; a failed load still
    // lets the layers apply (buildEffects then skips that effect).
    var effectsReady = window.__deckgl_preloadEffects(effectsData).catch(function() {{}});
    Promise.all([styleReady, effectsReady]).then(function() {{
      var effects = buildEffects(effectsData);
      if (effects) overlayProps.effects = effects;
      if (viewsData) overlayProps.views = window.__deckgl_buildViews(viewsData, mapId);
      if (widgetsData) {{
        window.__deckgl_syncImplicitNavigation(inst, widgetsData);
        overlayProps.widgets = window.__deckgl_buildWidgets(widgetsData, mapId);
      }}
      inst.overlay.setProps(overlayProps);
      window.__deckgl_applyWidgetTheme(inst);
    }});
  }});
  }}).catch(function (err) {{
    document.body.insertAdjacentHTML('afterbegin',
      '<div style="padding:20px;color:#c00;font:14px sans-serif">' +
      '[shiny_deckgl] MapLibre GL JS failed to load. Check network connection.</div>');
    console.error('[shiny_deckgl] standalone init aborted:', err);
  }});
}})();
</script>
</body>
</html>"""

        if path is not None:
            p = pathlib.Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(html, encoding="utf-8")
        return html
