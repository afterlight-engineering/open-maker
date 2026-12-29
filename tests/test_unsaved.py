"""What somebody changes by hand waits beside the design until they save it. Nothing of it is lost, and nobody gets the old sizes by mistake."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest
from conftest import TRAY, Ask, draws

from open_maker.designs import Design, Designs
from open_maker.engine.errors import MakerError
from open_maker.parts import turn as parts
from open_maker.server import Maker
from open_maker.turn import Turn

ARM = '''\
from build123d import *

PARAMS = {"long": {"value": 60, "min": 40, "max": 90, "step": 1, "label": "Arm length"}}


def build(p):
    foot = Box(30, 30, 10)
    arm = Pos(0, 30, p["long"] / 2) * Box(10, 10, p["long"])
    return {"Foot": foot, "Arm": {"shape": arm, "on": "Foot", "bends": {"round": [(0, 30, 0), (0, 31, 0)], "from": -30, "to": 80, "at": 10, "label": "Lower arm"}}}
'''


@pytest.fixture
def tray(maker: Maker) -> Design:
    design = maker.designs.new("Tray")
    maker.designs.add(design, maker.engine.draw(TRAY), "First")
    return design


@pytest.fixture
def arm(maker: Maker) -> Design:
    design = maker.designs.new("Arm")
    maker.designs.add(design, maker.engine.draw(ARM), "First")
    return design


def on_the_disk(maker: Maker, design: Design) -> dict[str, Any]:
    """As the next Open Maker finds it."""

    return Designs(maker.designs.folder, maker.settings.mark_key()).open(design.id).describe()


def stands(ask: Ask, design: Design) -> dict[str, float]:
    parts = ask(f"/api/designs/{design.id}")[1]["data"]["version"]["mesh"]["parts"]
    return {part["name"]: part["bends"]["at"] for part in parts if part["bends"]}


@draws
def test_a_change_waits_with_its_version_and_makes_none(ask: Ask, maker: Maker, tray: Design) -> None:
    assert ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {"width": 55}})[0] == 200
    said = on_the_disk(maker, tray)
    assert said["unsaved"] == {"1": {"sizes": {"width": 55.0}, "bent": {}}} and len(said["versions"]) == 1
    assert ask(f"/api/designs/{tray.id}")[1]["data"]["design"]["unsaved"] == said["unsaved"]
    ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {}})
    assert "unsaved" not in on_the_disk(maker, tray)
    for wrong in ({"sizes": {"depth": 5}}, {"sizes": {"width": "5"}}, {"sizes": {}, "bent": {"Arm": 5}}, {}):
        assert ask("/api/unsaved", {"design": tray.id, "number": 1, **wrong})[0] == 422
    assert ask("/api/unsaved", {"design": tray.id, "number": 2, "sizes": {"width": 55}})[0] == 404


@draws
def test_saving_makes_one_version_of_all_that_was_changed(ask: Ask, maker: Maker, tray: Design) -> None:
    ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {"width": 55, "high": 12}})
    status, said = ask("/api/resize", {"design": tray.id, "number": 1, "sizes": {"width": 55, "high": 12}})
    assert status == 200 and said["data"]["version"]["size_mm"] == [55, 20, 12] and said["data"]["version"]["why"] == "Width 40 to 55, Height 10 to 12"
    said = on_the_disk(maker, tray)
    assert len(said["versions"]) == said["shown"] == 2 and "unsaved" not in said


@draws
def test_what_is_changed_on_one_version_stays_with_it_while_another_is_looked_at(ask: Ask, maker: Maker, tray: Design) -> None:
    ask("/api/resize", {"design": tray.id, "number": 1, "sizes": {"width": 50}})
    ask("/api/unsaved", {"design": tray.id, "number": 2, "sizes": {"high": 20}})
    ask("/api/show", {"design": tray.id, "number": 1})
    ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {"width": 70}})
    ask("/api/resize", {"design": tray.id, "number": 1, "sizes": {"width": 70}})
    assert on_the_disk(maker, tray)["unsaved"] == {"2": {"sizes": {"high": 20.0}, "bent": {}}}


@draws
def test_whoever_takes_a_design_along_takes_what_was_on_the_screen(ask: Ask, maker: Maker, tray: Design) -> None:
    assert ask("/api/settle", {"design": tray.id})[1]["data"] == {"number": 1}  # nothing was changed, so nothing is made
    ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {"width": 55}})
    assert ask("/api/settle", {"design": tray.id})[1]["data"] == {"number": 2}
    ask("/api/unsaved", {"design": tray.id, "number": 2, "sizes": {"high": 25}})
    twin = maker.designs.open(ask("/api/designs/duplicate", {"design": tray.id})[1]["data"]["design"])
    assert maker.designs.version(twin, twin.shown).size_mm == [55, 20, 25] and twin.unsaved == {}


@draws
def test_a_piece_of_ours_that_somebody_changed_is_not_given_to_them_as_a_new_one(ask: Ask, maker: Maker, tray: Design) -> None:
    assert maker.designs.untouched(TRAY) is tray
    ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {"width": 55}})
    assert maker.designs.untouched(TRAY) is None


@draws
def test_what_was_looked_at_finely_is_saved_without_drawing_it_again(ask: Ask, maker: Maker, tray: Design, monkeypatch: pytest.MonkeyPatch) -> None:
    status, said = ask("/api/moving", {"design": tray.id, "number": 1, "sizes": {"width": 60}, "fine": True})
    assert status == 200 and said["data"]["size_mm"] == [60, 20, 10] and len(tray.versions) == 1
    monkeypatch.setattr(maker.engine, "draw", lambda *_: pytest.fail("It was drawn again"))
    assert ask("/api/resize", {"design": tray.id, "number": 1, "sizes": {"width": 60}})[1]["data"]["version"]["size_mm"] == [60, 20, 10]


def test_saving_waits_for_the_drawing_that_is_on_its_way_and_a_newer_size_ends_it(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    began, go, drawn = threading.Event(), threading.Event(), []

    def draw(_code: str, sizes: dict[str, float], stopped: Any, _edits: Any) -> str:
        began.set()
        while not go.wait(0.01):
            if stopped():
                raise MakerError(409, "stopped", "You stopped this.")
        drawn.append(sizes["width"])
        return f"{sizes['width']} wide"

    monkeypatch.setattr(maker.engine, "draw", draw)
    said: list[str] = []
    first = threading.Thread(target=lambda: maker.moving.drawn("a", {"width": 50}))
    first.start()
    assert began.wait(5)
    second = threading.Thread(target=lambda: said.append(maker.moving.drawn("a", {"width": 50})))
    second.start()
    go.set()
    first.join(5)
    second.join(5)
    assert drawn == [50] and said == ["50 wide"]
    go.clear()
    with pytest.raises(MakerError, match="stopped"):
        maker.moving.drawn("a", {"width": 51}, lambda: True)
    go.set()
    assert maker.moving.drawn("a", {"width": 50}) == "50 wide" and drawn == [50]  # what was given up takes nothing away


@draws
def test_a_joint_is_kept_as_it_was_left(ask: Ask, maker: Maker, arm: Design, monkeypatch: pytest.MonkeyPatch) -> None:
    assert stands(ask, arm) == {"Arm": 10}
    ask("/api/unsaved", {"design": arm.id, "number": 1, "sizes": {}, "bent": {"Arm": 45}})
    assert on_the_disk(maker, arm)["unsaved"] == {"1": {"sizes": {}, "bent": {"Arm": 45.0}}}
    draw = maker.engine.draw
    monkeypatch.setattr(maker.engine, "draw", lambda *_: pytest.fail("Bending changes no shape"))
    said = ask("/api/resize", {"design": arm.id, "number": 1, "sizes": {}, "bent": {"Arm": 45}})[1]["data"]
    assert said["version"]["why"] == "Lower arm 10° to 45°" and stands(ask, arm) == {"Arm": 45}
    first, second = (maker.designs.version(arm, number) for number in (1, 2))
    assert first.stl == second.stl and first.parts == second.parts and second.ours
    assert parts.stands(maker.designs, arm, first) != parts.stands(maker.designs, arm, second)  # the small picture shows it, too
    monkeypatch.setattr(maker.engine, "draw", draw)
    ask("/api/resize", {"design": arm.id, "number": 2, "sizes": {"long": 70}})
    assert stands(ask, arm) == {"Arm": 45}  # a size changes nothing about it
    assert ask("/api/resize", {"design": arm.id, "number": 3, "sizes": {}, "bent": {"Arm": 500}})[0] == 200 and stands(ask, arm) == {"Arm": 80}
    assert maker.designs.version(arm, 4).why == "Lower arm 45° to 80°"
    ask("/api/resize", {"design": arm.id, "number": 4, "sizes": {}, "bent": {"Arm": 10}})
    assert maker.designs.version(arm, 5).bent == {}  # as its program says it


@draws
def test_an_ai_changes_a_joint_only_when_its_program_says_something_new(ask: Ask, maker: Maker, arm: Design) -> None:
    ask("/api/resize", {"design": arm.id, "number": 1, "sizes": {}, "bent": {"Arm": 45}})
    turn = Turn(maker.engine, maker.designs, arm, maker.plugins, "Wider")
    turn.use("draw", {"program": ARM.replace("Box(30, 30, 10)", "Box(40, 30, 10)"), "change": "Wider"})
    assert arm.shown == 3 and stands(ask, arm) == {"Arm": 45}
    turn.use("draw", {"program": ARM.replace('"at": 10', '"at": 60'), "change": "Higher"})
    assert arm.shown == 4 and stands(ask, arm) == {"Arm": 60}


@draws
def test_a_damaged_note_of_changes_takes_nothing_of_the_design_away(maker: Maker, tray: Design) -> None:
    file = Path(tray.folder) / "design.json"
    for wrong in ("x", [], {"1": 3}, {"1": {"sizes": {"width": "x"}}}, {"9": {"sizes": {"width": 50}}}):
        file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "unsaved": wrong}), encoding="utf-8")
        said = on_the_disk(maker, tray)
        assert "unsaved" not in said and len(said["versions"]) == 1


@draws
def test_somebody_elses_program_is_not_run_for_it(ask: Ask, tray: Design) -> None:
    about = tray.folder / "1" / "version.json"
    about.write_text(about.read_text(encoding="utf-8").replace('"mark": "', '"mark": "0'), encoding="utf-8")
    assert ask("/api/unsaved", {"design": tray.id, "number": 1, "sizes": {"width": 61}})[0] == 403
    assert ask("/api/moving", {"design": tray.id, "number": 1, "sizes": {"width": 61}, "fine": True})[0] == 403
