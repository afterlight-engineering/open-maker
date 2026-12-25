"""Our product lines come with Open Maker: among our designs on the start page from the first start, without internet and without a signature.

Nothing here knows what the lamp's program draws, so that a newer program may take its place."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import TRAY, Ask, draws

from open_maker.engine.errors import MakerError
from open_maker.engine.program import validate_source
from open_maker.product_lines import HERE, ProductLines
from open_maker.server import Maker


def test_the_lithophane_lamp_comes_with_open_maker() -> None:
    lines = ProductLines()
    [lamp] = [one for one in lines.all() if one["name"] == "lithophane-lamp"]
    assert lamp["title"] == "Lithophane desk lamp" and lamp["kind"] == "product line"
    assert all(lamp["pictures"][kind].startswith(f"/api/lines/lithophane-lamp/{kind}?") for kind in ("day", "night", "shade"))
    assert lines.picture("lithophane-lamp", "night")[:4] == b"RIFF"
    title, program, colour = lines.program("lithophane-lamp")
    assert title == "Lithophane desk lamp" and colour == "White" and program == (HERE / "lithophane-lamp" / "program.py").read_text(encoding="utf-8")  # white, till a colour is chosen
    schema = validate_source(program)  # a program for the box like every other, with only build123d and math
    assert schema["name"]["shown_with"] == [{"lamp": [1.0], side: [3.0, 4.0, 5.0]} for side in ("left", "right")]  # the name, with a phone stand on either side
    assert (HERE / "lithophane-lamp" / "night.webp").stat().st_size < 200_000


def test_only_a_whole_folder_whose_program_says_it_is_a_product_line_counts(tmp_path: Path) -> None:
    def put(name: str, program: str, about: str = '{"title": "Lamp"}') -> None:
        place = tmp_path / name
        place.mkdir()
        (place / "program.py").write_text(program, encoding="utf-8")
        (place / "line.json").write_text(about, encoding="utf-8")
        for kind in ("day", "night", "shade"):
            (place / f"{kind}.webp").write_bytes(b"RIFF")

    put("a-lamp", "PRODUCT_LINE = True\n" + TRAY)
    put("not-a-line", TRAY)
    put("broken", "PRODUCT_LINE = True\n" + TRAY, about="{not json")
    put("Not_A_Name", "PRODUCT_LINE = True\n" + TRAY)
    (tmp_path / "a-lamp-without-pictures").mkdir()
    lines = ProductLines(tmp_path)
    assert [one["name"] for one in lines.all()] == ["a-lamp"]
    with pytest.raises(MakerError):
        lines.program("not-a-line")
    with pytest.raises(MakerError):
        lines.picture("a-lamp", "program")


def test_the_start_page_has_the_lines_and_none_of_them_twice(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    pictures = {kind: f"/{kind}" for kind in ("day", "night", "shade")}
    monkeypatch.setattr(maker.ours, "all", lambda: [{"name": "lithophane-lamp", "title": "Lithophane lamp", "colour": "", "pictures": pictures}, {"name": "tray", "title": "Tray", "colour": "", "pictures": pictures}])
    health = ask("/api/health")[1]["data"]
    assert [one["name"] for one in health["lines"]] == ["lithophane-lamp"] and [one["name"] for one in health["examples"]] == ["tray"]
    status, picture = ask(health["lines"][0]["pictures"]["day"])
    assert status == 200 and picture[:4] == b"RIFF"


@draws
def test_a_product_line_opens_as_a_design_of_ones_own_in_the_colour_its_line_says(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    place = tmp_path / "lines" / "tray-line"
    place.mkdir(parents=True)
    (place / "program.py").write_text("PRODUCT_LINE = True\n" + TRAY, encoding="utf-8")
    (place / "line.json").write_text('{"title": "Tray line", "colour": "Black"}', encoding="utf-8")
    for kind in ("day", "night", "shade"):
        (place / f"{kind}.webp").write_bytes(b"RIFF")
    maker.lines = ProductLines(tmp_path / "lines")
    first, second = (ask("/api/lines", {"name": "tray-line"})[1]["data"] for _ in range(2))
    assert first["design"]["title"] == "Tray line" and first["version"]["number"] == 1 and first["design"]["id"] == second["design"]["id"]
    design = maker.designs.open(first["design"]["id"])
    assert maker.designs.version(design, 1).code.startswith("PRODUCT_LINE = True")
    assert design.filament["id"] == "numakers/pla-plus/midnight-gray"  # the filament nearest to Black
    assert ask("/api/program", {"design": design.id, "code": "PRODUCT_LINE = True\n" + TRAY.replace("40", "41")})[0] == 200  # it is one's own, and it may be changed
    assert ask("/api/lines", {"name": "nothing-like-it"})[0] == 404


@draws
def test_the_lithophane_lamp_opens_as_its_program_draws_it_with_the_colours_it_gives(ask: Ask, maker: Maker) -> None:
    opened = ask("/api/lines", {"name": "lithophane-lamp"})[1]["data"]
    design = maker.designs.open(opened["design"]["id"])
    version = maker.designs.version(design, 1)
    assert opened["design"]["title"] == "Lithophane desk lamp" and version.code == maker.lines.program("lithophane-lamp")[1]
    assert all(design.dressed.get(part["name"], {}).get("locked") for part in version.parts if part.get("locked"))  # a part that its program locks, like a lithophane in white, keeps that
    assert [part["name"] for part in version.parts] == ["Lithophane"]  # it starts plain and alone: the lamp and its sides come when chosen
    assert "white" in design.filament["name"].casefold()  # and they come in white, till a colour is chosen
