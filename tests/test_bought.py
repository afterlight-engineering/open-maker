"""A part that one buys, like a light that goes into a lamp: shown where it goes, and in nothing that is printed, checked or measured."""

from __future__ import annotations

import contextlib
import io
import json
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any
from xml.etree import ElementTree

import pytest
from conftest import Ask, draws, needs_links
from test_designs import box_of
from test_parts import runner  # noqa: F401 - a fixture

from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.stl import read_stl_bytes
from open_maker.filaments.tool import by_the_program
from open_maker.parts import named
from open_maker.server import Maker
from open_maker.steps import tool

SPACES = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}

# A base with a cup beside it, a light that one buys lying in the base, and a cover that says it sits on the light.
LAMP = '''\
from build123d import *

PARAMS = {"wide": {"value": 40, "min": 30, "max": 60, "step": 1, "label": "Width"}}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def build(p):
    return {
        "Base": Box(p["wide"], 20, 5, align=LOW),
        "Cup": {"shape": Pos(p["wide"] / 2 + 10, 0, 0) * Cylinder(5, 10, align=LOW), "on": "Base"},
        "Light": {"shape": Pos(0, 0, 5) * Cylinder(8, 3, align=LOW), "bought": "Battery LED puck light, 71 mm", "on": "Base"},
        "Cover": {"shape": Pos(0, 0, 8) * Box(20, 18, 2, align=LOW), "on": "Light"},
    }
'''


def about(*more: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": "Base", "triangles": 12}, *more]


def test_bought_says_what_one_buys_in_a_few_words() -> None:
    found = named.read(about({"name": "Light", "triangles": 12, "bought": "  Battery LED\tpuck light ", "on": "Base"}), 24)
    assert found[1]["bought"] == "Battery LED puck light" and found[0]["bought"] is None


@pytest.mark.parametrize(("bought", "says"), [("", "bought says what one buys, in 1 to 80 letters"), ("x" * 81, "in 1 to 80 letters"), (7, "in 1 to 80 letters")])
def test_bought_that_says_nothing_one_can_buy_is_refused(bought: Any, says: str) -> None:
    with pytest.raises(MakerError, match=says):
        named.read(about({"name": "Light", "triangles": 12, "bought": bought}), 24)


@pytest.mark.parametrize("more", [{"fit": "press"}, {"bends": {"round": [[0, 0, 0], [1, 0, 0]], "from": -10, "to": 10}}])
def test_a_bought_part_neither_bends_nor_has_a_fit(more: dict[str, Any]) -> None:
    with pytest.raises(MakerError, match="is bought, so it neither bends nor has a fit"):
        named.read(about({"name": "Light", "triangles": 12, "bought": "A light", **more}), 24)


def test_a_bought_part_may_say_what_colour_it_is_for_the_eye_but_it_is_never_a_filament() -> None:
    found = named.read(about({"name": "Light", "triangles": 12, "bought": "A light", "colour": "#f4f4f2"}), 24)
    assert found[1]["colour"] == {"name": "#f4f4f2", "hex": "#f4f4f2"}
    assert by_the_program([{**found[0], "colour": {"name": "Red", "hex": "#c0392b"}}, found[1]]) == {"Base": {"name": "Red", "hex": "#c0392b"}}  # so it is no filament


def test_a_bought_part_goes_in_along_a_direction_and_does_not_turn() -> None:
    found = named.read(about({"name": "Light", "triangles": 12, "bought": "A light", "on": "Base", "opens": {"along": [0, 0.6, 0.8], "by": 30}}), 24)
    assert found[1]["opens"] == {"along": [0.0, 0.6, 0.8], "by": 30.0}
    with pytest.raises(MakerError, match="is bought, so it goes in along a direction"):
        named.read(about({"name": "Light", "triangles": 12, "bought": "A light", "opens": {"turn": 90, "round": [[0, 0, 0], [1, 0, 0]]}}), 24)


def test_what_is_bought_is_kept_and_read_again_beside_the_printed_parts() -> None:
    triangles = box_of((0, 0, 0), (40, 20, 5)) + box_of((0, 0, 5), (10, 10, 8))
    parts = named.divided(named.read(about({"name": "Light", "triangles": 12, "bought": "A light", "on": "Base"}), 24), triangles)
    kept = named.kept(parts)
    assert kept[1]["bought"] == "A light" and "bought" not in kept[0]
    printed = named.again(json.loads(json.dumps([kept[0], {**kept[0], "name": "Lid"}])))
    assert named.bought_again(json.loads(json.dumps(kept[1:])), printed) == [{**kept[1], "when": None, "group": None, "label": None, "fit": None, "colour": None, "relief": None, "seam": 0, "printing": None, "locked": None}]
    assert named.bought_again([{**kept[1], "on": "Gone"}], printed)[0]["on"] is None
    assert named.bought_again([{**kept[1], "bought": None}], printed) == []  # not bought after all: damaged, and only shown
    assert named.bought_again([{"name": "Light"}], printed) == [] and named.bought_again(None, printed) == []


def test_a_bought_part_may_have_a_label_but_is_never_printed_or_locked() -> None:
    triangles = box_of((0, 0, 0), (40, 20, 5)) + box_of((0, 0, 5), (10, 10, 8))
    parts = named.divided(named.read(about({"name": "Left: Charger", "triangles": 12, "bought": "A charger", "on": "Base", "label": "Charger"}), 24), triangles)
    kept = named.kept(parts)
    assert kept[1]["label"] == "Charger"
    assert named.bought_again(json.loads(json.dumps(kept[1:])), named.again(json.loads(json.dumps(kept[:1]))))[0]["label"] == "Charger"
    with pytest.raises(MakerError, match="is bought"):
        named.read(about({"name": "Light", "triangles": 12, "bought": "A light", "colour": "white", "locked": "White only"}), 24)
    with pytest.raises(MakerError, match="locked keeps the colour"):
        named.read(about({"name": "Light", "triangles": 12, "bought": "A light", "locked": "White only"}), 24)


def test_bought_parts_come_last_in_the_mesh_so_that_the_printed_ones_keep_their_numbers() -> None:
    printed = box_of((0, 0, 0), (40, 20, 5))
    light = named.Part("Light", box_of((0, 0, 5), (10, 10, 8)), bought="A light")
    mesh = named.with_bought(printed, [], (light,), "Lamp")
    assert [(one["name"], one.get("bought")) for one in mesh["parts"]] == [("Lamp", None), ("Light", "A light")]
    assert len(mesh["indices"]) == 3 * 24
    assert named.with_bought(printed, [], (), "Lamp") == named.mesh(printed, [])


def engine_with(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, said: list[dict[str, Any]], shapes: list[list[Any]]) -> Native:
    class Box:
        stl = tmp_path / "part.stl"

        def draw(self, *_: Any) -> dict[str, Any]:
            return {"ok": True, "left_sharp": 0, "parts": said}

    Box.stl.write_bytes(binary_stl([triangle for shape in shapes for triangle in shape]))
    engine = Native()
    monkeypatch.setattr(engine._boxes, "one", lambda: contextlib.nullcontext(Box()))
    return engine


ONE = "from build123d import *\n\nPARAMS = {\"wide\": {\"value\": 40, \"min\": 20, \"max\": 60, \"step\": 1, \"label\": \"Width\"}}\n\n\ndef build(p):\n    return Box(1, 1, 1)\n"


def test_the_engine_takes_what_is_bought_apart_from_what_is_printed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    said = [{"name": "Light", "triangles": 12, "bought": "A light", "on": "Base"}, {"name": "Base", "triangles": 12}, {"name": "Cover", "triangles": 12, "on": "Light"}]
    drawn = engine_with(monkeypatch, tmp_path, said, [box_of((0, 0, 5), (10, 10, 8)), box_of((0, 0, 0), (40, 20, 5)), box_of((0, 0, 8), (20, 20, 10))]).draw(ONE)
    assert [(part.name, part.on) for part in drawn.parts] == [("Base", None), ("Cover", None)]  # what carries it is not printed
    assert [(part.name, part.on, part.bought) for part in drawn.bought] == [("Light", "Base", "A light")]
    assert len(drawn.triangles) == 24 and len(read_stl_bytes(drawn.stl)[1]) == 24


def test_beside_one_printed_part_what_is_bought_lies_down_with_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    said = [{"name": "Stand", "triangles": 12, "lies_on": "front"}, {"name": "Light", "triangles": 12, "bought": "A light"}]
    drawn = engine_with(monkeypatch, tmp_path, said, [box_of((0, 10, 0), (40, 20, 5)), box_of((0, 20, 0), (10, 25, 5))]).draw(ONE)
    assert drawn.parts == () and len(drawn.triangles) == 12
    lowest = min(corner[2] for face in drawn.triangles for corner in face)
    light = [corner[2] for face in drawn.bought[0].triangles for corner in face]
    assert lowest == 0 and min(light) == pytest.approx(10) and max(light) == pytest.approx(15)  # it stays 10 mm behind the stand's front


def test_a_choice_that_shows_only_bought_parts_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    said = [{"name": "Light", "triangles": 12, "bought": "A light"}]
    with pytest.raises(MakerError, match="only bought parts are shown"):
        engine_with(monkeypatch, tmp_path, said, [box_of((0, 0, 0), (10, 10, 8))]).draw(ONE)


def test_a_rough_drawing_has_what_is_bought_last_as_well(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = Native()
    shapes = [box_of((0, 0, 5), (10, 10, 8)), box_of((0, 0, 0), (40, 20, 5)), box_of((0, 0, 8), (20, 20, 10))]
    said = [{"name": "Light", "triangles": 12, "bought": "A light"}, {"name": "Base", "triangles": 12}, {"name": "Cover", "triangles": 12}]
    monkeypatch.setattr(engine._live, "draw", lambda *_: type("Shape", (), {"triangles": [face for shape in shapes for face in shape], "parts": named.read(said, 36)})())
    rough = engine.rough(ONE, {})
    assert rough is not None and [one["name"] for one in rough.parts] == ["Base", "Cover", "Light"]
    assert rough.triangles[:12] == shapes[1] and rough.triangles[24:] == shapes[0]
    engine.close()


def test_the_step_file_has_no_bought_part(runner: ModuleType) -> None:  # noqa: F811 - the fixture
    given = {"Base": 1, "Light": {"shape": 2, "bought": "A light"}, "Lid": {"shape": 3}}
    assert list(runner._shown(given, {})) == ["Base", "Lid"]
    assert "bought" in runner.SAID


@draws
def test_a_bought_part_is_shown_and_never_printed_checked_or_measured(ask: Ask, maker: Maker) -> None:
    drawn = maker.engine.draw(LAMP)
    assert [part.name for part in drawn.parts] == ["Base", "Cup", "Cover"] and [part.name for part in drawn.bought] == ["Light"]
    design = maker.designs.new("Lamp")
    maker.designs.add(design, drawn, "First")
    printed = len(drawn.triangles)

    shown = ask(f"/api/designs/{design.id}/1")[1]["data"]
    parts = shown["mesh"]["parts"]
    assert [(one["name"], one.get("bought")) for one in parts] == [("Base", None), ("Cup", None), ("Cover", None), ("Light", "Battery LED puck light, 71 mm")]
    assert parts[3]["on"] == "Base" and parts[2]["on"] is None
    assert len(shown["mesh"]["indices"]) == 3 * (printed + parts[3]["triangles"])

    version = maker.designs.version(design, 1)  # read again from its files
    assert [one["name"] for one in version.parts] == ["Base", "Cup", "Cover"] and [one["name"] for one in version.bought] == ["Light"]
    stl = ask(f"/api/designs/{design.id}/1.stl")[1]
    assert len(read_stl_bytes(stl)[1]) == printed
    model = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(ask(f"/api/designs/{design.id}/1.3mf")[1])).read("3D/3dmodel.model"))
    assert [one.get("name") for one in model.findall(".//m:object", SPACES)] == ["Base", "Cup", "Cover"]
    assert zipfile.ZipFile(io.BytesIO(ask(f"/api/designs/{design.id}/1/parts.zip")[1])).namelist() == ["Lamp-v1-Base.stl", "Lamp-v1-Cup.stl", "Lamp-v1-Cover.stl"]
    step = ask(f"/api/designs/{design.id}/1.step")[1].decode("ascii")
    assert "Lamp-v1 Cover" in step and "Light" not in step

    several = ask(f"/api/designs/{design.id}/1/parts")[1]["data"]
    assert len(several["parts"]) == 3 and "Light" not in json.dumps(several)  # measured, put on the bed and looked at without it

    # Worked out from the shapes, the light goes in too, under its own number after the printed parts. Here it slides in under the cover
    worked = ask(f"/api/designs/{design.id}/1/steps")[1]["data"]["steps"]
    assert [step["parts"] for step in worked] == [[0, 1], [2], [3]] and worked[2]["from"] is not None
    assert "Light" not in json.dumps(ask(f"/api/designs/{design.id}/1/parts")[1]["data"])  # the checks still never see it

    with pytest.raises(MakerError, match="the first step is what the rest is built on"):
        tool.use(maker.designs, design, version, {"steps": [{"do": "put", "parts": ["Light"], "says": "Lay the light down."}, {"do": "put", "parts": ["Base", "Cup", "Cover"], "says": "Put the rest on."}]})
    with pytest.raises(MakerError, match="“Light” is bought. To fix parts with it, fasten them"):
        tool.use(maker.designs, design, version, {"steps": [{"do": "put", "parts": ["Base"], "says": "Lay the base down."}, {"do": "put", "parts": ["Cup", "Cover"], "from": {"up": 30}, "says": "Put on the rest."}, {"do": "fasten", "parts": ["Light"], "says": "Fix it."}]})
    said = tool.use(maker.designs, design, version, {"steps": [{"do": "put", "parts": ["Base"], "says": "Lay the base down."}, {"do": "put", "parts": ["Light"], "from": {"up": 20}, "says": "Put the light in."}, {"do": "put", "parts": ["Cup", "Cover"], "from": {"up": 30}, "says": "Put on the cup and the cover."}]})
    assert "steps" in said
    theirs = ask(f"/api/designs/{design.id}/1/steps")[1]["data"]
    assert theirs["version"] == 1 and [step["parts"] for step in theirs["steps"]] == [[0], [3], [1, 2]]
    # Without a step of its own, it goes in where its shape says, after the steps that were written
    tool.use(maker.designs, design, version, {"steps": [{"do": "put", "parts": ["Base"], "says": "Lay the base down."}, {"do": "put", "parts": ["Cup", "Cover"], "from": {"up": 30}, "says": "Put on the cup and the cover."}]})
    assert ask(f"/api/designs/{design.id}/1/steps")[1]["data"]["steps"][-1]["parts"] == [3]

    status, moved = ask("/api/resize", {"design": design.id, "number": 1, "sizes": {"wide": 50}})
    assert status == 200 and moved["data"]["version"]["mesh"]["parts"][-1]["name"] == "Light"
    status, bent = ask("/api/moving", {"design": design.id, "number": 2, "sizes": {"wide": 45}, "fine": True})
    assert status == 200 and bent["data"]["mesh"]["parts"][-1].get("bought") == "Battery LED puck light, 71 mm"


@draws
@needs_links
def test_a_link_in_place_of_what_is_bought_is_not_followed(maker: Maker, tmp_path: Path) -> None:
    drawn = maker.engine.draw(LAMP)
    design = maker.designs.new("Lamp")
    maker.designs.add(design, drawn, "First")
    version = maker.designs.version(design, 1)
    assert [part.name for part in version.bought_parts()] == ["Light"]
    (version.folder / "bought.stl").rename(tmp_path / "elsewhere.stl")
    (version.folder / "bought.stl").symlink_to(tmp_path / "elsewhere.stl")
    assert maker.designs.version(design, 1).bought_parts() == ()  # the folder may be from anybody, so a link leads nowhere


def cup_with(light_way: dict[str, Any] | None, lid: bool) -> list[named.Part]:
    """A base with a cup round a light, maybe a lid over it, and a holder beside it."""

    walls = [box_of((-12, -12, 5), (-10, 12, 15)), box_of((10, -12, 5), (12, 12, 15)), box_of((-10, -12, 5), (10, -10, 15)), box_of((-10, 10, 5), (10, 12, 15))]
    parts = [named.Part("Base", box_of((-30, -12, 0), (30, 12, 5)) + [face for wall in walls for face in wall]),
             named.Part("Holder", box_of((14, -10, 5), (28, 10, 25)), on="Base", opens={"to": "up", "by": 30.0}),
             named.Part("Light", box_of((-9, -9, 5), (9, 9, 12)), on="Base", opens=light_way, bought="A light")]
    return [*parts, named.Part("Lid", box_of((-12, -12, 15), (12, 12, 17)), on="Base")] if lid else parts


def test_a_bought_part_goes_in_after_the_printed_ones_unless_something_closes_over_it() -> None:
    from open_maker.parts.measure import measure
    from open_maker.steps.order import worked_out

    free = cup_with({"to": "up", "by": 30.0}, lid=False)
    assert [step["parts"] for step in worked_out(free, measure(free))] == [["Base"], ["Holder"], ["Light"]]
    assert worked_out(free, measure(free))[-1]["from"] == {"up": 0.0}
    closed = cup_with({"to": "up", "by": 30.0}, lid=True)
    order = [step["parts"] for step in worked_out(closed, measure(closed))]
    assert order[0] == ["Base"] and order.index(["Light"]) < order.index(["Lid"])


def test_what_is_bought_is_measured_beside_what_was_known_of_the_printed_parts() -> None:
    from open_maker.parts.measure import measure

    parts = cup_with({"to": "up", "by": 30.0}, lid=True)
    printed = [part for part in parts if not part.bought]
    every = [*printed, *(part for part in parts if part.bought)]
    whole, more = measure(every), measure(every, measure(printed))
    assert set(more.fits) == set(whole.fits) and more.steps == whole.steps and more.opens[:3] == whole.opens[:3] and more.opens[3] is None
