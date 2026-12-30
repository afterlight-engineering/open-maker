"""Several parts, out of the locked box: read once, looked at one by one, and written anew."""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..edits import Edit
from ..engine.geometry import binary_stl
from ..engine.solid import Built, proven_each
from .bed import lying
from .named import Part, read


def together(stl_path: Path, said: Any, edits: Sequence[Edit] = ()) -> tuple[Built, tuple[Part, ...]]:
    """The whole design, and its parts. Each of them has to be a closed solid."""

    counts = [one.get("triangles") for one in said if isinstance(one, dict)] if isinstance(said, list) else []
    about = read(said, sum(count for count in counts if type(count) is int), edits)
    each = proven_each(stl_path, [(one["name"], one["triangles"]) for one in about])
    parts = tuple(Part(one["name"], built.triangles, one["lies_on"], one["opens"], one["on"], one["bends"]) for one, built in zip(about, each, strict=True))
    if len(parts) == 1:  # then it is a design like any other, and those are drawn the way they are printed
        laid = lying(parts[0])
        return Built(laid, binary_stl(laid), each[0].notes), ()
    triangles = [triangle for part in parts for triangle in part.triangles]
    # Every piece has already been cleaned and encoded by proven_each. Only
    # its trusted records survive. The assembly gets its own triangle count.
    joined = io.BytesIO()
    joined.write(each[0].stl[:80])
    joined.write(len(triangles).to_bytes(4, "little"))
    for built in each:
        joined.write(memoryview(built.stl)[84:])
    return Built(triangles, joined.getvalue(), tuple(note for built in each for note in built.notes)), parts
