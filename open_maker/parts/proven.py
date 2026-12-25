"""Several parts, out of the locked box: read once, looked at one by one, and written anew."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..engine.errors import MakerError
from ..engine.geometry import binary_stl
from ..engine.solid import Built, proven_each
from .bed import lying
from .named import ALL, Part, chosen, read


def together(stl_path: Path, said: Any, schema: Mapping[str, Mapping[str, Any]] | None = None, sizes: Mapping[str, float] | None = None) -> tuple[Built, tuple[Part, ...]]:
    """The whole design, and the parts that its choices show. Each of them has to be a closed solid."""

    built, parts, _bought = shown(each_part(stl_path, said), schema or {}, sizes or {})
    return built, parts


def each_part(stl_path: Path, said: Any) -> list[tuple[dict[str, Any], Part, tuple[str, ...]]]:
    """Every part that the program drew, also those that its choices don't show now: what it says of it, the part, and its notes."""

    counts = [one.get("triangles") for one in said if isinstance(one, dict)] if isinstance(said, list) else []
    about = read(said, sum(count for count in counts if type(count) is int), ALL)
    each = proven_each(stl_path, [(one["name"], one["triangles"]) for one in about])
    return [(one, Part(one["name"], built.triangles, one["lies_on"], one["opens"], one["on"], one["bends"], printing=one.get("printing"), group=one.get("group"), fit=one.get("fit"), bought=one.get("bought"), colour=one.get("colour"), relief=one.get("relief"), locked=one.get("locked"), label=one.get("label")), built.notes) for one, built in zip(about, each, strict=True)]


def shown(drawn: Sequence[tuple[dict[str, Any], Part, tuple[str, ...]]], schema: Mapping[str, Mapping[str, Any]], sizes: Mapping[str, float]) -> tuple[Built, tuple[Part, ...], tuple[Part, ...]]:
    """Only the parts that these choices show, and each carried only by a part that is shown, too.

    What is bought comes apart from what is printed, the third of these: it is shown with the design, and nothing else of Open Maker sees it.
    """

    kept = [one for one, show in zip(drawn, chosen([about for about, _part, _notes in drawn], schema, sizes), strict=True) if show]
    printed = {part.name for _about, part, _notes in kept if not part.bought}
    if not printed:
        raise MakerError(422, "bad_parts", "With these choices only bought parts are shown. A design has at least one part that is printed.")
    every = {part.name for _about, part, _notes in kept}
    parts = tuple(part if part.on in (None, *printed) else part._replace(on=None) for _about, part, _notes in kept if not part.bought)
    bought = tuple(part if part.on in (None, *every) else part._replace(on=None) for _about, part, _notes in kept if part.bought)
    notes = tuple(note for _about, part, some in kept for note in some if not part.bought)
    # One part is then a design like any other, and those are drawn the way they are printed. What is bought goes along. Not so a
    # lithophane: a lamp that is only its lithophane so far stands as it will in the lamp, white, and lights up when asked
    if len(parts) == 1 and not parts[0].relief:
        laid = lying(parts[0])
        return Built(laid, binary_stl(laid), notes), (), tuple(part._replace(triangles=lying(parts[0], part.triangles)) for part in bought)
    triangles = [triangle for part in parts for triangle in part.triangles]
    return Built(triangles, binary_stl(triangles), notes), parts, bought
