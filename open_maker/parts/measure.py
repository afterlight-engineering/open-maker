"""All that can be found out about how the parts of one version belong together. It is found out once, when somebody asks."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Sequence
from typing import Any, NamedTuple

import numpy as np

from . import apart, fit, rays
from .named import WAYS, Part

IN_MEMORY = 8
HANGS_MM = 1.0


class Measured(NamedTuple):
    corners: list[np.ndarray]
    steps: list[apart.Step]
    fits: dict[tuple[int, int], fit.Fit]  # only of parts that have something to do with each other
    opens: list[tuple[dict[str, Any], str | None] | None]  # how each one is moved, and what it runs into
    bends: list[tuple[str, str, float] | None]  # of each one with a joint: what runs into what, and at how many degrees
    how: apart.Pairs  # how each two of them stand to each other


def measure(parts: Sequence[Part]) -> Measured:
    corners = [np.asarray(part.triangles, dtype=np.float64) for part in parts]
    how, fits = apart.pairs(corners), {}
    for one, other in how:
        way = apart.best_way(how, corners, other, [one])[0]
        found = fit.between(corners[one], corners[other], np.array(WAYS[way], dtype=np.float64))
        if found.nearest_mm is not None:
            fits[one, other] = found
    opens = [apart.opening(parts, corners, at) if part.opens else None for at, part in enumerate(parts)]
    bends = [apart.bending(parts, corners, at) if part.bends else None for at, part in enumerate(parts)]
    return Measured(corners, apart.steps(parts, corners, how, fits), fits, opens, bends, how)


def in_the_air(measured: Measured, at: int) -> bool:
    """It touches no other part, and doesn't stand on the ground either."""

    if any(at in pair for pair in measured.fits):
        return False
    lowest = min(float(rays.box_of(corners)[0][2]) for corners in measured.corners)
    return float(rays.box_of(measured.corners[at])[0][2]) > lowest + HANGS_MM


_known: OrderedDict[tuple[str, int], tuple[Sequence[Part], Measured]] = OrderedDict()
_lock = threading.Lock()


def measured(design: str, number: int, parts: Sequence[Part]) -> Measured:
    """Only reuse measurements while the mesh and the way each part sits still match."""

    with _lock:
        if (previous := _known.get((design, number))) and previous[0] == parts:
            _known.move_to_end((design, number))
            return previous[1]
    found = measure(parts)
    with _lock:
        _known[design, number] = parts, found
        while len(_known) > IN_MEMORY:
            _known.popitem(last=False)
    return found
