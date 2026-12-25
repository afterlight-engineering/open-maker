"""Choices instead of sliders, and choices that only pick which parts are shown."""

from __future__ import annotations

import contextlib
import io
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any
from xml.etree import ElementTree

import pytest
from conftest import Ask, draws
from test_designs import box_of
from test_parts import runner  # noqa: F401 - a fixture

from open_maker.engine import Rough
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.program import params_for, pickers, validate_source
from open_maker.moving import slopes
from open_maker.parts import named
from open_maker.scene.sizes import movers
from open_maker.server import Maker

SPACES = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}

# A base with a cup or a peg beside it. build(p) never gets "side", and says so if it does.
STAND = '''\
from build123d import *

PARAMS = {
    "wide": {"value": 40, "min": 20, "max": 60, "step": 1, "label": "Width"},
    "side": {"label": "Beside it", "choices": ["Nothing", "A cup", "A peg"], "value": 1, "picks": True},
}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def build(p):
    assert "side" not in p
    beside = Pos(p["wide"] / 2 + 10, 0, 0)
    return {
        "Base": Box(p["wide"], 20, 5, align=LOW),
        "Cup": {"shape": beside * Cylinder(5, 10, align=LOW), "when": {"side": 1}},
        "Peg": {"shape": beside * Box(4, 4, 12, align=LOW), "when": {"side": [2]}},
    }
'''


def program(params: str) -> str:
    return f"from build123d import *\n\nPARAMS = {params}\n\n\ndef build(p):\n    return Box(1, 1, 1)\n"


def test_a_choice_is_a_slider_of_whole_numbers_with_a_word_for_each() -> None:
    schema = validate_source(STAND)
    assert schema["side"] == {"value": 1.0, "min": 0.0, "max": 2.0, "step": 1.0, "label": "Beside it", "choices": ["Nothing", "A cup", "A peg"], "picks": True}
    assert pickers(schema) == {"side"} and "choices" not in schema["wide"]
    plain = validate_source(program('{"size": {"label": "Size", "choices": ["Small", "Medium"], "value": 0}}'))
    assert plain["size"]["max"] == 1.0 and "picks" not in plain["size"] and pickers(plain) == set()


@pytest.mark.parametrize(
    ("params", "says"),
    [
        ('{"a": {"label": "A", "choices": ["One"], "value": 0}}', "2 to 12 words"),
        ('{"a": {"label": "A", "choices": [str(n) for n in range(13)], "value": 0}}', "literal"),
        ('{"a": {"label": "A", "choices": ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen"], "value": 0}}', "2 to 12 words"),
        ('{"a": {"label": "A", "choices": ["One", "' + "x" * 41 + '"], "value": 0}}', "each 1 to 40"),
        ('{"a": {"label": "A", "choices": ["One", " "], "value": 0}}', "each 1 to 40"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 2}}', "from 0 to 1"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0.5}}', "from 0 to 1"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": True}}', "from 0 to 1"),
        ('{"a": {"label": "", "choices": ["One", "Two"], "value": 0}}', "1 to 80"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0, "min": 0}}', "is a choice"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0, "picks": False}}', "is a choice"),
        ('{"a": {"label": "A", "choices": ["One", "Two", "Three"], "value": 0, "groups": {"Some": [1, 2], "More": [2]}}}', "each choice under one heading at most"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0, "groups": {"Some": [2]}}}', "the numbers of their choices"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0, "groups": {"Some": []}}}', "the numbers of their choices"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0, "groups": {"": [1]}}}', "the numbers of their choices"),
        ('{"a": {"label": "A", "choices": ["One", "Two"], "value": 0, "groups": [[1]]}}', "the numbers of their choices"),
    ],
)
def test_a_choice_that_makes_no_sense_is_refused_in_plain_words(params: str, says: str) -> None:
    with pytest.raises(MakerError, match=says):
        validate_source(program(params))


def test_a_choice_may_put_its_choices_under_headings() -> None:
    schema = validate_source(program('{"left": {"label": "Left", "choices": ["None", "Pens", "Cards", "Phone"], "value": 0, "picks": True, "groups": {" Holders ": [1, 2], "Stands": [3]}}}'))
    assert schema["left"]["groups"] == {"Holders": [1, 2], "Stands": [3]}
    assert "groups" not in validate_source(STAND)["side"]


def test_a_choice_takes_only_the_number_of_one_of_its_choices() -> None:
    schema = validate_source(STAND)
    assert params_for(schema, {"wide": 40, "side": 2}) == {"wide": 40.0, "side": 2.0}
    for wrong in (1.5, 3, -1, "A cup"):
        with pytest.raises(MakerError) as refused:
            params_for(schema, {"wide": 40, "side": wrong})
        assert refused.value.fields == {"side": "Choose one of its choices."}


def parts_said(*whens: Any) -> list[dict[str, Any]]:
    return named.read([{"name": f"Part {at}", "triangles": 1, **({"when": when} if when is not None else {})} for at, when in enumerate(whens)], len(whens), named.ALL)


def test_when_names_the_choices_that_show_a_part_and_all_of_them_have_to_hold() -> None:
    schema = validate_source(STAND) | validate_source(program('{"size": {"label": "Size", "choices": ["Small", "Medium"], "value": 0}}'))
    about = parts_said(None, {"side": 1}, {"side": [1, 2], "size": 1})
    assert about[2]["when"] == {"side": [1, 2], "size": [1]}
    assert named.chosen(about, schema, {"wide": 40, "side": 1, "size": 0}) == [True, True, False]
    assert named.chosen(about, schema, {"wide": 40, "side": 2, "size": 1}) == [True, False, True]


@pytest.mark.parametrize(
    ("when", "says"),
    [
        ({"wide": 40}, "not one of the choices"),
        ({"nothing": 1}, "not one of the choices"),
        ({"side": 3}, "a choice it doesn't have"),
    ],
)
def test_a_when_that_names_no_choice_is_refused(when: dict[str, Any], says: str) -> None:
    with pytest.raises(MakerError, match=says):
        named.chosen(parts_said(None, when), validate_source(STAND), {"wide": 40, "side": 1})


@pytest.mark.parametrize("when", [{}, {"side": "1"}, {"side": []}, {"side": 1.0}, [1], "side"])
def test_a_when_that_is_not_names_and_numbers_is_refused(when: Any) -> None:
    with pytest.raises(MakerError, match="when names the choices"):
        parts_said(None, when)


def test_choices_have_to_show_a_part_and_not_more_than_a_design_has() -> None:
    schema = validate_source(STAND)
    with pytest.raises(MakerError, match="no part is shown"):
        named.chosen(parts_said({"side": 1}, {"side": 2}), schema, {"wide": 40, "side": 0})
    many = parts_said(*([None] * 12 + [{"side": 1}] * 3))
    assert sum(named.chosen(many, schema, {"wide": 40, "side": 0})) == 12
    with pytest.raises(MakerError, match="15 parts are shown. A design shows 12 at most"):
        named.chosen(many, schema, {"wide": 40, "side": 1})
    with pytest.raises(MakerError, match="1 to 12 parts"):  # without choices it says what it always said
        named.chosen(parts_said(*([None] * 13)), schema, {"wide": 40, "side": 1})


def test_the_step_file_has_only_the_parts_that_the_choices_show(runner: ModuleType) -> None:  # noqa: F811 - the fixture
    given = {"Base": 1, "Cup": {"shape": 2, "when": {"side": 1}}, "Peg": {"shape": 3, "when": {"side": [2]}}, "Lid": {"shape": 4}}
    assert list(runner._shown(given, {"side": 2})) == ["Base", "Peg", "Lid"]
    assert list(runner._shown(given, {})) == ["Base", "Lid"]
    assert runner._shown(7, {"side": 1}) == 7


def test_a_choice_is_not_stretched_while_it_is_drawn() -> None:
    class Engine:
        def rough(self, _program: str, sizes: dict[str, float]) -> Rough:
            asked.append(dict(sizes))
            return Rough([((0.0, 0.0, 0.0), (sizes["wide"], 0.0, 0.0), (0.0, 20.0, 5.0))])

    asked: list[dict[str, float]] = []
    schema = validate_source(STAND)
    said = slopes(Engine(), STAND, schema, {"wide": 40.0, "side": 1.0})  # type: ignore[arg-type]
    assert list(said) == ["wide"] and all(sizes["side"] == 1.0 for sizes in asked)
    assert movers({**schema, "side": {**schema["side"], "label": "Turn of the wheel"}}) == []


@draws
def test_another_pick_shows_other_parts_at_once_and_draws_nothing(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    drawn = maker.engine.draw(STAND)
    assert [part.name for part in drawn.parts] == ["Base", "Cup"] and drawn.sizes == {"wide": 40.0, "side": 1.0}
    design = maker.designs.new("Stand")
    maker.designs.add(design, drawn, "First")
    boxes, one = [], maker.engine._boxes.one

    def counted() -> Any:
        boxes.append(1)
        return one()

    monkeypatch.setattr(maker.engine._boxes, "one", counted)

    status, said = ask("/api/resize", {"design": design.id, "number": 1, "sizes": {"side": 2}})
    assert status == 200 and [part["name"] for part in said["data"]["version"]["mesh"]["parts"]] == ["Base", "Peg"]
    assert said["data"]["version"]["why"] == "Beside it A cup to A peg"
    status, said = ask("/api/resize", {"design": design.id, "number": 2, "sizes": {"side": 0}})
    assert status == 200 and said["data"]["version"]["mesh"]["parts"] == []  # one part alone: a design like any other
    assert boxes == []

    packed = ask(f"/api/designs/{design.id}/2.3mf")[1]
    model = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(packed)).read("3D/3dmodel.model"))
    assert [one.get("name") for one in model.findall(".//m:object", SPACES)] == ["Base", "Peg"]
    step = ask(f"/api/designs/{design.id}/2.step")[1].decode("ascii")
    assert "Stand-v2 Peg" in step and "Cup" not in step

    status, said = ask("/api/resize", {"design": design.id, "number": 2, "sizes": {"wide": 50}})
    assert status == 200 and said["data"]["version"]["size_mm"][0] == 50 + 10 + 2  # the peg moves along with the width
    status, said = ask("/api/resize", {"design": design.id, "number": 2, "sizes": {"side": 1.5}})
    assert status == 422 and said["error"]["fields"] == {"side": "Choose one of its choices."}


def test_the_engine_keeps_the_whole_drawing_and_shows_the_picked_parts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class Box:
        stl = tmp_path / "part.stl"

        def draw(self, _code: str, params: dict[str, float], *_: Any) -> dict[str, Any]:
            given.append(params)
            return {"ok": True, "left_sharp": 0, "parts": said}

    shapes = [box_of((0, 0, 0), (40, 20, 5)), box_of((30, 0, 0), (35, 5, 10)), box_of((30, 0, 0), (34, 4, 12))]
    Box.stl.write_bytes(binary_stl([triangle for shape in shapes for triangle in shape]))
    said = [{"name": "Base", "triangles": 12}, {"name": "Cup", "triangles": 12, "when": {"side": 1}, "on": "Base"}, {"name": "Peg", "triangles": 12, "when": {"side": 2}, "on": "Cup"}]
    given: list[dict[str, float]] = []
    engine = Native()
    monkeypatch.setattr(engine._boxes, "one", lambda: contextlib.nullcontext(Box()))
    assert [part.name for part in engine.draw(STAND).parts] == ["Base", "Cup"]
    peg = engine.draw(STAND, {"side": 2}).parts
    assert [(part.name, part.on) for part in peg] == [("Base", None), ("Peg", None)]  # what carried it isn't there
    assert engine.draw(STAND, {"side": 0}).parts == () and given == [{"wide": 40.0}]
    engine.draw(STAND, {"wide": 30})
    assert given == [{"wide": 40.0}, {"wide": 30.0}]


def kept_by_hand(engine: Native, monkeypatch: pytest.MonkeyPatch, folder: Path) -> list[dict[str, float]]:
    """The engine draws the stand without a box: what each drawing was asked, in a list that grows."""

    class Box:
        stl = folder / "part.stl"

        def draw(self, _code: str, params: dict[str, float], *_: Any) -> dict[str, Any]:
            given.append(params)
            return {"ok": True, "left_sharp": 0, "parts": said}

    shapes = [box_of((0, 0, 0), (40, 20, 5)), box_of((30, 0, 0), (35, 5, 10)), box_of((30, 0, 0), (34, 4, 12))]
    Box.stl.write_bytes(binary_stl([triangle for shape in shapes for triangle in shape]))
    said = [{"name": "Base", "triangles": 12}, {"name": "Cup", "triangles": 12, "when": {"side": 1}}, {"name": "Peg", "triangles": 12, "when": {"side": 2}}]
    given: list[dict[str, float]] = []
    monkeypatch.setattr(engine._boxes, "one", lambda: contextlib.nullcontext(Box()))
    return given


def test_each_choice_has_a_small_picture_of_what_it_brings_from_the_kept_drawing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    engine = Native()
    given = kept_by_hand(engine, monkeypatch, tmp_path)
    engine.draw(STAND)
    cup, peg = engine.picture_of_choice(STAND, {}, "side", 1), engine.picture_of_choice(STAND, {"side": 2}, "side", 2)
    assert cup is not None and peg is not None and cup.startswith(b"\x89PNG") and cup != peg
    assert engine.picture_of_choice(STAND, {}, "side", 0) is None  # Nothing brings nothing
    assert engine.picture_of_choice(STAND, {}, "side", 1) is cup and given == [{"wide": 40.0}]  # kept, and drawn once
    assert engine.picture_of_choice(STAND, {"wide": 30}, "side", 1) is not None and given == [{"wide": 40.0}, {"wide": 30.0}]  # another width draws again
    for choice, at in (("side", 3), ("wide", 0), ("nothing", 0)):
        with pytest.raises(MakerError) as caught:
            engine.picture_of_choice(STAND, {}, choice, at)
        assert caught.value.status == 404


def test_the_page_asks_for_a_picture_with_the_sizes_it_holds(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    given = kept_by_hand(maker.engine, monkeypatch, tmp_path)
    design = maker.designs.new("Stand")
    version = maker.designs.add(design, maker.engine.draw(STAND), "First")
    status, cup = ask(f"/api/designs/{design.id}/1/choices/side/1.png")
    assert status == 200 and cup == maker.engine.picture_of_choice(STAND, {}, "side", 1) and given == [{"wide": 40.0}]
    assert ask(f"/api/designs/{design.id}/1/choices/side/0.png") == (204, b"")
    status, wider = ask(f"/api/designs/{design.id}/1/choices/side/1.png?wide=30")  # moved on the page, not saved yet
    assert status == 200 and wider.startswith(b"\x89PNG") and given[-1] == {"wide": 30.0}
    assert ask(f"/api/designs/{design.id}/1/choices/side/7.png")[0] == 404
    for asked, says in (("wide=thin", "needs a number"), ("side=1", "no size called side"), ("tall=3", "no size called tall")):
        status, said = ask(f"/api/designs/{design.id}/1/choices/side/1.png?{asked}")
        assert status == 422 and says in said["error"]["message"]
    status, said = ask(f"/api/designs/{design.id}/1/choices/side/1.png?wide=99")
    assert status == 422  # as far as the slider goes, and no further
    (version.folder / "part.py").write_text(STAND + "\n# changed outside of Open Maker\n", encoding="utf-8")
    assert ask(f"/api/designs/{design.id}/1/choices/side/1.png")[0] == 403
