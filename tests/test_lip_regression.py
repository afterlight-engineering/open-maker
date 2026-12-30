"""A finely tessellated rounding may put distinct, properly paired corners in the same weld cell."""

from pathlib import Path

import pytest

from open_maker.engine import live
from open_maker.engine.closed import bodies, is_closed, open_edges
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.solid import proven
from open_maker.engine.stl import Triangle, read_stl_bytes

# Split an edge of a tetrahedron close to its tip. Each face on that edge shares the extra point.
A, B, C, D = (0.0, 0.0, 0.0), (20.0, 0.0, 0.0), (0.0, 20.0, 0.0), (0.0, 0.0, 20.0)
TIP = (0.0003, 0.0, 0.0)
FINE = [(A, C, TIP), (TIP, C, B), (A, TIP, D), (TIP, B, D), (A, D, C), (B, C, D)]
P, Q = (0.0, -20.0, 0.0), (0.0, 0.0, -20.0)


def test_rough_rounding_collapses_only_empty_faces_and_keeps_part_offsets(tmp_path: Path) -> None:
    stl = tmp_path / "preview.stl"
    pinched = (A, (0.00001, 0., 0.), C)
    stl.write_bytes(binary_stl([pinched, *FINE]))
    preview = live._preview(stl, None, ())
    assert preview.triangles == FINE and is_closed(preview.triangles)

    parts = [{"name": "Top", "triangles": 7}, {"name": "Tip", "triangles": 6, "on": "Top"}]
    stl.write_bytes(binary_stl([*FINE, pinched, *FINE[::-1]]))
    grouped = live._preview(stl, parts, ())
    assert [p["triangles"] for p in grouped.parts] == [6, 6]
    assert grouped.parts[1]["on"] == "Top"
    assert grouped.triangles == [*FINE, *FINE[::-1]]
    assert parts[0]["triangles"] == 7
    with pytest.raises(MakerError):
        live._preview(stl, [{"name": "A", "triangles": 6}, {"name": "Empty", "triangles": 1}, {"name": "B", "triangles": 6}], ())
    stl.write_bytes(binary_stl([pinched] * 4))
    with pytest.raises(MakerError):
        live._preview(stl, None, ())


def test_distinct_corners_survive_validation_and_export(tmp_path: Path) -> None:
    assert is_closed(FINE)
    assert open_edges(FINE) == 0
    assert bodies(FINE)[1] == pytest.approx([20**3 / 6])
    path = tmp_path / "fine.stl"
    path.write_bytes(binary_stl(FINE))
    built = proven(path)
    assert built.notes == ()
    assert len(built.triangles) == len(FINE)
    assert built.triangles == read_stl_bytes(built.stl)[1]
    assert is_closed(built.triangles)


@pytest.mark.parametrize(
    "faces",
    [
        FINE[1:],  # open
        [*FINE[:2], (A, B, D), *FINE[4:]],  # a T-junction, not a matched split
        [FINE[0][::-1], *FINE[1:]],  # inconsistent winding
        FINE + FINE,  # four faces per edge
        FINE + [(A, P, TIP), (A, TIP, Q), (A, Q, P), (TIP, P, Q)],  # four distinct faces share A–TIP
        [(A, TIP, C), (C, TIP, A)],  # an opposite duplicate passes edge pairing alone
        [(A, B, TIP), (A, TIP, D), (A, D, B), (TIP, B, D)],  # one zero-area face
        [(A, TIP, (float("nan"), 1.0, 2.0)), *FINE[1:]],
    ],
)
def test_a_grid_collision_cannot_hide_a_defect(faces: list[Triangle]) -> None:
    assert not is_closed(faces)
    assert not is_closed(faces, side_by_side=True)


def test_matching_within_the_original_grid_still_works() -> None:
    assert is_closed([((0.0002, 0.0, 0.0), C, B), (A, B, D), (A, D, C), (B, C, D)])
