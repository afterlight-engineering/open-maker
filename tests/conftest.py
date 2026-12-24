from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from open_maker.engine.box import why_not
from open_maker.engine.native import Native
from open_maker.server import Maker, Server

TRAY = '''\
from build123d import *

PARAMS = {
    "width": {"value": 40, "min": 20, "max": 80, "step": 1, "label": "Width"},
    "high": {"value": 10, "min": 4, "max": 30, "step": 1, "label": "Height"},
}


def build(p):
    return Box(p["width"], 20, p["high"])
'''

cannot = why_not()
if cannot and os.environ.get("HAS_TO_DRAW"):  # on GitHub's Mac: there a test that is left out would look like one that passed
    raise pytest.UsageError(f"Nothing can be drawn here: {cannot}")
draws = pytest.mark.skipif(cannot is not None, reason=f"nothing is drawn here: {cannot}")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """`PART=2/4 pytest` runs every fourth test, beginning with the second. GitHub's Macs share the tests like that."""

    if not (wanted := os.environ.get("PART")):
        return
    part, parts = map(int, wanted.split("/"))
    if not 1 <= part <= parts:
        raise pytest.UsageError(f"There is no part {wanted}")
    config.hook.pytest_deselected(items=[item for at, item in enumerate(items) if at % parts != part - 1])
    items[:] = items[part - 1 :: parts]


@pytest.fixture(autouse=True)
def _nobodys_ai(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No test reaches a real AI, a real key or a real home folder, and none opens a window on somebody's screen."""

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("open_maker.ai.programs.USUAL", ())
    monkeypatch.setattr("open_maker.folder.OSASCRIPT", "/usr/bin/false")
    monkeypatch.setattr("open_maker.folder.TRASH", "/nowhere/trash")
    monkeypatch.setattr("open_maker.folder_for_ai.OSASCRIPT", "/usr/bin/false")


@pytest.fixture
def maker(tmp_path: Path) -> Iterator[Maker]:
    made = Maker(tmp_path / "designs", tmp_path / "settings")
    made.ours.soon = lambda: None  # no test asks our real server
    yield made
    made.engine.close()


@pytest.fixture(scope="session")
def engine() -> Iterator[Native]:
    drawing = Native()
    yield drawing
    drawing.close()


@pytest.fixture
def server(maker: Maker) -> Iterator[Server]:
    listening = Server(0, maker)
    threading.Thread(target=listening.serve_forever, daemon=True).start()
    yield listening
    listening.shutdown()
    listening.server_close()


Ask = Callable[..., tuple[int, Any]]


@pytest.fixture
def ask(server: Server) -> Ask:
    """``ask(path)`` or ``ask(path, body)``: the status and what came back."""

    def asked(path: str, body: Any = None, **headers: str) -> tuple[int, Any]:
        sent = None if body is None else json.dumps(body).encode()
        names = {name.replace("_", "-"): value for name, value in headers.items()}
        request = urllib.request.Request(server.address.rstrip("/") + path, data=sent, headers={**({"Content-Type": "application/json"} if sent else {}), **names})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                status, content, kind = answer.status, answer.read(), answer.headers["Content-Type"]
        except urllib.error.HTTPError as exc:
            status, content, kind = exc.code, exc.read(), exc.headers["Content-Type"]
        return status, json.loads(content) if "json" in kind and content else content

    return asked


def events(stream: bytes) -> list[tuple[str, dict[str, Any]]]:
    """What a message brought back, one after the other."""

    heard = []
    for event in stream.decode().strip().split("\n\n"):
        kind, data = event.split("\n", 1)
        heard.append((kind.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return heard
