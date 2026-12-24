"""Another folder for the designs, and moving them there: with a full disk, one that can't be written into, one that is pulled out, and a stop at every single step."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from conftest import a_program, needs_a_shell, needs_links

from open_maker import folder as module
from open_maker.designs import Designs
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.filaments.shelf import Filaments
from open_maker.folder import Folder
from open_maker.server import Maker
from open_maker.settings import Settings

on_a_mac = pytest.mark.skipif(sys.platform != "darwin", reason="needs a disk of its own, which macOS makes from a file")
forks = pytest.mark.skipif(sys.platform == "win32", reason="Windows can't split a program in two, and that is how this test cuts one off")
shuts = pytest.mark.skipif(sys.platform == "win32", reason="Windows doesn't close a folder this way")


@pytest.fixture(autouse=True)
def trash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Never the real Trash of whoever runs these tests."""

    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / "trash").mkdir()
    program = bin_ / "trash"
    program = a_program(program, f"""import os, shutil, sys
for one in sys.argv[2:]:
    to = os.path.join({str(tmp_path / 'trash')!r}, os.path.basename(one))
    shutil.move(one, f"{{to}} {{os.getpid()}}" if os.path.exists(to) else to)  # like macOS, which gives a second one another name
""")
    monkeypatch.setattr(module, "TRASH", (str(program), "-s"))
    monkeypatch.setattr(module, "ROOM_TO_SPARE", 0)
    return tmp_path / "trash"


class Kept:
    """A person's Open Maker, which can be ended and started again."""

    def __init__(self, tmp: Path) -> None:
        self.tmp, self.folder = tmp, None
        self.start()

    def start(self) -> Kept:
        if self.folder:
            self.folder.close()  # the one before has ended
        self.settings = Settings(self.tmp / "settings")
        kept = self.settings.get("designs") or {}
        where = Path(kept.get("folder", self.tmp / "old"))
        self.designs = Designs(where, b"key", kept.get("mark"))
        self.folder = Folder(self.settings, self.designs, self.quiet)
        return self

    def quiet(self) -> None:
        self.designs.moving = True

    def draws(self, title: str, size: int = 1000) -> None:
        design = self.designs.new(title)
        for at in (1, 2):
            self.designs.add(design, Drawing(f"# {title} {at}", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], os.urandom(size), ()), f"Version {at}")
        self.designs.say(design, {"who": "you", "text": f"Größe für {title}"})

    def has(self) -> dict[str, dict[str, bytes]]:
        return everything(self.designs.folder)


def everything(folder: Path) -> dict[str, dict[str, bytes]]:
    return {path.name: {str(file.relative_to(path)): file.read_bytes() for file in path.rglob("*") if file.is_file() and not file.name.startswith("._")} for path in Designs(folder, b"key").places()}


@pytest.fixture
def kept(tmp_path: Path) -> Kept:
    made = Kept(tmp_path)
    for title in ("Phone stand", "Desk tray", "Cable clip"):
        made.draws(title)
    return made


def new(tmp: Path, name: str = "new") -> Path:
    (tmp / name).mkdir()
    return tmp / name


def leftovers(folder: Path) -> list[str]:
    return [path.name for path in folder.glob(f"{module.STAGING}*")] if folder.is_dir() else []


# Choosing


def test_an_empty_folder_is_used_as_it_is_and_a_full_one_gets_one_inside(kept: Kept, tmp_path: Path) -> None:
    assert kept.folder.plan(str(new(tmp_path)))["folder"] == str(tmp_path / "new")
    (new(tmp_path, "Documents") / "letter.txt").touch()
    plan = kept.folder.plan(str(tmp_path / "Documents"))
    assert plan["folder"] == str(tmp_path / "Documents" / "Open Maker") and plan["here"] == 3 and plan["there"] == 0
    assert not (tmp_path / "Documents" / "Open Maker").exists()  # asking changes nothing
    before = kept.has()
    assert kept.folder.use(plan["folder"], True)["moved"] == 3  # and the page says yes to what it was shown
    assert kept.designs.folder == tmp_path / "Documents" / "Open Maker" and kept.has() == before


def test_a_folder_that_makes_no_sense_is_refused(kept: Kept, tmp_path: Path) -> None:
    inside = new(kept.designs.folder, "inside")
    for chosen in (None, "", "relative", str(tmp_path / "nowhere"), str(kept.designs.folder), str(tmp_path / "settings"), str(inside)):
        with pytest.raises(MakerError):
            kept.folder.plan(chosen)
    taken = new(tmp_path, "Documents")
    (new(taken, "Open Maker") / "my notes.txt").touch()
    with pytest.raises(MakerError, match="already something else"):
        kept.folder.plan(str(taken))


@needs_a_shell
def test_macos_asks_for_the_folder_and_somebody_may_close_the_window(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asks = tmp_path / "bin" / "osascript"
    monkeypatch.setattr(module, "OSASCRIPT", str(asks))
    monkeypatch.setattr(sys, "platform", "darwin")
    for script, said in ((f'echo "{tmp_path}/Größe 1/"', f"{tmp_path}/Größe 1/"), ("echo 'User canceled. (-128)' >&2; exit 1", None)):
        asks.write_text(f"#!/bin/sh\n{script}\n")
        asks.chmod(0o755)
        assert kept.folder.ask() == said


@needs_a_shell
def test_the_window_opens_at_home_or_where_the_last_one_was_chosen(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asks, chosen = tmp_path / "bin" / "osascript", new(tmp_path, 'Größe "1"') / "Lamps"
    chosen.mkdir()
    asks.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > '{tmp_path}/told'\necho '{chosen}/'\n")
    asks.chmod(0o755)
    monkeypatch.setattr(module, "OSASCRIPT", str(asks))
    monkeypatch.setattr(sys, "platform", "darwin")

    def begins() -> list[str]:
        assert kept.folder.ask("Which one?") == f"{chosen}/"
        return (tmp_path / "told").read_text(encoding="utf-8").splitlines()[-2:]

    assert begins() == ["Which one?", str(Path.home())]  # and never where this program runs
    assert begins() == ["Which one?", str(chosen.parent)]
    chosen.parent.rename(tmp_path / "gone")
    assert begins() == ["Which one?", str(Path.home())]


@pytest.mark.skipif(sys.platform != "win32", reason="this window is the one of Windows")
def test_windows_asks_for_the_folder_and_somebody_may_close_the_window(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chosen = new(new(tmp_path, "Größe 1 – für Oma"), "Lamps")
    told, answer = tmp_path / "told", tmp_path / "answer"
    asks = a_program(tmp_path / "bin" / "asks", f"""import sys
open({str(told)!r}, "w", encoding="utf-8").write("\\n".join(sys.argv[1:]))
code, said = open({str(answer)!r}, encoding="utf-8").read().split("|")
print(said)
sys.exit(int(code))
""")
    monkeypatch.setattr(module, "ON_WINDOWS", (str(asks),))

    def begins() -> list[str]:
        answer.write_text(f"0|{chosen}", encoding="utf-8")
        assert kept.folder.ask("Which one?") == str(chosen)
        return told.read_text(encoding="utf-8").splitlines()

    assert begins() == ["Which one?", str(Path.home())]
    assert begins() == ["Which one?", str(chosen.parent)]  # where the last one was chosen
    answer.write_text("1|", encoding="utf-8")
    assert kept.folder.ask() is None
    answer.write_text("2|", encoding="utf-8")
    with pytest.raises(MakerError, match="could not show the window"):
        kept.folder.ask()


@pytest.mark.skipif(sys.platform != "win32", reason="this window is the one of Windows")
def test_the_window_of_windows_can_be_made(tmp_path: Path) -> None:
    """All of it but showing it, so that nothing opens in front of whoever runs the tests."""

    code = "import sys; from open_maker import ask_windows as one; call = one._call; one._call = lambda thing, which, *given: one.CLOSED if which == one.SHOW else call(thing, which, *given); print(one.ask('Which one?', sys.argv[1]))"
    for begin in (new(tmp_path, "Größe 1"), tmp_path / "nowhere"):
        done = subprocess.run([sys.executable, "-I", "-c", code, str(begin)], capture_output=True, text=True, timeout=60, check=False)
        assert (done.stdout.strip(), done.returncode) == ("None", 0), done.stderr


# Moving


def test_moving_takes_everything_along_and_the_old_ones_go_to_the_trash(kept: Kept, tmp_path: Path, trash: Path) -> None:
    design = next(iter(kept.has()))
    (kept.designs.folder / design / "my own notes.txt").write_text("mine")
    links = sys.platform != "win32"  # there only an administrator may make one
    if links:
        (kept.designs.folder / design / "link").symlink_to("/nowhere/at/all")
    before = kept.has()
    said = kept.folder.use(str(new(tmp_path)), True)
    assert (said["moved"], said["left"]) == (3, 0)
    assert kept.designs.folder == tmp_path / "new" and kept.has() == before
    assert not links or os.readlink(tmp_path / "new" / design / "link") == "/nowhere/at/all"
    assert not (tmp_path / "old").exists() and everything(trash / "old") == before
    kept.draws("One more")
    assert len(kept.start().designs.all()) == 4 and kept.folder.note is None and not leftovers(tmp_path / "new")


def test_a_file_comes_along_to_its_last_byte_whatever_that_is(kept: Kept, tmp_path: Path, trash: Path) -> None:
    """Windows takes a last byte of 26 for the end of a text, and cuts it off when a file is opened as one."""

    design = next(iter(kept.has()))
    for last in (0, 10, 13, 26, 255):
        (kept.designs.folder / design / f"{last}.bin").write_bytes(b"mine" + bytes([last]))
    before = kept.has()
    kept.folder.use(str(new(tmp_path)), True)
    assert kept.has() == before


def test_what_is_not_a_design_stays_where_it_is(kept: Kept, tmp_path: Path, trash: Path) -> None:
    (kept.designs.folder / "shopping.txt").write_text("glue")
    before = kept.has()
    assert kept.folder.use(str(new(tmp_path)), True)["left"] == 0
    assert [path.name for path in (tmp_path / "old").iterdir() if not path.name.startswith(".")] == ["shopping.txt"]
    assert sorted(path.name for path in trash.iterdir()) == sorted(before)


def test_they_can_also_stay(kept: Kept, tmp_path: Path) -> None:
    before = kept.has()
    said = kept.folder.use(str(new(tmp_path)), False)
    assert (said["moved"], said["left"]) == (0, 3)
    assert kept.designs.all() == [] and everything(tmp_path / "old") == before
    assert kept.folder.use(str(tmp_path / "old"), False)["left"] == 0 and kept.has() == before


def test_two_folders_with_designs_become_one_unless_a_name_is_taken(kept: Kept, tmp_path: Path) -> None:
    other = Designs(new(tmp_path), b"key")
    other.new("Somebody's vase")
    name = next(iter(kept.has()))
    (tmp_path / "new" / name).mkdir()
    before = kept.has()
    with pytest.raises(MakerError, match="already has a folder"):
        kept.folder.use(str(tmp_path / "new"), True)
    assert kept.has() == before and kept.designs.folder == tmp_path / "old"
    assert len(other.places()) == 1 and not leftovers(tmp_path / "new")
    (tmp_path / "new" / name).rmdir()
    assert kept.folder.use(str(tmp_path / "new"), True)["moved"] == 3
    assert len(kept.designs.all()) == 4


def test_without_a_trash_the_old_ones_stay_and_one_is_told(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "TRASH", ("/nowhere/trash",))
    before = kept.has()
    said = kept.folder.use(str(new(tmp_path)), True)
    assert (said["moved"], said["left"]) == (3, 3) and kept.has() == before == everything(tmp_path / "old")


def test_a_copy_that_is_not_the_same_is_noticed(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    copies = module._copy

    def badly(one: Path, to: Path) -> None:
        copies(one, to)
        stl = next(to.rglob("part.stl"))
        stl.write_bytes(stl.read_bytes()[:-1] + b"?")

    monkeypatch.setattr(module, "_copy", badly)
    before = kept.has()
    with pytest.raises(MakerError, match="did not turn out right"):
        kept.folder.use(str(new(tmp_path)), True)
    assert kept.has() == before and list((tmp_path / "new").iterdir()) == []


def test_nothing_is_written_while_they_move_and_nothing_moves_while_somebody_works(tmp_path: Path) -> None:
    maker = Maker(tmp_path / "old", tmp_path / "settings")
    design = maker.designs.new("Tray")
    maker.turns[design.id] = None  # type: ignore[assignment]
    with pytest.raises(MakerError, match="being drawn"):
        maker.post("/api/folder/use", {"folder": str(new(tmp_path)), "move": True})
    maker.turns.clear()
    maker.designs.moving = True
    with pytest.raises(MakerError, match="being moved"):
        maker.designs.rename(design, "Other")
    maker.designs.moving = False
    maker.designs.rename(design, "Other")
    assert maker.post("/api/folder/use", {"folder": str(tmp_path / "new"), "move": True})["designs"]["count"] == 1
    assert maker.whole(maker.designs.open(design.id))["design"]["title"] == "Other"
    maker.engine.close()


# A folder that is gone


def test_a_folder_that_is_gone_is_never_replaced_by_an_empty_one(kept: Kept, tmp_path: Path) -> None:
    (tmp_path / "old").rename(tmp_path / "elsewhere")
    kept.start()
    assert kept.folder.describe()["there"] is False
    for does in (kept.designs.all, lambda: kept.designs.new("New")):
        with pytest.raises(MakerError, match="is not there"):
            does()
    assert not (tmp_path / "old").exists()
    (tmp_path / "old").mkdir()  # an empty one of the same name, like another drive
    assert kept.folder.describe()["there"] is False
    (tmp_path / "old").rmdir()
    assert kept.folder.use(str(tmp_path / "elsewhere"), False)["moved"] == 0
    assert len(kept.start().designs.all()) == 3


def test_the_very_first_start_has_no_folder_and_that_is_fine(tmp_path: Path) -> None:
    first = Kept(tmp_path)
    assert first.folder.describe() == {"folder": str(tmp_path / "old"), "there": True, "count": 0, "moving": None, "note": None}
    assert first.designs.all() == [] and not (tmp_path / "old").exists()
    first.draws("Tray")
    assert first.start().folder.describe()["count"] == 1


def test_all_designs_may_be_deleted_in_finder(kept: Kept) -> None:
    for path in kept.designs.places():
        shutil.rmtree(path)
    assert kept.start().folder.describe()["there"] is True and kept.designs.all() == []


# A stop in the middle


@forks
@pytest.mark.filterwarnings("ignore:.*fork:DeprecationWarning")  # the child only moves files, and ends
def test_a_stop_at_any_step_loses_nothing(tmp_path: Path, trash: Path) -> None:
    """The move is ended at its first step, at its second, and so on, as if the computer had been switched off there."""

    seen, step = set(), 0
    while True:
        step += 1
        here = new(tmp_path, f"try{step}")
        kept = Kept(here)
        for title in ("Phone stand", "Desk tray"):
            kept.draws(title)
        kept.designs.new_folder("first", "", "Desk")
        kept.designs.put(kept.designs.open(kept.designs.places()[0].name), "first", "Desk")
        before, target = kept.has(), new(here)
        child = os.fork()
        if child == 0:
            _dies_at(step)
            os._exit(kept.folder.use(str(target), True)["left"])
        ended = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
        again = kept.start()
        assert ended in (0, 9) and again.has() == before, f"step {step}"
        note, now = again.folder.note or "", str(again.designs.folder)
        assert not note or f"in {now}" in note, f"step {step}: {note}"  # what is said has to be so
        assert ("delete them yourself" in note) == (now == str(target) and (here / "old").is_dir() and bool(everything(here / "old")))
        assert again.folder.describe()["there"] and again.settings.get("moving") is None
        assert not leftovers(target)
        seen.add((again.designs.folder.name, again.folder.note is not None))
        again.draws("Life goes on")
        assert len(again.start().designs.all()) == 3 and again.folder.note is None
        if ended == 0:
            break
    assert step > 25 and seen == {("old", False), ("old", True), ("new", True), ("new", False)}


def _dies_at(step: int) -> None:
    left = [step]

    def before(does: Callable) -> Callable:
        def then(*given: object, **more: object) -> object:
            left[0] -= 1
            if left[0] == 0:
                os._exit(9)
            return does(*given, **more)

        return then

    for where, name in ((module.shutil, "copy2"), (module.shutil, "rmtree"), (module.os, "rename"), (module.os, "replace"), (module.os, "fsync"), (module.subprocess, "run")):
        setattr(where, name, before(getattr(where, name)))


# Real disks


@pytest.fixture
def disk(tmp_path: Path) -> Iterator[Callable[..., Path]]:
    """A small disk made from a file, which nobody sees in Finder."""

    mounted = []

    def make(name: str, megabytes: int = 5, *more: str, kind: str = "HFS+") -> Path:
        image, at = tmp_path / f"{name}.dmg", tmp_path / name
        if not image.exists():
            subprocess.run(["/usr/bin/hdiutil", "create", "-quiet", "-size", f"{megabytes}m", "-fs", kind, "-volname", name, str(image)], check=True)
        subprocess.run(["/usr/bin/hdiutil", "attach", "-quiet", "-nobrowse", "-mountpoint", str(at), *more, str(image)], check=True)
        mounted.append(at)
        return at

    make.pull = lambda at: subprocess.run(["/usr/bin/hdiutil", "detach", "-quiet", "-force", str(at)], check=True)  # type: ignore[attr-defined]
    yield make
    for at in mounted:
        subprocess.run(["/usr/bin/hdiutil", "detach", "-quiet", "-force", str(at)], check=False)


@on_a_mac
def test_a_disk_that_is_too_small_changes_nothing(kept: Kept, disk: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:
    kept.draws("A large one", 4_000_000)
    before, stick = kept.has(), disk("Stick")
    for asks_first in (True, False):  # and once it only finds out in the middle
        if not asks_first:
            monkeypatch.setattr(module, "ROOM_TO_SPARE", -(10**9))
        with pytest.raises(MakerError, match="not enough room.*Nothing was changed"):
            kept.folder.use(str(stick), True)
        assert kept.has() == before and kept.designs.folder.name == "old"
        assert not [path for path in stick.iterdir() if "open-maker" in path.name or path.name in before]
    assert kept.start().has() == before and kept.folder.note is None


@on_a_mac
def test_a_disk_that_cannot_be_written_into_is_refused(kept: Kept, disk: Callable[..., Path]) -> None:
    before = kept.has()
    with pytest.raises(MakerError, match="may not write"):
        kept.folder.use(str(disk("Archive", 5, "-readonly")), True)
    assert kept.has() == before


@on_a_mac
def test_a_drive_that_is_pulled_out_while_they_are_copied(kept: Kept, disk: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:
    before, stick = kept.has(), disk("Stick")
    copies, copied = module._copy, []

    def until_it_is_gone(one: Path, to: Path) -> None:
        if len(copied) == 1:
            disk.pull(stick)  # type: ignore[attr-defined]
        copied.append(one)
        copies(one, to)

    monkeypatch.setattr(module, "_copy", until_it_is_gone)
    with pytest.raises(MakerError, match="Nothing was changed"):
        kept.folder.use(str(stick), True)
    assert len(copied) == 2 and list(stick.iterdir()) == [] or not stick.exists()
    assert kept.has() == before and kept.start().has() == before


@on_a_mac
def test_a_drive_that_is_not_plugged_in_at_the_next_start(kept: Kept, disk: Callable[..., Path]) -> None:
    before, stick = kept.has(), disk("Stick")
    assert kept.folder.use(str(stick), True)["moved"] == 3
    disk.pull(stick)  # type: ignore[attr-defined]
    kept.start()
    assert kept.folder.describe()["there"] is False
    with pytest.raises(MakerError, match="is not there"):
        kept.draws("Tray")
    disk("Stick")
    assert kept.has() == before and kept.folder.describe()["there"] is True


@on_a_mac
@pytest.mark.parametrize("kind", ["HFS+", "ExFAT", "MS-DOS"])
def test_a_drive_that_writes_names_in_its_own_way(kept: Kept, disk: Callable[..., Path], kind: str) -> None:
    kept.designs.new_folder("first", "", "Für Oma")
    stand = kept.designs.open(kept.designs.places()[0].name)
    kept.designs.put(stand, "first", "Für Oma")
    (stand.folder / "Größe & Maß.txt").write_text("78 mm")
    (stand.folder / ".DS_Store").write_bytes(b"Finder")
    before = {name: {path: held for path, held in files.items() if path != ".DS_Store"} for name, files in kept.has().items()}
    assert kept.folder.use(str(disk("STICK", 40, kind=kind)), True)["moved"] == 3
    after = {name: sorted(held for path, held in files.items() if not path.rpartition("/")[2].startswith("._")) for name, files in kept.has().items()}
    assert after == {name: sorted(files.values()) for name, files in before.items()}
    assert (kept.designs.folder / "Für Oma" / stand.id / "Größe & Maß.txt").read_text() == "78 mm"
    assert len(kept.start().designs.all()) == 3 and kept.designs.put(kept.designs.open(stand.id), "first", "") is None


def test_what_is_changed_in_the_last_second_does_not_go_to_the_trash(kept: Kept, tmp_path: Path, trash: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    puts, late = module._put, kept.designs.places()[0]

    def and_somebody_saves(one: Path, to: Path) -> None:
        puts(one, to)
        (late / "my own notes.txt").write_text("just now")

    monkeypatch.setattr(module, "_put", and_somebody_saves)
    said = kept.folder.use(str(new(tmp_path)), True)
    assert (said["moved"], said["left"]) == (3, 1)
    assert (late / "my own notes.txt").read_text() == "just now" and len(list(trash.iterdir())) == 2


def test_two_open_makers_do_not_undo_each_others_settings(kept: Kept, tmp_path: Path) -> None:
    other = Settings(tmp_path / "settings")
    kept.folder.use(str(new(tmp_path)), True)
    other.set(ai="codex")
    assert kept.start().designs.folder == tmp_path / "new" and kept.settings.get("ai") == "codex"


# What a review found


def test_the_very_first_design_is_one_and_the_same_for_the_page_and_the_ai(tmp_path: Path) -> None:
    maker = Maker(tmp_path / "old", tmp_path / "settings")
    first = maker.designs.new("My first")  # an AI works on it now
    assert [one["title"] for one in maker.listed()["designs"]] == ["My first"]  # and the page looks at the list
    maker.designs.add(first, Drawing("# 1", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], b"", ()), "First")
    assert maker.designs.open(first.id) is first and len(maker.designs.open(first.id).versions) == 1
    maker.designs.rename(maker.designs.open(first.id), "My very first")
    assert len(Designs(tmp_path / "old", b"key").open(first.id).versions) == 1
    maker.engine.close()


def test_an_old_list_of_versions_is_never_written_down(kept: Kept) -> None:
    name = kept.designs.places()[0].name
    now = kept.designs.open(name)
    old = kept.designs._load(name, now.folder)
    kept.draws("Another")
    kept.designs.add(now, Drawing("# 3", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], b"", ()), "Third")
    with pytest.raises(MakerError, match="changed somewhere else"):
        kept.designs.rename(old, "Wrong")
    assert len(kept.start().designs.open(name).versions) == 3


def test_a_drawing_that_was_begun_before_a_move_lands_in_the_new_folder(kept: Kept, tmp_path: Path) -> None:
    design = kept.designs.open(kept.designs.places()[0].name)
    kept.folder.use(str(new(tmp_path)), True)
    kept.designs.all()
    kept.designs.add(design, Drawing("# 3", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], b"", ()), "Third")
    assert not (tmp_path / "old").exists() and kept.designs.open(design.id) is design
    assert (tmp_path / "new" / design.id / "3" / "part.py").is_file() and len(kept.start().designs.open(design.id).versions) == 3


def test_a_step_file_lands_where_its_design_is_by_then(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    maker = Maker(tmp_path / "old", tmp_path / "settings")
    design = maker.designs.new("Tray")
    maker.designs.add(design, Drawing("# 1", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], b"", ()), "First")

    def draws_while_they_move(*_: object) -> bytes:
        maker.folder.use(str(new(tmp_path)), True)
        return b"ISO"

    monkeypatch.setattr(maker.engine, "step", draws_while_they_move)
    assert maker.step(design, maker.designs.version(design, 1)) == b"ISO"
    assert (tmp_path / "new" / design.id / "1/part.step").read_bytes() == b"ISO" and not (tmp_path / "old").exists()

    (design.folder / "1/part.step").unlink()
    monkeypatch.setattr(maker.engine, "step", lambda *_: b"ISO")
    maker.designs.moving = True
    assert maker.step(design, maker.designs.version(design, 1)) == b"ISO" and not (design.folder / "1/part.step").exists()
    maker.engine.close()


def test_a_name_that_somebody_gave_stays_through_a_move_and_a_folder(kept: Kept, tmp_path: Path) -> None:
    design = kept.designs.open(kept.designs.places()[0].name)
    kept.designs.rename(design, "Mine", by_hand=True)
    kept.folder.use(str(new(tmp_path)), True)
    kept.designs.new_folder("first", "", "Desk")
    kept.designs.put(design, "first", "Desk")
    again = kept.start().designs.open(design.id)
    kept.designs.rename(again, "What an AI calls it")
    assert again.title == "Mine" and kept.start().designs.open(design.id).title == "Mine"


def test_a_drawing_for_a_design_that_stayed_behind_is_not_written_anywhere(kept: Kept, tmp_path: Path) -> None:
    design = kept.designs.open(kept.designs.places()[0].name)
    kept.folder.use(str(new(tmp_path)), False)
    with pytest.raises(MakerError, match="not in the folder of your designs any more"):
        kept.designs.rename(design, "Lost")
    assert kept.designs.all() == [] and "Lost" not in (tmp_path / "old" / design.id / "design.json").read_text(encoding="utf-8")


@shuts
def test_what_cannot_be_looked_into_is_not_taken_for_empty(kept: Kept, tmp_path: Path) -> None:
    shut = kept.designs.places()[0] / "my own"
    shut.mkdir()
    (shut / "important.txt").write_text("yes")
    shut.chmod(0o300)
    try:
        with pytest.raises(MakerError, match="could not be read.*Nothing was changed"):
            kept.folder.use(str(new(tmp_path)), True)
    finally:
        shut.chmod(0o700)
    assert (shut / "important.txt").read_text() == "yes" and list((tmp_path / "new").iterdir()) == []


@needs_links
def test_a_link_that_leads_somewhere_else_is_noticed(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (kept.designs.places()[0] / "link").symlink_to("/right")
    links = os.symlink
    monkeypatch.setattr(module.os, "symlink", lambda _to, at: links("/wrong", at))
    with pytest.raises(MakerError, match="did not turn out right"):
        kept.folder.use(str(new(tmp_path)), True)


def test_everything_stands_still_while_they_move(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    maker = Maker(tmp_path / "old", tmp_path / "settings")
    design = maker.designs.new("Tray")
    copies, seen, order = module._copy, [], []

    def writes() -> None:
        with maker.designs._gate:  # a change that began before the move
            time.sleep(0.3)
            order.append("written")

    def meanwhile(one: Path, to: Path) -> None:
        order.append("copied")
        for does in (lambda: maker.designs.rename(design, "Other"), lambda: maker.post("/api/folder/use", {"folder": str(tmp_path), "move": True}), lambda: list(maker.say({"message": "Hello", "design": design.id}))):
            asks = threading.Thread(target=lambda does=does: seen.append(_says(does)))
            asks.start()
            asks.join(5)
        copies(one, to)

    monkeypatch.setattr(module, "_copy", meanwhile)
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: (None, ""))
    begun = threading.Thread(target=writes)
    begun.start()
    time.sleep(0.05)
    maker.post("/api/folder/use", {"folder": str(new(tmp_path)), "move": True})
    begun.join()
    assert order == ["written", "copied"]
    assert len(seen) == 3 and all("being moved" in one for one in seen), seen
    maker.designs.rename(design, "And now it works")
    maker.engine.close()


def _says(does: Callable[[], object]) -> str:
    try:
        does()
    except MakerError as exc:
        return str(exc)
    return "nothing"


def test_with_two_open_makers_nothing_is_moved(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "WAIT_SECONDS", 0.2)
    other = Folder(Settings(tmp_path / "settings"), Designs(tmp_path / "old", b"key", kept.designs.known))
    with pytest.raises(MakerError, match="open twice"):
        kept.folder.use(str(new(tmp_path)), True)
    other.close()
    assert kept.folder.use(str(tmp_path / "new"), True)["moved"] == 3


def test_none_starts_in_the_middle_of_a_move_and_one_that_waits_finds_the_new_folder(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    copies, said, later = module._copy, [], []

    def second() -> Maker:
        return Maker(None, tmp_path / "settings")

    def meanwhile(one: Path, to: Path) -> None:
        if not said:
            monkeypatch.setattr(module, "WAIT_SECONDS", 0.2)
            said.append(_says(second))
            monkeypatch.setattr(module, "WAIT_SECONDS", 20)
            waits = threading.Thread(target=lambda: later.append(second()))
            waits.start()
            said.append(waits)
            time.sleep(0.2)
        copies(one, to)

    monkeypatch.setattr(module, "_copy", meanwhile)
    assert kept.folder.use(str(new(tmp_path)), True)["moved"] == 3
    said[1].join(20)
    assert "moves your designs" in said[0]
    assert later[0].designs.folder == tmp_path / "new" and len(later[0].designs.all()) == 3 and later[0].folder.note is None
    later[0].engine.close()


def test_the_copies_are_written_out_before_they_count(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    written, puts, syncs = set(), module._put, os.fsync

    def sync(handle: int) -> None:
        written.add(os.fstat(handle).st_ino)
        syncs(handle)

    def put(one: Path, to: Path) -> None:
        files = [path for path in one.rglob("*") if path.is_file()]
        assert files and {path.stat().st_ino for path in files} <= written
        puts(one, to)

    monkeypatch.setattr(module.os, "fsync", sync)
    monkeypatch.setattr(module, "_put", put)
    assert kept.folder.use(str(new(tmp_path)), True)["moved"] == 3


def _cut_off(kept: Kept, target: Path, where: str) -> None:
    """Ends it right before this function is called for the first time."""

    child = os.fork()
    if child == 0:
        setattr(module, where, lambda *_: os._exit(9))
        kept.folder.use(str(target), True)
        os._exit(0)
    assert os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) == 9


@forks
@pytest.mark.filterwarnings("ignore:.*fork:DeprecationWarning")
def test_a_copy_that_was_damaged_by_the_power_cut_is_not_trusted(kept: Kept, tmp_path: Path) -> None:
    before, target = kept.has(), new(tmp_path)
    _cut_off(kept, target, "_put")
    next(next(target.glob(f"{module.STAGING}*")).rglob("part.stl")).write_bytes(b"")
    assert kept.start().designs.folder == tmp_path / "old" and kept.has() == before
    assert "Nothing was changed" in (kept.folder.note or "") and not leftovers(target)


@forks
@pytest.mark.filterwarnings("ignore:.*fork:DeprecationWarning")
def test_it_starts_also_when_tidying_up_is_not_possible(kept: Kept, tmp_path: Path) -> None:
    before, target = kept.has(), new(tmp_path)
    _cut_off(kept, target, "_put")
    target.chmod(0o500)
    try:
        assert kept.start().has() == before and kept.folder.describe()["there"]
    finally:
        target.chmod(0o700)


def test_damaged_settings_are_kept_and_said(kept: Kept, tmp_path: Path) -> None:
    kept.folder.use(str(new(tmp_path)), True)
    (tmp_path / "settings" / "settings.json").write_text('{"designs": {"folder')
    kept.start()
    assert "could not be read" in (kept.folder.note or "")
    assert [path.read_text() for path in (tmp_path / "settings").glob("settings.damaged-*.json")] == ['{"designs": {"folder']


def test_a_full_disk_under_the_settings_is_named_right(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = kept.has()

    def full(**_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(kept.settings, "set", full)
    with pytest.raises(MakerError, match="could not save its settings.*Nothing was changed"):
        kept.folder.use(str(new(tmp_path)), True)
    assert kept.has() == before and kept.designs.folder == tmp_path / "old"


@shuts
def test_something_that_cannot_be_looked_into_does_not_spoil_a_move(kept: Kept, tmp_path: Path) -> None:
    shut = new(kept.designs.folder, "Not mine")
    shut.chmod(0o300)
    try:
        assert kept.folder.use(str(new(tmp_path)), True)["moved"] == 3
    finally:
        shut.chmod(0o700)
    assert shut.is_dir()


@needs_links
def test_an_old_folder_that_is_a_link(kept: Kept, tmp_path: Path, trash: Path) -> None:
    (tmp_path / "old").rename(tmp_path / "real")
    (tmp_path / "old").symlink_to(tmp_path / "real")
    assert kept.start().folder.use(str(new(tmp_path)), True)["left"] == 0
    assert Designs(tmp_path / "real", b"key").places() == [] and len(list(trash.iterdir())) == 3


def test_a_folder_only_for_one_start_is_not_remembered(tmp_path: Path) -> None:
    maker = Maker(tmp_path / "other", tmp_path / "settings")
    maker.designs.new("Tray")
    assert Settings(tmp_path / "settings").get("designs") is None
    maker.engine.close()


def test_another_drive_of_the_same_name_is_not_taken_for_it(kept: Kept, tmp_path: Path) -> None:
    (tmp_path / "old").rename(tmp_path / "away")
    Designs(new(tmp_path, "old"), b"key").mark()
    Designs(tmp_path / "old", b"key").new("Somebody else's")
    assert kept.start().folder.describe()["there"] is False
    assert kept.folder.use(str(tmp_path / "old"), False)["moved"] == 0  # unless one says so
    assert [one["title"] for one in kept.start().designs.all()] == ["Somebody else's"]


@on_a_mac
def test_the_tags_from_finder_come_along(kept: Kept, tmp_path: Path) -> None:
    stand = kept.designs.places()[0]
    for path in (stand, stand / "design.json"):
        subprocess.run(["/usr/bin/xattr", "-w", "com.apple.metadata:_kMDItemUserTags", "Red", str(path)], check=True)
    kept.folder.use(str(new(tmp_path)), True)
    for path in (tmp_path / "new" / stand.name, tmp_path / "new" / stand.name / "design.json"):
        assert subprocess.run(["/usr/bin/xattr", "-p", "com.apple.metadata:_kMDItemUserTags", str(path)], capture_output=True, text=True, check=False).stdout == "Red\n"


# The deleted ones


def test_the_deleted_and_the_archived_ones_come_along(kept: Kept, tmp_path: Path, trash: Path) -> None:
    first, second, third = (kept.designs.open(path.name) for path in kept.designs.places())
    files = everything(kept.designs.folder)[first.id]
    key = kept.designs.delete(first)
    kept.designs.archive(second, True)
    assert kept.folder.use(str(new(tmp_path)), True) == {"moved": 2, "folder": str(tmp_path / "new"), "from": str(tmp_path / "old"), "left": 0}
    assert not (tmp_path / "old").exists() and (trash / "old").is_dir()
    kept.start()
    assert [one["key"] for one in kept.designs.deleted()] == [key]
    assert {one["id"]: one["archived"] for one in kept.designs.all()} == {second.id: True, third.id: False}
    assert kept.designs.bring_back(key) == first.id and everything(kept.designs.folder)[first.id] == files


def test_deleted_ones_stay_where_they_are_when_the_designs_do(kept: Kept, tmp_path: Path) -> None:
    kept.designs.delete(kept.designs.open(kept.designs.places()[0].name))
    assert kept.folder.use(str(new(tmp_path)), False)["left"] == 2
    assert kept.designs.deleted() == [] and len(Designs(tmp_path / "old", b"key").deleted()) == 1
    assert not (tmp_path / "new" / Designs.DELETED).exists()


# What every AI should know


def test_what_every_ai_should_know_goes_along(kept: Kept, tmp_path: Path, trash: Path) -> None:
    assert kept.designs.know("  I print in PETG.\r\nRound all edges.\n") == "I print in PETG.\nRound all edges."
    for name, move in (("moved", True), ("begun", False)):
        kept.folder.use(str(new(tmp_path, name)), move)
        assert kept.start().designs.folder == tmp_path / name and kept.designs.knows() == "I print in PETG.\nRound all edges."
    assert not (tmp_path / "old").exists() and (trash / "old" / Designs.KNOWS).is_file()  # and it didn't keep the old folder from going


def test_their_own_filaments_go_along(kept: Kept, tmp_path: Path, trash: Path) -> None:
    Filaments(kept.settings, kept.designs).star("numakers/pla-plus/lemon-yellow", True)
    assert kept.folder.use(str(new(tmp_path)), True)["left"] == 0
    kept.start()
    assert [one["name"] for one in Filaments(kept.settings, kept.designs).mine()] == ["Lemon Yellow"] and not (tmp_path / "old").exists()
    with pytest.raises(MakerError):
        kept.designs.new_folder("first", "", "my-filaments.json")


def test_a_folder_with_its_own_text_keeps_that(kept: Kept, tmp_path: Path) -> None:
    kept.designs.know("PETG")
    (new(tmp_path) / Designs.MARK).write_text(json.dumps({"format": 1, "id": "theirs"}))
    (tmp_path / "new" / Designs.KNOWS).write_text("PLA")
    kept.folder.use(str(tmp_path / "new"), True)
    assert kept.designs.knows() == "PLA" and (tmp_path / "old" / Designs.KNOWS).read_text() == "PETG\n"


def test_a_move_that_fails_leaves_no_text_behind(kept: Kept, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kept.designs.know("PETG")

    def full(_to: Path) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(kept.folder, "_switch", full)
    for move in (True, False):
        with pytest.raises(MakerError, match="Nothing was changed"):
            kept.folder.use(str(new(tmp_path, f"new{move}")), move)
        assert list((tmp_path / f"new{move}").iterdir()) == []
    assert kept.designs.knows() == "PETG"


@needs_links
def test_what_an_ai_should_know_is_only_a_plain_file_and_not_too_long(kept: Kept, tmp_path: Path) -> None:
    (tmp_path / "secret").write_text("my key")
    file = kept.designs.folder / Designs.KNOWS
    file.symlink_to(tmp_path / "secret")
    assert kept.designs.knows() == ""
    kept.designs.know("PETG")  # takes the place of the link
    assert (tmp_path / "secret").read_text() == "my key" and kept.designs.knows() == "PETG"
    for wrong in ("x" * 4001, None, 7):
        with pytest.raises(MakerError, match="4000 letters"):
            kept.designs.know(wrong)
    file.write_text("y" * 50_000)
    assert len(kept.designs.knows()) == 4000
    assert kept.designs.know("  ") == "" and not file.exists() and kept.designs.knows() == ""


# Folders inside it


def names(designs: Designs) -> dict[str, str]:
    return {one["title"]: one["path"] for one in designs.all()}


def folders(designs: Designs) -> list[str]:
    return [one["name"] for one in designs.look("first", "")["folders"]]


def test_designs_lie_in_folders_that_are_nothing_but_folders(kept: Kept) -> None:
    designs, root = kept.designs, kept.designs.folder
    assert designs.new_folder("first", "", "  Für   Oma ") == "Für Oma" and folders(designs) == ["Für Oma"]
    stand = designs.open(next(path.name for path in designs.places() if path.name.startswith("phone")))
    name = stand.folder.name
    designs.put(stand, "first", "Für Oma")
    assert stand.id == name
    assert (root / "Für Oma" / name / "design.json").is_file() and not (root / name).exists()
    assert names(designs) == {"Phone stand": "Für Oma", "Desk tray": "", "Cable clip": ""}
    designs.rename(stand, "Oma's stand")  # and one works on there as before
    designs.add(stand, Drawing("# 3", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], b"", ()), "Third")
    assert (root / "Für Oma" / name / "3" / "part.py").is_file()
    assert designs.rename_folder("first", "Für Oma", "für oma") == "für oma"
    assert [path.name for path in root.iterdir() if "oma" in path.name] == ["für oma"]
    with pytest.raises(MakerError, match="still something in"):
        designs.remove_folder("first", "für oma")
    designs.put(stand, "first", "")
    (root / "für oma" / ".DS_Store").touch()
    designs.remove_folder("first", "für oma")
    again = kept.start().designs
    assert folders(again) == [] and names(again) == {"Oma's stand": "", "Desk tray": "", "Cable clip": ""}


def test_what_one_does_in_finder_shows_here(kept: Kept) -> None:
    designs, root = kept.designs, kept.designs.folder
    tray = designs.open(next(path.name for path in designs.places() if path.name.startswith("desk")))
    designs.version(tray, 1)
    new(root, "Desk")
    os.rename(tray.folder, root / "Desk" / tray.folder.name)  # while it is open here, and maybe an AI works on it
    designs.say(tray, {"who": "you", "text": "Where am I?"})
    assert tray.folder.parent.name == "Desk" and len(designs.talk(designs.open(tray.id))) == 2
    assert names(designs)["Desk tray"] == "Desk" and len(designs.places()) == 3
    shutil.rmtree(tray.folder)
    with pytest.raises(MakerError, match="not in the folder of your designs any more"):
        designs.say(tray, {"who": "you", "text": "Hello?"})
    assert not tray.folder.exists()  # and nothing half comes back


def test_a_copy_in_another_folder_is_a_design_of_its_own(kept: Kept) -> None:
    designs, root = kept.designs, kept.designs.folder
    tray = designs.open(next(path.name for path in designs.places() if path.name.startswith("desk")))
    shutil.copytree(tray.folder, new(root, "Gifts") / tray.id)
    ids = {one["id"]: one["path"] for one in designs.all() if one["title"] == "Desk tray"}
    other = next(name for name in ids if name != tray.id)
    assert ids == {tray.id: "", other: "Gifts"}
    designs.add(designs.open(tray.id), Drawing("# mine", {}, {}, [((0, 0, 0), (1, 0, 0), (0, 1, 1))], b"", ()), "Only here")
    assert (len(designs.open(tray.id).versions), len(designs.open(other).versions)) == (3, 2)
    shutil.rmtree(root / tray.id)
    with pytest.raises(MakerError, match="no design with this name"):  # whoever has the first one open is not given the other instead
        designs.open(tray.id)
    left = designs.open(other)
    assert left.folder.parent.name == "Gifts" and len(left.versions) == 2
    designs.rename(left, "Gift")
    assert len(kept.start().designs.open(tray.id).versions) == 2  # at the next start it has the plain name


def test_a_folder_needs_a_name_that_every_computer_can_read(kept: Kept) -> None:
    kept.designs.new_folder("first", "", "Gifts")
    for wrong in (None, "", "   ", ".hidden", "end.", "a/b", "a:b", 'a"b', "x" * 61, "gifts", "for my ai.txt", kept.designs.places()[0].name):
        with pytest.raises(MakerError):
            kept.designs.new_folder("first", "", wrong)
    for nowhere in ("Nowhere", "..", "../old", kept.designs.places()[0].name, None):
        with pytest.raises(MakerError):
            kept.designs.remove_folder("first", nowhere)
    assert folders(kept.designs) == ["Gifts"] and len(kept.designs.places()) == 3
    assert kept.designs.new_folder("first", "", "\u202eevil\n one") == "evil one"  # nothing that nobody can see
    assert kept.designs.new_folder("first", "", "Caf\u00e9") == "Café"
    with pytest.raises(MakerError, match="already something called"):
        kept.designs.new_folder("first", "", "CAFE\u0301")  # the same for a Mac, with the accent as a letter of its own


def test_moving_takes_the_folders_along(kept: Kept, tmp_path: Path, trash: Path) -> None:
    for group in ("Desk", "Gifts", "Empty"):
        kept.designs.new_folder("first", "", group)
    kept.designs.new_folder("first", kept.designs.new_folder("first", "Gifts", "Diwali"), "2026")
    for path, group in zip(kept.designs.places(), ("Desk", "Gifts/Diwali/2026", ""), strict=True):
        kept.designs.put(kept.designs.open(path.name), "first", group)
    before, where = kept.has(), names(kept.designs)
    assert kept.folder.use(str(new(tmp_path)), True)["left"] == 0
    assert kept.has() == before and names(kept.designs) == where and folders(kept.designs) == ["Desk", "Empty", "Gifts"]
    assert not (tmp_path / "old").exists() and everything(trash / "old") == before


def test_a_folder_that_holds_an_open_maker_is_not_one_itself(kept: Kept, tmp_path: Path) -> None:
    inside = new(new(tmp_path, "Documents"), "Things")
    Designs(inside, b"key").new("Somebody's vase")
    assert kept.folder.plan(str(tmp_path / "Documents"))["folder"] == str(tmp_path / "Documents" / "Open Maker")


def test_the_page_puts_a_design_into_a_folder_but_not_while_it_is_worked_on(tmp_path: Path) -> None:
    maker = Maker(tmp_path / "old", tmp_path / "settings")
    design = maker.designs.new("Tray")
    there = {"root": "first", "path": "Desk"}
    assert maker.post("/api/folders/new", {"root": "first", "path": "", "name": "Desk"})["path"] == "Desk"
    maker.turns[design.id] = None  # type: ignore[assignment]
    with pytest.raises(MakerError, match="still working"):
        maker.post("/api/folders/put", {"designs": [design.id], **there})
    maker.turns.clear()
    assert maker.post("/api/folders/put", {"designs": [design.id], **there})["designs"][0]["path"] == "Desk"
    said = maker.post("/api/folders/rename", {**there, "name": "Table"})
    assert said["path"] == said["designs"][0]["path"] == "Table"
    maker.engine.close()
