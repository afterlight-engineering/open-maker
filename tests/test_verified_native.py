"""Run the opt-in path with the real sandbox, temporary designs and no provider."""

import pytest
from conftest import TRAY, draws
from test_verified_edit import wired
from verified_cases import BRACKET, CASE, sections_for

from open_maker.edits import Edit
from open_maker.engine.errors import MakerError
from open_maker.turn import Turn
from open_maker.verified.edit import Rejected, capture, edit
from open_maker.verified.intent import Request, previous
from open_maker.verified.sections import opening

pytestmark = [wired, draws]


def test_chat_with_scale_and_repeated_target(maker, monkeypatch):
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("No provider"))
    store = maker.designs
    design = store.new("Scaled tray")
    scale = (Edit(1, "scale", {"percent": 150}),)
    store.add(design, maker.engine.draw(TRAY, edits=scale), "Seed")

    def send(line):
        return list(maker.say({"message": line, "design": design.id, "shown": design.shown}))

    assert not any(event == "version" for event, _ in send("/verify width 75 mm x"))
    assert design.shown == 1
    assert any(event == "version" for event, _ in send("/verify fit width 75 mm x keep z"))
    saved = store.version(design, 2)
    assert saved.edits == scale and saved.sizes["width"] == 50
    assert previous(design, saved)["assumed"][0]["observed_mm"] == 112.5
    assert previous(design, saved)["protected"][0]["min"] == 15
    assert not any(event == "version" for event, _ in send("/verify high 12 mm z"))
    assert design.shown == 2


def test_controlled_bore_with_locks_and_turn_protection(maker, engine, monkeypatch):
    requirements = pytest.importorskip("open_maker.engine.requirements")
    if not hasattr(requirements, "OPENING"):
        pytest.skip("needs core vertical path metric")
    store = maker.designs
    design = store.new("Bore")
    store.add(design, engine.draw(BRACKET), "Seed")
    store.size_lock(design, 1, "width", True)
    turn = Turn(engine, store, design, maker.plugins, "Enlarge the opening")
    assert not turn.use("check", {"requirements": [{"metric": "size_x", "min": 44, "max": 44}], "protect": True}).failed
    with pytest.raises(MakerError, match="locked"):
        edit(turn, capture(turn), Request({"width": 46}, [{"metric": "size_x", "min": 46}]))
    checks = [{"metric": "clear_diameter_z", "x": 0, "y": 0, "min": 7.94, "max": 8.01}, *opening("x", 0.033, 0.73, 0, 8, 0.05)]
    saved = edit(turn, capture(turn), Request({"radius": 4}, checks))
    assert saved.sizes == {"width": 44, "radius": 4} and design.locked == ("width",)
    assert not previous(design, saved)["protected"]
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("No provider"))
    events = list(maker.say({"message": "/verify radius 3 mm clear-z 0 0 5.94 6.01", "design": design.id, "shown": 2}))
    assert any(name == "text" and "Clear vertical diameter" in data["piece"] for name, data in events)
    assert design.shown == 3


def test_enclosure_shift_or_gap_never_published(maker, engine):
    store = maker.designs
    design = store.new("Case")
    seed = store.add(design, engine.draw(CASE), "Seed")
    turn = Turn(engine, store, design, maker.plugins, "Widen the case")
    proof = [{"metric": "size_x", "part": "Base", "min": 72, "max": 72}, *sections_for("enclosure")]
    for change in ({"pitch": 32}, {"gap": 0}, {"port": 5}):
        with pytest.raises(Rejected):
            edit(turn, capture(turn), Request({"width": 72, **change}, proof))
        assert design.shown == 1 and not (design.folder / "2").exists()
    assert store.version(design, 1) == seed
