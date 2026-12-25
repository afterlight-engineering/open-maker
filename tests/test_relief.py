"""A photo becomes a lithophane: its brightness out of the locked box, and a closed panel made of it."""

from __future__ import annotations

import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

from open_maker import relief
from open_maker.engine import reading
from open_maker.engine.closed import is_closed
from open_maker.engine.errors import MakerError

SMALL = {"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25, "z": 8.0}  # the small lithophane lamp
MEDIUM = {"style": "curved", "inner_radius": 100.0, "arc": 90, "height": 125.0}
FLAT = {"style": "flat", "width": 80, "height": 60, "distance": 40}
MICRON = 0.001  # the points of a panel are kept to a tenth of this
has_sips = pytest.mark.skipif(sys.platform != "darwin" or not reading.can_read(), reason="photos are read with a program of macOS, and on Windows in another way (test_windows.py)")


def made(said: dict, grey: object) -> tuple[relief.Lithophane, np.ndarray]:
    shape = relief.lithophane(said)
    columns, rows, _ = shape.window()
    picture = np.full((rows, columns), grey) if np.isscalar(grey) else grey(rows, columns)
    return shape, relief.triangles(picture, shape)


def volume(mesh: np.ndarray) -> float:
    return float(np.einsum("ij,ij->i", mesh[:, 0], np.cross(mesh[:, 1], mesh[:, 2])).sum() / 6)


def thickness_at(mesh: np.ndarray, shape: relief.Lithophane, where) -> np.ndarray:  # noqa: ANN001
    """How far the corners chosen by ``where`` stand in front of the smooth back."""

    points = mesh.reshape(-1, 3)
    points = points[where(points)]
    if shape.style == "curved":
        return np.hypot(points[:, 0], points[:, 1]) - shape.inner_radius
    return -points[:, 1] - shape.distance


@pytest.mark.parametrize("said", [SMALL, MEDIUM, FLAT])
def test_a_lithophane_is_closed_and_faces_outwards(said: dict) -> None:
    _, mesh = made(said, lambda rows, columns: np.random.default_rng(3).random((rows, columns)))
    assert is_closed(mesh) and volume(mesh) > 0 and len(mesh) <= relief.MOST + 10_000


def test_black_is_thick_everywhere_and_fills_the_slot_band() -> None:
    shape, mesh = made(SMALL, 0.0)
    band = math.radians(90) / 2 * ((shape.inner_radius + 3.0) ** 2 - shape.inner_radius**2) * shape.height
    assert volume(mesh) == pytest.approx(band, rel=0.002)
    front = thickness_at(mesh, shape, lambda points: np.hypot(points[:, 0], points[:, 1]) > shape.inner_radius + 0.01)
    assert front.min() == pytest.approx(3.0, abs=MICRON) and front.max() == pytest.approx(3.0, abs=MICRON)


def test_white_is_thin_and_the_slot_strips_stay_thick() -> None:
    shape, mesh = made(SMALL, 1.0)
    window = thickness_at(mesh, shape, lambda points: (points[:, 2] > shape.z + 10) & (np.abs(points[:, 0]) < 40))
    assert window.max() == pytest.approx(0.8, abs=MICRON)
    foot = thickness_at(mesh, shape, lambda points: (points[:, 2] < shape.z + 3) & (np.hypot(points[:, 0], points[:, 1]) > shape.inner_radius + 0.01))
    assert foot.min() == pytest.approx(3.0, abs=MICRON)


@pytest.mark.parametrize("said", [SMALL, FLAT])
def test_it_stands_in_the_same_place_as_the_plain_band_of_the_slot(said: dict) -> None:
    shape, mesh = made(said, lambda rows, columns: np.random.default_rng(5).random((rows, columns)))
    low, high = mesh.reshape(-1, 3).min(axis=0), mesh.reshape(-1, 3).max(axis=0)
    if shape.style == "curved":
        half, outer = math.radians(shape.arc / 2), shape.inner_radius + shape.thick
        expected = ([-outer * math.sin(half), -outer, shape.z], [outer * math.sin(half), -shape.inner_radius * math.cos(half), shape.z + shape.height])
    else:
        expected = ([-shape.width / 2, -(shape.distance + shape.thick), shape.z], [shape.width / 2, -shape.distance, shape.z + shape.height])
    assert np.allclose(low, expected[0], atol=1e-6) and np.allclose(high, expected[1], atol=1e-6)


@pytest.mark.parametrize("said", [SMALL, FLAT])
def test_the_photo_is_upright_and_not_mirrored_seen_from_the_front(said: dict) -> None:
    def dark_left_and_dark_top(rows: int, columns: int) -> np.ndarray:
        picture = np.ones((rows, columns))
        picture[:, : columns // 4] = 0  # the left quarter
        picture[: rows // 4, :] = 0  # the top quarter
        return picture

    shape, mesh = made(said, dark_left_and_dark_top)
    middle = shape.z + shape.height * 0.5
    inside = shape.inner_radius + 0.01 if shape.style == "curved" else 0

    def front(points: np.ndarray) -> np.ndarray:
        return (np.hypot(points[:, 0], points[:, 1]) > inside) if shape.style == "curved" else (-points[:, 1] > shape.distance + 0.01)

    # One looks at it from -Y, so the left of the photo is at -X
    left = thickness_at(mesh, shape, lambda points: front(points) & (points[:, 0] < -shape.across * 0.3) & (np.abs(points[:, 2] - middle) < 5))
    right = thickness_at(mesh, shape, lambda points: front(points) & (points[:, 0] > shape.across * 0.15) & (points[:, 0] < shape.across * 0.3) & (np.abs(points[:, 2] - middle) < 5))
    top = thickness_at(mesh, shape, lambda points: front(points) & (np.abs(points[:, 0]) < 5) & (points[:, 2] > shape.z + shape.height * 0.85))
    assert left.min() == pytest.approx(3.0, abs=MICRON) and right.max() == pytest.approx(0.8, abs=MICRON) and top.min() == pytest.approx(3.0, abs=MICRON)


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"style": "round", "height": 9}, "curved\" or \"flat"),
        ({"style": "curved", "arc": 90, "height": 96}, "needs inner_radius"),
        ({**SMALL, "colour": "red"}, "doesn't know colour"),
        ({**SMALL, "thin": 4.0}, "thin may not be thicker"),
        ({**SMALL, "height": "tall"}, "are numbers"),
        ({**SMALL, "hidden_bottom": 200.0}, "nothing of the picture"),
        ({**FLAT, "distance": -1}, "distance of 0 or more"),
        ("curved", "described by its sizes"),
    ],
)
def test_wrong_sizes_are_refused_in_plain_words(said: object, words: str) -> None:
    with pytest.raises(MakerError, match=words):
        relief.lithophane(said)


def test_its_points_are_kept_to_a_tenth_of_a_micrometre_and_shared_corners_stay_shared() -> None:
    shape, mesh = made(MEDIUM, lambda rows, columns: np.random.default_rng(9).random((rows, columns)))
    assert np.allclose(mesh * 10_000, np.round(mesh * 10_000), atol=1e-6)
    assert is_closed(mesh)  # every corner is the same number in each triangle that has it


def test_a_grid_that_does_not_fit_is_refused() -> None:
    shape = relief.lithophane(SMALL)
    with pytest.raises(MakerError, match="doesn't fit"):
        relief.triangles(np.zeros((4, 4)), shape)


def test_a_large_lithophane_gets_fewer_points_and_stays_near_the_limit() -> None:
    shape, mesh = made({"style": "flat", "width": 400, "height": 300}, 0.5)
    along, _ = shape.grid()
    assert along[len(along) // 2 + 1] - along[len(along) // 2] > relief.STEP_MM and len(mesh) <= relief.MOST * 1.03


@pytest.mark.parametrize(
    ("said", "ends", "foot", "wide", "high", "count"),
    [(SMALL, 2.5968, 5.9907, 115.0572, 90.2593, 552_966), (MEDIUM, 2.5980, 6.0, 151.8836, 119.0, 946_796)],
)
def test_the_picture_is_as_big_as_on_a_lamp_made_by_the_maker_of_the_lamps(said: dict, ends: float, foot: float, wide: float, high: float, count: int) -> None:
    # The maker measures the strips in the slot on a 0.2 mm grid: round(2.5 / step) and round(6 / step) steps of it.
    # The picture keeps that window in millimetres, and its own points are the maker's: 0.2 mm apart at most.
    shape, mesh = made(said, 0.5)
    along, up = shape.grid()
    columns, rows, aspect = shape.window()
    first = int(np.searchsorted(along, shape.strips()[0] - 1e-9))
    assert shape.strips() == (pytest.approx(ends, abs=1e-4), pytest.approx(foot, abs=1e-4))
    assert along[first + columns - 1] - along[first] == pytest.approx(wide, abs=1e-4) and up[-1] - up[-rows] == pytest.approx(high, abs=1e-4)
    assert aspect == pytest.approx(wide / high, rel=1e-5) and np.diff(along).max() <= relief.STEP_MM + 1e-9 and np.diff(up[-rows:]).max() <= relief.STEP_MM + 1e-9
    assert len(mesh) == count
    # each point of the picture is a point of the maker's own grid: the whole panel ``ceil(size / 0.2) + 1`` points, evenly
    lattice = np.linspace(0, shape.across, math.ceil(shape.across / 0.2) + 1), np.linspace(0, shape.height, math.ceil(shape.height / 0.2) + 1)
    for points, grid in ((along[first : first + columns], lattice[0]), (up[-rows:], lattice[1])):
        assert np.abs(grid[np.abs(grid[None, :] - points[:, None]).argmin(axis=1)] - points).max() < 1e-9


@pytest.mark.parametrize("said", [SMALL, FLAT])
def test_the_end_on_the_viewers_left_comes_first_for_the_seam(said: dict) -> None:
    shape, mesh = made(said, lambda rows, columns: np.random.default_rng(7).random((rows, columns)))

    def on_the_left_end(corners: np.ndarray) -> np.ndarray:
        if shape.style == "curved":
            return np.abs(np.arctan2(corners[..., 0], -corners[..., 1]) + math.radians(shape.arc) / 2) < 1e-9
        return np.abs(corners[..., 0] + shape.width / 2) < 1e-9

    seam, flat = shape.seam(), on_the_left_end(mesh).all(axis=1)
    assert seam > 100 and flat[:seam].all() and not flat[seam:].any()  # all of that end, and nothing else
    assert (mesh[:seam, :, 0] < 0).all()


def bmp(pixels: list[list[tuple[int, int, int]]], bits: int = 24, top_down: bool = False) -> bytes:
    height, width = len(pixels), len(pixels[0])
    stride = (bits * width + 31) // 32 * 4
    rows = [b"".join(bytes((blue, green, red, *((255,) if bits == 32 else ()))) for red, green, blue in row).ljust(stride, b"\0") for row in pixels]
    body = b"".join(rows if top_down else rows[::-1])
    header = struct.pack("<2sIHHI", b"BM", 54 + len(body), 0, 0, 54) + struct.pack("<IiiHHIIiiII", 40, width, -height if top_down else height, 1, bits, 0, len(body), 0, 0, 0, 0)
    return header + body


@pytest.mark.parametrize(("bits", "top_down"), [(24, False), (24, True), (32, False)])
def test_a_bmp_is_read_as_brightness_with_its_top_row_first(bits: int, top_down: bool) -> None:
    black, white, red = (0, 0, 0), (255, 255, 255), (255, 0, 0)
    seen = reading._bmp(bmp([[black, white, red], [white, white, white]], bits, top_down))
    assert seen is not None and np.allclose(seen, [[0, 1, 0.299], [1, 1, 1]])


@pytest.mark.parametrize("content", [b"", b"BM" + b"\0" * 60, bmp([[(0, 0, 0)]])[:-2], bmp([[(0, 0, 0)]], 24).replace(b"\x18\x00", b"\x08\x00", 1)])
def test_what_is_no_plain_bmp_is_not_read(content: bytes) -> None:
    assert reading._bmp(content) is None


def test_the_middle_of_a_wide_picture_is_taken() -> None:
    picture = np.zeros((10, 40))
    picture[:, 10:30] = 1  # the middle half is white
    middle = reading._middle(picture, 5, 3, 2.0)
    assert middle.shape == (3, 5) and middle[:, 1:4].min() == pytest.approx(1.0)


def png(width: int, height: int, colour) -> bytes:  # noqa: ANN001
    def part(kind: bytes, inside: bytes) -> bytes:
        return struct.pack(">I", len(inside)) + kind + inside + struct.pack(">I", zlib.crc32(kind + inside))

    rows = b"".join(b"\0" + b"".join(bytes(colour(x, y)) for x in range(width)) for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


@has_sips
@pytest.mark.parametrize("kind", ["png", "jpg"])
def test_a_photo_gives_its_brightness_in_the_box_with_its_middle_and_its_top_first(tmp_path: Path, kind: str) -> None:
    # 300 by 100: black on the left, grey in the middle, white on the right, and a black band along the top of the middle
    (tmp_path / "a.png").write_bytes(png(300, 100, lambda x, y: (0, 0, 0) if x < 100 or (y < 20 and x < 200) else (128, 128, 128) if x < 200 else (255, 255, 255)))
    if kind == "jpg":
        subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", str(tmp_path / "a.png"), "--out", str(tmp_path / "a.jpg")], check=True, capture_output=True)
    grey = reading.grey(tmp_path / f"a.{kind}", kind, 40, 40, 1.0)  # the middle square: grey, with the band at its top
    assert grey.shape == (40, 40)
    assert abs(grey[30, 20] - 0.5) < 0.05 and grey[2, 20] < 0.1 and abs(grey[30, 2] - 0.5) < 0.1


@has_sips
def test_a_photo_that_is_not_one_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "a.png").write_bytes(b"not a picture")
    with pytest.raises(reading.Unreadable):
        reading.grey(tmp_path / "a.png", "png", 10, 10, 1.0)
