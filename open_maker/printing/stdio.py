"""The small part of MCP the Print panel uses to call local tools."""

from __future__ import annotations

import contextlib
import json
import queue
import subprocess
import sys
import threading
from typing import TYPE_CHECKING, Any

from .. import __version__
from ..ai import programs
from ..engine.errors import MakerError
from ..system import end_tree
from ..words import understood

if TYPE_CHECKING:
    from .plugs import Installed

ANSWER_SECONDS = 10.0
MAX_LINE = 8 * 1024 * 1024
_VERSION = "2025-11-25"
_VERSIONS = {"2024-11-05", "2025-03-26", "2025-06-18", _VERSION}


class Unseen(MakerError):
    def __init__(self) -> None:
        super().__init__(503, "printer_unseen", "I can't see the printer or slicer. Open Print again to reconnect.")


def bad_answer() -> MakerError:
    return MakerError(502, "printing_plugin_answer", "The printer or slicer plugin didn't give the expected answer.")


def _environment(declared: dict[str, str]) -> dict[str, str]:
    """Give a print driver its runtime and approved variables, without the AI's credentials."""
    keep = {
        "PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "WINDIR", "APPDATA", "LOCALAPPDATA",
        "PROGRAMFILES", "PROGRAMFILES(X86)", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL",
        "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR",
        "NO_OPEN_BROWSER", "DEBIAN_FRONTEND",
    }
    return {**{key: value for key, value in programs.environment().items() if key.upper() in keep}, **declared}


class Client:
    def __init__(self, installed: Installed, timeout: float = ANSWER_SECONDS) -> None:
        if not installed.allowed:
            raise MakerError(403, "printing_plugin_not_allowed", "Allow this plugin's program before using it to print.")
        settings = programs.for_a_plugin(installed.program, installed.folder)
        command = programs.find(settings["command"])
        if not command:
            raise MakerError(422, "printing_plugin_missing", "The printer or slicer plugin's program wasn't found.")
        self._timeout, self._lock = timeout, threading.Lock()
        self._id, self._closed = 0, False
        self._ended = threading.Event()
        try:
            self.process = subprocess.Popen(
                [*command, *settings["args"]],
                cwd=installed.folder, env=_environment(settings["env"]),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
        except (OSError, ValueError):
            raise Unseen() from None
        try:
            hello = self._ask("initialize", {
                "protocolVersion": _VERSION, "capabilities": {},
                "clientInfo": {"name": "Open Maker", "version": __version__},
            })
            version = hello.get("protocolVersion")
            if not isinstance(version, str) or version not in _VERSIONS:
                raise bad_answer()
            self._ask("notifications/initialized", {}, reply=False)
        except MakerError:
            self.close()
            raise

    def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = self._ask("tools/call", {"name": tool, "arguments": arguments})
        if result.get("isError") is True:
            raise MakerError(422, "printing_plugin_refused", "The printer or slicer plugin couldn't do that.")
        return result

    def _ask(self, method: str, params: dict[str, Any], *, reply: bool = True) -> dict[str, Any]:
        with self._lock:
            if self._closed:
                raise Unseen()
            self._id += 1
            id_ = self._id
            sent = {"jsonrpc": "2.0", "method": method, "params": params, **({"id": id_} if reply else {})}
            answers: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=1)
            threading.Thread(target=self._read, args=(id_, sent, reply, answers), name="maker-print-plugin", daemon=True).start()
            try:
                response = answers.get(timeout=self._timeout)
            except queue.Empty:
                response = None
            if response is None:
                self._closed = True
                threading.Thread(target=self._end, name="maker-print-end", daemon=True).start()
                raise Unseen()
            data = response.get("result")
            if not isinstance(data, dict):
                raise bad_answer()
            return data

    def _read(self, id_: int, sent: dict[str, Any], reply: bool, answers: queue.Queue[dict[str, Any] | None]) -> None:
        inside, outside = self.process.stdin, self.process.stdout
        if inside is None or outside is None:
            answers.put(None)
            return
        response = None
        try:
            inside.write(json.dumps(sent).encode("utf-8") + b"\n")
            inside.flush()
            if not reply:
                response = {"result": {}}
            else:
                while (line := outside.readline(MAX_LINE + 1)) and len(line) <= MAX_LINE and line.endswith(b"\n"):
                    data = understood(line)
                    if not isinstance(data, dict) or data.get("jsonrpc") != "2.0":
                        break
                    if type(data.get("id")) is int and data["id"] == id_ and "method" not in data:
                        response = data
                        break
        except (OSError, ValueError):
            pass
        finally:
            answers.put(response)

    def close(self) -> None:
        with self._lock:
            ending = self._closed
            self._closed = True
        if ending:
            self._ended.wait(24)
        else:
            self._end()

    def _end(self) -> None:
        try:
            end_tree(self.process.pid, strongly=True, ended=self.process.poll() is not None)
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                if self.process.poll() is None:
                    self.process.kill()
                self.process.wait(timeout=2)
            for pipe in (self.process.stdin, self.process.stdout):
                if pipe is not None:
                    with contextlib.suppress(OSError):
                        pipe.close()
        finally:
            self._ended.set()
