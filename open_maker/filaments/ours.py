"""Our own designs open in the colour that they have on the start page, as the real filament nearest to it."""

from __future__ import annotations

from ..designs import Design
from .match import Wish, nearest, plain
from .shelf import Filaments

# The names that our list of designs uses, and the page (web/src/lib/colours.ts).
COLOURS = {"Teal": "#7fb8ad", "White": "#f3f1ea", "Black": "#3a3b3d", "Grey": "#7d8791", "Red": "#c0392b", "Orange": "#e98b2d", "Olive": "#6b6a3c", "Pink": "#f2a9b8"}


def dress(filaments: Filaments, design: Design, colour: str) -> None:
    if colour in COLOURS:
        its = Wish(colour, COLOURS[colour])
        filaments.designs.paint(design, nearest(its).filament if filaments.on else plain(its))
