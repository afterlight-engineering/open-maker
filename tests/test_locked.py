"""A part that its program locks stays in the filament it gives it, whatever the person or the AI chooses, and says why."""

from __future__ import annotations

import io
import zipfile
from typing import Any
from xml.etree import ElementTree

import pytest
from conftest import TRAY, Ask
from test_parts import box_and_lid
from test_printing import PANEL, PLA, plates_of, unpacked

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.filaments.shelf import Filaments
from open_maker.filaments.tool import as_the_program_says
from open_maker.parts import named, save
from open_maker.parts.named import Part
from open_maker.server import Maker

WHITE = {"name": "White", "hex": "#f3f1ea"}
PETG: Any = {"id": "bambu/petg/black", "maker": "Bambu Lab", "line": "PETG HF", "name": "Black", "material": "PETG", "hexes": ["#000000"], "finish": ""}


def slots(packed: bytes) -> dict[str, str]:
    config = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(packed)).read("Metadata/model_settings.config"))
    return {one.find("metadata[@key='name']").get("value"): one.find("metadata[@key='extruder']").get("value") for one in config.findall("object")}  # type: ignore[union-attr,misc]


def locked_lamp(maker: Maker) -> Any:
    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    parts = (Part("Base", [triangle]), Part("Panel", [triangle], colour=WHITE, locked="Light comes through white only."))
    design = maker.designs.new("Lamp")
    version = maker.designs.add(design, Drawing(TRAY, {}, {}, [triangle] * 2, binary_stl([triangle] * 2), (), parts), "x")
    as_the_program_says(Filaments(maker.settings, maker.designs), design, version.parts)
    return design


def test_locked_says_why_and_needs_the_colour_it_keeps() -> None:
    assert named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "colour": "white", "locked": " Light  comes through\\nwhite only. "}], 2)[1]["locked"] == "Light comes through\\nwhite only."
    with pytest.raises(MakerError, match="locked keeps the colour that the program gives it, so it needs a colour, too"):
        named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "locked": "Why"}], 2)
    with pytest.raises(MakerError, match="locked says why its colour stays"):
        named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "colour": "white", "locked": True}], 2)


def test_a_locked_part_keeps_its_filament_whatever_is_chosen_for_all_of_it_or_for_it(ask: Ask, maker: Maker) -> None:
    design = locked_lamp(maker)
    panel = design.dressed["Panel"]
    assert panel["locked"] == "Light comes through white only." and panel["maker"] == "Numakers" and panel["name"] == "Pure White"
    status, said = ask("/api/filaments/paint", {"design": design.id, "name": "Red", "hex": "#c0392b"})
    assert status == 200 and said["data"]["design"]["dressed"] == {"Panel": panel}
    status, said = ask("/api/filaments/paint", {"design": design.id, "name": "Red", "hex": "#c0392b", "part": "Panel"})
    assert status == 409 and said["error"]["message"] == "“Panel” stays in its filament: Light comes through white only."
    maker.designs.dress(design, {"Panel": {**PETG, "by_hand": True}})  # as the AI would
    assert maker.designs.open(design.id).dressed["Panel"] == panel  # and kept so, read again from its folder
    assert slots(ask(f"/api/designs/{design.id}/1.3mf")[1]) == {"Base": "1", "Panel": "2"}


def test_a_part_that_its_program_locks_no_more_may_be_chosen_again(ask: Ask, maker: Maker) -> None:
    design = locked_lamp(maker)
    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    version = maker.designs.add(design, Drawing(TRAY, {}, {}, [triangle] * 2, binary_stl([triangle] * 2), (), (Part("Base", [triangle]), Part("Panel", [triangle], colour=WHITE))), "y")
    as_the_program_says(Filaments(maker.settings, maker.designs), design, version.parts)
    assert "locked" not in design.dressed["Panel"] and design.dressed["Panel"]["name"] == "Pure White"
    assert ask("/api/filaments/paint", {"design": design.id, "name": "Red", "hex": "#c0392b", "part": "Panel"})[0] == 200


def test_the_plates_of_a_filament_that_a_part_keeps_come_first() -> None:
    box, lid = box_and_lid()
    parts = (box, lid._replace(name="Panel", colour={"name": "White", "hex": "#f1ece1"}, locked="Light comes through white only."), box._replace(name="Base"))
    config, _ = unpacked(save.three_mf(parts, "Lamp", filament=PLA, dressed={"Panel": PANEL}))
    assert plates_of(config) == [("Numakers · PLA+ · Pure White", ["Panel"]), ("Numakers · PLA+ · Simply Silver", ["Box", "Base"])]
    unlocked, _ = unpacked(save.three_mf((box, lid._replace(name="Panel"), box._replace(name="Base")), "Lamp", filament=PLA, dressed={"Panel": PANEL}))
    assert [name for name, _ in plates_of(unlocked)] == ["Numakers · PLA+ · Simply Silver", "Numakers · PLA+ · Pure White"]  # else the filament of most parts first


SILVER = {"name": "Silver", "hex": "#9aa0a6"}


def test_the_colour_of_the_rest_is_on_all_but_the_locked_part_and_what_the_person_chose_and_on_parts_that_come_later(ask: Ask, maker: Maker) -> None:
    """The lamp's base and sides had the program's grey, so choosing red in Adjust changed nothing, and the 3MF was grey."""

    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    panel = Part("Panel", [triangle], colour=WHITE, locked="Light comes through white only.")
    design = maker.designs.new("Lamp")
    version = maker.designs.add(design, Drawing(TRAY, {}, {}, [triangle] * 4, binary_stl([triangle] * 4), (), (Part("Base", [triangle], colour=SILVER), Part("Left", [triangle], colour=SILVER), Part("Right", [triangle], colour=SILVER), panel)), "x")
    shelf = Filaments(maker.settings, maker.designs)
    as_the_program_says(shelf, design, version.parts)
    assert {"Base", "Left", "Right", "Panel"} <= design.dressed.keys()
    ask("/api/filaments/paint", {"design": design.id, "part": "Right", "name": "Olive", "hex": "#6b6a3c"})
    status, said = ask("/api/filaments/paint", {"design": design.id, "name": "Red", "hex": "#c0392b", "keep": True})  # "Colour of the other parts"
    assert status == 200 and said["data"]["design"]["filament"]["name"] == "Red"
    assert set(design.dressed) == {"Right", "Panel"} and design.dressed["Right"]["by_hand"] and design.dressed["Panel"]["locked"]  # the base and the left side follow the design now

    # the next drawing brings another part that the program colours: it is in their red, too, and the base stays so
    version = maker.designs.add(design, Drawing(TRAY, {}, {}, [triangle] * 4, binary_stl([triangle] * 4), (), (Part("Base", [triangle], colour=SILVER), Part("Phone", [triangle], colour=SILVER), Part("Right", [triangle], colour=SILVER), panel)), "y")
    as_the_program_says(shelf, design, version.parts)
    assert set(design.dressed) == {"Right", "Panel"}
    packed = ask(f"/api/designs/{design.id}/2.3mf")[1]
    assert slots(packed) == {"Base": "1", "Phone": "1", "Right": "2", "Panel": "3"}
    materials = zipfile.ZipFile(io.BytesIO(packed)).read("3D/Objects/object_1.model").decode().upper()
    assert all(one["hexes"][0].upper() in materials for one in (design.filament, design.dressed["Right"], design.dressed["Panel"]))


def test_a_design_of_ours_opens_with_the_colours_its_program_gives_and_locks(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    parts = (Part("Base", [triangle]), Part("Panel", [triangle], colour=WHITE, locked="Light comes through white only."))
    drawn = Drawing(TRAY, {}, {}, [triangle] * 2, binary_stl([triangle] * 2), (), parts)
    monkeypatch.setattr(maker.ours, "drawn", lambda _name: ("Lamp", drawn))
    monkeypatch.setattr(maker.ours, "all", lambda: [{"name": "lamp", "title": "Lamp", "colour": "Black"}])
    design = maker.designs.open(ask("/api/examples", {"name": "lamp"})[1]["data"]["design"]["id"])
    assert design.dressed["Panel"]["locked"] == "Light comes through white only." and design.dressed["Panel"]["name"] == "Pure White"  # as a product line of ours on our list asks
    assert "Base" not in design.dressed and design.filament["id"] == "numakers/pla-plus/midnight-gray"  # the rest in the colour on our list
