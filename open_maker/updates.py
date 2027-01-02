"""Is there a newer version? Asked when the page opens and every six hours while it is open, and not at all if you switch it off.

It fetches our public list of versions from GitHub and compares it here. It says nothing about you: not even which
version you have. The list has to be signed by us, or it is as if it were not there.

A new one is fetched and tried in the background by ``install.sh``, the same program that installed this version. It puts
the new one beside the old one, which goes on running. In the app for Windows ``update_windows.py`` does the same. Only when the new one has shown its page and drawn something does the
next start take it: "Relaunch to update", or whenever somebody starts Open Maker the next time.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import hosted
from .engine.errors import MakerError
from .plugins import fetch
from .settings import Settings
from .system import WINDOWS, end, lock, ssh_keygen

ROOT = Path(__file__).resolve().parents[1]
A_WHILE = 10 * 60.0  # whoever opens the page again and again does not make it ask each time
SIX_HOURS, A_DAY = 6 * 60 * 60.0, 24 * 60 * 60.0
NOT_FETCHED = 75  # what install.sh ends with when only the internet was missing: the next look tries again
NEW_APP = 76  # and update_windows.py when the version wants other libraries than the app has: no try helps, only a new app
NEVER = 1e11  # in some three thousand years
PAGE = "https://github.com/afterlight-engineering/open-maker/releases/latest"  # where one gets a new app by hand
_VERSION = re.compile(r"[0-9][0-9a-z.]{0,30}\Z")
_FOLDER = re.compile(r"[0-9][0-9a-z.]{0,30}-[0-9]+\Z")  # of a version, as install.sh names it
_SET_ASIDE = re.compile(r"[0-9][0-9a-z.]{0,30}-[0-9]+\.gone\Z")  # and one that is being deleted


class Updates:
    """Without an installer, or without a release, there are no updates here: whoever works on the code has git, and an
    app that starts Open Maker brings its own."""

    def __init__(self, settings: Settings, root: Path = ROOT, get: Callable[[str], bytes] = fetch, idle: Callable[[], bool] = lambda: True) -> None:
        self.settings, self.root, self._get, self._idle = settings, root, get, idle
        home = os.environ.get("OPEN_MAKER_HOME")
        self.home = Path(home) if home and (root / ".release").is_file() and not hosted.on() else None  # where the installer put everything
        self.looking = self.working = self.relaunching = False
        self._lock = threading.Lock()
        self._installer: subprocess.Popen | None = None
        self._since = 0.0  # when it was started
        self._closed = False

    def close(self) -> None:
        """What is being put in place ends with Open Maker, and tidies up after itself. Else it would go on without anybody, or end in the middle."""

        with self._lock:
            self._closed = True
            installer = self._installer
        if installer and installer.poll() is None:
            end(installer)
            with contextlib.suppress(OSError, AttributeError):  # Windows gives it no time to let go of its lock. One that is older belongs to somebody else
                lies = self.home / ".installing"  # type: ignore[operator]
                if lies.stat().st_mtime >= self._since:
                    lies.rmdir()

    def describe(self) -> dict[str, Any]:
        """``ready``: a newer version is in place, and the next start takes it. ``failed``: it did not work here so far.
        ``new-app``: it needs a new app, which one gets by hand."""

        newest, ready, failed = self._newest(), self._ready(), self._failed()
        passed = bool(newest) and newest["number"] <= self._passed_over()  # they went back from that one
        shown = ready or (newest if newest and not passed else {})
        state = "relaunching" if self.relaunching else "working" if self.working else "ready" if ready else "new-app" if "new_app" in failed else "failed" if failed else ""
        return {
            "possible": self.home is not None, "on": self.on, "version": shown.get("version"), "what": shown.get("what", []), "passed": newest["version"] if passed else None,
            "looked": self._looked(), "looking": self.looking, "state": state, "says": failed.get("says", "") if state == "failed" else "",
        }  # fmt: skip

    @property
    def on(self) -> bool:
        """It may look for new versions and bring them by itself."""

        return self.settings.get("look_for_updates", True) is not False

    def switch(self, on: Any) -> None:
        self.settings.set(look_for_updates=on is True, looked=None, **({} if on is True else {"newest": None}))
        if on is True:
            self.soon()

    # Looking

    def soon(self, after: float = A_WHILE) -> None:
        """Look, unless that was done less than ``after`` seconds ago. With 0 somebody pressed the button, and then it looks also
        when it doesn't by itself. Nobody waits for it: ``looking`` says how long it takes."""

        looked, failed = self._looked(), self._failed()
        since = time.time() - looked["at"] if looked else after
        if looked and looked.get("trouble") or failed and time.time() >= failed.get("again", 0):
            after = min(after, A_WHILE)  # GitHub or the internet was missing, so it isn't six hours until the next try
        with self._lock:
            if not self.home or not (self.on or after == 0) or self.looking or 0 <= since < after:
                return
            self.looking = True
        threading.Thread(target=self.look, name="maker-updates", daemon=True).start()

    def look(self) -> None:
        trouble = ""
        try:
            self.settings.set(newest=read_list(signed_list(self.root, self._get)))
        except (MakerError, OSError) as exc:
            trouble = why_not(exc)
        except (ValueError, subprocess.SubprocessError):
            trouble = "What lies there is not a list that we signed, so nothing was taken from it."
        finally:
            try:
                self.settings.set(looked={"at": time.time(), "trouble": trouble})
                if self.on and not trouble:
                    self.bring()
            finally:  # the settings may not be kept, on a full disk
                self.looking = False

    def _looked(self) -> dict[str, Any] | None:
        """When it looked last, in seconds since 1970, and why it could not. Nothing, when what it found was forgotten
        because somebody switched it off."""

        looked = self.settings.get("looked")
        if not isinstance(looked, dict) or not isinstance(looked.get("at"), (int, float)):
            return None
        return looked if self.on or looked.get("trouble") or self.settings.get("newest") else None

    def _newest(self) -> dict[str, Any]:
        """The newest one that we know of, if it is newer than this one."""

        newest = self.settings.get("newest") if self.home else None
        return newest if isinstance(newest, dict) and type(newest.get("number")) is int and newest["number"] > self._number_in(self.root) else {}

    def _ready(self) -> dict[str, Any]:
        """The one that the next start takes, if it is newer than this one. Also when somebody typed `open-maker update`."""

        if self.home is None or self._number_in(self.home / "current") <= self._number_in(self.root):
            return {}
        return read_list((self.home / "current" / ".release").read_text(encoding="utf-8"))

    @staticmethod
    def _number_in(folder: Path) -> int:
        try:
            return int(read_list((folder / ".release").read_text(encoding="utf-8"))["number"])
        except (OSError, ValueError):
            return 0

    def _passed_over(self) -> int:
        """The version that they went back from. It isn't brought again, and the next one is."""

        try:
            return int((self.home / "passed-over").read_text(encoding="utf-8")) if self.home else 0
        except (OSError, ValueError):
            return 0

    # Bringing the newest one

    def bring(self, pressed: bool = False) -> None:
        """Fetch it, and try it, quietly. The running version goes on, and only the next start takes the new one.

        By itself only once a day after it did not work here, and never one that needs a new app or that they went back from.
        """

        if self.home is None:
            raise MakerError(409, "no_updates", "This Open Maker was not put here by its installer, so it can't update itself.")
        newest, failed = self._newest(), self._failed()
        with self._lock:
            if self.working or self.relaunching or not newest or newest["number"] <= self._number_in(self.home / "current"):
                return
            if not pressed and (newest["number"] <= self._passed_over() or time.time() < failed.get("again", 0)):
                return
            self.working = True
        threading.Thread(target=self._bring, args=(newest,), name="maker-install", daemon=True).start()

    def _bring(self, newest: dict[str, Any]) -> None:
        try:
            self._put_in_place(newest)
        finally:
            self.working = False

    def _put_in_place(self, newest: dict[str, Any]) -> None:
        says, code = "", 1
        try:
            while not self._idle() and not self._closed:  # it would take the time of what somebody waits for
                time.sleep(1)
            command = [sys.executable, "-I", "-X", "utf8", "-m", "open_maker.update_windows"] if WINDOWS else ["/usr/bin/nice", "-n", "10", "/bin/sh", str(self.root / "install.sh"), "--quiet"]
            quietly = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if sys.platform == "win32" else {}
            with self._lock:
                if self._closed:
                    return
                self._since = time.time()
                running = self._installer = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", start_new_session=True, **quietly)
            for line in running.stdout or ():
                says = line.strip()[:300] or says
            code = running.wait()
            if self._closed and code:
                return  # that is no fault of the new version
        except OSError as exc:
            says = f"The installer could not be started: {exc}"
        failed = {"number": newest["number"], "says": says, "again": time.time() + (0 if code == NOT_FETCHED else A_DAY)}
        if code == NEW_APP:
            failed |= {"again": NEVER, "new_app": self._number_in(self.root)}
        self.settings.set(update_failed=failed if code else None)
        print(f"[open-maker] {says}", file=sys.stderr, flush=True)

    def _failed(self) -> dict[str, Any]:
        """Why the newest one is not here yet, and when it is tried again."""

        failed, newest = self.settings.get("update_failed"), self._newest()
        if not isinstance(failed, dict) or not newest or failed.get("number") != newest["number"]:
            return {}
        here = self._number_in(self.root)
        return failed if failed.get("new_app", here) == here else {}  # another app is installed by now, so it may well work

    def relaunch(self, then: Callable[[], None]) -> None:
        """Start again with the new version: ``then`` does it, as soon as nobody is in the middle of something."""

        with self._lock:
            if self.relaunching:
                return
            if not self._ready():
                raise MakerError(409, "not_ready", "There is no new version in place.")
            self.relaunching = True
        threading.Thread(target=self._relaunch, args=(then,), name="maker-relaunch", daemon=True).start()

    def _relaunch(self, then: Callable[[], None]) -> None:
        while self.working:  # an even newer one is being put in place
            time.sleep(0.2)
        then()

    # Afterwards

    def runs(self) -> None:
        """This version has started for real. Until then the next start would take the one before it: see install.sh. An older one that
        still runs, such as that of an agent, says nothing about the new one."""

        with contextlib.suppress(OSError):
            if self.home and self.root.resolve() == (self.home / "current").resolve() and (self.home / "on-trial").is_file():
                (self.home / "on-trial").write_text("", encoding="utf-8")

    def tidy_soon(self) -> None:
        if self.home:
            threading.Thread(target=self.tidy, name="maker-tidy", daemon=True).start()

    def tidy(self) -> None:
        """Take away the versions that nobody uses any more: each takes some hundred megabytes.

        Only folders that lie directly in ``versions``, have the name of a version and hold a release of ours. Never the
        one in use, the one before it, or this one, and nothing at all while the installer is at work.

        They get another name first, and are deleted after that. Deleting takes long, and somebody may stop Open Maker in
        the middle: then the installer isn't locked out, and the next start knows by the name what was left over.
        """

        if self.home is None:
            return
        try:
            (self.home / ".installing").mkdir()  # the installer's own lock: only one of the two at a time
        except OSError:
            return
        try:
            self._set_aside(self.home)
        finally:
            (self.home / ".installing").rmdir()
        for folder in (self.home / "versions").iterdir():
            if _SET_ASIDE.match(folder.name) and not folder.is_symlink():
                shutil.rmtree(folder, ignore_errors=True)

    def _set_aside(self, home: Path) -> None:
        versions = (home / "versions").resolve()
        kept = {self.root.resolve(), *((home / link).resolve() for link in ("current", "previous"))}
        if not any(folder.parent == versions for folder in kept):
            return  # not the folder that the installer made
        for folder in sorted(versions.iterdir()):
            if folder in kept or folder.is_symlink() or not _FOLDER.match(folder.name) or not (folder / ".release").is_file():
                continue
            with contextlib.suppress(OSError):
                with open(folder / ".release", "rb") as its:
                    if not lock(its.fileno(), alone=True):
                        continue  # somebody still runs it, such as an agent that has been open for days
                folder.rename(folder.with_name(f"{folder.name}.gone"))


def hold(root: Path = ROOT) -> Any:
    """As long as what comes back is there, nobody tidies this version away."""

    try:
        its = open(root / ".release", "rb")  # noqa: SIM115
    except OSError:
        return None
    lock(its.fileno(), alone=False)
    return its


def not_its_fault() -> None:
    """A start that ended before it began, because of a wrong word or a port that is taken, says nothing against a new version."""

    with contextlib.suppress(OSError, KeyError):
        trial = Path(os.environ["OPEN_MAKER_HOME"], "on-trial")
        if trial.read_text(encoding="utf-8").strip() == "begun":
            trial.write_text("new\n", encoding="utf-8")


def where_from(root: Path) -> str:
    """Where our releases lie. The installer of each version says so."""

    usual = re.search(r'^  from="\$\{OPEN_MAKER_FROM:-([^}]+)\}"$', (root / "install.sh").read_text(encoding="utf-8"), re.MULTILINE)
    if not usual:
        raise ValueError("This installer knows no place to fetch from.")
    return os.environ.get("OPEN_MAKER_FROM") or usual[1]


def signed_list(root: Path, get: Callable[[str], bytes]) -> str:
    """The list of versions, when it is signed by whom the installer of this version knows. Otherwise a ``ValueError``."""

    signer, where = re.search(r"^  signed_by='([^']+)'$", (root / "install.sh").read_text(encoding="utf-8"), re.MULTILINE), where_from(root)
    if not signer:
        raise ValueError("This installer knows nobody who signs.")
    text, signature = get(f"{where}/latest"), get(f"{where}/latest.sig")
    with tempfile.TemporaryDirectory(prefix="open-maker-") as held:
        signers, signed = Path(held) / "signers", Path(held) / "latest.sig"
        signers.write_text(signer[1] + "\n", encoding="utf-8", newline="\n")
        signed.write_bytes(signature)
        command = [ssh_keygen(), "-Y", "verify", "-f", str(signers), "-I", "open-maker", "-n", "open-maker-release", "-s", str(signed)]
        if subprocess.run(command, input=text, capture_output=True, timeout=20, check=False).returncode:
            raise ValueError("This list is not signed by us.")
    return text.decode("utf-8")


def why_not(exc: BaseException) -> str:
    """What was in the way of the list: the internet here, or GitHub."""

    why: BaseException | None = exc
    while why is not None:
        if isinstance(why, urllib.error.HTTPError):
            return "GitHub has no version of Open Maker at the moment." if why.code == 404 else f"GitHub has trouble of its own at the moment (it says {why.code})."
        if isinstance(why, socket.gaierror) or isinstance(getattr(why, "reason", None), socket.gaierror):
            return "This computer isn't online, or it can't find GitHub."
        why = why.__cause__ or why.__context__
    return "GitHub doesn't answer at the moment."


def read_list(text: str) -> dict[str, Any]:
    """Lines of a name and its value. ``what`` may stand there several times: what is new, in a sentence each."""

    lines = [line.split(" ", 1) for line in text.splitlines() if " " in line]
    first = dict(reversed(lines))
    if not _VERSION.match(first.get("version", "")) or not first.get("number", "").isdigit():
        raise ValueError("This is not a list of versions.")
    return {"version": first["version"], "number": int(first["number"]), "what": [value[:200] for name, value in lines if name == "what"][:8]}
