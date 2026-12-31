"""Straight lines through closed parts: where each goes in and where it comes out again.

Everything that has to be known about two parts can be read off such lines: whether they overlap, how much air is between
them, and whether one stands in the other's way. It takes a fraction of a second, needs nothing but NumPy, and does not
mind how a surface was cut into triangles.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import NamedTuple

import numpy as np

from . import trace

AT_ONCE = 3_000_000  # pairs of a triangle and a line that are looked at together
ACROSS = ((1, 2), (2, 0), (0, 1))  # what is left and up when one looks along x, y or z


class Lines(NamedTuple):
    """A grid of lines along one axis, as many as ``len(u) * len(v)``."""

    axis: int
    u: np.ndarray
    v: np.ndarray

    @property
    def cell(self) -> float:
        """What one of them stands for, in square millimetres."""

        return float((self.u[1] - self.u[0]) * (self.v[1] - self.v[0]))


class Inside(NamedTuple):
    """The stretches of the lines that lie inside a part, sorted by line and then along it."""

    line: np.ndarray
    begin: np.ndarray
    end: np.ndarray
    into: np.ndarray  # how the surface faces where the line goes in, as a unit vector
    out: np.ndarray  # and where it comes out


def grid(axis: int, low: np.ndarray, high: np.ndarray, fine: int = 120) -> Lines | None:
    """Lines through the box from ``low`` to ``high``. ``None`` if it has no width.

    None of them goes through the middle or along an edge, where a corner or a seam of the parts would be likely.
    """

    (a, b), sides = ACROSS[axis], []
    step = max(high[a] - low[a], high[b] - low[b]) / fine
    for side in (a, b):
        wide = float(high[side] - low[side])
        if wide < 0.02:
            return None
        count = int(np.clip(np.ceil(wide / step), 12, fine))
        sides.append(low[side] + (np.arange(count) + 0.4837) * wide / count + 0.000137)
    return Lines(axis, *sides)


def through(corners: np.ndarray, lines: Lines) -> Inside:
    """``corners`` are the triangles of one closed part, as an array of n x 3 x 3."""

    line, begin, end, into, out = stretches(corners, lines)
    faces = normals(corners)
    return Inside(line, begin, end, faces[into], faces[out])


def normals(corners: np.ndarray) -> np.ndarray:
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    return cross / np.maximum(np.linalg.norm(cross, axis=1, keepdims=True), 1e-12)


def stretches(corners: np.ndarray, lines: Lines) -> tuple[np.ndarray, ...]:
    """As in through, with face numbers in place of normals. Obstructions need only the distances."""

    if (hits := trace.stretches(corners, *lines)) is not None:
        return hits
    a, b = ACROSS[lines.axis]
    u, v, along = corners[:, :, a], corners[:, :, b], corners[:, :, lines.axis]
    first_u, last_u = np.searchsorted(lines.u, u.min(axis=1)), np.searchsorted(lines.u, u.max(axis=1), side="right")
    first_v, last_v = np.searchsorted(lines.v, v.min(axis=1)), np.searchsorted(lines.v, v.max(axis=1), side="right")
    area = (u[:, 1] - u[:, 0]) * (v[:, 2] - v[:, 0]) - (u[:, 2] - u[:, 0]) * (v[:, 1] - v[:, 0])
    near = np.flatnonzero((last_u > first_u) & (last_v > first_v) & (np.abs(area) > 1e-12))
    wide = (last_u - first_u)[near]
    pairs = wide * (last_v - first_v)[near]
    lines_hit, at, faces = [], [], []
    for some in _portions(pairs):
        face = np.repeat(near[some], pairs[some])
        ends = np.cumsum(pairs[some])
        up, right = np.divmod(np.arange(ends[-1]) - np.repeat(ends - pairs[some], pairs[some]), np.repeat(wide[some], pairs[some]))
        column, row = first_u[face] + right, first_v[face] + up
        pu, pv = lines.u[column] - u[face, 0], lines.v[row] - v[face, 0]
        second = (pu * (v[face, 2] - v[face, 0]) - (u[face, 2] - u[face, 0]) * pv) / area[face]
        third = ((u[face, 1] - u[face, 0]) * pv - pu * (v[face, 1] - v[face, 0])) / area[face]
        hit = (second >= 0) & (third >= 0) & (second + third <= 1)
        face, second, third = face[hit], second[hit], third[hit]
        lines_hit.append((row * len(lines.u) + column)[hit])
        at.append(along[face, 0] + second * (along[face, 1] - along[face, 0]) + third * (along[face, 2] - along[face, 0]))
        faces.append(face)
    if not lines_hit:
        return np.zeros(0, dtype=np.int64), np.zeros(0), np.zeros(0), np.zeros(0, dtype=int), np.zeros(0, dtype=int)
    line, where, face = np.concatenate(lines_hit), np.concatenate(at), np.concatenate(faces)
    goes_in = area[face] < 0  # the surface looks towards where the line comes from
    order = np.lexsort((goes_in, where, line))  # where two bodies touch, out of the one comes before into the other
    line, where, face, goes_in = line[order], where[order], face[order], goes_in[order]
    # How many solids it is in at once: a part may be made of several that overlap, and is still one thing. It begins where the first of them
    # does, and ends where it has left them all.
    many = np.bincount(line)
    begins = np.cumsum(many) - many
    step = np.where(goes_in, 1, -1)
    so_far = np.concatenate([[0], np.cumsum(step)])
    after = so_far[1:] - so_far[begins[line]]
    before = after - step
    # A line that met a seam exactly may have been counted twice there, and then it doesn't come out even. Such a line is left out.
    wrong = (np.bincount(line, weights=step, minlength=len(many)) != 0) | (np.bincount(line, weights=after < 0, minlength=len(many)) > 0)
    left = ~wrong[line] & ((goes_in & (before == 0)) | (~goes_in & (after == 0)))
    line, where, face = line[left], where[left], face[left]
    return line[::2], where[::2], where[1::2], face[::2], face[1::2]


def _portions(numbers: np.ndarray) -> Iterator[slice]:
    until, start = np.cumsum(numbers), 0
    while start < len(numbers):
        stop = max(start + 1, int(np.searchsorted(until, (until[start - 1] if start else 0) + AT_ONCE, side="right")))
        yield slice(start, stop)
        start = stop


def box_of(corners: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    axes = np.ascontiguousarray(corners.reshape(-1, 3).T)
    return axes.min(axis=1), axes.max(axis=1)


def shared(one: np.ndarray, other: np.ndarray, axis: int, reach: float = 0.0, fine: int = 120) -> Lines | None:
    """Lines along ``axis`` where both parts could be met. With ``reach`` also those that miss one of them by as much."""

    (low_a, high_a), (low_b, high_b) = box_of(one), box_of(other)
    return grid(axis, np.maximum(low_a, low_b) - reach, np.minimum(high_a, high_b) + reach, fine)


def overlap_mm3(one: np.ndarray, other: np.ndarray, fine: int = 60) -> float:
    """How much of the two parts is in the same place."""

    lines = shared(one, other, 2, fine=fine)
    return 0.0 if lines is None else float(sum(np.maximum(0.0, np.minimum(a_end, b_end) - np.maximum(a_begin, b_begin)).sum() for a_begin, a_end, b_begin, b_end in _on_the_same(through(one, lines), through(other, lines)))) * lines.cell


def _on_the_same(one: Inside, other: Inside) -> Iterator[Sequence[np.ndarray]]:
    """Every stretch of the one with every stretch of the other on the same line."""

    count = int(max(one.line.max(initial=-1), other.line.max(initial=-1))) + 1
    if not count:
        return
    many = np.bincount(other.line, minlength=count)
    begins = np.cumsum(many) - many
    for nth in range(int(many.max(initial=0))):
        with_it = many[one.line] > nth
        its = begins[one.line[with_it]] + nth
        yield one.begin[with_it], one.end[with_it], other.begin[its], other.end[its]
