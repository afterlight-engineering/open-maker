"""A short ceiling between two walls is drawn across by the printer, so it doesn't hang in the air. A wide one, or a lip with
nothing on its far side, still does."""

from __future__ import annotations

import numpy as np

from open_maker import checks

LONG_MM = 20.0


def along_y(outline: list[tuple[float, float]], caps: list[tuple[float, float, float, float]]) -> list:
    """A solid drawn as an outline in x and z, counterclockwise, pulled ``LONG_MM`` along y. ``caps`` are the rectangles
    (x, z, x, z) that close its two ends."""

    triangles = []
    for (a, b), (c, d) in zip(outline, outline[1:] + outline[:1], strict=True):
        quad = [(a, 0.0, b), (c, 0.0, d), (c, LONG_MM, d), (a, LONG_MM, b)]
        triangles += _outward([quad[0], quad[1], quad[2]], (d - b, 0.0, a - c)) + _outward([quad[0], quad[2], quad[3]], (d - b, 0.0, a - c))
    for x0, z0, x1, z1 in caps:
        for y, way in ((0.0, -1.0), (LONG_MM, 1.0)):
            corners = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
            triangles += _outward([corners[0], corners[1], corners[2]], (0.0, way, 0.0)) + _outward([corners[0], corners[2], corners[3]], (0.0, way, 0.0))
    return triangles


def _outward(triangle: list, normal: tuple[float, float, float]) -> list:
    a, b, c = (np.array(one) for one in triangle)
    return [tuple(triangle)] if np.dot(np.cross(b - a, c - a), normal) > 0 else [(triangle[0], triangle[2], triangle[1])]


def arch(gap: float) -> list:
    """Two feet 5 mm wide with a channel of ``gap`` between them, 10 mm high, under a roof 3 mm thick."""

    right = 5 + gap
    outline = [(0, 0), (5, 0), (5, 10), (right, 10), (right, 0), (right + 5, 0), (right + 5, 13), (0, 13)]
    return along_y(outline, [(0, 0, 5, 10), (right, 0, right + 5, 10), (0, 10, right + 5, 13)])


def hangs(triangles: list) -> dict[str, str]:
    return next(one for one in checks.look(triangles) if one["id"] == "hangs")


def test_a_short_channel_is_bridged_and_says_how_wide() -> None:
    row = hangs(arch(2.5))
    assert row["status"] == "good"
    assert "It bridges 2.5 mm at most, 0.5 cm² of it, which prints without supports." in row["says"]


def test_a_wide_ceiling_still_hangs() -> None:
    row = hangs(arch(30))
    assert row["status"] == "look" and row["says"].startswith("6.0 cm² hang in the air")


def test_a_lip_with_nothing_on_its_far_side_still_hangs() -> None:
    outline = [(0, 0), (5, 0), (5, 10), (13, 10), (13, 13), (0, 13)]
    row = hangs(along_y(outline, [(0, 0, 5, 10), (0, 10, 13, 13)]))
    assert row["status"] == "look" and "bridges" not in row["says"]


def test_the_slicer_is_told_the_same() -> None:
    assert checks.on_the_bed(arch(2.5))[1] == 0.0
    assert checks.on_the_bed(arch(30))[1] > 0.0


def test_a_face_that_only_leans_out_doesnt_ask_the_slicer_for_supports() -> None:
    """The photo face of a lithophane, as the 3MF is written (parts/save.py): it leans out a step at a time, so it isn't hanging."""

    wide = arch(30)
    assert checks.on_the_bed(wide)[1] > 0
    assert checks.on_the_bed(wide, (range(len(wide)), 2.2)) == (checks.on_the_bed(wide)[0], 0.0)


def test_on_a_large_mesh_fewer_ceilings_are_looked_at(monkeypatch) -> None:  # noqa: ANN001
    """Each ceiling looked at goes through every triangle, so on a lithophane of a million that would take minutes."""

    looked = []
    monkeypatch.setattr(checks, "_reach", lambda triangles, *_: looked.append(len(triangles)) or np.inf)
    monkeypatch.setattr(checks, "MOST_WORK", 2 * len(arch(2.5)))  # two ceilings
    corners = np.asarray(arch(2.5), dtype=np.float64)
    _, area, on_it, down = checks._measured(corners)
    checks._bridged(corners, area, (down > checks.STEEPEST) & ~on_it)
    assert 0 < len(looked) <= 2 * len(checks.ACROSS) * 2  # each one both ways, in each direction
