"""Fast assembly validation must be equivalent to reading and checking each part separately."""

from pathlib import Path

import pytest

from open_maker.engine import solid
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.stl import Triangle
from open_maker.parts import named


def _tetrahedra() -> list[Triangle]:
    faces: list[Triangle] = []
    for i in range(300):
        x = 2.0 * i
        a, b, c, d = (x, 0.0, 0.0), (x + 1, 0.0, 0.0), (x, 1.0, 0.0), (x, 0.0, 1.0)
        faces.extend([(a, c, b), (a, b, d), (a, d, c), (b, c, d)])
    return faces


def test_each_piece_preserves_original_triangle_order_and_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    faces = _tetrahedra()
    a, b, _ = faces[0]
    dirty = [(a, a, b), *faces, (b, a, b)]
    path = tmp_path / "two.stl"
    path.write_bytes(binary_stl([*dirty, *faces[::-1]]))
    monkeypatch.setattr(solid, "_triangles", lambda _: pytest.fail("The closure check already indexed every vertex"))
    left, right = solid.proven_each(path, [("A", len(dirty)), ("B", len(faces))])
    assert left == solid.Built(faces, binary_stl(faces), ("Cleaned 2 zero-area slivers from the CAD export; the shape is unchanged.",))
    assert right == solid.Built(faces[::-1], binary_stl(faces[::-1]), ())
    parts = (named.Part("A", left.triangles), named.Part("B", right.triangles, "left", on="A"))
    together = left.triangles + right.triangles
    assert named.drawn_mesh(together, parts) == named.mesh(together, named.kept(parts))


def test_two_distinct_points_in_one_weld_cell_keep_their_exact_coordinates(tmp_path: Path) -> None:
    faces = _tetrahedra()
    _, b, c = faces[0]
    faces[0] = ((0.0001, 0.0, 0.0), b, c)
    path = tmp_path / "seam.stl"
    path.write_bytes(binary_stl(faces))
    reference = solid.proven(path)
    assert reference.triangles[0][0] != reference.triangles[1][0]
    assert solid.proven_each(path, [("A", len(faces))]) == [reference]


def test_an_open_piece_cannot_borrow_edges_from_another(tmp_path: Path) -> None:
    faces = _tetrahedra()
    path = tmp_path / "open.stl"
    path.write_bytes(binary_stl([*faces, *faces]))
    with pytest.raises(MakerError, match="first.*not a closed solid"):
        solid.proven_each(path, [("first", len(faces) - 1), ("second", len(faces) + 1)])


def test_empty_assembly_cannot_bypass_the_reader(tmp_path: Path) -> None:
    path = tmp_path / "empty.stl"
    path.write_bytes(binary_stl([]))
    with pytest.raises(MakerError, match="could not read"):
        solid.proven_each(path, [])


def test_if_parts_no_longer_match_keep_whole_drawing_geometry() -> None:
    triangles = _tetrahedra()
    parts = [named.Part("A", triangles[:4]), named.Part("B", triangles[4:])]
    reversed_faces = triangles[::-1]
    assert named.drawn_mesh(reversed_faces, parts) == named.mesh(reversed_faces, named.kept(parts))
    assert named.drawn_mesh(triangles[:4], parts) == named.mesh(triangles[:4], named.kept(parts))
