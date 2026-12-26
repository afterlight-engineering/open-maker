"""What the page asks for: ``/api/designs/<design>/<number>/steps``."""

from __future__ import annotations

import json
import re

from ..designs import Designs
from ..engine.errors import MakerError, envelope
from ..parts.measure import measured
from ..parts.named import of
from .kept import written
from .order import fitted, placed, worked_out

ASKED = re.compile(r"/api/designs/([a-z0-9-]+)/(\d+)/steps\Z")


def answer(designs: Designs, path: str) -> tuple[str, bytes, dict[str, str]] | None:
    """The kind of the answer, the answer, and nothing else for its head. ``None`` if somebody else has to answer."""

    asked = ASKED.match(path)
    if not asked:
        return None
    design = designs.open(asked[1])
    version = designs.version(design, int(asked[2]))
    parts = of(version.posed, designs.triangles(design, version))
    if not parts:
        raise MakerError(404, "no_parts", "This design is in one part.")
    # What is bought goes in too, after the printed parts as on the page, so that each keeps its number there.
    bought = version.bought_parts()
    every = (*parts, *bought)
    found, theirs = measured(design.id, version.number, parts, bought), written(designs, design, version.number)
    steps = placed(fitted(theirs[1], every, found) if theirs else worked_out(every, found), every, found)
    # For which version an AI wrote them. Without one, nobody did.
    return "application/json; charset=utf-8", json.dumps(envelope(data={"steps": steps, "version": theirs[0] if theirs else None}), ensure_ascii=False).encode("utf-8"), {}
