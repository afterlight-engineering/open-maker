""" "Will it print?" for a design in several parts: each one as it lies on the bed, and then whether they go together."""

from __future__ import annotations

from collections.abc import Sequence

from .. import checks, relief
from ..engine import picture
from . import fit
from .apart import at_first, posed, pulled
from .bed import in_words, laid, lying, says
from .measure import Measured, in_the_air
from .named import Part, measured_as

Row = dict[str, str]


def rows(parts: Sequence[Part], measured: Measured, bed: tuple[float, float, float] = checks.BED_MM) -> list[Row]:
    found = []
    for at, part in enumerate(parts, 1):
        for row in checks.look(lying(part), bed, _leaning(part)):
            found.append({**row, "id": f"{row['id']}-{at}", "label": f"{part.name}: {row['label'].lower()}", "says": _of_a_part(row["says"])})
    on_it = laid([part._replace(triangles=measured_as(part)) for part in parts], bed)  # how large each is, no more
    if not on_it.too_large:  # that was said of the part already. And to print in two goes is nothing to mend
        found.append(_row("bed", "On the bed", True, says(on_it, bed)))
    return found + together(parts, measured)


def _leaning(part: Part) -> tuple[range, float] | None:
    """The face of a lithophane with its photo in, and how far it leans out at most: the rest of its thickness."""

    if not part.relief or not part.seam:
        return None
    shape = relief.lithophane(part.relief)
    return shape.front(), shape.thick - shape.thin


def _of_a_part(sentence: str) -> str:
    """A part lies as its program says, and that is what has to be changed when it lies badly."""

    return sentence.replace("as it is drawn", "as it is printed now")


def together(parts: Sequence[Part], measured: Measured) -> list[Row]:
    """Only what has to do with more than one part. The page shows it beside the list as well."""

    found = []
    for (one, other), its_fit in measured.fits.items():
        good, sentence = fit.says(its_fit, _meant(parts[one], parts[other]))
        if its_fit.nearest_mm is not None and its_fit.nearest_mm > 0.5 and its_fit.air_mm is None:
            continue  # near each other, and no more
        found.append(_row(f"fit-{one + 1}-{other + 1}", in_words([parts[one].name, parts[other].name]), good, sentence))
    for at, part in enumerate(parts):
        if in_the_air(measured, at):
            found.append(_row(f"air-{at + 1}", part.name, False, "It touches no other part and hangs in the air. Each part has to be drawn where it sits when everything is put together."))
        opens = measured.opens[at]
        if opens and opens[1]:
            found.append(_row(f"opens-{at + 1}", f"{part.name} opens", False, f"On its way it runs into “{opens[1]}”."))
        bends = measured.bends[at]
        if bends and part.bends:
            found.append(_row(f"bends-{at + 1}", f"{part.bends['label']} bends", False, f"Bent by {bends[2]:g} degrees, “{bends[0]}” runs into “{bends[1]}”. Let it bend less far, or make room."))
    return found


def _meant(one: Part, other: Part) -> str | None:
    """The fit that the one asks for in the part that carries it, or the other way round."""

    return one.fit if one.on == other.name else other.fit if other.on == one.name else None


def _row(name: str, label: str, good: bool, sentence: str) -> Row:
    return {"id": name, "label": label, "status": "good" if good else "look", "says": sentence}


def sheet_png(parts: Sequence[Part], measured: Measured, tile: int) -> bytes:
    """Six pictures: put together from three sides, and pulled apart from the same three. So an AI also sees the inside."""

    whole, apart = ([tuple(map(tuple, face)) for one in some for face in one.tolist()] for some in (posed(parts, measured.corners, at_first(parts)), pulled(parts, measured.corners, measured.steps)))
    views = [picture.SHEET[0], picture.SHEET[1], picture.View("from below", 35, -25)]
    return picture.stacked_png([(whole, views), (apart, views)], tile=tile)


SHEET_SAYS = "Top row: put together, each joint as it stands at first, from the front and right, the front, and from below. Bottom row: the same three with its parts pulled apart."
