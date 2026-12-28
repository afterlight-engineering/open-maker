"""Whether a shape goes onto a printer, how it has to lie for that, and by how much it is too large."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, NamedTuple

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from .printer import Size

HAIR = 0.01  # mm. What is larger by less than this is rounding


class Fit(NamedTuple):
    goes: bool  # as it lies now, or turned on the bed
    turn: int = 0  # by so many degrees on the bed
    over: str = ""  # “44 mm too wide and 12 mm too deep”, as it lies now
    still: str = ""  # the same when it is turned by a quarter, if that is less
    on_its_side: bool = False  # it would go if it lay on another side


def goes(sides: Sequence[float], room: Sequence[float]) -> bool:
    """Whether it fits as it lies: how wide and deep it is, and if that is given, how high."""

    return all(side <= most + HAIR for side, most in zip(sides, room, strict=True))


def fit(corners: Any, size: Size) -> Fit:
    """``corners``: the triangles as an array of n x 3 x 3."""

    points = corners.reshape(-1, 3)
    turn = _turned(points, (0, 1, 2), size)
    if turn is not None and turn % 90 == 0:
        return Fit(True, turn)
    x, y, z = np.ptp(points, axis=0)
    (much, over), (less, still) = _over((x, y, z), size), _over((y, x, z), size)
    on_its_side = turn is None and any(_turned(points, axes, size) is not None for axes in ((0, 2, 1), (2, 1, 0)))
    return Fit(turn is not None, turn or 0, over, still if less < much - HAIR else "", on_its_side)


def _turned(points: Any, axes: tuple[int, int, int], size: Size) -> int | None:
    """By how many degrees it has to be turned on the bed to fit. The last of ``axes`` points up. ``None``: it doesn't fit at all."""

    x, y, z = (float(side) for side in np.ptp(points[:, axes], axis=0))
    if goes((x, y, z), size):
        return 0
    if goes((y, x, z), size):
        return 90
    wide, deep, high = (side + HAIR for side in size)
    if z > high:
        return None
    if max(x, y) > np.hypot(wide, deep):
        return None  # longer than from corner to corner, so its rim needn't be looked for
    flat = points[:, axes[:2]]
    try:
        rim = flat[ConvexHull(flat).vertices]
    except QhullError:
        return None
    angles = np.radians(np.arange(180))
    across = rim[:, :1] * np.cos(angles) - rim[:, 1:] * np.sin(angles)
    along = rim[:, :1] * np.sin(angles) + rim[:, 1:] * np.cos(angles)
    left = np.minimum(wide - np.ptp(across, axis=0), deep - np.ptp(along, axis=0))  # at the side where it is tighter
    best = int(left.argmax())
    return best if left[best] >= 0 else None


def _over(sides: Sequence[float], size: Size) -> tuple[float, str]:
    """By how many mm in all, and in words."""

    too_much = np.maximum(np.subtract(sides, size), 0)
    says = [f"{max(by, 0.1):.1f}".removesuffix(".0") + f" mm too {way}" for by, way in zip(too_much, ("wide", "deep", "high"), strict=True) if by > HAIR]
    return float(too_much.sum()), " and ".join(filter(None, (", ".join(says[:-1]), *says[-1:])))
