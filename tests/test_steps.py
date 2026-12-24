"""How a design is put together: what an AI may say about it, and the order that is worked out when none has said anything."""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest
from conftest import Ask
from test_designs import box_of
from test_parts import box_and_lid, crane, kept_in, runner  # noqa: F401 - the last one is a fixture

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.program import params_for, validate_source
from open_maker.parts import apart, rays
from open_maker.parts.measure import Measured, measure
from open_maker.parts.named import WAYS, Part
from open_maker.parts.proven import together
from open_maker.server import Maker
from open_maker.steps import order
from open_maker.steps.said import read
from open_maker.turn import Turn

SCREWS = {"what": "Screw", "size": "M3 × 12", "number": 4}
BOX = {"do": "put", "parts": ["Box"], "says": "Stand the box on the table."}
LID = {"do": "put", "parts": ["Lid"], "from": {"up": 40}, "says": "Lay the lid on it."}
SHUT = {"do": "fasten", "parts": ["Lid"], "says": "Screw it down.", "careful": "Not too tight.", "needs": [SCREWS, {"what": "Hex key", "tool": True}]}


def turn_on(maker: Maker, parts: tuple[Part, ...]) -> Turn:
    return Turn(maker.engine, maker.designs, kept_in(maker, parts), maker.plugins, "How do I put it together?")


@pytest.fixture(scope="module")
def engine(runner: ModuleType, tmp_path_factory: pytest.TempPathFactory) -> tuple[tuple[Part, ...], Measured]:  # noqa: F811
    """Twelve parts, drawn without the locked box: this program is ours."""

    folder, program = tmp_path_factory.mktemp("engine"), Path(__file__).with_name("together").joinpath("engine.py").read_text(encoding="utf-8")
    (folder / "asked").write_text(json.dumps({"code": program, "params": params_for(validate_source(program), None), "stl": str(folder / "part.stl")}), encoding="utf-8")
    runner.main(["", str(folder / "asked"), str(folder / "said")])
    parts = together(folder / "part.stl", json.loads((folder / "said").read_text(encoding="utf-8"))["parts"])[1]
    return parts, measure(parts)


# What an AI says


def test_what_an_ai_says_is_read_with_care() -> None:
    first, second, third = read([{**BOX, "from": {"up": 9}}, {"do": "put", "part": " lid\n", "from": {"top": 40}, "says": "Lay  it on."}, SHUT], ["Box", "Lid"])
    assert first == {"do": "put", "parts": ["Box"], "from": None, "says": "Stand the box on the table.", "careful": "", "needs": []}  # the first one only stands there
    assert (second["parts"], second["from"], second["says"]) == (["Lid"], {"up": 40.0}, "Lay it on.")
    assert third["needs"] == [{**SCREWS, "tool": False}, {"what": "Hex key", "size": "", "number": 1, "tool": True}] and third["careful"] == "Not too tight."


@pytest.mark.parametrize(
    ("steps", "says"),
    [
        ([], "1 to 40 steps"),
        ("Put the lid on", "1 to 40 steps"),
        ([BOX] * 41, "1 to 40 steps"),
        ([BOX, {**LID, "do": "exec"}], "Step 2: do has to be one of put, slide"),
        ([BOX, {**LID, "do": ["put"]}], "Step 2: do has to be one of put, slide"),
        ([BOX, {**LID, "parts": ["Lit"]}], "there is no part “Lit”. The parts are Box, Lid"),
        ([BOX, {**LID, "parts": [None]}], "there is no part “”"),
        ([BOX, {**LID, "parts": ["Lid", "lid"]}], "each once"),
        ([BOX, {**LID, "parts": []}], "which part it is about"),
        ([BOX, LID, LID], "Step 3: “Lid” is there already"),
        ([BOX, SHUT, LID], "Step 2 fastens “Lid”, which is not there yet"),
        ([BOX], "No step says where these come in: Lid"),
        ([BOX, {**LID, "from": {"away": 4}}], "from has to be where it comes from"),
        ([BOX, {**LID, "from": {"up": 5000}}], "from has to be where it comes from"),
        ([BOX, {**LID, "says": " "}], "Step 2: says is missing"),
        ([BOX, {**LID, "says": "x" * 161}], "160 letters at most"),
        ([BOX, {**LID, "needs": [{"what": ""}]}], "what it is"),
        ([BOX, {**LID, "needs": [{**SCREWS, "number": 0}]}], "from 1 to 500"),
        ([BOX, {**LID, "needs": [{**SCREWS, "number": True}]}], "from 1 to 500"),
        ([BOX, {**LID, "needs": [SCREWS] * 9}], "8 things at most"),
    ],
)
def test_what_is_wrong_with_a_step_is_said(steps: Any, says: str) -> None:
    with pytest.raises(MakerError, match=says.replace("(", r"\(")):
        read(steps, ["Box", "Lid"])


def test_the_steps_lie_beside_their_version_and_a_later_one_says_where_they_are_from(ask: Ask, maker: Maker) -> None:
    turn = turn_on(maker, box_and_lid())
    address = f"/api/designs/{turn.design.id}/1/steps"
    assert ask(address)[1]["data"]["version"] is None  # nobody has said anything yet
    assert "The person sees these 3 steps" in turn.use("steps", {"steps": [BOX, LID, SHUT]}).text
    said = ask(address)[1]["data"]
    assert said["version"] == 1 and [(one["parts"], one["from"]) for one in said["steps"]] == [([0], None), ([1], [0, 0, 40]), ([1], None)]
    assert (turn.design.folder / "1" / "steps.json").is_file()

    version = maker.designs.version(turn.design, 1)
    maker.designs.add(turn.design, Drawing(version.code, {}, {}, maker.designs.triangles(turn.design, version), version.stl, (), box_and_lid()), "Wider")
    assert ask(address.replace("/1/", "/2/"))[1]["data"] == {**said, "version": 1}
    twin = maker.designs.duplicate(turn.design)
    assert ask(f"/api/designs/{twin.id}/2/steps")[1]["data"]["version"] == 1
    turn.use("steps", {"steps": [BOX, LID]})
    assert ask(address.replace("/1/", "/2/"))[1]["data"]["version"] == 2 and len(ask(address)[1]["data"]["steps"]) == 3

    for damage in ("{", '{"steps": 7}', "[]", json.dumps({"steps": [LID]})):  # a damaged file is as good as none
        (turn.design.folder / "2" / "steps.json").write_text(damage, encoding="utf-8")
        assert ask(address.replace("/1/", "/2/"))[1]["data"]["version"] == 1


def test_an_ai_hears_what_a_hand_would_run_into_and_may_leave_the_way_to_us(maker: Maker) -> None:
    turn = turn_on(maker, box_and_lid())
    answer = turn.use("steps", {"steps": [BOX, {**LID, "from": {"down": 40}}]})
    assert not answer.failed and "“Lid” can't come from down" in answer.text and "From up there is less in its way" in answer.text
    assert "The person sees" in turn.use("steps", {"steps": [BOX, {key: value for key, value in LID.items() if key != "from"}]}).text
    assert json.loads((turn.design.folder / "1" / "steps.json").read_text(encoding="utf-8"))["steps"][1]["from"] == {"up": 0.0}


def test_steps_that_are_wrong_are_no_failed_attempt_at_drawing(ask: Ask, maker: Maker) -> None:
    turn = turn_on(maker, box_and_lid())
    assert all(turn.use("steps", {"steps": [BOX]}).failed for _ in range(5)) and turn.failures == 0 and turn.over is None
    block = turn_on(maker, (Part("Block", box_of((0, 0, 0), (9, 9, 9))),))
    assert "in one part" in block.use("steps", {"steps": [BOX]}).text
    assert ask(f"/api/designs/{block.design.id}/1/steps")[0] == 404


# An order without anybody's words


def in_order(parts: tuple[Part, ...], measured: Measured) -> list[tuple[list[str], str | None]]:
    return [(step["parts"], next(iter(step["from"] or ()), None)) for step in order.worked_out(parts, measured)]


def test_many_parts_go_in_as_a_hand_could_do_it(engine: tuple[tuple[Part, ...], Measured]) -> None:
    parts, measured = engine
    found = in_order(parts, measured)
    assert found[:3] == [(["Pan"], None), (["Block"], "up"), (["Crankshaft"], found[2][1])] and found[2][1] in ("left", "right")
    assert (["Piston 1", "Piston 2"], "up") in found and (["Plug 1", "Plug 2"], "up") in found  # equal ones go in together
    when = {name: at for at, (names, _) in enumerate(found) for name in names}
    assert sorted(when) == sorted(part.name for part in parts)
    assert when["Crankshaft"] < when["Piston 1"] < when["Head"] < when["Plug 1"] and when["Crankshaft"] < when["Front"] < when["Fan"]

    at, there = {part.name: one for one, part in enumerate(parts)}, [at for at, part in enumerate(parts) if part.name == "Pan"]
    boxes = [rays.box_of(one) for one in measured.corners]
    for step in order.placed(order.worked_out(parts, measured), parts, measured)[1:]:
        for one in step["parts"]:
            way = next(way for way, to in WAYS.items() if np.dot(to, step["from"]) > 0)
            assert apart.best_way(measured.how, measured.corners, one, there, way) == (way, 0)  # nothing is in its way
            assert any((min(one, other), max(one, other)) in measured.fits for other in there)  # and something holds it when it is there
            for other in there:  # it begins beside the design, and not in it
                low, high = boxes[one][0] + step["from"], boxes[one][1] + step["from"]
                assert (np.maximum(low, boxes[other][0]) - np.minimum(high, boxes[other][1])).max() > 4
        there += step["parts"]
    assert len(there) == len(at)


def test_what_sits_on_a_part_comes_after_it() -> None:
    parts = crane()
    assert [names for names, _ in in_order(parts, measure(parts))] == [["Foot"], ["Mast"], ["Boom"], ["Hook"]]


def test_steps_of_an_older_version_fit_to_what_the_design_is_now() -> None:
    box, lid = box_and_lid()
    sole = Part("Sole", box_of((-5, -5, -4), (45, 45, 0)))
    parts = (box, lid._replace(name="Cap"), sole)
    measured = measure(parts)
    steps = order.fitted(read([BOX, LID, SHUT], ["Box", "Lid"]), parts, measured)
    assert [(step["parts"], step["from"]) for step in steps] == [(["Box"], None), (["Sole"], {"down": 0.0}), (["Cap"], {"up": 0.0})]
    placed = order.placed(steps, parts, measured)
    assert placed[0]["from"] is None and placed[1]["from"][2] < -4 and placed[2]["from"][2] > 7
