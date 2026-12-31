"""A resource failure must leave an existing assembly editable."""

from __future__ import annotations

from unittest.mock import Mock

import pytest
from conftest import draws
from test_multipart_boundaries import GRID, check_grid

from open_maker.engine.box import OutOfTime, TooMuch
from open_maker.engine.errors import MakerError
from open_maker.parts.named import divided
from open_maker.server import Maker
from open_maker.turn import Turn


@draws
def test_resource_failures_keep_the_old_version_and_allow_a_retry(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    designs = maker.designs
    design = designs.new("Grid")
    original = maker.engine.draw(GRID)
    designs.add(design, original, "Grid")
    turn = Turn(maker.engine, designs, design, maker.plugins, "Adjust block count")

    errors: list[tuple[MakerError, str]] = [
        (TooMuch("memory"), "memory"), (OutOfTime(), "seconds"),
        (TooMuch("computing"), "computing"), (TooMuch("disk"), "file size"),
    ]
    for error, reason in errors:
        with monkeypatch.context() as fault:
            fault.setattr(maker.engine, "draw", Mock(side_effect=error))
            answer = turn.use("resize", {"sizes": {"count": 99}})
        assert answer.failed and reason in answer.text
        again = designs.open(design.id)
        assert again.shown == len(again.versions) == 1
        assert designs.version(again, 1).stl == original.stl
        assert not (design.folder / "2").exists()

    # Four failed calls exhaust the turn's existing retry budget. A new turn can recover.
    retry = Turn(maker.engine, designs, designs.open(design.id), maker.plugins, "Use 99 blocks")
    assert not retry.use("resize", {"sizes": {"count": 99}}).failed
    reopened = designs.open(design.id)
    assert reopened.shown == len(reopened.versions) == 2
    changed = designs.version(reopened, 2)
    check_grid(divided(changed.parts, designs.triangles(reopened, changed)), 99)
    assert designs.version(reopened, 1).stl == original.stl
