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
from test_updates import Ours, Person

from open_maker.ours import SIGNER

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "npm"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not on this computer")
on_a_mac = pytest.mark.skipif(sys.platform != "darwin", reason="Open Maker is only installed on a Mac")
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
def test_elsewhere_it_says_what_comes(ours: Ours, person: Person) -> None:
    for platform in ("win32", "linux"):
        done = npx(ours, person, ours.release("0.1.0"), platform=platform)
        assert done.returncode == 1 and done.stderr.startswith("Open Maker works on Macs today. Windows is next.\n")
    done = npx(ours, person, ours.release("0.1.0"), platform="darwin", user=0)
    assert done.returncode == 1 and "without sudo" in done.stderr
    assert not person.folder.exists()


@not_on_windows
def test_who_does_not_have_it_gets_nothing_that_was_not_asked_for(ours: Ours, person: Person) -> None:
    out = ours.release("0.1.0")
    for words in ("remove", "back", "update", "--version"):
        done = npx(ours, person, out, words, platform="darwin", user=501)
        assert done.returncode == 1 and "isn't on this Mac yet" in done.stderr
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


# The package


def test_the_package_brings_no_code_of_others_and_nothing_that_runs_by_itself() -> None:
    about = json.loads((PACKAGE / "package.json").read_text(encoding="utf-8"))
    assert not {"scripts", "dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "devDependencies"} & set(about)
    assert about["license"] == "SEE LICENSE IN LICENSE.md" and (PACKAGE / "LICENSE.md").read_bytes() == (ROOT / "LICENSE.md").read_bytes()
    code = (PACKAGE / "open-maker.js").read_text(encoding="utf-8")
    assert code.startswith("#!/usr/bin/env node\n") and (sys.platform == "win32" or (PACKAGE / "open-maker.js").stat().st_mode & 0o111)  # Windows has no such mark
    assert all(name.startswith("node:") for name in re.findall(r'^import .* from "([^"]+)";$', code, re.MULTILINE))
    assert {path.name for path in PACKAGE.iterdir()} == {"package.json", "open-maker.js", "README.md", "LICENSE.md"}


def test_the_licence_is_polyforms_word_for_word_and_ours_stands_below_it() -> None:
    """Whoever changes their text may no longer call it PolyForm. So what we allow on top has a heading of its own."""

    notice, _, rest = (ROOT / "LICENSE.md").read_text(encoding="utf-8").partition("\n\n")
    theirs, _, ours = rest.partition("\n---\n")
    assert notice.startswith("Required Notice: Copyright 2026 Opus Aether Private Limited")
    assert hashlib.sha256(" ".join(theirs.split()).encode()).hexdigest() == "835062c80137d188b19846ff67b08f697fdfa040e83bbc27220aa5bdc8482567"  # PolyForm Shield 1.0.0, without its line breaks
    assert ours.startswith("\n# Additional permission from the licensor\n") and "not from the PolyForm Project" in ours


def test_everybody_knows_the_same_key() -> None:
    known = re.search(r'SIGNED_BY = "([^"]+)"', (PACKAGE / "open-maker.js").read_text(encoding="utf-8"))
    installer = re.search(r"^  signed_by='([^']*)'$", (ROOT / "install.sh").read_text(encoding="utf-8"), re.MULTILINE)
    assert known and installer and known[1] == SIGNER and installer[1] in ("", SIGNER)  # empty before the first release
