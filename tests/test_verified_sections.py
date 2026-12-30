"""Sample a fixed section through a gap between two blocks, without a CAD worker."""

import pytest
from test_designs import box_of

from open_maker.engine.errors import MakerError
from open_maker.parts.named import Part
from open_maker.verified import sections

LEFT = box_of((-8, -5, 0), (-2, 5, 3))
RIGHT = box_of((2, -5, 0), (8, 5, 3))
GAP = LEFT + RIGHT
CHECK = {"metric": "section", "axis": "x", "u": 0.13, "v": 1.1, "count": 4, "edge": 1, "min": -2.05, "max": -1.95}


def test_same_extents_but_different_cut() -> None:
    changed = box_of((-8, -5, 0), (-1, 5, 3)) + RIGHT
    checks = [CHECK, {**CHECK, "edge": 2, "min": 2, "max": 2}]
    for mesh, expected in [(GAP, [("pass", -2), ("pass", 2)]), (changed, [("fail", -1), ("pass", 2)])]:
        rows = sections.evaluate(checks, mesh, ())
        assert [(r["status"], r["measured"]) for r in rows] == expected
        assert all(r["unit"] == "mm" and r["code"] and r["hint"] for r in rows)
        assert all(check.items() <= row.items() for check, row in zip(checks, rows, strict=True))


def test_named_part_uses_cyclic_coordinates() -> None:
    pieces = (Part("Base", LEFT), Part("Other", RIGHT))
    y = {**CHECK, "part": "Base", "axis": "y", "u": 1.1, "v": -4, "count": 2, "min": 4.99, "max": 5.01}
    z = {**y, "axis": "z", "u": -4, "v": 1.1, "min": 3, "max": 3}
    rows = sections.evaluate([y, z, {**z, "part": "Other"}], GAP, pieces)
    assert [r["measured"] for r in rows] == [5, 3, None]


def test_unavailable_sections_do_not_pass() -> None:
    part = Part("Base", GAP)
    for mesh, pieces, extra in [
        ([], (), {}),
        (LEFT, (), {}),
        (GAP, (), {"u": 9}),
        (GAP, (), {"part": "Missing"}),
        (GAP, (part,), {}),
        (GAP, (part._replace(bends={"at": 45}),), {"part": "Base"}),
        (GAP, (part._replace(on="Arm"),), {"part": "Base"}),
        (LEFT, (part,), {"part": "Base"}),
        (GAP, (part._replace(triangles=RIGHT + LEFT),), {"part": "Base"}),
        (GAP + [((0, 0, float("nan")),) * 3], (), {}),
        (GAP * (sections.MAX_TRIANGLES // len(GAP) + 1), (), {}),
    ]:
        (row,) = sections.evaluate([{**CHECK, **extra}], mesh, pieces)
        assert row["status"] == "not_checked" and row["measured"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"count": 3},
        {"count": 0},
        {"edge": 4},
        {"edge": -1},
        {"edge": True},
        {"axis": "xy"},
        {"u": float("inf")},
        {"v": False},
        {"part": None},
        {"part": " "},
        {"field": "extra"},
        {"metric": "size_x"},
        {"min": 1},
        {"max": float("nan")},
    ],
)
def test_bad_sections_rejected_as_a_group(bad: dict) -> None:
    with pytest.raises(MakerError):
        sections.validate([CHECK, {**CHECK, **bad}])


def test_opening_checks_location_and_span():
    for centre, span, ok in [(0, 4, True), (1, 4, False), (0, 3, False)]:
        rows = sections.evaluate(sections.opening("x", 0.13, 1.1, centre, span, 0.02), GAP, ())
        assert all(r["status"] == "pass" for r in rows) == ok
    with pytest.raises(MakerError):
        sections.opening("x", 0.13, 1.1, 0, 3, 2)


@pytest.mark.parametrize("count", [13, 24, 99, 100, 101, 256])
def test_section_on_last_named_piece(count: int) -> None:
    parts = [Part(f"Pad {i}", box_of((i * 3, -5, 0), (i * 3 + 2, 5, 3))) for i in range(count)]
    mesh = [triangle for part in parts for triangle in part.triangles]
    x = (count - 1) * 3
    check = {**CHECK, "part": parts[-1].name, "count": 2, "min": x + 2, "max": x + 2}
    row, = sections.evaluate([check], mesh, parts)
    assert row["status"] == "pass" and row["measured"] == x + 2
    malformed = [*parts, Part("Empty", [])]
    assert sections.evaluate([check], mesh, malformed)[0]["status"] == "not_checked"
