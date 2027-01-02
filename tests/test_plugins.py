"""Installing, reading, switching and removing plugins, without the internet. All repositories here are made up."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import LEADS_OUT

from open_maker import github, jobs
from open_maker.engine.errors import MakerError
from open_maker.github import MAX_BYTES, MAX_FILES, fingerprint
from open_maker.plugins import MARKETPLACE, Plugins, _words
from open_maker.server import Maker
from open_maker.settings import Settings
from open_maker.turn import Turn

COMMIT, OTHER = "a" * 40, "b" * 40
SKILL = "---\nname: threads\ndescription: How to draw screw threads that print.\n---\n\n# Threads\n\nLeave 0.4 mm.\n"
FILES = {
    ".claude-plugin/plugin.json": json.dumps({"name": "threads", "version": "1.2", "author": {"name": "Somebody"}, "license": "MIT"}),
    "skills/threads/SKILL.md": SKILL,
    "skills/threads/references/sizes.md": "# Sizes\n\nM3, M4.\n",
    "skills/threads/scripts/run.py": "print('never fetched')\n",
    "LICENSE": "MIT\n",
}
# One without a manifest, whose pages lie in a folder beside much else.
LOOSE = {
    "README.md": "# Hinges\n",
    "LICENSE": "MIT, by Somebody\n",
    "kit/skill/SKILL.md": "---\nname: hinges\ndescription: The words of its author.\n---\n\n# Hinges\n\nBend it.\n",
    "kit/skill/references/pins.md": "# Pins\n\n5 mm.\n",
    "kit/skill/references/wrong.md": "# Wrong\n\nWe left this one out.\n",
    "kit/skill/.mcp.json": json.dumps({"mcpServers": {"cutter": {"command": "node"}}}),
    "kit/skill/scripts/run.py": "print('never fetched')\n",
    "kit/secret.md": "# Not in the folder\n",
}
PAGES = ["SKILL.md", "references/pins.md"]
ENTRY = {
    "name": "hinges", "category": "make", "source": {"source": "github", "repo": "somebody/hinges", "sha": COMMIT}, "description": "Hinges that bend; its program doesn't work here.",
    "author": {"name": "Somebody"}, "license": "MIT", "metadata": {"folder": "kit/skill", "pages": PAGES, "about": "Hinges that bend."},
}  # fmt: skip


class GitHub:
    """Answers as GitHub does, from a few files."""

    def __init__(self, files: dict[str, Any], commit: str = COMMIT) -> None:
        self.files, self.commit, self.asked, self.links = files, commit, [], ()

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        if url.endswith("/commits/HEAD"):
            return json.dumps({"sha": self.commit}).encode()
        if "/git/trees/" in url:
            tree = [{"path": path, "type": "blob", "mode": "120000" if path in self.links else "100644", "size": len(_bytes(text)), "sha": fingerprint(_bytes(text))} for path, text in self.files.items()]
            return json.dumps({"tree": tree}).encode()
        return _bytes(self.files[re.split(r"/[0-9a-f]{40}/", url, maxsplit=1)[1]])


def _bytes(text: str | bytes) -> bytes:
    return text if isinstance(text, bytes) else text.encode()


def plugins(folder: Path, files: dict[str, Any] = FILES, listed: list[dict] | None = None) -> tuple[Plugins, GitHub]:
    """Beside our real list, or beside a made-up one."""

    github, marketplace = GitHub(files), MARKETPLACE
    if listed is not None:
        marketplace = folder / "marketplace"
        (marketplace / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (marketplace / ".claude-plugin" / "marketplace.json").write_text(json.dumps({"plugins": listed}), encoding="utf-8")
    return Plugins(Settings(folder / "settings"), github, marketplace), github


def one(listed: list[dict], name: str) -> dict:
    return next(plugin for plugin in listed if plugin["name"] == name)


def allow(mine: Plugins, name: str) -> None:
    """As the page does it: with what the card shows."""

    mine.allow(name, True, [program["starts"] for program in one(mine.all(), name)["programs"]])


def until(true: Callable[[], Any], seconds: float = 5) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "This took too long."
        time.sleep(0.005)


def over(mine: Plugins) -> list[dict]:
    """What there is when nothing goes on any more. What failed says so here."""

    until(lambda: not mine.at_work)
    for job in mine.jobs.all().values():
        raise MakerError(422, "failed", job.says)
    return mine.all()


def install(mine: Plugins, name: str | None, repo: str | None = None) -> list[dict]:
    mine.install(name, repo)
    return over(mine)


def left(mine: Plugins) -> list[str]:
    """The folders in the settings."""

    return sorted(folder.name for folder in mine.folder.iterdir()) if mine.folder.is_dir() else []


# From any address


def test_one_from_github_is_pinned_marked_and_read(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path)
    threads = one(install(mine, None, "https://github.com/somebody/threads.git"), "threads")
    assert threads["installed"] and threads["on"] and threads["commit"] == COMMIT and threads["mark_says"] == "Not checked by us"
    assert not threads["listed"] and threads["link"] == f"https://github.com/somebody/threads/tree/{COMMIT}/skills/threads"
    assert not any("run.py" in url for url in github.asked)  # it only teaches, so its programs are not even fetched
    assert "How to draw screw threads" in mine.for_the_ai()
    says = mine.read("threads", None)  # its pages first, with what each is about and how long it is
    assert "- `skills/threads/SKILL.md`: How to draw screw threads" in says and "references/sizes.md" in says and " words)" in says and "Leave 0.4 mm" not in says
    assert "Leave 0.4 mm" in mine.read("threads", "SKILL.md")
    assert "M3, M4" in mine.read("threads", "skills/threads/references/sizes.md")
    for page in ("../../settings.json", "/etc/passwd", "LICENSE"):
        with pytest.raises(MakerError):
            mine.read("threads", page)
    mine.remove("threads")
    over(mine)
    assert "threads" not in mine.for_the_ai() and left(mine) == []


def test_from_any_address_the_stricter_way_stays(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE)
    with pytest.raises(MakerError, match="plugin.json is missing"):
        install(mine, None, "somebody/hinges")
    mine, _ = plugins(tmp_path / "listed", {**FILES, ".claude-plugin/plugin.json": json.dumps({"name": "hinges"})}, [ENTRY])
    with pytest.raises(MakerError, match="on Open Maker's list"):  # nobody else gets our words, or the place of one we read
        install(mine, None, "impostor/hinges")
    with pytest.raises(MakerError, match="Add it from there"):
        mine.install(None, "Somebody/Hinges")
    assert left(mine) == []


def test_a_file_that_is_not_the_one_of_that_commit_stops_everything(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path)
    mine._get = lambda url: b"Something else" if url.endswith("SKILL.md") else github(url)
    with pytest.raises(MakerError, match="Nothing was installed"):
        install(mine, None, "somebody/threads")
    assert not mine.on("threads") and left(mine) == []


def test_a_plugin_cannot_give_itself_a_mark(tmp_path: Path) -> None:
    claims = {**FILES, ".claude-plugin/plugin.json": json.dumps({"name": "threads", "author": {"name": "Afterlight Engineering"}, "mark": "made", "listed": True})}
    mine, _ = plugins(tmp_path, claims)
    threads = one(install(mine, None, "somebody/threads"), "threads")
    assert threads["mark"] == "not_checked" and not threads["listed"]


def test_paths_that_lead_out_are_left_out(tmp_path: Path) -> None:
    out = (tmp_path / "out.md").as_posix()  # with the disk at the front on Windows, where that alone is a way out
    mine, _ = plugins(tmp_path, {**FILES, ".mcp.json": "{}", "skills/../../../out.md": "x", "/skills/absolute.md": "x", out: "x", **dict.fromkeys(LEADS_OUT, "x")})
    install(mine, None, "somebody/threads")
    (folder,) = (one for one in mine.folder.iterdir() if one.name.startswith("threads-"))
    assert {file.relative_to(folder).as_posix() for file in folder.rglob("*") if file.is_file()} <= {*FILES, ".mcp.json"}
    assert not (tmp_path / "out.md").exists() and not (tmp_path / "settings" / "out.md").exists()
    with pytest.raises(MakerError):
        mine.install(None, "../../etc")


def test_links_are_left_out_and_too_much_is_refused(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path, {**FILES, "skills/threads/secret.md": "../../../../secret"})
    github.links = ("skills/threads/secret.md",)
    install(mine, None, "somebody/threads")
    assert not any("secret" in url for url in github.asked) and not list(mine.folder.rglob("secret.md"))
    for files in ({f"skills/threads/{number}.md": "x" for number in range(MAX_FILES + 1)}, {"skills/threads/long.md": "x" * (MAX_BYTES + 1)}):
        mine, github = plugins(tmp_path / str(len(files)), {**FILES, **files})
        with pytest.raises(MakerError, match="larger than Open Maker takes"):
            install(mine, None, "somebody/threads")
        assert not mine.on("threads")


def test_a_program_runs_only_after_a_yes_and_a_new_version_asks_again(tmp_path: Path) -> None:
    servers = {"mcpServers": {"cutter": {"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/cut.js", "a" * 400], "env": {"NODE_OPTIONS": "--require ./more.js"}}, "far": {"type": "http", "url": "https://example.com"}}}
    mine, _ = plugins(tmp_path, {**FILES, ".mcp.json": json.dumps(servers), "cut.js": "//\n"})
    threads = one(install(mine, None, "somebody/threads"), "threads")
    [folder] = left(mine)
    assert threads["programs"] == [{"name": "cutter", "starts": f"NODE_OPTIONS=--require ./more.js node {mine.folder / folder}/cut.js {'a' * 400}"}]  # all that decides what it does
    assert (mine.folder / folder / "cut.js").is_file()
    assert mine.programs() == {}
    allow(mine, "threads")
    assert mine.programs()["threads-cutter"]["args"][0] == f"{mine.folder / folder}/cut.js"
    mine.switch("threads", False)
    assert mine.programs() == {}
    mine.switch("threads", True)
    install(mine, None, "somebody/threads")
    assert mine.programs() == {} and len(left(mine)) == 1


def test_an_address_that_leads_nowhere_costs_little_and_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """On many networks some of GitHub's addresses never answer."""

    asked = []

    class Socket:
        def __init__(self, *_: Any) -> None:
            self.waits = None

        def settimeout(self, seconds: float | None) -> None:
            self.waits = seconds

        def connect(self, where: tuple[str, int]) -> None:
            asked.append((where[0], self.waits))
            if where[0] != "4b":
                raise TimeoutError

        def close(self) -> None:
            pass

    kinds = {"4a": socket.AF_INET, "4b": socket.AF_INET, "6a": socket.AF_INET6, "6b": socket.AF_INET6}
    monkeypatch.setattr(github.socket, "getaddrinfo", lambda *_, **__: [(kind, 1, 6, "", (name, 443)) for name, kind in kinds.items()])
    monkeypatch.setattr(github.socket, "socket", Socket)
    monkeypatch.setattr(github, "_answered", {})
    assert github.reach(("somewhere", 443), 20).waits == 20
    assert asked == [("4a", github.ONE_ADDRESS), ("6a", github.ONE_ADDRESS), ("4b", github.ONE_ADDRESS)]
    asked.clear()
    github.reach(("somewhere", 443), 20)
    assert [name for name, _ in asked] == ["4b"]


# From our list: a folder, chosen pages, no manifest


def test_our_list_may_name_a_folder_and_its_pages(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path, LOOSE, [ENTRY])
    before = one(mine.all(), "hinges")
    hinges = one(install(mine, "hinges"), "hinges")
    assert before["description"] == hinges["description"] == ENTRY["description"]  # our words, before and after
    assert "The words of its author" not in json.dumps(mine.all()) + mine.for_the_ai()
    assert hinges["words"] == len(" ".join(LOOSE[f"kit/skill/{page}"] for page in PAGES).split())
    mixed = [{**ENTRY, "metadata": {"folder": "kit", "pages": ["one/shared/a.md", "two/shared/b.md"]}}]
    assert one(plugins(tmp_path / "mixed", LOOSE, mixed)[0].all(), "hinges")["link"].endswith(f"/tree/{COMMIT}/kit")  # only what all pages share
    assert hinges["pages"] == PAGES and hinges["programs"] == [] and hinges["link"] == f"https://github.com/somebody/hinges/tree/{COMMIT}/kit/skill"
    fetched = [url.split(f"/{COMMIT}/")[1] for url in github.asked if "raw." in url]
    assert fetched == ["kit/skill/SKILL.md", "kit/skill/references/pins.md", "LICENSE"]  # its licence comes along, and nothing else
    assert "- plugin `hinges`: Hinges that bend." in mine.for_the_ai() and "Bend it" not in mine.for_the_ai()
    assert "Bend it" not in mine.read("hinges", None) and "Bend it" in mine.read("hinges", "SKILL.md")
    assert "5 mm" in mine.read("hinges", "references/pins.md") and "5 mm" in mine.read("hinges", "pins.md")  # a page speaks of another one by its last name
    for page in ("references/wrong.md", "LICENSE", "../secret.md", ".mcp.json"):
        with pytest.raises(MakerError, match="has these pages"):
            mine.read("hinges", page)


def test_a_folder_alone_means_all_of_its_pages(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [{**ENTRY, "metadata": {"folder": "kit/skill"}}])
    hinges = one(install(mine, "hinges"), "hinges")
    assert hinges["pages"] == ["SKILL.md", "references/pins.md", "references/wrong.md"] and not hinges["newer"]


def test_pages_without_a_first_one_are_named_with_their_titles(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [{**ENTRY, "metadata": {"folder": "kit/skill/references", "pages": ["pins.md", "wrong.md"]}}])
    install(mine, "hinges")
    assert "- `pins.md`: Pins" in mine.read("hinges", None)


@pytest.mark.parametrize("folder, page", [("kit/skill", "../secret.md"), ("kit/skill", "/etc/passwd.md"), ("kit/../..", "SKILL.md"), ("kit/skill", "scripts/run.py"), ("kit/skill", "missing.md"), ("kit/skill", "./SKILL.md"), ("/kit", "secret.md")])
def test_a_page_never_leaves_its_folder(tmp_path: Path, folder: str, page: str) -> None:
    mine, github = plugins(tmp_path, LOOSE, [{**ENTRY, "metadata": {"folder": folder, "pages": [page]}}])
    with pytest.raises(MakerError, match="There is no page"):
        install(mine, "hinges")
    assert not mine.on("hinges") and left(mine) == [] and not any("raw." in url for url in github.asked)


def test_a_chosen_page_is_no_link_and_nothing_but_text(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path, LOOSE, [ENTRY])
    github.links = ("kit/skill/references/pins.md",)
    with pytest.raises(MakerError, match="There is no page"):
        install(mine, "hinges")
    for number, content in enumerate((b"\xff\xfe not text", b"# Pins\0")):
        mine, _ = plugins(tmp_path / str(number), {**LOOSE, "kit/skill/references/pins.md": content}, [ENTRY])
        with pytest.raises(MakerError, match="not a page of text"):
            install(mine, "hinges")
        assert left(mine) == []


def test_the_commit_and_the_sizes_count_for_chosen_pages_too(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path, LOOSE, [ENTRY])
    mine._get = lambda url: b"# Pins\n\n6 mm.\n" if url.endswith("pins.md") else github(url)
    with pytest.raises(MakerError, match="not the file that this commit names"):
        install(mine, "hinges")
    mine, _ = plugins(tmp_path / "long", {**LOOSE, "kit/skill/references/pins.md": "x" * (MAX_BYTES + 1)}, [ENTRY])
    with pytest.raises(MakerError, match="larger than Open Maker takes"):
        install(mine, "hinges")
    assert not mine.on("hinges") and left(mine) == []


def test_with_fingerprints_in_our_list_github_is_asked_no_question(tmp_path: Path) -> None:
    prints = {path: fingerprint(_bytes(LOOSE[path])) for path in ("kit/skill/SKILL.md", "kit/skill/references/pins.md", "LICENSE")}
    sure = {**ENTRY, "metadata": {**ENTRY["metadata"], "fingerprints": prints}}
    mine, github = plugins(tmp_path, LOOSE, [sure])
    assert one(install(mine, "hinges"), "hinges")["pages"] == PAGES and "5 mm" in mine.read("hinges", "references/pins.md")
    assert len(github.asked) == 3 and all(url.startswith("https://raw.githubusercontent.com/") for url in github.asked)
    changed = {**LOOSE, "kit/skill/references/pins.md": "# Pins\n\n6 mm.\n"}
    mine, _ = plugins(tmp_path / "changed", changed, [sure])
    with pytest.raises(MakerError, match="not the file that this commit names"):
        install(mine, "hinges")
    missing = {**sure, "metadata": {**sure["metadata"], "pages": [*PAGES, "references/wrong.md"]}}
    mine, _ = plugins(tmp_path / "missing", LOOSE, [missing])
    with pytest.raises(MakerError, match="There is no page"):
        install(mine, "hinges")


def test_a_newer_one_on_our_list_is_offered_and_not_forced(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [ENTRY])
    install(mine, "hinges")
    mine.switch("hinges", False)
    [before] = left(mine)
    newer = {**ENTRY, "source": {**ENTRY["source"], "sha": OTHER}, "metadata": {**ENTRY["metadata"], "pages": ["SKILL.md"]}}
    mine, _ = plugins(tmp_path, LOOSE, [newer])
    hinges = one(mine.all(), "hinges")
    assert hinges["newer"] and hinges["commit"] == COMMIT and len(hinges["pages"]) == 2 and left(mine) == [before]
    mine.install("hinges")
    hinges = one(over(mine), "hinges")
    assert not hinges["newer"] and hinges["commit"] == OTHER and hinges["pages"] == ["SKILL.md"] and not hinges["on"]  # what was off stays off
    assert len(left(mine)) == 1 and left(mine) != [before]


# What goes on, as the page sees it


class Slow(GitHub):
    """Gives each page only when it is told to."""

    def __init__(self, files: dict[str, Any]) -> None:
        super().__init__(files)
        self.may, self.at = threading.Semaphore(0), 0

    def __call__(self, url: str) -> bytes:
        if "raw." in url:
            self.at += 1
            assert self.may.acquire(timeout=10)
        return super().__call__(url)


def slowly(folder: Path, listed: list[dict]) -> tuple[Plugins, Slow]:
    mine, _ = plugins(folder, LOOSE, listed)
    mine._get = Slow(LOOSE)
    return mine, mine._get


def test_whoever_comes_back_sees_how_far_it_is(tmp_path: Path) -> None:
    mine, github = slowly(tmp_path, [ENTRY])
    card = one(mine.install("hinges"), "hinges")
    assert card["job"]["kind"] == "install" and not card["installed"]  # it answered at once
    until(lambda: github.at == 1)
    assert one(mine.all(), "hinges")["job"] == {"kind": "install", "state": "fetching", "done": 1, "of": 2, "says": ""}
    assert mine.at_work
    github.may.release()
    until(lambda: github.at == 2)
    assert one(mine.all(), "hinges")["job"]["done"] == 2 and not one(mine.all(), "hinges")["installed"]
    github.may.release(2)
    card = one(over(mine), "hinges")
    assert card["installed"] and card["job"] is None and not mine.at_work


def test_pressed_twice_it_counts_once(tmp_path: Path) -> None:
    mine, github = slowly(tmp_path, [ENTRY])
    for _ in range(3):
        mine.install("hinges")
    github.may.release(20)
    over(mine)
    assert sum("raw." in url for url in github.asked) == 3 and len(left(mine)) == 1


def test_two_at_a_time_and_the_others_wait(tmp_path: Path) -> None:
    mine, github = slowly(tmp_path, [{**ENTRY, "name": f"hinges-{number}"} for number in range(4)])
    for number in range(4):
        mine.install(f"hinges-{number}")
    until(lambda: github.at == 2)
    time.sleep(0.15)
    assert github.at == 2 and sorted(card["job"]["state"] for card in mine.all()) == ["fetching", "fetching", "waiting", "waiting"]
    github.may.release(40)
    assert all(card["installed"] for card in over(mine))


def test_an_install_never_reuses_an_existing_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [ENTRY])
    folder = mine.folder / "hinges-01234567"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("Already here", encoding="utf-8")
    monkeypatch.setattr(secrets, "token_hex", lambda size: "01234567")
    with pytest.raises(MakerError):
        install(mine, "hinges")
    assert (folder / "SKILL.md").read_text(encoding="utf-8") == "Already here"
    assert not mine.on("hinges")


def test_stopped_in_the_middle_nothing_is_left(tmp_path: Path) -> None:
    mine, github = slowly(tmp_path, [ENTRY])
    mine.install("hinges")
    until(lambda: github.at == 1)
    card = one(mine.stop("hinges"), "hinges")
    assert card["job"] is None and not mine.at_work
    github.may.release(20)
    time.sleep(0.15)
    assert not one(mine.all(), "hinges")["installed"] and left(mine) == []
    with pytest.raises(MakerError, match="Nothing goes on"):
        mine.stop("hinges")


def test_a_failure_in_the_middle_says_why_and_can_be_tried_again(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path, LOOSE, [ENTRY])

    def broken(url: str) -> bytes:
        if url.endswith("pins.md"):
            raise MakerError(502, "not_fetched", "The plugin could not be fetched. Are you online?")
        return github(url)

    mine._get = broken
    mine.install("hinges")
    until(lambda: not mine.at_work)
    card = one(mine.all(), "hinges")
    assert card["job"]["state"] == "failed" and card["job"]["says"].endswith("Are you online?") and not card["installed"] and left(mine) == []
    mine._get = github
    assert one(install(mine, "hinges"), "hinges")["installed"]


def test_an_update_that_fails_leaves_the_old_one_at_work(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [ENTRY])
    install(mine, "hinges")
    mine, github = plugins(tmp_path, LOOSE, [{**ENTRY, "source": {**ENTRY["source"], "sha": OTHER}}])
    mine._get = lambda url: b"half of it" if url.endswith("pins.md") else github(url)
    assert one(mine.install("hinges"), "hinges")["job"]["kind"] == "update"
    until(lambda: not mine.at_work)
    assert "Bend it" in mine.read("hinges", "SKILL.md") and one(mine.all(), "hinges")["commit"] == COMMIT and len(left(mine)) == 1


def test_closed_in_the_middle_nothing_half_is_left(tmp_path: Path) -> None:
    mine, github = slowly(tmp_path, [ENTRY])
    mine.install("hinges")
    until(lambda: github.at == 1)
    github.may.release()  # one, or it could be past the second page before anybody looks
    until(lambda: github.at == 2)
    (mine.folder / "hinges-0123abcd").mkdir(parents=True)  # what lies there when it is closed while it writes
    (mine.folder / "hinges-0123abcd" / "SKILL.md").write_text("half", encoding="utf-8")
    os.utime(mine.folder / "hinges-0123abcd", (time.time() - 7200,) * 2)  # two hours ago
    again, _ = plugins(tmp_path, LOOSE, [ENTRY])
    card = one(again.all(), "hinges")
    assert not card["installed"] and card["job"] is None and left(again) == []
    mine.stop("hinges")


def test_two_open_makers_never_take_a_plugin_from_each_other(tmp_path: Path) -> None:
    """The app and the one in the Terminal have the same settings. Up to 0.1.6 the second wrote its older list over the first one's, and the plugin was gone."""

    app, _ = plugins(tmp_path, LOOSE, [ENTRY, {**ENTRY, "name": "pins"}])
    terminal, _ = plugins(tmp_path, LOOSE, [ENTRY, {**ENTRY, "name": "pins"}])
    install(terminal, "hinges")
    assert one(app.all(), "hinges")["installed"], "the other one sees it without a new start"
    install(app, "pins")
    app.switch("pins", False)
    allow(terminal, "pins")
    assert {name: bool(kept.get("off")) for name, kept in Settings(tmp_path / "settings").get("plugins").items() if name in {"hinges", "pins"}} == {"hinges": False, "pins": True}
    app.remove("pins")
    until(lambda: not app.at_work)
    terminal.switch("hinges", True)
    again, _ = plugins(tmp_path, LOOSE, [ENTRY, {**ENTRY, "name": "pins"}])
    assert one(again.all(), "hinges")["installed"] and not one(again.all(), "pins")["installed"] and "Bend it" in again.read("hinges", "SKILL.md")


def test_one_that_starts_leaves_alone_what_another_installs_right_now(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [ENTRY])
    (mine.folder / "hinges-0123abcd").mkdir(parents=True)
    again, _ = plugins(tmp_path, LOOSE, [ENTRY])
    assert left(again) == ["hinges-0123abcd"]


def test_whoever_looks_while_it_is_removed_sees_no_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [ENTRY])
    install(mine, "hinges")
    [folder] = left(mine)
    is_file = Path.is_file

    def goes_away(path: Path) -> bool:
        """Between the look whether it is there and the reading of it."""

        there = is_file(path)
        if there and path.suffix == ".md":
            shutil.rmtree(mine.folder / folder)
        return there

    _words.cache_clear()
    monkeypatch.setattr(Path, "is_file", goes_away)
    assert one(mine.all(), "hinges")["words"] == 0
    assert left(mine) == []


def test_without_an_answer_it_says_so_soon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jobs, "FIRST_ANSWER", 0.2)
    mine, _ = plugins(tmp_path, LOOSE, [ENTRY])
    silent = threading.Event()
    mine._get = lambda _url: silent.wait(10) and b""
    with pytest.raises(MakerError, match="Are you online"):
        install(mine, "hinges")
    silent.set()


def test_one_from_an_address_shows_before_its_name_is_known(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE)
    mine.install(None, "somebody/hinges")
    until(lambda: not mine.at_work)
    card = one(mine.all(), "somebody/hinges")
    assert card["job"]["state"] == "failed" and "plugin.json is missing" in card["job"]["says"] and not card["listed"]
    assert "somebody/hinges" not in [card["name"] for card in mine.stop("somebody/hinges")]


# On from the start, and what is built in


def test_some_are_on_from_the_start_without_the_internet(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path)
    begun = [card for card in mine.all() if card["on"]]
    assert {card["name"] for card in begun} == {"3dp-compliant-mechanisms", "pre-3d-print-check"}
    assert all(card["from_the_start"] and card["installed"] and card["link"].startswith("https://github.com/") for card in begun)
    assert "M3" in mine.read("pre-3d-print-check", "references/tolerances.md") and github.asked == [] and left(mine) == []


def test_switched_off_it_stays_off_after_an_update_too(tmp_path: Path) -> None:
    mine, github = plugins(tmp_path)
    mine.switch("pre-3d-print-check", False)
    mine.remove("3dp-compliant-mechanisms")  # its files belong to Open Maker, so this is the same
    again = Plugins(Settings(tmp_path / "settings"), github)
    assert [card["name"] for card in again.all() if card["on"]] == [] and again.for_the_ai() == ""
    with pytest.raises(MakerError):
        again.read("pre-3d-print-check", None)
    for wrong in (["pre-3d-print-check"], None, "nothing"):
        with pytest.raises(MakerError):
            again.switch(wrong, True)
        with pytest.raises(MakerError):
            again.allow(wrong, True)
    again.switch("pre-3d-print-check", True)
    assert again.on("pre-3d-print-check") and (MARKETPLACE / "theirs" / "3dp-compliant-mechanisms" / "SKILL.md").is_file()


def test_an_older_open_maker_gets_them_once_and_loses_the_print_plugin(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "settings")
    old = settings.folder / "plugins"
    for name in ("print-with-afterlight", "have-it-printed", "threads"):
        (old / name / "skills" / name).mkdir(parents=True)
        (old / name / "skills" / name / "SKILL.md").write_text(SKILL, encoding="utf-8")
        os.utime(old / name, (time.time() - 7200,) * 2)
    ours = {"repo": None, "commit": None, "allowed": False}
    settings.set(plugins={"print-with-afterlight": ours, "have-it-printed": ours, "threads": {"repo": "somebody/threads", "commit": COMMIT, "allowed": False}})
    mine, _ = plugins(tmp_path)
    cards = mine.all()
    assert not {"print-with-afterlight", "have-it-printed"} & {card["name"] for card in cards}
    assert "printed`" not in mine.for_the_ai()
    assert left(mine) == ["threads"] and set(Settings(tmp_path / "settings").get("plugins")) == {"threads", "3dp-compliant-mechanisms", "pre-3d-print-check"}
    assert one(cards, "threads")["installed"] and "Leave 0.4 mm" in mine.read("threads", "SKILL.md")


def test_printing_with_us_is_no_plugin_and_no_other_can_have_its_name(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, {**FILES, ".claude-plugin/plugin.json": json.dumps({"name": "have-it-printed"})})
    for name in ("have-it-printed", "print-with-afterlight"):
        assert name not in {card["name"] for card in mine.all()} | {listed["name"] for listed in our_list()}
        for wrong in (lambda name=name: mine.install(name), lambda name=name: mine.switch(name, False), lambda name=name: mine.remove(name)):
            with pytest.raises(MakerError):
                wrong()
    with pytest.raises(MakerError, match="a part of Open Maker"):
        install(mine, None, "somebody/threads")
    assert "have-it-printed" not in mine.for_the_ai() and left(mine) == []


def test_what_ships_with_open_maker_is_unchanged_and_free_to_give_away() -> None:
    fingerprints = {  # as git names these files at the two commits of our list
        "3dp-compliant-mechanisms/LICENSE": "b0386f627602c71c281d702ac4202dee92e6467f",
        "3dp-compliant-mechanisms/SKILL.md": "ab650490bbf74c45375118ef2bdd88f2a19abcc8",
        "3dp-compliant-mechanisms/references/compliant-lids.md": "eb7936f9bf9cf67fdf4aebb4b7fc6945dac52ee0",
        "3dp-compliant-mechanisms/references/fundamentals.md": "ae0c6106d564728efa99d48e842ade4b176b4e0d",
        "3dp-compliant-mechanisms/references/glue-features.md": "31383cffa10cbab69f8e3a667e916c5b6b34aa6f",
        "3dp-compliant-mechanisms/references/pins-and-holes.md": "c18a0eec5bbb370e3e2722bd18b3a19ded531e04",
        "3dp-compliant-mechanisms/references/snap-fits.md": "13eb68fa45147b5d42d756d601b98aa701c20641",
        "3dp-compliant-mechanisms/references/tongue-and-slot.md": "d5b19585e35df6353ba4e2ace1fa2acbfe240b5c",
        "pre-3d-print-check/LICENSE": "683132a00625cc134b0fa2915c9f03be68c50bf9",
        "pre-3d-print-check/references/checks.md": "d83d3618c5c215aa7cc2a638fbd1a11e5f8da6d8",
        "pre-3d-print-check/references/tolerances.md": "c8933d162ae296776aa64a49b1e9d81000f70d87",
    }
    theirs = MARKETPLACE / "theirs"
    assert {path.relative_to(theirs).as_posix(): fingerprint(path.read_bytes()) for path in theirs.rglob("*") if path.is_file()} == fingerprints
    for listed in our_list():
        ships = listed.get("metadata", {}).get("on_from_the_start")
        assert not ships or listed["license"] in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause")
        assert (theirs / listed["name"]).is_dir() == bool(ships)
        assert not ships or all((theirs / listed["name"] / page).is_file() for page in listed["metadata"]["pages"])
    third_party = (MARKETPLACE.parents[1] / "THIRD_PARTY.md").read_text(encoding="utf-8")
    assert "Shane Bremseth" in third_party and "José Ignacio Correa" in third_party


def test_a_built_in_one_has_a_switch_and_nothing_to_remove(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path)
    now = {"on": True}
    mine.build_in({"name": "filament-colours", "title": "Filament colours", "kind": "check", "description": "The colours of real filaments.", "path": "open_maker/filaments"}, lambda: now["on"], lambda on: now.update(on=on))
    card = mine.all()[0]
    assert card["built_in"] and card["on"] and card["link"] == "https://github.com/afterlight-engineering/open-maker/tree/main/open_maker/filaments"
    assert not one(mine.switch("filament-colours", False), "filament-colours")["on"] and now == {"on": False}
    with pytest.raises(MakerError):
        mine.remove("filament-colours")


# What the AI is told


def test_only_short_sentences_go_into_every_conversation(tmp_path: Path) -> None:
    told = plugins(tmp_path)[0].for_the_ai()
    assert "- plugin `pre-3d-print-check`: " in told and "Slant" not in told and len(told.split()) < 160
    assert "mains voltage" not in told


def test_with_electronics_the_ai_hears_what_not_to_plan(tmp_path: Path) -> None:
    mine, _ = plugins(tmp_path, LOOSE, [{**ENTRY, "category": "electronics"}])
    install(mine, "hinges")
    assert "nothing that is connected to mains voltage" in mine.for_the_ai()
    mine.switch("hinges", False)
    assert mine.for_the_ai() == ""


# Our list itself


def our_list() -> list[dict[str, Any]]:
    listed = json.loads((MARKETPLACE / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert listed["name"] and listed["owner"]["name"]
    return listed["plugins"]


def test_our_list_may_name_a_program_and_a_newer_one_is_allowed_anew(tmp_path: Path) -> None:
    def named(version: str) -> dict[str, Any]:
        return {**ENTRY, "strict": False, "mcpServers": {"Bend": {"command": "uvx", "args": [f"bend=={version}"], "env": {"QUIET": "1"}}, "far": {"type": "http", "url": "https://example.com"}}}

    mine, github = plugins(tmp_path, LOOSE, [named("1.0")])
    before = one(mine.all(), "hinges")
    assert before["programs"] == [{"name": "bend", "starts": "QUIET=1 uvx bend==1.0"}] and not before["installed"]  # one sees it before one adds it
    with pytest.raises(MakerError):
        mine.allow("hinges", True)
    hinges = one(install(mine, "hinges"), "hinges")
    assert hinges["programs"] == before["programs"] and hinges["pages"] == PAGES and not hinges["programs_allowed"] and not hinges["newer"] and mine.programs() == {}
    assert not any(".mcp.json" in url for url in github.asked)  # what its repository names itself never comes
    with pytest.raises(MakerError, match="starts something else now"):
        mine.allow("hinges", True, ["QUIET=1 uvx bend==0.9"])  # what an old window still shows
    assert mine.programs() == {}
    allow(mine, "hinges")
    assert mine.programs() == {"hinges-bend": {"command": "uvx", "args": ["bend==1.0"], "env": {"QUIET": "1"}}}

    (tmp_path / "marketplace" / ".claude-plugin" / "marketplace.json").write_text(json.dumps({"plugins": [named("2.0")]}))
    newer = one(mine.all(), "hinges")
    assert newer["newer"] and newer["programs"] == before["programs"] and mine.programs()["hinges-bend"]["args"] == ["bend==1.0"]  # still the one that was allowed
    updated = one(install(mine, "hinges"), "hinges")
    assert updated["programs"] == [{"name": "bend", "starts": "QUIET=1 uvx bend==2.0"}] and not updated["newer"]
    assert not updated["programs_allowed"] and mine.programs() == {}


def test_one_that_is_switched_off_stays_and_the_ai_hears_nothing_of_it(tmp_path: Path) -> None:
    servers = {"mcpServers": {"cutter": {"command": "node"}}}
    mine, _ = plugins(tmp_path, {**FILES, ".mcp.json": json.dumps(servers)})
    install(mine, None, "somebody/threads")
    allow(mine, "threads")
    off = one(mine.switch("threads", False), "threads")
    assert off["installed"] and not off["on"] and off["programs_allowed"]
    assert "threads" not in mine.for_the_ai() and mine.programs() == {} and not mine.on("threads")
    with pytest.raises(MakerError):
        mine.read("threads", None)
    assert one(mine.switch("threads", True), "threads")["on"] and "threads" in mine.for_the_ai() and "threads-cutter" in mine.programs()


def test_our_list_is_in_the_format_that_others_read() -> None:
    names = [plugin["name"] for plugin in our_list()]
    assert len(names) == len(set(names))
    for plugin in our_list():
        if isinstance(plugin["source"], str):
            about = json.loads((MARKETPLACE / plugin["source"] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
            assert about["name"] == plugin["name"] and about["version"] == plugin["version"]
        else:
            assert re.fullmatch(r"[0-9a-f]{40}", plugin["source"]["sha"])  # always one exact commit


def test_every_card_says_enough_in_few_words(tmp_path: Path) -> None:
    for card in plugins(tmp_path)[0].all():
        assert card["kind"] in ("make", "electronics", "check", "made", "theme"), card["name"]
        assert 3 < len(card["description"].split()) <= 14 and card["by"] and card["license"] != "not stated", card["name"]
        assert not re.search(r"\b(checked|recommend\w*|best|verified)\b", card["description"] + card["note"], re.IGNORECASE), card["name"]
        assert card["pages"], card["name"]
        assert f"/tree/{card['commit']}" in card["link"], card["name"]
        assert card["words"] and card["teaches"], card["name"]  # how much there is, before one installs it
        assert card["says"] and card["wish"] and card["sign"], card["name"]  # what it is, for people, and one thing to ask for
        assert not card["programs"] or not card["installed"], card["name"]  # one that is on from the start never starts anything
        assert bool(card["needs"]) == bool(card["programs"]), card["name"]
    for listed in our_list():
        more = listed.get("metadata", {})
        if more.get("pages"):
            folder = "" if more.get("folder", ".") == "." else f"{more['folder']}/"
            licence = [path for path in more["fingerprints"] if path.rpartition("/")[2].startswith("LICENSE")]
            assert len(licence) == 1 and {folder + page for page in more["pages"]} == set(more["fingerprints"]) - {*licence}, listed["name"]  # its licence comes along
        if listed.get("metadata", {}).get("on_from_the_start"):
            pages = [(MARKETPLACE / "theirs" / listed["name"] / page).read_text(encoding="utf-8") for page in listed["metadata"]["pages"]]
            assert listed["metadata"]["words"] == sum(len(page.split()) for page in pages)


# What our list may start: one exact version, with what it needs as it was that day, or a program that the person put on this computer, at its full path.
MAY_START = re.compile(
    r"([A-Z_]+=\S+ )*("
    r"uvx --exclude-newer \d{4}-\d\d-\d\dT00:00:00Z [a-z0-9-]+==\d+(\.\d+)+( mcp| --transport stdio| --core --workspace HOME[/\\]\.mesh-repair-workspace)?"
    r"|(cmd /c )?npx --before=\d{4}-\d\d-\d\dT00:00:00Z -y -p sculta-3d@\d+\.\d+\.\d+ sculta-mcp --root HOME[/\\]Downloads"  # works only in this folder
    r"|(cmd /c )?npx --before=\d{4}-\d\d-\d\dT00:00:00Z -y -p platformio-mcp@\d+\.\d+\.\d+ platformio-mcp"
    r"|(cmd /c )?npx --before=\d{4}-\d\d-\d\dT00:00:00Z -y -p mcp-remote@\d+\.\d+\.\d+ mcp-remote http://127\.0\.0\.1:\d+/mcp --transport http-only"  # a bridge to a program on this computer, never to one elsewhere
    r"|(python3 |py -3 )?(/Applications|/opt|HOME)[/\\][^ ]+( mcp)?"
    r")"
)


@pytest.mark.parametrize("system", ["darwin", "win32", "linux"])
def test_our_list_starts_nothing_that_could_be_something_else_tomorrow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, system: str) -> None:
    monkeypatch.setattr("open_maker.plugins.sys.platform", system)
    monkeypatch.setattr(Path, "home", lambda: Path("HOME"))
    starts = {card["name"]: program["starts"] for card in plugins(tmp_path)[0].all() for program in card["programs"]}
    assert len(starts) > 5 and [start for start in starts.values() if not MAY_START.fullmatch(start)] == []
    assert starts["solidcraft"].startswith("SOLIDCRAFT_NO_DOWNLOAD=1 uvx ")  # else it fetches its program from a page where somebody could put another one
    assert starts["sculta"].startswith("cmd /c npx") == (system == "win32")  # npx is no program there, but a script
    assert {"darwin": "/Applications/", "win32": "HOME\\AppData\\", "linux": "/opt/"}[system] in starts["pancakeslicer"]


def test_one_that_runs_on_another_system_is_not_offered_here(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for system, offered in (("win32", True), ("darwin", False), ("linux", False)):
        monkeypatch.setattr("open_maker.plugins.sys.platform", system)
        mine, _ = plugins(tmp_path / system)
        assert ("solidworks-mcp-python" in mine.when()) == offered == bool(one(mine.all(), "solidworks-mcp-python")["when"])  # its card is there all the same


def test_a_program_may_lie_elsewhere_on_another_system(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    here, there = ({"bend": {"command": f"${{HOME}}/{name}/bend", "args": ["mcp"]}} for name in ("here", "there"))
    listed = {**ENTRY, "strict": False, "mcpServers": here, "metadata": {**ENTRY["metadata"], "elsewhere": {"win32": there}}}
    for system, name in (("darwin", "here"), ("win32", "there")):
        monkeypatch.setattr("open_maker.plugins.sys.platform", system)
        mine, _ = plugins(tmp_path / system, LOOSE, [listed])
        before = one(mine.all(), "hinges")["programs"]
        install(mine, "hinges")
        allow(mine, "hinges")
        assert before == [{"name": "bend", "starts": f"{Path.home()}/{name}/bend mcp"}] == one(mine.all(), "hinges")["programs"] and not one(mine.all(), "hinges")["newer"]
        assert mine.programs() == {"hinges-bend": {"command": f"{Path.home()}/{name}/bend", "args": ["mcp"], "env": {}}}


def test_a_licence_in_its_own_folder_comes_along(tmp_path: Path) -> None:
    """One repository may hold many things, each with a licence of its own, and then there may be none at its root."""

    for own in (True, False):
        files = {path: text for path, text in LOOSE.items() if path != "LICENSE" or not own} | ({"kit/skill/LICENSE": "MIT, its own\n"} if own else {"other/LICENSE": "Not this one\n"})
        mine, _ = plugins(tmp_path / str(own), files, [ENTRY])
        install(mine, "hinges")
        kept = Settings(tmp_path / str(own) / "settings").get("plugins")["hinges"]
        assert [path.read_text() for path in mine._folder_of("hinges", kept).rglob("LICENSE*")] == ["MIT, its own\n" if own else "MIT, by Somebody\n"]


def test_on_a_server_those_that_need_a_computer_have_their_card_and_nothing_else(tmp_path: Path) -> None:
    """On a server nothing is fetched and no program starts. One sees what the app has, after what works there, and can't have it by any request."""

    here, github = plugins(tmp_path)
    needs = [card for card in here.all() if card["needs_a_computer"]]
    names = [card["name"] for card in needs]
    assert set(names) >= {card["name"] for card in here.all() if card["programs"]} and "mujoco" in names and "workshop" not in names
    there = Plugins(Settings(tmp_path / "there"), github, own_computer=False)
    works, away = there.all()[: -len(needs)], there.all()[-len(needs) :]
    assert works and all(card["installed"] and not card["programs"] and not card["needs_a_computer"] for card in works)
    assert away == [{**card, "programs": [], "runs_on": []} for card in needs]
    assert not any(card["installed"] or card["on"] or card["programs_allowed"] for card in away)
    assert there.when() == {}
    before, repos = there.settings.get("plugins"), {one["name"]: one["source"]["repo"] for one in here._our_list()}
    for card in needs:
        name, starts = card["name"], [program["starts"] for program in card["programs"]]
        for ask, given in ((there.install, (name,)), (there.install, (None, repos[name])), (there.switch, (name, True)), (there.allow, (name, True, starts))):
            with pytest.raises(MakerError, match="only in the free app") as no:
                ask(*given)
            assert (no.value.status, no.value.code) == (404, "not_here") and card["title"] in str(no.value)
    with pytest.raises(MakerError, match="not on the list"):
        there.install("workshop")  # it would work there, but nothing is fetched
    with pytest.raises(MakerError, match="only in the free app"):
        there.install(None, "somebody/threads")
    assert there.all() == [*works, *away] and there.settings.get("plugins") == before and not there.at_work and github.asked == []


def test_a_server_starts_with_the_usual_plugins_when_the_setting_is_malformed(tmp_path: Path) -> None:
    settings = Settings(tmp_path / "settings")
    settings.set(plugins=True)
    assert Plugins(settings, own_computer=False).all() == Plugins(Settings(tmp_path / "fresh"), own_computer=False).all()


def test_settings_that_say_otherwise_start_nothing_on_a_server(tmp_path: Path) -> None:
    """They may come from a computer where it was on and allowed."""

    listed = {**ENTRY, "strict": False, "mcpServers": {"bend": {"command": "node", "args": ["bend.js"]}}}
    here, github = plugins(tmp_path, LOOSE, [listed])
    install(here, "hinges")
    allow(here, "hinges")
    assert here.programs() and "hinges" in here.for_the_ai() and here.on("hinges")
    kept = here.settings.get("plugins")
    there = Plugins(Settings(tmp_path / "settings"), github, here.marketplace, own_computer=False)
    [card] = there.all()
    assert (card["name"], card["installed"], card["on"], card["programs_allowed"]) == ("hinges", False, False, False)
    assert there.programs() == {} and there.for_the_ai() == "" and not there.on("hinges") and there.when() == {}
    with pytest.raises(MakerError, match="Installed are: none"):
        there.read("hinges", None)
    assert Settings(tmp_path / "settings").get("plugins") == kept and here.programs()  # and nothing of theirs is lost


def test_imported_desktop_permissions_stay_on_the_desktop(tmp_path: Path) -> None:
    servers = {"mcpServers": {"cutter": {"command": "node", "args": ["desktop-only.js"]}}}
    here, github = plugins(tmp_path, {**FILES, ".mcp.json": json.dumps(servers)})
    install(here, None, "somebody/threads")
    allow(here, "threads")
    before = here.programs()
    assert "threads-cutter" in before
    there = Plugins(Settings(tmp_path / "settings"), github, here.marketplace, own_computer=False)
    card = one(there.all(), "threads")
    assert not card["programs"] and not card["programs_allowed"] and there.programs() == {}
    assert "Leave 0.4 mm" in there.read("threads", "skills/threads/SKILL.md")
    with pytest.raises(MakerError) as denied:
        there.allow("threads", True, ["node desktop-only.js"])
    assert denied.value.code == "not_here"
    assert here.programs() == before


def test_hosted_cards_follow_the_installed_files_on_the_first_read(tmp_path: Path) -> None:
    entry = {**ENTRY, "metadata": {**ENTRY["metadata"], "when": ["hinge"]}}
    here, github = plugins(tmp_path, LOOSE, [entry])
    there = Plugins(Settings(tmp_path / "settings"), github, here.marketplace, own_computer=False)
    assert not there.all()
    other = Plugins(Settings(tmp_path / "settings"), github, here.marketplace, own_computer=False)
    install(here, "hinges")
    assert there.all() == here.all()
    assert other.for_the_ai() == here.for_the_ai() and "Hinges that bend." in other.for_the_ai()
    here.switch("hinges", False)
    assert there.when() == {"hinges": ["hinge"]}
    shutil.rmtree(here.folder / left(here)[0])
    assert not there.when() and not there.all()
    assert one(here.all(), "hinges")["listed"]  # it can still be installed on the desktop


def test_what_a_server_brings_along_has_its_card_as_everywhere(tmp_path: Path) -> None:
    """Whoever runs the server puts them there. Without their card they looked like something that nobody knows."""

    here, github = plugins(tmp_path, LOOSE, [ENTRY])
    install(here, "hinges")
    there = Plugins(Settings(tmp_path / "settings"), github, here.marketplace, own_computer=False)
    assert [card["name"] for card in there.all()] == ["hinges"] and there.all() == here.all() and there.all()[0]["listed"]


def test_the_page_hears_which_words_call_for_one_that_is_not_on(tmp_path: Path) -> None:
    listed = {**ENTRY, "metadata": {**ENTRY["metadata"], "when": ["hinge", "folding lid"]}}
    mine, _ = plugins(tmp_path, LOOSE, [listed])
    assert mine.when() == {"hinges": ["hinge", "folding lid"]} and one(mine.all(), "hinges")["when"] == ["hinge", "folding lid"]
    install(mine, "hinges")
    assert mine.when() == {}
    mine.switch("hinges", False)
    assert mine.when() == {"hinges": ["hinge", "folding lid"]}  # it is there, and switched off
    assert plugins(tmp_path / "ours")[0].when()["autodesk-fusion-mcp"]


def test_each_sentence_of_our_list_says_when_to_read_it() -> None:
    """An AI sees only this sentence at first. One without a "when" was never opened."""

    listed = json.loads((MARKETPLACE / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))["plugins"]
    for plugin in listed:
        about = plugin["metadata"]["about"]
        assert re.search(r"Read (it|its page `[^`]+`) (when|before|for)\b", about), plugin["name"]
        assert all(page in plugin["metadata"]["pages"] for page in re.findall(r"`([^`]+\.md)`", about)), plugin["name"]


def test_a_page_that_is_not_there_is_no_failed_drawing(maker: Maker) -> None:
    turn = Turn(maker.engine, maker.designs, maker.designs.new("Clip"), maker.plugins, "A clip")
    answer = turn.use("read_plugin", {"plugin": "pre-3d-print-check", "page": "sizes.md"})
    assert answer.failed and "references/tolerances.md" in answer.text and turn.failures == 0 and turn.lines == []
    assert not turn.use("read_plugin", {"plugin": "pre-3d-print-check", "page": "tolerances.md"}).failed


def test_a_plugin_may_bring_a_theme_and_nothing_else(tmp_path: Path) -> None:
    colours = {"ground": "#101418", "paper": "#181d22", "text": "#f0f0f0", "accent": "#7fb8ad", "light": "#ffd34d", "grid": "#33404a"}
    theme = {"name": "Slate at night", "by": "Somebody", "light": colours, "dark": colours}
    mine, _ = plugins(tmp_path, {".claude-plugin/plugin.json": json.dumps({"name": "slate"}), "theme.json": json.dumps(theme)})
    slate = one(install(mine, None, "somebody/threads"), "slate")
    assert slate["theme"]["dark"]["accent"] == "#7fb8ad" and slate["kind"] == "theme" and slate["pages"] == [] and slate["programs"] == []
    wrong = {**FILES, "theme.json": json.dumps({**theme, "css": "body{display:none}"})}
    mine, _ = plugins(tmp_path / "wrong", wrong)
    assert "theme" not in one(install(mine, None, "somebody/threads"), "threads")
