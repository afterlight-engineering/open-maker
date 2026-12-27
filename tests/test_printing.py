"""How a design wants its parts printed goes into its 3MF, which Bambu Studio and OrcaSlicer open as a project: each part on
the slot of its filament, with its own settings."""

from __future__ import annotations

import ast
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import lib3mf
import pytest
from conftest import Ask
from test_designs import box_of
from test_parts import box_and_lid

from open_maker.box_reading.model import three_mf as brought_back
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.program import validate_source
from open_maker.parts import named, printing, save
from open_maker.parts.named import Part
from open_maker.server import Maker

WHITE = {"name": "White", "hex": "#f3f1ea"}
PLA: Any = {"id": "numakers/pla-plus/simply-silver", "maker": "Numakers", "line": "PLA+", "name": "Simply Silver", "material": "PLA+", "hexes": ["#8b97a3"], "finish": ""}
PANEL: Any = {"id": "numakers/pla-plus/pure-white", "maker": "Numakers", "line": "PLA+", "name": "Pure White", "material": "PLA+", "hexes": ["#f1ece1"], "finish": ""}
PETG: Any = {"id": "bambu/petg/black", "maker": "Bambu Lab", "line": "PETG HF", "name": "Black", "material": "PETG", "hexes": ["#000000"], "finish": ""}
# As the user's Bambu Studio preset "0.12mm Curved Lithophane @BBL A1" gives it, all its inheritance resolved
LITHOPHANE = {"layer_height": 0.12, "walls": 7, "infill": 15, "infill_pattern": "gyroid", "top_layers": 5, "top_thickness": 0.6, "bottom_layers": 5, "brim": 15, "brim_gap": 0.03, "seam": "back",
              "wall_generator": "arachne", "line_width": 0.45, "outer_wall_speed": 60, "inner_wall_speed": 150, "infill_speed": 180, "solid_infill_speed": 180, "gap_infill_speed": 230, "top_surface_speed": 150,
              "overhang_1_4_speed": 60, "overhang_2_4_speed": 30, "overhang_3_4_speed": 10, "overhang_4_4_speed": 10, "bottom_colour_layers": 5, "support_top_gap": 0.12, "support_bottom_gap": 0.12, "support_angle": 20}
# What that preset gives where it differs from the 0.20 mm Standard process of the project, as Bambu Studio writes it; the accelerations are for the plate
PRESET = {"bottom_color_penetration_layers": "5", "bottom_shell_layers": "5", "brim_object_gap": "0.03", "brim_width": "15", "gap_infill_speed": "230", "inner_wall_speed": "150", "internal_solid_infill_line_width": "0.45",
          "internal_solid_infill_speed": "180", "layer_height": "0.12", "line_width": "0.45", "outer_wall_line_width": "0.45", "outer_wall_speed": "60", "overhang_1_4_speed": "60", "overhang_2_4_speed": "30",
          "overhang_3_4_speed": "10", "sparse_infill_pattern": "gyroid", "sparse_infill_speed": "180", "support_bottom_z_distance": "0.12", "support_line_width": "0.45", "support_threshold_angle": "20",
          "support_top_z_distance": "0.12", "top_shell_thickness": "0.6", "top_surface_line_width": "0.45", "top_surface_speed": "150", "wall_generator": "arachne", "wall_loops": "7", "seam_position": "back", "brim_type": "outer_only"}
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
    assert printing.read(LITHOPHANE, "x") == LITHOPHANE
    widths = dict.fromkeys(("line_width", "outer_wall_line_width", "inner_wall_line_width", "sparse_infill_line_width", "internal_solid_infill_line_width", "top_surface_line_width", "support_line_width"), "0.45")
    assert printing.slicer({"walls": 8, "infill": 100, "brim": 5, "min_bead_width": 50, "line_width": 0.45}) == {
        "wall_loops": "8", "sparse_infill_density": "100%", "brim_width": "5", "brim_type": "outer_only", "min_bead_width": "50%", **widths,
    }
    assert printing.slicer({"brim": 0})["brim_type"] == "no_brim" and printing.read({}, "x") is None
    for wrong, says in (({"wals": 3}, "knows no 'wals'"), ({"walls": 2.5}, "walls is a whole number from 1 to 20"), ({"infill": 120}, "infill is a whole number from 0 to 100"), ({"seam": "front"}, "seam is one of aligned, back"), ({"walls": True}, "walls is a whole number"), ([3], "is a map of settings")):
        with pytest.raises(MakerError, match=f"“Panel”: print.*{says}"):
            named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "print": wrong}], 2)


def test_what_a_slicer_takes_for_the_whole_plate_only_is_said_in_print_and_not_by_a_part() -> None:
    assert printing.read({"acceleration": 4000, "outer_wall_acceleration": 2000}, "PRINT", plate=True) == {"acceleration": 4000.0, "outer_wall_acceleration": 2000.0}
    assert printing.slicer({"acceleration": 4000}) == {"default_acceleration": "4000"}
    with pytest.raises(MakerError, match="“Panel”: print.outer_wall_acceleration is for the whole plate.*Say it in PRINT"):
        named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "print": {"outer_wall_acceleration": 2000}}], 2)


def test_the_lithophane_prints_as_the_users_preset_does_where_that_differs_from_the_project(tmp_path: Path) -> None:
    box, lid = box_and_lid()
    packed = save.three_mf((box, lid._replace(name="Panel", printing=printing.read(LITHOPHANE, "x"))), "Lamp", filament=PLA, dressed={"Panel": PANEL}, settings=LAMP)
    config, settings = unpacked(packed)
    assert settings is not None
    plain = lambda value: (value or [""])[0] if isinstance(value, list) else value  # noqa: E731 - per slot or per extruder, the first
    as_printed = {key: plain(value) for key, value in settings.items()} | of_object(config, "Panel")
    assert {key: as_printed[key] for key in PRESET} == PRESET
    assert of_object(config, "Panel")["sparse_infill_density"] == "15%"  # as the preset, which leaves it at 15 %


def test_print_of_the_program_is_read_from_its_words_and_a_wrong_one_is_told_while_drawing() -> None:
    program = 'from build123d import *\nPARAMS = {"w": {"value": 1, "min": 0, "max": 2, "step": 1, "label": "W"}}\nPRINT = %s\ndef build(p):\n    return Box(1, 1, 1)\n'
    assert printing.of_program(program % json.dumps(LAMP)) == LAMP and printing.of_program(program.replace("PRINT = %s\n", "")) is None
    validate_source(program % json.dumps(LAMP))
    with pytest.raises(MakerError, match="PRINT.walls is a whole number from 1 to 20"):
        validate_source(program % '{"walls": 0}')
    with pytest.raises(MakerError, match="PRINT must be a literal map"):
        validate_source(program % "dict(walls=3)")
    assert printing.of_program((program % json.dumps(LAMP)).replace("PRINT = ", "PRINT: dict = ")) == LAMP  # written with a type, as PARAMS may be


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
    assert settings["printer_settings_id"] == "Bambu Lab A1 0.4 nozzle" and settings["print_settings_id"] == "0.20mm Standard @BBL A1" and len(settings["filament_settings_id"]) == 2 and len(settings["flush_volumes_matrix"]) == 4
    assert all(len(value) == 2 for key, value in settings.items() if key.startswith("filament_") and isinstance(value, list))

    (tmp_path / "lamp.3mf").write_bytes(packed)
    reader = lib3mf.get_wrapper().CreateModel()
    found = reader.QueryReader("3mf")
    found.ReadFromFile(str(tmp_path / "lamp.3mf"))
    assert found.GetWarningCount() == 0  # every slicer reads it: it is a 3MF by the book
    assert len(brought_back(tmp_path / "lamp.3mf")[0]) == sum(len(part.triangles) for part in parts)  # and Open Maker, when it comes back
    assert save.three_mf(parts, "Lamp", filament=PLA, dressed={"Panel": PANEL}, settings=LAMP) == packed  # the same design gives the same file


def test_each_slot_is_named_after_its_filament_and_not_after_the_preset_its_values_came_from() -> None:
    box, lid = box_and_lid()
    packed = save.three_mf((box, lid), "Box", filament=PLA, dressed={"Lid": PANEL}, settings=LAMP)
    _, settings = unpacked(packed)
    assert settings is not None and settings["filament_settings_id"] == ["Numakers PLA+ Simply Silver", "Numakers PLA+ Pure White"]
    assert settings["filament_vendor"] == ["Numakers", "Numakers"]
    assert b"@Bambu Lab A1 0.4 nozzle" not in packed  # the preset of whoever wrote the printer file is named nowhere
    nameless = printing.project(LAMP, [None])
    assert nameless["filament_settings_id"] == ["PLA"] and nameless["filament_vendor"] == ["Generic"]


def test_the_project_names_the_presets_and_lists_what_it_changes_so_that_goes_along_to_another_printer() -> None:
    settings = printing.project({"walls": 2, "brim": 8}, [PLA])
    assert settings["printer_settings_id"] == "Bambu Lab A1 0.4 nozzle"  # without it Bambu Studio makes a printer up, named after the file
    printer = {"printer_model", "printer_variant", "printable_area", "machine_start_gcode", "nozzle_diameter"}
    assert not printer & set(settings)  # those come from the preset that it names
    # two walls are the A1's own, and still listed: another printer's preset may have three
    assert settings["different_settings_to_system"][0] == "brim_type;brim_width;wall_loops" and settings["wall_loops"] == "2"
    assert not {"raft_first_layer_expansion", "tree_support_wall_count"} & set(settings)  # -1 there, "as it likes" to Bambu Studio, OrcaSlicer refuses
    process = set(settings) - set(printing._printer()["filament"]) - {"different_settings_to_system", "inherits_group", "filament_colour", "filament_multi_colour", "filament_settings_id", "filament_vendor", "filament_self_index", "flush_volumes_matrix"}
    assert process == {"from", "name", "version", "printer_settings_id", "print_settings_id", "brim_type", "brim_width", "wall_loops"}  # nothing the design didn't say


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


def test_what_a_part_needs_comes_from_how_it_lies_on_the_bed_and_a_plain_one_needs_nothing() -> None:
    table = [*box_of((15, 15, 0), (25, 25, 20)), *box_of((0, 0, 20), (40, 40, 25))]  # a top that hangs over its leg
    assert printing.wanted(box_of((0, 0, 0), (40, 40, 20))) == {}
    assert printing.wanted(table) == {"supports": "tree", "brim": 5.0}  # it stands on a small leg, too
    assert printing.wanted(box_of((0, 0, 0), (10, 10, 40))) == {"brim": 8.0}  # taller than it is wide
    bumps = [*box_of((0, 0, 0), (100, 4, 100)), *[face for at in range(0, 100, 10) for face in box_of((at, -1, 50), (at + 5, 0, 50.5))]]
    assert printing.wanted(bumps) == {}  # a panel with small overhangs on its face, like a lithophane: no supports
    inside_out = [(c, b, a) for a, b, c in table]  # as a file of somebody else's may be. Its 3MF is still written
    assert set(printing.wanted(inside_out)) <= {"supports", "brim"}
    assert printing.slicer({"supports": "tree"}) == {"enable_support": "1", "support_type": "tree(auto)"}
    assert printing.slicer({"supports": "none"}) == {"enable_support": "0"}


def test_a_part_that_hangs_gets_supports_in_the_3mf_and_what_the_design_says_comes_first() -> None:
    table = Part("Table", [*box_of((15, 15, 0), (25, 25, 20)), *box_of((0, 0, 20), (40, 40, 25))])
    tower = Part("Tower", box_of((0, 0, 0), (10, 10, 40)), printing={"brim": 0})
    still = Part("Still", table.triangles, printing={"supports": "none"})
    config, settings = unpacked(save.three_mf((table, tower, still), "Three", filament=PLA))
    assert of_object(config, "Still")["enable_support"] == "0" and "support_type" not in of_object(config, "Still")  # what the part says wins
    assert of_object(config, "Table")["support_type"] == "tree(auto)" and of_object(config, "Table")["enable_support"] == "1"
    assert of_object(config, "Tower")["brim_type"] == "no_brim" and settings is not None
    plain, nothing = unpacked(save.three_mf((Part("Block", box_of((0, 0, 0), (40, 40, 20))),), "Block", filament=PLA))
    assert nothing is None and of_object(plain, "Block") == {"name": "Block", "extruder": "1"}  # then the slicer keeps its own printer


def test_full_infill_is_printed_in_lines_since_slicers_refuse_a_grid_at_100() -> None:
    assert printing.read({"infill": 100}, "x") == {"infill": 100, "infill_pattern": "zig-zag"}
    with pytest.raises(MakerError, match="infill_pattern grid doesn't work at 100"):
        printing.read({"infill": 100, "infill_pattern": "grid"}, "x")
    box, lid = box_and_lid()
    grid, gyroid = box._replace(printing={"infill_pattern": "grid"}), lid._replace(printing={"infill": 40, "infill_pattern": "gyroid"})
    config, _ = unpacked(save.three_mf((grid, gyroid), "Solid", filament=PLA, settings={"infill": 100}))
    assert of_object(config, "Box")["sparse_infill_pattern"] == "zig-zag"  # a part in a grid, where PRINT fills it all
    assert of_object(config, "Lid")["sparse_infill_pattern"] == "gyroid"  # its own 40 % may be in any pattern


def test_a_layer_height_is_one_that_the_printer_takes() -> None:
    assert printing.read({"layer_height": 0.08}, "x") == {"layer_height": 0.08} and printing.read({"layer_height": 0.4}, "x") == {"layer_height": 0.4}
    for wrong in (0.05, 0.42):  # Bambu Studio refuses a layer higher than the nozzle of 0.4 mm
        with pytest.raises(MakerError, match="layer_height is a number from 0.08 to 0.4"):
            printing.read({"layer_height": wrong}, "x")


def test_the_settings_of_a_printer_are_taken_only_from_a_project_with_three_filaments(tmp_path: Path) -> None:
    import printer_settings

    project = tmp_path / "two.3mf"
    with zipfile.ZipFile(project, "w") as packed:  # with two, the two speeds of the printer, normal and silent, look like one for each filament
        packed.writestr("Metadata/project_settings.config", json.dumps({"filament_colour": ["#FFFFFF", "#000000"], "machine_max_speed_x": ["500", "200"]}))
    with pytest.raises(SystemExit, match="three filaments or more"):
        printer_settings.main(project, tmp_path)


def test_a_design_in_one_piece_that_hangs_downloads_with_supports(ask: Ask, maker: Maker) -> None:
    table = [*box_of((15, 15, 0), (25, 25, 20)), *box_of((0, 0, 20), (40, 40, 25))]
    design = maker.designs.new("Table")
    maker.designs.add(design, Drawing("PARAMS = {}\n", {}, {}, table, binary_stl(table), ()), "First")
    config, _ = unpacked(ask(f"/api/designs/{design.id}/1.3mf")[1])
    assert of_object(config, "Table")["support_type"] == "tree(auto)"


def test_the_ai_is_told_how_to_say_how_a_part_is_printed_and_each_example_is_taken() -> None:
    from open_maker.ai import INSTRUCTIONS

    page = INSTRUCTIONS.read_text(encoding="utf-8")
    assert all(word in page for word in ("`PRINT` beside `PARAMS`", '`"print"` in the dict of one part', "switches supports on"))
    examples = [ast.literal_eval(one) for one in re.findall(r"`(\{\"[a-z_]+\": .*?\})`", page.split("# What prints well", 1)[1])]
    assert len(examples) == 3 and all(printing.read(one, "x") for one in examples)
    named = re.findall(r"`([a-z_]+)`", page.split("- The words are", 1)[1].split("\n", 1)[0])
    assert len(named) >= 8 and all(word in printing.NUMBERS or word in printing.WORDS for word in named)  # it names no word that is refused


def plates_of(config: ElementTree.Element) -> list[tuple[str, list[str]]]:
    """Each plate's name, and the names of the objects on it."""

    names = {one.get("id"): one.find("metadata[@key='name']").get("value") for one in config.findall("object")}  # type: ignore[union-attr]
    return [(plate.find("metadata[@key='plater_name']").get("value"), [names[one.find("metadata[@key='object_id']").get("value")] for one in plate.findall("model_instance")]) for plate in config.findall("plate")]  # type: ignore[union-attr,misc]


def test_each_filament_gets_plates_of_its_own_so_nothing_changes_filament_while_it_prints() -> None:
    box, lid = box_and_lid()
    parts = (box, lid._replace(name="Panel"), box._replace(name="Base"))
    config, _ = unpacked(save.three_mf(parts, "Lamp", filament=PLA, dressed={"Panel": PANEL}))
    assert plates_of(config) == [("Numakers · PLA+ · Simply Silver", ["Box", "Base"]), ("Numakers · PLA+ · Pure White", ["Panel"])]
    assert {of_object(config, name)["extruder"] for name in ("Box", "Base")} == {"1"} and of_object(config, "Panel")["extruder"] == "2"
    one, _ = unpacked(save.three_mf((box, lid), "Box", filament=PLA))
    assert plates_of(one) == [("Numakers · PLA+ · Simply Silver", ["Box", "Lid"])]  # one filament, one plate
    big = tuple(Part(name, box_of((0, 0, 0), (200, 200, 5))) for name in ("One", "Two"))
    spilled, _ = unpacked(save.three_mf((*big, lid._replace(name="Panel")), "Big", filament=PLA, dressed={"Panel": PANEL}))
    assert [names for _, names in plates_of(spilled)] == [["One"], ["Two"], ["Panel"]]  # what doesn't fit goes on the next plate of its filament
