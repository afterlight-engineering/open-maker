"""A short answer cannot carry a stale or untrusted question into another edit."""

import pytest
from conftest import TRAY
from test_verified_edit import draw, wired


@wired
def test_reply_scoped_to_question_and_version(maker, monkeypatch):
    store = maker.designs
    design = store.new("Local")
    store.add(design, draw(TRAY), "Seed")
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.engine, "draw", draw)
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider"))

    def send(text):
        return dict(maker.say({"design": design.id, "shown": design.shown, "message": "/verify " + text}))

    assert "questions" in send("Make it wider")
    store.add(design, draw(TRAY), "Manual")
    assert "questions" in send("52 mm")
    assert "questions" in send("Make it wider")
    assert "version" in send("52 mm")
    assert store.version(design, 3).sizes["width"] == 52
    assert "questions" in send("53 mm")
    assert design.shown == 3
