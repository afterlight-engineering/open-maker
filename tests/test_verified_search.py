"""An incomplete search may not publish the best result so far."""

import pytest
from conftest import TRAY
from test_verified_edit import draw, wired

from open_maker.engine.errors import MakerError
from open_maker.turn import Turn
from open_maker.verified import search
from open_maker.verified.edit import capture, edit
from open_maker.verified.intent import previous

pytestmark = wired


@pytest.fixture
def run(maker):
    design = maker.designs.new("Trials")
    first = maker.designs.add(design, draw(TRAY), "Seed")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Trial")

    def apply(words):
        request = search.plan(words, first, maker.designs.triangles(design, first))
        return edit(turn, capture(turn), request)

    return design, apply


@pytest.mark.parametrize("mode", ["third", "stop", "lock", "invalid", "duplicate", "already", "winner"])
def test_complete_or_nothing(run, maker, monkeypatch, mode):
    design, apply = run
    tried = []

    def evaluate(program, sizes, stopped, edits):
        tried.append(sizes["width"])
        if len(tried) == 3 and mode == "third":
            raise MakerError(422, "miss", "Cannot build")
        if len(tried) == 2 and mode == "stop":
            maker.designs.change(design, 1, {"width": 51}, {})
        return draw(program, sizes, stopped, edits)

    monkeypatch.setattr(maker.engine, "draw", evaluate)
    if mode == "lock":
        maker.designs.size_lock(design, 1, "width", True)
    choices = {"invalid": "48, 90", "duplicate": "48, 48", "already": "40, 50"}.get(mode, "50, 48, 52")
    text = f"Minimize volume at widths {choices} mm"
    if mode == "winner":
        saved = apply(text)
        assert saved.sizes["width"] == 48 and design.shown == 2 and tried == [50, 48, 52]
        history = previous(design, saved)["requested"]["volume_trials"]
        assert [x["volume_mm3"] for x in history] == pytest.approx([10000, 9600, 10400])
    else:
        with pytest.raises((ValueError, MakerError)):
            apply(text)
        assert len(tried) == {"third": 3, "stop": 2, "already": 2}.get(mode, 0)
        assert design.shown == 1 and not (design.folder / "2").exists()
