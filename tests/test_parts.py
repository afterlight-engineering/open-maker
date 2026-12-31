"""A design in several parts: what a program may give back, how they come apart, whether they fit, and what is saved.

Most of it needs only shapes, so blocks of twelve triangles stand for them here.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import types
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any
from xml.etree import ElementTree

import numpy as np
import pytest
from conftest import Ask, draws
from test_designs import box_of

from open_maker import checks, lighter
from open_maker.ai import INSTRUCTIONS
from open_maker.designs import Design
from open_maker.engine import Drawing
from open_maker.engine.closed import is_closed
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.stl import read_stl_bytes
from open_maker.parts import apart, bed, fit, look, named, save
from open_maker.parts.measure import Measured, measure
from open_maker.parts.named import Part
from open_maker.parts.proven import together
from open_maker.printers.printer import USUAL
from open_maker.server import Maker

SPACES = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
BOTH = '''\
from build123d import *

PARAMS = {"width": {"value": 40, "min": 30, "max": 80, "step": 1, "label": "Width"}}


def build(p):
    low = (Align.CENTER, Align.CENTER, Align.MIN)
    box = Box(p["width"], 40, 30, align=low) - Pos(0, 0, 2) * Box(p["width"] - 4, 36, 30, align=low)
    lid = Pos(0, 0, 30) * Box(p["width"], 40, 3, align=low) + Pos(0, 0, 26) * Box(p["width"] - 4.6, 35.4, 5, align=low)
    return {"Box": box, "Lid": {"shape": lid, "lies_on": "top", "opens": {"up": 30}}}
'''


def without(faces: list, z: float) -> list:
    """All but those that lie at this height."""

    return [face for face in faces if {corner[2] for corner in face} != {z}]


def ring(z: float, outer: tuple[float, ...], inner: tuple[float, ...]) -> list:
    """What is between two rectangles, looking up."""

    out, into = ([(a, b, z), (x, b, z), (x, y, z), (a, y, z)] for a, b, x, y in (outer, inner))
    return [face for at in range(4) for to in [(at + 1) % 4] for face in ((out[at], out[to], into[to]), (out[at], into[to], into[at]))]


def turned_over(faces: list) -> list:
    return [face[::-1] for face in faces]


def tray(low: tuple[float, float, float], high: tuple[float, float, float], wall: float = 2) -> list:
    """An open box."""

    (a, b, c), (x, y, z) = low, high
    hollow = box_of((a + wall, b + wall, c + wall), (x - wall, y - wall, z))
    return [*without(box_of(low, high), z), *turned_over(without(hollow, z)), *ring(z, (a, b, x, y), (a + wall, b + wall, x - wall, y - wall))]


def box_and_lid(air: float = 0.3, opens: dict[str, Any] | None = None) -> tuple[Part, Part]:
    near, far = 2 + air, 38 - air
    lid = [*without(box_of((0, 0, 30), (40, 40, 33)), 30), *without(box_of((near, near, 26), (far, far, 30)), 30), *turned_over(ring(30, (0, 0, 40, 40), (near, near, far, far)))]
    return Part("Box", tray((0, 0, 0), (40, 40, 30))), Part("Lid", lid, "top", opens or {"to": "up", "by": 30.0})


def of_a_kind(rows: list[dict[str, str]], name: str) -> dict[str, str]:
    return next(row for row in rows if row["id"] == name)


def kept_in(maker: Maker, parts: tuple[Part, ...], title: str = "Box with a lid") -> Design:
    triangles = [triangle for part in parts for triangle in part.triangles]
    design = maker.designs.new(title)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, triangles, binary_stl(triangles), (), parts), "First")
    return design


@pytest.fixture(scope="module")
def runner() -> ModuleType:
    """The file that writes a shape, without anything of what it does with somebody's program."""

    without = types.ModuleType("build123d.brep_from_stl")  # as the runner does it itself
    without.detect_primitives = None  # type: ignore[attr-defined]
    sys.modules.setdefault(without.__name__, without)
    at = Path(checks.__file__).with_name("box") / "run_design.py"
    spec = importlib.util.spec_from_file_location("run_design_for_a_test", at)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def nothing_against(parts: tuple[Part, ...], measured: Measured) -> bool:
    return not [row for row in look.rows(parts, measured) if row["status"] != "good"]


# What a program says about its parts


def test_the_shapes_of_these_tests_are_closed() -> None:
    assert all(is_closed(part.triangles) for part in box_and_lid())


def test_what_comes_out_of_the_box_is_read_with_care() -> None:
    said = [{"name": " Box\n", "triangles": 2}, {"name": "Lid", "triangles": 1, "lies_on": "up", "opens": {"up": 40}}]
    assert named.read(said, 3) == [
        {"name": "Box", "triangles": 2, "lies_on": "bottom", "opens": None, "on": None, "bends": None},
        {"name": "Lid", "triangles": 1, "lies_on": "top", "opens": {"to": "up", "by": 40.0}, "on": None, "bends": None},
    ]


@pytest.mark.parametrize(
    ("more", "says"),
    [
        ({"name": "box"}, "Give each its own name"),
        ({"name": ""}, "needs a name"),
        ({"name": "x" * 41}, "1 to 40 letters"),
        ({"name": 7}, "needs a name"),
        ({"triangles": 0}, "is empty"),
        ({"triangles": True}, "is empty"),
        ({"triangles": 9}, "don't add up"),
        ({"lies_on": "its head"}, "bottom, top, left"),
        ({"lies_on": ["top"]}, "bottom, top, left"),
        ({"opens": {"up": -4}}, "two points on the edge"),
        ({"opens": {"up": 40, "left": 3}}, "two points on the edge"),
        ({"opens": {"up": float("nan")}}, "two points on the edge"),
        ({"opens": {"turn": 400, "round": [[0, 0, 0], [1, 0, 0]]}}, "1 to 270"),
        ({"opens": {"turn": 90, "round": [[0, 0, 0], [0, 0, 0]]}}, "two different points"),
        ({"opens": {"turn": 90, "round": [[0, 0], [0, 0, 1]]}}, "two different points"),
        ({"on": "Lid"}, "name of another part"),
        ({"on": "Table"}, "name of another part"),
        ({"on": 7}, "name of another part"),
        ({"bends": {"round": [[0, 0, 0], [0, 1, 0]]}}, "bends has to be"),
        ({"bends": {"round": [[0, 0, 0], [0, 1, 0]], "from": 10, "to": 60}}, "0 has to lie between"),
        ({"bends": {"round": [[0, 0, 0], [0, 1, 0]], "from": -10, "to": 60, "at": 70}}, "0 has to lie between"),
        ({"bends": {"round": [[0, 0, 0], [0, 1, 0]], "from": -10, "to": float("inf")}}, "0 has to lie between"),
        ({"bends": {"round": [[0, 0, 0], [0, 0, 0]], "from": -10, "to": 10}}, "two different points"),
        ({"bends": {"round": [[0, 0, 0], [0, 1, 0]], "from": -10, "to": 10, "label": "x" * 50}}, "label of a joint"),
        ({"opens": {"up": 3}, "bends": {"round": [[0, 0, 0], [0, 1, 0]], "from": -10, "to": 10}}, "either opens or bends"),
    ],
)
def test_what_makes_no_sense_is_said_in_words_an_ai_can_act_on(more: dict[str, Any], says: str) -> None:
    with pytest.raises(MakerError, match=says):
        named.read([{"name": "Box", "triangles": 2}, {"name": "Lid", "triangles": 1, **more}], 3)


def test_long_chain_of_parts_checks_the_last_name_and_parent() -> None:
    said = [{"name": f"Pad {i}", "triangles": 12, "on": f"Pad {i + 1}" if i < 63 else None} for i in range(64)]
    assert len(named.read(said, 64 * 12)) == 64
    with pytest.raises(MakerError, match="carries itself"):
        named.read([*said[:-1], {**said[-1], "on": "Pad 0"}], 64 * 12)
    with pytest.raises(MakerError, match="Give each its own name"):
        named.read([*said[:-1], {**said[-1], "name": "pad 0"}], 64 * 12)


def test_each_part_has_to_be_closed_and_the_message_names_it(tmp_path: Path) -> None:
    box, lid = box_of((0, 0, 0), (10, 10, 5)), box_of((0, 0, 5), (10, 10, 7))
    file, said = tmp_path / "part.stl", [{"name": "Box", "triangles": 12}, {"name": "Lid", "triangles": 12}]
    file.write_bytes(binary_stl([*box, *lid]))
    built, parts = together(file, said)
    assert [part.name for part in parts] == ["Box", "Lid"] and len(built.triangles) == 24
    file.write_bytes(binary_stl([*box, *lid[:-1]]))
    with pytest.raises(MakerError, match="“Lid” is not a closed solid"):
        together(file, [said[0], {"name": "Lid", "triangles": 11}])
    with pytest.raises(MakerError, match="could not read"):  # it says less than there is
        together(file, said[:1])


def test_the_engine_hands_on_the_parts_that_a_box_gave_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Box:
        """It draws nothing and runs nothing: the shape lies there already."""

        stl = tmp_path / "part.stl"
        peak_bytes = 42_000_000

        def draw(self, *_: Any) -> dict[str, Any]:
            return {"ok": True, "left_sharp": 0, "parts": said}

    box, lid = box_and_lid()
    Box.stl.write_bytes(binary_stl([*box.triangles, *lid.triangles]))
    said: Any = [{"name": part.name, "triangles": len(part.triangles), "lies_on": part.lies_on, "opens": None} for part in (box, lid)]
    engine = Native()

    def one(*, direct: bool, prefer_loaded: bool) -> contextlib.nullcontext[Box]:
        assert direct and prefer_loaded
        return contextlib.nullcontext(Box())

    monkeypatch.setattr(engine._boxes, "one", one)
    drawn = engine.draw(BOTH)
    assert drawn.peak_bytes == Box.peak_bytes
    assert [part.name for part in drawn.parts] == ["Box", "Lid"] and drawn.stl == binary_stl(drawn.triangles)
    said = [{"name": "Box", "triangles": 1}]
    with pytest.raises(MakerError, match="could not read"):
        engine.draw(BOTH)
    said = None
    Box.stl.write_bytes(binary_stl(box.triangles))
    assert engine.draw(BOTH).parts == ()


def test_lighter_build_must_preserve_how_the_lid_opens(maker: Maker) -> None:
    box, lid = box_and_lid()
    design = kept_in(maker, (box, lid))
    version = maker.designs.version(design, 1)
    triangles = maker.designs.triangles(design, version)
    drawn = Drawing(BOTH, {}, {}, triangles, binary_stl(triangles), (), (box, lid))
    assert lighter.matches(version, triangles, drawn)
    fixed = drawn._replace(parts=(box, lid._replace(opens=None)))
    assert not lighter.matches(version, triangles, fixed)


def test_a_single_named_part_is_a_design_like_any_other(tmp_path: Path) -> None:
    (tmp_path / "part.stl").write_bytes(binary_stl(box_of((0, 0, 5), (10, 20, 8))))
    built, parts = together(tmp_path / "part.stl", [{"name": "Lid", "triangles": 12, "lies_on": "left"}])
    corners = np.array(built.triangles)
    assert parts == () and corners[..., 2].min() == 0 and corners[..., 2].max() == 10  # and lies as it asked for


def test_the_runner_takes_a_dict_of_parts_and_says_what_is_wrong_with_one(runner: ModuleType, tmp_path: Path) -> None:
    import build123d as b

    out = tmp_path / "part.stl"
    told = runner._export_parts({"Box": b.Box(10, 10, 10), "Lid": {"shape": b.Pos(0, 0, 6) * b.Box(10, 10, 2), "lies_on": "top", "opens": {"turn": 90, "round": (b.Vector(0, 5, 5), (1, 5, 5))}}}, str(out))
    assert [one["triangles"] for one in told] == [12, 12] and len(read_stl_bytes(out.read_bytes())[1]) == 24
    assert told[1]["opens"] == {"turn": 90, "round": [[0, 5, 5], [1, 5, 5]]} and [file.name for file in tmp_path.glob("part*")] == ["part.stl"]
    assert together(out, json.loads(json.dumps(told)))[1][1].opens == {"turn": 90.0, "round": [[0, 5, 5], [1, 5, 5]]}
    for wrong, says in (({}, "at least one part"), ({"Lid": 7}, 'The part "Lid" must be a solid'), ({"Lid": {"part": b.Box(1, 1, 1)}}, '"shape"'), ({"Lid": {"shape": b.Box(1, 1, 1), "opens": b.Box(1, 1, 1).wrapped}}, "words and numbers")):
        with pytest.raises(ValueError, match=says):
            runner._export_parts(wrong, str(out))


# How they come apart


def test_sparse_layout_only_keeps_possible_obstructions(monkeypatch: pytest.MonkeyPatch) -> None:
    # A pair sharing just one axis cannot obstruct or touch along any axial ray.
    parts = [Part(str(i), box_of((12*i, 12*i, 0), (12*i+6, 12*i+6, 4))) for i in range(101)]
    parts.append(Part("above", box_of((0, 0, 40), (6, 6, 45))))
    expected = apart.standing(np.asarray(parts[0].triangles), np.asarray(parts[-1].triangles))
    calls = []
    between = fit.between

    def counted(a: np.ndarray, b: np.ndarray, way: np.ndarray) -> fit.Fit:
        calls.append(way)
        return between(a, b, way)

    monkeypatch.setattr(fit, "between", counted)
    found = measure(parts)
    assert set(found.how) == {(0, 101)}
    assert found.how[0, 101] == expected
    assert not calls and not found.fits
    assert apart.best_way(found.how, found.corners, 0, [1, 101], "up")[0] != "up"
    assert apart.best_way(found.how, found.corners, 0, [1], "up") == ("up", 0)


def test_fit_at_the_exact_reach_boundary_is_still_checked() -> None:
    base = Part("Base", box_of((0, 0, 0), (5, 5, 5)))
    cap = Part("Cap", box_of((0, 0, 5 + fit.REACH_MM), (5, 5, 12)))
    assert measure([base, cap]).fits[0, 1].nearest_mm == pytest.approx(fit.REACH_MM)


def test_a_lid_comes_off_upwards_and_the_box_stays() -> None:
    parts = box_and_lid()
    box, lid = measure(parts).steps
    assert box.move == (0, 0, 0) and lid.move[:2] == (0, 0) and lid.move[2] > 4 + 5  # its lip is out, and there is air between them


def test_what_is_inside_comes_out_after_what_is_on_top_of_it() -> None:
    box, lid = box_and_lid()
    inside = Part("Tray", box_of((3, 3, 4), (37, 37, 9)))
    cabinet = Part("Cabinet", [*box_of((0, 0, 0), (40, 40, 2)), *box_of((0, 0, 20), (40, 40, 22)), *box_of((0, 0, 2), (2, 40, 20)), *box_of((38, 0, 2), (40, 40, 20)), *box_of((2, 38, 2), (38, 40, 20))])
    drawer, door = Part("Drawer", tray((2.3, 2, 2), (37.7, 37, 19.5))), Part("Door", box_of((0, -2, 0), (40, 0, 22)))
    steps = measure((lid, inside, box)).steps
    assert steps[0].move[2] > 0 and steps[1].move[2] > 0 and steps[2].move == (0, 0, 0)
    for far in np.linspace(0, 1, 9):  # the tray never reaches the lid above it
        assert 26 + steps[0].move[2] * far > 9 + steps[1].move[2] * far
    steps = measure((cabinet, drawer, door)).steps
    assert steps[0].move == (0, 0, 0) and steps[1].move[1] < -30 and 0 + steps[2].move[1] < 2 + steps[1].move[1]  # and the door is still in front of the drawer


def test_a_part_waits_for_the_one_in_its_way() -> None:
    # The drawer goes to the front, but a lid with an apron has to go up before.
    body = Part("Body", [*box_of((0, 0, 0), (40, 40, 2)), *box_of((0, 0, 2), (2, 40, 20)), *box_of((38, 0, 2), (40, 40, 20)), *box_of((2, 38, 2), (38, 40, 20)), *box_of((2, 0, 18), (38, 38, 20))])
    drawer, lid = Part("Drawer", box_of((3, 1, 2), (37, 37, 17)), opens={"to": "front", "by": 30.0}), Part("Lid", [*box_of((0, 0, 20), (40, 40, 22)), *box_of((0, -2, 5), (40, 0, 22))], "top", {"to": "up", "by": 20.0})
    steps = measure((body, drawer, lid)).steps
    assert steps[2].move[2] > 0 and (steps[2].begins, steps[2].ends) == (0, 0.5)
    assert steps[1].move[1] < -30 and (steps[1].begins, steps[1].ends) == (0.5, 1)


def test_two_halves_go_to_the_side_where_they_meet_and_the_legs_of_a_table_stay() -> None:
    steps = measure((Part("Left", box_of((0, 0, 0), (20, 30, 25))), Part("Right", box_of((20, 0, 0), (40, 30, 25))))).steps
    assert steps[0].move == (0, 0, 0) and steps[1].move[0] > 5 and steps[1].move[1:] == (0, 0)
    legs = [Part(f"Leg {at}", box_of((x, y, 0), (x + 5, y + 5, 30))) for at, (x, y) in enumerate([(0, 0), (45, 0), (0, 45), (45, 45)])]
    steps = measure((*legs, Part("Top", box_of((0, 0, 30), (50, 50, 34))))).steps
    assert [step.move for step in steps[:4]] == [(0, 0, 0)] * 4 and steps[4].move[2] > 5


@pytest.mark.parametrize("edge", [[[0, 40, 30], [40, 40, 30]], [[40, 40, 30], [0, 40, 30]]])
def test_a_lid_on_a_hinge_opens_away_from_its_box_whichever_way_the_edge_was_written(edge: list[list[float]]) -> None:
    lid = Part("Lid", box_of((0, 0, 30), (40, 40, 33)), "top", {"turn": 100.0, "round": edge})
    moves, runs_into = measure((box_and_lid()[0], lid)).opens[1]
    there = apart.turned(np.array(lid.triangles), [moves["point"], np.add(moves["point"], moves["along"])], moves["turn"])
    assert runs_into is None and there[..., 2].max() > 60 and there[..., 1].min() > 36


def test_it_is_said_when_a_part_runs_into_another_one_as_it_opens() -> None:
    parts = box_and_lid(opens={"to": "left", "by": 30.0})
    row = of_a_kind(look.rows(parts, measure(parts)), "opens-2")
    assert row["status"] == "look" and row["says"] == "On its way it runs into “Box”."


# Joints


def bends(x: float, z: float, low: float, high: float, at: float = 0) -> dict[str, Any]:
    return {"label": "Joint", "round": [[x, 0.0, z], [x, 1.0, z]], "from": low, "to": high, "at": at}


def crane(low: float = -30, high: float = 90) -> tuple[Part, ...]:
    """A foot, a mast that leans on it, and a boom at its top with a hook. The mast stands beside the foot, and the boom beside the mast."""

    return (
        Part("Foot", box_of((-20, 0, 0), (20, 20, 10))),
        Part("Mast", box_of((-3, 20, 0), (3, 25, 100)), on="Foot", bends=bends(0, 5, low, high, 20)),
        Part("Boom", box_of((-3, 25, 90), (60, 30, 100)), on="Mast", bends=bends(0, 95, -45, 45)),
        Part("Hook", box_of((55, 25, 80), (60, 30, 90)), on="Boom"),
    )


def test_a_part_that_sits_on_another_one_goes_along_when_that_bends() -> None:
    parts = crane()
    corners = [np.asarray(part.triangles) for part in parts]
    assert apart.carried(parts, 1) == {1, 2, 3} and apart.carried(parts, 2) == {2, 3}
    foot, mast, boom, hook = apart.posed(parts, corners, {1: 90})
    assert (foot == corners[0]).all() and mast[..., 0].max() == pytest.approx(95) and boom[..., 2].min() == pytest.approx(5 - 60)  # what stood upright lies to the right
    back = apart.posed(parts, corners, {1: 90, 2: -90})
    assert back[3][..., 0].max() == pytest.approx(90 + 60) and back[3][..., 2].min() == pytest.approx(5 - 15)  # and the boom at its end has turned back


def test_an_arm_comes_apart_from_its_end_and_what_sits_on_a_part_goes_along(ask: Ask, maker: Maker) -> None:
    parts = crane()
    found = measure(parts)
    assert found.steps[0].move == (0, 0, 0)
    there = [np.asarray(one).reshape(-1, 3) for one in apart.pulled(parts, found.corners, found.steps)]
    for at, one in enumerate(there):  # nothing is in the same place as another one, and there is air on some side
        for other in there[:at]:
            assert (np.maximum(one.min(axis=0), other.min(axis=0)) - np.minimum(one.max(axis=0), other.max(axis=0))).max() > 4
    hook = np.array(found.steps[3].move) + found.steps[2].move + found.steps[1].move
    assert there[3].min(axis=0) == pytest.approx(np.asarray(parts[3].triangles).reshape(-1, 3).min(axis=0) + hook)
    design = kept_in(maker, parts)
    status, small = ask(f"/api/designs/{design.id}/1.stands")
    assert status == 200 and np.array(read_stl_bytes(small)[1])[..., 0].max() > 60 + 25  # it leans by 20 degrees, as it stands at first
    assert ask(f"/api/designs/{design.id}/1.stl")[1] != small


def test_what_a_part_says_of_its_joint_is_kept_and_read_again() -> None:
    parts = crane()
    about = named.again(json.loads(json.dumps(named.kept(parts))))
    assert [(one["on"], one["bends"]) for one in about] == [(part.on, part.bends) for part in parts]
    circle = [{"name": "A", "triangles": 1, "on": "B"}, {"name": "B", "triangles": 1, "on": "a"}, {"name": "C", "triangles": 1, "on": "B"}]
    with pytest.raises(MakerError, match="carries itself"):
        named.read(circle, 3)


def test_a_joint_that_goes_too_far_says_what_runs_into_what() -> None:
    parts = crane()
    assert measure(parts).bends == [None, None, None, None]
    wall = Part("Wall", box_of((70, 18, 0), (80, 32, 200)))
    rows = look.together((*parts, wall), measure((*parts, wall)))
    row = of_a_kind(rows, "bends-2")
    assert row["status"] == "look" and row["label"] == "Joint bends" and "Bent by 45 degrees, “Boom” runs into “Wall”" in row["says"]


# Whether they fit


@pytest.mark.parametrize(
    ("air", "good", "says"),
    [(-0.3, False, "in the same place, by about 0.3 mm"), (0, False, "Too tight: there is no air"), (0.1, False, "Too tight: only 0.1 mm"), (0.2, True, "0.2 mm of air"), (0.3, True, "0.3 mm of air"), (0.4, True, "0.4 mm of air"), (0.7, False, "Loose: 0.7 mm")],
)
def test_the_air_around_a_lid(air: float, good: bool, says: str) -> None:
    row = of_a_kind(look.together(parts := box_and_lid(air), measure(parts)), "fit-1-2")
    assert row["label"] == "Box and Lid" and (row["status"] == "good") is good and says in row["says"]


def test_a_drawer_that_lies_on_its_rail_is_not_too_tight() -> None:
    around, inside = Part("Case", [*box_of((0, 0, 0), (40, 40, 2)), *box_of((0, 0, 20), (40, 40, 22)), *box_of((0, 0, 2), (2, 40, 20)), *box_of((38, 0, 2), (40, 40, 20))]), Part("Drawer", box_of((2.3, 0, 2), (37.7, 38, 19.4)))
    found = fit.between(np.array(around.triangles), np.array(inside.triangles), np.array([0, -1, 0]))
    assert found.air_mm == pytest.approx(0.3, abs=0.01) and fit.says(found)[0]


def test_a_part_of_several_solids_that_overlap_is_measured_like_one_that_was_fused() -> None:
    # The middle of the bar is in both of its halves. What sticks into it there was not seen, and the parts were said to fit.
    whole, halves = box_of((0, 0, 0), (60, 20, 10)), [*box_of((0, 0, 0), (40, 20, 10)), *box_of((20, 0, 0), (60, 20, 10))]
    peg = np.array(box_of((25, 5, 5), (35, 15, 25)))
    one, two = (fit.between(np.array(bar), peg, np.array([0, 0, -1])) for bar in (whole, halves))
    assert one.overlap_mm3 == pytest.approx(500, rel=0.05) and two.overlap_mm3 == pytest.approx(one.overlap_mm3, rel=0.01)
    assert not fit.says(two)[0] and "in the same place" in fit.says(two)[1]


@pytest.mark.parametrize(("air", "good"), [(0.0, False), (0.1, False), (0.3, True)])
def test_a_pin_too_thin_to_measure_well_is_not_said_to_be_held_by_nothing(air: float, good: bool) -> None:
    # A pin of 1.2 × 1.2 mm, 1.5 mm deep in its hole: less than 4 mm² on each two sides.
    a, b, deep = 10 - 0.6 - air, 10 + 0.6 + air, 5 - 1.5
    plate = [*without(box_of((0, 0, 0), (20, 20, 5)), 5), *ring(5, (0, 0, 20, 20), (a, a, b, b)), *turned_over(without(box_of((a, a, deep), (b, b, 5)), 5))]
    pin = box_of((9.4, 9.4, deep), (10.6, 10.6, 15))
    found = fit.between(np.array(plate), np.array(pin), np.array([0, 0, -1]))
    assert is_closed(plate) and found.air_mm is None and fit.says(found)[0] is good
    assert good or "too small to measure well" in fit.says(found)[1]


def test_a_part_that_was_left_in_the_air_is_noticed() -> None:
    parts = (Part("Box", tray((0, 0, 0), (40, 40, 30))), Part("Lid", box_of((60, 0, 10), (100, 40, 13))))
    assert "touches no other part" in of_a_kind(look.rows(parts, measure(parts)), "air-2")["says"]


# Will it print?


def test_each_part_is_looked_at_as_it_lies_on_the_bed_and_named() -> None:
    parts = box_and_lid()
    rows = look.rows(parts, measure(parts))
    assert nothing_against(parts, measure(parts))
    assert of_a_kind(rows, "hangs-2")["label"] == "Lid: overhangs"
    wrong = (parts[0], parts[1]._replace(lies_on="bottom"))
    row = of_a_kind(look.rows(wrong, measure(wrong)), "hangs-2")
    assert row["status"] == "look" and "as it is printed now" in row["says"]
    large = (*parts, Part("Pole", box_of((0, 0, 40), (5, 5, 400))))
    rows = look.rows(large, measure(large))
    assert of_a_kind(rows, "fits-3")["status"] == "look" and not [row for row in rows if row["id"] == "bed"]


def test_a_design_in_one_part_is_looked_at_as_before(ask: Ask, maker: Maker) -> None:
    block = box_of((0, 0, 0), (40, 20, 10))
    design = maker.designs.new("Block")
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, block, binary_stl(block), ()), "First")
    assert ask("/api/check", {"design": design.id, "number": 1})[1]["data"]["rows"] == checks.look(block)
    assert ask(f"/api/designs/{design.id}/1")[1]["data"]["mesh"]["parts"] == []
    assert ask(f"/api/designs/{design.id}/1/parts")[0] == ask(f"/api/designs/{design.id}/1/parts.zip")[0] == 404


# On the bed


def test_each_side_can_lie_on_the_bed_and_none_becomes_its_mirror() -> None:
    corner = [*box_of((0, 0, 0), (10, 20, 30)), *box_of((0, 0, 30), (4, 5, 36))]  # it has a left and a right
    sides = {"bottom": (2, 0), "top": (2, 36), "left": (0, 0), "right": (0, 10), "front": (1, 0), "back": (1, 20)}
    for side, (axis, at) in sides.items():
        assert np.linalg.det(np.array(bed.TURNED[side])) == pytest.approx(1)
        laid, before = np.array(bed.lying(Part("x", corner, side))), np.array(corner, dtype=float)
        assert laid[..., 2].min() == 0
        assert (np.isclose(laid[..., 2], 0) == np.isclose(before[..., axis], at)).all()


def apart_on_the_bed(parts: tuple[Part, ...], room: tuple[float, float, float]) -> bed.Laid:
    laid = bed.laid(parts, room)
    boxes = []
    for _, triangles, place in laid.parts:
        corners = np.array(triangles) + np.array([place.x + 1000 * place.bed, place.y, 0])
        boxes.append((corners.reshape(-1, 3).min(axis=0), corners.reshape(-1, 3).max(axis=0)))
    for at, (low, high) in enumerate(boxes):
        for its_low, its_high in boxes[:at]:
            assert (np.maximum(low, its_low)[:2] - np.minimum(high, its_high)[:2]).max() >= bed.APART_MM - 0.001
        if not laid.too_large:
            shift = 1000 * laid.parts[at][2].bed
            assert low[0] >= shift - 0.001 and high[0] <= shift + room[0] + 0.001 and low[1] >= -0.001 and high[1] <= room[1] + 0.001
    return laid


def test_they_lie_side_by_side_and_on_as_few_beds_as_they_need() -> None:
    def blocks(*sizes: tuple[float, float]) -> tuple[Part, ...]:
        return tuple(Part(f"Part {at}", box_of((0, 0, 0), (wide, deep, 5))) for at, (wide, deep) in enumerate(sizes, 1))

    room = USUAL.size
    assert apart_on_the_bed(blocks((60, 60), (60, 60), (20, 90), (5, 5)), room).beds == 1
    assert apart_on_the_bed(blocks(*[(80, 80)] * 9), room).beds == 1
    assert apart_on_the_bed(blocks((20, 250), (250, 20), (250, 200)), room).beds == 1  # only if one of them is turned
    two = apart_on_the_bed(blocks((200, 200), (200, 200), (30, 30)), room)
    assert two.beds == 2 and "print them in 2 goes" in bed.says(two, USUAL)
    assert apart_on_the_bed(blocks((10, 10), (300, 20)), room).too_large == ["Part 2"]
    assert "“Part 2” is larger" in bed.says(bed.laid(blocks((10, 10), (300, 20)), room), USUAL)


# What one saves


def test_the_3mf_has_every_part_as_an_object_with_its_name(ask: Ask, maker: Maker) -> None:
    box, lid = box_and_lid()
    design = kept_in(maker, (box, lid._replace(name="Lid & “knob”")))
    status, packed = ask(f"/api/designs/{design.id}/1.3mf")
    model = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(packed)).read("3D/3dmodel.model"))
    objects = model.findall(".//m:object", SPACES)
    assert status == 200 and [one.get("name") for one in objects] == ["Box", "Lid & “knob”"]
    assert [item.get("objectid") for item in model.findall(".//m:item", SPACES)] == [one.get("id") for one in objects]
    spans = []
    for one, item in zip(objects, model.findall(".//m:item", SPACES), strict=True):
        x, y, z = (float(side) for side in item.get("transform").split()[9:])
        corners = np.array([[float(corner.get(axis)) for axis in "xyz"] for corner in one.findall(".//m:vertex", SPACES)]) + (x, y, z)
        assert corners[:, 2].min() == 0 and corners.min() >= 0 and corners.max() <= 256
        spans.append((corners[:, 0].min(), corners[:, 0].max()))
    assert spans[0][1] + bed.APART_MM <= spans[1][0] + 0.001 or spans[1][1] + bed.APART_MM <= spans[0][0] + 0.001


def test_every_part_is_made_of_the_filament_that_was_chosen() -> None:
    filament: Any = {"maker": "Bambu Lab", "line": "PLA Matte", "name": "Sakura & Co", "hexes": ["#e8afcf"], "finish": "matte"}
    model = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(save.three_mf(box_and_lid(), "Box", filament=filament))).read("3D/3dmodel.model"))
    (material,) = model.findall(".//m:basematerials", SPACES)
    assert (material[0].get("name"), material[0].get("displaycolor")) == ("Bambu Lab PLA Matte Sakura & Co", "#E8AFCF")
    objects = model.findall(".//m:object", SPACES)
    assert {(one.get("pid"), one.get("pindex")) for one in objects} == {(material.get("id"), "0")} and material.get("id") not in [one.get("id") for one in objects]


def test_each_part_carries_its_own_filament_and_each_is_named_once(ask: Ask, maker: Maker) -> None:
    box, lid = box_and_lid()
    design = kept_in(maker, (box, lid, lid._replace(name="Second lid")))
    for part, name, value in ((None, "Leaf", "#3f8a3a"), ("Lid", "Lemon", "#f2d43a"), ("Second lid", "Lemon", "#f2d43a")):
        ask("/api/filaments/paint", {"design": design.id, "name": name, "hex": value, **({"part": part} if part else {})})
    model = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(ask(f"/api/designs/{design.id}/1.3mf")[1])).read("3D/3dmodel.model"))
    assert [one.get("displaycolor") for one in model.findall(".//m:base", SPACES)] == ["#3F8A3A", "#F2D43A"]
    assert [one.get("pindex") for one in model.findall(".//m:object", SPACES)] == ["0", "1", "1"]


def test_what_does_not_fit_lies_beside_the_bed() -> None:
    parts = tuple(Part(name, box_of((0, 0, 0), (200, 200, 5))) for name in ("One", "Two"))
    model = zipfile.ZipFile(io.BytesIO(save.three_mf(parts, "Two"))).read("3D/3dmodel.model").decode()
    assert 'transform="1 0 0 0 1 0 0 0 1 128.000 128.000 0"' in model and 'transform="1 0 0 0 1 0 0 0 1 424.000 128.000 0"' in model


def test_an_stl_for_each_part_together_or_alone(ask: Ask, maker: Maker) -> None:
    box, lid = box_and_lid()
    design = kept_in(maker, (box, lid, lid._replace(name="蓋"), lid._replace(name="lid!")), "Größe 1")
    status, packed = ask(f"/api/designs/{design.id}/1/parts.zip")
    archive = zipfile.ZipFile(io.BytesIO(packed))
    assert status == 200 and archive.namelist() == ["Grosse-1-v1-Box.stl", "Grosse-1-v1-Lid.stl", "Grosse-1-v1-part-3.stl", "Grosse-1-v1-part-4.stl"]
    status, alone = ask(f"/api/designs/{design.id}/1/parts/2.stl")
    assert status == 200 and alone == archive.read("Grosse-1-v1-Lid.stl")
    corners = np.array(read_stl_bytes(alone)[1])
    assert corners[..., 2].min() == 0 and corners[..., 2].max() == 7  # lying on its top
    assert ask(f"/api/designs/{design.id}/1/parts/5.stl")[0] == ask(f"/api/designs/{design.id}/1/parts/0.stl")[0] == 404
    assert len(read_stl_bytes(ask(f"/api/designs/{design.id}/1.stl")[1])[1]) == sum(len(part.triangles) for part in (box, lid, lid, lid))  # all of it, put together


# Kept, shown and opened again


def test_a_design_in_parts_is_kept_and_the_page_gets_what_it_needs(ask: Ask, maker: Maker, tmp_path: Path) -> None:
    design = kept_in(maker, box_and_lid())
    shown = ask(f"/api/designs/{design.id}/1")[1]["data"]
    assert [(part["name"], part["triangles"], part["size_mm"]) for part in shown["mesh"]["parts"]] == [("Box", 28, [40, 40, 30]), ("Lid", 28, [40, 40, 7])]
    assert sum(part["triangles"] for part in shown["mesh"]["parts"]) * 3 == len(shown["mesh"]["indices"])
    status, said = ask(f"/api/designs/{design.id}/1/parts")
    about = said["data"]
    assert status == 200 and about["bed"]["fits"] and about["parts"][0]["move"] == [0, 0, 0] and about["parts"][1]["opens"] == {"move": [0, 0, 30]}
    assert [row["id"] for row in about["together"]] == ["fit-1-2"]
    later = Maker(tmp_path / "designs", tmp_path / "settings").designs
    again = later.version(later.open(design.id), 1)
    assert named.of(again.parts, later.triangles(design, again)) == tuple(part._replace(triangles=[tuple(map(tuple, face)) for face in np.array(part.triangles, dtype=np.float32).tolist()]) for part in box_and_lid())


@pytest.mark.parametrize("damage", [[{"name": "Box"}], "Box", [{"name": "Box", "triangles": 5, "size_mm": [1, 1, 1]}] * 2, [7, 8], {"a": 1}, [{"name": name, "triangles": 28, "size_mm": [1, 1, float("nan")]} for name in ("Box", "Lid")]])
def test_when_its_parts_are_damaged_the_design_is_still_there_as_a_whole(ask: Ask, maker: Maker, damage: Any) -> None:
    design = kept_in(maker, box_and_lid())
    file = design.folder / "1" / "version.json"
    file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "parts": damage}), encoding="utf-8")
    assert ask(f"/api/designs/{design.id}/1")[1]["data"]["mesh"]["parts"] == []
    assert ask(f"/api/designs/{design.id}/1.3mf")[0] == 200 and ask("/api/check", {"design": design.id, "number": 1})[0] == 200


def test_the_ai_is_told_how_to_write_several_parts_and_what_came_of_it(maker: Maker) -> None:
    from open_maker.spot import Spot
    from open_maker.turn import Turn

    page = INSTRUCTIONS.read_text(encoding="utf-8")
    assert "At most twelve parts" not in page
    assert all(word in page for word in ("# Several parts", '"lies_on": "top"', '"opens": {"up": 40}', '"turn": 110', '"bends": {"round": [(0, 0, 60), (0, 1, 60)]', "# What moves right off the bed"))
    design = kept_in(maker, box_and_lid(0.1))
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Look at it", Spot((10, 10, 26), (20, 20, 26), "bottom"))
    assert "pulled apart" in turn.use("look", {}).text
    rows = json.loads(turn.use("check", {}).text)
    assert "Too tight" in of_a_kind(rows, "fit-1-2")["says"]
    assert "It is on the part “Lid”." in turn.pictures()[0][0]


def test_look_can_show_straight_on_orthographic_views_for_drawings(maker: Maker) -> None:
    from open_maker.turn import Turn

    page = INSTRUCTIONS.read_text(encoding="utf-8")
    assert "orthographic" in page and "technical drawing" in page

    single = kept_in(maker, [Part("Block", box_of((0, 0, 0), (40, 20, 10)), "bottom")])
    # Single-part design (no named parts list)
    single_file = single.folder / "1" / "version.json"
    single_file.write_text(json.dumps({**json.loads(single_file.read_text(encoding="utf-8")), "parts": []}), encoding="utf-8")
    turn_one = Turn(maker.engine, maker.designs, single, maker.plugins, "Check the drawing")
    usual = turn_one.use("look", {})
    ortho = turn_one.use("look", {"views": "orthographic"})
    assert not ortho.failed and ortho.picture is not None and ortho.picture.media_type == "image/png"
    assert "from straight above" in ortho.text and "from straight below" in ortho.text
    assert usual.picture is not None and ortho.picture.data != usual.picture.data

    bad = turn_one.use("look", {"views": "isometric"})
    assert bad.failed and "orthographic" in bad.text

    multi = kept_in(maker, box_and_lid(0.3))
    turn_multi = Turn(maker.engine, maker.designs, multi, maker.plugins, "Check the drawing")
    ortho_multi = turn_multi.use("look", {"views": "orthographic"})
    assert not ortho_multi.failed and ortho_multi.picture is not None and "from straight above" in ortho_multi.text


# With the locked box, so on a Mac


@draws
def test_a_program_with_two_parts_from_the_locked_box_to_its_files(ask: Ask, maker: Maker) -> None:
    design = maker.designs.new("Box")
    maker.designs.add(design, maker.engine.draw(BOTH), "First")
    status, said = ask("/api/resize", {"design": design.id, "number": 1, "sizes": {"width": 60}})
    assert status == 200 and [part["size_mm"] for part in said["data"]["version"]["mesh"]["parts"]] == [[60, 40, 30], [60, 40, 7]]
    assert {row["status"] for row in ask("/api/check", {"design": design.id, "number": 2})[1]["data"]["rows"]} == {"good"}
    status, said = ask("/api/program", {"design": design.id, "code": BOTH.replace('{"up": 30}', '{"sideways": 30}')})
    assert status == 422 and "opens has to be a direction" in said["error"]["message"]
    status, said = ask("/api/moving", {"design": design.id, "number": 1, "sizes": {"width": 70}})
    assert status == 200 and [(part["name"], part["size_mm"][0]) for part in said["data"]["mesh"]["parts"]] == [("Box", 70), ("Lid", 70)]
    step = ask(f"/api/designs/{design.id}/1.step")[1].decode()
    assert all(f"PRODUCT('Box-v1 {name}" in step for name in ("Box", "Lid")) and step.count("MANIFOLD_SOLID_BREP") == 2


def test_larger_set_keeps_every_piece_in_the_print_files(ask: Ask, maker: Maker) -> None:
    parts = tuple(Part(f"Tile {i}", box_of((i * 6, 0, 0), (i * 6 + 4, 3, 2))) for i in range(24))
    design = kept_in(maker, parts, "Tiles")
    status, packed = ask(f"/api/designs/{design.id}/1.3mf")
    assert status == 200
    model = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(packed)).read("3D/3dmodel.model"))
    objects = model.findall(".//m:object", SPACES)
    assert [one.get("name") for one in objects] == [part.name for part in parts]
    assert [item.get("objectid") for item in model.findall(".//m:item", SPACES)] == [one.get("id") for one in objects]
    status, packed = ask(f"/api/designs/{design.id}/1/parts.zip")
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        assert len(set(archive.namelist())) == 24
        for index, name in enumerate(archive.namelist(), 1):
            assert ask(f"/api/designs/{design.id}/1/parts/{index}.stl") == (200, archive.read(name))


@draws
def test_more_than_twelve_parts_keep_their_names_from_preview_to_download(ask: Ask, maker: Maker) -> None:
    code = """from build123d import *
PARAMS = {"count": {"value": 101, "min": 1, "max": 101, "step": 1, "label": "Tiles"}}

def build(p):
    tile = Box(4, 3, 2)
    return {f"Tile {i}": Pos(6 * (i % 11), 6 * (i // 11), 1) * tile for i in range(int(p["count"]))}
"""
    names = [f"Tile {i}" for i in range(101)]
    for count in (12, 13, 52, 101, 12):
        preview = maker.engine.rough(code, {"count": count})
        assert preview and [part["name"] for part in preview.parts] == names[:count]
    design = maker.designs.new("Tiles")
    maker.designs.add(design, maker.engine.draw(code), "First")
    version = maker.designs.version(maker.designs.open(design.id), 1)
    assert [part["name"] for part in version.parts] == names
    url = f"/api/designs/{design.id}/1"
    status, packed = ask(url + ".3mf")
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        model = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
    objects = model.findall(".//m:object", SPACES)
    assert [one.get("name") for one in objects] == names
    assert [item.get("objectid") for item in model.findall(".//m:item", SPACES)] == [one.get("id") for one in objects]
    status, packed = ask(url + "/parts.zip")
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        assert len(set(archive.namelist())) == len(names)
        assert ask(url + "/parts/101.stl") == (200, archive.read("Tiles-v1-Tile-100.stl"))
    status, step = ask(url + ".step")
    assert status == 200 and step.count(b"MANIFOLD_SOLID_BREP") == len(names)
