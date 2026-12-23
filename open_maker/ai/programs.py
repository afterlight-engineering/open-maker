"""Finding and starting a program that the person installed themselves."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..turn import Turn

# Where installers put programs. An app that is started from the Dock does not know the Terminal's PATH.
USUAL = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin", "~/.opencode/bin", "~/.npm-global/bin", "~/.bun/bin", "~/.cargo/bin")


def path() -> str:
    known = os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep)
    return os.pathsep.join([*known, *(folder for folder in (str(Path(usual).expanduser()) for usual in USUAL) if folder not in known)])


def find(name: str) -> str | None:
    return shutil.which(name, path=path())


# To look whether an AI is ready, or to start it, must never open a sign-in in the browser. Somebody signs in themselves, in the Terminal.
NO_BROWSER = {"NO_OPEN_BROWSER": "1", "DEBIAN_FRONTEND": "noninteractive"}  # for Cursor, and for Gemini CLI


def environment() -> dict[str, str]:
    """As the person has it. Open Maker takes nothing away: how they sign in to their AI is between the two of them."""

    return {**os.environ, **NO_BROWSER, "PATH": path()}


def end(process: subprocess.Popen[bytes], seconds: float = 3) -> None:
    """Ask it to end, then make it. Together with what it started itself."""

    for sign in (signal.SIGTERM, signal.SIGKILL):
        if process.poll() is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, sign)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(seconds)


class Running:
    """A program that is told one thing and answers in lines of JSON. It ends with the turn, together with what it started."""

    def __init__(self, turn: Turn, command: list[str], folder: Path, says: bytes, more: dict[str, str] | None = None) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.turn, self._says, self._complaints = turn, says, b""
        self.process = subprocess.Popen(command, cwd=folder, env={**environment(), **(more or {})}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        turn.on_stop(lambda: threading.Thread(target=end, args=(self.process,), daemon=True).start())

    def __enter__(self) -> Running:
        self._listening = threading.Thread(target=self._listen, daemon=True)
        self._listening.start()
        with contextlib.suppress(BrokenPipeError):  # it ended at once, and its complaints say why
            self.process.stdin.write(self._says)  # type: ignore[union-attr]
            self.process.stdin.close()  # type: ignore[union-attr]
        return self

    def __exit__(self, *_: Any) -> None:
        end(self.process)

    def _listen(self) -> None:
        self._complaints = self.process.stderr.read()[-4000:]  # type: ignore[union-attr]

    def __iter__(self) -> Iterator[dict[str, Any]]:
        for line in self.process.stdout or ():
            try:
                said = json.loads(line)
            except ValueError:
                continue
            if isinstance(said, dict) and not self.turn.stopped:
                yield said
        self.process.wait()
        self._listening.join(2)

    def complaints(self) -> str:
        return self._complaints.decode("utf-8", "replace").strip()
