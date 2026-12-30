"""End-to-end Maker.say dispatch. The selected provider is always a local test double."""

from types import SimpleNamespace

import pytest
from conftest import TRAY
from test_verified_edit import draw, wired

from open_maker.engine.errors import MakerError
from open_maker.verified.intent import previous

pytestmark = wired


@pytest.fixture
def send(maker, monkeypatch):
    design = maker.designs.new("Local tray")
    maker.designs.add(design, draw(TRAY), "Tray")
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.engine, "draw", draw)
    monkeypatch.setattr(maker.engine, "why_not", lambda: "No background workers")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider selection"))
    monkeypatch.setattr(maker, "_not_used_up", lambda: pytest.fail("provider metering"))

    def say(message, **extra):
        return list(maker.say({"message": message, "design": design.id, "shown": design.shown, **extra}))

    return design, say


@pytest.mark.parametrize(
    ("flag", "message"), [("0", "/verify width 52 mm x"), ("1", "Please change the tray"), ("1", "/verifyX")]
)
def test_other_messages_preserve_selection(send, maker, monkeypatch, flag, message):
    design, say = send
    selected = (SimpleNamespace(id="chosen"), SimpleNamespace(model="local-double"))
    calls = []
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", flag)
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: selected)
    monkeypatch.setattr(maker, "_not_used_up", lambda: calls.append("checked"))
    monkeypatch.setattr(maker.ais, "work", lambda ai, how, turn: calls.append((ai, how, turn.message)))
    assert say(message)[-1][0] == "over"
    assert calls == ["checked", (*selected, message)]
    assert maker.designs.talk(design)[-1]["ai"] == "chosen"
    assert design.shown == 1 and not maker.turns


def test_local_question_success_history_and_stale(send, maker):
    design, say = send
    events = say("/verify wider")
    assert any(name == "questions" for name, _ in events)
    assert maker.designs.talk(design)[-1]["questions"] and design.shown == 1
    events = say("/verify width 52 mm x keep z")
    assert [name for name, _ in events].count("version") == 1
    assert design.shown == 2 and not maker.turns
    assert maker.designs.talk(design)[-1]["ai"] == "local"
    with pytest.raises(MakerError, match="Refresh"):
        say("/verify width 56 mm x", shown=1)
    assert design.shown == 2
    events = say("/verify width from 1 x")
    assert design.shown == 3
    stored = maker.designs.version(design, 3)
    assert stored.sizes["width"] == 40 and previous(design, stored)["source"] == "user from version 1"
    assert previous(design, stored)["protected"][0]["metric"] == "size_z"
    assert not maker.turns


def test_refusal_and_no_hidden_escalation(send, maker):
    design, say = send
    for line in ("/verify width 51 mm y", "/verify width 888 mm x"):
        events = say(line)
        assert not any(name == "version" for name, _ in events)
        assert any(name == "text" for name, _ in events)
        assert design.shown == 1 and not maker.turns
    for args in ({"files": ["x"]}, {"spot": {"x": 1}}, {"design": None}):
        with pytest.raises(MakerError, match="local saved"):
            say("/verify width 56 mm x", **args)
