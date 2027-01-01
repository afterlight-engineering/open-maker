"""The installers that GitHub tested itself, and the approval before anything is signed. Disposable files and keys only, and nothing is published."""

from __future__ import annotations

import contextlib
import hashlib
import subprocess
import sys
import tarfile
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from tools import release

MAC_OR_LINUX = pytest.mark.skipif(sys.platform == "win32", reason="Releases are made on a Mac")


@pytest.mark.parametrize("which", [release.LINUX, release.WINDOWS])
def test_ci_takes_only_the_file_that_was_installed_there(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str) -> None:
    name = release.BY_GITHUB[which][0]
    job = {"name": f"Installer for {name.title()} / made and tried", "conclusion": "skipped"}
    run = {"head_sha": "abc", "head_repository": {"full_name": release.REPO}, "path": ".github/workflows/ci.yml", "event": "pull_request", "conclusion": "success"}
    answers = {"actions/runs/7": run, "git/commits/abc": {"tree": {"sha": "same"}}, "actions/runs/7/jobs?per_page=100": {"jobs": [job]}}
    monkeypatch.setattr(release, "ask_github", answers.__getitem__)
    monkeypatch.setattr(release, "run", lambda *args, **kw: "same")
    monkeypatch.setattr(release, "show", lambda *args: None)
    app = tmp_path / name / release.CALLED[which].format("0.3.3")
    app.parent.mkdir()
    app.write_bytes(b"tested")
    noted = app.parent / "tested.sha256"

    def take() -> Path:
        return release.made_by_github("7", "ci", "0.3.3", tmp_path, tmp_path, which)

    with pytest.raises(SystemExit, match="did not pass"):
        take()
    job["conclusion"] = "success"
    with pytest.raises(SystemExit, match="no checksum"):
        take()
    noted.write_text(hashlib.sha256(b"tested").hexdigest().upper() + "\r\n")  # as PowerShell writes it
    assert take() == app
    app.write_bytes(b"changed")
    with pytest.raises(SystemExit, match="not the file"):
        take()


def test_both_workflows_note_the_checksum_before_anything_tries_the_file() -> None:
    linux, windows = ((release.ROOT / ".github" / "workflows" / f"{name}-installer.yml").read_text(encoding="utf-8") for name in ("linux", "windows"))
    assert -1 < linux.index("> tried.sha256") < linux.index("docker run") < linux.index("apt-get install -y -qq xvfb") < linux.index("sha256sum --check tried.sha256") < linux.index("> out/tested.sha256")
    assert -1 < windows.index("Set-Content tried.sha256") < windows.index("Start-Process $file") < windows.index("-ne (Get-Content tried.sha256)") < windows.index("out\\tested.sha256")


@pytest.mark.parametrize("which", [release.LINUX, release.WINDOWS])
def test_the_installers_may_stay_at_github_and_only_their_checksums_come(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str) -> None:
    name, digest = release.BY_GITHUB[which][0], hashlib.sha256(b"tested").hexdigest()
    job = {"name": f"Installer for {name.title()} / made and tried", "conclusion": "success"}
    run = {"head_sha": "abc", "head_repository": {"full_name": release.REPO}, "path": ".github/workflows/ci.yml", "event": "pull_request", "conclusion": "success"}
    monkeypatch.setattr(release, "ask_github", {"actions/runs/7": run, "git/commits/abc": {"tree": {"sha": "same"}}, "actions/runs/7/jobs?per_page=100": {"jobs": [job]}}.__getitem__)
    monkeypatch.setattr(release, "run", lambda *args, **kw: "same")
    fetched: list[str] = []
    monkeypatch.setattr(release, "show", lambda *args: fetched.append(args[args.index("--name") + 1]))
    beside = tmp_path / name
    beside.mkdir()

    def take(tried: str = "ci") -> Path:
        return release.made_by_github("7", tried, "0.3.3", tmp_path, tmp_path, which, leave=True)

    for wrong in (None, "", "no checksum"):
        if wrong is not None:
            (beside / "tested.sha256").write_text(wrong)
        with pytest.raises(SystemExit, match="no checksum"):
            take()
    (beside / "tested.sha256").write_text(digest.upper() + "\r\n")
    app = take()
    assert not app.exists() and release.checksum_of(app) == digest and take(digest) == app and set(fetched) == {f"{name}-checksum"}
    with pytest.raises(SystemExit, match="not the file that somebody tried"):
        take("a" * 64)
    app.write_bytes(b"something else")  # it has no business there, so it has to be the right one
    with pytest.raises(SystemExit, match="not the file that somebody tried"):
        take()


def test_the_list_names_them_all_the_same(tmp_path: Path) -> None:
    (tmp_path / "open-maker-0.3.3.tar.gz").write_bytes(b"archive")
    (tmp_path / "z-mac").write_bytes(b"app")
    elsewhere = {"m-windows": "a" * 64}
    release.sign_list("0.3.3", [], None, tmp_path, time.gmtime(), approved=elsewhere, elsewhere=elsewhere)
    named = [line.split()[1:] for line in (tmp_path / "latest").read_text().splitlines() if line.startswith("file ")]
    assert named == [["a" * 64, "m-windows"], [release.checksum(tmp_path / "open-maker-0.3.3.tar.gz"), "open-maker-0.3.3.tar.gz"], [release.checksum(tmp_path / "z-mac"), "z-mac"]]


def test_by_hand_they_always_come_along(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["release.py", "99.0.0", "--what", "New", "--run", "7", "--tried", "ci", "--tried-linux", "ci", "--leave-installers"])
    with pytest.raises(SystemExit, match="goes with --approval-helper"):
        release.main()


def test_github_puts_only_tested_files_into_a_draft() -> None:
    flows = release.ROOT / ".github" / "workflows"
    text = (flows / "installers.yml").read_text(encoding="utf-8")
    assert "\nrun-name: Installers of ${{ inputs.run }} into ${{ inputs.tag }} #" in text  # Atrium's release tool looks for it
    assert "github.ref == 'refs/heads/main'" in text and "secrets." not in text and "\npermissions: {}\n" in text
    assert -1 < text.index("isDraft") < text.index("pull_request success") < text.index("gh run download") < text.index("sha256sum --check --strict") < text.index("gh release upload")
    for name in ("windows", "linux"):
        makes = (flows / f"{name}-installer.yml").read_text(encoding="utf-8")
        beside = makes[makes.index(f"name: {name}-checksum") :]
        assert all(f"out/{one}\n" in beside for one in ("tested.sha256", "latest", "*.tar.gz")) and "out/Open" not in beside


@MAC_OR_LINUX
def test_nothing_is_signed_without_an_approval(tmp_path: Path) -> None:
    key = tmp_path / "sign"
    subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-f", str(key), "-N", "test"], check=True)
    helper = tmp_path / "helper"
    helper.write_text("#!/bin/sh\necho test\n")
    helper.chmod(0o700)
    with pytest.raises(SystemExit, match="No approval"), release.unlocked(key, helper, "0.3.3"):
        pytest.fail("It had the passphrase and no approval")
    helper.write_text("#!/bin/sh\nexit 1\n")
    with pytest.raises(SystemExit, match="stayed locked"), release.unlocked(key, helper, "0.3.3"):
        pytest.fail("Somebody said no")
    helper.write_text('#!/bin/sh\n[ "$OM_BUILD" = "0.3.3" ] || exit 1\ntouch "$OM_APPROVED"\necho test\n')
    with release.unlocked(key, helper, "0.3.3") as opened:
        assert "OM_APPROVED" not in opened
        assert Path(opened["SSH_AUTH_SOCK"]).exists()
    assert not Path(opened["SSH_AUTH_SOCK"]).exists()


class Folder:
    """A folder that a release is made in. Somebody may change it while the approval or the app for the Mac takes its time."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.git("init", "-q")
        for name in ("code.py", release.NUMBER, "desktop/package.json", "desktop/release.sh"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text('{"window": 1, "version": "0.3.3"}' if str(name).endswith(".json") else '__version__ = "0.3.3"')
        (root / "install.sh").write_text("signed_by=''")
        self.git("add", ".")
        self.git("commit", "-qm", "approved")
        self.git("tag", "v0.3.2")
        self.commit = self.git("rev-parse", "HEAD")

    def git(self, *words: str) -> str:
        return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *words], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def changes(self, how: str) -> None:
        if how:
            (self.root / ("new.py" if how == "a new file" else "code.py")).write_text("nobody has approved this")
        if how == "another commit":
            self.git("commit", "-qam", how)


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Folder:
    (tmp_path / "code").mkdir()
    made = Folder(tmp_path / "code")
    monkeypatch.setattr(release, "ROOT", made.root)
    monkeypatch.setattr(release, "run", lambda *command, folder=made.root: subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout.strip())
    return made


CHANGES = pytest.mark.parametrize("meanwhile", ["", "another commit", "an edited file", "a new file"])


@CHANGES
def test_what_changes_during_the_approval_is_not_signed(folder: Folder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, meanwhile: str) -> None:
    signed: list[str] = []
    app = tmp_path / "tested"
    app.write_bytes(b"tested")

    @contextlib.contextmanager
    def unlocked(_key: Path, _helper: Path, build: str) -> Iterator[dict[str, str]]:
        assert build.split()[:3] == ["0.3.3", folder.commit, "7"]
        folder.changes(meanwhile)
        yield {}

    for name, instead in {"unlocked": unlocked, "made_by_github": lambda *_, **__: app, "of_the_same_code": lambda *_: time.gmtime(0), "make": lambda *given: signed.append(given[-1])}.items():
        monkeypatch.setattr(release, name, instead)
    for name in ("window_has_its_number", "notes", "fits", "checked", "what_is_left_to_test"):
        monkeypatch.setattr(release, name, lambda *_: "")
    monkeypatch.setattr(sys, "argv", ["release.py", "0.3.3", "--what", "New", "--run", "7", "--tried", "ci", "--tried-linux", "ci", "--approval-helper", "ask"])
    if meanwhile:
        with pytest.raises(SystemExit, match="isn't what was approved"):
            release.main()
    else:
        release.main()
    assert signed == ([] if meanwhile else [folder.commit])


@CHANGES
def test_nor_what_changes_while_the_app_for_the_mac_is_made(folder: Folder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, meanwhile: str) -> None:
    did: list[str] = []
    monkeypatch.setattr(release, "set_number", lambda *_: None)
    monkeypatch.setattr(release, "pack", lambda *given, **_: did.append(f"packed {given[-1]}"))
    monkeypatch.setattr(release, "show", lambda *command: folder.changes(meanwhile) if command[0] == "sh" else None)
    monkeypatch.setattr(release, "sign_list", lambda *_, **__: did.append("signed"))
    for name in ("under_one_name", "try_it", "notes"):
        monkeypatch.setattr(release, name, lambda *_: "")

    def make() -> None:
        release.make("0.3.3", ["New"], folder.root / "dist" / "0.3.3", False, "", tmp_path / "key", {}, time.gmtime(0), {}, {"app": "approved"}, folder.commit)

    if meanwhile:
        with pytest.raises(SystemExit, match="isn't what was approved"):
            make()
    else:
        make()
    assert did == [f"packed {folder.commit}", *([] if meanwhile else ["signed"])]


@MAC_OR_LINUX
def test_the_code_that_is_packed_is_of_the_commit_that_was_approved(folder: Folder, tmp_path: Path) -> None:
    folder.changes("another commit")
    out = tmp_path / "out"
    release.pack(folder.root, "0.3.3", [], None, out, time.gmtime(0), commit=folder.commit)
    with tarfile.open(out / "open-maker-0.3.3.tar.gz") as archive:
        assert archive.pax_headers["comment"] == folder.commit
        assert b"nobody" not in archive.extractfile("open-maker-0.3.3/code.py").read()  # type: ignore[union-attr]


def test_our_own_libraries_for_the_mac_are_signed_as_the_app_is(folder: Folder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Apple looks into the archive that the app brings along. It refused 0.3.3 because of these two."""

    (folder.root / "tools").mkdir(exist_ok=True)
    (folder.root / "tools" / "build_rays.py").touch()
    asked: list[tuple[str, ...]] = []

    def show(*command: str, folder: Path = release.ROOT) -> None:
        if command[0] == "uv":
            for target in ("aarch64-macos", "x86_64-macos", "x86_64-linux", "x86_64-windows-gnu"):
                (Path(command[-1]) / f"trace-{target}.so").write_bytes(b"made")
            return
        asked.append(command)
        for path in command[command.index("--sign") + 2 :]:
            Path(path).write_bytes(b"made and signed")

    monkeypatch.setattr(release, "show", show)

    def packed(sign_as: str) -> dict[str, bytes]:
        release.pack(folder.root, "0.3.3", [], None, tmp_path / "out", time.gmtime(0), sign_as=sign_as)
        with tarfile.open(tmp_path / "out" / "open-maker-0.3.3.tar.gz") as archive:
            return {Path(one.name).name: archive.extractfile(one).read() for one in archive if "/parts/trace-" in one.name}  # type: ignore[union-attr]

    assert set(packed("").values()) == {b"made"} and not asked  # at GitHub, and for the comparison with what GitHub has made
    signed = packed("Somebody (ABC)")
    assert {name for name, holds in signed.items() if holds == b"made and signed"} == {"trace-aarch64-macos.so", "trace-x86_64-macos.so"} and len(signed) == 4
    (command,) = asked
    assert command[:7] == ("/usr/bin/codesign", "--force", "--timestamp", "--options", "runtime", "--sign", "Somebody (ABC)")


def test_they_are_signed_by_the_one_who_signs_the_app(tmp_path: Path) -> None:
    says = (release.ROOT / "desktop" / "signed.yml").read_text(encoding="utf-8")
    assert f"\n  identity: {release.developer_id(release.ROOT)}\n" in says
    assert not release.developer_id(tmp_path)  # there is no app to make
    (tmp_path / "desktop").mkdir()
    (tmp_path / "desktop" / "signed.yml").write_text("mac:\n")
    with pytest.raises(SystemExit, match="names no identity"):
        release.developer_id(tmp_path)


def test_only_the_approved_installers_are_signed(tmp_path: Path) -> None:
    (tmp_path / "open-maker-0.3.3.tar.gz").write_bytes(b"archive")
    installer = tmp_path / "tested.exe"
    installer.write_bytes(b"the file that was approved")
    approved = {installer.name: release.checksum(installer)}
    installer.write_bytes(b"a different file")
    with pytest.raises(SystemExit, match="changed after approval"):
        release.sign_list("0.3.3", [], None, tmp_path, time.gmtime(), approved=approved)
    assert not (tmp_path / "latest").exists()


@MAC_OR_LINUX
@pytest.mark.parametrize(("error", "again"), [("The request timed out", 1), ("Rejected", 0), ("Invalid. The request timed out", 0)])
def test_apple_is_asked_once_more_only_when_the_connection_was_lost(tmp_path: Path, error: str, again: int) -> None:
    programs = {
        "node": "exit 0",
        "sleep": "exit 0",
        "xcrun": "exit 0",
        "spctl": "echo 'source=Notarized Developer ID'",
        "npm": """if [ "$1" = run ]; then
  echo run >> "$BIN/calls"
  if [ "$(wc -l < "$BIN/calls")" -eq 1 ]; then
    echo "Failed to notarize via notarytool. $ERROR" >&2
    exit 1
  fi
fi""",
    }
    for name, does in programs.items():
        program = tmp_path / name
        program.write_text(f"#!/bin/sh\n{does}\n")
        program.chmod(0o700)
    done = subprocess.run(["/bin/sh", str(release.ROOT / "desktop" / "release.sh"), str(tmp_path)], env={"BIN": str(tmp_path), "PATH": f"{tmp_path}:/usr/bin:/bin", "ERROR": error}, check=False)
    assert (done.returncode == 0) == bool(again)
    assert len((tmp_path / "calls").read_text().splitlines()) == 1 + again
