"""How each solid of a design travels while one of its sizes goes through its range: the crank turns, the wings beat.

Drawing a design takes seconds, and a film needs thirty pictures in each. But the solids of a machine are stiff. So a few
drawings are enough: every solid is found again in each of them, and what lies between is worked out as a curve that comes back
to where it began. Two gears may be one part of a design and still turn against each other, so it is about solids, not parts.

A solid is found by its own shape and never by its place in the file, because each drawing lays its triangles anew: first its
middle and its axes, then corner on corner. What looks the same in several ways, such as a gear or a pin, goes on as it did
before. That is why the second drawing is taken close to the first: from it one sees how fast everything sets out.

A solid that is not found again changes its shape. That is said, and nothing is made up for it: it stays as it was drawn.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, NamedTuple

import numpy as np
from scipy.spatial import cKDTree

from ..engine.closed import bodies

STEPS = 12  # so many drawings over one round. With half of them the finest rods of a real design were half a millimetre off
SOON = 1 / 96  # of a round: where the second drawing is
ON_MM = 0.06  # a corner that lies so close to one of the other drawing lies on it
FOUND = 0.6  # so many of its corners have to do that
ALIKE = 0.03
STILL_MM = 1e-3
_SEED = 1

Matrix = np.ndarray


class Solid:
    def __init__(self, part: str, k: int, triangles: np.ndarray, first: int = 0) -> None:
        self.part, self.k, self.first, self.many = part, k, first, len(triangles)
        self.corners = np.unique(np.round(triangles.reshape(-1, 3), 3), axis=0)
        near = self.corners.mean(0)
        a, b, c = (triangles[:, at] - near for at in range(3))
        volumes = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6
        self.volume = float(volumes.sum()) or 1e-9
        self.middle = near + (volumes[:, None] * (a + b + c)).sum(0) / 4 / self.volume
        a, b, c = (triangles[:, at] - self.middle for at in range(3))
        spread = sum(np.einsum("i,ij,ik->jk", volumes, one, one) for one in (a, b, c, a + b + c)) / 20
        self.long, self.axes = np.linalg.eigh((spread + spread.T) / 2)
        if np.linalg.det(self.axes) < 0:
            self.axes[:, 0] *= -1
        self.near = cKDTree(self.corners - self.middle)


def solids(triangles: np.ndarray, parts: Sequence[tuple[str, int]]) -> list[Solid]:
    """``parts``: the name of each and how many triangles are its own, one after the other. None: the design is in one."""

    found, at = [], 0
    for name, many in parts or [("", len(triangles))]:
        own = triangles[at : at + many]
        of_face, _ = bodies(own)
        for k, body in enumerate(dict.fromkeys(of_face.tolist())):
            its = np.flatnonzero(of_face == body)
            found.append(Solid(name, k, own[its], at + int(its[0])))
        at += many
    return found


class Found(NamedTuple):
    share: float  # of its corners that lie on one of the other's
    turn: Matrix
    many: int  # in how many ways it looks the same


def find(one: Solid, other: Solid, guess: Matrix) -> Found:
    """How ``one`` is turned to become ``other``. ``guess``: how it would be turned by now if it went on as before."""

    a, b = one.corners - one.middle, other.near
    if len(a) == b.n and np.abs(a - b.data).max() < ON_MM and np.allclose(guess, np.eye(3), atol=0.02):
        return Found(1.0, np.eye(3), 1)
    some = np.random.default_rng(_SEED)
    few = a[some.choice(len(a), min(160, len(a)), replace=False)]
    more = a[some.choice(len(a), min(700, len(a)), replace=False)]
    turns = [guess, *_by_axes(one, other)]
    fits = np.array([np.exp(-((b.query(few @ turn.T)[0] / 0.8) ** 2)).mean() for turn in turns])
    best = np.flatnonzero(fits > fits.max() - 0.12)
    like_guess = np.array([np.trace(turns[at] @ guess.T) for at in best])
    chosen = {*best[np.argsort(-fits[best])[:5]].tolist(), *best[np.argsort(-like_guess)[:4]].tolist()}
    tried = [_closer(more, b, turns[at]) for at in sorted(chosen)]
    top = max(share for share, _ in tried)
    alike = [(share, turn) for share, turn in tried if share > top - ALIKE]
    share, turn = max(alike, key=lambda said: float(np.trace(said[1] @ guess.T)))
    different = sum(np.trace(turn @ said.T) < 3 - 1e-3 for _, said in alike)
    return Found(share, turn, 1 + int(different))


def _by_axes(one: Solid, other: Solid) -> list[Matrix]:
    """The turns that lay its axes on the other's. A solid that is round about one axis can be turned about it in any way."""

    turns = [other.axes @ np.diag(signs) @ one.axes.T for signs in ((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1))]
    long = one.long / one.long.max()
    for i, j, k in ((0, 1, 2), (1, 2, 0)):
        if abs(long[i] - long[j]) < 0.02:
            return [about(other.axes[:, k], angle) @ turn for turn in turns for angle in np.arange(0, 2 * np.pi, np.pi / 60)]
    return turns


def _closer(a: np.ndarray, b: cKDTree, turn: Matrix) -> tuple[float, Matrix]:
    """Corner on corner, each time with those that lie close enough."""

    way = np.zeros(3)
    for reach in (3, 1.5, 0.6, 0.25, 0.1, 0.1):
        far, at = b.query(a @ turn.T + way)
        near = far <= max(reach, float(np.quantile(far, 0.3)))
        if near.sum() < 4:
            break
        turn, way = _laid(a[near], b.data[at[near]])
    return float((b.query(a @ turn.T + way)[0] < ON_MM).mean()), turn


def _laid(a: np.ndarray, b: np.ndarray) -> tuple[Matrix, np.ndarray]:
    """The turn and the way that lay these corners on those, as well as it goes."""

    middle, onto = a.mean(0), b.mean(0)
    u, _, v = np.linalg.svd((a - middle).T @ (b - onto))
    turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
    return turn, onto - turn @ middle


def about(axis: np.ndarray, angle: float) -> Matrix:
    x, y, z = axis
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * cross + (1 - math.cos(angle)) * cross @ cross


# From the places to a curve


def travels(drawn: dict[float, list[Solid]], fine: Sequence[Solid] | None = None, stands: float = 0.0) -> list[dict[str, Any]]:
    """What the page needs of each solid. ``drawn``: the solids at each place of the round, from 0 to 1.

    ``fine``: the solids of the version itself. They are what is seen, and the others only say how they travel. ``stands``: where in
    the round the version was drawn.
    """

    begin = drawn[0.0]
    order = sorted(place for place in drawn if place != SOON)
    said = []
    for solid in begin:
        seen = _follow(solid, order, [_again(solid, drawn[place]) for place in order], _again(solid, drawn.get(SOON, [])))
        said.append(_describe(solid, seen and _curve(solid, *seen), seen is None, fine, len(order), stands))
    return said


def _describe(solid: Solid, way: dict[str, Any] | None, changes: bool, fine: Sequence[Solid] | None, steps: int, stands: float) -> dict[str, Any]:
    own = solid
    if fine:
        turn, move = pose({"middle": solid.middle, "way": way}, steps, stands)
        own = _itself(solid, fine, turn @ solid.middle + move)
    return {"part": own.part, "k": own.k, "first": own.first, "triangles": own.many, "middle": _short(solid.middle), "changes": changes, "way": way}


class Pieces:
    """The same from place to place, for what goes in jerks. The places need not be evenly spread, and more can be added."""

    def __init__(self, drawn: dict[float, list[Solid]]) -> None:
        self.begin = drawn[0.0]
        order = sorted(place for place in drawn if place != SOON)
        self.known: list[dict[float, tuple[Matrix, np.ndarray]] | None] = []
        for solid in self.begin:
            seen = _follow(solid, order, [_again(solid, drawn[place]) for place in order], _again(solid, drawn.get(SOON, [])))
            self.known.append(dict(zip(order, zip(seen[0], seen[1], strict=True), strict=True)) if seen else None)

    def add(self, place: float, drawing: Sequence[Solid]) -> float:
        """One more drawing. Says how many millimetres the farthest solid was from where it was expected."""

        worst = 0.0
        for at, (solid, known) in enumerate(zip(self.begin, self.known, strict=True)):
            if known is None:
                continue
            turn, move = pose({"middle": solid.middle, "way": self._way(solid, known)}, 0, place)
            other = _again(solid, drawing)
            found = other and find(solid, other, turn)
            if not other or not found or found.share < FOUND:
                self.known[at] = None
                continue
            known[place] = (found.turn, other.middle)
            some = solid.corners[:: max(1, len(solid.corners) // 200)]
            worst = max(worst, float(np.linalg.norm(some @ turn.T + move - ((some - solid.middle) @ found.turn.T + other.middle), axis=1).max()))
        return worst

    def travels(self, fine: Sequence[Solid] | None = None, stands: float = 0.0) -> list[dict[str, Any]]:
        return [_describe(solid, known and self._way(solid, known), known is None, fine, 0, stands) for solid, known in zip(self.begin, self.known, strict=True)]

    @staticmethod
    def _way(solid: Solid, known: dict[float, tuple[Matrix, np.ndarray]]) -> dict[str, Any] | None:
        order = sorted(known)
        return _places(solid, order, [known[place][0] for place in order], np.array([known[place][1] for place in order]))


def off(said: Sequence[dict[str, Any]], steps: int, share: float, begin: Sequence[Solid], real: Sequence[Solid]) -> float:
    """How many millimetres the farthest solid is from where a real drawing has it. Its corners say it, so a wrong turn shows as well."""

    worst = 0.0
    for one, solid in zip(said, begin, strict=True):
        other = _again(solid, real)
        if one["changes"] or other is None:
            continue
        turn, move = pose(one, steps, share)
        some = solid.corners[:: max(1, len(solid.corners) // 200)]
        worst = max(worst, float(np.quantile(other.near.query(some @ turn.T + move - other.middle)[0], 0.9)))
    return worst


def aside(begin: Sequence[Solid], line: Sequence[Sequence[Solid]]) -> list[list[list[float]]]:
    """Where a second size takes each solid, such as one that pulls the design apart: x, y, z and the turn as four numbers, at each place of ``line``.

    It goes for every place of the round, because the two sizes of a machine hardly ever get in each other's way.
    """

    said = []
    for solid in begin:
        turn, middle, spots = np.eye(3), solid.middle, []
        for drawing in line:
            other = _again(solid, drawing)
            found = find(solid, other, turn) if other else None
            if other and found and found.share >= FOUND:
                turn, middle = found.turn, other.middle
            spots.append([*_short(middle - solid.middle, 4), *_short(_four(turn), 6)])
        said.append(spots)
    return said


def _again(solid: Solid, others: Sequence[Solid]) -> Solid | None:
    """The one in another drawing that it can be: of the same part and as large. Of several that are, the one at its place in the part."""

    same = [one for one in others if one.part == solid.part and abs(one.volume - solid.volume) <= 0.02 * abs(solid.volume) + 1]
    return min(same, key=lambda one: (one.k != solid.k, abs(one.volume - solid.volume)), default=None)


def _follow(solid: Solid, places: list[float], others: list[Solid | None], soon: Solid | None) -> tuple[list[Matrix], np.ndarray, np.ndarray] | None:
    turns, middles, at_first = [np.eye(3)], [solid.middle], np.zeros(3)
    fast = np.zeros(3)  # how it turns now: the axis, as long as the angle that it would make in a whole round
    if soon:
        first = find(solid, soon, np.eye(3))
        if first.share >= FOUND:
            axis, angle = _axis_angle(first.turn)
            fast = axis * angle / SOON
            at_first = fast * (places[1] - places[0])
    for before, place, other in zip(places, places[1:], others[1:], strict=False):
        if other is None:
            return None
        much = float(np.linalg.norm(fast)) * (place - before)
        found = find(solid, other, about(fast / np.linalg.norm(fast), much) @ turns[-1] if much > 1e-9 else turns[-1])
        if found.share < FOUND:
            return None
        if found.many < 5:  # a plain gear looks the same after each tooth, so it goes on as it set out
            axis, angle = _axis_angle(found.turn @ turns[-1].T)
            fast = axis * angle / (place - before)
        turns.append(found.turn)
        middles.append(other.middle)
    return turns, np.array(middles), at_first


def _curve(solid: Solid, turns: list[Matrix], middles: np.ndarray, at_first: np.ndarray) -> dict[str, Any] | None:
    """Whole turns about one axis, and what is left of the turning and all of the way as waves.

    ``at_first``: how much it would turn from one place to the next if it went on as it set out.
    """

    steps = len(turns)
    four = np.array([_four(turn) for turn in turns])
    spread = four[:, 1:].T @ four[:, 1:]
    axis = np.linalg.eigh(spread)[1][:, -1]
    fast = float(at_first @ axis)
    goes_on = np.arange(steps) * (fast if abs(fast) > 2 else 0.0)  # with few drawings a fast gear is half a turn further in the next one
    angles = np.unwrap([2 * math.atan2(one[1:] @ axis, one[0]) - more for one, more in zip(four, goes_on, strict=True)]) + goes_on
    if np.abs(angles).max() < 1e-4 and np.linalg.norm(middles - middles[0], axis=1).max() < STILL_MM:
        return None
    whole = round((angles[-1] + (angles[-1] - angles[-2])) / (2 * math.pi)) if steps > 2 else 0
    left = np.array([_times(_four(about(axis, -2 * math.pi * whole * at / steps)), one) for at, one in enumerate(four)])
    for at in range(1, steps):  # the same turn has two signs, and a curve needs the one that goes on
        if left[at] @ left[at - 1] < 0:
            left[at] *= -1
    return {"axis": _short(axis, 7), "turns": whole, "turn": _waves(left), "at": _waves(middles)}


def _places(solid: Solid, places: Sequence[float], turns: list[Matrix], middles: np.ndarray) -> dict[str, Any] | None:
    """Where it is at each place: its middle, and its turn as four numbers. The last one is the first again, one round later."""

    fours = [_four(turn) for turn in turns]
    fours.append(fours[0])
    for at in range(1, len(fours)):  # the same turn has two signs, and between two places it has to go the short way
        if fours[at] @ fours[at - 1] < 0:
            fours[at] = -fours[at]
    if np.linalg.norm(middles - middles[0], axis=1).max() < STILL_MM and all(abs(four[0]) > 1 - 1e-9 for four in fours):
        return None
    spots = [[*_short(middle, 4), *_short(four, 6)] for middle, four in zip([*middles, middles[0]], fours, strict=True)]
    return {"places": [*[round(place, 6) for place in places], 1.0], "spots": spots}


def between(places: Sequence[float], values: np.ndarray, share: float) -> np.ndarray:
    """What lies between two places: smooth, and never beyond them (``web/src/inuse/tracks.ts`` does the same)."""

    wide = np.diff(places)
    steep = np.diff(values, axis=0) / wide[:, None]

    def middle(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        both = a * b > 0
        return np.where(both, 2 * a * b / np.where(both, a + b, 1), 0)

    at = min(len(wide) - 1, max(0, int(np.searchsorted(places, share, side="right")) - 1))
    # it goes round, so before the first piece is the last one. After one turn the four numbers may have the other sign
    same = np.where(np.arange(values.shape[1]) < 3, 1, np.sign(values[0, 3:] @ values[-1, 3:]) or 1)
    left = middle(steep[at - 1] * (same if at == 0 else 1), steep[at])
    right = middle(steep[at], steep[(at + 1) % len(wide)] * (same if at == len(wide) - 1 else 1))
    s, w = (share - places[at]) / wide[at], wide[at]
    a, b = values[at], values[at + 1]
    return (1 + 2 * s) * (1 - s) ** 2 * a + s * (1 - s) ** 2 * w * left + s * s * (3 - 2 * s) * b + s * s * (s - 1) * w * right


def _waves(values: np.ndarray) -> list[list[list[float]]]:
    waves = np.fft.rfft(values, axis=0) / len(values)
    return [[_short(one, 6) for one in waves.real], [_short(one, 6) for one in waves.imag]]


def at_share(waves: Sequence[Sequence[Sequence[float]]], steps: int, share: float) -> np.ndarray:
    """The same sum that the page makes for each picture (``web/src/inuse/ways.ts``)."""

    real, imag = np.asarray(waves[0]), np.asarray(waves[1])
    k = np.arange(len(real))
    twice = np.where((k == 0) | ((steps % 2 == 0) & (k == steps // 2)), 1, 2)[:, None]
    turn = 2 * np.pi * k * share
    return (twice * (real * np.cos(turn)[:, None] - imag * np.sin(turn)[:, None])).sum(0)


def pose(said: dict[str, Any], steps: int, share: float) -> tuple[Matrix, np.ndarray]:
    """The turn and the way of one solid after this share of a round."""

    way, middle = said["way"], np.asarray(said["middle"])
    if not way:
        return np.eye(3), np.zeros(3)
    if "places" in way:
        now = between(way["places"], np.asarray(way["spots"]), share % 1)
        turn = _nine(now[3:])
        return turn, now[:3] - turn @ middle
    turn = about(np.asarray(way["axis"]), 2 * math.pi * way["turns"] * share) @ _nine(at_share(way["turn"], steps, share))
    return turn, at_share(way["at"], steps, share) - turn @ middle


def _itself(solid: Solid, fine: Sequence[Solid], middle: np.ndarray) -> Solid:
    """The same solid in the version: there it is drawn finely, and stands where the version has it."""

    same = [one for one in fine if one.part == solid.part] or list(fine)
    return min(same, key=lambda one: float(np.linalg.norm(one.middle - middle)) + 50 * abs(one.volume - solid.volume) / max(1.0, abs(solid.volume)))


def _axis_angle(turn: Matrix) -> tuple[np.ndarray, float]:
    four = _four(turn)
    much = float(np.linalg.norm(four[1:]))
    return (four[1:] / much, 2 * math.atan2(much, four[0])) if much > 1e-9 else (np.array([0.0, 0.0, 1.0]), 0.0)


def _four(turn: Matrix) -> np.ndarray:
    """The turn as four numbers (a quaternion, w first), with w not below zero."""

    k = np.array([
        [turn[0, 0] + turn[1, 1] + turn[2, 2], 0, 0, 0],
        [turn[2, 1] - turn[1, 2], turn[0, 0] - turn[1, 1] - turn[2, 2], 0, 0],
        [turn[0, 2] - turn[2, 0], turn[1, 0] + turn[0, 1], turn[1, 1] - turn[0, 0] - turn[2, 2], 0],
        [turn[1, 0] - turn[0, 1], turn[2, 0] + turn[0, 2], turn[2, 1] + turn[1, 2], turn[2, 2] - turn[0, 0] - turn[1, 1]],
    ])  # fmt: skip
    four = np.linalg.eigh(k, UPLO="L")[1][:, -1]
    return -four if four[0] < 0 else four


def _nine(four: np.ndarray) -> Matrix:
    w, x, y, z = four / np.linalg.norm(four)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ])  # fmt: skip


def _times(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    w, v = a[0] * b[0] - a[1:] @ b[1:], a[0] * b[1:] + b[0] * a[1:] + np.cross(a[1:], b[1:])
    return np.array([w, *v])


def _short(values: np.ndarray, digits: int = 5) -> list[float]:
    return (np.round(values, digits) + 0.0).tolist()
