"""The parts as they are printed: each turned onto its side, all of them side by side."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from ..engine.stl import Triangle
from ..printers.fit import goes
from ..printers.printer import Room, Size
from .named import Part
from .rays import box_of

APART_MM = 5.0  # between two parts on the bed: a brim fits in, and one can take them off one by one
# What the design's x, y and z become when this side of the part comes to lie at the bottom. Each is a turn, none a mirror.
TURNED: dict[str, tuple[tuple[int, int, int], ...]] = {
    "bottom": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "top": ((1, 0, 0), (0, -1, 0), (0, 0, -1)),
    "left": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
    "right": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
    "front": ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
    "back": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
}


def lying(part: Part) -> list[Triangle]:
    """The part on its side, its foot at z = 0. One that is not turned stays where it was drawn, only that it comes down."""

    faces = on_bed(np.asarray(part.triangles, dtype=np.float64), part.lies_on)
    return [(tuple(a), tuple(b), tuple(c)) for a, b, c in faces.tolist()]


def on_bed(corners: np.ndarray, side: str) -> np.ndarray:
    turned = corners @ np.array(TURNED[side], dtype=np.float64).T
    turned[:, :, 2] -= turned[:, :, 2].min()
    return np.round(turned, 5) + 0.0


class Place(NamedTuple):
    """Where a part goes on the bed: the middle of its shadow, and whether it is turned by a quarter to fit better."""

    bed: int  # 0 is the first. When not all fit on one, the others lie beside it
    x: float
    y: float
    quarter: bool


def side_by_side(sizes: Sequence[tuple[float, float]], bed: tuple[float, float]) -> list[Place]:
    """Rows of parts, the deepest first, on as few beds as that takes. What is larger than a bed gets one of its own."""

    # Rows about as long as all of them are deep: then they lie in the middle of the bed, where it is warmest.
    together = 1.45 * sum((wide + APART_MM) * (deep + APART_MM) for wide, deep in sizes) ** 0.5
    best: list[Place] = []
    for longest in (min(together, bed[0]), bed[0]):
        for along in (True, False):  # the long side of each along its row, or across it
            turned = [_quarter(size, along, bed) for size in sizes]
            places = _in_rows([size[::-1] if turn else size for size, turn in zip(sizes, turned, strict=True)], turned, bed, longest)
            if not best or _beds(places) < _beds(best):
                best = places
    return best


def _quarter(size: tuple[float, float], along: bool, bed: tuple[float, float]) -> bool:
    """Whether to turn it, so that its long side lies as it should, or at least so that it fits."""

    wanted = abs(size[0] - size[1]) > 0.01 and (size[0] > size[1]) != along
    return not wanted if goes(size if wanted else size[::-1], bed) and not goes(size[::-1] if wanted else size, bed) else wanted


def _beds(places: list[Place]) -> int:
    return 1 + max(place.bed for place in places)


def _in_rows(sizes: Sequence[Sequence[float]], turned: Sequence[bool], bed: tuple[float, float], longest: float) -> list[Place]:
    beds: list[list[list[int]]] = [[[]]]
    for at in sorted(range(len(sizes)), key=lambda one: (-sizes[one][1], -sizes[one][0], one)):
        for row in (row for rows in beds for row in rows):
            if not row or _long(row, sizes) + APART_MM + sizes[at][0] <= longest:
                row.append(at)
                break
        else:
            rows = next((rows for rows in beds if _deep(rows, sizes) + APART_MM + sizes[at][1] <= bed[1]), None)
            if rows is None:
                beds.append(rows := [])
            rows.append([at])
    places: list[Place | None] = [None] * len(sizes)
    for number, rows in enumerate(beds):
        y = (bed[1] - _deep(rows, sizes)) / 2
        for row in rows:
            x, deepest = (bed[0] - _long(row, sizes)) / 2, max(sizes[at][1] for at in row)
            for at in row:
                places[at] = Place(number, x + sizes[at][0] / 2, y + deepest / 2, turned[at])
                x += sizes[at][0] + APART_MM
            y += deepest + APART_MM
    return places  # type: ignore[return-value]  # each has got its place


def _long(row: list[int], sizes: Sequence[Sequence[float]]) -> float:
    return sum(sizes[at][0] for at in row) + APART_MM * (len(row) - 1)


def _deep(rows: list[list[int]], sizes: Sequence[Sequence[float]]) -> float:
    return sum(max(sizes[at][1] for at in row) for row in rows) + APART_MM * (len(rows) - 1)


class Laid(NamedTuple):
    parts: list[tuple[str, list[Triangle], Place]]  # each around x = 0 and y = 0, its foot at z = 0
    beds: int
    too_large: list[str]  # these don't fit on any bed, not even alone


class Layout(NamedTuple):
    places: list[Place]
    beds: int
    too_large: list[str]


def layout(parts: Sequence[Part], corners: Sequence[tuple[np.ndarray, np.ndarray]], bed: Size, margin: float = 0) -> Layout:
    # A brim occupies room on every side of each part, including between neighbours.
    sizes = [tuple(float(side) for side in high - low + (2 * margin, 2 * margin, 0)) for low, high in corners]
    if len(parts) == 1 and goes(sizes[0], bed):
        places = [Place(0, bed[0] / 2, bed[1] / 2, False)]
    else:
        places = side_by_side([(size[0], size[1]) for size in sizes], bed[:2])
    too_large = [part.name for part, size in zip(parts, sizes, strict=True) if not (goes(size, bed) or goes((size[1], size[0], size[2]), bed))]
    return Layout(places, _beds(places), too_large)


def laid(parts: Sequence[Part], bed: Size, *, margin: float = 0) -> Laid:
    """All parts as they go into one file for the printer."""

    turned = [on_bed(np.asarray(part.triangles, dtype=np.float64), part.lies_on) for part in parts]
    corners = [box_of(each) for each in turned]
    plan = layout(parts, corners, bed, margin)
    ready = []
    for part, each, (low, high), place in zip(parts, turned, corners, plan.places, strict=True):
        middle = (low + high) / 2
        each = each - np.array([middle[0], middle[1], 0.0])
        if place.quarter:
            each = np.stack([-each[..., 1], each[..., 0], each[..., 2]], axis=-1)
        ready.append((part.name, [tuple(map(tuple, face)) for face in (np.round(each, 5) + 0.0).tolist()], place))
    return Laid(ready, plan.beds, plan.too_large)


def in_words(names: Sequence[str]) -> str:
    """ "Box", "Box and Lid", "Box, Lid and Foot" """

    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))


def says(on_it: Laid | Layout, room: Room) -> str:
    """Whether they go onto the bed, in a sentence."""

    if on_it.too_large:
        return f"{in_words([f'“{name}”' for name in on_it.too_large])} {'are' if len(on_it.too_large) > 1 else 'is'} larger than {room.says}. “Will it print?” says by how much."
    if on_it.beds > 1:
        return f"They don't all fit on one bed of {room.size[0]:g} × {room.size[1]:g} mm, so print them in {on_it.beds} goes. In the 3MF, what comes later lies beside the bed."
    return f"All of them fit side by side on {room.says}."
