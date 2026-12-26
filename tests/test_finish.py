"""Words only on the parts that are shown: a program's ``finish(name, shape, p)``."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from conftest import draws
from test_designs import box_of
from test_parts import runner  # noqa: F401 - a fixture

from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.program import finishes, validate_source

# A base with a stand or a holder beside it, and a name that only the stand gets.
STAND = '''\
from build123d import *

PARAMS = {
    "wide": {"value": 40, "min": 20, "max": 60, "step": 1, "label": "Width"},
    "side": {"label": "Beside it", "choices": ["Nothing", "A stand", "A holder"], "value": 1, "picks": True},
    "name": {"label": "Name on the stand", "text": "", "max": 20},
}


def build(p):
    assert "name" not in p and "side" not in p
    return {
        "Base": Box(p["wide"], 20, 5),
        "Stand": {"shape": Pos(p["wide"], 0, 0) * Box(10, 20, 30), "when": {"side": 1}, "on": "Base"},
        "Holder": {"shape": Pos(p["wide"], 0, 0) * Box(10, 20, 10), "when": {"side": 2}, "on": "Base"},
        "Light": {"shape": Pos(0, 0, 10) * Box(5, 5, 5), "bought": "A light"},
    }


def finish(name, shape, p):
    if name != "Stand":
        return shape
    return shape - Pos(shape.center().X, -10, 0) * Rot(90, 0, 0) * extrude(Text(p["name"], 3), -0.8)
'''


def program(finishing: str, params: str = '{"name": {"label": "Name", "text": "", "max": 20}}') -> str:
    return f"from build123d import *\n\nPARAMS = {params}\n\n\ndef build(p):\n    return {{'A': Box(1, 1, 1)}}\n\n\n{finishing}"


def test_a_program_may_finish_its_parts_with_words() -> None:
    assert finishes(STAND) and validate_source(STAND)["name"]["text"]
    assert not finishes(program("def other(name, shape, p):\n    return shape\n"))


@pytest.mark.parametrize(
    ("finishing", "params", "says"),
    [
        ("def finish(name, shape):\n    return shape\n", None, "finish(name, shape, p)"),
        ("def finish(name, shape, p=None):\n    return shape\n", None, "finish(name, shape, p)"),
        ("def finish(name, shape, *p):\n    return shape\n", None, "finish(name, shape, p)"),
        ("def finish(shape, name, p):\n    return shape\n", None, "finish(name, shape, p)"),
        ("def finish(name, shape, p):\n    return shape\n\n\ndef finish(name, shape, p):\n    return shape\n", None, "not more"),
        ("def finish(name, shape, p):\n    return shape\n", '{"wide": {"value": 4, "min": 1, "max": 9, "step": 1, "label": "W"}}', "needs a text"),
        ("def finish(name, shape, p):\n    return shape\n", '{"photo": {"label": "Photo", "lithophane": "A"}}', "needs a text"),  # a photo is not words
        ("def finish(name, shape, p):\n    import random\n    return shape\n", None, "Only build123d and math"),
    ],
)
def test_a_finish_that_makes_no_sense_is_refused_in_plain_words(finishing: str, params: str | None, says: str) -> None:
    with pytest.raises(MakerError) as refused:
        validate_source(program(finishing, *([params] if params else [])))
    assert says in str(refused.value)


@pytest.fixture
def stand(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Native, list[dict[str, Any]], list[list[str]]]:
    """The engine with a box that only counts: what build(p) got each time, and which parts finish got."""

    base, stand, holder, light = box_of((0, 0, 0), (40, 20, 5)), box_of((40, 0, 0), (50, 20, 30)), box_of((40, 0, 0), (50, 20, 10)), box_of((0, 0, 10), (5, 5, 15))
    with_words = box_of((40, 0, 0), (50, 20, 29))  # a stand that is another shape once it has the words
    said = [
        {"name": "Base", "triangles": 12},
        {"name": "Stand", "triangles": 12, "when": {"side": 1}, "on": "Base"},
        {"name": "Holder", "triangles": 12, "when": {"side": 2}, "on": "Base"},
        {"name": "Light", "triangles": 12, "bought": "A light"},
    ]
    built: list[dict[str, Any]] = []
    finished: list[list[str]] = []

    class Box:
        stl = tmp_path / "part.stl"

        def draw(self, _code: str, params: dict[str, Any], *_: Any, **more: Any) -> dict[str, Any]:
            assert more == {"shapes": True}
            built.append(params)
            self.stl.write_bytes(binary_stl(base + stand + holder + light))
            return {"ok": True, "left_sharp": 0, "parts": said}

        def shapes(self, parts: int) -> list[bytes]:
            return [f"shape {at}".encode() for at in range(parts)]

        def finish(self, _code: str, params: dict[str, Any], shapes: list[tuple[str, bytes]], among: int, _stopped: Any) -> dict[str, Any]:
            assert among == 4 and params["name"] and "side" not in params
            assert all(shape == f"shape {[one['name'] for one in said].index(name)}".encode() for name, shape in shapes)
            finished.append([name for name, _shape in shapes])
            self.stl.write_bytes(binary_stl(with_words if "Stand" in finished[-1] else []))
            return {"ok": True, "finished": [{"name": name, "triangles": 12} if name == "Stand" else {"name": name, "same": True} for name, _shape in shapes]}

    engine = Native()
    monkeypatch.setattr(engine._boxes, "one", lambda: contextlib.nullcontext(Box()))
    return engine, built, finished


def test_new_words_go_only_on_the_parts_that_are_shown(stand: tuple[Native, list[dict[str, Any]], list[list[str]]]) -> None:
    engine, built, finished = stand
    plain = engine.draw(STAND)
    named = engine.draw(STAND, {"name": "Ada"})
    assert built == [{"wide": 40.0}] and finished == [["Base", "Stand"]]  # not the holder, nor the bought light, and nothing built anew
    assert [part.name for part in named.parts] == ["Base", "Stand"] and named.parts[1].triangles != plain.parts[1].triangles
    assert named.parts[0].triangles == plain.parts[0].triangles and named.bought[0].triangles == plain.bought[0].triangles
    engine.draw(STAND, {"name": "Grace"})
    assert finished == [["Base", "Stand"], ["Base", "Stand"]] and len(built) == 1


def test_another_pick_with_words_finishes_its_part_once(stand: tuple[Native, list[dict[str, Any]], list[list[str]]]) -> None:
    engine, built, finished = stand
    engine.draw(STAND, {"name": "Ada"})
    holder = engine.draw(STAND, {"name": "Ada", "side": 2})
    assert finished == [["Base", "Stand"], ["Holder"]] and [part.name for part in holder.parts] == ["Base", "Holder"]
    again = engine.draw(STAND, {"name": "Ada", "side": 1})
    engine.draw(STAND, {"name": "Ada", "side": 2})
    assert finished == [["Base", "Stand"], ["Holder"]] and len(built) == 1  # both were finished before
    assert again.parts[1].triangles == engine.draw(STAND, {"name": "Ada"}).parts[1].triangles != engine.draw(STAND).parts[1].triangles
    engine.draw(STAND, {"name": "Ada", "wide": 30})
    assert built == [{"wide": 40.0}, {"wide": 30.0}] and finished[-1] == ["Base", "Stand"]  # another size is another drawing


def test_without_words_a_pick_needs_no_box(stand: tuple[Native, list[dict[str, Any]], list[list[str]]]) -> None:
    engine, built, finished = stand
    for side in (1, 2, 0, 1):
        engine.draw(STAND, {"side": side, "name": ""})
    assert built == [{"wide": 40.0}] and finished == []


def test_the_box_keeps_each_shape_and_finishes_it_later(runner: ModuleType, tmp_path: Path) -> None:  # noqa: F811 - the fixture
    def run(**request: Any) -> dict[str, Any]:
        (tmp_path / "request.json").write_text(json.dumps({"code": STAND, "stl": str(tmp_path / "part.stl"), **request}))
        runner.main(["run", str(tmp_path / "request.json"), str(tmp_path / "result.json")])
        return json.loads((tmp_path / "result.json").read_text())

    said = run(params={"wide": 40}, shapes=True)
    assert said["ok"], said
    kept = [tmp_path / f"part.stl.{at}.brep" for at in range(4)]
    assert all(one.stat().st_size > 0 for one in kept)
    said = run(params={"wide": 40, "name": "Ada"}, finish=[["Base", str(kept[0])], ["Stand", str(kept[1])]], among=4)
    assert said["ok"], said
    assert said["finished"][0] == {"name": "Base", "same": True} and said["finished"][1]["triangles"] > 12
    assert (tmp_path / "part.stl").stat().st_size == 84 + 50 * said["finished"][1]["triangles"]

    said = run(code=STAND.replace("    return shape - Pos", "    return None and Pos"), params={"wide": 40, "name": "Ada"}, finish=[["Stand", str(kept[1])]], among=4)
    assert not said["ok"] and 'For "Stand", finish(name, shape, p) must return a solid build123d Part, got NoneType' in said["exception"]


@draws
def test_the_words_are_cut_and_the_step_file_has_them(engine: Native) -> None:
    plain, named = engine.draw(STAND, {"wide": 41}), engine.draw(STAND, {"wide": 41, "name": "Ada"})
    assert [part.name for part in named.parts] == ["Base", "Stand"] and named.notes == ()  # each part proven closed
    assert len(named.parts[1].triangles) > len(plain.parts[1].triangles) and named.parts[0].triangles == plain.parts[0].triangles
    assert len(engine.step(STAND, {"wide": 41, "name": "Ada"}, "Stand")) > len(engine.step(STAND, {"wide": 41}, "Stand"))
