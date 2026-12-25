"""Several parts, out of the locked box: read once, looked at one by one, and written anew."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..engine.geometry import binary_stl
from ..engine.solid import Built, proven_each
from .bed import lying
from .named import ALL, Part, chosen, read


def together(stl_path: Path, said: Any, schema: Mapping[str, Mapping[str, Any]] | None = None, sizes: Mapping[str, float] | None = None) -> tuple[Built, tuple[Part, ...]]:
    """The whole design, and the parts that its choices show. Each of them has to be a closed solid."""

    return shown(each_part(stl_path, said), schema or {}, sizes or {})


def each_part(stl_path: Path, said: Any) -> list[tuple[dict[str, Any], Part, tuple[str, ...]]]:
    """Every part that the program drew, also those that its choices don't show now: what it says of it, the part, and its notes."""

    counts = [one.get("triangles") for one in said if isinstance(one, dict)] if isinstance(said, list) else []
    about = read(said, sum(count for count in counts if type(count) is int), ALL)
    each = proven_each(stl_path, [(one["name"], one["triangles"]) for one in about])
    return [(one, Part(one["name"], built.triangles, one["lies_on"], one["opens"], one["on"], one["bends"], printing=one.get("printing"), group=one.get("group"), fit=one.get("fit")), built.notes) for one, built in zip(about, each, strict=True)]


def shown(drawn: Sequence[tuple[dict[str, Any], Part, tuple[str, ...]]], schema: Mapping[str, Mapping[str, Any]], sizes: Mapping[str, float]) -> tuple[Built, tuple[Part, ...]]:
    """Only the parts that these choices show, and each carried only by a part that is shown, too."""

    kept = [one for one, show in zip(drawn, chosen([about for about, _part, _notes in drawn], schema, sizes), strict=True) if show]
    names = {part.name for _about, part, _notes in kept}
    parts = tuple(part if part.on in (None, *names) else part._replace(on=None) for _about, part, _notes in kept)
    notes = tuple(note for _about, _part, some in kept for note in some)
    if len(parts) == 1:  # then it is a design like any other, and those are drawn the way they are printed
        laid = lying(parts[0])
        return Built(laid, binary_stl(laid), notes), ()
    triangles = [triangle for part in parts for triangle in part.triangles]
    return Built(triangles, binary_stl(triangles), notes), parts
