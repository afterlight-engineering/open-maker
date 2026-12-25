"""How a design wants its parts printed goes into its 3MF, which Bambu Studio and OrcaSlicer open as a project: each part on
the slot of its filament, with its own settings."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import lib3mf
import pytest
from conftest import Ask
from test_parts import box_and_lid

from open_maker.box_reading.model import three_mf as brought_back
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.program import validate_source
from open_maker.parts import named, printing, save
from open_maker.server import Maker

WHITE = {"name": "White", "hex": "#f3f1ea"}
PLA: Any = {"id": "numakers/pla-plus/simply-silver", "maker": "Numakers", "line": "PLA+", "name": "Simply Silver", "material": "PLA+", "hexes": ["#8b97a3"], "finish": ""}
PANEL: Any = {"id": "numakers/pla-plus/pure-white", "maker": "Numakers", "line": "PLA+", "name": "Pure White", "material": "PLA+", "hexes": ["#f1ece1"], "finish": ""}
PETG: Any = {"id": "bambu/petg/black", "maker": "Bambu Lab", "line": "PETG HF", "name": "Black", "material": "PETG", "hexes": ["#000000"], "finish": ""}
LITHOPHANE = {"layer_height": 0.12, "walls": 8, "infill": 100, "infill_pattern": "zig-zag", "top_layers": 0, "bottom_layers": 3, "seam": "back", "brim": 5, "min_bead_width": 50, "line_width": 0.42}
LAMP = {"seam": "back", "outer_wall_speed": 100, "outer_wall_acceleration": 3000, "walls": 4, "bottom_layers": 7}


def unpacked(packed: bytes) -> tuple[ElementTree.Element, dict[str, Any] | None]:
    archive = zipfile.ZipFile(io.BytesIO(packed))
    config = ElementTree.fromstring(archive.read("Metadata/model_settings.config"))
    settings = json.loads(archive.read("Metadata/project_settings.config")) if "Metadata/project_settings.config" in archive.namelist() else None
    return config, settings


def of_object(config: ElementTree.Element, name: str) -> dict[str, str]:
    (one,) = [one for one in config.findall("object") if one.find("metadata[@key='name']").get("value") == name]  # type: ignore[union-attr]
    return {meta.get("key"): meta.get("value") for meta in one.findall("metadata")}  # type: ignore[misc]


def test_a_part_and_the_design_say_their_settings_in_known_words_within_their_ranges() -> None:
    assert printing.read(LITHOPHANE, "x") == {**LITHOPHANE, "layer_height": 0.12, "brim": 5.0, "line_width": 0.42}
    assert printing.slicer({"walls": 8, "infill": 100, "brim": 5, "min_bead_width": 50, "line_width": 0.42}) == {
        "wall_loops": "8", "sparse_infill_density": "100%", "brim_width": "5", "brim_type": "outer_only", "min_bead_width": "50%", "outer_wall_line_width": "0.42", "inner_wall_line_width": "0.42",
    }
    assert printing.slicer({"brim": 0})["brim_type"] == "no_brim" and printing.read({}, "x") is None
    for wrong, says in (({"wals": 3}, "knows no 'wals'"), ({"walls": 2.5}, "walls is a whole number from 1 to 20"), ({"infill": 120}, "infill is a whole number from 0 to 100"), ({"seam": "front"}, "seam is one of aligned, back"), ({"walls": True}, "walls is a whole number"), ([3], "is a map of settings")):
        with pytest.raises(MakerError, match=f"“Panel”: print.*{says}"):
            named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "print": wrong}], 2)


def test_print_of_the_program_is_read_from_its_words_and_a_wrong_one_is_told_while_drawing() -> None:
    program = 'from build123d import *\nPARAMS = {"w": {"value": 1, "min": 0, "max": 2, "step": 1, "label": "W"}}\nPRINT = %s\ndef build(p):\n    return Box(1, 1, 1)\n'
    assert printing.of_program(program % json.dumps(LAMP)) == LAMP and printing.of_program(program.replace("PRINT = %s\n", "")) is None
    validate_source(program % json.dumps(LAMP))
    with pytest.raises(MakerError, match="PRINT.walls is a whole number from 1 to 20"):
        validate_source(program % '{"walls": 0}')
    with pytest.raises(MakerError, match="PRINT must be a literal map"):
        validate_source(program % "dict(walls=3)")


def test_the_3mf_puts_each_part_on_the_slot_of_its_filament_with_its_settings_and_the_project_with_the_designs(tmp_path: Path) -> None:
    box, lid = box_and_lid()
    parts = (box._replace(printing={"walls": 3, "infill": 10, "infill_pattern": "gyroid"}), lid._replace(name="Panel", printing=printing.read(LITHOPHANE, "x")), box._replace(name="Base"))
    packed = save.three_mf(parts, "Lamp", filament=PLA, dressed={"Panel": PANEL}, settings=LAMP)
    config, settings = unpacked(packed)
    assert [of_object(config, name)["extruder"] for name in ("Box", "Panel", "Base")] == ["1", "2", "1"]  # the filament of most parts first
    assert of_object(config, "Panel") | {"name": "", "extruder": ""} == {"name": "", "extruder": "", **printing.slicer(LITHOPHANE)}
    assert of_object(config, "Box")["sparse_infill_pattern"] == "gyroid" and "layer_height" not in of_object(config, "Base")
    assert settings is not None and settings["filament_colour"] == ["#8B97A3", "#F1ECE1"] and settings["filament_self_index"] == ["1", "2"]
    assert settings["wall_loops"] == "4" and settings["seam_position"] == "back" and settings["outer_wall_speed"] == ["100"] and settings["outer_wall_acceleration"] == ["3000"]
    assert settings["different_settings_to_system"] == ["bottom_shell_layers;outer_wall_acceleration;outer_wall_speed;seam_position;wall_loops", "", "", ""]
    assert settings["printer_settings_id"] == "Bambu Lab A1 0.4 nozzle" and len(settings["filament_settings_id"]) == 2 and len(settings["flush_volumes_matrix"]) == 4
    assert all(len(value) == 2 for key, value in settings.items() if key.startswith("filament_") and isinstance(value, list))

    (tmp_path / "lamp.3mf").write_bytes(packed)
    reader = lib3mf.get_wrapper().CreateModel()
    found = reader.QueryReader("3mf")
    found.ReadFromFile(str(tmp_path / "lamp.3mf"))
    assert found.GetWarningCount() == 0  # every slicer reads it: it is a 3MF by the book
    assert len(brought_back(tmp_path / "lamp.3mf")[0]) == sum(len(part.triangles) for part in parts)  # and Open Maker, when it comes back
    assert save.three_mf(parts, "Lamp", filament=PLA, dressed={"Panel": PANEL}, settings=LAMP) == packed  # the same design gives the same file


def test_without_settings_the_parts_still_go_on_their_slots_and_the_slicer_keeps_its_own_printer() -> None:
    box, lid = box_and_lid()
    config, settings = unpacked(save.three_mf((box, lid), "Box", filament=PLA, dressed={"Lid": PANEL}))
    assert settings is None and [of_object(config, name) for name in ("Box", "Lid")] == [{"name": "Box", "extruder": "1"}, {"name": "Lid", "extruder": "2"}]


def test_settings_for_pla_are_not_given_to_another_material() -> None:
    box, lid = box_and_lid()
    config, settings = unpacked(save.three_mf((box, lid._replace(printing={"walls": 8})), "Box", filament=PLA, dressed={"Lid": PETG}, settings=LAMP))
    assert settings is None and of_object(config, "Lid") == {"name": "Lid", "extruder": "2"}


def test_a_design_in_one_piece_with_print_is_written_as_one_part_with_it(ask: Ask, maker: Maker) -> None:
    box, _ = box_and_lid()
    design = maker.designs.new("Tray")
    maker.designs.add(design, Drawing(f"PARAMS = {{}}\nPRINT = {json.dumps(LAMP)}\n", {}, {}, box.triangles, binary_stl(box.triangles), ()), "First")
    config, settings = unpacked(ask(f"/api/designs/{design.id}/1.3mf")[1])
    assert of_object(config, "Tray")["extruder"] == "1" and settings is not None and settings["wall_loops"] == "4"


def test_the_download_has_the_settings_of_the_program_and_of_its_parts(ask: Ask, maker: Maker) -> None:
    box, lid = box_and_lid()
    parts = (box, lid._replace(printing={"walls": 8}))
    triangles = [one for part in parts for one in part.triangles]
    design = maker.designs.new("Box")
    maker.designs.add(design, Drawing(f"PARAMS = {{}}\nPRINT = {json.dumps(LAMP)}\n", {}, {}, triangles, binary_stl(triangles), (), parts), "First")
    assert maker.designs.version(design, 1).parts[1]["printing"] == {"walls": 8}  # kept with the version, and read again
    config, settings = unpacked(ask(f"/api/designs/{design.id}/1.3mf")[1])
    assert of_object(config, "Lid")["wall_loops"] == "8" and settings is not None and settings["bottom_shell_layers"] == "7"
