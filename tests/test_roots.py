"""Several folders beside each other, each with folders in folders. A design is moved between them and between disks, a drive is pulled out, and none may get lost."""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import TRAY, Ask, draws
from test_folder import Kept, disk, everything, kept, leftovers, new, on_a_mac, trash  # noqa: F401 - they are fixtures

from open_maker import folder as module
from open_maker import roots as beside
from open_maker.designs import Design, Designs
from open_maker.engine.errors import MakerError
from open_maker.folder import shown
from open_maker.roots import Roots
from open_maker.server import Maker


class Shelf(Kept):
    """With the folders that were added, as the next start finds them."""

    def start(self) -> Shelf:
        super().start()
        self.roots = Roots(self.settings, self.designs, shown)
        self.folder.sweep()
        return self

    def titled(self, title: str) -> Design:
        return self.designs.open(next(one["id"] for one in self.designs.all() if one["title"] == title))

    def where(self) -> dict[str, tuple[str, str]]:
        names = {one["id"]: one["name"] for one in self.roots.describe()}
        return {one["title"]: (names[one["root"]], one["path"]) for one in self.designs.all()}


@pytest.fixture
def shelf(tmp_path: Path) -> Shelf:
    made = Shelf(tmp_path)
    for title in ("Phone stand", "Desk tray"):
        made.draws(title)
    return made


# The list


def test_a_folder_is_added_as_it_is_and_the_next_start_knows_it(shelf: Shelf, tmp_path: Path) -> None:
    clients = new(tmp_path, "Clients")
    (clients / "letter.txt").write_text("Dear", encoding="utf-8")
    Designs(new(new(clients, "Maya"), "2026"), b"key").new("Vase")
    first = shelf.settings.get("designs")
    said = shelf.roots.add(str(clients))
    assert said["path"] == "" and [(one["name"], one["there"]) for one in shelf.roots.describe()] == [("old", True), ("Clients", True)]
    assert shelf.where() == {"Vase": ("Clients", "Maya/2026"), "Phone stand": ("old", ""), "Desk tray": ("old", "")}
    assert sorted(path.name for path in clients.iterdir()) == [".open-maker.json", "Maya", "letter.txt"]
    made = shelf.designs.new("Lamp", said["root"], "Maya")
    assert made.folder.parent == clients / "Maya"
    before = shelf.where()
    assert shelf.start().where() == before and shelf.settings.get("designs") == first  # which is all that an older Open Maker looks at


def test_a_folder_in_one_that_is_there_already_is_only_shown(shelf: Shelf, tmp_path: Path) -> None:
    inside = new(new(shelf.designs.folder, "Gifts"), "Diwali")
    assert shelf.roots.add(str(inside)) == {"root": "first", "path": "Gifts/Diwali"} and shelf.roots.add(str(shelf.designs.folder)) == {"root": "first", "path": ""}
    assert len(shelf.roots.describe()) == 1 and not (inside / ".open-maker.json").exists()


def test_a_folder_that_makes_no_sense_is_refused(shelf: Shelf, tmp_path: Path) -> None:
    (tmp_path / "file.txt").touch()
    design = shelf.titled("Desk tray").folder
    shutil.copytree(design, tmp_path / "copy")
    wrong = (None, "", "relative", str(tmp_path / "nowhere"), str(tmp_path / "file.txt"), str(tmp_path), "/", str(tmp_path / "settings"), str(new(tmp_path, ".secret")), str(new(tmp_path, "Some.app")), str(tmp_path / "copy"))
    for one in wrong:
        with pytest.raises(MakerError):
            shelf.roots.add(one)
    assert len(shelf.roots.describe()) == 1 and shelf.settings.get("folders") is None and not list(tmp_path.glob("*/.open-maker.json"))[1:]


def test_taking_one_out_deletes_nothing_and_it_can_come_back(shelf: Shelf, tmp_path: Path) -> None:
    clients = new(tmp_path, "Clients")
    root = shelf.roots.add(str(clients))["root"]
    shelf.designs.new("Vase", root)
    before = everything(clients)
    shelf.roots.remove(root)
    assert "Vase" not in shelf.where() and everything(clients) == before and shelf.start().settings.get("folders") is None
    shelf.roots.add(str(clients))
    assert shelf.where()["Vase"] == ("Clients", "")
    with pytest.raises(MakerError, match="so it stays"):
        shelf.roots.remove("first")
    with pytest.raises(MakerError, match="not in the list"):
        shelf.roots.remove(root)


def test_one_that_was_renamed_is_the_same_one_when_it_is_added_again(shelf: Shelf, tmp_path: Path) -> None:
    root = shelf.roots.add(str(new(tmp_path, "Clients")))["root"]
    shelf.designs.new("Vase", root)
    os.rename(tmp_path / "Clients", tmp_path / "Customers")
    assert [one["there"] for one in shelf.roots.describe()] == [True, False]
    assert shelf.roots.add(str(tmp_path / "Customers")) == {"root": root, "path": ""}
    assert shelf.where()["Vase"] == ("Customers", "") and len(shelf.start().roots.describe()) == 2


def test_a_folder_that_holds_another_one_shows_each_design_once(shelf: Shelf, tmp_path: Path) -> None:
    outer = new(tmp_path, "Outer")
    inner = new(outer, "Inner")
    first = shelf.roots.add(str(inner))["root"]
    shelf.designs.new("Vase", first)
    root = shelf.roots.add(str(outer))["root"]
    assert shelf.where()["Vase"] == ("Inner", "") and shelf.designs.look(root, "")["folders"] == []
    os.rename(inner, new(outer, "Deep") / "Inner")
    assert shelf.roots.add(str(outer / "Deep" / "Inner")) == {"root": first, "path": ""} and len(shelf.roots.describe()) == 3
    for does in (lambda: shelf.designs.rename_folder(root, "Deep", "Deeper"), lambda: shelf.designs.rename_folder(first, "", "Other")):
        with pytest.raises(MakerError, match="stands in the list by itself"):
            does()
    assert shelf.where()["Vase"] == ("Inner", "")


# Folders in folders


def test_one_level_after_the_other_and_only_what_a_person_takes_for_a_folder(shelf: Shelf, tmp_path: Path) -> None:
    designs, top = shelf.designs, shelf.designs.folder
    for name in ("Folder 10", "Folder 2", ".hidden", "Photo.app"):
        new(top, name)
    if sys.platform != "win32":  # there only an administrator may make one
        (top / "link").symlink_to(tmp_path / "trash")
    assert designs.new_folder("first", "Folder 2", "Diwali") == "Folder 2/Diwali" and designs.new_folder("first", "Folder 2/Diwali", "2026") == "Folder 2/Diwali/2026"
    designs.put(shelf.titled("Desk tray"), "first", "Folder 2/Diwali/2026")
    said = designs.look("first", "")
    assert [(one["name"], one["path"], one["more"]) for one in said["folders"]] == [("Folder 2", "Folder 2", True), ("Folder 10", "Folder 10", False)]
    assert [one["title"] for one in said["designs"]] == ["Phone stand"]
    deep = designs.look("first", "Folder 2/Diwali/2026")
    assert deep["folders"] == [] and [(one["title"], one["path"]) for one in deep["designs"]] == [("Desk tray", "Folder 2/Diwali/2026")]
    assert designs.look("first", "Folder 2/Diwali")["folders"][0]["more"] is False  # a design is no folder to go into
    for path in ("..", "Folder 2/..", ".hidden", "link", "nowhere", "Folder 2//Diwali", "/", deep["designs"][0]["path"] + "/" + deep["designs"][0]["id"], None, 3):
        with pytest.raises(MakerError):
            designs.look("first", path)
    with pytest.raises(MakerError):
        designs.look("nobody", "")


def test_a_design_that_is_open_goes_along_when_a_folder_far_above_it_gets_another_name(shelf: Shelf) -> None:
    designs = shelf.designs
    designs.new_folder("first", designs.new_folder("first", "", "Gifts"), "Diwali")
    tray = shelf.titled("Desk tray")
    designs.put(tray, "first", "Gifts/Diwali")
    assert designs.rename_folder("first", "Gifts", "Presents") == "Presents"
    designs.say(tray, {"who": "you", "text": "Still here"})
    assert tray.folder.is_relative_to(designs.folder / "Presents") and shelf.where()["Desk tray"] == ("old", "Presents/Diwali") and not (designs.folder / "Gifts").exists()


def test_a_copy_somewhere_else_never_takes_the_place_of_the_one_that_is_open(shelf: Shelf, tmp_path: Path) -> None:
    root = shelf.roots.add(str(new(tmp_path, "Clients")))["root"]
    vase = shelf.designs.new("Vase", root)
    shutil.copytree(vase.folder, shelf.designs.folder / vase.id)  # the first folder is read first
    assert shelf.designs.open(vase.id) is vase and vase.folder.parent.name == "Clients"
    ids = {one["root"]: one["id"] for one in shelf.designs.all() if one["title"] == "Vase"}
    assert ids[root] == vase.id != ids["first"]
    shelf.designs.rename(shelf.designs.open(ids["first"]), "The copy", by_hand=True)
    assert vase.title == "Vase" and shelf.where() == {**shelf.where(), "Vase": ("Clients", ""), "The copy": ("old", "")}


# What takes long


def test_a_large_folder_is_read_beside_and_what_is_done_here_counts_at_once(shelf: Shelf, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clients = new(tmp_path, "Clients")
    late = Designs(new(clients, "Late"), b"key").new("Late one")
    root = shelf.roots.add(str(clients))["root"]
    goes, reads = threading.Event(), beside.folders_in

    def slowly(folder: Path) -> list[Path]:
        if folder.name == "Late":
            goes.wait(20)
        return reads(folder)

    monkeypatch.setattr(beside, "folders_in", slowly)
    monkeypatch.setattr(beside, "WAITS", 0.05)
    begun = time.monotonic()
    assert set(shelf.where()) == {"Phone stand", "Desk tray"} and shelf.designs.reading and time.monotonic() - begun < 5
    vase = shelf.designs.new("Vase", root)
    tray = shelf.titled("Desk tray")
    shelf.designs.put(tray, root)
    assert shelf.where() == {"Phone stand": ("old", ""), "Desk tray": ("Clients", ""), "Vase": ("Clients", "")}
    shelf.designs.delete(vase)
    threading.Timer(0.3, goes.set).start()
    assert shelf.designs.open(late.id).title == "Late one"  # whoever asks for one that isn't found yet waits for it
    assert shelf.where() == {"Phone stand": ("old", ""), "Desk tray": ("Clients", ""), "Late one": ("Clients", "Late")} and not shelf.designs.reading


def test_a_folder_that_took_long_is_not_read_anew_each_time(shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(beside, "QUICK", -1)
    assert len(shelf.designs.all()) == 2
    monkeypatch.setattr(beside, "walk", lambda *_: pytest.fail("It was read again"))
    assert len(shelf.designs.all()) == 2 and not shelf.designs.reading


# To another folder, and to another disk


def test_a_design_goes_to_another_folder_and_back(shelf: Shelf, tmp_path: Path) -> None:
    root = shelf.roots.add(str(new(tmp_path, "Clients")))["root"]
    tray = shelf.titled("Desk tray")
    before = everything(shelf.designs.folder)[tray.id]
    shelf.designs.put(tray, root)
    assert everything(tmp_path / "Clients") == {tray.id: before} and not (shelf.designs.folder / tray.id).exists()
    shelf.designs.put(shelf.start().titled("Desk tray"), "first")
    assert everything(shelf.designs.folder)[tray.id] == before and everything(tmp_path / "Clients") == {}


@on_a_mac
def test_a_design_goes_to_another_disk_and_the_old_one_into_the_trash(shelf: Shelf, disk: Callable[..., Path], trash: Path) -> None:  # noqa: F811
    stick = disk("Stick", kind="ExFAT", megabytes=20)
    root = shelf.roots.add(str(stick))["root"]
    tray = shelf.titled("Desk tray")
    before, old = everything(shelf.designs.folder)[tray.id], tray.folder
    shelf.designs.new_folder(root, "", "Kitchen")
    shelf.designs.put(tray, root, "Kitchen")
    assert everything(stick) == {tray.id: before} and tray.folder == stick / "Kitchen" / tray.id
    assert not old.exists() and (trash / tray.id / "design.json").is_file() and leftovers(stick / "Kitchen") == [] == shelf.designs.deleted()
    shelf.designs.say(tray, {"who": "you", "text": "Hello from the stick"})  # and it goes on there
    shelf.designs.put(tray, "first")
    assert everything(stick) == {} and len(shelf.designs.talk(shelf.start().titled("Desk tray"))) == 2


@on_a_mac
def test_without_a_trash_the_old_one_lies_among_the_deleted_ones(shelf: Shelf, disk: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    root = shelf.roots.add(str(disk("Stick")))["root"]
    monkeypatch.setattr(module, "TRASH", ("/nowhere/trash",))
    tray = shelf.titled("Desk tray")
    shelf.designs.put(tray, root)
    (left,) = shelf.designs.deleted()
    assert (left["title"], left["from"]) == ("Desk tray", "old") and shelf.where()["Desk tray"] == ("Stick", "") and len(shelf.where()) == 2


@on_a_mac
@pytest.mark.parametrize("at", ["_copy", "_signs", "_put", "_sync"])
def test_a_drive_that_is_pulled_out_in_the_middle_costs_nothing(shelf: Shelf, disk: Callable[..., Path], monkeypatch: pytest.MonkeyPatch, trash: Path, at: str) -> None:  # noqa: F811
    stick = disk("Stick")
    root = shelf.roots.add(str(stick))["root"]
    tray, before, does, pulled = shelf.titled("Desk tray"), everything(shelf.designs.folder), getattr(module, at), []

    def pulls(*given: object, **more: object) -> object:
        if not pulled:
            pulled.append(1)
            disk.pull(stick)  # type: ignore[attr-defined]
        return does(*given, **more)

    monkeypatch.setattr(module, at, pulls)
    with pytest.raises(MakerError, match="The design is still in"):
        shelf.designs.put(tray, root)
    assert pulled and everything(shelf.designs.folder) == before and not list(trash.iterdir())
    monkeypatch.setattr(module, at, does)
    assert tray.folder.parent == shelf.designs.folder and shelf.where() == {"Phone stand": ("old", ""), "Desk tray": ("old", "")}
    assert [one["there"] for one in shelf.roots.describe()] == [True, False]
    shelf.designs.say(tray, {"who": "you", "text": "Here I am"})
    assert sorted(shelf.start().where()) == ["Desk tray", "Phone stand"]
    disk("Stick")  # plugged in again
    assert sorted(shelf.where()) == ["Desk tray", "Phone stand"] and everything(shelf.designs.folder).keys() == before.keys()
    shelf.designs.put(shelf.titled("Desk tray"), root)
    assert shelf.where()["Desk tray"] == ("Stick", "")


@on_a_mac
def test_a_drive_that_is_not_plugged_in_keeps_its_place_and_the_rest_works(shelf: Shelf, disk: Callable[..., Path], tmp_path: Path) -> None:  # noqa: F811
    stick = disk("Stick")
    root = shelf.roots.add(str(stick))["root"]
    vase = shelf.designs.new("Vase", root)
    before = everything(stick)
    disk.pull(stick)  # type: ignore[attr-defined]
    assert [(one["name"], one["there"]) for one in shelf.roots.describe()] == [("old", True), ("Stick", False)] and sorted(shelf.where()) == ["Desk tray", "Phone stand"]
    for does in (lambda: shelf.designs.say(vase, {"who": "you", "text": "?"}), lambda: shelf.designs.new("Lamp", root), lambda: shelf.designs.look(root, ""), lambda: shelf.designs.put(shelf.titled("Desk tray"), root), lambda: shelf.designs.put(vase, "first")):
        with pytest.raises(MakerError, match="is not there"):
            does()
    shelf.designs.new("Lamp")  # and the first folder doesn't mind
    stick.mkdir(exist_ok=True)
    (stick / ".open-maker.json").write_text(json.dumps({"format": 1, "id": "another"}), encoding="utf-8")  # another drive of the same name
    assert [one["there"] for one in shelf.start().roots.describe()] == [True, False]
    with pytest.raises(MakerError, match="is not there"):
        shelf.designs.new("Wrong place", root)
    assert [path.name for path in stick.iterdir()] == [".open-maker.json"]
    shutil.rmtree(stick)
    disk("Stick")
    assert everything(stick) == before and shelf.where()["Vase"] == ("Stick", "")


def test_a_copy_that_was_cut_off_is_swept_away_at_the_next_start_and_nothing_else(shelf: Shelf, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clients = new(tmp_path, "Clients")
    root, tray, copies = shelf.roots.add(str(clients))["root"], shelf.titled("Desk tray"), module._copy
    before = everything(shelf.designs.folder)

    class PowerCut(BaseException):
        pass

    def cut(one: Path, to: Path) -> None:
        copies(one, to)
        raise PowerCut

    monkeypatch.setattr("open_maker.designs._disk", lambda path: "another" if path.is_relative_to(clients) else "this")
    monkeypatch.setattr(module, "_copy", cut)
    with pytest.raises(PowerCut):
        shelf.designs.put(tray, root)
    assert len(leftovers(clients)) == 1
    mine = new(clients, f"{module.STAGING}of my own")
    shelf.start()
    assert leftovers(clients) == [mine.name] and everything(shelf.designs.folder) == before and everything(clients) == {}


@on_a_mac
def test_a_full_disk_changes_nothing(shelf: Shelf, disk: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    shelf.draws("A large one", 4_000_000)
    stick = disk("Stick")
    root, before = shelf.roots.add(str(stick))["root"], everything(shelf.designs.folder)
    for room in (0, -(10**9)):  # and once it only finds out in the middle
        monkeypatch.setattr(module, "ROOM_TO_SPARE", room)
        with pytest.raises(MakerError, match="not enough room.*still in"):
            shelf.designs.put(shelf.titled("A large one"), root)
        assert everything(shelf.designs.folder) == before and everything(stick) == {} and leftovers(stick) == []


def test_two_of_the_same_name_do_not_push_each_other_out(shelf: Shelf, tmp_path: Path) -> None:
    clients = new(tmp_path, "Clients")
    root, tray = shelf.roots.add(str(clients))["root"], shelf.titled("Desk tray")
    shutil.copytree(tray.folder, clients / tray.folder.name)
    before = everything(clients)
    with pytest.raises(MakerError, match="“Desk tray” can't be moved: there is already a folder"):
        shelf.designs.put(tray, root)
    assert everything(clients) == before and tray.folder.is_dir()


def test_several_go_together_or_not_at_all(ask: Ask, maker: Maker, tmp_path: Path) -> None:
    clients = new(tmp_path, "Clients")
    root = maker.roots.add(str(clients))["root"]
    vase, tray, lamp = (maker.designs.new(title) for title in ("Vase", "Tray", "Lamp"))
    (clients / tray.folder.name).mkdir()
    several = {"designs": [vase.id, tray.id, lamp.id], "root": root, "path": ""}
    status, said = ask("/api/folders/put", several)
    assert status == 409 and "“Tray” can't be moved" in said["error"]["message"] and list(clients.glob("*/design.json")) == []
    (clients / tray.folder.name).rmdir()
    maker.turns[lamp.id] = object()  # type: ignore[assignment]  # its AI is at work
    status, said = ask("/api/folders/put", several)
    assert status == 409 and "still working on “Lamp”" in said["error"]["message"] and list(clients.glob("*/design.json")) == []
    maker.turns.clear()
    said = ask("/api/folders/put", several)[1]["data"]
    assert said["moved"] == several["designs"] and said["trouble"] == "" and len(list(clients.glob("*/design.json"))) == 3


def test_when_one_fails_in_the_middle_it_says_which_ones_have_gone(ask: Ask, maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clients = new(tmp_path, "Clients")
    root = maker.roots.add(str(clients))["root"]
    vase, tray, lamp = (maker.designs.new(title) for title in ("Vase", "Tray", "Lamp"))
    puts = maker.designs.put

    def full(design: Design, *to: Any) -> None:
        if design is tray:
            raise MakerError(507, "not_moved", "There is not enough room.")
        puts(design, *to)

    monkeypatch.setattr(maker.designs, "put", full)
    status, said = ask("/api/folders/put", {"designs": [vase.id, tray.id, lamp.id], "root": root, "path": ""})
    assert status == 200 and said["data"]["moved"] == [vase.id] and said["data"]["trouble"] == "There is not enough room."
    assert {one["title"]: one["root"] == root for one in said["data"]["designs"]} == {"Vase": True, "Tray": False, "Lamp": False}
    assert ask("/api/folders/put", {"designs": [tray.id, vase.id], "root": root, "path": ""})[0] == 507  # the very first one


def test_a_deleted_one_comes_back_into_the_folder_it_was_in(shelf: Shelf, tmp_path: Path) -> None:
    root = shelf.roots.add(str(new(tmp_path, "Clients")))["root"]
    deep = shelf.designs.new_folder(root, shelf.designs.new_folder(root, "", "Maya"), "2026")
    vase = shelf.designs.new("Vase", root, deep)
    key = shelf.designs.delete(vase)
    assert shelf.designs.deleted()[0]["from"] == "Clients / Maya / 2026" and (tmp_path / "Clients" / ".deleted" / key).is_dir()
    assert shelf.start().designs.bring_back(key) == vase.id and shelf.where()["Vase"] == ("Clients", "Maya/2026")
    key = shelf.designs.delete(shelf.titled("Vase"))
    shelf.designs.remove_folder(root, deep)
    shelf.designs.bring_back(key)  # its folder is gone, so it lies at the top of the same one
    assert shelf.where()["Vase"] == ("Clients", "")


def test_one_of_the_others_can_become_the_first_one(shelf: Shelf, tmp_path: Path) -> None:
    clients = new(tmp_path, "Clients")
    shelf.designs.new("Vase", shelf.roots.add(str(clients))["root"])
    shelf.folder.use(str(clients), True)
    assert [one["name"] for one in shelf.roots.describe()] == ["Clients"] and len(shelf.where()) == 3
    assert shelf.start().settings.get("folders") is None and len(shelf.where()) == 3


# What the page asks for


def test_the_page_can_do_all_of_it(ask: Ask, maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = ask("/api/designs")[1]["data"]
    assert (said["roots"], said["reading"], said["deleted_ones"]) == ([{"id": "first", "name": "designs", "shown": str(tmp_path / "designs"), "there": True}], False, 0)
    clients = new(tmp_path, "Clients")
    monkeypatch.setattr(maker.folder, "ask", lambda _what: None)
    assert ask("/api/roots/ask", {})[1]["data"]["added"] is None
    monkeypatch.setattr(maker.folder, "ask", lambda _what: str(clients))
    said = ask("/api/roots/ask", {})[1]["data"]
    root = said["added"]["root"]
    assert [one["name"] for one in said["roots"]] == ["designs", "Clients"] and ask("/api/roots/add", {"folder": str(clients)})[1]["data"]["added"] == {"root": root, "path": ""}
    assert ask("/api/folders/new", {"root": root, "path": "", "name": "Maya"})[1]["data"]["path"] == "Maya"
    vase, tray = maker.designs.new("Vase"), maker.designs.new("Tray")
    there = {"root": root, "path": "Maya"}
    said = ask("/api/folders/put", {"designs": [vase.id, tray.id], **there})[1]["data"]
    assert {(one["root"], one["path"]) for one in said["designs"]} == {(root, "Maya")}
    assert {one["title"] for one in ask("/api/folders/look", there)[1]["data"]["designs"]} == {"Vase", "Tray"}
    assert ask("/api/folders/remove", there)[0] == 409 and ask("/api/folders/rename", {**there, "name": "Asha"})[1]["data"]["path"] == "Asha"
    assert ask("/api/folders/put", {"designs": [vase.id], "root": root, "path": "Maya"})[0] == 404
    shown_in = []
    monkeypatch.setattr("open_maker.server.subprocess.run", lambda command, **_: shown_in.append(command[-1]))
    monkeypatch.setattr("open_maker.server.os.startfile", lambda folder: shown_in.append(str(folder)), raising=False)  # only Windows has it
    ask("/api/folders/show", {"root": root, "path": "Asha"})
    assert shown_in in ([str(clients / "Asha")], [])
    assert [one["name"] for one in ask("/api/roots/remove", {"root": root})[1]["data"]["roots"]] == ["designs"]
    assert ask("/api/folders/nonsense", {})[0] == 404 and ask("/api/groups/new", {"name": "x"})[0] == 404


@draws
def test_a_new_design_lies_in_the_folder_that_is_open(ask: Ask, maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = maker.roots.add(str(new(tmp_path, "Clients")))["root"]
    maker.designs.new_folder(root, "", "Maya")
    drawn = maker.engine.draw(TRAY)
    monkeypatch.setattr(maker.ours, "drawn", lambda _name: ("Tray", drawn))
    monkeypatch.setattr(maker.ours, "all", lambda: [{"name": "tray", "colour": ""}])
    said = ask("/api/examples", {"name": "tray", "root": root, "path": "Maya"})[1]["data"]
    assert maker.designs.open(said["design"]["id"]).folder.parent == tmp_path / "Clients" / "Maya"
    assert ask("/api/examples", {"name": "tray", "root": root, "path": "Nowhere"})[1]["data"]["design"]["id"] == said["design"]["id"]  # untouched, so it is this one
