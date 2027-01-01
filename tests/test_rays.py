"""The compiled scan must give exactly the same answers as the NumPy scan."""

import numpy as np
import pytest
from test_designs import box_of

from open_maker.parts import apart, fit, rays, trace


def test_boxes_are_measured_once_for_all_directions(monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.parts.measure import measure
    from open_maker.parts.named import Part

    parts = [Part(str(i), box_of((0, 0, i), (1, 1, i + 1))) for i in range(8)]
    calls = 0
    original = rays.box_of

    def counted(mesh):
        nonlocal calls
        calls += 1
        return original(mesh)

    monkeypatch.setattr(rays, "box_of", counted)
    monkeypatch.setattr(fit, "between", lambda *_: fit.Fit(0, 0, None, 0))
    measured = measure(parts)
    assert len(measured.steps) == len(parts)
    assert calls == len(parts)


@pytest.mark.skipif(trace._scan is None, reason="Run tools/build_rays.py to compare the two scans")
@pytest.mark.parametrize("axis", range(3))
def test_same_surfaces_gaps_and_obstructions(axis: int, monkeypatch: pytest.MonkeyPatch) -> None:
    box = np.asarray(box_of((0, 0, 0), (1, 1, 1)), dtype=float)
    direction = np.eye(3)[axis]
    samples = np.array([-0.1, 0, 0.25, 0.5, 0.7, 1, 1.1])
    lines = rays.Lines(axis, samples, samples)
    for mesh in (box, box[::-1], box[1:], box[:, ::-1], np.vstack((box, box + direction)), np.vstack((box, box + 0.4)), apart.turned(box, [(0, 0, 0), (1, 2, 3)], 25)):
        assert trace.stretches(mesh, *lines) is not None
        first = rays.through(mesh, lines)
        other = box + direction * 1.1
        measured = fit.between(mesh, other, direction), apart.standing(mesh, other)
        with monkeypatch.context() as slow:
            slow.setattr(trace, "_scan", None)
            slow.setattr(trace, "_merge", None)
            for got, expected in zip(first, rays.through(mesh, lines), strict=True):
                np.testing.assert_array_equal(got, expected)
            assert measured == (fit.between(mesh, other, direction), apart.standing(mesh, other))


@pytest.mark.skipif(trace._merge is None, reason="Run tools/build_rays.py to test the native merge")
def test_native_neighbours_keep_the_first_part_first_on_ties() -> None:
    # On line 0 the second part lies between two stretches of the first. On line 1 both start together.
    adjacent = trace.neighbours(np.array([0, 0, 1]), np.array([0.0, 2.0, 0.0]), np.array([0, 1]), np.array([1.0, 0.0]))
    assert adjacent is not None
    left, right = adjacent
    np.testing.assert_array_equal(left, [0, 3, 2])
    np.testing.assert_array_equal(right, [3, 1, 4])


def test_a_deep_stack_is_still_measured_in_full() -> None:
    mesh = np.asarray([face for z in range(90) for face in box_of((0, 0, z * 2), (1, 1, z * 2 + 1))], dtype=float)
    lines = rays.Lines(2, np.array([0.3]), np.array([0.8]))
    assert trace.stretches(mesh, *lines) is None
    inside = rays.through(mesh, lines)
    np.testing.assert_array_equal(inside.begin, np.arange(0, 180, 2))
    np.testing.assert_array_equal(inside.end, np.arange(1, 180, 2))
