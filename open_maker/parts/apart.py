"""How a design comes apart: in which direction each part comes off, in which order, and how far.

A part can go in a direction if nothing is ahead of it there. That is looked up with straight lines, for the six
directions along x, y and z. First goes what is free, then what was behind it. Where nothing is free, as with a lid that is
screwed on, the way with the least in it is taken.
"""

from __future__ import annotations

import math
from collections.abc import Container, Mapping, Sequence
from typing import Any, NamedTuple

import numpy as np

from . import rays
from .named import WAYS, Part

TOUCH_MM = 0.05  # two surfaces this close to each other touch, and do not stand in each other's way
A_LITTLE = 0.01  # of what two parts have in common along a direction. Less than this ahead is a snap or a seam


class Step(NamedTuple):
    """Where a part goes while the slider moves from 0, together, to 1, apart."""

    move: tuple[float, float, float]  # millimetres, when it has arrived. The part that carries it has a way of its own, and this one goes along
    begins: float
    ends: float


class Standing(NamedTuple):
    """How two parts stand to each other along one axis, in square millimetres of what lies in one line."""

    common: float
    up: float  # so much of the other one is ahead when the first goes along the axis
    down: float  # and when it goes the other way


Pairs = dict[tuple[int, int], tuple[Standing, ...]]


def standing(one: np.ndarray, other: np.ndarray) -> tuple[Standing, ...]:
    return tuple(_along(one, other, axis) for axis in range(3))


def _along(one: np.ndarray, other: np.ndarray, axis: int) -> Standing:
    lines = rays.shared(one, other, axis)
    if lines is None:
        return Standing(0, 0, 0)
    ends = []
    for corners in (one, other):
        inside, first, last = rays.through(corners, lines), np.full(len(lines.u) * len(lines.v), np.inf), np.full(len(lines.u) * len(lines.v), -np.inf)
        np.minimum.at(first, inside.line, inside.begin)
        np.maximum.at(last, inside.line, inside.end)
        ends.append((first, last))
    (first, last), (its_first, its_last) = ends
    both = np.isfinite(first) & np.isfinite(its_first)
    return Standing(*(float(np.count_nonzero(some)) * lines.cell for some in (both, both & (its_last > first + TOUCH_MM), both & (its_first < last - TOUCH_MM))))


def pairs(corners: Sequence[np.ndarray]) -> Pairs:
    """An axial ray can hit both parts only if their boxes overlap on the other two axes.

    Keep one row of candidate tests in memory. A distant part in line still obstructs removal.
    """
    if not corners:
        return {}
    boxes = np.asarray([rays.box_of(c) for c in corners])
    low, high = boxes[:, 0], boxes[:, 1]
    found: Pairs = {}
    for one in range(len(corners) - 1):
        after = one + 1
        common = (low[after:] <= high[one]) & (high[after:] >= low[one])
        for offset in np.flatnonzero(common.sum(axis=1) >= 2):
            other = after + int(offset)
            found[one, other] = standing(corners[one], corners[other])
    return found


def _ahead(how: Pairs, one: int, other: int, way: str) -> tuple[float, float]:
    """How much of ``other`` is ahead when ``one`` goes there, and how much of it is left behind."""

    pair = how.get((min(one, other), max(one, other)))
    if pair is None:
        return 0.0, 0.0
    axis = int(np.flatnonzero(WAYS[way])[0])
    stand = pair[axis]
    # What is in the way of the first going up is what is in the way of the second going down.
    ahead = stand.up if (WAYS[way][axis] > 0) == (one < other) else stand.down
    return (ahead if ahead > max(A_LITTLE * stand.common, 0.5) else 0.0), stand.common - ahead


def best_way(how: Pairs, corners: Sequence[np.ndarray], one: int, others: Sequence[int], wanted: str | None = None) -> tuple[str, float]:
    """The direction in which ``one`` comes off the ``others``, and how much is in its way there. ``wanted``: what its program says."""

    low, high = rays.box_of(corners[one])
    from_them = (low + high) / 2 - np.mean([np.mean(rays.box_of(corners[other]), axis=0) for other in others], axis=0)
    from_them = from_them / max(float(np.linalg.norm(from_them)), 1e-9)
    found = []
    for way, step in WAYS.items():
        ahead, behind = np.sum([_ahead(how, one, other, way) for other in others], axis=0)
        axis = int(np.flatnonzero(step)[0])
        shadow = float(np.prod(np.delete(high - low, axis))) or 1.0
        good = min(behind / shadow, 1.0) + 0.3 * float(from_them @ np.array(step)) + (0.1 if way == "up" else 0.0) + (2.0 if way == wanted else 0.0)
        found.append((float(ahead) / shadow, -good, way, float(ahead)))
    # Free is free. Among the free ones, the one that leads straight away from the others.
    _, _, way, ahead = min(found)
    return way, ahead


def steps(parts: Sequence[Part], corners: Sequence[np.ndarray], how: Pairs, near: Container[tuple[int, int]]) -> list[Step]:
    """``near``: which parts have something to do with each other. The legs of a table stay when its top is off."""

    boxes = [rays.box_of(one) for one in corners]
    lowest = min(float(low[2]) for low, _ in boxes)
    # What everything stands on stays where it is.
    stays = min(range(len(parts)), key=lambda one: (parts[one].opens is not None, boxes[one][0][2] > lowest + 1, -float(np.prod(boxes[one][1] - boxes[one][0]))))
    left, gone, ways, stage = set(range(len(parts))), [], {}, {}
    while held := [one for one in sorted(left - {stays}) if any((min(one, other), max(one, other)) in near for other in left - {one})]:
        # What still carries another one waits until that is off.
        held = [one for one in held if not carried(parts, one) & left - {one}] or held
        ways |= {one: best_way(how, corners, one, sorted(left - {one}), _wanted(parts[one])) for one in held}
        # Of those that are free the highest goes first. If none is, the one with the least in its way.
        one = min(held, key=lambda one: (ways[one][1], -boxes[one][1][2], one))
        way = ways[one][0]
        left.remove(one)
        # It has to wait for whatever was in its way, unless that goes ahead of it in the same direction.
        stage[one] = max((stage[other] + (ways[other][0] != way) for other in gone if _ahead(how, one, other, way)[0]), default=0)
        gone.append(one)
    air = float(np.clip(0.16 * np.linalg.norm(np.max([high for _, high in boxes], axis=0) - np.min([low for low, _ in boxes], axis=0)), 5, 40))
    moves = {one: np.zeros(3) for one in left}  # each by itself
    there = dict(moves)  # and with those that carry it
    names = {part.name: at for at, part in enumerate(parts)}
    for one in reversed(gone):
        step = np.array(WAYS[ways[one][0]], dtype=np.float64)
        along = there.get(names[parts[one].on], np.zeros(3)) if parts[one].on else np.zeros(3)  # type: ignore[index]
        mine = (boxes[one][0] + along, boxes[one][1] + along)
        far = max((until_clear(mine, boxes[other], there[other], step) for other in there), default=0.0)
        moves[one] = step * round(max(far, 0.0) + air, 1)
        there[one] = along + moves[one]
        for other in gone[: gone.index(one)]:
            if stage[other] == stage[one] and ways[other][0] != ways[one][0] and _meet(boxes, one, other, moves[one], np.array(WAYS[ways[other][0]])):
                stage[one] = stage[other] + 1
    # A stage may have been pushed back, so they are counted anew.
    count = max(stage.values(), default=0) + 1
    return [Step(tuple(float(side) for side in moves[one]), stage.get(one, 0) / count, (stage.get(one, 0) + 1) / count) for one in range(len(parts))]


def _wanted(part: Part) -> str | None:
    return part.opens.get("to") if part.opens else None


def until_clear(box: tuple[np.ndarray, np.ndarray], other: tuple[np.ndarray, np.ndarray], moved: np.ndarray, step: np.ndarray) -> float:
    """How far a box has to go until the other one lies behind it. 0 when it passes beside it."""

    axis = int(np.flatnonzero(step)[0])
    low, high = other[0] + moved, other[1] + moved
    beside = np.delete((box[0] >= high - 0.01) | (box[1] <= low + 0.01), axis)
    if beside.any():
        return 0.0
    return float(high[axis] - box[0][axis] if step[axis] > 0 else box[1][axis] - low[axis])


def _meet(boxes: Sequence[tuple[np.ndarray, np.ndarray]], one: int, other: int, move: np.ndarray, way: np.ndarray) -> bool:
    """Whether two that go in different directions at the same time could run into each other outside."""

    far = max(float(np.linalg.norm(high - low)) for low, high in boxes)
    swept = [(np.minimum(boxes[at][0], boxes[at][0] + go), np.maximum(boxes[at][1], boxes[at][1] + go)) for at, go in ((one, move), (other, way * far))]
    (low, high), (its_low, its_high) = swept
    return bool((np.minimum(high, its_high) - np.maximum(low, its_low) > 0.5).all())


# Opening


def turned(corners: np.ndarray, edge: Sequence[Sequence[float]] | np.ndarray, degrees: float) -> np.ndarray:
    """Turned around the line through two points."""

    point, along = np.array(edge[0], dtype=np.float64), np.array(edge[1], dtype=np.float64) - np.array(edge[0], dtype=np.float64)
    along = along / np.linalg.norm(along)
    angle, out = np.radians(degrees), corners - point
    return point + out * np.cos(angle) + np.cross(along, out) * np.sin(angle) + along * (out @ along)[..., None] * (1 - np.cos(angle))


def opened(part: Part, corners: np.ndarray, how_far: float, sense: int = 1) -> np.ndarray:
    """The part, opened as its program says. ``how_far`` goes from 0 to 1."""

    if part.opens is None:
        return corners
    if "turn" in part.opens:
        return turned(corners, part.opens["round"], sense * part.opens["turn"] * how_far)
    return corners + np.array(WAYS[part.opens["to"]], dtype=np.float64) * part.opens["by"] * how_far


ON_THE_WAY = (0.12, 0.35, 0.65, 1.0)
EXTRA_TURNS = 32  # extra mesh checks shared by a joint and all the parts it carries


def opening(parts: Sequence[Part], corners: Sequence[np.ndarray], at: int) -> tuple[dict[str, Any], str | None]:
    """How the page moves it, and the name of a part that it runs into on its way.

    A program says how far a lid turns and round which edge. Which way round is found out here: the one with less in its way.
    """

    along = carried(parts, at)
    part, others = parts[at], [other for other in range(len(parts)) if other not in along]
    before = [rays.overlap_mm3(corners[at], corners[other]) for other in others]

    def in_the_way(sense: int) -> list[float]:
        on_its_way = [opened(part, corners[at], far, sense) for far in ON_THE_WAY]
        return [max(rays.overlap_mm3(there, corners[other]) for there in on_its_way) - was for other, was in zip(others, before, strict=True)]

    sense, found = 1, in_the_way(1)
    a_little = max(20.0, 0.01 * _volume(corners[at]))
    if "turn" in part.opens:  # type: ignore[operator]
        back = in_the_way(-1)
        if abs(sum(found) - sum(back)) > a_little:
            sense = 1 if sum(found) < sum(back) else -1
        else:  # nothing says which, so it goes away from the others
            middle = np.mean([np.mean(rays.box_of(corners[other]), axis=0) for other in others], axis=0)
            away = [float(np.linalg.norm(np.mean(rays.box_of(opened(part, corners[at], 0.5, way)), axis=0) - middle)) for way in (1, -1)]
            sense = 1 if away[0] >= away[1] else -1
        found = found if sense == 1 else back
        edge = np.array(part.opens["round"], dtype=np.float64)  # type: ignore[index]
        along = (edge[1] - edge[0]) / np.linalg.norm(edge[1] - edge[0])
        moves: dict[str, Any] = {"turn": sense * part.opens["turn"], "point": edge[0].tolist(), "along": along.tolist()}  # type: ignore[index]
    else:
        moves = {"move": (np.array(WAYS[part.opens["to"]], dtype=np.float64) * part.opens["by"]).tolist()}  # type: ignore[index]
    worst = int(np.argmax(found)) if found else 0
    if found and found[worst] > a_little:
        return moves, parts[others[worst]].name
    return moves, _obstruction(parts, corners, at, others, sense)


def _obstruction(parts: Sequence[Part], corners: Sequence[np.ndarray], at: int, others: Sequence[int], sense: int) -> str | None:
    """Test the chosen motion, including the handle and anything else it carries."""

    if not others:
        return None
    along = sorted(carried(parts, at))
    angles = at_first(parts)
    start = posed(parts, corners, angles) if angles else list(corners)
    opening = parts[at].opens
    if opening and "to" in opening:
        # A short stop can fit entirely between two samples. Also try the point
        # along the slide where the centres are closest, in the displayed pose.
        end = posed(parts, corners, angles, opening_at=(at, 1.0, sense))
        for one in along:
            delta = end[one][0, 0] - start[one][0, 0]
            square = float(delta @ delta)
            if square < TOUCH_MM**2:
                continue
            middle = np.mean(rays.box_of(start[one]), axis=0)
            for other in others:
                towards = np.mean(rays.box_of(start[other]), axis=0) - middle
                fraction = float(towards @ delta) / square
                if 0 < fraction < 1:
                    there = start.copy()
                    there[one] = start[one] + fraction * delta
                    if in_the_same_place(there, start, one, other):
                        return parts[other].name
    # The parent on its own was checked above. A joint can put it in a different pose.
    for far in (*ON_THE_WAY, 0.5):
        if len(along) == 1 and not angles and far in ON_THE_WAY:
            continue
        there = posed(parts, corners, angles, opening_at=(at, far, sense))
        for one in along:
            for other in others:
                if in_the_same_place(there, start, one, other):
                    return parts[other].name
    if opening and "turn" in opening:
        degrees = sense * opening["turn"]
        hit = _between(parts, at, start, start, along, others, opening["round"], min(0, degrees), max(0, degrees))
        if hit:
            return hit[1]
    return None


# Bending


def carried(parts: Sequence[Part], at: int) -> set[int]:
    """The part itself, and all that goes along when it moves."""

    found, names = {at}, {part.name: one for one, part in enumerate(parts)}
    while more := {one for one, part in enumerate(parts) if part.on and names[part.on] in found} - found:
        found |= more
    return found


def posed(parts: Sequence[Part], corners: Sequence[np.ndarray], angles: Mapping[int, float], *,
          opening_at: tuple[int, float, int] | None = None) -> list[np.ndarray]:
    """All of them, with some joints bent by so many degrees. The page does the same (`web/src/parts/pose.ts`)."""

    names = {part.name: one for one, part in enumerate(parts)}
    return [_placed(mine, at, parts, names, angles, opening_at) for at, mine in enumerate(corners)]


def _placed(mine: np.ndarray, joint: int | None, parts: Sequence[Part], names: Mapping[str, int], angles: Mapping[int, float],
            opening_at: tuple[int, float, int] | None = None) -> np.ndarray:
    """Points on a part, including a hinge, follow the parts carrying it."""

    while joint is not None:
        part = parts[joint]
        if opening_at and joint == opening_at[0]:
            mine = opened(part, mine, opening_at[1], opening_at[2])
        if part.bends and angles.get(joint):
            mine = turned(mine, part.bends["round"], angles[joint])
        joint = names[part.on] if part.on else None
    return mine


def at_first(parts: Sequence[Part]) -> dict[int, float]:
    return {at: part.bends["at"] for at, part in enumerate(parts) if part.bends}


def bending(parts: Sequence[Part], corners: Sequence[np.ndarray], at: int) -> tuple[str, str, float] | None:
    """What runs into what when this joint goes to its ends, the others as they stand at first. And at how many degrees."""

    bends, along = parts[at].bends, carried(parts, at)
    others = [other for other in range(len(parts)) if other not in along]
    if not bends or not others:
        return None
    low, high = bends["from"], bends["to"]
    # Keep existing reported angles first. Then check the saved pose and intermediate travel.
    samples = (low / 2, low, high / 2, high, bends["at"], low / 4, low * 0.75, high / 4, high * 0.75)
    angles = at_first(parts)
    for angle in dict.fromkeys(samples):
        there = posed(parts, corners, {**angles, at: angle})
        for one in sorted(along):
            for other in others:
                if in_the_same_place(there, corners, one, other):
                    return parts[one].name, parts[other].name, angle
    start = posed(parts, corners, {**angles, at: 0})
    return _between(parts, at, start, corners, sorted(along), others, bends["round"], low, high)


def _between(parts: Sequence[Part], at: int, start: list[np.ndarray], before: Sequence[np.ndarray],
             along: Sequence[int], others: Sequence[int], edge: Sequence[Sequence[float]], low: float, high: float) -> tuple[str, str, float] | None:
    """Try the angle at which the centres of two boxes come closest. Only the meshes can confirm a collision."""

    names = {part.name: one for one, part in enumerate(parts)}
    line = _placed(np.asarray(edge, dtype=np.float64), at, parts, names, at_first(parts))
    axis = line[1] - line[0]
    axis /= np.linalg.norm(axis)
    boxes = np.asarray([rays.box_of(part) for part in start])
    reach = np.linalg.norm(boxes[:, 1] - boxes[:, 0], axis=1) / 2
    centres = boxes.mean(axis=1) - line[0]
    height = centres @ axis
    radial = centres - height[:, None] * axis
    radii = np.linalg.norm(radial, axis=1)
    left = EXTRA_TURNS
    for one in along:
        # Each centre travels in a circle. Skip pairs whose enclosing spheres cannot meet anywhere on that circle.
        gap = np.hypot(height - height[one], radii - radii[one]) - reach - reach[one]
        directions = [radial[one]]
        if radii[one] < TOUCH_MM:
            # A bar pivoting at its centre can hit a stop with either end.
            spans = (boxes[one, 1] - boxes[one, 0])[:, None] * (np.eye(3) - np.outer(axis, axis))
            end = spans[np.argmax(np.linalg.norm(spans, axis=1))]
            directions = [end, -end]
        for direction in directions:
            tangent = np.cross(axis, direction)
            for other in others:
                if gap[other] > 0 or radii[other] < TOUCH_MM:
                    continue
                angle = math.degrees(math.atan2(tangent @ radial[other], direction @ radial[other]))
                angle = low + (angle - low) % 360  # a lid may turn more than half a circle
                if angle == 0 or angle > high:
                    continue
                there = start.copy()
                there[one] = turned(start[one], line, angle)
                if in_the_same_place(there, before, one, other):
                    return parts[one].name, parts[other].name, angle
                left -= 1
                if not left:
                    return None
    return None


def in_the_same_place(there: Sequence[np.ndarray], before: Sequence[np.ndarray], one: int, other: int) -> bool:
    """Whether two parts are in the same place there, more than they were as they are drawn."""

    (low, high), (its_low, its_high) = rays.box_of(there[one]), rays.box_of(there[other])
    if (np.minimum(high, its_high) - np.maximum(low, its_low) < TOUCH_MM).any():
        return False
    now = rays.overlap_mm3(there[one], there[other])
    a_little = max(20.0, 0.01 * min(_volume(before[one]), _volume(before[other])))
    return now > a_little and now - rays.overlap_mm3(before[one], before[other]) > a_little


def _volume(corners: np.ndarray) -> float:
    return abs(float(np.einsum("ij,ij->", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])))) / 6


def pulled(parts: Sequence[Part], corners: Sequence[np.ndarray], steps: Sequence[Step]) -> list[np.ndarray]:
    """All of them, as far apart as they go."""

    names, there = {part.name: at for at, part in enumerate(parts)}, []
    for at, mine in enumerate(corners):
        one: int | None = at
        while one is not None:
            mine = mine + np.array(steps[one].move)
            on = parts[one].on
            one = names[on] if on else None
        there.append(mine)
    return there
