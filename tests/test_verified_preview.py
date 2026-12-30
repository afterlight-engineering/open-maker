"""UI capability, stale client and no-save dispatch via a private loopback test server."""

import pytest
from conftest import TRAY, draws, events
from test_verified_edit import wired

pytestmark = [wired, draws]


def test_local_ui_preview_and_apply(ask, maker, monkeypatch):
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider"))
    monkeypatch.setattr(maker, "_not_used_up", lambda: pytest.fail("metering"))
    store = maker.designs
    design = store.new("Example")
    seed = store.add(design, maker.engine.draw(TRAY), "Start")
    assert ask("/api/health")[1]["data"]["verifiedEdits"] is True

    def send(line):
        code, stream = ask("/api/say", {"message": "/verify " + line, "design": design.id, "shown": 1, "verifiedEdit": True})
        assert code == 200
        seen = events(stream)
        assert seen[-1][0] == "over" and "trouble" not in dict(seen)
        return dict(seen)

    assert "questions" not in send("preview make it wider")
    assert "questions" in send("50 mm")
    note = send("preview widen to 51 mm")["text"]["piece"]
    assert "not saved" in note and "Measured X 51 mm" in note and "1 mesh check." in note
    assert "version" not in send("preview widen to 200 mm")
    assert design.shown == 1 and not (design.folder / "2").exists()
    assert store.version(design, 1) == seed
    assert "version" in send("widen to 51 mm")
    assert design.shown == 2 and store.version(design, 2).sizes["width"] == 51


def test_disabled_or_malformed_local_marker(ask, maker, monkeypatch):
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider"))
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "0")
    assert "verifiedEdits" not in ask("/api/health")[1]["data"]
    assert ask("/api/say", {"message": "/verify widen to 51 mm", "verifiedEdit": True})[0] == 409
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    assert ask("/api/say", {"message": "widen to 51 mm", "verifiedEdit": True})[0] == 409
    assert ask("/api/say", {"message": "/verify widen to 51 mm", "verifiedEdit": 1})[0] == 409
