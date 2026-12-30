"""Reject an AI's optional lighter rebuild if it changes the working design."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .engine.closed import bodies
from .parts import named, rays

if TYPE_CHECKING:
    from .designs import Version
    from .engine import Drawing
    from .engine.stl import Triangle


def matches(before: Version, triangles: list[Triangle], after: Drawing) -> bool:
    """Screen for changes at the current sizes. This cannot prove two CAD programs equivalent."""
    if before.schema != after.schema or before.sizes != after.sizes or set(after.notes) - set(before.notes):
        return False
    if len(before.parts) != len(after.parts):
        return False
    if not before.parts:
        return _same_solid(triangles, after.triangles)
    for old, new in zip(named.divided(before.parts, triangles), after.parts, strict=True):
        if old._replace(triangles=[]) != new._replace(triangles=[]) or not _same_solid(old.triangles, new.triangles):
            return False
    return True


def _same_solid(before: list[Triangle], after: list[Triangle]) -> bool:
    # Keep placement and dimensions to a tenth of a millimetre. Compare each closed
    # body, including hollow spaces, then sample the interior to catch moved features.
    one, two = np.asarray(before), np.asarray(after)
    bounds = rays.box_of(one)
    if not np.allclose(bounds, rays.box_of(two), rtol=0, atol=0.1):
        return False
    volumes = np.sort(bodies(before)[1])
    other = np.sort(bodies(after)[1])
    if volumes.shape != other.shape or not np.allclose(volumes, other, rtol=0.005, atol=0.001):
        return False
    for axis in range(3):
        grid = rays.grid(axis, *bounds)
        if grid is None:
            return False
        a, b = rays.through(one, grid), rays.through(two, grid)
        # Compare the total length of solid along each line. A grazing ray can
        # touch one tessellation and miss the other, so compare the grid as a whole.
        count = len(grid.u) * len(grid.v)
        first = np.bincount(a.line, weights=a.end - a.begin, minlength=count)
        second = np.bincount(b.line, weights=b.end - b.begin, minlength=count)
        if not first.sum() or np.abs(first - second).sum() > 0.01 * first.sum():
            return False
    return True
