"""Only the person can pin a size. Moving that slider by hand still works."""

from __future__ import annotations

import pytest
from conftest import TRAY, draws

from open_maker.engine.errors import MakerError
from open_maker.server import Maker
from open_maker.turn import Turn


@draws
def test_pins_survive_reopen_and_ai_changes_without_taking_away_manual_control(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Change the tray")
    assert not turn.use("draw", {"program": TRAY}).failed
    pin = {"design": design.id, "number": 1, "name": "width", "locked": True}
    assert maker.post("/api/size-lock", pin)["design"]["locked"] == ["width"]
    assert maker.designs._load(design.id, design.folder).describe()["locked"] == ["width"]
    assert "locked" in turn.context(whole=True).lower()
    maker.post("/api/resize", {"design": design.id, "number": 1, "sizes": {"width": 52}})
    assert design.shown == 2
    with pytest.raises(MakerError, match="version"):
        maker.post("/api/size-lock", {**pin, "locked": False})
    assert turn.use("resize", {"sizes": {"width": 60}}).failed
    assert turn.use("draw", {"program": TRAY.replace("width", "length")}).failed
    assert design.shown == 2
    assert not turn.use("draw", {"program": TRAY.replace('"value": 40', '"value": 42')}).failed
    assert maker.designs.version(design, 3).sizes["width"] == 52
    assert not turn.use("resize", {"sizes": {"high": 20}}).failed
    assert maker.designs.version(design, 4).sizes == {"high": 20, "width": 52}
    assert turn.use("draw", {"program": TRAY.replace('"value": 40', '"kind": "angle", "value": 40')}).failed
    assert turn.use("draw", {"program": TRAY.replace('"max": 80', '"max": 48')}).failed
    assert design.shown == 4
    assert "locked" not in maker.post("/api/size-lock", {**pin, "number": 4, "locked": False})["design"]
    assert not turn.use("resize", {"sizes": {"width": 60}}).failed
    assert maker.designs.version(design, 5).sizes["width"] == 60


@draws
def test_invalid_pins_never_change_the_design(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    maker.post("/api/program", {"design": design.id, "code": TRAY})
    pin = {"design": design.id, "number": 1, "name": "width", "locked": True}
    for bad in ({"name": []}, {"name": "unknown"}, {"locked": 1}, {"number": True}):
        with pytest.raises(MakerError):
            maker.post("/api/size-lock", {**pin, **bad})
    assert design.shown == 1 and "locked" not in design.describe()


@draws
def test_other_clients_cannot_skip_a_pinned_draft_or_a_new_pin(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    maker.post("/api/program", {"design": design.id, "code": TRAY})
    first = maker.designs.version(design, 1)
    change = {"design": design.id, "number": 1}
    stale = maker.engine.draw(TRAY, {"width": 55})
    maker.post("/api/size-lock", {**change, "name": "width", "locked": True})
    assert maker.designs.duplicate(design).locked == ("width",)
    with pytest.raises(MakerError, match="locked"):
        maker.designs.add(design, stale, "Stale answer", ai_before=first)
    maker.post("/api/unsaved", {**change, "sizes": {"width": 51}})
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Make it higher")
    reply = turn.use("resize", {"sizes": {"high": 12}})
    assert reply.failed and "unsaved" in reply.text
    assert design.shown == 1 and design.unsaved["1"]["sizes"]["width"] == 51
    maker.post("/api/settle", {"design": design.id})
    assert not turn.use("resize", {"sizes": {"high": 12}}).failed
    assert maker.designs.version(design, 3).sizes == {"high": 12, "width": 51}
