"""The models sent to a desktop slicer and the suggestions for each plate."""

import io
import json
import zipfile
from dataclasses import replace
from xml.etree import ElementTree

import numpy as np
import pytest
from test_designs import box_of
from test_parts import SPACES, Part, kept_in
from test_printers import a_block

from open_maker import checks
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.parts import turn
from open_maker.printers.printer import USUAL, Room
from open_maker.printing import plates
from open_maker.printing.slicers import placement
from open_maker.server import Maker


def model(data: bytes) -> ElementTree.Element:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return ElementTree.fromstring(archive.read("3D/3dmodel.model"))


def vertices(xml: ElementTree.Element) -> np.ndarray:
    return np.array([[float(point.attrib[axis]) for axis in "xyz"] for point in xml.findall(".//m:vertex", SPACES)])


def placed(data: bytes) -> list[np.ndarray]:
    xml = model(data)
    objects = {one.attrib["id"]: one for one in xml.findall(".//m:object", SPACES)}
    result = []
    for item in xml.findall(".//m:item", SPACES):
        matrix = np.array(item.attrib["transform"].split(), dtype=float).reshape(4, 3)
        result.append(vertices(objects.pop(item.attrib["objectid"])) @ matrix[:3] + matrix[3])
    assert not objects
    return result


def test_single_design_turns_to_fit_and_carries_its_material(maker: Maker) -> None:
    design = a_block(maker, 85, 10, 8)
    design.title = "Grüner Bügel"
    design.filament = {"maker": "", "line": "PLA", "name": "Leaf", "hexes": ["#3f8a3a"]}
    version = maker.designs.version(design, 1)
    for room in (Room((30, 90, 20), "narrow"), Room((70, 70, 20), "square")):
        layout = plates.plan(maker.designs, design, version, room)
        assert layout.listing() == [{"plate": 1, "parts": [], "supports": False, "brim": False}]
        data, count = layout.model(None)
        xml = model(data)
        assert count == 1 and xml.find(".//m:object", SPACES).get("name") == design.title
        assert xml.find(".//m:base", SPACES).get("displaycolor") == "#3F8A3A"
        (points,) = placed(data)
        assert points.min() >= 0 and (points.max(axis=0) <= room.size).all()
    with pytest.raises(MakerError, match="fit"):
        plates.plan(maker.designs, design, version, Room((90, 90, 7), "too short"))


def test_select_one_physical_plate_after_turning_the_parts(maker: Maker) -> None:
    top = Part("Top", box_of((0, 0, 0), (180, 180, 5)))
    side = Part("Side", box_of((0, 0, 5), (10, 180, 185)), "left")
    design = kept_in(maker, (top, side))
    design.dressed["Side"] = {"maker": "", "line": "PLA", "name": "Sky", "hexes": ["#1234ef"]}
    version = maker.designs.version(design, 1)
    layout = plates.plan(maker.designs, design, version, USUAL)
    assert layout.listing() == [{"plate": 1, "parts": ["Top"], "supports": False, "brim": False},
                                {"plate": 2, "parts": ["Side"], "supports": False, "brim": False}]
    for wrong in (None, True, 0, -1, 3, "2", 1.5):
        with pytest.raises(MakerError, match="plate"):
            layout.model(wrong)
    data, count = layout.model(2)
    xml = model(data)
    assert count == 2 and [one.get("name") for one in xml.findall(".//m:object", SPACES)] == ["Side"]
    assert xml.find(".//m:base", SPACES).get("displaycolor") == "#1234EF"
    (points,) = placed(data)
    assert points.min(axis=0).tolist() == [38, 38, 0]
    assert points.max(axis=0).tolist() == [218, 218, 10]
    with pytest.raises(MakerError, match="fit"):
        plates.plan(maker.designs, design, version, Room((256, 256, 7), "too short"))
    with pytest.raises(MakerError, match="parts"):
        plates.plan(maker.designs, design, replace(version, parts=version.parts[:1]), USUAL)


def test_short_bridges_and_small_or_tall_feet() -> None:
    assert placement.options(box_of((0, 0, 0), (22, 22, 22))) == (False, False)
    assert placement.options(box_of((0, 0, 0), (15, 15, 50))) == (False, True)
    assert placement.options(box_of((0, 0, 0), (8, 8, 4))) == (False, True)
    # A short overhang with an open end has no second wall to bridge to.
    column = box_of((0, 0, 0), (5, 15, 10))
    roof = box_of((0, 0, 10), (15, 15, 15))
    assert placement.options(column + roof)[0] is True


def bridge(gap: int) -> list:
    """Two solid columns carrying a roof, on a 5 mm grid."""
    squares = {}
    cells = {(x, z) for x in (0, gap + 1) for z in range(2)} | {(x, 2) for x in range(gap + 2)}
    for x, z in cells:
        faces = box_of((x * 5, 0, z * 5), ((x + 1) * 5, 15, (z + 1) * 5))
        for two in zip(faces[::2], faces[1::2], strict=True):
            square = frozenset(two[0] + two[1])
            if square in squares:
                del squares[square]
            else:
                squares[square] = two
    return [face for two in squares.values() for face in two]


def test_only_the_long_bridge_needs_support() -> None:
    short, long = (checks.look(bridge(span))[-1] for span in (2, 3))
    assert short["status"] == "good"
    assert long["label"] == "Supports recommended" and "overhang" in long["says"]
    assert placement.options(bridge(2))[0] is False
    assert placement.options(bridge(3))[0] is True


@pytest.mark.parametrize("width", [15, 22, 25, 38, 50, 70])
@pytest.mark.parametrize("span", [9.99, 10, 10.01])
def test_bridge_limit_uses_millimetres_across_grid_sizes(width: float, span: float) -> None:
    mesh = np.array(bridge(2)) * [span / 10, width / 15, 1]
    for turned in (mesh, mesh @ np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]])):
        assert placement.options(turned.tolist())[0] is (span > 10)


def test_placement_follows_each_printed_part(maker: Maker) -> None:
    block = Part("Block", box_of((60, 0, 0), (68, 8, 20)))
    for side in ("top", "bottom"):
        design = kept_in(maker, (Part("Arch", bridge(7), side), block))
        version = maker.designs.version(design, 1)
        layout = plates.plan(maker.designs, design, version, USUAL)
        assert layout.listing() == [{"plate": 1, "parts": ["Arch", "Block"], "supports": side == "bottom", "brim": True}]
        data, count = layout.model(1)
        assert count == 1 and len(placed(data)) == 2
        assert data == turn.three_mf(maker.designs, design, version, USUAL)


def test_print_in_place_keeps_one_object_and_its_clearances(maker: Maker) -> None:
    mesh = box_of((90, 20, 4), (96, 40, 9)) + box_of((96.5, 20, 4), (100, 40, 9))
    design = maker.designs.new("Hinge")
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    version = maker.designs.version(design, 1)
    assert not version.parts
    layout = plates.plan(maker.designs, design, version, USUAL)
    assert layout.arranged
    (points,) = placed(layout.model(None)[0])
    assert np.unique(points[:, 0]).tolist() == [123, 129, 129.5, 133]
    assert points.min(axis=0).tolist() == [123, 118, 0]


def test_margin_keeps_duplicate_parts_apart_and_changes_the_number_of_plates(maker: Maker) -> None:
    mesh = box_of((0, 0, 0), (40, 40, 2))
    design = kept_in(maker, (Part("A", mesh), Part("B", mesh)))
    version = maker.designs.version(design, 1)
    room = Room((110, 50, 30), "narrow")
    layout = plates.plan(maker.designs, design, version, room, brim=True)
    first, second = placed(layout.model(1)[0])
    assert first[:, 1].min() == 5 and second[:, 1].max() == 45
    assert second[:, 0].min() - first[:, 0].max() >= 10
    room = Room((90, 50, 30), "narrow")
    assert plates.plan(maker.designs, design, version, room).model(1)[1] == 1
    assert plates.plan(maker.designs, design, version, room, brim=True).model(1)[1] == 2
    with pytest.raises(MakerError, match="fit"):
        plates.plan(maker.designs, design, version, room, brim=True, brim_width=6)


def test_exclusions_include_the_brim_and_apply_after_placement(maker: Maker) -> None:
    design = a_block(maker, 20, 20, 5)
    version = maker.designs.version(design, 1)
    room = Room((50, 50, 20), "small")
    excluded = [(0, 0, 11, 11)]
    plates.plan(maker.designs, design, version, room, exclusions=excluded)
    with pytest.raises(MakerError, match="excluded"):
        plates.plan(maker.designs, design, version, room, brim=True, exclusions=excluded)
    with pytest.raises(MakerError, match="fit"):
        plates.plan(maker.designs, design, version, room, brim=True, brim_width=16)
    with pytest.raises(MakerError, match="filament"):
        plates.plan(maker.designs, design, version, Room(room.size, "resin", "resin"))


def test_damaged_parts_never_become_one_assembled_mesh(maker: Maker) -> None:
    mesh = box_of((0, 0, 0), (20, 10, 5))
    design = kept_in(maker, (Part("Box", mesh), Part("Lid", mesh)))
    path = design.folder / "1" / "version.json"
    about = json.loads(path.read_text())
    about["parts"][1]["name"] = "Box"
    path.write_text(json.dumps(about))
    version = maker.designs.version(design, 1)
    assert version.parts == []
    with pytest.raises(MakerError, match="parts"):
        plates.plan(maker.designs, design, version, USUAL)


def test_several_filaments_still_export_as_a_model(maker: Maker) -> None:
    mesh = box_of((0, 0, 0), (20, 10, 5))
    design = kept_in(maker, (Part("Box", mesh), Part("Lid", mesh)))
    version = maker.designs.version(design, 1)
    design.filament = {"maker": "", "line": "PLA", "name": "Leaf", "hexes": ["#3f8a3a"]}
    design.dressed["Lid"] = {"maker": "", "line": "PLA", "name": "Sky", "hexes": ["#1234ef"]}
    with pytest.raises(MakerError, match="filament"):
        plates.plan(maker.designs, design, version, USUAL)
    assert len(model(turn.three_mf(maker.designs, design, version, USUAL)).findall(".//m:base", SPACES)) == 2


def test_incomplete_mesh_and_unreadable_excluded_areas_are_rejected(maker: Maker) -> None:
    mesh = box_of((0, 0, 0), (8, 8, 4))
    design = kept_in(maker, (Part("Box", mesh), Part("Lid", mesh[:-1])))
    version = maker.designs.version(design, 1)
    with pytest.raises(MakerError, match="closed"):
        plates.plan(maker.designs, design, version, USUAL)
    for rectangle in ((10, 10, 10, 15), (0, 0, float("nan"), 10)):
        with pytest.raises(MakerError, match="excluded"):
            plates.plan(maker.designs, design, version, USUAL, exclusions=[rectangle])


def test_overview_positions_match_the_objects_on_each_exported_plate(maker: Maker) -> None:
    pieces = (Part("Base", box_of((4, 5, 6), (160, 156, 8))), Part("Lid", box_of((9, 11, 9), (16, 155, 159)), "left"))
    design = kept_in(maker, pieces)
    version = maker.designs.version(design, 1)
    layout = plates.plan(maker.designs, design, version, USUAL)
    assert len(layout.placements) == 2
    for number, (piece, pose) in enumerate(zip(pieces, layout.placements, strict=True), 1):
        assert pose["name"] == piece.name and pose["plate"] == number
        corners = np.asarray(piece.triangles).reshape(-1, 3)
        middle = (corners.min(axis=0) + corners.max(axis=0)) / 2
        shown = (corners - middle) @ np.array(pose["axes"]).reshape(3, 3).T + pose["center"]
        (actual,) = placed(layout.model(number)[0])
        np.testing.assert_allclose(shown.min(axis=0), actual.min(axis=0), atol=0.001)
        np.testing.assert_allclose(shown.max(axis=0), actual.max(axis=0), atol=0.001)
