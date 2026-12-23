"""Widgets, accessors and module RPC that did nothing before 1.17.3."""
from shiny import App, module, reactive, render, ui

from shiny_deckgl import (
    MapWidget, clip_extension, compass_widget, context_menu_widget, head_includes,
    info_widget, reset_view_widget, scatterplot_layer, zoom_widget,
)

BLANK = "data:application/json,%7B%22version%22%3A8%2C%22sources%22%3A%7B%7D%2C%22layers%22%3A%5B%5D%7D"
VIEW = {"longitude": 21.1, "latitude": 55.7, "zoom": 6}
DATA = [{"name": "Nida", "geo": {"pos": [21.1, 55.7]}}]


def make(id, **kwargs):
    return MapWidget(id, view_state=dict(VIEW), style=BLANK, **kwargs)


def points():
    # A nested accessor, and a clip extension without bounds: both used to
    # leave the layer empty.
    return [scatterplot_layer("pts", DATA, getPosition="@@d.geo.pos", getRadius=30000,
                              getFillColor=[255, 0, 0], pickable=True, extensions=[clip_extension()])]


w = make("wmap", controls=[])
nav = make("navmap")


@module.ui
def panel_ui():
    return ui.TagList(make("m", controls=[]).ui(height="150px"), ui.output_text("answer"))


@module.server
def panel_server(input, output, session):
    m = make("m", controls=[])

    @reactive.extended_task
    async def ask():
        return f"zoom={(await m.get_view_state(session))['zoom']:.1f}"

    @reactive.effect
    async def _init():
        await m.update(session, points())
        ask()

    @render.text
    def answer():
        return ask.result()


app_ui = ui.page_fluid(
    head_includes(),
    ui.output_text("event"),
    ui.input_action_button("drop", "Drop the zoom widget"),
    w.ui(height="300px"),
    nav.ui(height="200px"),
    panel_ui("mod"),
)


def server(input, output, session):
    panel_server("mod")

    @reactive.effect
    async def _init():
        await w.update(session, points(), widgets=[
            reset_view_widget(),
            context_menu_widget([{"label": "Alpha", "value": "a"}]),
            info_widget(html="<b>{name}</b>"),
        ])
        await nav.update(session, points(), widgets=[zoom_widget(), compass_widget()])

    @reactive.effect
    @reactive.event(input.drop)
    async def _drop():
        await nav.set_widgets(session, [])

    @render.text
    def event():
        ev = input[w.widget_event_input_id]()
        return f"{ev['widget']}:{ev['event']}:{ev['value']}"


app = App(app_ui, server)
