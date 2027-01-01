"""Do two parts go together? Whether they are in the same place anywhere, and how much air is between them.

What counts is the air at the sides, between surfaces that slide past each other when one comes off: a lid that lies on the
rim of its box touches it there, and should. It is measured left and right, and in front and behind, and shared out: a drawer
that lies on its rail has all of its air above. A printed lid needs about 0.2 to 0.4 mm of it on every side.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from . import rays, trace

REACH_MM = 3.0  # surfaces further from each other than this have nothing to do with each other
SAME_PLACE_MM = 0.04  # less than this is how round things are drawn with straight lines
TIGHT_MM, LOOSE_MM, BESIDE_MM = 0.175, 0.425, 1.5
ENOUGH_MM2, HARDLY_MM2 = 4.0, 0.5  # with less of a side the number isn't certain, and with less than that there is no side


class Fit(NamedTuple):
    overlap_mm3: float
    deep_mm: float  # how far they are inside each other
    air_mm: float | None  # at the sides. None if nothing holds them there
    nearest_mm: float | None  # None if no surface of the one has one of the other close by
    little_mm: float | None = None  # the air at the sides where there is too little of them to be sure, as around a short, thin pin


def between(one: np.ndarray, other: np.ndarray, way: np.ndarray) -> Fit:
    """``way``: the direction in which the one comes off the other."""

    sides: list[float] = []  # the air to the left and right of each axis, shared out
    little: list[float] = []
    nearest, deep, overlap = [], [], 0.0
    normals = None
    for axis in range(3):
        lines = rays.shared(one, other, axis, REACH_MM)
        if lines is None:
            continue
        a, start, stop, entry, exit_a = rays.stretches(one, lines)
        b, its_start, its_stop, its_entry, exit_b = rays.stretches(other, lines)
        if not len(a) or not len(b):
            continue
        adjacent = trace.neighbours(a, start, b, its_start)
        if adjacent is None:
            line = np.concatenate((a, b))
            order = np.lexsort((np.concatenate((start, its_start)), line))
            here, there = order[:-1], order[1:]
            after = (line[here] == line[there]) & ((here < len(a)) != (there < len(a)))
            here, there = here[after], there[after]
        else:
            here, there = adjacent
        if not len(here):
            continue
        # Only the faces next to the other part need their normals looked up.
        if normals is None:
            normals = np.concatenate((rays.normals(one), rays.normals(other)))
        begin, end = np.concatenate((start, its_start)), np.concatenate((stop, its_stop))
        into = np.concatenate((entry, its_entry + len(one)))
        out = np.concatenate((exit_a, exit_b + len(one)))
        leaves, meets = normals[out[here]], normals[into[there]]
        gap = begin[there] - end[here]

        inside = gap < -SAME_PLACE_MM
        if inside.any():
            shared = np.minimum(end[here], end[there])[inside] - begin[there][inside]
            nearer = np.where(end[here] < end[there], here, there)[inside]
            slant = np.maximum(np.abs(meets[inside, axis]), np.abs(normals[out[nearer], axis]))
            overlap = max(overlap, float(shared.sum()) * lines.cell)
            deep.append(float(np.quantile(shared * slant, 0.75)))

        facing = (gap >= -SAME_PLACE_MM) & (gap <= REACH_MM) & (np.einsum("ij,ij->i", leaves, meets) < -0.9)
        facing &= np.argmax(np.abs(leaves), axis=1) == axis  # each surface is measured along the axis that it looks to most
        slant = np.abs(leaves[facing, axis])
        far = np.maximum(gap[facing], 0) * (slant + np.abs(meets[facing, axis])) / 2
        nearest.extend(far.min(initial=np.inf, keepdims=True))
        # The first of the two is on the left once and on the right once, unless it is only held from one side.
        first, slides = here[facing] < len(a), np.abs(leaves[facing] @ way) < 0.5
        for least, found in ((ENOUGH_MM2, sides), (HARDLY_MM2, little)):
            left, right = (_tightest(far[some], lines.cell / slant[some], least) for some in (slides & first, slides & ~first))
            if left is not None and right is not None:
                found.append((left + right) / 2)
                break
    close = min(nearest, default=np.inf)
    return Fit(overlap, min(deep, default=0.0), min(sides, default=None), 0.0 if overlap else float(close) if np.isfinite(close) else None, min(little, default=None))


def _tightest(air: np.ndarray, area: np.ndarray, least_mm2: float) -> float | None:
    """The air at the place where it is tightest, if that place is large enough to matter."""

    if area.sum() < least_mm2:
        return None
    order = np.argsort(air)
    air, reached = air[order], np.cumsum(area[order])
    least = air[int(np.searchsorted(reached, min(10.0, 0.1 * reached[-1])))]
    near = air <= least + 0.12
    return float(air[int(np.searchsorted(reached, reached[near][-1] / 2))])


def in_the_same_place(fit: Fit) -> bool:
    return fit.overlap_mm3 > 0.5 and fit.deep_mm > 0.05


def says(fit: Fit) -> tuple[bool, str]:
    """Whether that is good, and what it means, in a sentence or two."""

    if in_the_same_place(fit):
        return False, f"They are in the same place, by about {max(fit.deep_mm, 0.1):.1f} mm. Printed like this they don't go together."
    if fit.air_mm is None and fit.little_mm is not None and fit.little_mm < TIGHT_MM:
        return False, "They meet in a place too small to measure well, with hardly any air at its sides, like a thin pin in its hole. Look at it: 0.2 to 0.4 mm goes together well."
    if fit.air_mm is None or fit.air_mm > BESIDE_MM:
        return True, "They touch, and don't get in each other's way. Nothing holds them at the sides."
    air = f"{round(fit.air_mm / 0.05) * 0.05:.2g} mm of air"
    if fit.air_mm < 0.025:
        return False, "Too tight: there is no air between them. A lid needs 0.2 to 0.4 mm on every side."
    if fit.air_mm < TIGHT_MM:
        return False, f"Too tight: only {air} on every side. 0.2 to 0.4 mm goes together well."
    if fit.air_mm > LOOSE_MM:
        return False, f"Loose: {air} on every side, so it can wobble. 0.2 to 0.4 mm fits better."
    return True, f"{air} on every side. That goes together well."
