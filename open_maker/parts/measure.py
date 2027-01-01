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
    boxes: np.ndarray
    steps: list[apart.Step]
    fits: dict[tuple[int, int], fit.Fit]  # only of parts that have something to do with each other
    opens: list[tuple[dict[str, Any], str | None] | None]  # how each one is moved, and what it runs into
    bends: list[tuple[str, str, float] | None]  # of each one with a joint: what runs into what, and at how many degrees
    how: apart.Pairs  # pairs that could obstruct each other along at least one axis


def measure(parts: Sequence[Part]) -> Measured:
    corners = [np.asarray(part.triangles, dtype=np.float64) for part in parts]
    boxes = np.asarray([rays.box_of(c) for c in corners])
    how, fits = apart.pairs(corners, boxes), {}
    for one, other in how:
        low, high = boxes[one]
        start, end = boxes[other]
        if np.maximum(start - high, low - end).max() > fit.REACH_MM + 1e-9:
            continue
        way = apart.best_way(how, boxes, other, [one])[0]
        found = fit.between(corners[one], corners[other], np.array(WAYS[way], dtype=np.float64))
        if found.nearest_mm is not None:
            fits[one, other] = found
    opens = [apart.opening(parts, corners, at) if part.opens else None for at, part in enumerate(parts)]
    bends = [apart.bending(parts, corners, at) if part.bends else None for at, part in enumerate(parts)]
    return Measured(corners, boxes, apart.steps(parts, boxes, how, fits), fits, opens, bends, how)


def in_the_air(measured: Measured) -> set[int]:
    """Parts that touch no other part and don't stand on the ground either."""

    touching = {at for pair in measured.fits for at in pair}
    feet = [float(corners[:, :, 2].min()) for corners in measured.corners]
    ground = min(feet, default=0.0) + HANGS_MM
    return {at for at, foot in enumerate(feet) if at not in touching and foot > ground}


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
