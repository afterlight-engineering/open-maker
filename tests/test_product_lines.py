"""Our product lines come with Open Maker: among our designs on the start page from the first start, without internet and without a signature."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import TRAY, Ask, draws

from open_maker.engine.errors import MakerError
from open_maker.product_lines import ProductLines
from open_maker.server import Maker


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


def test_the_start_page_has_the_lines_and_none_of_them_twice(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    place = tmp_path / "lines" / "tray-line"
    place.mkdir(parents=True)
    (place / "program.py").write_text("PRODUCT_LINE = True\n" + TRAY, encoding="utf-8")
    (place / "line.json").write_text('{"title": "Tray line"}', encoding="utf-8")
    for kind in ("day", "night", "shade"):
        (place / f"{kind}.webp").write_bytes(b"RIFF")
    maker.lines = ProductLines(tmp_path / "lines")
    pictures = {kind: f"/{kind}" for kind in ("day", "night", "shade")}
    monkeypatch.setattr(maker.ours, "all", lambda: [{"name": "tray-line", "title": "Tray line", "colour": "", "pictures": pictures}, {"name": "tray", "title": "Tray", "colour": "", "pictures": pictures}])
    health = ask("/api/health")[1]["data"]
    assert [one["name"] for one in health["lines"]] == ["tray-line"] and [one["name"] for one in health["examples"]] == ["tray"]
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
