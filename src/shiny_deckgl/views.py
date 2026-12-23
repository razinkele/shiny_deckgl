"""Deck.gl view helpers (MapView, OrthographicView, etc.).

A ``MapWidget`` always draws the map's own view, and the mouse moves that one.
Views passed as ``views=`` are extra ones drawn over it: give each a box
(``x``, ``y``, ``width``, ``height``; numbers or percentages) and a camera
(``viewState``). One without a box would cover the map and is left out.
"""

from __future__ import annotations

__all__ = [
    "map_view",
    "orthographic_view",
    "first_person_view",
    "globe_view",
    "orbit_view",
]


def map_view(**kwargs) -> dict:
    """Create a ``MapView`` spec.

    Parameters
    ----------
    **kwargs
        Any MapView properties (``x``, ``y``, ``width``, ``height``,
        ``viewState``, ``clear``, etc.).
    """
    return {"@@type": "MapView", **kwargs}


def orthographic_view(**kwargs) -> dict:
    """Create an ``OrthographicView`` spec (non-geo flat plane).

    Useful for non-geographic visualisations such as graph plots.
    """
    return {"@@type": "OrthographicView", **kwargs}


def first_person_view(**kwargs) -> dict:
    """Create a ``FirstPersonView`` spec (immersive 3D walkthrough)."""
    return {"@@type": "FirstPersonView", **kwargs}


def globe_view(**kwargs) -> dict:
    """Create a ``GlobeView`` spec for a 3D globe projection.

    To show the map itself as a globe, use
    :meth:`~shiny_deckgl.MapWidget.set_projection` instead.
    """
    return {"@@type": "GlobeView", **kwargs}


def orbit_view(**kwargs) -> dict:
    """Create an ``OrbitView`` spec for orbiting around a 3D target.

    Shows 3-D objects (meshes, point clouds) in cartesian coordinates from
    a chosen angle, as an inset on the map.

    Parameters
    ----------
    **kwargs
        View properties: ``x``, ``y``, ``width``, ``height``, and the
        camera as ``viewState={"target": [x, y, z], "zoom": ...,
        "rotationX": ..., "rotationOrbit": ...}``.
    """
    return {"@@type": "OrbitView", **kwargs}
