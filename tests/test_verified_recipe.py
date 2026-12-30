"""Replay a measured feature on a new revision without copying the old solid."""

import numpy as np
import pytest
from conftest import draws
from test_verified_edit import wired
from test_verified_progress import PLATE
from verified_language_cases import _section

from open_maker.verified.intent import previous


@draws
@wired
def test_changed_plate_rebuilds_feature(maker, monkeypatch):
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider"))
    store = maker.designs
    d = store.new("Recipe")
    store.add(d, maker.engine.draw(PLATE), "Seed")

    def send(words):
        return dict(maker.say({"design": d.id, "shown": d.shown, "message": "/verify " + words}))

    assert "version" in send("Drill a 6 mm hole at x 23 mm y 4 mm")
    donor = store.version(d, 2)
    store.show(d, 1)
    assert "version" in send("Widen by 12 mm")
    assert "version" in send("Reuse feature from version 2")
    wide = store.version(d, 4)
    assert _section(np.asarray(store.triangles(d, wide)), 0, 4.017, 0.07, [-36, 20, 26, 36])
    assert previous(d, wide)["source"] == "reused feature from version 2"
    store.show(d, 1)
    assert "version" in send("Narrow to 46 mm")
    assert "version" not in send("Reuse feature from version 2")
    assert d.shown == 5 and not (d.folder / "6").exists()
    assert store.version(d, 2) == donor
