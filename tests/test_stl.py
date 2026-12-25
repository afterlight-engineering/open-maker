"""STL in and out: the same bytes and the same numbers as packing one triangle at a time, and fast enough for a lithophane."""

from __future__ import annotations

import struct

import numpy as np
import pytest

from open_maker.engine import stl
from open_maker.engine.geometry import size_mm
from open_maker.engine.stl import binary_stl_bytes, read_stl_bytes


def one_by_one(triangles: list, header: bytes) -> bytes:
    """How it was written before: one ``struct.pack`` for each triangle."""

    payload = bytearray(header.ljust(80, b"\0")) + struct.pack("<I", len(triangles))
    for triangle in triangles:
        payload += struct.pack("<12fH", 0.0, 0.0, 0.0, *(value for corner in triangle for value in corner), 0)
    return bytes(payload)


def read_one_by_one(data: bytes) -> list:
    offset, found = 84, []
    for _ in range(struct.unpack_from("<I", data, 80)[0]):
        found.append(tuple(struct.unpack_from("<fff", data, offset + 12 + 12 * corner) for corner in range(3)))
        offset += 50
    return found


def some(count: int) -> list:
    corners = np.random.default_rng(11).normal(0, 80, (count, 3, 3))
    corners[0, 0] = (-0.0, 1e-30, 3.4e38)  # a negative nought, a number float32 can't tell from 0, and nearly its largest
    return [tuple(map(tuple, triangle)) for triangle in corners.tolist()]


def test_it_writes_the_same_bytes_and_reads_the_same_numbers_as_one_by_one() -> None:
    triangles = some(2_000)
    data = binary_stl_bytes(triangles, b"Open Maker")
    assert data == one_by_one(triangles, b"Open Maker") == binary_stl_bytes(np.array(triangles), b"Open Maker")
    assert read_stl_bytes(data) == ("binary", read_one_by_one(data))
    assert all(type(value) is float for value in read_stl_bytes(data)[1][5][2])


def test_what_float32_cannot_hold_is_refused_and_infinity_is_kept() -> None:
    with pytest.raises(ValueError, match="cannot be represented"):
        binary_stl_bytes([((0.0, 0.0, 1e39), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))], b"")
    with pytest.raises(ValueError, match="cannot be represented"):
        binary_stl_bytes([((0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))], b"")
    infinite = [((0.0, 0.0, float("inf")), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))]
    assert binary_stl_bytes(infinite, b"") == one_by_one(infinite, b"")


def test_its_size_is_the_same_and_nothing_has_none() -> None:
    triangles = some(500)
    corners = np.array(triangles).reshape(-1, 3)
    assert size_mm(triangles) == [round(float(extent), 4) for extent in corners.max(axis=0) - corners.min(axis=0)]
    with pytest.raises(ValueError, match="empty mesh"):
        size_mm([])


class Counted:
    """``struct``, counting how often it is asked."""

    def __init__(self) -> None:
        self.asked = 0

    def pack(self, *said: object) -> bytes:
        self.asked += 1
        return struct.pack(*said)

    def unpack_from(self, *said: object) -> tuple:
        self.asked += 1
        return struct.unpack_from(*said)


def test_a_lithophane_is_read_and_written_all_at_once_and_not_one_triangle_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    # One by one, the 600,000 triangles of a medium lithophane took 0.4-0.6 s to write and 2-4 s to read; all at once, 0.2 s each
    counted = Counted()
    monkeypatch.setattr(stl, "struct", counted)
    data = binary_stl_bytes(some(1_000), b"")
    assert read_stl_bytes(data)[1] == read_one_by_one(data) and counted.asked <= 4
