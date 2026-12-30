""" "Will it print?" for a design in several parts: each one as it lies on the bed, and then whether they go together."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .. import checks
from ..engine import picture
from ..printers.printer import USUAL, Room
from . import fit
from .apart import at_first, posed, pulled
from .bed import in_words, laid, lying, says
from .measure import Measured, in_the_air
from .named import Part

Row = dict[str, str]
REUSE_TRIANGLES = 8192  # up to 576 KiB of triangle coordinates in one report


def rows(parts: Sequence[Part], measured: Measured, room: Room = USUAL) -> list[Row]:
    found = []
    copies: dict[bytes, list[Row]] = {}
    left = REUSE_TRIANGLES
    for at, part in enumerate(parts, 1):
        triangles = lying(part)
        # Compare all the printed faces, including their winding. Copies may
        # stand elsewhere on the same bed. Warnings can give absolute positions.
        key = None
        if len(triangles) <= REUSE_TRIANGLES:
            points = np.asarray(triangles, dtype=np.float64).reshape(-1, 3)
            local = points - points[0]
            if np.array_equal(local + points[0], points):  # no precision lost to a large offset
                key = local.tobytes()
        report = copies.get(key) if key is not None else None
        if report is None:
            report = checks.look(triangles, room)
            if key is not None and len(triangles) <= left and all(row["status"] == "good" for row in report):
                copies[key] = report
                left -= len(triangles)
        for row in report:
            found.append({**row, "id": f"{row['id']}-{at}", "label": f"{part.name}: {row['label'].lower()}", "says": _of_a_part(row["says"])})
    on_it = laid(parts, room.size)
    if not on_it.too_large:  # that was said of the part already. And to print in two goes is nothing to mend
        found.append(_row("bed", "On the bed", True, says(on_it, room)))
    return found + together(parts, measured)


def _of_a_part(sentence: str) -> str:
    """A part lies as its program says, and that is what has to be changed when it lies badly."""

    return sentence.replace("as it is drawn", "as it is printed now")


def together(parts: Sequence[Part], measured: Measured) -> list[Row]:
    """Only what has to do with more than one part. The page shows it beside the list as well."""

    found = []
    for (one, other), its_fit in measured.fits.items():
        good, sentence = fit.says(its_fit)
        if its_fit.nearest_mm is not None and its_fit.nearest_mm > 0.5 and its_fit.air_mm is None:
            continue  # near each other, and no more
        found.append(_row(f"fit-{one + 1}-{other + 1}", in_words([parts[one].name, parts[other].name]), good, sentence))
    hanging = in_the_air(measured)
    for at, part in enumerate(parts):
        if at in hanging:
            found.append(_row(f"air-{at + 1}", part.name, False, "It touches no other part and hangs in the air. Each part has to be drawn where it sits when everything is put together."))
        opens = measured.opens[at]
        if opens and opens[1]:
            found.append(_row(f"opens-{at + 1}", f"{part.name} opens", False, f"On its way it runs into “{opens[1]}”."))
        bends = measured.bends[at]
        if bends and part.bends:
            found.append(_row(f"bends-{at + 1}", f"{part.bends['label']} bends", False, f"Bent by {bends[2]:g} degrees, “{bends[0]}” runs into “{bends[1]}”. Let it bend less far, or make room."))
    return found


def _row(name: str, label: str, good: bool, sentence: str) -> Row:
    return {"id": name, "label": label, "status": "good" if good else "look", "says": sentence}


def sheet_png(parts: Sequence[Part], measured: Measured, tile: int) -> bytes:
    """Six pictures: put together from three sides, and pulled apart from the same three. So an AI also sees the inside."""

    whole, apart = ([tuple(map(tuple, face)) for one in some for face in one.tolist()] for some in (posed(parts, measured.corners, at_first(parts)), pulled(parts, measured.corners, measured.steps)))
    views = [picture.SHEET[0], picture.SHEET[1], picture.View("from below", 35, -25)]
    return picture.stacked_png([(whole, views), (apart, views)], tile=tile)


SHEET_SAYS = "Top row: put together, each joint as it stands at first, from the front and right, the front, and from below. Bottom row: the same three with its parts pulled apart."
