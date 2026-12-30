"""A design plays by itself: the ways of its solids, worked out from a few drawings."""

from __future__ import annotations

import json
import math
import time
from typing import Any

import numpy as np
import pytest
from conftest import draws

from open_maker.engine import Drawing, Rough
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.parts.named import divided
from open_maker.roots import FIRST
from open_maker.scene import says, sizes, ways
from open_maker.scene.plays import SPOTS
from open_maker.server import Maker
from open_maker.turn import Turn

UP = np.array([0.0, 0.0, 1.0])
SIDES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def block(low: tuple[float, float, float], high: tuple[float, float, float]) -> np.ndarray:
    corners = np.array([[(low, high)[x][0], (low, high)[y][1], (low, high)[z][2]] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=float)
    return np.array([[corners[a], corners[b], corners[c]] for one in SIDES for a, b, c in ((one[0], one[1], one[2]), (one[0], one[2], one[3]))])


def wheel(teeth: int, radius: float, hole_at: float | None = None) -> np.ndarray:
    """A flat star. With ``hole_at`` one of its teeth is longer, so one sees how it is turned."""

    round_ = [((radius if at % 2 else radius * 0.8) + (3 if hole_at is not None and at == 1 else 0), math.pi * at / teeth) for at in range(2 * teeth)]
    ring = np.array([[r * math.cos(a), r * math.sin(a)] for r, a in round_])
    faces = []
    for at, one in enumerate(ring):
        two = ring[(at + 1) % len(ring)]
        a, b, c, d = ([*one, 0.0], [*two, 0.0], [*one, 4.0], [*two, 4.0])
        faces += [[[0, 0, 0], b, a], [[0, 0, 4.0], c, d], [a, b, d], [a, d, c]]
    return np.array(faces, dtype=float)


def moved(shape: np.ndarray, turn: float, x: float = 0, y: float = 0, z: float = 0) -> np.ndarray:
    return shape @ ways.about(UP, turn).T + np.array([x, y, z])


def shuffled(shape: np.ndarray, seed: int) -> np.ndarray:
    """As a new drawing has it: the same surface, with its triangles in another order."""

    return np.roll(shape[np.random.default_rng(seed).permutation(len(shape))], seed % 3, axis=1)


ARM, ROD = 10.0, 35.0


def machine(share: float) -> dict[str, np.ndarray]:
    """A crank with its rod and piston, and two gears of which the small one runs twice as fast, the other way."""

    angle = 2 * math.pi * share
    pin = (ARM * math.cos(angle), ARM * math.sin(angle))
    piston = pin[0] + math.sqrt(ROD**2 - pin[1] ** 2)
    lean = math.atan2(-pin[1], piston - pin[0])
    return {
        "Crank": moved(block((-3, -3, 0), (13, 3, 4)), angle),
        "Rod": moved(block((-2, -2, 5), (ROD + 2, 2, 8)), lean, *pin),
        "Piston": moved(block((-4, -6, 5), (9, 6, 12)), 0, piston),
        "Gears": np.concatenate([moved(wheel(24, 20, 0), angle, 0, 60), moved(wheel(12, 10), -2 * angle, 31, 60)]),
        "Stand": block((-20, -40, -6), (60, -30, 0)),
    }


def drawn(share: float, seed: int = 0) -> list[ways.Solid]:
    parts = machine(share)
    return ways.solids(np.concatenate([shuffled(shape, seed) for shape in parts.values()]), [(name, len(shape)) for name, shape in parts.items()])


def off(said: list[dict[str, Any]], steps: int, share: float) -> float:
    worst = 0.0
    for one, begin, now in zip(said, drawn(0), drawn(share), strict=True):
        turn, way = ways.pose(one, steps, share)
        worst = max(worst, float((now.near.query(begin.corners @ turn.T + way - now.middle)[0]).max()))
    return worst


def test_every_solid_is_where_a_real_drawing_has_it_also_between_the_drawings() -> None:
    round_ = [0.0, ways.SOON, *(at / ways.STEPS for at in range(1, ways.STEPS))]
    said = ways.travels({at: drawn(at, seed) for seed, at in enumerate(round_)})
    turns = {(one["part"], one["way"] and abs(one["way"]["turns"])) for one in said}
    assert turns == {("Crank", 1), ("Rod", 0), ("Piston", 0), ("Gears", 1), ("Gears", 2), ("Stand", None)}
    assert not any(one["changes"] for one in said)
    assert max(off(said, ways.STEPS, share) for share in (0.04, 0.29, 0.5, 0.77, 0.98)) < 0.02
    json.dumps(said)


def test_a_gear_whose_teeth_come_to_lie_on_each_other_still_turns() -> None:
    """Twelve teeth and steps of 30 degrees: it looks the same in every drawing but the one that is taken soon."""

    places = [0.0, ways.SOON, *(at / 12 for at in range(1, 12))]
    plain = {at: [ways.Solid("Gear", 0, shuffled(moved(wheel(12, 10), 2 * math.pi * at), seed))] for seed, at in enumerate(places)}
    assert abs(ways.travels(plain)[0]["way"]["turns"]) == 1
    del plain[ways.SOON]
    assert ways.travels(plain)[0]["way"] is None


def test_with_only_five_drawings_the_gears_turn_as_often_and_the_right_way() -> None:
    exact, soon = (ways.travels({0.0: drawn(0), ways.SOON: drawn(ways.SOON, 1), **{at / steps: drawn(at / steps, at) for at in range(1, steps)}}) for steps in (ways.STEPS, 4))
    turns = [[one["way"] and [round(one["way"]["turns"] * axis) for axis in one["way"]["axis"]] for one in said] for said in (exact, soon)]
    assert turns[0] == turns[1]


def test_a_solid_that_changes_its_shape_is_said_and_not_made_up() -> None:
    said = ways.travels({at: [ways.Solid("Spring", 0, block((0, 0, 0), (10, 10, 20 + 9 * at))), ways.Solid("Foot", 0, block((0, 0, -5), (9, 12, 0)))] for at in (0.0, 0.25, 0.5, 0.75)})
    assert [(one["changes"], one["way"]) for one in said] == [(True, None), (False, None)]


def test_the_version_is_seen_and_may_stand_anywhere_in_the_round() -> None:
    round_ = {at / ways.STEPS: drawn(at / ways.STEPS) for at in range(ways.STEPS)}
    said = ways.travels(round_, fine=drawn(0.4), stands=0.4)
    assert [(one["part"], one["k"], one["first"]) for one in said] == [(one.part, one.k, one.first) for one in drawn(0.4)]


SIZE = {"value": 0, "min": 0, "max": 360, "step": 5, "label": "Crank"}


def test_which_size_moves_it_and_where_it_is_drawn() -> None:
    schema = {
        "wall": {**SIZE, "max": 4, "label": "Wall"}, "lid": {**SIZE, "max": 110, "label": "Lid open"},
        "crank": SIZE, "colour": {**SIZE, "label": "Phase"}, "thread_turns": {**SIZE, "max": 9, "label": "Turns"},
    }  # fmt: skip
    assert sizes.movers(schema) == ["crank", "colour", "lid", "thread_turns"]
    assert sizes.movers({"wall": schema["wall"]}) == []
    whole = sizes.places(SIZE)
    assert list(whole.values())[:6] == [0, 3.75, 90, 180, 270, 30] and len(whole) == ways.STEPS + 1
    lid = sizes.places(schema["lid"])
    assert [round(lid[at / 12]) for at in range(12)] == [0, 7, 28, 55, 82, 103, 110, 103, 82, 55, 28, 7]
    assert sizes.stands(SIZE, 90) == 0.25 and sizes.stands(schema["lid"], 55) == 0.25


class Draws:
    """In place of the engine."""

    def __init__(self, shapes: Any = None) -> None:
        self.asked: list[float] = []
        self.shapes = shapes or (lambda share: machine(share))

    def rough(self, _code: str, sizes: dict[str, float], stopped: Any, _edits: Any = ()) -> Rough | None:
        self.asked.append(sizes["crank"])
        parts = self.shapes(sizes["crank"] / 360)
        if "Piston" in parts:
            parts["Piston"] = parts["Piston"] + np.array([0, 0, sizes["tilt"]])  # the second size lifts one of them
        return None if stopped() else Rough(np.concatenate(list(parts.values())).tolist(), [{"name": name, "triangles": len(shape)} for name, shape in parts.items()])


def until_over(maker: Maker, given: dict[str, Any]) -> list[dict[str, Any]]:
    heard, end = [], time.monotonic() + 60  # the first drawing takes ten seconds on Windows, and more on a busy one
    while time.monotonic() < end:
        heard.append(maker.plays.ask(given))
        if heard[-1].get("over") or heard[-1].get("trouble"):
            return heard
        time.sleep(0.02)
    raise AssertionError("It never ended.")


CRANK = '''\
from build123d import *

PARAMS = {"crank": {"value": 90, "min": 0, "max": 360, "step": 1, "label": "Crank"}, "wall": {"value": 3, "min": 2, "max": 5, "step": 1, "label": "Wall"}}


def build(p):
    arm = Rot(0, 0, p["crank"]) * (Pos(8, 0, 0) * Box(24, 5, p["wall"]) + Pos(18, 0, 3) * Cylinder(2, 6))
    return {"Stand": {"shape": Pos(0, 0, -8) * Box(40, 40, 6)}, "Arm": {"shape": arm}}
'''


@draws
def test_a_real_design_plays_after_five_drawings_and_at_once_the_next_time(maker: Maker) -> None:
    design = maker.designs.new("Crank")
    version = maker.designs.add(design, maker.engine.draw(CRANK), "First")
    given = {"design": design.id, "number": version.number}
    heard = until_over(maker, given)
    assert [one["by"] for one in heard][0] == ["crank"] and heard[-1]["done"] == heard[-1]["of"] == ways.STEPS + 2
    steps = {one["ways"]["steps"] for one in heard if one["ways"]}
    assert ways.STEPS in steps and steps <= {ways.STEPS // 3, ways.STEPS}
    said = heard[-1]["ways"]
    assert said["round"] and said["stands"] == 0.25
    assert [(one["part"], bool(one["way"])) for one in said["solids"]] == [("Stand", False), ("Arm", True)]
    assert (version.folder / "moves-crank.json").is_file()
    maker.plays._now = None
    maker.plays._engine = None  # type: ignore[assignment] - nothing is drawn for it any more
    assert maker.plays.ask(given)["over"] is True


def test_a_second_size_takes_it_apart_and_somebody_elses_design_is_not_run(maker: Maker, machine_there: Any) -> None:
    design, version = machine_there
    draws_ = Draws()
    maker.plays._engine = draws_  # type: ignore[assignment]
    given = {"design": design.id, "number": version.number}
    heard = until_over(maker, given)
    assert heard[-1]["ways"]["steps"] == ways.STEPS and draws_.asked[:3] == [0, 3.75, 90]
    apart = until_over(maker, {**given, "second": "tilt"})[-1]["ways"]
    assert len(draws_.asked) == ways.STEPS + 2 + 1 + SPOTS + 1 and apart["second"] == "tilt"
    piston = next(one for one in apart["solids"] if one["part"] == "Piston")
    assert [round(spot[2]) for spot in piston["second"]][::8] == [0, 20, 40] and piston["second"][3][3:] == [1, 0, 0, 0]
    for wrong in ({"size": "nothing"}, {"second": "crank"}):
        with pytest.raises(MakerError, match="no size of that name"):
            maker.plays.ask({**given, **wrong})
    (version.folder / "moves-crank.json").unlink()
    (version.folder / "part.py").write_text("PARAMS = {'a': 1}")
    maker.plays._now = None
    with pytest.raises(MakerError):
        maker.plays.ask(given)


def test_what_is_found_out_goes_where_the_design_is_by_then(maker: Maker, machine_there: Any) -> None:
    design, version = machine_there
    was, given = design.folder, {"design": design.id, "number": version.number}

    class Slow(Draws):
        """Somebody does something with the design in the middle of the drawings."""

        def rough(self, code: str, sizes: dict[str, float], stopped: Any, _edits: Any = ()) -> Rough | None:
            if len(self.asked) == 6:
                does()
            return super().rough(code, sizes, stopped)

    maker.designs.new_folder(FIRST, "", "Machines")
    does = lambda: maker.designs.put(design, FIRST, "Machines")  # noqa: E731
    maker.plays._engine = Slow()  # type: ignore[assignment]
    assert until_over(maker, given)[-1]["trouble"] == ""
    assert not was.exists() and design.folder.parent.name == "Machines"
    assert (design.folder / "1" / "moves-crank.json").is_file()

    (design.folder / "1" / "moves-crank.json").unlink()
    was, does, maker.plays._engine, maker.plays._now = design.folder, lambda: maker.designs.delete(design), Slow(), None
    maker.plays.ask(given)
    began = maker.plays._now
    with pytest.raises(MakerError, match="is deleted"):
        until_over(maker, given)
    for _ in range(300):
        if began.over:
            break
        time.sleep(0.02)
    assert began.over and began.trouble == "" and not was.exists()


def test_two_windows_with_two_designs_dont_take_the_turn_from_each_other(maker: Maker, machine_there: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    design, version = machine_there
    draws_ = Draws()
    slow = draws_.rough
    monkeypatch.setattr(draws_, "rough", lambda *given: (time.sleep(0.05), slow(*given))[1])
    monkeypatch.setattr("open_maker.scene.plays.LEFT", 60.0)  # a busy computer may need more than the usual three seconds for the first one
    maker.plays._engine = draws_  # type: ignore[assignment]
    first, second = ({"design": one.id, "number": version.number} for one in (design, maker.designs.duplicate(design)))
    while maker.plays.ask(first)["done"] < ways.STEPS // 2:
        assert maker.plays.ask(second)["done"] == 0
        time.sleep(0.02)
    assert until_over(maker, second)[-1]["ways"]  # once the first one is over, although nobody asks for that any more
    assert len(draws_.asked) == 2 * (ways.STEPS + 2)  # nothing was begun twice

    (version.folder / "moves-crank.json").unlink()
    maker.plays._now = None
    maker.plays.ask(first)
    monkeypatch.setattr("open_maker.scene.plays.LEFT", 0.0)  # its window was closed
    assert until_over(maker, second)[-1]["over"]


def snapping(share: float) -> dict[str, np.ndarray]:
    """A lid that a cam lifts slowly by 45 degrees, and that falls shut within a twentieth of the round. Beside it a wheel that turns evenly."""

    lean = 0.785 * (share / 0.475 if share < 0.475 else max(0.0, (0.525 - share) / 0.05))
    return {"Lid": moved(block((0, -3, 0), (60, 3, 4)), lean, 5, 5), "Wheel": moved(wheel(24, 20, 0), 2 * math.pi * share, -60)}


def test_what_snaps_is_drawn_more_often_there_and_followed_place_by_place(maker: Maker) -> None:
    design, version = made_of(maker, snapping(0))
    draws_ = Draws(snapping)
    maker.plays._engine = draws_  # type: ignore[assignment]
    heard = until_over(maker, {"design": design.id, "number": version.number})
    said = heard[-1]["ways"]
    lid, wheel_ = (next(one for one in said["solids"] if one["part"] == name) for name in ("Lid", "Wheel"))
    places = lid["way"]["places"]
    assert heard[-1]["done"] == heard[-1]["of"] == len(draws_.asked) <= 64
    at_the_snap = sum(0.45 <= place <= 0.55 for place in places)
    assert places[0] == 0 and places[-1] == 1 and at_the_snap > 2 * sum(0.2 <= place <= 0.3 for place in places)
    begin = [solid for solid in ways.solids(np.concatenate(list(snapping(0).values())), [(name, len(shape)) for name, shape in snapping(0).items()])]
    for share in (0.03, 0.31, 0.47, 0.49, 0.505, 0.53, 0.9, 0.985):
        real = ways.solids(np.concatenate(list(snapping(share).values())), [(name, len(shape)) for name, shape in snapping(share).items()])
        assert ways.off([lid, wheel_], said["steps"], share, begin, real) < 0.8, share


# What an AI says of a scene


def made_of(maker: Maker, parts: dict[str, np.ndarray]) -> Any:
    about = [{"name": name, "triangles": len(shape), "lies_on": "bottom", "opens": None, "on": None, "bends": None} for name, shape in parts.items()]
    triangles = [tuple(map(tuple, face)) for face in np.concatenate(list(parts.values())).tolist()]
    schema = {"crank": SIZE, "tilt": {**SIZE, "max": 40, "label": "Tilt"}, "wall": {**SIZE, "min": 3, "max": 3, "value": 3, "label": "Wall"}}
    drawing = Drawing("PARAMS = {}", schema, {"crank": 0.0, "tilt": 0.0, "wall": 3.0}, triangles, binary_stl(triangles), (), divided(about, triangles))
    design = maker.designs.new("Machine")
    return design, maker.designs.add(design, drawing, "First")


@pytest.fixture
def machine_there(maker: Maker) -> Any:
    return made_of(maker, machine(0))


def test_a_scene_never_interpolates_counts_or_spins_a_length(machine_there: Any) -> None:
    version = machine_there[1]
    version.schema.update({
        "thread_turns": {**SIZE, "kind": "count"},
        "travel": {**SIZE, "label": "Travel", "kind": "length"},
        "winkel": {**SIZE, "label": "Winkel", "kind": "angle"},
    })
    assert sizes.movers({name: version.schema[name] for name in ("thread_turns", "travel", "winkel")}) == ["winkel"]
    assert sizes.value_at(version.schema["travel"], 0.5) == 360
    scene, left_out = says.held({"moved_by": "thread_turns", "also": {"size": "thread_turns", "over": [[0, 0], [1, 4]]}}, version)
    assert left_out and scene["moved_by"] != "thread_turns" and "also" not in scene


def test_a_scene_is_held_to_what_there_is(machine_there: Any) -> None:
    scene, left_out = says.held(
        {
            "says": "It  runs\nand smokes", "light": "disco", "place": "desk", "beside": ["mug", "elephant", "mug", "phone", ["keys"]], "seconds": 900, "moved_by": "CRANK", "speed": [{"at": 5, "is": 99}, {"at": 0, "is": 0.5}, {"at": "x", "is": 1}, "nonsense"],
            "also": {"size": "tilt", "over": [{"at": 0, "is": -5}, {"at": 10, "is": 400}]}, "camera": {"around": [{"at": 0, "is": 0}, {"at": 900, "is": 360}], "height": "high", "roll": [{"at": 0, "is": 9}]},
            "effects": [
                {"kind": "fire", "part": "piston", "at": [{"x": 1, "y": 2, "z": float("nan")}, {"x": 1, "y": 2, "z": 3}], "towards": {"x": 0, "y": 0, "z": 0}, "size": -4, "strength": 1e9, "colours": ["red", "#FFAA00"]},
                {"kind": "confetti"}, {"kind": "glow"}, {"kind": "smoke"}, {"kind": "steam", "part": "Rod", "while_open": ["Crank", "Nobody"]}, {"kind": "snow"}, {"kind": "snow"},
            ],
        }, machine_there[1],
    )  # fmt: skip
    assert (scene["says"], scene["light"], scene["seconds"], scene["moved_by"]) == ("It runs and smokes", None, 30, "crank")
    assert scene["speed"] == [[0, 0.5], [5, 4]] and (scene["place"], scene["beside"]) == ("desk", ["mug", "phone"])
    assert scene["also"] == {"size": "tilt", "over": [[0, 0], [10, 40]]}
    assert scene["camera"] == {"around": [[0, 0], [30, 360]]}
    assert scene["effects"] == [
        {"kind": "fire", "strength": 3, "part": "Piston", "at": [[1, 2, 3]], "size": 0.5, "colours": ["#ffaa00"]},
        {"kind": "steam", "strength": 1, "part": "Rod", "at": [], "size": scene["effects"][1]["size"]},
        {"kind": "snow", "strength": 1},
    ]
    assert len(left_out) == 4 and "confetti" in left_out[0]


NONSENSE = [None, True, "x", "", -1, 10**400, float("nan"), float("inf"), [], [[]], [{}], {}, {"at": []}, {"x": 1}, [1, 2], [[0, 1]], [{"at": "0", "is": {}}], {"x": 10**400, "y": 0, "z": 0}, ["mug", {}], [["a"], ["b"]]]


def test_nonsense_is_left_out_and_never_an_error(machine_there: Any) -> None:
    version = machine_there[1]
    whole = {
        "says": "It runs", "light": "night", "place": "sill", "beside": ["mug", "books"], "seconds": 12, "moved_by": "crank", "speed": [{"at": 0, "is": 1}, {"at": 5, "is": 2}],
        "one_round": [{"at": 0, "is": 0}, {"at": 4, "is": 360}], "also": {"size": "tilt", "over": [{"at": 0, "is": 0}, {"at": 9, "is": 5}]}, "camera": {"around": [{"at": 0, "is": 10}], "height": 12},
        "effects": [{"kind": "fire", "part": "Piston", "at": [{"x": 1, "y": 2, "z": 3}], "towards": {"x": 1, "y": 0, "z": 0}, "colours": ["#ffffff"], "twinkles": True, "while_open": ["Piston", "Rod"]}, {"kind": "smoke", "at": [{"x": 1, "y": 2, "z": 3}], "during": [{"at": 0, "is": 1}]}],
    }  # fmt: skip
    scene, left_out = says.held(whole, version)
    assert not left_out and scene["effects"][0]["open"] == ["Piston", "Rod"] and says.held(json.loads(json.dumps(scene)), version) == (scene, [])  # as it is read again
    for bad in NONSENSE:
        for what in [*whole, "room_lamp"]:
            again = says.held({**whole, what: bad}, version)[0]
            assert says.held(again, version)[0] == again
        for where in ("also", "camera"):
            for what in whole[where]:
                says.held({**whole, where: {**whole[where], what: bad}}, version)
        for what in [*whole["effects"][0], "size", "strength", "during", "open"]:
            says.held({**whole, "effects": [{**whole["effects"][0], what: bad}, bad]}, version)


def test_a_round_can_have_a_timetable_of_its_own(machine_there: Any) -> None:
    def round_of(*points: tuple[float, float], by: str = "crank") -> tuple[Any, list[str]]:
        scene, left_out = says.held({"says": "It snaps", "moved_by": by, "one_round": [{"at": at, "is": is_} for at, is_ in points]}, machine_there[1])
        return scene.get("one_round"), left_out

    assert round_of((0, 0), (3, 170), (3.5, 170), (3.7, 190), (6.7, 360)) == ([[0, 0], [3, 170], [3.5, 170], [3.7, 190], [6.7, 360]], [])
    for wrong in (((0, 0), (3, 170)), ((0, 10), (3, 360)), ((0, 0), (2, 200), (3, 100), (4, 360)), ((0, 0), (0.2, 360))):
        found, left_out = round_of(*wrong)
        assert found is None and "one_round" in left_out[0]
    assert round_of((0, 0), (3, 40), by="tilt")[0] is None


def test_the_ai_sets_a_scene_and_the_page_hears_of_it(maker: Maker, machine_there: Any) -> None:
    design, _ = machine_there
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Make it smoke")
    answer = turn.use("in_use", {"says": "It runs and smokes", "effects": [{"kind": "smoke", "part": "Piston"}, {"kind": "fire", "part": "Chimney"}]})
    assert not answer.failed and "Chimney" in answer.text and "no test" in answer.text
    told = []
    while not turn.events.empty():
        told.append(turn.events.get())
    assert [kind for kind, _ in told if kind == "scene"] == ["scene"] and turn.lines[-1]["says"] == "In use: It runs and smokes"
    assert maker.post("/api/in-use/scene", {"design": design.id})["scene"]["effects"][0]["kind"] == "smoke"
    assert turn.failures == 0
    (design.folder / "1" / "part.py").write_text("PARAMS = {'a': 1}")  # as if it came from elsewhere
    assert "it stands still there" in turn.use("in_use", {"says": "It runs"}).text
    file = design.folder / says.FILE
    for broken in ("{", "[]", "[" * 100_000, '{"format": 2}'):
        file.write_text(broken, encoding="utf-8")
        assert maker.post("/api/in-use/scene", {"design": design.id}) == {"scene": None}
    file.write_text('{"format": 1, "moved_by": "wing", "effects": [{"kind": "smoke", "part": "Wing"}, 7], "camera": null}', encoding="utf-8")  # the version has neither
    scene = maker.post("/api/in-use/scene", {"design": design.id})["scene"]
    assert scene["moved_by"] == "crank" and scene["effects"] == [] and scene["camera"] == {}


def test_a_design_that_nothing_moves_can_have_a_scene_but_not_an_empty_one(maker: Maker, machine_there: Any) -> None:
    design, version = machine_there
    object.__setattr__(version, "schema", {"wall": version.schema["wall"]})
    assert says.use(maker.designs, design, version, {"says": "", "effects": [{"kind": "snow"}]}, lambda _line: None)
    with pytest.raises(MakerError, match="no size that moves it"):
        says.use(maker.designs, design, version, {"says": "Nothing"}, lambda _line: None)
    turn = Turn(maker.engine, maker.designs, maker.designs.new("Empty"), maker.plugins, "Snow")
    assert turn.use("in_use", {"says": "Snow", "effects": [{"kind": "snow"}]}).failed


def test_the_room_keeps_its_lamp_unless_the_design_is_one(machine_there: Any) -> None:
    assert "room_lamp" not in says.held({"says": "x", "room_lamp": "no"}, machine_there[1])[0]
    assert says.held({"says": "x", "room_lamp": False}, machine_there[1])[0]["room_lamp"] is False
