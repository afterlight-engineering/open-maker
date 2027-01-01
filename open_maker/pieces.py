"""One print may be several pieces: a box with its lid on a hinge, a chain, four feet beside each other.

That is fine as long as each of them lies on the bed or is held by another one. What decides whether a hinge turns is the air
between them, so it is measured here where it is narrowest. The other half of that is a hinge that is stuck: it is one piece,
and still has a pin with air all around it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from .engine.closed import SMALLEST_PIECE_MM3, bodies
from .engine.stl import Triangle
from .parts import rays

ON_THE_BED_MM = 0.05
HELD_MM = 1.0  # a piece that begins in the air is carried by another one that is so close
CROWD = 200  # more pieces than this are counted, and not measured one by one
TOUCH_MM = 0.02
NARROW_MM = 0.7  # the air around a pin is less than this
AROUND_MM2 = 5.0  # so much of it on both sides of something, along two axes, and that something is a pin
LEFT_OVER_MM3 = 3.0  # nobody draws a piece of this size on purpose
CRUMB_MM3 = 30.0  # nor one of this size inside another that is many times as large

Spot = tuple[float, float, float]


class Pieces(NamedTuple):
    count: int
    hanging: list[Spot]  # nothing carries these
    left_over: list[Spot]  # and these are tiny
    joined: bool  # some of them touch, or are in the same place, so they print as one
    air_mm: float | None  # at the narrowest place between two of them, and about how much there is around a pin that is stuck. None when nothing is near
    air_at: Spot | None
    stuck: bool  # one piece, with something in it that has narrow air all around


def look(triangles: Sequence[Triangle] | np.ndarray) -> Pieces:
    corners = np.asarray(triangles, dtype=np.float64)
    of_face, volumes = bodies(corners)
    whole = [body for body in np.argsort(-volumes) if volumes[body] > SMALLEST_PIECE_MM3]
    if not len(whole):  # inside out, or hardly there: a shape from somebody else may be anything
        return Pieces(0, [], [], False, None, None, False)
    each = [corners[of_face == body] for body in whole]
    boxes = [rays.box_of(one) for one in each]
    for hollow in np.flatnonzero(volumes < 0):  # it belongs to the smallest piece that it lies in
        mine = corners[of_face == hollow]
        low, high = rays.box_of(mine)
        around = [at for at, (its_low, its_high) in enumerate(boxes) if (its_low <= low).all() and (its_high >= high).all()]
        if around:
            each[around[-1]] = np.concatenate([each[around[-1]], mine])
    if len(each) > CROWD:
        return Pieces(len(each), [], [], False, None, None, False)
    near, joined, captive = _between(each)
    stuck = len(each) == 1 and captive is not None
    air, at = (captive, None) if stuck else _narrowest(each, near)
    held = {body for pair in joined for body in pair} | {body for one, other, gap, _ in near if gap <= HELD_MM for body in (one, other)}
    bed = min(float(low[2]) for low, _ in boxes) + ON_THE_BED_MM
    middles = [tuple(round(float(side), 1) + 0.0 for side in (low + high) / 2) for low, high in boxes]
    hanging = [middles[body] for body, (low, _) in enumerate(boxes) if low[2] > bed and body not in held]
    left_over = [middles[at] for at, body in enumerate(whole) if at and _nobody_meant(volumes[body], at, boxes, volumes[whole])]
    return Pieces(len(each), hanging, left_over, bool(joined), air, at, stuck)  # type: ignore[arg-type]


def carried_mm2(triangles: Sequence[Triangle] | np.ndarray, steepest: float) -> float:
    """How much of what looks down stands on another solid, so that it only seems to hang in the air."""

    corners = np.asarray(triangles, dtype=np.float64)
    of_face, volumes = bodies(corners)
    lines = rays.grid(2, *rays.box_of(corners), 160)
    if lines is None or len(volumes) > CROWD or not (volumes > 0).any():
        return 0.0
    each = [rays.through(corners[of_face == body], lines) for body in range(len(volumes)) if volumes[body] > 0]
    if len(each) == 1:
        line, begin, end, into, _ = each[0]
    else:
        line, begin, end, into = (np.concatenate(some) for some in zip(*[(one.line, one.begin, one.end, one.into) for one in each], strict=True))
        order = np.lexsort((begin, line))
        line, begin, end, into = line[order], begin[order], end[order], into[order]
    top = np.maximum.accumulate(end + line * 1e6) - line * 1e6  # the highest that is reached on this line so far
    down = -into[1:, 2]
    stands = (line[1:] == line[:-1]) & (begin[1:] <= top[:-1] + TOUCH_MM) & (down > steepest)
    return float((lines.cell / down[stands]).sum())


def _nobody_meant(volume: float, at: int, boxes: Sequence[tuple[np.ndarray, np.ndarray]], volumes: np.ndarray) -> bool:
    low, high = boxes[at]
    inside = any((its_low < low).all() and (its_high > high).all() and its > 200 * volume for (its_low, its_high), its in zip(boxes[:at], volumes[:at], strict=True))
    return volume < LEFT_OVER_MM3 or (volume < CRUMB_MM3 and inside)


Near = tuple[int, int, float, np.ndarray]  # two pieces, about how much air is between them there, and a place on the first


def _between(each: Sequence[np.ndarray]) -> tuple[list[Near], set[tuple[int, int]], float | None]:
    """What straight lines through all of them meet: places where two pieces are near each other, which are in the same place, and how
    much air is around something that has it on all sides."""

    low, high = rays.box_of(np.concatenate(each))
    near: list[Near] = []
    joined: set[tuple[int, int]] = set()
    around: list[np.ndarray] = []
    for axis in range(3):
        lines = rays.grid(axis, low - 0.01, high + 0.01, 160)
        if lines is None:
            continue
        some = [rays.through(one, lines) for one in each]
        whose = np.repeat(range(len(each)), [len(one.line) for one in some])
        if len(some) == 1:
            line, begin, end, into, out = some[0]
        else:
            line, begin, end, into, out = (np.concatenate(parts) for parts in zip(*some, strict=True))
            order = np.lexsort((begin, line))
            line, begin, end, into, out, whose = (one[order] for one in (line, begin, end, into, out, whose))
        gap = begin[1:] - end[:-1]
        after, others = line[1:] == line[:-1], whose[1:] != whose[:-1]
        slant = (np.abs(out[:-1, axis]) + np.abs(into[1:, axis])) / 2
        air = gap * slant
        for at in np.flatnonzero(after & others & (gap < -TOUCH_MM)):
            joined.add(_pair(whose[at], whose[at + 1]))
        a, b = rays.ACROSS[axis]
        for at in _best(np.flatnonzero(after & others & (gap >= -TOUCH_MM) & (air < 2 * HELD_MM)), air, whose):
            place = np.zeros(3)
            place[[axis, a, b]] = end[at], lines.u[line[at] % len(lines.u)], lines.v[line[at] // len(lines.u)]
            near.append((int(whose[at]), int(whose[at + 1]), float(max(air[at], 0)), place))
        facing = np.einsum("ij,ij->i", out[:-1], into[1:]) < -0.9
        narrow = after & facing & (gap > TOUCH_MM) & (air < NARROW_MM) & (np.abs(out[:-1, axis]) > 0.5)
        both = narrow[1:] & narrow[:-1]  # in front of it and behind it
        if float(np.count_nonzero(both)) * lines.cell > AROUND_MM2:
            around.append(np.minimum(air[1:], air[:-1])[both])
    return near, joined, float(np.quantile(np.concatenate(around), 0.1)) if len(around) >= 2 else None


def _pair(one: int, other: int) -> tuple[int, int]:
    return min(int(one), int(other)), max(int(one), int(other))


def _best(found: np.ndarray, air: np.ndarray, whose: np.ndarray, most: int = 24) -> np.ndarray:
    """The narrowest places, and of each two pieces at least one."""

    found = found[np.argsort(air[found])]
    pairs = np.stack([np.minimum(whose[found], whose[found + 1]), np.maximum(whose[found], whose[found + 1])], axis=1)
    first = np.unique(pairs, axis=0, return_index=True)[1] if len(found) else found
    return np.unique(np.concatenate([found[: most // 2], found[:: max(1, len(found) // (most // 2))], found[first]]))


def _narrowest(each: Sequence[np.ndarray], near: list[Near]) -> tuple[float | None, Spot | None]:
    """A line only says about where it is narrow. From there one goes back and forth between both surfaces, each time to the nearest point."""

    least, where = np.inf, None
    for pair in {_pair(one, other) for one, other, _, _ in near}:
        points = np.array([place for one, other, _, place in near if _pair(one, other) == pair])
        for step in range(5):
            far, points = _nearest(points, each[pair[step % 2]])
        best = int(np.argmin(far))
        if far[best] < least:
            least, where = float(far[best]), tuple(round(float(side), 1) + 0.0 for side in points[best])
    return (None, None) if where is None else (least, where)  # type: ignore[return-value]


def _nearest(points: np.ndarray, corners: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each point the nearest one on a surface, and how far away that is."""

    far, found = np.full(len(points), np.inf), points.copy()
    a, ab, ac = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    dot = lambda one, other: np.einsum("ij,ij->i", one, other)  # noqa: E731
    aa, bb, mix = dot(ab, ab), dot(ac, ac), dot(ab, ac)
    flat = np.maximum(aa * bb - mix * mix, 1e-18)
    for at, point in enumerate(points):
        to = point - a
        d1, d2 = dot(to, ab), dot(to, ac)
        s, t = (bb * d1 - mix * d2) / flat, (aa * d2 - mix * d1) / flat
        inside = (s >= 0) & (t >= 0) & (s + t <= 1)
        # Beside the triangle the nearest point lies on one of its three sides.
        on_ab, on_ac = np.clip(d1 / np.maximum(aa, 1e-18), 0, 1), np.clip(d2 / np.maximum(bb, 1e-18), 0, 1)
        on_bc = np.clip((dot(to - ab, ac - ab)) / np.maximum(aa + bb - 2 * mix, 1e-18), 0, 1)
        choices = [(s, t), (on_ab, 0 * on_ab), (0 * on_ac, on_ac), (1 - on_bc, on_bc)]
        for number, (u, v) in enumerate(choices):
            there = a + ab * u[:, None] + ac * v[:, None]
            away = np.linalg.norm(there - point, axis=1)
            if number == 0:
                away = np.where(inside, away, np.inf)
            best = int(np.argmin(away))
            if away[best] < far[at]:
                far[at], found[at] = away[best], there[best]
    return far, found
