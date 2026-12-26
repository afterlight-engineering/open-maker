"""A photo's panel has up to a million triangles. Where it is measured how the parts move and go together, its plain panel
stands in for it: the photo lies inside, so every answer is the same, and the steps open at once."""

from __future__ import annotations

import time

import numpy as np
import pytest

from open_maker import relief
from open_maker.engine.closed import is_closed
from open_maker.parts import measure, named
from open_maker.parts.named import Part, measured_as

SMALL = {"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25, "z": 8.0}
FLAT = {"style": "flat", "width": 80, "height": 60, "distance": 40}


def photo_panel(said: dict) -> np.ndarray:
    shape = relief.lithophane(said)
    columns, rows, _ = shape.window()
    rng = np.random.default_rng(3)
    return relief.triangles(rng.random((rows, columns)), shape)


def triangles_of(mesh: np.ndarray) -> list:
    return [tuple(map(tuple, face)) for face in mesh.tolist()]


def volume(mesh: np.ndarray) -> float:
    return float(np.einsum("ij,ij->i", mesh[:, 0], np.cross(mesh[:, 1], mesh[:, 2])).sum() / 6)


@pytest.mark.parametrize("said", [SMALL, FLAT])
def test_the_plain_panel_is_closed_and_every_photo_lies_inside_it(said: dict) -> None:
    plain = relief.envelope(relief.lithophane(said))
    assert len(plain) < 500
    assert is_closed(triangles_of(plain))
    assert volume(plain) > 0
    photo = photo_panel(said).reshape(-1, 3)
    low, high = plain.reshape(-1, 3).min(axis=0), plain.reshape(-1, 3).max(axis=0)
    assert (photo >= low - 1e-3).all() and (photo <= high + 1e-3).all()
    assert volume(photo_panel(said)) < volume(plain)


def test_a_photos_panel_is_measured_as_its_plain_panel_and_a_small_part_as_itself() -> None:
    photo = Part("Lithophane", triangles_of(photo_panel(SMALL)), relief=SMALL)
    assert len(photo.triangles) > named.STAND_IN_ABOVE
    assert len(measured_as(photo)) < 500
    plain = Part("Lithophane", triangles_of(relief.envelope(relief.lithophane(SMALL))), relief=SMALL)
    assert measured_as(plain) is plain.triangles
    box = Part("Box", [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))] * (named.STAND_IN_ABOVE + 1))
    assert measured_as(box) is box.triangles


def test_a_panel_that_is_no_longer_where_its_relief_says_is_measured_as_itself() -> None:
    moved = photo_panel(SMALL) + np.array([0.0, 0.0, 50.0])
    part = Part("Lithophane", triangles_of(moved), relief=SMALL)
    assert measured_as(part) is part.triangles


def test_the_parts_measure_the_same_with_the_photo_and_at_once() -> None:
    shape = relief.lithophane(SMALL)
    slot = relief.envelope(relief.Lithophane(**{**shape.__dict__, "inner_radius": shape.inner_radius - 3.5, "thick": 10.15, "height": 8.0, "z": 0.0}))
    base = Part("Base", triangles_of(slot))
    with_photo = (base, Part("Lithophane", triangles_of(photo_panel(SMALL)), opens={"to": "up", "by": 40.0}, on="Base", relief=SMALL))
    started = time.perf_counter()
    found = measure.measure(with_photo)
    took = time.perf_counter() - started
    plain = measure.measure((base, Part("Lithophane", triangles_of(relief.envelope(shape)), opens={"to": "up", "by": 40.0}, on="Base", relief=SMALL)))
    assert [step.move for step in found.steps] == [step.move for step in plain.steps]
    assert found.opens == plain.opens
    assert took < 2.0
