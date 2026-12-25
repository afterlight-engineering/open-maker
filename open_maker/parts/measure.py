"""All that can be found out about how the parts of one version belong together. It is found out once, when somebody asks."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Sequence
from typing import Any, NamedTuple

import numpy as np

from . import apart, fit, rays
from .named import Part, measured_as, vector

IN_MEMORY = 8
HANGS_MM = 1.0


class Measured(NamedTuple):
    corners: list[np.ndarray]
    steps: list[apart.Step]
    fits: dict[tuple[int, int], fit.Fit]  # only of parts that have something to do with each other
    opens: list[tuple[dict[str, Any], str | None] | None]  # how each one is moved, and what it runs into
    bends: list[tuple[str, str, float] | None]  # of each one with a joint: what runs into what, and at how many degrees
    how: apart.Pairs  # how each two of them stand to each other


def measure(parts: Sequence[Part], known: Measured | None = None) -> Measured:
    """``known``: what was found out about the first of these parts already. Only what the others have to do with them is looked at then."""

    corners = [np.asarray(measured_as(part), dtype=np.float64) for part in parts]
    before = len(known.corners) if known else 0
    how: apart.Pairs = {**known.how} if known else {}
    how |= {(one, other): apart.standing(corners[one], corners[other]) for one in range(len(corners)) for other in range(max(one + 1, before), len(corners))}
    fits = {**known.fits} if known else {}
    for one, other in [pair for pair in how if len(pair) == 2 and pair[1] >= before]:
        way = apart.best_way(how, corners, other, [one])[0]
        found = fit.between(corners[one], corners[other], np.array(vector(way), dtype=np.float64))
        if found.nearest_mm is not None:
            fits[one, other] = found
    opens = [*known.opens, *(None for _ in parts[before:])] if known else [apart.opening(parts, corners, at) if part.opens else None for at, part in enumerate(parts)]
    bends = [*known.bends, *(None for _ in parts[before:])] if known else [apart.bending(parts, corners, at) if part.bends else None for at, part in enumerate(parts)]
    return Measured(corners, apart.steps(parts, corners, how, fits), fits, opens, bends, how)


def in_the_air(measured: Measured, at: int) -> bool:
    """It touches no other part, and doesn't stand on the ground either."""

    if any(at in pair for pair in measured.fits):
        return False
    lowest = min(float(rays.box_of(corners)[0][2]) for corners in measured.corners)
    return float(rays.box_of(measured.corners[at])[0][2]) > lowest + HANGS_MM


_known: OrderedDict[tuple[str, int, bool], Measured] = OrderedDict()
_lock = threading.Lock()


def measured(design: str, number: int, parts: Sequence[Part], bought: Sequence[Part] = ()) -> Measured:
    """A version never changes, so what was found out about it holds. ``bought``: for the steps, which put in what is bought as well. They
    come after the printed parts, as on the page, and are measured apart from what the checks see: these never know them."""

    key = (design, number, bool(bought))
    with _lock:
        if key in _known:
            _known.move_to_end(key)
            return _known[key]
    # What the printed parts have to do with each other is the same with the bought ones beside them
    found = measure([*parts, *bought], measured(design, number, parts)) if bought else measure(parts)
    with _lock:
        _known[key] = found
        while len(_known) > IN_MEMORY:
            _known.popitem(last=False)
    return found
