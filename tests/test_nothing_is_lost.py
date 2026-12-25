"""What a person made stays: with two Open Makers at once, after a power cut, and when a file is damaged."""

from __future__ import annotations

import ast
import json
import os
import struct
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import TRAY, draws
from test_designs import box_of

from open_maker import designs as kept
from open_maker import system
from open_maker.engine import Drawing
from open_maker.engine.box import MAX_STL_BYTES
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.server import Maker

ROOT = Path(__file__).resolve().parents[1] / "open_maker"


@pytest.fixture(scope="module")
def drawn(engine) -> Drawing:  # noqa: ANN001
    return engine.draw(TRAY)


@pytest.fixture
def two(tmp_path: Path) -> Iterator[tuple[Maker, Maker]]:
    """The app and the Terminal, with the same designs and settings."""

    both = Maker(tmp_path / "designs", tmp_path / "settings"), Maker(tmp_path / "designs", tmp_path / "settings")
    yield both
    for one in both:
        one.engine.close()


def on_disk(folder: Path) -> list[str]:
    return [one["why"] for one in json.loads((folder / "design.json").read_text(encoding="utf-8"))["versions"]]


@draws
def test_two_open_makers_keep_what_both_save(two: tuple[Maker, Maker], drawn: Drawing) -> None:
    app, terminal = (one.designs for one in two)
    design = app.new("Tray")
    app.add(design, drawn, "First")
    there = terminal.open(design.id)  # read there before the next one is saved here
    app.add(design, drawn, "From the app")
    program = (design.folder / "2" / "part.py").read_bytes()
    terminal.add(there, drawn, "From the Terminal")
    assert on_disk(design.folder) == ["First", "From the app", "From the Terminal"]
    assert (design.folder / "2" / "part.py").read_bytes() == program and (design.folder / "3" / "part.stl").is_file()
    app.rename(app.open(design.id), "Pen tray", by_hand=True)  # a small change must not bring an old list back
    terminal.say(there, {"who": "you", "text": "Wider"})
    app.say(design, {"who": "you", "text": "Higher"})
    assert len(on_disk(design.folder)) == 3 and terminal.open(design.id).title == "Pen tray"
    assert [one["text"] for one in terminal.talk(there)] == ["Wider", "Higher"]


@draws
def test_both_may_save_at_the_same_moment(two: tuple[Maker, Maker], drawn: Drawing) -> None:
    design = two[0].designs.new("Tray")
    two[1].designs.open(design.id)

    def saves(maker: Maker, who: str) -> None:
        for number in range(6):
            maker.designs.add(maker.designs.open(design.id), drawn, f"{who} {number}")

    both = [threading.Thread(target=saves, args=(maker, who)) for maker, who in zip(two, ("app", "Terminal"), strict=True)]
    for one in both:
        one.start()
    for one in both:
        one.join(60)
    assert sorted(on_disk(design.folder)) == sorted(f"{who} {number}" for who in ("app", "Terminal") for number in range(6))


@draws
def test_a_version_is_never_put_where_something_lies(two: tuple[Maker, Maker], drawn: Drawing) -> None:
    designs = two[0].designs
    design = designs.new("Tray")
    (design.folder / "1").mkdir()
    (design.folder / "1" / "part.py").write_text("somebody's")  # it was broken off, or its list was lost
    assert designs.add(design, drawn, "First").number == 2
    assert (design.folder / "1" / "part.py").read_text() == "somebody's"


def test_another_one_that_writes_for_long_is_waited_for_and_then_named(two: tuple[Maker, Maker], monkeypatch: pytest.MonkeyPatch) -> None:
    app, terminal = (one.designs for one in two)
    design = app.new("Tray")
    real = kept.time.monotonic
    with terminal._alone():
        ticks = iter([0.0, 0.0])
        monkeypatch.setattr(kept.time, "monotonic", lambda: next(ticks, 100.0))
        with pytest.raises(MakerError, match="Another Open Maker is writing"):
            app.rename(design, "Other", by_hand=True)
        monkeypatch.setattr(kept.time, "monotonic", real)
    app.rename(design, "Other", by_hand=True)
    assert terminal.open(design.id).title == "Other"


# A power cut


def test_what_is_kept_lies_on_the_disk_before_it_gets_its_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    did: list[str] = []
    flushes, renames = os.fsync, os.replace
    monkeypatch.setattr(system.os, "fsync", lambda file: (did.append("on the disk"), flushes(file))[1])
    monkeypatch.setattr(system.os, "replace", lambda old, new: (did.append("its name"), renames(old, new))[1])
    kept.write(tmp_path / "a" / "part.py", "print()")
    assert did == ["on the disk", "its name"] and [one.name for one in (tmp_path / "a").iterdir()] == ["part.py"]
    monkeypatch.setattr(system.os, "fsync", lambda _file: (_ for _ in ()).throw(OSError("full")))
    with pytest.raises(MakerError, match="Is the disk full"):
        kept.write(tmp_path / "a" / "part.py", "other")
    assert (tmp_path / "a" / "part.py").read_text() == "print()" and len(list((tmp_path / "a").iterdir())) == 1


# These write what can be made again, or into a folder that is gone in a moment.
MAY_WRITE_BY_THEMSELVES = {"system.py", "ours.py", "plugins.py", "update_windows.py", "updates.py", "ai/agent.py", "ai/codex.py", "engine/box.py", "engine/box_windows.py", "engine/reading.py"}


def test_whoever_keeps_something_does_it_in_the_one_way() -> None:
    found = set()
    for file in ROOT.rglob("*.py"):
        name = file.relative_to(ROOT).as_posix()
        if name.split("/")[0] in ("box", "box_reading"):  # they run in the locked box
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in ("write_text", "write_bytes"):
                found.add(name)
    assert found <= MAY_WRITE_BY_THEMSELVES, "Use write() of designs.py or private() of settings.py: they flush it to the disk"


# A damaged file


def test_a_damaged_talk_is_put_aside_and_not_written_over(two: tuple[Maker, Maker]) -> None:
    designs = two[0].designs
    design = designs.new("Tray")
    designs.say(design, {"who": "you", "text": "All that was said"})
    file = design.folder / "talk.json"
    damaged = file.read_bytes().replace(b"All", b"A\xffl")
    file.write_bytes(damaged)
    assert designs.talk(design) == []
    designs.say(design, {"who": "you", "text": "And on"})
    (aside,) = design.folder.glob("talk.damaged-*.json")
    assert aside.read_bytes() == damaged and [one["text"] for one in designs.talk(design)] == ["And on"]


def test_a_talk_that_cannot_be_read_right_now_is_left_alone(two: tuple[Maker, Maker], monkeypatch: pytest.MonkeyPatch) -> None:
    designs = two[0].designs
    design = designs.new("Tray")
    designs.say(design, {"who": "you", "text": "All that was said"})
    before, reads = (design.folder / "talk.json").read_bytes(), kept.words_in

    def away(path: Path) -> str:
        if path.name == "talk.json":
            raise OSError("It lies in a cloud, and there is no internet")
        return reads(path)

    monkeypatch.setattr(kept, "words_in", away)
    with pytest.raises(MakerError, match="can't be read right now"):
        designs.say(design, {"who": "you", "text": "And on"})
    assert (design.folder / "talk.json").read_bytes() == before


def test_a_damaged_mesh_is_said_to_be_damaged_and_one_that_would_fill_the_memory_is_not_read(maker: Maker) -> None:
    triangles = box_of((0, 0, 0), (10, 10, 10))
    design = maker.designs.new("Block")
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, triangles, binary_stl(triangles), ()), "First")
    version, file = maker.designs.version(design, 1), design.folder / "1" / "part.stl"
    whole = bytearray(file.read_bytes())
    whole[84 + 12 : 84 + 16] = struct.pack("<f", float("nan"))  # a corner that lies nowhere
    file.write_bytes(whole)
    maker.designs._meshes.clear()
    with pytest.raises(MakerError, match="mesh is damaged"):
        maker.designs.triangles(design, version)
    with file.open("r+b") as opened:
        opened.truncate(MAX_STL_BYTES + 1)
    with pytest.raises(MakerError, match="larger than Open Maker takes"):
        _ = version.stl
