"""What agents from outside do (``mcp_server.py``), told to the window as soon as it happens, and how the window comes to a design of theirs.

The page asks ``/api/outside`` and is answered when there is something new, so an open design goes on by itself. When an agent has finished, the
page is asked to go to the design. It says no while the person is in the middle of something, and shows a line with a button instead.

The app is only ever started, and told nothing with it: no design, no file, no address. What it shall show it hears here, from its own Open Maker
and behind the same door as everything else. So there is no way in that a website or another program could use for more than to start the app.
"""

from __future__ import annotations

import contextlib
import os
import plistlib
import secrets
import subprocess
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import system
from .engine.errors import MakerError

NEWS_SECONDS = 25.0  # so long a question of the page waits for something new
APP_ID = "engineering.afterlight.openmaker"  # desktop/electron-builder.yml


class Outside:
    def __init__(self) -> None:
        self._news = threading.Condition()
        self._at = 0  # goes up with everything that happens
        self._changed: dict[str, int] = {}  # which design, and when for the last time
        self._wish: dict[str, Any] | None = None
        self._listening = 0
        self._claimed = False
        self._reviews: OrderedDict[str, tuple[str, Callable[[], dict[str, Any]]]] = OrderedDict()

    @property
    def is_seen(self) -> bool:
        """A page is open somewhere, and asks what is new."""

        return self._listening > 0

    def changed(self, design: str) -> None:
        with self._news:
            self._at += 1
            self._changed[design] = self._at
            self._news.notify_all()

    def offer(self, design: str, read: Callable[[], dict[str, Any]]) -> str:
        """Keep only a reference. The owner rechecks the retained files on every use."""
        with self._news:
            key = secrets.token_urlsafe(24)
            self._reviews[key] = (design, read)
            if len(self._reviews) > 32:
                self._reviews.popitem(last=False)
            return key

    def review(self, given: dict[str, Any]) -> dict[str, Any]:
        key = given.get("review")
        with self._news:
            entry = self._reviews.get(key) if isinstance(key, str) else None
        if not entry or given.keys() != {"design", "review"} or entry[0] != given["design"]:
            raise MakerError(404, "unknown_slice", "This preview is no longer available.")
        data = entry[1]()
        setup, result = data["setup"], data["result"]
        if setup["design"] != entry[0]:
            raise MakerError(409, "slicing_changed", "The design changed. Open Prepare again.")
        files = []
        for item in result.get("files", [result]):
            row = {k: v for k, v in item.items() if k not in ("saved", "retained")}
            if "batch" in result:
                row["bundle"] = {"id": result["batch"], "filename": result["filename"]}
            files.append(row)
        return {"design": entry[0], "number": setup["number"], "files": files, "arrangement": data["arrangement"],
                "plates": data["plates"], **{k: setup[k] for k in ("nozzle", "colour") if k in setup}}

    def show(self, design: str, title: str, by: str, seconds: float, *, review: str | None = None) -> bool | None:
        """Did the window go there? ``False``: the person is in the middle of something, and a line says it to them. ``None``: no window
        answered, or it could not open the design."""

        with self._news:
            self._at += 1
            mine = self._wish = {"number": self._at, "design": design, "title": title, "by": by}
            if review:
                mine["review"] = review
            self._claimed = False
            self._news.notify_all()
            self._news.wait_for(lambda: self._wish is not mine, seconds)
            if self._wish is mine:
                self._wish = None  # nobody is moved to it later, when they have long gone on
            return mine.get("went")

    def hear(self, given: dict[str, Any]) -> dict[str, Any]:
        """The page asks what is new after the last answer, or says what came of a wish."""

        with self._news:
            if "claim" in given:
                # Several tabs can hear the same request. Only one should navigate.
                claim = given["claim"]
                if (type(claim) is int and self._wish and self._wish.get("review")
                        and self._wish["number"] == claim and not self._claimed):
                    self._claimed = True
                    return {"claimed": True}
                return {"claimed": False}
            if "went" in given:
                if self._wish and "review" in self._wish and not self._claimed:
                    return {}
                if self._wish and self._wish["number"] == given.get("number"):
                    self._wish["went"] = given["went"] if isinstance(given["went"], bool) else None
                    self._wish = None
                    self._news.notify_all()
                return {}
            after = given.get("after")
            if type(after) is not int or not 0 <= after <= self._at:  # it has just come, or Open Maker has started anew
                after = self._wish["number"] - 1 if self._wish else self._at
            self._listening += 1
            try:
                self._news.wait_for(lambda: self._at > after, NEWS_SECONDS)
            finally:
                self._listening -= 1
            return {"at": self._at, "changed": [design for design, at in self._changed.items() if at > after], "wish": self._wish}


def the_app() -> Path | None:
    """Open Maker's app, if it is on this computer: where one puts it on a Mac, and on Windows the one that this Open Maker lies in."""

    if sys.platform == "darwin":
        for folder in (Path("/Applications"), Path.home() / "Applications"):
            app = folder / "Open Maker.app"
            with contextlib.suppress(OSError, ValueError, AttributeError):
                if plistlib.loads((app / "Contents" / "Info.plist").read_bytes()).get("CFBundleIdentifier") == APP_ID:
                    return app
    if sys.platform == "win32" and len(Path(sys.base_prefix).parents) > 2:  # …\resources\open-maker\python
        app = Path(sys.base_prefix).parents[2] / "Open Maker.exe"
        return app if app.is_file() else None
    return None


def to_front(app: Path) -> bool:
    """Starts it. When it runs already, that brings its window to the front, because it only ever runs once. It isn't started as a program of
    ours, so it stays when the agent and everything that belongs to it ends."""

    how = [str(Path(system.of_windows("cmd.exe")).parents[1] / "explorer.exe")] if sys.platform == "win32" else ["/usr/bin/open", "-a"]
    around = {name: value for name, value in os.environ.items() if not name.startswith("OPEN_MAKER_")}  # a Mac hands it on, and the app's Open Maker is none in the background
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        done = subprocess.run([*how, str(app)], env=around, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        return sys.platform == "win32" or done.returncode == 0  # Explorer never says 0
    return False
