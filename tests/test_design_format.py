"""An older reader must decline a design before it can discard its controls or combine its parts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import TRAY
from test_designs import box_of

from open_maker.designs import Design, Designs
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.program import ROUNDED_LOFT, validate_source
from open_maker.parts.named import Part


def drawing(code: str = TRAY, pieces: int = 0) -> Drawing:
    triangles = box_of((0, 0, 0), (40, 20, 10))
    parts = tuple(Part(f"Part {i}", triangles) for i in range(pieces))
    return Drawing(code, validate_source(code), {"width": 40, "high": 10}, triangles * max(1, pieces), b"mesh", (), parts)


def layout(design: Design) -> int:
    return json.loads((design.folder / "design.json").read_text())["format"]


@pytest.mark.parametrize("code", [
    TRAY.replace('"value": 40', '"value": 40, "kind": "count"'),
    TRAY.replace('"value": 10', '"value": 10, "max_from": "width"'),
    ROUNDED_LOFT + TRAY,
    *(TRAY.replace("Box(", name + "(") for name in ("maker_coil", "maker_vessel", "maker_copies")),
])
def test_new_features_protect_the_whole_history(tmp_path: Path, code: str) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Tray")
    store.add(design, drawing(code), "New sizes")
    store.add(design, drawing(), "Plain again")
    assert layout(design) == 2
    again = Designs(tmp_path, b"key")
    opened = again.open(design.id)
    assert again.version(opened, 1).code == code
    assert layout(again.duplicate(opened)) == 2
    assert layout(again.open(again.bring_back(again.delete(opened)))) == 2


@pytest.mark.parametrize("pieces", [0, 12, 13, 101])
def test_previously_saved_versions_are_checked_without_rewriting_them(tmp_path: Path, pieces: int) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Blocks")
    store.add(design, drawing(pieces=pieces), "Blocks")
    store.add(design, drawing(), "Tray")
    file = design.folder / "design.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "format": 1}))
    original = file.read_bytes()
    again = Designs(tmp_path, b"key")
    opened = again.open(design.id)
    assert not again.needs_new_reader(opened)
    assert file.read_bytes() == original
    again.rename(opened, "Renamed")
    assert layout(opened) == 1
    assert len(again.version(opened, 1).parts) == pieces


def test_lock_alone_requires_a_new_reader_even_after_another_window_saves(tmp_path: Path) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Tray")
    store.add(design, drawing(), "Tray")
    other = Designs(tmp_path, b"key")
    stale = other.open(design.id)
    assert layout(stale) == 1
    store.size_lock(design, 1, "width", True)
    assert layout(design) == 2
    other.rename(stale, "Wider")
    assert layout(stale) == 2
    assert Designs(tmp_path, b"key").open(design.id).locked == ("width",)


def test_a_future_format_is_not_overwritten_by_an_open_window(tmp_path: Path) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Tray")
    file = design.folder / "design.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "format": 3}))
    original = file.read_bytes()
    with pytest.raises(MakerError, match="newer"):
        store.rename(design, "Wider")
    assert file.read_bytes() == original


def test_unreadable_history_cannot_be_cleared_for_downgrade(tmp_path: Path) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Tray")
    store.add(design, drawing(), "Tray")
    (design.folder / "1" / "version.json").write_text("{")
    assert Designs.needs_new_reader(Designs(tmp_path, b"key").open(design.id))


def test_a_comment_about_a_new_helper_does_not_require_it(tmp_path: Path) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Tray")
    store.add(design, drawing("# This version does not use maker_copies\n" + TRAY), "Tray")
    assert layout(design) == 1
    assert not Designs.needs_new_reader(Designs(tmp_path, b"key").open(design.id))


@pytest.mark.parametrize("bad", ["part.stl", "part.py", "version.json"])
def test_an_incomplete_history_cannot_be_cleared_for_downgrade(tmp_path: Path, bad: str) -> None:
    store = Designs(tmp_path, b"key")
    design = store.new("Tray")
    store.add(design, drawing(), "Tray")
    (design.folder / "1" / bad).unlink()
    assert Designs.needs_new_reader(Designs(tmp_path, b"key").open(design.id))


def test_assembly_format_depends_on_features_and_rollback_checks_the_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker import back

    root, settings = tmp_path / "designs", tmp_path / "settings"
    monkeypatch.setattr(back, "usual", lambda: root)
    monkeypatch.setenv("OPEN_MAKER_HOME", str(tmp_path))
    previous = tmp_path / "previous"
    previous.mkdir()
    release = previous / ".release"
    store = Designs(root, b"key")
    design = store.new("Blocks")
    store.add(design, drawing(pieces=13), "First")
    store.add(design, drawing(), "Plain again")
    assert layout(design) == 1
    for text in ("", "version 0.3.1\nnumber 4", "version unknown\nnumber 5"):
        release.write_text(text)
        with pytest.raises(SystemExit, match="cannot safely edit"):
            back.check(settings)
    release.write_text("version 0.3.2\nnumber 5")
    back.check(settings)
    store.size_lock(design, 2, "width", True)
    assert layout(design) == 2
    with pytest.raises(SystemExit, match="cannot safely edit"):
        back.check(settings)
