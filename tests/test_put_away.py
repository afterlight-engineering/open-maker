"""Deleting, bringing back, archiving, and making a second one."""

from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

import pytest
from conftest import Ask, needs_links

from open_maker.designs import Design, Designs
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.server import Maker
from open_maker.turn import Turn

SHAPE = [((0, 0, 0), (10, 0, 0), (0, 20, 5))]


def made(maker: Maker, title: str, versions: int = 2) -> Design:
    design = maker.designs.new(title)
    for at in range(1, versions + 1):
        maker.designs.add(design, Drawing(f"# {title} {at}", {}, {}, SHAPE, os.urandom(500), ()), f"Version {at}")
    maker.designs.say(design, {"who": "you", "text": title})
    maker.designs.goes_on(design, "claude-code", "its-conversation")
    return design


def files(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def titles(maker: Maker) -> list[str]:
    return sorted(one["title"] for one in maker.designs.all())


# Deleting


def test_a_deleted_design_comes_back_as_it_was(ask: Ask, maker: Maker) -> None:
    vase, tray = made(maker, "Vase"), made(maker, "Tray")
    maker.designs.new_folder("first", "", "Gifts")
    maker.designs.put(vase, "first", "Gifts")
    place, before = vase.folder, files(vase.folder)
    status, said = ask("/api/designs/delete", {"designs": [vase.id]})
    assert status == 200 and [one["title"] for one in said["data"]["designs"]] == ["Tray"] and said["data"]["deleted_ones"] == 1
    assert not place.exists()
    (one,) = ask("/api/deleted", {})[1]["data"]["deleted"]
    assert (one["title"], one["design"], one["from"]) == ("Vase", vase.id, "designs / Gifts") and one["bytes"] > 1000
    said = ask("/api/deleted/back", {"deleted": said["data"]["deleted"]})[1]["data"]
    assert said["back"] == [vase.id] and said["deleted_ones"] == 0
    assert files(place) == before and titles(maker) == ["Tray", "Vase"]
    again = maker.designs.open(vase.id)
    maker.designs.rename(again, "Tall vase", by_hand=True)  # and one can go on with it
    assert again.folder == place and tray.folder.is_dir()


def test_whoever_still_has_it_open_hears_that_it_is_deleted(ask: Ask, maker: Maker) -> None:
    vase = made(maker, "Vase")
    ask("/api/designs/delete", {"designs": [vase.id]})
    status, said = ask(f"/api/designs/{vase.id}")
    assert status == 410 and said["error"]["message"] == "“Vase” is deleted. You can bring it back in My projects, under Deleted."
    with pytest.raises(MakerError, match="“Vase” is deleted"):  # an AI, or a drawing that took a while
        maker.designs.add(vase, Drawing("# 3", {}, {}, SHAPE, b"", ()), "Third")
    assert not vase.folder.exists()


def test_its_place_or_its_folder_may_be_gone_when_it_comes_back(maker: Maker) -> None:
    vase = made(maker, "Vase")
    maker.designs.new_folder("first", "", "Gifts")
    maker.designs.put(vase, "first", "Gifts")
    copy = vase.folder.parent / "copy"
    shutil.copytree(vase.folder, copy)
    key = maker.designs.delete(vase)
    copy.rename(copy.parent / vase.id)  # somebody put one of the same name there, in Finder
    back = maker.designs.bring_back(key)
    assert back != vase.id and back.startswith(vase.id) and len(maker.designs.all()) == 2
    keys = [maker.designs.delete(maker.designs.open(one["id"])) for one in maker.designs.all()]
    maker.designs.remove_folder("first", "Gifts")
    assert len({maker.designs.bring_back(key) for key in keys}) == 2
    assert [one["path"] for one in maker.designs.all()] == ["", ""] and maker.designs.deleted() == []


def test_the_same_name_can_be_deleted_twice(maker: Maker) -> None:
    vase = made(maker, "Vase")
    shutil.copytree(vase.folder, maker.designs.folder / "kept")
    maker.designs.delete(vase)
    (maker.designs.folder / "kept").rename(maker.designs.folder / vase.id)
    maker.designs.delete(maker.designs.open(vase.id))
    assert [one["design"] for one in maker.designs.deleted()] == [vase.id, vase.id]


def test_only_removing_is_for_good_and_only_of_what_was_deleted(ask: Ask, maker: Maker) -> None:
    vase, tray = made(maker, "Vase"), made(maker, "Tray")
    key = maker.designs.delete(vase)
    for wrong in (tray.id, "../" + tray.id, "", "0" * 12, "..", key + "/.."):
        assert ask("/api/deleted/remove", {"deleted": [wrong]})[0] == 404
    for wrong in ([], None, key, [7]):
        assert ask("/api/deleted/remove", {"deleted": wrong})[0] == 422
    assert ask("/api/deleted/remove", {"deleted": [key]})[1]["data"] == {"deleted": []}
    assert files(maker.designs.folder / Designs.DELETED) == {} and titles(maker) == ["Tray"]
    assert ask(f"/api/designs/{vase.id}")[0] == 404


@needs_links
def test_a_link_among_the_deleted_leads_nowhere(maker: Maker, tmp_path: Path) -> None:
    vase, elsewhere = made(maker, "Vase"), tmp_path / "elsewhere"
    maker.designs.delete(vase)
    (maker.designs.folder / Designs.DELETED).rename(elsewhere)
    (maker.designs.folder / Designs.DELETED).symlink_to(elsewhere)
    assert maker.designs.deleted() == []
    with pytest.raises(MakerError):
        maker.designs.remove(next(elsewhere.iterdir()).name)
    assert files(elsewhere)


def test_when_it_cannot_be_deleted_it_is_still_there(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    vase = made(maker, "Vase")
    before = files(vase.folder)

    def fails(*_: object) -> None:
        raise OSError(13, "Permission denied")

    monkeypatch.setattr("open_maker.designs.os.rename", fails)
    with pytest.raises(MakerError, match="could not be deleted. It is still where it was"):
        maker.designs.delete(vase)
    assert files(vase.folder) == before and maker.designs.deleted() == [] and titles(maker) == ["Vase"]


def test_a_partial_delete_reports_what_can_be_undone(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    vase, tray, mug = (made(maker, title) for title in ("Vase", "Tray", "Mug"))
    delete = maker.designs.delete

    def locked(design: Design) -> str:
        if design.id == tray.id:
            raise MakerError(507, "not_deleted", "Tray could not be deleted.")
        return delete(design)

    monkeypatch.setattr(maker.designs, "delete", locked)
    status, said = ask("/api/designs/delete", {"designs": [vase.id, tray.id, mug.id]})
    assert status == 200
    result = said["data"]
    assert result["removed"] == [vase.id] and result["trouble"] == "Tray could not be deleted."
    assert result["deleted"] == [maker.designs.deleted()[0]["key"]] and titles(maker) == ["Mug", "Tray"]
    assert ask("/api/deleted/back", {"deleted": result["deleted"]})[1]["data"]["back"] == [vase.id]
    assert titles(maker) == ["Mug", "Tray", "Vase"]
    assert ask("/api/designs/delete", {"designs": [tray.id, mug.id]})[0] == 507


def test_an_ai_that_works_on_it_is_stopped_first(ask: Ask, maker: Maker) -> None:
    vase = made(maker, "Vase")
    turn = Turn(maker.engine, maker.designs, vase, maker.plugins, "Taller")
    maker.turns[vase.id] = turn

    def works() -> None:
        while not turn.stopped:
            time.sleep(0.01)
        maker._keep(turn, "claude-code")

    at_work = threading.Thread(target=works)
    at_work.start()
    status, said = ask("/api/designs/delete", {"designs": [vase.id]})
    at_work.join(5)
    assert status == 200 and said["data"]["stopped"] == 1 and said["data"]["designs"] == []
    maker.designs.bring_back(said["data"]["deleted"][0])
    assert maker.designs.talk(maker.designs.open(vase.id))[-1]["trouble"] == "You stopped it."


def test_one_that_does_not_stop_is_not_deleted(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("open_maker.server.STOP_SECONDS", 0.1)
    vase, tray = made(maker, "Vase"), made(maker, "Tray")
    maker.turns[vase.id] = Turn(maker.engine, maker.designs, vase, maker.plugins, "Taller")
    status, said = ask("/api/designs/delete", {"designs": [tray.id, vase.id]})
    assert status == 409 and "does not stop" in said["error"]["message"] and titles(maker) == ["Tray", "Vase"]
    maker.turns.clear()


def test_with_the_drive_gone_nothing_is_deleted(ask: Ask, maker: Maker, tmp_path: Path) -> None:
    vase = made(maker, "Vase")
    maker.designs.known = maker.designs.mark()
    maker.designs.folder.rename(tmp_path / "away")
    for path in ("/api/designs/delete", "/api/designs/archive"):
        assert ask(path, {"designs": [vase.id]})[0] == 503
    assert ask("/api/designs/duplicate", {"design": vase.id})[0] == 503
    assert not maker.designs.folder.exists() and (tmp_path / "away" / vase.id / "design.json").is_file()


# Archiving


def test_an_archived_one_stays_so_until_it_is_brought_back(ask: Ask, maker: Maker) -> None:
    vase, tray = made(maker, "Vase"), made(maker, "Tray")
    said = ask("/api/designs/archive", {"designs": [vase.id]})[1]["data"]
    assert {one["title"]: one["archived"] for one in said["designs"]} == {"Vase": True, "Tray": False}
    assert ask(f"/api/designs/{vase.id}")[0] == 200  # opening it does not bring it back
    maker.designs.add(vase, Drawing("# 3", {}, {}, SHAPE, b"", ()), "Third")
    assert Designs(maker.designs.folder, b"").open(vase.id).archived is True and tray.archived is False
    said = ask("/api/designs/archive", {"designs": [vase.id], "archived": False})[1]["data"]
    assert not any(one["archived"] for one in said["designs"])


# A second one


def test_a_second_one_has_the_versions_and_not_the_conversation(ask: Ask, maker: Maker) -> None:
    vase = made(maker, "Vase")
    maker.designs.new_folder("first", "", "Gifts")
    maker.designs.put(vase, "first", "Gifts")
    before = files(vase.folder)
    said = ask("/api/designs/duplicate", {"design": vase.id})[1]["data"]
    twin = maker.designs.open(said["design"])
    assert twin.id != vase.id and twin.title == "Vase 2" and twin.folder.parent.name == "Gifts"
    assert maker.designs.talk(twin) == [] and twin.sessions == {}
    assert {name: held for name, held in files(twin.folder).items() if "/" in name} == {name: held for name, held in before.items() if "/" in name}
    assert maker.designs.version(twin, 2).ours  # so its sizes can be changed
    maker.designs.add(twin, Drawing("# 3", {}, {}, SHAPE, b"", ()), "Third")
    assert files(vase.folder) == before
    assert [path.name for path in vase.folder.parent.iterdir() if path.name.startswith(".")] == []


def test_each_second_one_has_a_name_of_its_own(maker: Maker) -> None:
    vase, shelf = made(maker, "Vase"), made(maker, "Shelf 90")
    second = maker.designs.duplicate(vase)
    assert [maker.designs.duplicate(one).title for one in (vase, second, shelf)] == ["Vase 3", "Vase 4", "Shelf 90 2"]
    long = maker.designs.duplicate(made(maker, "x" * 80, 1))
    assert len(long.title) <= 80 and long.title.endswith(" 2")


def test_a_full_disk_leaves_no_half_of_a_second_one(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    vase = made(maker, "Vase")
    copies, times = shutil.copytree, []

    def full(*given: object, **more: object) -> object:
        times.append(1)
        if len(times) == 2:
            raise OSError(28, "No space left on device")
        return copies(*given, **more)  # type: ignore[arg-type]

    monkeypatch.setattr("open_maker.designs.shutil.copytree", full)
    with pytest.raises(MakerError, match="could not be duplicated"):
        maker.designs.duplicate(vase)
    assert [path.name for path in maker.designs.folder.iterdir() if path.is_dir()] == [vase.id]


def test_the_list_says_how_large_each_one_is(maker: Maker) -> None:
    made(maker, "Vase")
    maker.designs.new("Nothing yet")
    assert {one["title"]: one["size_mm"] for one in maker.designs.all()} == {"Vase": [10.0, 20.0, 5.0], "Nothing yet": None}
