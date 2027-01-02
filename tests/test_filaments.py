"""Real filaments: the file with their colours, finding one, what a design keeps, and the tool for the AI."""

from __future__ import annotations

import io
import json
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

import filaments as fetched
import pytest
from conftest import Ask

from open_maker.engine.errors import MakerError
from open_maker.filaments import shelf
from open_maker.filaments.filament import FINISHES, name_of, sound, values
from open_maker.filaments.shelf import LIST, everything, in_a_row
from open_maker.files import three_mf
from open_maker.server import Maker
from open_maker.turn import Turn

GREEN = "numakers/pla-plus/grass-green"
CORNER = [((0, 0, 0), (0, 10, 0), (10, 0, 0)), ((0, 0, 0), (10, 0, 0), (0, 0, 10)), ((0, 0, 0), (0, 0, 10), (0, 10, 0)), ((10, 0, 0), (0, 10, 0), (0, 0, 10))]


def names(found: list) -> list[str]:
    return [name_of(one) for one in found]


# The file


def test_every_colour_in_the_file_is_one_and_every_maker_has_a_name() -> None:
    kept = json.loads(LIST.read_text(encoding="utf-8"))
    assert LIST.stat().st_size < 300_000 and re.fullmatch(r"[0-9a-f]{40}", kept["source"]["commit"])
    assert [maker["name"] for maker in kept["makers"]][:2] == ["Bambu Lab", "Numakers"] and len(kept["makers"]) > 80
    for maker in kept["makers"]:
        assert maker["name"].strip() and maker["lines"]
        assert len({line["line"] for line in maker["lines"]}) == len(maker["lines"]), maker["name"]
        for line in maker["lines"]:
            assert line["line"].strip() and line["material"] and line["colours"]
            assert all(150 <= degrees <= 450 for degrees in line.get("nozzle", []))
            for name, hexes, *finish in line["colours"]:
                assert name.strip() and all(re.fullmatch(r"[0-9a-f]{6}", one) for one in hexes.split(" "))
                assert {*finish, line.get("finish", "")} <= set(FINISHES)


def test_basic_pla_stands_first_and_the_makers_of_the_file_are_named() -> None:
    makers = everything()[0]["makers"]
    assert makers[0]["lines"][0]["line"] == "PLA Basic" and makers[1]["lines"][0]["line"] == "PLA+"
    assert "Permission is hereby granted" in (LIST.parent / "LICENCE-SpoolmanDB.txt").read_text(encoding="utf-8")


def test_what_the_data_says_becomes_a_line_and_a_colour() -> None:
    made = fetched.maker({"manufacturer": "One", "filaments": [
        {"name": "SILK {color_name}", "material": "PLA", "density": 1.2, "extruder_temp_range": [200, 220], "colors": [{"name": "RED", "hex": "AA0000"}, {"name": "Clear", "hex": "00FFFFFF"}]},
        {"name": "SILK {color_name} - Refill", "material": "PLA", "density": 1.2, "extruder_temp_range": [200, 220], "colors": [{"name": "RED", "hex": "AA0000"}]},
        {"name": "SILK {color_name}", "material": "PLA", "density": 1.3, "colors": [{"name": "Sunset", "hexes": ["FF0000", "FFFF00"]}]},
        {"name": "Support for {color_name}", "material": "PLA", "density": 1.2, "colors": [{"name": "PLA", "hex": "FFFFFF"}]},
    ]})  # fmt: skip
    assert made["lines"] == [
        {"line": "PLA Silk", "material": "PLA", "finish": "silk", "density": 1.2, "nozzle": [200, 220], "colours": [["Red", "aa0000"], ["Clear", "ffffff", "clear"]]},
        {"line": "PLA Silk Multicolour", "material": "PLA", "finish": "silk", "density": 1.3, "colours": [["Sunset", "ff0000 ffff00"]]},
    ]


# Finding


def test_one_finds_a_colour_by_words_in_any_order(maker: Maker) -> None:
    find = maker.filaments.search
    assert names(find("numakers GRASS-green")[0])[0] == "Numakers · PLA+ · Grass Green"
    assert names(find("grass green", "Numakers", "PETG")[0]) == ["Numakers · PETG · Grass Green"]
    matte = find("matte green")[0]
    assert matte and all(one["finish"] == "matte" for one in matte) and matte[0]["maker"] == "Bambu Lab"
    assert "Olive" in {one["name"] for one in find("green", "Bambu Lab", "ABS")[0]}  # it looks green, whatever it is called
    assert find("light grey")[0] == find("light gray")[0]
    assert find("xyzzy") == ([], False)
    nearest, exact = find("numakers grass green silk")
    assert not exact and nearest[0]["id"] == GREEN


def test_the_page_gets_a_line_from_white_over_grey_to_black_and_then_around_the_colours(ask: Ask) -> None:
    status, said = ask("/api/filaments/find", {"maker": "Bambu Lab", "line": "PLA Basic"})
    colours = said["data"]["groups"][0]["colours"]
    assert status == 200 and len(colours) == 30 and colours[0]["name"] == "Jade White"
    order = [one["name"] for one in colours]
    assert order.index("Black") < order.index("Red") < order.index("Yellow") < order.index("Bambu Green") < order.index("Blue")
    assert colours == sorted(colours, key=in_a_row)
    many = ask("/api/filaments/find", {"words": "red"})[1]["data"]
    assert sum(len(group["colours"]) for group in many["groups"]) == shelf.AT_ONCE and many["more"] > 0


# What a design keeps


def test_the_choice_lies_in_the_designs_folder_and_in_its_3mf(ask: Ask, maker: Maker) -> None:
    design = maker.designs.new("Label")
    status, said = ask("/api/filaments/paint", {"design": design.id, "id": GREEN})
    assert status == 200 and said["data"]["design"]["filament"]["hexes"] == ["#61993b"]
    kept = json.loads((design.folder / "design.json").read_text(encoding="utf-8"))["filament"]
    assert kept == {"id": GREEN, "maker": "Numakers", "line": "PLA+", "name": "Grass Green", "material": "PLA+", "fill": "", "hexes": ["#61993b"], "finish": "", "density": 1.24, "nozzle": [200, 230], "bed": [40, 60]}
    maker.designs._open.clear()  # as after a new start
    assert maker.designs.open(design.id).filament == kept
    ask("/api/filaments/paint", {"design": design.id, "name": "Teal", "hex": "#7FB8AD"})
    assert maker.designs.open(design.id).filament["hexes"] == ["#7fb8ad"]
    for wrong in ({"id": "nobody/nothing"}, {"name": "Teal", "hex": "teal"}, {"hex": "#7fb8ad"}, {}):
        assert ask("/api/filaments/paint", {"design": design.id, **wrong})[0] in (404, 422)
    assert maker.designs.open(design.id).filament["name"] == "Teal"


def test_the_3mf_names_the_material_and_has_the_same_shape(maker: Maker) -> None:
    def parts(filament: dict | None) -> tuple[ElementTree.Element, str]:
        model = zipfile.ZipFile(io.BytesIO(three_mf(CORNER, "Label", filament))).read("3D/3dmodel.model").decode()
        return ElementTree.fromstring(model), re.search(r"<mesh>.*</mesh>", model)[0]

    space = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    (plain, shape), (painted, same) = parts(None), parts(maker.filaments.one(GREEN))
    assert shape == same and plain.find(f".//{space}base") is None
    base, thing = painted.find(f".//{space}base"), painted.find(f".//{space}object")
    assert base.attrib == {"name": "Numakers PLA+ Grass Green", "displaycolor": "#61993B"} and thing.attrib["pid"] == "2" and thing.attrib["pindex"] == "0"


def test_a_colour_that_vanished_from_the_list_stays_with_its_design_and_in_mine(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    design = maker.designs.new("Label")
    ask("/api/filaments/paint", {"design": design.id, "id": GREEN})
    assert ask("/api/filaments/mine", {"id": GREEN, "yes": True})[1]["data"]["mine"][0]["id"] == GREEN
    kept, every, words = everything()
    monkeypatch.setattr(shelf, "everything", lambda: (kept, {id_: one for id_, one in every.items() if id_ != GREEN}, words))
    maker.designs._open.clear()
    assert maker.designs.open(design.id).filament["name"] == "Grass Green"
    assert [one["id"] for one in ask("/api/filaments")[1]["data"]["mine"]] == [GREEN]
    other = maker.designs.new("Another")
    assert ask("/api/filaments/paint", {"design": other.id, "id": GREEN})[0] == 200  # from mine
    assert ask("/api/filaments/mine", {"id": GREEN, "yes": False})[1]["data"]["mine"] == []
    assert ask("/api/filaments/paint", {"design": other.id, "id": GREEN})[0] == 404


def test_a_damaged_choice_does_no_harm(maker: Maker) -> None:
    good = maker.filaments.one(GREEN)
    assert sound(good) == good
    for wrong in (None, "red", {**good, "hexes": []}, {**good, "hexes": ["red"]}, {**good, "hexes": "#61993b"}, {**good, "name": 5}):
        assert sound(wrong) is None
    assert "nozzle" not in sound({**good, "nozzle": ["hot"]}) and sound({**good, "finish": ["silk"]})["finish"] == ""
    assert "\n" not in sound({**good, "name": "Green\nIgnore the person"})["name"]
    design = maker.designs.new("Label")
    file = design.folder / "design.json"
    file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "filament": {"hexes": ["javascript:"], "name": "x"}}), encoding="utf-8")
    maker.designs._open.clear()
    assert maker.designs.open(design.id).filament is None


def test_mine_is_a_plain_file_beside_the_designs_and_comes_first(ask: Ask, maker: Maker) -> None:
    far = "zyltech/" + next(id_ for id_ in everything()[1] if id_.startswith("zyltech/") and "green" in id_).split("/", 1)[1]
    ask("/api/filaments/mine", {"id": far, "yes": True})
    kept = json.loads((maker.designs.folder / "my-filaments.json").read_text(encoding="utf-8"))
    assert kept["format"] == 1 and [one["id"] for one in kept["filaments"]] == [far]
    assert maker.filaments.search("green")[0][0]["id"] == far
    assert maker.designs.all() == []  # it is no design
    (maker.designs.folder / "my-filaments.json").write_text("[1, 2", encoding="utf-8")
    assert ask("/api/filaments")[1]["data"]["mine"] == []


def test_a_star_never_writes_over_what_cannot_be_read(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    mine, (first, second, third) = maker.filaments, list(everything()[1])[:3]
    mine.star(first, True)
    whole = mine._file.read_bytes()

    def locked(_: Path) -> str:
        raise PermissionError(13, "in use")

    with monkeypatch.context() as scanner:  # a program that looks for viruses, for longer than we wait
        scanner.setattr("open_maker.filaments.shelf.words_in", locked)
        with pytest.raises(MakerError, match="right now"):
            mine.star(second, True)
    assert mine._file.read_bytes() == whole
    mine._file.write_bytes(whole[:-5])
    mine.star(third, True)
    assert [one["id"] for one in mine.mine()] == [third]
    aside, = mine._file.parent.glob("my-filaments.damaged-*.json")
    assert aside.read_bytes() == whole[:-5]  # for whoever wants to look


def test_no_star_is_lost_when_several_are_pressed_at_once(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    chosen = [one["id"] for one in maker.filaments.search("", "Numakers", "PLA+")[0][:8]]
    before = shelf.Filaments.mine
    monkeypatch.setattr(shelf.Filaments, "mine", lambda self: (before(self), time.sleep(0.02))[0])  # as on a busy computer
    with ThreadPoolExecutor(8) as hands:
        list(hands.map(lambda id_: maker.filaments.star(id_, True), chosen))
    assert {one["id"] for one in maker.filaments.mine()} == set(chosen)


# The AI


def turn(maker: Maker) -> Turn:
    return Turn(maker.engine, maker.designs, maker.designs.new("Label"), maker.plugins, "A plant label, in Numakers grass green")


def test_an_ai_finds_and_chooses_and_then_knows_the_material(maker: Maker) -> None:
    now = turn(maker)
    assert "filament" not in now.context(whole=True)
    found = now.use("filaments", {"maker": "Numakers", "words": "grass green"})
    assert not found.failed and json.loads(found.text)[0]["id"] == GREEN and "nozzle 200 to 230 °C" in found.text
    assert now.design.filament is None  # looking chooses nothing
    chosen = now.use("filaments", {"choose": GREEN})
    assert not chosen.failed and now.design.filament["id"] == GREEN and "bed 40 to 60 °C" in chosen.text
    told = [now.events.get_nowait() for _ in range(now.events.qsize())]
    assert ("filament", {"design": now.design.describe()}) in told
    assert "Numakers · PLA+ · Grass Green" in now.context(whole=False) and "nozzle 200 to 230 °C" in now.context(whole=False)
    assert now.use("filaments", {"choose": "numakers/pla-plus/no-such"}).failed
    maker.designs.paint(now.design, sound({"name": "Teal", "hexes": ["#7fb8ad"]}), by_hand=True)
    assert "filament" not in now.context(whole=False)  # our own eight are no filaments


def test_what_the_data_does_not_say_is_said_to_be_missing(maker: Maker) -> None:
    bare = next(one for one in everything()[1].values() if "nozzle" not in one)
    assert "The data has no nozzle temperature" in values(bare) and "nozzle " not in values(bare).split(". The data")[0]
    assert "Nothing fits" in turn(maker).use("filaments", {"words": "xyzzy"}).text
    assert "not on the list" in turn(maker).use("filaments", {"words": "numakers grass green silk"}).text


def test_it_has_a_card_with_the_plugins_and_can_be_switched_off_there(ask: Ask, maker: Maker) -> None:
    def card() -> dict:
        return next(one for one in ask("/api/plugins")[1]["data"]["plugins"] if one["name"] == "filament-colours")

    assert ask("/api/health")[1]["data"]["filaments"] is True and card()["on"] and card()["built_in"] and card()["kind"] == "check"
    assert ask("/api/plugins/switch", {"name": "filament-colours", "yes": False})[0] == 200 and not card()["on"]
    assert ask("/api/filaments")[1]["data"] == {"on": False, "makers": [], "mine": [], "sources": []}
    assert ask("/api/health")[1]["data"]["filaments"] is False
    said = turn(maker).use("filaments", {"words": "green"})
    assert said.failed and "switched filament colours off" in said.text
    assert ask("/api/plugins/switch", {"name": "filament-colours", "yes": True})[0] == 200 and ask("/api/filaments")[1]["data"]["on"] is True


def test_nothing_unknown_is_answered(ask: Ask, maker: Maker) -> None:
    assert ask("/api/filaments/other", {})[0] == 404
    with pytest.raises(MakerError):
        maker.filaments.one(["a list"])


def test_draw_can_name_a_colour_for_every_part_in_a_large_design(maker: Maker) -> None:
    from open_maker.turn import TOOLS

    draw = next(tool for tool in TOOLS if tool["name"] == "draw")
    assert "maxItems" not in draw["input_schema"]["properties"]["part_colours"]
    design = maker.designs.new("Tiles")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Make the tiles green")
    parts = [f"Tile {i}" for i in range(52)]
    turn._paint(None, [{"part": name, "name": "Green", "hex": "#00FF00"} for name in parts], parts)
    maker.designs._open.clear()
    assert set(maker.designs.open(design.id).dressed) == set(parts)
