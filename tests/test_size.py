"""Every design has a slider called Size, which makes all of it larger or smaller. Whatever comes out of the design has that size."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

import pytest
from conftest import TRAY, Ask, draws
from test_unsaved import ARM, on_the_disk

from open_maker.designs import Design, Version
from open_maker.edits import LIMITS, for_the_ai, kept, listed, percent, why
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import size_mm
from open_maker.engine.native import Native
from open_maker.engine.stl import read_stl_bytes
from open_maker.parts import named
from open_maker.parts import turn as parts
from open_maker.scene import says
from open_maker.server import Maker
from open_maker.spot import Spot
from open_maker.turn import Turn


def at(percent: Any) -> list[dict[str, Any]]:
    """As the page sends it."""

    return [{"id": 1, "kind": "scale", "part": "", "at": [0, 0, 0], "normal": [0, 0, 1], "face": [], "numbers": {"percent": percent}, "word": ""}] if percent != 100 else []


ODD: list[Any] = [at(4.9), at(2001), at(-100), at(0), at(True), at("150"), at(None), at(float("nan")), at(10**400), at([150]), at(150) * 2, [{**at(150)[0], "kind": "hole"}], [{**at(150)[0], "kind": ["scale"]}], [{**at(150)[0], "id": 0}], [{**at(150)[0], "numbers": {"percent": 150, "x": 1}}], [{"kind": "scale"}], ["x"], "150", 150, {}, None]


def test_an_odd_size_is_refused_from_the_page_and_left_out_of_a_file() -> None:
    for odd in ODD:
        with pytest.raises(MakerError) as refused:
            listed(odd)
        assert refused.value.status == 422
        assert percent(kept(odd)) in (100, 150) and (percent(kept(odd)) == 100 or odd == at(150) * 2)
    for good in (5, 66.67, 150, 2000):
        assert percent(listed(at(good))) == percent(kept(at(good))) == good
    assert listed([]) == kept([]) == [] == listed([{**at(150)[0], "numbers": {"percent": 100}}])  # as its program draws it, there is nothing to say


def test_the_page_knows_the_same_limits() -> None:
    page = json.loads((Path(__file__).parents[1] / "web/src/byhand/limits.json").read_text(encoding="utf-8"))
    assert page == {kind: {name: [limit.low, limit.high] for name, limit in limits.items()} for kind, limits in LIMITS.items()}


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


def saved(ask: Ask, maker: Maker, design: Design, percent: float, **sizes: float) -> Version:
    status, said = ask("/api/resize", {"design": design.id, "number": design.shown, "sizes": sizes, "edits": at(percent)})
    assert status == 200, said
    return maker.designs.version(design, design.shown)


def spans(points: list[tuple[float, ...]]) -> list[float]:
    return [round(max(axis) - min(axis), 3) for axis in zip(*points, strict=True)]


@draws
def test_every_file_is_as_large_as_it_says(ask: Ask, maker: Maker, tray: Design) -> None:
    """40 × 20 × 10 at 150 % is 60 × 30 × 15, in what one prints and in what one takes into another program."""

    version = saved(ask, maker, tray, 150)
    assert version.size_mm == [60, 30, 15] and version.sizes == {"width": 40, "high": 10} and version.why == "Size 100 to 150 %"
    address = f"/api/designs/{tray.id}/2"
    assert spans([point for face in read_stl_bytes(ask(f"{address}.stl")[1])[1] for point in face]) == [60, 30, 15]
    with zipfile.ZipFile(io.BytesIO(ask(f"{address}.3mf")[1])) as file:
        model = file.read("3D/3dmodel.model").decode()
    assert spans([tuple(map(float, point)) for point in re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', model)]) == [60, 30, 15]
    exact = ask(f"{address}.step")[1].decode()
    corners = re.findall(r"VERTEX_POINT\('',(#\d+)\)", exact)
    places = dict(re.findall(r"(#\d+) = CARTESIAN_POINT\('',\(([^)]+)\)\)", exact))
    assert spans([tuple(map(float, places[one].split(","))) for one in corners]) == [60, 30, 15]


@draws
def test_the_joints_and_the_way_that_a_lid_opens_grow_along(ask: Ask, maker: Maker, arm: Design) -> None:
    """The arm turns about an axis 30 mm behind the middle. At 150 % that is 45 mm, and the angles are the same."""

    before, larger = maker.designs.version(arm, 1), saved(ask, maker, arm, 150)
    was, now = before.parts[1]["bends"], larger.parts[1]["bends"]
    assert now == {**was, "round": [[0, 45, 0], [0, 46.5, 0]]}
    # Both bent up to their end: a joint that turned about the old axis would take the arm somewhere else.
    bent = [ask("/api/resize", {"design": arm.id, "number": number, "sizes": {}, "bent": {"Arm": 80}})[1]["data"]["version"]["number"] for number in (1, 2)]
    stood, stands = (size_mm(read_stl_bytes(parts.stands(maker.designs, arm, maker.designs.version(arm, number)))[1]) for number in bent)
    assert stands == pytest.approx([1.5 * side for side in stood], abs=0.01)
    lid = '"B": {"shape": Pos(0, 0, 20) * Box(40, 20, 4), "opens": %s}}'
    box = TRAY.replace('return Box(p["width"], 20, p["high"])', 'return {"A": Box(p["width"], 20, p["high"]), ' + lid)
    slides = maker.engine.draw(box % '{"up": 30}', edits=listed(at(200))).parts[1]
    assert slides.opens == {"to": "up", "by": 60} and size_mm(slides.triangles) == [80, 40, 8]
    hinged = maker.engine.draw(box % '{"turn": 110, "round": [(0, 10, 18), (1, 10, 18)]}', edits=listed(at(50))).parts[1]
    assert hinged.opens == {"turn": 110, "round": [[0, 5, 9], [0.5, 5, 9]]}


@pytest.mark.parametrize(("scale", "limit"), [(5, 50), (62.5, 625), (100, 1000), (200, 2000), (2000, 20000)])
def test_only_valid_travel_is_restored_from_a_saved_version(scale: float, limit: float) -> None:
    edits = kept(at(scale))
    block = {"name": "A", "triangles": 12, "size_mm": [10, 10, 10]}
    slide = {**block, "name": "B", "opens": {"to": "up", "by": limit}}
    assert named.again([block, slide], edits)[1]["opens"] == slide["opens"]
    for invalid in (limit + 0.01, True, 0, -1):
        assert not named.again([block, {**slide, "opens": {"to": "up", "by": invalid}}], edits)


@draws
def test_a_slide_scales_once_in_preview_and_after_reopening(ask: Ask, maker: Maker) -> None:
    code = TRAY.replace('return Box(p["width"], 20, p["high"])',
                        'return {"A": Box(p["width"], 20, p["high"]), "B": {"shape": Pos(0, 0, 20) * Box(40, 20, 4), "opens": {"front": 600}}}')
    design = maker.designs.new("Drawer")
    maker.designs.add(design, maker.engine.draw(code), "First")
    for scale, travel in ((200, 1200), (100, 600), (62.5, 375)):
        version = saved(ask, maker, design, scale)
        assert version.parts[1]["opens"] == {"to": "front", "by": travel}
        address = f"/api/designs/{design.id}/{version.number}"
        assert ask(address + "/parts")[1]["data"]["parts"][1]["opens"] == {"move": [0, -travel, 0]}
        if scale == 200:
            preview = maker.engine.rough(code, {"width": 50}, edits=version.edits)
            assert preview is not None and preview.parts[1]["opens"] == version.parts[1]["opens"]
    assert maker.designs.version(design, 2).parts[1]["opens"]["by"] == 1200


@draws
def test_scaling_cannot_make_an_invalid_slide_valid(engine: Native) -> None:
    code = TRAY.replace('return Box(p["width"], 20, p["high"])',
                        'return {"A": Box(10, 10, 10), "B": {"shape": Pos(0, 0, 20) * Box(10, 10, 4), "opens": {"up": 1001}}}')
    with pytest.raises(MakerError, match="opens"):
        engine.draw(code, edits=listed(at(5)))


@draws
def test_an_older_version_opens_as_its_program_drew_it(ask: Ask, maker: Maker, tray: Design) -> None:
    about = tray.folder / "1" / "version.json"
    said = json.loads(about.read_text(encoding="utf-8"))
    assert "edits" not in said  # so an older Open Maker finds what it knows
    assert ask(f"/api/designs/{tray.id}")[1]["data"]["version"]["edits"] == []
    for odd in (at(9e9), at("x"), "150", {"percent": 150}):
        about.write_text(json.dumps({**said, "edits": odd}), encoding="utf-8")
        shown = ask(f"/api/designs/{tray.id}")[1]["data"]["version"]
        assert shown["edits"] == [] and shown["size_mm"] == [40, 20, 10] and shown["ours"]
    file = tray.folder / "design.json"
    for odd in (at(9e9), "x"):
        file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "unsaved": {"1": {"sizes": {}, "bent": {}, "edits": odd}}}), encoding="utf-8")
        assert "unsaved" not in on_the_disk(maker, tray)


@draws
def test_it_waits_beside_the_version_until_somebody_saves(ask: Ask, maker: Maker, tray: Design) -> None:
    given = {"design": tray.id, "number": 1, "sizes": {}}
    assert ask("/api/unsaved", {**given, "edits": at(150)})[0] == 200
    said = on_the_disk(maker, tray)
    assert said["unsaved"] == {"1": {"sizes": {}, "bent": {}, "edits": at(150)}} and len(said["versions"]) == 1
    looked = ask("/api/moving", {**given, "fine": True, "edits": at(150)})[1]["data"]
    assert looked["size_mm"] == [60, 30, 15]
    for path in ("/api/unsaved", "/api/resize", "/api/moving"):
        for odd in ODD[:6]:
            assert ask(path, {**given, "edits": json.loads(json.dumps(odd))})[0] == 422
    assert len(tray.versions) == 1
    # Whoever takes a copy takes what was on the screen.
    copy = maker.designs.open(ask("/api/designs/duplicate", {"design": tray.id})[1]["data"]["design"])
    assert maker.designs.version(copy, copy.shown).size_mm == [60, 30, 15]
    assert "unsaved" not in on_the_disk(maker, tray) and tray.shown == 2
    # Another slider goes on from there, and Size goes back.
    assert ask("/api/moving", {"design": tray.id, "number": 2, "sizes": {"width": 60}})[1]["data"]["size_mm"] == [90, 30, 15]
    assert saved(ask, maker, tray, 150, width=60).why == "Width 40 to 60"
    back = saved(ask, maker, tray, 100)
    assert back.why == "Size 150 to 100 %" and back.size_mm == [60, 20, 10] and back.edits == ()


@draws
def test_what_is_looked_at_is_what_will_be_printed(ask: Ask, maker: Maker, tray: Design) -> None:
    """Too large for the printer, or so small that two pieces print as one."""

    def says(design: Design, row: str) -> tuple[str, str]:
        return next((one["status"], one["says"]) for one in ask("/api/check", {"design": design.id, "number": design.shown})[1]["data"]["rows"] if one["id"] == row)

    assert says(tray, "fits")[0] == "good"
    saved(ask, maker, tray, 1000)
    assert says(tray, "fits")[0] == "look" and "400 × 200 × 100" in says(tray, "fits")[1]
    pair = maker.designs.new("A pair")
    maker.designs.add(pair, maker.engine.draw(TRAY.replace('return Box(p["width"], 20, p["high"])', "return Box(20, 20, 10) + Pos(20.4, 0, 0) * Box(20, 20, 10)")), "First")
    assert says(pair, "pieces")[0] == "good" and "0.4" in says(pair, "pieces")[1]
    saved(ask, maker, pair, 50)
    assert says(pair, "pieces")[0] == "look" and "0.2" in says(pair, "pieces")[1]


@draws
def test_the_ai_hears_of_it_and_does_not_undo_it(ask: Ask, maker: Maker, tray: Design) -> None:
    quiet = Turn(maker.engine, maker.designs, tray, maker.plugins, "Hello").context(whole=True)
    assert "Size is" not in quiet
    saved(ask, maker, tray, 150)
    turn = Turn(maker.engine, maker.designs, tray, maker.plugins, "Rounder", Spot((15, -15, 0), (30, 15, 7.5), "right"))
    assert "Size is at 150 %" in turn.context(whole=False) and "1.5 times as large" in turn.context(whole=False)
    assert "x from 10 to 20, y from -10 to 10, z from 0 to 5" in turn.pictures()[0][0]  # where its program has to look
    said = json.loads(turn.use("draw", {"title": "Tray", "program": TRAY.replace("20, p", "30, p"), "change": "Deeper", "colour": "Teal"}).text)
    assert said["size_mm"] == [60, 45, 15] and "150 %" in said["whole"]
    said = json.loads(turn.use("resize", {"sizes": {"width": 20}}).text)
    assert said["size_mm"] == [30, 45, 15] and maker.designs.version(tray, 4).edits == tuple(listed(at(150)))
    copy = maker.brought.post("/api/files/design", {"design": tray.id})["file"]["id"]  # taken along into another design
    assert "all of it at 150 % of what its program draws" in maker.brought.check([copy])[0].more


@draws
def test_a_drawing_while_a_slider_moves_has_it_too(engine: Native) -> None:
    assert size_mm(engine.rough(TRAY, {"width": 41}, edits=listed(at(200))).triangles) == [82, 40, 20]
    box = engine._live._box
    assert size_mm(engine.rough(TRAY, {"width": 42}, edits=listed(at(200))).triangles) == [84, 40, 20]
    assert engine._live._box is box
    assert size_mm(engine.rough(TRAY, {"width": 42}).triangles) == [42, 20, 10]


@draws
def test_an_effect_in_a_scene_stays_where_it_belongs(ask: Ask, maker: Maker, tray: Design) -> None:
    """An AI says places in the millimetres of its program, and the page shows the design as large as it is."""

    maker.designs.keep_scene(tray, says.held({"says": "It smokes", "effects": [{"kind": "smoke", "at": [{"x": 0, "y": 5, "z": 10}], "size": 40}]}, maker.designs.version(tray, 1))[0])
    saved(ask, maker, tray, 200)
    one = ask("/api/in-use/scene", {"design": tray.id})[1]["data"]["scene"]["effects"][0]
    assert one["at"] == [[0, 10, 20]] and one["size"] == 80


def test_what_it_is_called() -> None:
    some, more = listed(at(150)), listed(at(62.5))
    assert why([], some) == ["Size 100 to 150 %"] and why(some, more) == ["Size 150 to 62.5 %"] and why(some, some) == []
    assert for_the_ai([]) == "" and "0.625 times as large" in for_the_ai(more)


@draws
def test_a_lighter_rebuild_keeps_the_size_slider(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.engine.box import Box

    design = maker.designs.new("Tray")
    maker.designs.add(design, maker.engine.draw(TRAY, edits=listed(at(150))), "Scaled")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Wider tray")
    monkeypatch.setattr(Box, "_memory", lambda _: 1700 * 1024**2)
    heavy = json.loads(turn.use("resize", {"sizes": {"width": 60}}).text)
    assert heavy["size_mm"][0] == 90 and "optimise" in heavy
    monkeypatch.setattr(Box, "_memory", lambda _: 800 * 1024**2)
    saved = json.loads(turn.use("draw", {"program": TRAY + "\n", "optimise": heavy["version"]}).text)
    assert saved["size_mm"][0] == 90 and saved["sizes"]["width"] == 60
    assert percent(maker.designs.version(design, saved["version"]).edits) == 150
