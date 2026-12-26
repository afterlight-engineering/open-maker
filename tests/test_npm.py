"""`npx open-maker`, with the real installer and small stand-ins for the versions. Nothing here asks npm or GitHub."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import a_program
from test_updates import Ours, Person

from open_maker import __version__
from open_maker.ours import SIGNER
from open_maker.system import ssh_keygen

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "npm"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not on this computer")
on_a_mac = pytest.mark.skipif(sys.platform == "win32", reason="on Windows Open Maker comes as an app")
not_on_windows = pytest.mark.skipif(sys.platform == "win32", reason="its releases are signed with programs of a Mac")


@pytest.fixture
def ours(tmp_path: Path) -> Ours:
    return Ours(tmp_path / "ours")


@pytest.fixture
def person(tmp_path: Path) -> Person:
    return Person(tmp_path / "person")


def command(ours: Ours, *words: str, **given: object) -> list[str]:
    kind, letters, _ = ours.key.with_name("key.pub").read_text().split()
    options = json.dumps({"signedBy": f"open-maker {kind} {letters}", **given})
    return [str(NODE), "--input-type=module", "-e", f'import {{ main }} from "{(PACKAGE / "open-maker.js").as_uri()}"; process.exitCode = await main({json.dumps(words)}, {options});']


def around(person: Person, out: Path) -> dict[str, str]:
    (person.home / "tmp").mkdir(exist_ok=True)
    return {"HOME": str(person.home), "TMPDIR": str(person.home / "tmp"), "PATH": "/x/node_modules/.bin:/usr/bin:/bin", "npm_config_registry": "https://example.com", "OPEN_MAKER_FROM": out.as_uri()}


def npx(ours: Ours, person: Person, out: Path, *words: str, **given: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command(ours, *words, **given), env=around(person, out), capture_output=True, text=True, timeout=60, check=False)


# What it does


@on_a_mac
def test_it_brings_open_maker_once_and_starts_it_from_then_on(ours: Ours, person: Person, tmp_path: Path) -> None:
    done = npx(ours, person, ours.release("0.1.0"), "--port", "9000")
    assert done.returncode == 0 and done.stdout == "0.1.0 started: --port 9000\n", done.stderr  # what the installer says stays out of there: an agent may read it
    assert "Version 0.1.0 is ready" in done.stderr and "Next time, start it the same way: npx open-maker" in done.stderr
    assert not list((person.home / "tmp").iterdir())
    again = npx(ours, person, tmp_path / "nowhere")
    assert (again.returncode, again.stdout, again.stderr) == (0, "0.1.0 started: \n", "")  # nobody is asked any more


@on_a_mac
def test_it_starts_what_an_update_has_brought_and_never_goes_back(ours: Ours, person: Person) -> None:
    first = ours.release("0.1.0")
    npx(ours, person, first)
    person.installs(ours.release("0.2.0"), "--quiet")  # Open Maker's own update
    assert npx(ours, person, first).stdout == "0.2.0 started: \n"
    npx(ours, person, first, "back")
    assert npx(ours, person, first).stdout == "0.1.0 started: \n"


@on_a_mac
def test_what_we_did_not_sign_is_not_run(ours: Ours, person: Person, tmp_path: Path) -> None:
    runs = tmp_path / "it ran"
    by_others = Ours(tmp_path / "others").release("0.1.0")
    changed = ours.release("0.1.0")
    for out, says in ((by_others, "not signed by us"), (changed, "not the one that we signed")):
        (out / "install.sh").write_text(f"#!/bin/sh\ntouch '{runs}'\n")
        done = npx(ours, person, out)
        assert done.returncode == 1 and says in done.stderr and done.stdout == ""
        assert not runs.exists() and not person.folder.exists() and not list((person.home / "tmp").iterdir())


@on_a_mac
def test_without_internet_or_a_release_it_says_so(ours: Ours, person: Person, tmp_path: Path) -> None:
    done = npx(ours, person, tmp_path / "nowhere")
    assert done.returncode == 1 and done.stderr.endswith("The list of versions could not be fetched. Are you online? Nothing was installed.\n")


@on_a_mac
def test_a_version_that_does_not_work_here_is_not_started(ours: Ours, person: Person) -> None:
    done = npx(ours, person, ours.release("0.1.0", broken=True))
    assert done.returncode == 1 and done.stdout == "" and done.stderr.endswith("Open Maker was not installed. What stands above says why.\n")


@on_a_mac
def test_who_stops_it_in_the_middle_can_begin_again(ours: Ours, person: Person) -> None:
    out = ours.release("0.1.0")
    start = ours.code / "start"
    usual = start.read_text()
    start.write_text(usual.replace("--prepare) ;;", "--prepare) sleep 20 ;;"))
    slow = ours.release("0.1.0")
    running = subprocess.Popen(command(ours), env=around(person, slow), stderr=subprocess.PIPE, text=True, start_new_session=True)
    assert running.stderr
    for line in running.stderr:
        if line.startswith("Preparing"):
            break
    time.sleep(0.2)
    os.killpg(running.pid, signal.SIGINT)  # as Ctrl+C does: to all of them
    assert running.stderr.read().endswith("Stopped. Start it again when you like: what was fetched already is kept.\n") and running.wait(10) == 1
    assert not (person.folder / ".installing").exists() and not list((person.home / "tmp").iterdir())
    assert npx(ours, person, out).stdout == "0.1.0 started: \n"


@not_on_windows
def test_elsewhere_it_says_what_there_is(ours: Ours, person: Person) -> None:
    done = npx(ours, person, ours.release("0.1.0"), platform="freebsd")
    assert done.returncode == 1 and done.stderr.endswith("For this system it has none yet.\n")
    done = npx(ours, person, ours.release("0.1.0"), platform="darwin", user=0)
    assert done.returncode == 1 and "without sudo" in done.stderr
    assert not person.folder.exists()


@not_on_windows
def test_who_does_not_have_it_gets_nothing_that_was_not_asked_for(ours: Ours, person: Person) -> None:
    out = ours.release("0.1.0")
    for words in ("remove", "back", "update", "--version"):
        done = npx(ours, person, out, words, platform="darwin", user=501)
        assert done.returncode == 1 and "isn't on this computer yet" in done.stderr
    assert npx(ours, person, out, "--help", platform="darwin", user=501).returncode == 0
    assert not person.folder.exists()


@on_a_mac
def test_it_ends_the_way_open_maker_ends(ours: Ours, person: Person) -> None:
    out = ours.release("0.1.0")
    npx(ours, person, out)
    start = person.folder / "current/start"
    start.write_text("#!/bin/sh\nexit 7\n")
    assert npx(ours, person, out).returncode == 7
    start.write_text("#!/bin/sh\necho \"$PATH ${npm_config_registry:-nothing of npm}\"\ntrap 'echo told; exit 0' TERM\nwhile :; do sleep 0.05; done\n")
    running = subprocess.Popen(command(ours), env=around(person, out), stdout=subprocess.PIPE, text=True)
    assert running.stdout and running.stdout.readline() == "/usr/bin:/bin nothing of npm\n"
    time.sleep(0.2)
    running.send_signal(signal.SIGTERM)
    assert running.stdout.read() == "told\n" and running.wait(10) == 0


# On Windows. A Mac plays it with the same programs under their names there, so that nobody has to wait for GitHub to hear of a mistake.


class Pc:
    """Somebody's computer with Windows, and our releases, which lie in a folder."""

    def __init__(self, folder: Path) -> None:
        self.out, self.key, self.local, self.temp = (folder / one for one in ("out", "key", "Local", "temp"))
        for one in (self.out, self.temp):
            one.mkdir()
        subprocess.run([ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(self.key)], check=True)
        self.app = self.local / "Programs" / "open-maker-app" / "Open Maker.exe"
        self.root = Path(os.environ.get("SYSTEMROOT", folder / "Windows"))
        if sys.platform != "win32":
            (self.root / "System32" / "OpenSSH").mkdir(parents=True)
            (self.root / "System32" / "OpenSSH" / "ssh-keygen.exe").symlink_to("/usr/bin/ssh-keygen")
            curl = self.root / "System32" / "curl.exe"
            curl.write_text(f"#!/bin/sh\n/usr/bin/curl \"$@\" && chmod +x '{self.temp}'/open-maker-*/*.exe 2>/dev/null || true\n")  # Windows asks no file whether it may run
            curl.chmod(0o755)

    def gives_out(self, installer: str = "hostname", key: Path | None = None) -> None:
        """A list with an installer. The stand-in is a program that ends well, or one that doesn't."""

        name = "Open-Maker-0.1.5-windows-x64.exe"
        if sys.platform == "win32":
            shutil.copy(self.root / "System32" / f"{installer}.exe", self.out / name)
        else:
            (self.out / name).write_text(f"#!/bin/sh\nexit {0 if installer == 'hostname' else 2}\n")
        listed = f"version 0.1.5\nfile {hashlib.sha256((self.out / name).read_bytes()).hexdigest()} {name}\n"
        (self.out / "latest").write_text(listed, encoding="utf-8", newline="\n")
        (self.out / "latest.sig").unlink(missing_ok=True)
        subprocess.run([ssh_keygen(), "-q", "-Y", "sign", "-f", str(key or self.key), "-n", "open-maker-release", str(self.out / "latest")], check=True, capture_output=True)

    def npx(self, *words: str, **given: object) -> subprocess.CompletedProcess[str]:
        kind, letters, *_ = self.key.with_name("key.pub").read_text().split()
        options = json.dumps({"signedBy": f"open-maker {kind} {letters}", "platform": "win32", "arch": "x64", **given})
        code = f'import {{ main }} from "{(PACKAGE / "open-maker.js").as_uri()}"; process.exitCode = await main({json.dumps(words)}, {options});'
        env = {**os.environ, "SystemRoot": str(self.root), "LOCALAPPDATA": str(self.local), "OPEN_MAKER_FROM": self.out.as_uri(), **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(self.temp))}
        return subprocess.run([str(NODE), "--input-type=module", "-e", code], env=env, capture_output=True, encoding="utf-8", timeout=60, check=False)


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def test_on_windows_it_fetches_our_installer_compares_it_and_starts_it(pc: Pc) -> None:
    pc.gives_out()
    done = pc.npx()
    assert done.returncode == 0 and "It is the one that we signed. Installing it." in done.stderr and "Open Maker is installed and opens now." in done.stderr, done.stderr
    assert done.stdout == "" and not list(pc.temp.glob("open-maker-*"))


def test_on_windows_nothing_runs_that_we_did_not_sign(pc: Pc, tmp_path: Path) -> None:
    pc.gives_out()
    with (pc.out / "Open-Maker-0.1.5-windows-x64.exe").open("ab") as file:
        file.write(b"\n#")
    changed = pc.npx()
    other = tmp_path / "other"
    subprocess.run([ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-f", str(other)], check=True)
    pc.gives_out(key=other)
    by_others = pc.npx()
    for done, says in ((changed, "not the one that we signed"), (by_others, "not signed by us")):
        assert done.returncode == 1 and says in done.stderr and "Installing it" not in done.stderr
        assert not list(pc.temp.glob("open-maker-*"))


def test_on_windows_it_says_so_when_the_installer_did_not_run_to_its_end(pc: Pc) -> None:
    pc.gives_out("where")
    done = pc.npx()
    assert done.returncode == 1 and "Open Maker was not installed." in done.stderr and "doesn't go around that" in done.stderr and "opens now" not in done.stderr


def test_on_windows_it_starts_what_is_there_and_asks_nobody(pc: Pc, tmp_path: Path) -> None:
    pc.app.parent.mkdir(parents=True)
    ran = tmp_path / "it ran"
    a_program(pc.app, f"open({str(ran)!r}, 'w').close()")
    done = pc.npx()
    assert done.returncode == 0 and done.stderr == "Open Maker is starting.\n"
    for _ in range(200):
        if ran.exists():
            break
        time.sleep(0.05)
    assert ran.exists()


def test_on_windows_it_says_what_it_can_not_do(pc: Pc) -> None:
    pc.gives_out()
    for words in ("remove", "back", "connect"):
        done = pc.npx(words)
        assert done.returncode == 1 and "Installed apps" in done.stderr
    assert pc.npx("--help").returncode == 0
    assert "ordinary (x64) processor" in pc.npx(arch="arm64").stderr
    if sys.platform != "win32":
        (pc.root / "System32" / "OpenSSH" / "ssh-keygen.exe").unlink()
        assert "needs it to check our signature" in pc.npx().stderr
    assert not pc.local.exists()


def test_it_looks_for_the_app_where_its_installer_puts_it() -> None:
    app = json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
    assert f'"Programs", "{app["name"]}", "{app["productName"]}.exe"' in (PACKAGE / "open-maker.js").read_text(encoding="utf-8")


# The package


def test_the_package_has_the_number_of_open_maker() -> None:
    assert json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))["version"] == __version__
    hands = (ROOT / ".github" / "workflows" / "npm.yml").read_text(encoding="utf-8")
    assert "stage publish --tag latest" in hands  # npm had 1.0.1 before, and would make nothing lower the newest by itself


def test_the_page_on_npm_says_what_windows_does_not_know() -> None:
    says = (PACKAGE / "README.md").read_text(encoding="utf-8")
    for word in ("connect", "update", "back", "remove"):
        assert f"| `npx open-maker {word}` | On a Mac or Linux: " in says  # on Windows each of them only tells how it goes there


def test_the_package_brings_no_code_of_others_and_nothing_that_runs_by_itself() -> None:
    about = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))
    assert not {"scripts", "dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "devDependencies"} & set(about)
    assert about["license"] == "AGPL-3.0-only" and (PACKAGE / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    code = (PACKAGE / "open-maker.js").read_text(encoding="utf-8")
    assert code.startswith("#!/usr/bin/env node\n") and (sys.platform == "win32" or (PACKAGE / "open-maker.js").stat().st_mode & 0o111)  # Windows has no such mark
    assert all(name.startswith("node:") for name in re.findall(r'^import .* from "([^"]+)";$', code, re.MULTILINE))
    assert {path.name for path in PACKAGE.iterdir()} == {"package.json", "open-maker.js", "README.md", "LICENSE"}


def test_everybody_knows_the_same_key() -> None:
    known = re.search(r'SIGNED_BY = "([^"]+)"', (PACKAGE / "open-maker.js").read_text(encoding="utf-8"))
    installer = re.search(r"^  signed_by='([^']*)'$", (ROOT / "install.sh").read_text(encoding="utf-8"), re.MULTILINE)
    assert known and installer and known[1] == SIGNER and installer[1] in ("", SIGNER)  # empty before the first release
