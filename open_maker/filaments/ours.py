"""Our own designs open in the colour that they have on the start page, as the real filament nearest to it."""

from __future__ import annotations

from ..designs import Design
from .filament import COLOURS
from .match import Wish, nearest, plain
from .shelf import Filaments


def dress(filaments: Filaments, design: Design, colour: str) -> None:
    if colour in COLOURS:
        its = Wish(colour, COLOURS[colour])
        filaments.designs.paint(design, nearest(its).filament if filaments.on else plain(its))
