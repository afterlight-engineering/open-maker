"""The final drawing must keep only the coordinates, with exactly the original grid rounding."""

import struct
from pathlib import Path

import numpy as np
import pytest

from open_maker.engine import stl
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import STL_HEADER, binary_stl
from open_maker.engine.solid import proven


def test_binary_grid_snap_matches_the_original_even_at_ties_and_zeros() -> None:
    # Half-grid ties (1/64 and 3/64), neighbours, tiny noise and large finite float32.
    a, b = np.float32(1 / 64), np.float32(3 / 64)
    values = [a, -b, -0.0, np.nextafter(a, b), np.nextafter(a, -a), -1e-15, 0.00234567, 1e20, np.finfo(np.float32).max]
    points = list(struct.unpack("<9f", struct.pack("<9f", *values)))
    raw = b"x" * 80 + struct.pack("<I", 1) + b"y" * 12 + struct.pack("<9f", *points) + b"zz"
    expected = STL_HEADER.ljust(80, b"\0") + struct.pack("<I", 1) + bytes(12) + struct.pack("<9f", *(round(p, 5) + 0.0 for p in points)) + bytes(2)
    assert stl.snapped_binary_stl(raw, STL_HEADER) == expected
    assert stl.snapped_binary_stl(raw[:-1], STL_HEADER) is None


@pytest.mark.parametrize("bad", [float("inf"), -float("inf"), float("nan")])
def test_nonfinite_binary_corner_is_still_refused(tmp_path: Path, bad: float) -> None:
    data = binary_stl([((bad, 0, 0), (1, 0, 0), (0, 1, 0))])
    path = tmp_path / "bad.stl"
    path.write_bytes(data)
    with pytest.raises(MakerError, match="could not read"):
        proven(path)


def test_welding_a_small_mesh_uses_one_corner_sort(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import Mock

    from open_maker.engine.closed import is_closed

    a, b, c, d = (-5.0, 0.0, 0.0), (5.0, 0.0, 0.0), (-5.0, 10.0, 0.0), (-5.0, 0.0, 10.0)
    sorts = Mock(wraps=np.unique)
    monkeypatch.setattr(np, "unique", sorts)
    assert is_closed([(a, c, b), (a, b, d), (a, d, c), (b, c, d)])
    assert sorts.call_count == 1


@pytest.mark.parametrize("extent", [(2**21 - 1) / 1000, 2**21 / 1000, 2**22 / 1000])
def test_a_wide_model_never_aliases_corners_across_axes(extent: float) -> None:
    from open_maker.engine.closed import bodies, is_closed

    # Beyond 21 bits, the last coordinate must never alias a step along Y.
    a, b, c, d = (0.0, 0.0, 0.0), (0.0, 0.001, 0.0), (0.0, 0.0, extent), (5.0, 0.0, 0.0)
    faces = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    assert is_closed(faces)
    assert bodies(faces)[1].tolist() == pytest.approx([extent * 0.005 / 6])


def test_final_topology_reads_the_normalised_corners_without_repacking_tuples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import closed

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    good = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    file = tmp_path / "pyramid.stl"
    file.write_bytes(binary_stl([((1e-7, 0, 0), c, b), *good[1:]]))
    packed = np.asarray

    def checked(value, *args, **kwargs):
        if isinstance(value, list) and value == good:
            pytest.fail("Already have the precise normalised binary coordinates")
        return packed(value, *args, **kwargs)

    monkeypatch.setattr(closed.np, "asarray", checked)
    made = proven(file)
    assert made.triangles == good and made.stl == binary_stl(good) and not made.notes


def test_fast_binary_path_still_cleans_empty_faces_and_refuses_open_ones(tmp_path: Path) -> None:
    from open_maker.engine.solid import proven_each

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    good = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    path = tmp_path / "both.stl"
    path.write_bytes(binary_stl([*good, *good, (a, a, b)]))
    left, right = proven_each(path, [("A", 4), ("B", 5)])
    assert left.stl == right.stl == binary_stl(good)
    assert left.triangles == right.triangles == good
    assert not left.notes and right.notes
    path.write_bytes(binary_stl([*good, *good[1:]]))
    with pytest.raises(MakerError, match="not a closed solid"):
        proven_each(path, [("A", 4), ("B", 3)])


def test_each_part_uses_only_its_own_scrubbed_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import solid

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    faces = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    first, second = binary_stl(faces), binary_stl(faces[::-1])
    path = tmp_path / "parts.stl"
    raw = bytearray(binary_stl([*faces, *faces[::-1]]))
    raw[:80] = b"x" * 80
    for i in range(84, len(raw), 50):
        raw[i : i + 12] = b"a" * 12
        raw[i + 48 : i + 50] = b"zz"
    path.write_bytes(raw)
    monkeypatch.setattr(solid, "binary_stl", lambda _: pytest.fail("The clean records already exist"))
    parts = solid.proven_each(path, [("first", 4), ("second", 4)])
    assert [piece.stl for piece in parts] == [first, second]
    assert [piece.triangles for piece in parts] == [faces, faces[::-1]]


def test_assembled_stl_reuses_proven_records_after_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.parts import proven as assembly

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    good = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    raw = bytearray(binary_stl([*good, (a, a, b), *good]))
    raw[:80], raw[84:96], raw[132:134] = b"x" * 80, b"y" * 12, b"zz"
    path = tmp_path / "assembly.stl"
    path.write_bytes(raw)
    monkeypatch.setattr(assembly, "binary_stl", lambda _: pytest.fail("Repacked the already validated assembly"))
    made, parts = assembly.together(path, [{"name": "One", "triangles": 5}, {"name": "Two", "triangles": 4}])
    assert made.stl == binary_stl(good * 2)
    assert made.triangles == good * 2 and len(made.notes) == 1
    assert [len(part.triangles) for part in parts] == [4, 4]


def test_slivers_are_removed_from_scrubbed_records_without_reencoding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import solid

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    good = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    noisy = (0.0000001, -0.0, 0.0)
    raw = bytearray(binary_stl([(a, noisy, b), *good[:2], (a, b, b), *good[2:], (a, b, noisy)]))
    for start in range(84, len(raw), 50):
        raw[start : start + 12] = b"y" * 12
        raw[start + 48 : start + 50] = b"zz"
    path = tmp_path / "slivers.stl"
    path.write_bytes(raw)
    monkeypatch.setattr(solid, "binary_stl", lambda _: pytest.fail("Repacked the same triangle coordinates"))
    result = proven(path)
    assert result.stl == binary_stl(good)
    assert result.triangles == good
    assert result.notes and "3 zero-area" in result.notes[0]


def test_indexed_mesh_offsets_belong_to_each_component() -> None:
    from open_maker.engine.geometry import viewer_mesh

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    faces = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    assert viewer_mesh(faces, offset=257) == {
        "vertices": [*a, *c, *b, *d],
        "indices": [257, 258, 259, 257, 259, 260, 257, 260, 258, 259, 258, 260],
    }


def test_mesh_extents_follow_all_corners_of_a_stream() -> None:
    first = ((1, 2, 3), (8, -27, 5), (1, 2, 3))
    last = ((-20, 17, 29), (0, 0, -15), (1, 2, 3))
    assert stl.mesh_dimensions(iter([first, last])) == (28, 44, 44)
    with pytest.raises(ValueError, match="empty mesh"):
        stl.mesh_dimensions(iter([]))


def test_dense_validation_numbers_only_distinct_points(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import closed, solid

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    good = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    file = tmp_path / "tetra.stl"
    file.write_bytes(binary_stl(good))
    seen: list[int] = []
    original = closed._welded

    def count(points: np.ndarray) -> np.ndarray:
        seen.append(len(points))
        return original(points)

    monkeypatch.setattr(solid, "_INDEX_FROM", 1, raising=False)
    monkeypatch.setattr(closed, "_welded", count)
    result = proven(file)
    assert seen == [4]
    assert result.triangles == good
    assert result.stl == binary_stl(good)


def test_dense_validation_keeps_cleanup_and_rejection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine import solid

    a, b, c, d = (0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (0.0, 3.0, 0.0), (0.0, 0.0, 3.0)
    good = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
    file = tmp_path / "faces.stl"
    near = (0.0002, 0.0, 0.0)
    for faces in (good, [(near, c, b), *good[1:]], [*good, (a, (1e-7, 0.0, 0.0), b)]):
        raw = bytearray(binary_stl(faces))
        raw[84:96] = b"!" * 12
        raw[132:134] = b"zz"
        file.write_bytes(raw)
        monkeypatch.setattr(solid, "_INDEX_FROM", 100)
        expected = proven(file)
        monkeypatch.setattr(solid, "_INDEX_FROM", 1)
        assert proven(file) == expected
    for invalid in (good[:-1], [(a, b, c), *good[1:]], [(a, b, (1.0, 0.0, 0.0))]):
        file.write_bytes(binary_stl(invalid))
        with pytest.raises(MakerError, match="not a closed solid"):
            proven(file)
    file.write_bytes(binary_stl(good))
    monkeypatch.setattr(solid, "_INDEX_POINTS", 2)
    assert proven(file).triangles == good
