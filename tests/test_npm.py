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
import tempfile
import time
from pathlib import Path

import pytest
import release
import to_npm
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


# How it gets to npm: by itself with every release, out of what we signed


class Npm:
    """Our releases on GitHub, and what npm has already."""

    def __init__(self, ours: Ours, folder: Path) -> None:
        self.ours, self.releases, self.registry = ours, folder / "releases", folder / "registry.json"
        self.releases.mkdir(parents=True)
        shutil.copytree(PACKAGE, ours.code / "npm")
        self.has("0.1.5")

    def has(self, *versions: str) -> None:
        self.registry.write_text(json.dumps({"versions": {version: {} for version in versions}, "dist-tags": {"latest": versions[-1]}}))

    def publishes(self, version: str, tag: str = "", says: str = "", key: Path | None = None) -> Path:
        about = self.ours.code / "npm" / "package.json"
        about.write_text(re.sub(r'"version": "[^"]*"', f'"version": "{says or version}"', about.read_text(encoding="utf-8")), encoding="utf-8")
        return self.ours.release(version, "New", key=key).rename(self.releases / (tag or f"v{version}"))

    def gets(self, tag: str, into: Path) -> dict[str, bytes]:
        kind, letters, _ = self.ours.key.with_name("key.pub").read_text().split()
        to_npm.main(tag, into, self.releases.as_uri(), self.registry.as_uri(), f"open-maker {kind} {letters}")
        return {path.name: path.read_bytes() for path in into.iterdir()}


@pytest.fixture
def on_npm(ours: Ours, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Npm:
    monkeypatch.setattr(to_npm, "PAUSES", ())
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "said"))
    return Npm(ours, tmp_path / "github")


@not_on_windows
def test_npm_gets_the_files_that_we_signed(on_npm: Npm, tmp_path: Path) -> None:
    on_npm.publishes("0.1.7")
    got = on_npm.gets("v0.1.7", tmp_path / "package")
    assert (tmp_path / "said").read_text() == "new=yes\n"
    assert got == {path.name: path.read_bytes() for path in (on_npm.ours.code / "npm").iterdir()} and json.loads(got["package.json"])["version"] == "0.1.7"
    assert (tmp_path / "package" / "open-maker.js").stat().st_mode & 0o111


@not_on_windows
def test_nothing_happens_when_npm_has_that_number(on_npm: Npm, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    on_npm.publishes("0.1.7")
    on_npm.has("0.1.5", "0.1.7", "0.1.8")
    on_npm.gets("v0.1.7", tmp_path / "package")
    assert (tmp_path / "said").read_text() == "new=no\n" and "has 0.1.7 already" in capsys.readouterr().out


@not_on_windows
def test_nothing_goes_to_npm_that_we_did_not_sign(on_npm: Npm, tmp_path: Path) -> None:
    def stops(tag: str, why: str) -> None:
        with pytest.raises(SystemExit, match=why):
            on_npm.gets(tag, tmp_path / "package")
        assert not (tmp_path / "package").exists() and not (tmp_path / "said").exists()

    on_npm.publishes("0.1.7", key=Ours(tmp_path / "others").key)
    stops("v0.1.7", "not signed by us")
    with (on_npm.publishes("0.1.8") / "latest").open("a") as file:
        file.write("what more\n")
    stops("v0.1.8", "not signed by us")
    with (on_npm.publishes("0.1.9") / "open-maker-0.1.9.tar.gz").open("ab") as file:
        file.write(b"more")
    stops("v0.1.9", "not the one that we signed")
    on_npm.publishes("0.1.6", tag="v0.2.0")  # an older one of ours, under a new tag
    stops("v0.2.0", "another version than 0.2.0")
    on_npm.publishes("0.2.1", says="0.2.2")
    stops("v0.2.1", "says that it is open-maker 0.2.2")
    (on_npm.ours.code / "npm" / "more.js").touch()
    on_npm.publishes("0.2.3")
    stops("v0.2.3", "holds LICENSE, README.md, more.js")
    stops("v0.2.4", "could not be fetched")
    for tag in ("0.1.7", "npm-0.1.7", "v0.1.7-rc.1", "v0.1", "v0.1.07", "v0.1.7\n", "../v0.1.7", ""):
        stops(tag, "looks like v0.1.7")


@not_on_windows
def test_npm_never_goes_back(on_npm: Npm, tmp_path: Path) -> None:
    on_npm.publishes("0.1.7")
    on_npm.has("0.1.5", "0.1.10")
    with pytest.raises(SystemExit, match="0.1.7 is older"):
        on_npm.gets("v0.1.7", tmp_path / "package")


def test_only_a_release_puts_something_on_npm() -> None:
    hands = (ROOT / ".github" / "workflows" / "npm.yml").read_text(encoding="utf-8")
    code = "\n".join(line.split(" #")[0].rstrip() for line in hands.splitlines() if not line.startswith("#"))
    assert "\non:\n  release:\n    types: [published]\n\npermissions:\n  contents: read\n" in code  # nothing else starts it
    job = code.split("\njobs:\n")[1]
    assert re.findall(r"^ {0,3}\S.*", job, re.MULTILINE) == ["  publish:"]  # and there is no second one, which could go without what follows
    assert "    environment: npm\n    permissions:\n      contents: read\n      id-token: write\n    steps:\n" in job and "!github.event.release.prerelease" in job
    assert "secrets." not in code and "TOKEN" not in code
    *_, looks, publishes = job.split("\n      - ")
    assert "id: signed" in looks and looks.endswith('run: python3 tools/to_npm.py "$TAG" package')
    says = ["if: steps.signed.outputs.new == 'yes'", "working-directory: package", "run: npm publish --tag latest --ignore-scripts"]  # npm had 1.0.1 before, and would make nothing lower the newest by itself
    assert [line.strip() for line in publishes.splitlines()[1:]] == says
    assert f"https://github.com/{release.REPO}/releases/download" == to_npm.RELEASES and to_npm.our_key() == SIGNER


GITHUB = """
import json, os, sys
from pathlib import Path
words, kept = sys.argv[2:], Path(os.environ["KEPT"])
what = next(word for word in words if word.startswith("repos/") or word == "user").removeprefix("repos/afterlight-engineering/open-maker/")
if "--method" in words:
    (kept / what.replace("/", " ")).write_text(json.dumps([words[words.index("--method") + 1], json.load(sys.stdin)]))
elif what == "user":
    print("we")
elif what == "releases":
    print("v0.1.5\\nv0.1.6")
elif what == "git/matching-refs/tags/v":
    print(os.environ["TAGS"])
elif "deployment-branch-policies" in what and (kept / what.replace("/", " ")).exists():
    print("tag v*")
"""


@not_on_windows
def test_only_an_owner_makes_the_tags_that_npm_takes_something_from(tmp_path: Path) -> None:
    (tmp_path / "bin").mkdir()
    a_program(tmp_path / "bin" / "gh", GITHUB)

    def sets(*words: str, tags: str = "v0.1.5\nv0.1.6") -> tuple[int, str, dict[str, list[object]]]:
        kept = Path(tempfile.mkdtemp(dir=tmp_path))
        around = {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "KEPT": str(kept), "TAGS": tags}
        done = subprocess.run(["/bin/sh", str(ROOT / "tools" / "protect-releases.sh"), *words], env=around, capture_output=True, text=True, timeout=60, check=False)
        return done.returncode, done.stdout + done.stderr, {file.name: json.loads(file.read_text()) for file in kept.iterdir()}

    code, says, sent = sets()
    assert code == 0 and "Set." in says, says
    way, rule = sent.pop("rulesets")
    assert way == "POST" and isinstance(rule, dict) and (rule["target"], rule["enforcement"]) == ("tag", "active")
    assert rule["conditions"] == {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}} and [one["type"] for one in rule["rules"]] == ["creation", "update", "deletion"]
    assert rule["bypass_actors"] == [{"actor_type": "RepositoryRole", "actor_id": 5, "bypass_mode": "always"}]  # 5 is an owner. 2 and 4 are those who may write
    assert sent == {
        "environments npm": ["PUT", {"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}],
        "environments npm deployment-branch-policies": ["POST", {"name": "v*", "type": "tag"}],
    }
    code, says, _ = sets(tags="v0.1.5\nv0.1.6\nv9.9.9")  # put there before the rule was
    assert code == 1 and "the tag v9.9.9 has no release by we" in says and "Set." not in says
    code, says, sent = sets("--dry-run")
    assert code == 0 and "Nothing was sent." in says and not sent
