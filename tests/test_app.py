"""What an app relies on that starts Open Maker by itself."""

from __future__ import annotations

import json
import signal
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from conftest import draws

from open_maker import __main__
from open_maker.engine.errors import MakerError
from open_maker.server import Maker, Server

SECRET = "a-secret-of-this-start"


def get(url: str, **headers: str) -> int:
    request = urllib.request.Request(url, headers={name.replace("_", "-"): value for name, value in headers.items()})
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return answer.status
    except urllib.error.HTTPError as exc:
        return exc.code


@pytest.fixture
def started(tmp_path: Path):  # noqa: ANN201
    command = [sys.executable, "-m", "open_maker", "--port", "0", "--no-browser", "--ready-json", "--stop-with-parent", "--designs", str(tmp_path / "d"), "--settings", str(tmp_path / "s")]
    alone = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}  # or a signal would end these tests as well
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **alone)
    process.stdin.write(SECRET + "\n")
    process.stdin.flush()
    yield process
    process.kill()


def test_it_says_where_it_is_answers_only_the_app_and_ends_with_it(started: subprocess.Popen) -> None:
    ready = json.loads(started.stdout.readline())
    assert ready["ready"] is True and ready["api"] == 1 and ready["version"]
    health = ready["url"] + "api/health"
    assert get(health, X_Afterlight_App=SECRET) == 200
    assert get(health) == 403 and get(health, X_Afterlight_App="another") == 403
    assert get(health.replace("127.0.0.1", "localhost"), X_Afterlight_App=SECRET) == 403
    assert get(ready["url"]) == 403  # the page, too
    started.stdin.close()
    assert started.wait(10) == 0


# Windows knows no other signal that one program could send another.
@pytest.mark.parametrize("ends", [signal.CTRL_BREAK_EVENT] if sys.platform == "win32" else [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_ctrl_c_and_closing_the_window_end_it_properly(started: subprocess.Popen, ends: signal.Signals) -> None:
    json.loads(started.stdout.readline())
    time.sleep(0.3)
    started.send_signal(ends)
    assert started.wait(10) == 0


@draws
def test_the_trial_before_a_version_is_used_really_draws(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.argv", ["open-maker", "--try"])
    for name in ("http_proxy", "HTTP_PROXY"):  # a company's proxy: it can't reach this computer, and isn't asked
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    assert __main__.main() == 0 and capsys.readouterr().out == "It works.\n"

    def fails(*_: object) -> None:
        raise MakerError(422, "not_drawn", "Nothing can be drawn.")

    monkeypatch.setattr("open_maker.engine.native.Native.draw", fails)
    assert __main__.main() == 1 and "Nothing can be drawn." in capsys.readouterr().err


def test_when_its_port_is_taken_it_takes_another(maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    with socket.create_server(("127.0.0.1", 0)) as taken:
        port = taken.getsockname()[1]
        monkeypatch.setattr(__main__, "PORT", port)
        server = __main__._listen(None, maker, "")
        assert server.server_port != port
        server.server_close()
        with pytest.raises(SystemExit, match="is taken"):  # but not when somebody asked for that one
            __main__._listen(port, maker, "")


def test_a_window_that_asks_for_everything_at_once_is_not_turned_away(maker: Maker) -> None:
    busy = Server(0, maker)  # it doesn't come to answer any of them yet
    knocks = [socket.socket() for _ in range(60)]
    try:
        for one in knocks:
            one.settimeout(0.5)
            one.connect(("127.0.0.1", busy.server_port))
    finally:
        for one in knocks:
            one.close()
        busy.socket.close()


def test_a_browser_that_goes_away_leaves_no_mess(server: Server, capfd: pytest.CaptureFixture[str]) -> None:
    for _ in range(3):
        leaves = socket.create_connection(("127.0.0.1", server.server_port))
        leaves.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # an abrupt end
        leaves.sendall(b"GET /api/health")
        leaves.close()
    time.sleep(0.5)
    assert "Traceback" not in capfd.readouterr().err


def test_without_a_secret_it_does_not_start(tmp_path: Path) -> None:
    command = [sys.executable, "-m", "open_maker", "--port", "0", "--stop-with-parent", "--designs", str(tmp_path / "d"), "--settings", str(tmp_path / "s")]
    assert "secret" in subprocess.run(command, input="\n", capture_output=True, text=True, timeout=20, check=False).stderr
