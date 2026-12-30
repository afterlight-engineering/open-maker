"""A design keeps its own copy of a slicer's colour even without a colour library."""

import pytest
from conftest import Ask

from open_maker.server import Maker


def test_keep_slicer_swatch_and_part_colours(maker: Maker, ask: Ask) -> None:
    maker.filaments.switch(False)
    design = maker.designs.new("Tray")
    swatch = {"id": "bbl:GFA00:10300", "name": "Orange", "maker": "Bambu Lab", "material": "PLA",
              "line": "PLA Basic", "profile": "Bambu PLA Basic @BBL A1", "hexes": ["#ff6a13", "#ffffff"], "finish": "silk"}
    maker.designs.dress(design, {"Lid": {**swatch, "name": "Blue", "hexes": ["#0000ff"]}})
    request = {"design": design.id, "keep_parts": True, "swatch": {**swatch, "nozzle": [250, 260], "bed": [70]}}
    assert ask("/api/filaments/paint", request)[0] == 200
    maker.designs._open.clear()
    saved = maker.designs.open(design.id)
    assert saved.filament == {**swatch, "fill": ""}
    assert saved.dressed["Lid"]["name"] == "Blue"
    for bad in (None, [], {}, {**swatch, "hexes": ["blue"]}):
        assert ask("/api/filaments/paint", {**request, "swatch": bad})[0] == 422
    assert saved.filament == {**swatch, "fill": ""}


def test_adjust_browses_a_makers_exact_material_in_pages(ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.filaments import shelf

    monkeypatch.setattr(shelf, "AT_ONCE", 4)
    makers = ask("/api/filaments")[1]["data"]["makers"]
    lines = next(maker["lines"] for maker in makers if maker["name"] == "Bambu Lab")
    assert next(line["material"] for line in lines if line["line"] == "PLA Basic") == "PLA"
    given = {"maker": "Bambu Lab", "material": "PLA"}
    first, second = [ask("/api/filaments/find", dict(given, offset=start))[1]["data"] for start in (0, 4)]
    assert first["more"] == second["more"] + 4
    rows = [one for page in (first, second) for group in page["groups"] for one in group["colours"]]
    assert len({one["id"] for one in rows}) == 8
    assert all(one["maker"] == "Bambu Lab" and one["material"] == "PLA" for one in rows)


def test_a_swatch_keeps_the_exact_profile_name(ask: Ask, maker: Maker) -> None:
    profile = "Sample  PLA " + "Long name " * 10 + "0.4 nozzle"
    given = {"design": maker.designs.new("Tray").id, "swatch": {"profile": profile, "name": "Warm grey", "hexes": ["#AAAAAA"], "material": "PLA"}}
    assert ask("/api/filaments/paint", given)[1]["data"]["design"]["filament"]["profile"] == profile
