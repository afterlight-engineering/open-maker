"""Small updates of the app for Windows, with a key made for the test and small stand-ins for the versions. Nothing here asks GitHub."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

if sys.platform != "win32":
    pytest.skip("on a Mac install.sh does this (test_updates.py)", allow_module_level=True)

from conftest import a_program

from open_maker import update_windows as module
from open_maker.settings import Settings
from open_maker.system import ssh_keygen
from open_maker.update_windows import Stopped, bring
from open_maker.updates import NOT_FETCHED, Updates

WHERE = Path(__file__).resolve().parents[1] / "desktop" / "windows" / "open_maker_where.py"
# What each version is here. A broken one doesn't draw, and one that "ends" draws and then doesn't start.
RUNS = """import json, os, sys
from open_maker import __version__
def main():
    if "--version" in sys.argv: print(__version__); return 0
    if "--try" in sys.argv: print("It works." if not BROKEN else "", flush=True); print("no box", file=sys.stderr); return int(BROKEN)
    if ENDS: return 3
    home = os.environ["OPEN_MAKER_HOME"]
    if os.path.exists(os.path.join(home, "on-trial")): open(os.path.join(home, "on-trial"), "w").close()
    print(json.dumps({"version": __version__, "runs": os.environ["OPEN_MAKER_RUNS"], "told": sys.argv[1:]}), flush=True)
    return 0
if __name__ == "__main__": raise SystemExit(main())
"""


class App:
    """The app as it is installed, and our releases, which lie in a folder instead of on GitHub."""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.out, self.key, self.number = folder / "out", folder / "key", 100
        self.home, self.inside = folder / "Größe" / "program", folder / "resources" / "open-maker" / "app"
        self.out.mkdir()
        subprocess.run([ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(self.key)], check=True)
        libraries = self.inside.parent / "python" / "Lib" / "site-packages"
        libraries.mkdir(parents=True)
        shutil.copy(WHERE, libraries)
        # Python as it lies in the app: it asks which Open Maker it is, and then runs what it is told.
        self.python = a_program(folder / "python", f"""import runpy, sys
sys.path[:] = [one for one in sys.path if not one.endswith("site-packages")] + [{str(libraries)!r}]
import open_maker_where
open_maker_where.choose()
told = sys.argv[1:]
at = told.index("-m")
sys.argv[:] = [told[at + 1], *told[at + 2:]]
runpy.run_module(told[at + 1], run_name="__main__", alter_sys=True)
""")
        monkeypatch.setattr(sys, "executable", str(self.python))
        monkeypatch.setenv("OPEN_MAKER_FROM", self.out.as_uri())
        for name in ("OPEN_MAKER_HOME", "OPEN_MAKER_RUNS"):
            monkeypatch.delenv(name, raising=False)
        self.release("0.1.0")
        module.unpack((self.out / "open-maker-0.1.0.tar.gz").read_bytes(), self.inside)
        shutil.copy(self.out / "latest", self.inside / ".release")

    def release(self, version: str, *what: str, broken: bool = False, ends: bool = False, libraries: str = "the same", says: str = "", more: dict[str, bytes] | None = None) -> None:
        self.number += 1
        signer = self.key.with_suffix(".pub").read_text().rsplit(" ", 1)[0]
        files = {
            "open_maker/__init__.py": f"__version__ = {says or version!r}\n", "open_maker/__main__.py": RUNS.replace("BROKEN", str(broken)).replace("ENDS", str(ends)),
            "install.sh": f"  from=\"${{OPEN_MAKER_FROM:-https://example.com}}\"\n  signed_by='open-maker {signer}'\n", "uv.lock": libraries, ".python-version": "3.14",
        }  # fmt: skip
        packed = io.BytesIO()
        with tarfile.open(fileobj=packed, mode="w:gz") as made:
            for name, content in {**{one: text.encode() for one, text in files.items()}, **(more or {})}.items():
                about = tarfile.TarInfo(f"open-maker-{version}/{name}")
                about.size = len(content)
                made.addfile(about, io.BytesIO(content))
        (self.out / f"open-maker-{version}.tar.gz").write_bytes(packed.getvalue())
        self.sign(f"version {version}\nnumber {self.number}\nsha256 {hashlib.sha256(packed.getvalue()).hexdigest()}\n" + "".join(f"what {one}\n" for one in what))

    def sign(self, text: str, key: Path | None = None) -> None:
        (self.out / "latest").write_text(text, encoding="utf-8", newline="\n")
        (self.out / "latest.sig").unlink(missing_ok=True)
        subprocess.run([ssh_keygen(), "-q", "-Y", "sign", "-f", str(key or self.key), "-n", "open-maker-release", str(self.out / "latest")], check=True, capture_output=True)

    def update(self) -> str:
        return bring(self.home, self.inside)

    def start(self, *told: str) -> tuple[list[str], str]:
        """As the app starts it: what it says before, and which version runs."""

        done = subprocess.run([str(self.python), "-I", "-m", "open_maker_where", *told], env={**os.environ, "OPEN_MAKER_HOME": str(self.home)}, capture_output=True, encoding="utf-8", timeout=30, check=False)
        assert "Traceback" not in done.stderr, done.stderr
        *before, last = done.stdout.splitlines() or [""]
        return ([*before], json.loads(last)["version"]) if last.startswith("{") else ([*before, last], "")

    def there(self) -> list[str]:
        return sorted(one.name for one in (self.home / "versions").iterdir())


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> App:
    return App(tmp_path, monkeypatch)


def test_a_new_version_is_put_beside_the_old_one_and_the_next_start_takes_it(app: App) -> None:
    assert app.start("--port", "0") == ([], "0.1.0")
    app.release("0.1.1")
    before = {path: path.read_bytes() for path in app.inside.rglob("*") if path.is_file()}
    assert app.update() == "Version 0.1.1 is ready" and app.there() == ["0.1.1-102"]
    assert app.start() == ([], "0.1.1") == app.start()
    assert {path: path.read_bytes() for path in app.inside.rglob("*") if path.is_file()} == before
    assert app.update() == "You have the newest version."
    app.release("0.1.2")
    app.update()
    assert app.start() == ([], "0.1.2") and (app.home / "previous").resolve().name == "0.1.1-102" and not (app.home / ".installing").exists()


def test_what_it_starts_is_of_the_same_version_also_after_the_next_update(app: App) -> None:
    app.release("0.1.1")
    app.update()
    runs = str((app.home / "versions" / "0.1.1-102").resolve())
    app.release("0.1.2")
    app.update()
    for env, version in (({"OPEN_MAKER_RUNS": runs}, "0.1.1"), ({}, "0.1.2"), ({"OPEN_MAKER_RUNS": str(app.home / "nowhere")}, "0.1.2")):
        said = subprocess.run([str(app.python), "-I", "-m", "open_maker", "--version"], env={**os.environ, "OPEN_MAKER_HOME": str(app.home), **env}, capture_output=True, text=True, check=True).stdout
        assert said.strip() == version


def test_only_what_we_signed_is_taken(app: App, tmp_path: Path) -> None:
    app.release("0.1.1")
    other = tmp_path / "other"
    subprocess.run([ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-f", str(other)], check=True)
    good = (app.out / "latest").read_text()
    app.sign(good, other)
    with pytest.raises(Stopped, match="not signed by us") as stopped:
        app.update()
    assert stopped.value.code == 1
    app.sign(good)
    (app.out / "latest").write_text(good.replace("number 102", "number 999"), encoding="utf-8", newline="\n")
    with pytest.raises(Stopped, match="not signed by us"):
        app.update()
    app.sign(good)
    (app.out / "open-maker-0.1.1.tar.gz").write_bytes(b"something else")
    with pytest.raises(Stopped, match="is not version 0.1.1"):
        app.update()
    assert app.there() == [] and app.start() == ([], "0.1.0")


def test_one_that_does_not_work_here_is_not_used(app: App) -> None:
    app.release("0.1.1", broken=True)
    with pytest.raises(Stopped, match="did not work on this computer.*no box") as stopped:
        app.update()
    assert stopped.value.code == 1 and app.there() == [] and app.start() == ([], "0.1.0")
    app.release("0.1.2", says="0.0.9")
    with pytest.raises(Stopped, match="says that it is version 0.0.9"):
        app.update()


def test_one_that_does_not_start_gives_way_to_the_one_before(app: App) -> None:
    app.release("0.1.1")
    app.update()
    app.start()
    app.release("0.1.2", ends=True)
    app.update()
    assert app.start()[1] == "" and (app.home / "on-trial").read_text().strip() == "begun"
    assert app.start() == (["Version 0.1.2 did not start on this computer. Your designs are as they were.", "Back at version 0.1.1."], "0.1.1")
    assert app.start() == ([], "0.1.1") and (app.home / "passed-over").read_text().strip() == "103" and "0.1.2-103" in app.there()


def test_the_first_update_that_fails_gives_way_to_the_one_inside_the_app(app: App) -> None:
    app.release("0.1.1", ends=True)
    app.update()
    app.start()
    said, version = app.start()
    assert version == "0.1.0" and said[1] == "Back at version 0.1.0." and not (app.home / "current").exists()


def test_a_new_app_with_a_newer_version_inside_goes_before_an_older_update(app: App) -> None:
    app.release("0.1.1")
    app.update()
    (app.inside / ".release").write_text("version 0.2.0\nnumber 500\n", encoding="utf-8")
    (app.inside / "open_maker" / "__init__.py").write_text("__version__ = '0.2.0'\n", encoding="utf-8")
    assert app.start() == ([], "0.2.0")


def test_a_version_with_other_libraries_asks_for_a_new_app(app: App) -> None:
    app.release("0.1.1", libraries="others")
    with pytest.raises(Stopped, match="needs a new app. Get it from https://github.com/.*Your designs stay"):
        app.update()
    assert app.there() == [] and app.start() == ([], "0.1.0")


def test_nothing_in_it_can_leave_its_folder(app: App, tmp_path: Path) -> None:
    app.release("0.1.1", more={"../../../evil.txt": b"x"})
    with pytest.raises((Stopped, tarfile.TarError)):
        app.update()
    assert not list(tmp_path.rglob("evil.txt")) and app.start() == ([], "0.1.0")
    app.release("0.1.2")  # and what was left of it is in nobody's way
    assert app.update() == "Version 0.1.2 is ready"


def test_without_internet_it_is_tried_again_soon_and_only_one_works_at_a_time(app: App) -> None:
    def offline(_url: str) -> bytes:
        raise OSError("no internet")

    with pytest.raises(Stopped, match="Nothing was changed") as stopped:
        bring(app.home, app.inside, offline)
    assert stopped.value.code == NOT_FETCHED
    app.release("0.1.1")
    (app.home / ".installing").mkdir()
    with pytest.raises(Stopped, match="being installed already") as stopped:
        app.update()
    assert stopped.value.code == NOT_FETCHED
    os.utime(app.home / ".installing", (time.time() - 4000,) * 2)  # left behind by a computer that went off
    assert app.update() == "Version 0.1.1 is ready"


def test_the_page_hears_of_it_and_old_versions_are_tidied_away(app: App, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPEN_MAKER_HOME", str(app.home))
    for version in ("0.1.1", "0.1.2", "0.1.3"):
        app.release(version, f"What is new in {version}")
        app.update()
        app.start()
    updates = Updates(Settings(app.home.parent / "settings"), app.inside)
    about = updates.describe()
    assert (about["possible"], about["state"], about["version"], about["what"]) == (True, "ready", "0.1.3", ["What is new in 0.1.3"])
    updates.tidy()
    assert app.there() == ["0.1.2-103", "0.1.3-104"] and app.start() == ([], "0.1.3")


def test_an_app_that_was_made_from_the_code_looks_for_nothing(app: App, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    app.release("0.1.1")
    app.update()
    (app.inside / ".release").unlink()
    assert app.start() == ([], "0.1.0") or app.start()[1] == "0.1.0"
    monkeypatch.setattr(module, "ROOT", app.inside)
    assert module.main() == 1 and "can't update itself" in capsys.readouterr().out
