"""Installing, updating and going back, with the real installer and small stand-ins for the versions."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
import release

from open_maker.engine.errors import MakerError
from open_maker.github import fetch
from open_maker.server import Server
from open_maker.settings import Settings
from open_maker.updates import A_WHILE, ROOT, SIX_HOURS, Updates, read_list, why_not

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="on Windows update_windows.py does this (test_update_windows.py)")
THIS = "Mac" if sys.platform == "darwin" else "computer"

START = """#!/bin/sh
here=$(cd "$(dirname "${0}")" && pwd -P)
case "${1:-}" in
  --prepare) ;;
  --try) if [ -e "$here/broken" ]; then echo "It can't draw."; exit 1; fi ;;
  *) if [ -e "$here/ends" ]; then echo "It ends at once."; exit 1; fi
     : > "$OPEN_MAKER_HOME/on-trial" # as Open Maker does when it runs
     echo "$(cat "$here/VERSION") started: $*" ;;
esac
"""


class Ours:
    """We: a key, and versions that we release one after the other."""

    def __init__(self, folder: Path) -> None:
        self.code, self.key, self.releases = folder / "code", folder / "key", 0
        self.code.mkdir(parents=True)
        subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "ours", "-f", str(self.key)], check=True)
        kind, letters, _ = self.key.with_name("key.pub").read_text().split()
        installer = (ROOT / "install.sh").read_text(encoding="utf-8")
        (self.code / "install.sh").write_text(release.SIGNED_BY.sub(f"  signed_by='open-maker {kind} {letters}'", installer), encoding="utf-8")
        (self.code / "start").write_text(START, encoding="utf-8")
        (self.code / "start").chmod(0o755)
        self._git("init", "--quiet")

    def _git(self, *words: str) -> None:
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *words], cwd=self.code, check=True)

    def release(self, version: str, *what: str, broken: bool = False, ends: bool = False, key: Path | None = None) -> Path:
        self.releases += 1
        for name, is_so in (("broken", broken), ("ends", ends)):
            (self.code / name).unlink(missing_ok=True)
            if is_so:
                (self.code / name).touch()
        (self.code / "VERSION").write_text(version)
        self._git("add", "-A")
        self._git("commit", "--quiet", "--allow-empty", "-m", version)
        out = self.code.parent / f"release-{self.releases}"
        release.pack(self.code, version, list(what), key or self.key, out, time.gmtime(1_800_000_000 + self.releases))
        return out


class Person:
    def __init__(self, home: Path) -> None:
        self.home, self.folder = home, home / ".open-maker"
        home.mkdir()

    def installs(self, out: Path, *words: str) -> subprocess.CompletedProcess[str]:
        return self._run("/bin/sh", str(out / "install.sh"), *words, out=out)

    def types(self, *words: str, out: Path | None = None) -> subprocess.CompletedProcess[str]:
        return self._run(str(self.home / ".local/bin/open-maker"), *words, out=out)

    def _run(self, *command: str, out: Path | None) -> subprocess.CompletedProcess[str]:
        where = {"OPEN_MAKER_FROM": out.as_uri()} if out else {}
        return subprocess.run(command, env={"HOME": str(self.home), "PATH": "/usr/bin:/bin", **where}, capture_output=True, text=True, timeout=60, check=False)

    @property
    def uses(self) -> str:
        return (self.folder / "current" / "VERSION").read_text()


@pytest.fixture
def ours(tmp_path: Path) -> Ours:
    return Ours(tmp_path / "ours")


@pytest.fixture
def person(tmp_path: Path) -> Person:
    return Person(tmp_path / "person")


def everything(folder: Path) -> dict[str, bytes]:
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


# The installer


def test_one_command_installs_and_starts_it(ours: Ours, person: Person) -> None:
    done = person.installs(ours.release("0.1.0"))
    assert done.returncode == 0, done.stderr
    assert done.stdout.rstrip().endswith("0.1.0 started:")  # it starts at once
    assert person.types("--port", "9").stdout == "0.1.0 started: --port 9\n"
    assert {path.name for path in person.home.iterdir()} == {".open-maker", ".local"}
    assert not (person.folder / "shared" / "begun").exists()


def test_the_same_command_updates_and_leaves_designs_and_settings_alone(ours: Ours, person: Person) -> None:
    person.installs(ours.release("0.1.0"))
    for path in ("Open Maker/tray/design.json", "Library/Application Support/Open Maker/settings.json"):
        (person.home / path).parent.mkdir(parents=True)
        (person.home / path).write_text(path)
    theirs = [person.home / "Open Maker", person.home / "Library"]
    before = [everything(folder) for folder in theirs]

    done = person.installs(ours.release("0.2.0"))
    assert "Version 0.2.0 is ready" in done.stdout and "started" not in done.stdout
    assert person.uses == "0.2.0"
    done = person.types("update", out=ours.release("0.3.0"))
    assert person.uses == "0.3.0", done.stderr
    assert [everything(folder) for folder in theirs] == before


def test_the_newest_version_is_not_installed_twice_and_an_older_one_never(ours: Ours, person: Person) -> None:
    old, new = ours.release("0.1.0"), ours.release("0.2.0")
    person.installs(new)
    for offered in (new, old):
        done = person.installs(offered)
        assert done.stdout == "You have the newest version, 0.2.0.\n" and done.returncode == 0
    assert person.uses == "0.2.0"


def test_only_what_we_signed_is_installed(ours: Ours, person: Person, tmp_path: Path) -> None:
    person.installs(ours.release("0.1.0"))
    before = everything(person.folder / "versions")
    signed_by_another = ours.release("0.2.0", key=Ours(tmp_path / "others").key)
    changed_list, changed_code = ours.release("0.2.0"), ours.release("0.2.0")
    (changed_list / "latest").write_text((changed_list / "latest").read_text() + "what more\n")
    with (changed_code / "open-maker-0.2.0.tar.gz").open("ab") as file:
        file.write(b"more")
    for out, says in ((signed_by_another, "not signed by us"), (changed_list, "not signed by us"), (changed_code, "is not version 0.2.0")):
        done = person.installs(out)
        assert done.returncode in (1, 75) and says in done.stderr and "Nothing was changed" in done.stderr
        assert person.uses == "0.1.0"
    unused = [name for name in everything(person.folder / "versions") if name not in before]
    assert not unused, "nothing of it was unpacked"


def test_a_lock_from_before_the_computer_was_started_belongs_to_nobody(ours: Ours, person: Person) -> None:
    """After a power cut both are left: the lock, and the mark that something was broken off."""

    if sys.platform == "darwin":
        started = int(re.findall(r"\d+", subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"], capture_output=True, text=True, check=True).stdout)[0])
    else:
        started = int(re.findall(r"^btime (\d+)$", Path("/proc/stat").read_text(), re.MULTILINE)[0])
    out, lock, begun = ours.release("0.1.0"), person.folder / ".installing", person.folder / "shared" / "begun"
    for made, works in ((started + 30, False), (started - 5, True)):
        if made > time.time() - 5 or (not works and time.time() - made > 3500):
            continue  # it was started a moment ago, or so long ago that an hour is over in any case
        for one in (lock, begun):
            one.mkdir(parents=True, exist_ok=True)
        os.utime(lock, (made, made))
        done = person.installs(out, "--quiet")
        assert (done.returncode == 0) is works, (made - started, done.stderr)
    assert not lock.exists() and not begun.exists() and person.uses == "0.1.0"


def test_a_new_version_lies_on_the_disk_before_it_counts() -> None:
    main = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert main.index("\" --try") < main.index("\n  sync\n") < main.index("point current \"versions")


def test_a_list_without_a_signature_counts_only_for_the_installer_beside_it_on_linux(ours: Ours, person: Person, tmp_path: Path) -> None:
    """The app for Linux is made by GitHub, where our key isn't. Everything else that isn't signed is refused, as everywhere."""

    out = ours.release("0.1.0")
    (out / "latest.sig").unlink()
    elsewhere = tmp_path / "elsewhere.sh"
    elsewhere.write_text((out / "install.sh").read_text(encoding="utf-8"), encoding="utf-8")
    stranger = person._run("/bin/sh", str(elsewhere), "--quiet", out=out)
    assert stranger.returncode and not (person.folder / "current").exists()
    piped = subprocess.run(["/bin/sh", "-s", "--", "--quiet"], input=elsewhere.read_text(encoding="utf-8"), env={"HOME": str(person.home), "PATH": "/usr/bin:/bin", "OPEN_MAKER_FROM": out.as_uri()}, capture_output=True, text=True, timeout=60, check=False)
    assert piped.returncode and not (person.folder / "current").exists()
    done = person.installs(out, "--quiet")
    if sys.platform == "darwin":
        assert done.returncode and not (person.folder / "current").exists()
    else:
        assert done.returncode == 0 and person.uses == "0.1.0", done.stderr
        wrong = ours.release("0.2.0")
        (wrong / "latest.sig").write_text("nonsense")
        assert "not signed by us" in person.installs(wrong, "--quiet").stderr and person.uses == "0.1.0"  # one that is there has to be right


def test_a_new_version_that_does_not_work_here_is_not_used(ours: Ours, person: Person) -> None:
    person.installs(ours.release("0.1.0"))
    done = person.installs(ours.release("0.2.0", broken=True))
    assert done.returncode == 1 and "you still have the one before" in done.stderr and "It can't draw." in done.stderr
    assert person.types().stdout == "0.1.0 started: \n"
    person.installs(ours.release("0.2.0"))  # mended, under the same number
    assert person.uses == "0.2.0"


def test_what_was_left_when_the_computer_went_off_is_set_aside(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = ours.release("0.1.0"), ours.release("0.2.0")
    shared = person.folder / "shared"
    assert person.installs(first, "--quiet").returncode == 0
    assert person.types().returncode == 0

    def broken_off() -> Path:
        number = next(line.split()[1] for line in (second / "latest").read_text().splitlines() if line.startswith("number "))
        left = person.folder / "versions" / f"0.2.0-{number}" / ".venv" / "empty"
        for file in (left, shared / "cache" / "sdists-v10" / "empty", shared / "cache" / "archive-v0" / "library", shared / "python" / "in-use"):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        (shared / "begun").mkdir()
        return left

    left = broken_off()
    assert person.installs(second, "--quiet").returncode == 0
    assert person.uses == "0.2.0" and not left.exists() and not (shared / "begun").exists()
    assert not (shared / "cache").exists() and (shared / "python" / "in-use").exists()  # the one before still runs with it
    aside = [path.name.split("-")[0] for path in (person.folder / "versions").glob("*.gone/*")]
    assert sorted(aside) == ["0.2.0", "cache"]
    looks(person, second, monkeypatch)[0].tidy()
    assert not list((person.folder / "versions").glob("*.gone"))


def test_one_can_go_back_and_forth(ours: Ours, person: Person) -> None:
    assert person.installs(ours.release("0.1.0")).returncode == 0
    assert person.types("back").returncode == 1
    second = ours.release("0.2.0")
    person.installs(second)
    assert person.types("back").stdout == "Back at version 0.1.0.\n"
    assert person.uses == "0.1.0"
    person.types("update", out=second)
    assert person.uses == "0.2.0"
    # The links were changed in place, and nothing was written into the folders that they point to.
    assert not [path for version in (person.folder / "versions").iterdir() for path in version.iterdir() if path.is_symlink()]


def test_one_installer_at_a_time(ours: Ours, person: Person) -> None:
    first = ours.release("0.1.0")
    lock = person.folder / ".installing"
    lock.mkdir(parents=True)
    assert "being installed already" in person.installs(first).stderr
    assert lock.is_dir()  # it belongs to the other one
    os.utime(lock, (time.time() - 7200,) * 2)  # left behind two hours ago
    assert person.installs(first).returncode == 0
    assert not lock.exists()


def test_removing_it_puts_it_into_the_trash(ours: Ours, person: Person) -> None:
    person.installs(ours.release("0.1.0"))  # into the home of somebody who never threw anything away: there is no Trash yet
    done = person.types("remove")
    assert "in the Trash" in done.stdout and not person.folder.exists()
    assert not list((person.home / ".local/bin").iterdir())  # the command that led to it went along
    bin_ = person.home / (".Trash" if THIS == "Mac" else ".local/share/Trash/files")
    (thrown,) = bin_.glob("*/versions/0.1.0-*/start")
    if THIS != "Mac":  # and the program for the files can put it back
        note = (bin_.parent / "info" / f"{thrown.relative_to(bin_).parts[0]}.trashinfo").read_text(encoding="utf-8")
        assert note.startswith(f"[Trash Info]\nPath={person.folder}\nDeletionDate=20")


def test_without_a_key_of_ours_nothing_is_installed(person: Person, tmp_path: Path) -> None:
    script = tmp_path / "install.sh"
    script.write_text(release.SIGNED_BY.sub("  signed_by=''", (ROOT / "install.sh").read_text(encoding="utf-8")))
    done = person.installs(tmp_path)
    assert done.returncode == 1 and "no release" in done.stderr
    assert not list(person.home.iterdir())


def test_a_version_that_does_not_start_gives_way_to_the_one_before(ours: Ours, person: Person) -> None:
    person.installs(ours.release("0.1.0"))
    bad = ours.release("0.2.0", ends=True)
    person.installs(bad, "--quiet")
    assert person.types("connect").returncode == 1 and person.uses == "0.2.0"  # only a real start counts
    assert person.types("--no-browser", "--port", "8765").returncode == 1  # the one after the button
    done = person.types()
    assert done.stdout.startswith(f"Version 0.2.0 did not start on this {THIS}. Your designs are as they were.\nBack at version 0.1.0.\n0.1.0 started")
    assert person.types().stdout == "0.1.0 started: \n" and (person.folder / "passed-over").read_text().strip().isdigit()
    person.installs(ours.release("0.3.0"), "--quiet")
    assert [person.types().stdout for _ in range(2)] == ["0.3.0 started: \n"] * 2


def test_who_goes_back_by_hand_stays_there(ours: Ours, person: Person) -> None:
    person.installs(ours.release("0.1.0"))
    person.installs(ours.release("0.2.0", ends=True), "--quiet")
    person.types()
    assert person.types("back").stdout == "Back at version 0.1.0.\n"
    assert [person.types().stdout for _ in range(2)] == ["0.1.0 started: \n"] * 2


def test_open_maker_says_that_it_runs(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    out = ours.release("0.1.0")
    person.installs(out, "--quiet")
    assert (person.folder / "on-trial").read_text() == "new\n"
    looks(person, out, monkeypatch)[0].runs()
    assert (person.folder / "on-trial").read_text() == ""


def test_it_says_what_is_missing(ours: Ours, person: Person, tmp_path: Path) -> None:
    first = ours.release("0.1.0")
    done = person._run("/bin/sh", str(first / "install.sh"), out=tmp_path / "nowhere")
    assert done.returncode == 75 and done.stderr == "The list of versions could not be fetched. Are you online? Nothing was changed.\n"
    if THIS != "Mac":
        return
    old = tmp_path / "old"
    old.mkdir()
    (old / "sw_vers").write_text("#!/bin/sh\necho 11.7.10\n")
    (old / "sw_vers").chmod(0o755)
    for command in ([str(first / "install.sh")], [str(ROOT / "start"), "--prepare"]):
        done = subprocess.run(["/bin/sh", *command], env={"HOME": str(person.home), "PATH": f"{old}:/usr/bin:/bin"}, capture_output=True, text=True, timeout=30, check=False)
        assert done.returncode == 1 and "needs macOS 12 or newer. This Mac has macOS 11.7.10" in done.stderr


def test_without_internet_it_says_one_plain_sentence(tmp_path: Path) -> None:
    code = tmp_path / "code"
    code.mkdir()
    (code / "start").write_text((ROOT / "start").read_text(encoding="utf-8"), encoding="utf-8")
    nowhere = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "https_proxy": "http://127.0.0.1:9"}
    done = subprocess.run(["/bin/sh", str(code / "start")], env=nowhere, capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 1 and done.stderr.startswith("Open Maker needs the internet once") and done.stderr.count("\n") == 1


def test_what_is_in_place_starts_without_uv_and_without_internet(tmp_path: Path) -> None:
    code = tmp_path / "code"
    (code / ".venv/bin").mkdir(parents=True)
    for name in ("start", "uv.lock"):
        (code / name).write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    (code / ".venv/bin/python").symlink_to(sys.executable)
    (code / ".venv/bin/open-maker").write_text('#!/bin/sh\necho "it runs: $*"\n')
    (code / ".venv/bin/open-maker").chmod(0o755)

    def starts(folder: Path) -> tuple[int, str]:
        nowhere = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "https_proxy": "http://127.0.0.1:9"}
        done = subprocess.run(["/bin/sh", str(folder / "start"), "--port", "9"], env=nowhere, capture_output=True, text=True, timeout=30, check=False)
        return done.returncode, done.stdout

    assert starts(code)[0] == 1  # nobody has said that it is in place
    lock = subprocess.run("cksum < uv.lock", shell=True, cwd=code, capture_output=True, text=True, check=True).stdout.strip()  # noqa: S602
    (code / ".venv/.in-place").write_text(f"{lock} {code.resolve()}\n")
    assert starts(code) == (0, "it runs: --port 9\n")
    code.rename(tmp_path / "moved")  # what lies in there remembers its place
    assert starts(tmp_path / "moved")[0] == 1
    (tmp_path / "moved").rename(code)
    with (code / "uv.lock").open("a") as lines:
        lines.write("# newer\n")
    assert starts(code)[0] == 1


def test_no_shell_script_deletes_anything() -> None:
    scripts = [ROOT / "install.sh", ROOT / "start"]
    for script in scripts:
        code = re.sub(r"(^|\s)#.*", "", script.read_text(encoding="utf-8"))
        assert not re.search(r"\b(rm|unlink|shred)\b|-delete\b|--delete\b", code), script.name


def test_no_download_waits_long_for_an_address_that_never_answers() -> None:
    fetched = [line for script in ("install.sh", "start") for line in (ROOT / script).read_text(encoding="utf-8").splitlines() if re.match(r"\s*curl ", line)]
    assert len(fetched) == 2
    for line in fetched:
        assert "--connect-timeout 10 " in line and "--speed-limit 1000 --speed-time 20 " in line and "--max-time" not in line  # slow internet may take its time


# Looking for a new version


def looks(person: Person, out: Path, monkeypatch: pytest.MonkeyPatch, root: Path | None = None, brings: bool = False) -> tuple[Updates, list[str]]:
    """Open Maker as it runs at the person's, and what it asks the internet for. ``brings``: it also puts a new version in place."""

    monkeypatch.setenv("OPEN_MAKER_HOME", str(person.folder))
    monkeypatch.setenv("OPEN_MAKER_FROM", out.as_uri())
    asked: list[str] = []

    def get(url: str) -> bytes:
        asked.append(url)
        return Path(url.removeprefix("file://")).read_bytes()

    monkeypatch.setenv("HOME", str(person.home))
    updates = Updates(Settings(person.home / "settings"), root or (person.folder / "current").resolve(), get)
    if not brings:
        monkeypatch.setattr(updates, "bring", lambda pressed=False: None)
    return updates, asked


def at_rest(updates: Updates) -> dict[str, Any]:
    until = time.monotonic() + 30
    while (updates.looking or updates.working) and time.monotonic() < until:
        time.sleep(0.02)
    return updates.describe()


def soon(updates: Updates, after: float = A_WHILE) -> None:
    updates.soon(after)
    for thread in threading.enumerate():
        if thread.name == "maker-updates":
            thread.join(20)


def test_it_looks_when_the_page_opens_and_every_six_hours_and_says_nothing_about_you(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    new = ours.release("0.2.0", "Round corners", "Faster")
    updates, asked = looks(person, new, monkeypatch)
    assert updates.describe()["version"] is None
    soon(updates)
    soon(updates)
    assert asked == [f"{new.as_uri()}/latest", f"{new.as_uri()}/latest.sig"]
    said = updates.describe()
    assert (said["version"], said["what"], said["passed"], said["looking"]) == ("0.2.0", ["Round corners", "Faster"], None, False)
    assert said["looked"]["trouble"] == "" and abs(said["looked"]["at"] - time.time()) < 20
    for hours, after, times in ((0.2, A_WHILE, 4), (5.9, SIX_HOURS, 4), (6.1, SIX_HOURS, 6), (0, 0, 8)):  # the last one is the button
        updates.settings.set(looked={"at": time.time() - hours * 3600, "trouble": ""})
        soon(updates, after)
        assert len(asked) == times


def test_it_says_that_it_could_not_look_and_keeps_what_it_knows(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    new = ours.release("0.2.0")
    updates, _ = looks(person, new, monkeypatch)
    soon(updates)
    (new / "latest").unlink()
    soon(updates, 0)
    assert updates.describe()["looked"]["trouble"] == "GitHub doesn't answer at the moment." and updates.describe()["version"] == "0.2.0"


def test_it_says_whether_the_internet_is_missing_here_or_github_has_trouble() -> None:
    def fetched_after(wrong: Exception) -> str:
        def asks(*_: Any, **__: Any) -> None:
            raise wrong

        with pytest.MonkeyPatch.context() as here, pytest.raises(MakerError) as seen:
            here.setattr("urllib.request.OpenerDirector.open", asks)
            fetch("https://github.com/x")
        return why_not(seen.value)

    answered = lambda code: urllib.error.HTTPError("https://github.com/x", code, "", Message(), None)  # noqa: E731
    assert fetched_after(urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided"))) == "This computer isn't online, or it can't find GitHub."
    assert fetched_after(answered(503)) == "GitHub has trouble of its own at the moment (it says 503)."
    assert fetched_after(answered(404)) == "GitHub has no version of Open Maker at the moment."
    assert fetched_after(urllib.error.URLError(TimeoutError())) == "GitHub doesn't answer at the moment."


def test_after_a_look_that_failed_it_does_not_wait_six_hours(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    updates, asked = looks(person, ours.release("0.2.0"), monkeypatch)
    for minutes, trouble, times in ((5, "GitHub doesn't answer at the moment.", 0), (11, "", 0), (11, "GitHub doesn't answer at the moment.", 2)):
        updates.settings.set(looked={"at": time.time() - minutes * 60, "trouble": trouble})
        soon(updates, SIX_HOURS)
        assert len(asked) == times, (minutes, trouble)
    newest = updates.settings.get("newest")["number"]
    for again, times in ((time.time() + 3600, 2), (time.time() - 1, 4)):  # it did not work here, and waits a day. Or it could only not be fetched
        updates.settings.set(looked={"at": time.time() - 11 * 60, "trouble": ""}, update_failed={"number": newest, "says": "", "again": again})
        soon(updates, SIX_HOURS)
        assert len(asked) == times


def test_it_does_not_look_when_switched_off_or_not_installed(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    new = ours.release("0.2.0")
    updates, asked = looks(person, new, monkeypatch)
    updates.switch(False)
    soon(updates)
    assert asked == [] and updates.describe()["on"] is False
    soon(updates, 0)  # but the button still does what it says
    assert len(asked) == 2 and updates.describe()["version"] == "0.2.0"
    updates.switch(False)
    assert updates.describe()["version"] is None
    from_code, asked = looks(person, new, monkeypatch, root=ROOT)
    from_code.switch(True)
    soon(from_code)
    assert asked == [] and from_code.describe()["possible"] is False


def test_switched_off_it_forgets_what_it_knew_and_switched_on_it_looks_at_once(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    updates, asked = looks(person, ours.release("0.2.0"), monkeypatch)
    soon(updates)
    updates.switch(False)
    said = updates.describe()
    assert (said["version"], said["looked"]) == (None, None)  # or the page would say that this is the newest version
    for times in (4, 8):
        updates.switch(True)
        assert at_rest(updates)["version"] == "0.2.0" and len(asked) == times
        updates.switch(False)
        soon(updates, 0)  # somebody pressed the button in between, and that brings nothing by itself
    updates.settings.set(newest=None)  # an older Open Maker forgot only this
    assert updates.describe()["looked"] is None
    updates.settings.set(looked={"at": time.time(), "trouble": "GitHub doesn't answer at the moment."})
    assert updates.describe()["looked"]["trouble"]


def test_a_list_that_we_did_not_sign_is_as_if_it_were_not_there(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    new = ours.release("0.2.0")
    (new / "latest").write_text((new / "latest").read_text().replace("0.2.0", "6.6.6"))
    updates, asked = looks(person, new, monkeypatch)
    soon(updates)
    assert asked and updates.describe()["version"] is None and "not a list that we signed" in updates.describe()["looked"]["trouble"]


def test_a_version_that_one_went_back_from_is_not_offered_again(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    second = ours.release("0.2.0")
    person.installs(second)
    person.types("back")
    updates, _ = looks(person, second, monkeypatch)
    updates.look()
    assert updates.describe()["version"] is None and updates.describe()["passed"] == "0.2.0"
    updates, _ = looks(person, ours.release("0.3.0"), monkeypatch)
    updates.look()
    assert updates.describe()["version"] == "0.3.0"


def test_a_new_version_is_put_in_place_quietly_and_the_next_start_takes_it(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    updates, _ = looks(person, ours.release("0.2.0", "Round corners"), monkeypatch, brings=True)
    soon(updates)
    said = at_rest(updates)
    assert (said["state"], said["version"], said["what"], said["says"]) == ("ready", "0.2.0", ["Round corners"], "")
    assert updates.root.name.startswith("0.1.0-") and person.uses == "0.2.0"  # this one goes on, and the next start takes the new one
    over = threading.Event()
    updates.relaunch(over.set)
    assert over.wait(5) and updates.describe()["state"] == "relaunching"
    assert person.types("--no-browser").stdout == "0.2.0 started: --no-browser\n"
    assert person.types("back").stdout == "Back at version 0.1.0.\n"


def test_nothing_is_brought_while_somebody_waits_for_a_drawing(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    updates, _ = looks(person, ours.release("0.2.0"), monkeypatch, brings=True)
    draws = [True]
    updates._idle = lambda: not draws[0]
    soon(updates)
    time.sleep(0.3)
    assert updates.describe()["state"] == "working" and person.uses == "0.1.0"
    draws[0] = False
    assert at_rest(updates)["state"] == "ready"


def test_one_that_does_not_work_here_bothers_nobody_and_is_tried_again_the_next_day(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    out = ours.release("0.2.0", broken=True)
    updates, _ = looks(person, out, monkeypatch, brings=True)
    tries: list[float] = []
    idle = updates._idle
    updates._idle = lambda: (tries.append(0), idle())[1]
    soon(updates)
    said = at_rest(updates)
    assert (said["state"], person.uses, len(tries)) == ("failed", "0.1.0", 1) and f"did not work on this {THIS}" in said["says"]
    soon(updates, 0)
    assert at_rest(updates)["state"] == "failed" and len(tries) == 1  # it looked again, and left it at that
    updates.bring(pressed=True)  # somebody wants to know now
    at_rest(updates)
    updates.settings.set(update_failed={**updates.settings.get("update_failed"), "again": time.time() - 1})  # a day later
    soon(updates, 0)
    at_rest(updates)
    assert len(tries) == 3
    updates, _ = looks(person, ours.release("0.3.0"), monkeypatch, brings=True)  # the next one doesn't wait for that
    soon(updates, 0)
    assert at_rest(updates)["state"] == "ready" and person.uses == "0.3.0"


def test_without_internet_the_next_look_tries_again(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    out = ours.release("0.2.0")
    package = out / "open-maker-0.2.0.tar.gz"
    package.rename(out / "away")
    updates, _ = looks(person, out, monkeypatch, brings=True)
    soon(updates)
    assert at_rest(updates)["says"] == "Version 0.2.0 could not be fetched. Are you online? Nothing was changed."
    (out / "away").rename(package)
    soon(updates, 0)
    assert at_rest(updates)["state"] == "ready"


def test_switched_off_it_only_brings_what_somebody_asks_for(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    updates, _ = looks(person, ours.release("0.2.0"), monkeypatch, brings=True)
    updates.switch(False)
    soon(updates, 0)
    said = at_rest(updates)
    assert (said["version"], said["state"], person.uses) == ("0.2.0", "", "0.1.0")
    with pytest.raises(MakerError, match="no new version in place"):
        updates.relaunch(lambda: None)
    updates.bring(pressed=True)
    assert at_rest(updates)["state"] == "ready"


def test_one_goes_back_to_what_has_really_run(ours: Ours, person: Person) -> None:
    """Two versions came quietly, one after the other, and nobody started the first."""

    person.installs(ours.release("0.1.0"))
    person.installs(ours.release("0.2.0"), "--quiet")
    person.installs(ours.release("0.3.0"), "--quiet")
    assert person.types().stdout == "0.3.0 started: \n"
    assert person.types("back").stdout == "Back at version 0.1.0.\n"


def test_old_versions_are_tidied_away_and_nothing_else(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for version in ("0.1.0", "0.2.0", "0.3.0"):
        out = ours.release(version)
        person.installs(out, "--quiet")
        person.types()
    versions = person.folder / "versions"
    (versions / "my notes").mkdir()
    (versions / "9.9-1").mkdir()  # no release of ours lies in it
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / ".release").touch()
    (versions / "0.0.1-1").symlink_to(elsewhere)
    updates, _ = looks(person, out, monkeypatch)
    (person.folder / ".installing").mkdir()
    updates.tidy()
    assert len(list(versions.glob("0.1.0-*"))) == 1  # not while the installer is at work
    (person.folder / ".installing").rmdir()
    updates.tidy()
    assert {re.sub(r"-\d{5,}", "", path.name) for path in versions.iterdir()} == {"0.2.0", "0.3.0", "my notes", "9.9-1", "0.0.1-1"}
    assert (elsewhere / ".release").exists() and not (person.folder / ".installing").exists()


def test_tidying_that_was_broken_off_locks_nobody_out_and_goes_on_later(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    for version in ("0.1.0", "0.2.0", "0.3.0"):
        out = ours.release(version)
        person.installs(out, "--quiet")
        person.types()
    updates, _ = looks(person, out, monkeypatch)
    versions, deletes = person.folder / "versions", shutil.rmtree

    def stopped_in_the_middle(folder: Path, **_: object) -> None:
        assert not (person.folder / ".installing").exists()
        (folder / ".release").unlink()  # some of it is gone already

    monkeypatch.setattr("open_maker.updates.shutil.rmtree", stopped_in_the_middle)
    updates.tidy()
    assert len(list(versions.iterdir())) == 3 and person.installs(out, "--quiet").returncode == 0
    monkeypatch.setattr("open_maker.updates.shutil.rmtree", deletes)
    updates.tidy()
    assert sorted(path.name.split("-")[0] for path in versions.iterdir()) == ["0.2.0", "0.3.0"]


def test_a_list_that_cannot_be_read_is_refused() -> None:
    assert read_list("version 0.2.0\nnumber 7\nwhat one\nwhat two\n") == {"version": "0.2.0", "number": 7, "what": ["one", "two"]}
    for text in ("", "version ../../x\nnumber 7\n", "version 0.2.0\nnumber x\n"):
        with pytest.raises(ValueError):
            read_list(text)


def test_the_page_can_ask_for_it(ask: Any) -> None:
    status, answer = ask("/api/updates", {"on": False})
    assert status == 200 and answer["data"]["on"] is False
    status, answer = ask("/api/update", {})
    assert status == 409 and "installer" in answer["error"]["message"]


def test_a_new_start_waits_until_the_ai_is_done(ask: Any, server: Server, ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    updates, _ = looks(person, ours.release("0.2.0"), monkeypatch, brings=True)
    server.maker.updates = updates
    soon(updates)
    assert at_rest(updates)["state"] == "ready"
    server.maker.turns["a-design"] = object()  # type: ignore[assignment]  # an AI is at work on it
    status, answer = ask("/api/update", {"relaunch": True})
    assert status == 200 and answer["data"]["state"] == "relaunching"
    time.sleep(1.2)
    assert not server.again and ask("/api/health")[1]["data"]["update"]["state"] == "relaunching"  # it still answers
    server.maker.turns.clear()
    until = time.monotonic() + 10
    while not server.again and time.monotonic() < until:
        time.sleep(0.05)
    assert server.again


# Making a release


def test_a_release_needs_the_key_that_the_installer_knows(ours: Ours, tmp_path: Path) -> None:
    release.fits(ours.code, ours.key)
    with pytest.raises(SystemExit, match="no key"):
        release.fits(ours.code, tmp_path / "none")
    with pytest.raises(SystemExit, match="doesn't know the key"):
        release.fits(ours.code, Ours(tmp_path / "others").key)


def test_only_the_first_release_brings_its_key_along(ours: Ours, tmp_path: Path) -> None:
    installer = ours.code / "install.sh"
    knows = installer.read_text()
    installer.write_text(release.SIGNED_BY.sub("  signed_by=''", knows))
    with pytest.raises(SystemExit, match="doesn't know the key"):
        release.fits(ours.code, ours.key)
    assert f"signed_by='{release.fits(ours.code, ours.key, first=True)}'" in knows
    installer.write_text(knows)
    with pytest.raises(SystemExit, match="doesn't know the key"):
        release.fits(ours.code, Ours(tmp_path / "others").key, first=True)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A folder of the code that knows the repository by its first address, and somebody else's as well."""

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for name, address in (("github", f"https://github.com/{release.REPO}.git"), ("fork", "https://github.com/somebody/open-maker.git"), ("done", f"https://github.com/{release.PRIVATE}.git")):
        subprocess.run(["git", "-C", str(tmp_path), "remote", "add", name, address], check=True)
    return tmp_path


def test_the_private_repository_is_renamed_before_there_is_a_public_one(folder: Path) -> None:
    rename, wait, make = release.publishing("0.1.0", folder, "PRIVATE", "")
    assert rename[1:] == (f"gh repo rename open-maker-private --repo {release.REPO} --yes", f"git remote set-url github https://github.com/{release.PRIVATE}.git")
    assert len(wait) == 1 and "would publish that work" in wait[0]  # the old address is the public one from then on
    assert make[1].startswith(f"gh repo create {release.REPO} --public") and "HEAD:refs/heads/main refs/tags/v0.1.0" in make[2]


def test_the_lines_fit_what_is_on_github(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release, "on_main", lambda _root: True)

    def commands(here: str, private: str) -> str:
        return " ".join(command for step in release.publishing("0.1.1", folder, here, private) for command in step[1:])

    renamed, later = commands("", "PRIVATE"), commands("PUBLIC", "PRIVATE")
    assert "gh repo create" in renamed and "rename" not in renamed
    assert later.startswith("git push") and "gh release create v0.1.1" in later and "gh repo" not in later
    assert "refs/heads/main" in renamed and "refs/heads" not in later  # `main` takes only pull requests by then, so only the tag goes there
    assert "npm" not in later  # it gets every release by itself (.github/workflows/npm.yml)
    monkeypatch.setattr(release, "on_main", lambda _root: False)
    assert commands("PUBLIC", "PRIVATE") == ""  # a version that nobody could find in `main`
    monkeypatch.setattr(release, "on_main", lambda _root: True)
    for unclear in (("PRIVATE", "PRIVATE"), ("?", ""), ("PRIVATE", "?")):
        assert commands(*unclear) == ""  # then only a sentence, and no line that could make something public


@pytest.mark.parametrize(
    ("answer", "means"),
    [
        (f'echo \'{{"nameWithOwner": "{release.REPO}", "visibility": "PRIVATE"}}\'', "PRIVATE"),
        (f'echo \'{{"nameWithOwner": "{release.PRIVATE}", "visibility": "PRIVATE"}}\'', ""),  # renamed, and still answers to the old name
        ("echo 'GraphQL: Could not resolve to a Repository with the name' >&2; exit 1", ""),
        ("echo 'error connecting to api.github.com' >&2; exit 1", "?"),
    ],
)
def test_github_is_only_read(answer: str, means: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "gh").write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/asked\n{answer}\n')
    (tmp_path / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    assert release.on_github(release.REPO) == means
    assert (tmp_path / "asked").read_text().split()[:3] == ["repo", "view", release.REPO]


GREEN = ("Python", "Page", "Mac, part 1 of 2", "Mac, part 2 of 2", "All checks")


@pytest.mark.parametrize(
    ("said", "means"),
    [
        ({}, {"Python", "Page", "Mac", "All checks"}),
        ({"Page": "SKIPPED"}, {"Python", "Mac", "All checks"}),  # the change couldn't have broken it. So it is looked at here
        ({"Mac, part 2 of 2": "SKIPPED"}, {"Python", "Page", "All checks"}),
        ({"All checks": "FAILURE"}, set()),
        ({"All checks": None}, set()),  # still running
        ({"files": "0" * 40}, set()),  # what was merged isn't what was tested
        ({"main": "0" * 40}, set()),  # `main` has gone on, or this folder has something of its own
        ({"request": None}, set()),  # it came without a pull request
        ({"gh": "echo 'error connecting to api.github.com' >&2; exit 1"}, set()),
        ({"gh": "echo '{\"data\": {\"repository\": null}}'"}, set()),
        ({"gh": "echo 'not at all what we expect'"}, set()),
    ],
)
def test_only_what_github_has_surely_tested_is_left_out(said: dict[str, Any], means: set[str], tmp_path: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=We", "-c", "user.email=we@example.com", "commit", "-q", "--allow-empty", "-m", "One"], check=True)
    commit, files = release.run("git", "rev-parse", "HEAD", "HEAD^{tree}", folder=folder).split()
    runs = [{"name": name, "conclusion": said.get(name, "SUCCESS")} for name in GREEN]
    last = {"tree": {"oid": said.get("files", files)}, "checkSuites": {"nodes": [{"checkRuns": {"nodes": runs}}]}}
    merged = said.get("main", commit)
    requests = [{"mergeCommit": None, "commits": {"nodes": []}}, {"mergeCommit": {"oid": said.get("request", merged)}, "commits": {"nodes": [{"commit": last}]}}]
    (tmp_path / "answer").write_text(json.dumps({"data": {"repository": {"ref": {"target": {"oid": merged, "associatedPullRequests": {"nodes": requests}}}}}}))
    (tmp_path / "gh").write_text(f"#!/bin/sh\n{said.get('gh', f'cat {tmp_path}/answer')}\n")
    (tmp_path / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    assert release.checked(folder) == means


def test_whatever_github_left_out_is_tested_here(monkeypatch: pytest.MonkeyPatch) -> None:
    def tested(*green: str) -> str:
        shown: list[str] = []
        monkeypatch.setattr(release, "show", lambda *command, **_: shown.append(" ".join(command)))
        release.what_is_left_to_test(set(green))
        return " ".join(shown)

    assert tested("Python", "Mac", "Page", "All checks") == ""
    assert "pytest" in tested("Python", "Page") and "pytest" in tested("Mac", "Page") and "npm test" not in tested("Page")
    assert "npm test" in tested("Python", "Mac") and "run --silent build" in tested("Python", "Mac") and "pytest" not in tested("Python", "Mac")
    assert "pytest" in tested() and "npm test" in tested()


def test_the_passphrase_is_asked_for_at_the_beginning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ours: Ours) -> None:
    locked = tmp_path / "locked"
    subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "right words", "-f", str(locked)], check=True)
    answers = tmp_path / "answers"
    answers.write_text(f"#!/bin/sh\nhead -1 {tmp_path}/typed; tail -n +2 {tmp_path}/typed > {tmp_path}/rest; cp {tmp_path}/rest {tmp_path}/typed\n")
    answers.chmod(0o755)
    monkeypatch.setenv("SSH_ASKPASS", str(answers))
    monkeypatch.setenv("SSH_ASKPASS_REQUIRE", "force")
    ours.release("0.0.9")
    (tmp_path / "typed").write_text("wrong words\n\n")  # and then Enter, which gives up
    with pytest.raises(SystemExit, match="Nothing was done"), release.unlocked(locked):
        raise AssertionError("it went on")
    (tmp_path / "typed").write_text("right words\n")
    with release.unlocked(locked) as opened:
        release.pack(ours.code, "0.1.0", ["New"], locked.with_name("locked.pub"), tmp_path / "out", opened=opened)
        knows = subprocess.run(["/usr/bin/ssh-add", "-l"], env=opened, capture_output=True, text=True, check=False)
        assert "ED25519" in knows.stdout
    assert (tmp_path / "out" / "latest.sig").read_text().startswith("-----BEGIN SSH SIGNATURE")
    assert subprocess.run(["/usr/bin/ssh-add", "-l"], env=opened, capture_output=True, check=False).returncode  # and is forgotten


def test_the_number_and_what_is_new_come_before_the_release(tmp_path: Path) -> None:
    (tmp_path / "open_maker").mkdir()
    (tmp_path / "desktop").mkdir()
    (tmp_path / "open_maker/__init__.py").write_text('__version__ = "0.1.0"\n')
    (tmp_path / "npm").mkdir()
    (tmp_path / "claude-plugin/.claude-plugin").mkdir(parents=True)
    for name in ("desktop/package.json", "desktop/package-lock.json", "npm/package.json", "claude-plugin/.claude-plugin/plugin.json"):
        (tmp_path / name).write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(SystemExit, match="never gives a number twice"):
        release.set_number(tmp_path, "1.0.1")
    release.set_number(tmp_path, "7.8.9")
    assert (tmp_path / "open_maker/__init__.py").read_text() == '__version__ = "7.8.9"\n'
    for name, times in (("desktop/package.json", 1), ("desktop/package-lock.json", 2), ("npm/package.json", 1), ("claude-plugin/.claude-plugin/plugin.json", 1)):  # nothing else in there moves
        before, after = ((folder / name).read_text(encoding="utf-8").splitlines() for folder in (ROOT, tmp_path))
        assert [new.strip() for old, new in zip(before, after, strict=True) if old != new] == ['"version": "7.8.9",'] * times
    changes = tmp_path / "CHANGELOG.md"
    changes.write_text("# What changed\n\n## 0.2.0, May 2027\n\n- Round corners.\n\n## 0.1.0, December 2026\n\nThe first.\n")
    assert (release.notes(tmp_path, "0.2.0"), release.notes(tmp_path, "0.1.0")) == ("- Round corners.\n", "The first.\n")
    changes.write_text("## 0.2.0\n\n[The list](THIRD_PARTY.md), [how](docs/install.md#on-windows) and [who](https://example.com).\n")
    ours = f"https://github.com/{release.REPO}/blob/v0.2.0"
    assert release.notes(tmp_path, "0.2.0") == f"[The list]({ours}/THIRD_PARTY.md), [how]({ours}/docs/install.md#on-windows) and [who](https://example.com).\n"  # GitHub shows them on another page
    changes.write_text("# What changed\n\n## 0.2.0, May 2027\n\n- Round corners.\n\n## 0.1.0, December 2026\n\nThe first.\n")
    for missing in ("0.2", "0.3.0"):
        with pytest.raises(SystemExit, match="says nothing about"):
            release.notes(tmp_path, missing)


def test_the_signed_list_names_every_file(ours: Ours) -> None:
    (ours.code.parent / "release-1").mkdir()
    (ours.code.parent / "release-1" / "Open Maker.dmg").write_bytes(b"an app")
    out = ours.release("0.1.0", "New")
    named = dict(line.split(" ", 2)[:0:-1] for line in (out / "latest").read_text().splitlines() if line.startswith("file "))
    assert named == {name: release.checksum(out / name) for name in ("Open Maker.dmg", "install.sh", "open-maker-0.1.0.tar.gz")}


def test_with_the_app_the_list_is_signed_once_more_and_stays_the_same_version(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    out = ours.release("0.1.0", "New")
    in_the_app = read_list((out / "latest").read_text())
    (out / "Open-Maker-0.1.0-mac-arm64.dmg").write_bytes(b"an app")
    release.sign_list("0.1.0", ["New"], ours.key, out, time.gmtime(1_800_000_000 + ours.releases), window=3)
    text = (out / "latest").read_text()
    assert read_list(text) == in_the_app and "\nwindow 3\n" in text and f"file {release.checksum(out / 'Open-Maker-0.1.0-mac-arm64.dmg')} Open-Maker-0.1.0-mac-arm64.dmg\n" in text
    assert "latest" not in text  # nor its signature
    person.installs(out, "--quiet")  # the lines for the app are nothing to the installer
    assert person.uses == "0.1.0" and looks(person, out, monkeypatch)[0].describe()["possible"]


def test_a_window_that_changed_goes_out_with_a_higher_number(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """From 0.1.1 to 0.1.6 the icon and the menus changed and the number didn't, so whoever had the app kept the old ones."""

    git = lambda *words: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *words], cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
    package, icon = tmp_path / "desktop/package.json", tmp_path / "desktop/resources/icon.png"

    def says(window: int, electron: str = "45.0.0", version: str = "0.1.0") -> None:
        package.write_text(json.dumps({"version": version, "window": window, "devDependencies": {"electron": electron, "typescript": version}}))

    icon.parent.mkdir(parents=True)
    icon.write_bytes(b"old")
    says(2)
    git("init", "-q")
    with pytest.raises(SystemExit, match="No version is here"):
        release.window_has_its_number(tmp_path)
    git("add", "-A")
    git("commit", "-qm", "x")
    for version in ("v0.1.9", "v0.1.10"):
        git("tag", version)
    says(2, version="0.2.0")  # another version of Open Maker in the same window
    release.window_has_its_number(tmp_path)
    assert "It is the one of v0.1.10." in capsys.readouterr().out
    says(2, electron="46.0.0")
    with pytest.raises(SystemExit, match=r"since v0\.1\.10 \(electron\)\. Raise `window` in desktop/package\.json to 3"):
        release.window_has_its_number(tmp_path)
    says(2)
    icon.write_bytes(b"new")
    with pytest.raises(SystemExit, match=r"desktop/resources/icon\.png"):
        release.window_has_its_number(tmp_path)
    says(3)
    release.window_has_its_number(tmp_path)
    assert "It changed since v0.1.10, which had 2." in capsys.readouterr().out


def test_the_button_in_the_readme_finds_the_app_of_each_release(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="lead nowhere"):
        release.under_one_name("0.2.0", tmp_path, release.MAC)
    for name, always in (("Open-Maker-0.2.0-mac-arm64.dmg", "Open-Maker.dmg"), ("Open-Maker-0.2.0-windows-x64.exe", "Open-Maker.exe"), ("Open-Maker-0.2.0-linux-amd64.deb", "Open-Maker.deb")):
        (tmp_path / name).write_bytes(name.encode())
        release.under_one_name("0.2.0", tmp_path, always)
        assert (tmp_path / always).samefile(tmp_path / name)


def test_the_installer_for_windows_is_the_one_that_github_made_of_these_files_and_somebody_tried(ours: Ours, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The archive beside it leaves out the app's own files. So an older one, or one from a stranger's copy, would have passed for ours."""

    ours.release("0.2.0")
    tree = release.run("git", "rev-parse", "HEAD^{tree}", folder=ours.code)
    file, name, linux = b"an app", "Open-Maker-0.2.0-windows-x64.exe", "Open-Maker-0.2.0-linux-amd64.deb"
    good = {"head_repository": {"full_name": release.REPO}, "path": ".github/workflows/ci.yml", "event": "pull_request", "conclusion": "success", "head_sha": "abc"}
    fetched: list[str] = []

    def fetch(*command: str, **_: Any) -> None:
        fetched.append(command[3])
        Path(command[-1]).mkdir(exist_ok=True)
        (Path(command[-1]) / (linux if command[-3] == "linux" else name)).write_bytes(file)

    def take(number: str = "7", tried: str = hashlib.sha256(file).hexdigest(), its_tree: str = tree, which: str = release.WINDOWS, **other: Any) -> Path:
        monkeypatch.setattr(release, "ask_github", lambda where: {"tree": {"sha": its_tree}} if where == "git/commits/abc" else {**good, **other})
        return release.made_by_github(number, tried, "0.2.0", ours.code, tmp_path, which)

    monkeypatch.setattr(release, "show", fetch)
    for wrong, says in (
        ({"number": "latest"}, "the number of a run"), ({"tried": "4524aa74"}, "64 letters"), ({"its_tree": "another"}, "of other files"), ({"conclusion": "failure"}, "not green"), ({"conclusion": None}, "isn't finished"),
        ({"head_repository": {"full_name": "somebody/open-maker"}}, "somebody else's copy"), ({"head_repository": None}, "somebody else's copy"), ({"event": "push"}, "not the check"), ({"path": ".github/workflows/other.yml"}, "not the check"),
    ):  # fmt: skip
        with pytest.raises(SystemExit, match=says):
            take(**wrong)
    assert not fetched
    with pytest.raises(SystemExit, match="not the file that somebody tried"):
        take(tried="0" * 64)
    assert take() == tmp_path / "windows" / name and fetched == ["7", "7"]
    assert take(which=release.LINUX) == tmp_path / "linux" / linux


@pytest.mark.parametrize("said", [[], ["--windows", "7", "--only-mac"]])
def test_windows_is_never_left_out_by_accident(monkeypatch: pytest.MonkeyPatch, said: list[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["release.py", "99.0.0", "--what", "New", *said])
    with pytest.raises(SystemExit, match="or say --only-mac|Or say --only-mac"):
        release.main()


@pytest.mark.parametrize("said", [[], ["--tried-linux", "a" * 64, "--without-linux"]])
def test_nor_is_linux(monkeypatch: pytest.MonkeyPatch, said: list[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["release.py", "99.0.0", "--what", "New", "--run", "7", "--tried", "b" * 64, *said])
    with pytest.raises(SystemExit, match="Or say --without-linux"):
        release.main()


def test_the_installer_for_windows_holds_the_same_code_and_gives_the_version_its_number(ours: Ours, tmp_path: Path) -> None:
    """GitHub made it for the pull request. With another number everybody who installs it would be offered the same version again."""

    ours.release("0.2.0")
    made = tmp_path / "windows"
    release.pack(ours.code, "0.2.0", [], None, made, time.gmtime(1_800_000_000))
    installer = made / "Open-Maker-0.2.0-windows-x64.exe"
    with pytest.raises(SystemExit, match="with two files beside it"):
        release.of_the_same_code(installer, "0.2.0", ours.code)
    installer.write_bytes(b"an app")
    assert not (made / "latest.sig").exists()  # there is no key on GitHub
    at = release.of_the_same_code(installer, "0.2.0", ours.code)
    assert f"\nnumber {time.strftime('%Y%m%d%H%M%S', at)}\n" in (made / "latest").read_text()
    (ours.code / "start").write_text("#!/bin/sh\necho another\n")
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qam", "x"], cwd=ours.code, check=True)
    with pytest.raises(SystemExit, match="other code than this folder"):
        release.of_the_same_code(installer, "0.2.0", ours.code)


def test_a_release_leaves_the_apps_out(ours: Ours) -> None:
    (ours.code / "desktop").mkdir()
    (ours.code / "desktop" / "main.ts").touch()
    (ours.code / "docs" / "made").mkdir(parents=True)
    (ours.code / "docs" / "made" / "film.webp").touch()  # 9 MB, and an update is 3
    out = ours.release("0.1.0", "New")
    listed = subprocess.run(["tar", "-tzf", str(out / "open-maker-0.1.0.tar.gz")], capture_output=True, text=True, check=True).stdout.split()
    assert "open-maker-0.1.0/install.sh" in listed and not [name for name in listed if "desktop" in name or "film" in name]
    assert {path.name for path in out.iterdir()} == {"install.sh", "latest", "latest.sig", "open-maker-0.1.0.tar.gz"}


def test_back_checks_the_library_before_switching(ours: Ours, person: Person) -> None:
    person.installs(ours.release("0.1.0"))
    person.installs(ours.release("0.2.0"))
    current = person.folder / "current"
    (current / "open_maker").mkdir()
    (current / "open_maker/back.py").touch()
    first = everything(person.folder)
    (current / "start").write_text('#!/bin/sh\n[ "$1" = --check-back ] && exit 3\n')
    assert person.types("back").returncode != 0
    assert person.uses == "0.2.0" and not (person.folder / "passed-over").exists()
    assert (person.folder / "previous/VERSION").read_text() == "0.1.0"
    assert (person.folder / "on-trial").read_bytes() == first["on-trial"]
    (current / "start").write_text('#!/bin/sh\n[ "$1" = --check-back ]\n')
    assert person.types("back").returncode == 0
    assert person.uses == "0.1.0"


def test_back_checks_all_roots_and_old_locks_without_writing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker import back
    from open_maker.designs import Designs

    settings, root = tmp_path / "settings", tmp_path / "designs"
    monkeypatch.setattr(back, "usual", lambda: root)
    back.check(settings)
    store = Designs(root, b"key")
    design = store.new("Tray")
    back.check(settings)
    file = design.folder / "design.json"
    file.write_text(json.dumps({**json.loads(file.read_bytes()), "locked": ["width"]}))
    old = everything(root)
    with pytest.raises(SystemExit, match="cannot safely edit"):
        back.check(settings)
    assert everything(root) == old
    mark = store.mark()
    pref = settings / "settings.json"
    pref.write_text(json.dumps({"folders": [{"folder": str(root), "id": "second", "mark": mark}]}))
    monkeypatch.setattr(back, "usual", lambda: tmp_path / "empty")
    with pytest.raises(SystemExit, match="cannot safely edit"):
        back.check(settings)
    root.rename(tmp_path / "elsewhere")
    with pytest.raises(SystemExit, match="Reconnect"):
        back.check(settings)
    pref.write_text("{")
    with pytest.raises(SystemExit, match="settings"):
        back.check(settings)
    assert pref.read_text() == "{"


def test_close_the_app_before_going_back(tmp_path: Path) -> None:
    from open_maker import back
    from open_maker.folder import LOCK
    from open_maker.system import lock

    with (tmp_path / LOCK).open("ab") as running:
        assert lock(running.fileno(), alone=False)
        with pytest.raises(SystemExit, match="Close Open Maker"):
            back.check(tmp_path)


def test_old_installer_leaves_a_guarded_command_after_upgrade(ours: Ours, person: Person, monkeypatch: pytest.MonkeyPatch) -> None:
    person.installs(ours.release("0.1.0"))
    next_one = ours.release("0.2.0")
    person.installs(next_one, "--quiet")
    launcher = person.folder / "open-maker"
    expected = launcher.read_bytes()
    previous = person.folder / "previous/install.sh"
    # The previous installer wrote its own command when it fetched the new app.
    previous.write_bytes(previous.read_bytes().replace(b"--check-back", b"--earlier"))
    old = expected.replace(b"--check-back", b"--earlier")
    launcher.write_bytes(old)
    updates = looks(person, next_one, monkeypatch)[0]
    updates.tidy()
    assert launcher.read_bytes() == expected and os.access(launcher, os.X_OK)
    launcher.write_bytes(old + b"# custom\n")
    updates.tidy()
    assert launcher.read_bytes() == old + b"# custom\n"


def test_back_also_checks_recoverable_designs_and_the_folder_mark(tmp_path: Path) -> None:
    from open_maker import back
    from open_maker.designs import Designs

    folder = tmp_path / "library"
    store = Designs(folder, b"key")
    design = store.new("Locked")
    settings = Settings(tmp_path / "settings")
    settings.set(designs={"folder": str(folder), "mark": "a different drive"})
    with pytest.raises(SystemExit, match="Reconnect"):
        back.check(settings.folder)
    settings.set(designs={"folder": str(folder), "mark": store.mark()})
    back.check(settings.folder)
    design.locked = ("width",)
    store.rename(design, "Pinned")
    store.delete(design)
    before = everything(folder)
    with pytest.raises(SystemExit, match="cannot safely edit"):
        back.check(settings.folder)
    assert everything(folder) == before
