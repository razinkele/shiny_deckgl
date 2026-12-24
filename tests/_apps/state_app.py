"""Run-time state that used to get lost: context loss, automatic dark mode, bookmarks, zeros."""
import json
from urllib.parse import quote

from shiny import App, module, reactive, render, ui

from shiny_deckgl import MapWidget, head_includes, scatterplot_layer, zoom_widget


def style(name):
    return "data:application/json," + quote(json.dumps({"version": 8, "name": name, "sources": {}, "layers": []}))


LIGHT, DARK, CHOSEN = style("light"), style("dark"), style("chosen")
MISSING = "https://basemap.test/missing.json"       # the tests answer it with a 404
FLAKY = "https://basemap.test/flaky.json"           # and this one first with a style, then with a 404
VIEW = {"longitude": 21.1, "latitude": 55.7, "zoom": 6}

m = MapWidget("smap", view_state=dict(VIEW), style=LIGHT, dark_style=DARK, tooltip={"html": "old"})
# Default controls, and no dark style.
d = MapWidget("dmap", view_state=dict(VIEW), style=LIGHT)


@module.ui
def panel_ui():
    return ui.TagList(
        ui.input_action_button("ask", "ask in the module"), ui.output_text("answer"),
        MapWidget("m", view_state=dict(VIEW), style=LIGHT, dark_style=DARK).ui(height="150px"))


@module.server
def panel_server(input, output, session):
    w = MapWidget("m", view_state=dict(VIEW), style=LIGHT, dark_style=DARK)

    @render.text
    @reactive.event(input.ask)
    def answer():
        return w.current_style(session)


def app_ui(request):
    return ui.page_fluid(
        head_includes(),
        # ?theme=dark: a page that is dark before the maps start.
        ui.input_dark_mode(id="mode", mode=request.query_params.get("theme", "light")),
        *[ui.input_action_button(b, b) for b in ("setup", "choose", "drop", "ease", "cluster", "ask", "save",
                                                       "diffbad", "fullbad", "flaky", "flakydiff")],
        ui.output_text("answer"),
        ui.output_text("url"),
        m.ui(height="250px"),
        d.ui(height="250px"),
        panel_ui("mod"),
    )


def server(input, output, session):
    panel_server("mod")
    m.enable_bookmarking(session)
    _answer, _url = reactive.Value(""), reactive.Value("")

    @reactive.effect
    async def _init():
        pts = [scatterplot_layer("pts", [[21.1, 55.7]], getPosition="@@d", getRadius=20000)]
        await m.update(session, pts)
        await d.update(session, pts, widgets=[zoom_widget()])

    @reactive.effect
    @reactive.event(input.setup)
    async def _setup():
        await m.update_tooltip(session, {"html": "new"})
        await m.set_controller(session, {"dragPan": False})
        await m.set_cooperative_gestures(session, True)
        await m.set_controls(session, [{"type": "scale", "position": "bottom-left"}])
        await d.add_control(session, "scale", "bottom-left")

    @reactive.effect
    @reactive.event(input.choose)
    async def _choose():
        await m.set_style(session, CHOSEN)

    @reactive.effect
    @reactive.event(input.diffbad)
    async def _diffbad():
        await m.set_style(session, MISSING, diff=True)

    @reactive.effect
    @reactive.event(input.fullbad)
    async def _fullbad():
        await m.set_style(session, MISSING)

    @reactive.effect
    @reactive.event(input.flaky)
    async def _flaky():
        await m.set_style(session, FLAKY)

    @reactive.effect
    @reactive.event(input.flakydiff)
    async def _flakydiff():
        await m.set_style(session, FLAKY, diff=True)

    # The handler of the style_error_input_id docstring, with another fallback.
    @reactive.effect
    @reactive.event(input[m.style_error_input_id])
    async def _fallback():
        report = input[m.style_error_input_id]()
        failed = report["style"]
        current = m.current_style(session)
        if report.get("kept") is None and failed == current and failed != CHOSEN:
            await m.set_style(session, CHOSEN)

    @reactive.effect
    @reactive.event(input.drop)
    async def _drop():
        await d.set_widgets(session, [])

    @reactive.effect
    @reactive.event(input.ease)
    async def _ease():
        await m.ease_to(session, 22.0, 56.0, zoom=7, duration=0)

    @reactive.effect
    @reactive.event(input.cluster)
    async def _cluster():
        await d.add_cluster_layer(session, "c", [[21.1, 55.7], [21.2, 55.8]], cluster_max_zoom=0,
                                  cluster_stroke_width=0, point_stroke_width=0)

    @reactive.effect
    @reactive.event(input.ask)
    def _ask():
        _answer.set(f"{input.ask()}:" + json.loads(m.to_json([], session=session))["style"])

    @reactive.effect
    @reactive.event(input.save)
    async def _save():
        _url.set(await session.bookmark.get_bookmark_url() or "")

    @render.text
    def answer():
        return _answer()

    @render.text
    def url():
        return _url()


app = App(app_ui, server, bookmark_store="url")
