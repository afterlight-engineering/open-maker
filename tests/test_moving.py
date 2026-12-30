"""The design moves while somebody moves a slider."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import types
from pathlib import Path

import pytest
from conftest import TRAY, Ask, draws, needs_links

from open_maker.engine import MEMORY_BYTES, Rough
from open_maker.engine.box import Box
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import size_mm
from open_maker.engine.live import Live, better_anew
from open_maker.engine.native import Native
from open_maker.moving import a_little_more, slopes
from open_maker.ours import KINDS, read_list
from open_maker.server import Maker


def test_moving_measures_indexed_corners_with_the_same_precision() -> None:
    from open_maker.moving import _shown
    from open_maker.parts import named

    a, b, c, d = (-1.123456, 2.0, 0.0), (3.0, -4.0, 0.0), (0.0, 0.0, -2.0), (0.0, 1.0, 5.123456)
    triangles = [(a, b, c), (a, c, d)]
    pair = named.kept([named.Part("Side", triangles[:1]), named.Part("Top", triangles[1:])])
    for parts in [[], pair]:
        mesh = named.mesh(triangles, parts)
        assert _shown(mesh) == {"mesh": mesh, "size_mm": size_mm(triangles)}
    with pytest.raises(ValueError, match="empty mesh"):
        _shown(named.mesh([], []))


@draws
def test_a_slider_draws_again_in_the_same_box_and_another_program_gets_its_own(engine: Native) -> None:
    live = engine._live
    assert size_mm(engine.rough(TRAY, {"width": 41}).triangles) == [41, 20, 10]
    box = live._box
    assert size_mm(engine.rough(TRAY, {"width": 55, "high": 12}).triangles) == [55, 20, 12]
    assert live._box is box and box.waits
    other = TRAY.replace("Box(", "Cylinder(5, 9) + Box(")
    assert size_mm(engine.rough(other, {"width": 44}).triangles) == [44, 20, 10]
    assert live._box is not box and not box.waits and not box.root.exists()


@draws
def test_a_size_that_cannot_be_drawn_says_so_and_the_next_one_can(engine: Native) -> None:
    code = TRAY.replace("    return Box", '    assert p["width"] < 50\n    return Box')
    with pytest.raises(MakerError, match="could not draw this"):
        engine.rough(code, {"width": 60})
    assert size_mm(engine.rough(code, {"width": 45}).triangles) == [45, 20, 10]
    with pytest.raises(MakerError, match="Check the highlighted"):
        engine.rough(code, {"width": 900})


@draws
def test_a_box_that_used_up_its_share_is_replaced(engine: Native) -> None:
    engine.rough(TRAY, {"width": 41})
    engine._live._box._process.kill()
    engine._live._box._process.wait()
    assert size_mm(engine.rough(TRAY, {"width": 42}).triangles) == [42, 20, 10]


@needs_links
@draws
def test_nothing_is_written_into_a_box_once_a_program_was_at_work_in_it(tmp_path: Path) -> None:
    """It could have put a link there that leads to a file of yours."""

    yours = tmp_path / "yours.txt"
    yours.write_text("mine", encoding="utf-8")
    with Box() as opened:
        assert opened.rough(TRAY, {"width": 40.0, "high": 10.0})["ok"]
        held = opened._request.read_text(encoding="utf-8")
        opened._request.unlink()
        opened._request.symlink_to(yours)
        opened.rough(TRAY, {"width": 50.0, "high": 10.0})
        with pytest.raises(ValueError, match="one program"):
            opened.rough(TRAY + "\n", {"width": 50.0, "high": 10.0})
        assert yours.read_text(encoding="utf-8") == "mine" and "Box(" in held


class SlowBox:
    """Draws only when it is told to, and says what it was asked for."""

    def __init__(self) -> None:
        self.drawn: list[float] = []
        self.peak_bytes = 0
        self.began, self.go = threading.Event(), threading.Event()
        self.waits, self.drew, self.stl = True, False, Path("nowhere.stl")
        self.direct = False

    def load(self) -> None:
        pass

    def close(self) -> None:
        self.waits = False

    def rough(self, _code: str, sizes: dict[str, float], stopped) -> dict[str, bool]:  # noqa: ANN001
        self.began.set()
        while not self.go.wait(0.01):
            if stopped():
                raise MakerError(409, "stopped", "You stopped this.")
        self.drawn.append(sizes["width"])
        self.drew = True
        return {"ok": True}


@pytest.fixture
def slow(monkeypatch: pytest.MonkeyPatch) -> tuple[Live, list[SlowBox]]:
    boxes = [SlowBox(), SlowBox()]
    waiting = list(boxes)
    monkeypatch.setattr("open_maker.engine.live._corners", lambda _stl: ["a shape"])
    return Live(types.SimpleNamespace(take=lambda: waiting.pop(0), soon=lambda: None, at_work=False)), boxes


def ask_for(live: Live, *widths: float) -> tuple[list[threading.Thread], dict[float, object]]:
    said: dict[float, object] = {}
    threads = []
    for at, width in enumerate(widths):
        threads.append(threading.Thread(target=lambda at=at, width=width: said.update({width: live.draw("a", {"width": width}, lambda: at < len(threads) - 1)})))
        threads[-1].start()
        time.sleep(0.05)
    return threads, said


def test_heavy_preview_keeps_its_result_but_leaves_room_for_the_next_draw(slow: tuple[Live, list[SlowBox]]) -> None:
    live, (first, second) = slow
    first.go.set()
    second.go.set()
    try:
        first.peak_bytes = MEMORY_BYTES // 2 - 1
        for width in (41, 42):
            assert live.draw("a", {"width": width}, lambda: False) == Rough(["a shape"])
        first.peak_bytes += 1
        assert live.draw("a", {"width": 43}, lambda: False) == Rough(["a shape"])
        assert first.drawn == [41, 42] and not first.waits
        assert second.drawn == [43]
    finally:
        live.close()


def test_only_the_last_size_counts(slow: tuple[Live, list[SlowBox]]) -> None:
    live, (box, _) = slow
    threads, said = ask_for(live, 41, 42, 43, 44)
    box.go.set()
    for one in threads:
        one.join(5)
    assert box.drawn == [41, 44] and said == {41: Rough(["a shape"]), 42: None, 43: None, 44: Rough(["a shape"])}
    live.close()


def test_obsolete_preview_yields_to_a_final_build(slow: tuple[Live, list[SlowBox]]) -> None:
    live, (box, other) = slow
    released = threading.Event()
    said = []
    thread = threading.Thread(target=lambda: said.append(live.draw("a", {"width": 41}, released.is_set)))
    try:
        thread.start()
        assert box.began.wait(2)
        live._boxes.at_work = True
        released.set()
        thread.join(1)
        assert said == [None]
        assert not box.waits and not box.drawn
        # Independent new requests must still draw, even if another final is active.
        other.go.set()
        assert live.draw("a", {"width": 42}, lambda: False) == Rough(["a shape"])
    finally:
        box.go.set()
        thread.join(5)
        live.close()


def test_what_takes_long_is_given_up_for_a_newer_size(slow: tuple[Live, list[SlowBox]]) -> None:
    live, (first, second) = slow
    first.go.set()
    live.draw("a", {"width": 40}, lambda: False)
    first.go.clear()
    live._took = 60.0
    second.go.set()
    threads, said = ask_for(live, 41, 42)
    for one in threads:
        one.join(5)
    assert said == {41: None, 42: Rough(["a shape"])} and not first.waits and second.drawn == [42]
    live.close()


def test_what_is_nearly_done_is_not_given_up() -> None:
    assert better_anew(3.5, None) and not better_anew(1, None)
    assert better_anew(1, 8) and not better_anew(7, 8) and better_anew(12, 8)


@draws
def test_the_page_gets_the_shape_of_the_moment_and_no_version_comes_of_it(ask: Ask, maker: Maker) -> None:
    design = maker.designs.new("Tray")
    maker.designs.add(design, maker.engine.draw(TRAY), "First")
    status, said = ask("/api/moving", {"design": design.id, "number": 1, "sizes": {"width": 60}})
    assert status == 200 and said["data"]["size_mm"] == [60, 20, 10] and len(said["data"]["mesh"]["indices"]) == 36
    assert [one["number"] for one in maker.designs.open(design.id).versions] == [1]
    assert ask("/api/moving", {"design": design.id, "number": 1, "sizes": {"depth": 60}})[0] == 422
    about = design.folder / "1" / "version.json"
    about.write_text(about.read_text(encoding="utf-8").replace('"mark": "', '"mark": "0'), encoding="utf-8")
    assert ask("/api/moving", {"design": design.id, "number": 1, "sizes": {"width": 61}})[0] == 403  # somebody else's program


@draws
def test_it_is_measured_how_each_size_moves_a_design(engine: Native) -> None:
    drawn = engine.draw(TRAY)
    assert slopes(engine, TRAY, drawn.schema, drawn.sizes) == {"width": [1.0, 0.0, 0.0], "high": [0.0, 0.0, 1.0]}
    at_its_end = {**drawn.sizes, "width": 80.0}
    assert a_little_more(drawn.schema["width"], 80.0) == 74.0 and slopes(engine, TRAY, drawn.schema, at_its_end)["width"] == [1.0, 0.0, 0.0]


@draws
def test_a_design_of_ours_is_known_to_move_until_somebody_changes_its_program(ask: Ask, maker: Maker) -> None:
    files = {**dict.fromkeys(KINDS, "0" * 64), "program": hashlib.sha256(TRAY.encode()).hexdigest()}
    says = {"width": [1, 0, 0], "high": [0, 0, 1], "nonsense": [1, 2], "worse": ["1", 0, 0]}
    maker.ours._list = read_list(json.dumps({"format": 1, "designs": [{"name": "tray", "files": files, "moves": says}]}).encode())
    design = maker.designs.new("Tray")
    for code, known in ((TRAY, {"width": [1, 0, 0], "high": [0, 0, 1]}), (TRAY + "\n# mine\n", {})):
        version = maker.designs.add(design, maker.engine.draw(code), "First")
        assert ask("/api/moves", {"design": design.id, "number": version.number})[1]["data"] == {"slopes": known}


def test_superseded_assembly_preview_skips_indexing(monkeypatch: pytest.MonkeyPatch, maker: Maker) -> None:
    from unittest.mock import Mock

    moving = maker.moving
    version = Mock(ours=True, code=TRAY, sizes={"width": 40}, edits=())
    monkeypatch.setattr(maker.designs, "open", Mock())
    monkeypatch.setattr(maker.designs, "version", Mock(return_value=version))

    def finish_late(*args: object) -> Rough:
        moving._asked += 1
        return Rough([((0, 0, 0), (1, 0, 0), (0, 1, 0))])

    monkeypatch.setattr(maker.engine, "rough", finish_late)
    assert moving.draw({"sizes": {"width": 41}}) == {"mesh": None}
