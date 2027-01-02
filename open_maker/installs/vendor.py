"""An AI comes with the installer of its own makers, as they tell people to get it. It always brings the newest version, so there is no
checksum for it. It is fetched over https from their address alone, runs with the rights of the person, and can ask nobody anything."""

from __future__ import annotations

import contextlib
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from ..ai import programs
from ..ai.known import Known
from ..engine.errors import MakerError
from ..jobs import Job
from ..system import WINDOWS, end, of_windows, put
from . import fetch

INSTALLING, SIGNING_IN = "installing", "signing-in"
MOST_BYTES = 1_000_000
TAKES, WAITS = 15 * 60, 10 * 60  # seconds: for an installer, and for somebody who signs in


def install(known: Known, file: dict[str, Any], job: Job, get: fetch.Open) -> None:
    again = MakerError(502, "not_installed", f"The installer of {known.name} didn't finish. Try it again, or follow the steps on its own page.")
    try:
        script = fetch.whole(file["url"], MOST_BYTES, job, get)
    except (OSError, fetch.Broken) as exc:
        raise MakerError(502, "not_fetched", f"The installer of {known.name} could not be fetched. Check your internet, and try again.") from exc
    job.go_on()
    job.state = INSTALLING
    with tempfile.TemporaryDirectory(prefix="open-maker-") as folder:
        its = Path(folder) / ("install.ps1" if WINDOWS else "install.sh")
        put(its, (b"\xef\xbb\xbf" if WINDOWS and not script.startswith(b"\xef\xbb\xbf") else b"") + script, 0o600)  # else PowerShell takes it for an old alphabet
        starts = [of_windows("WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"] if WINDOWS else ["/bin/bash"]
        fine = _runs(job, [*starts, str(its)], TAKES, file.get("env"))
    if not fine or not known.command() or not known.version():
        raise again


def sign_in(known: Known, job: Job) -> None:
    """Its own sign-in, which opens the browser and hears from there when it is done. Open Maker sees neither a password nor a key."""

    command = programs.find(known.program)
    if command is None:
        raise MakerError(404, "missing", f"{known.name} isn't on this computer.")
    job.state = SIGNING_IN
    _runs(job, [*command, *known.signs_in], WAITS)
    job.go_on()
    if known.is_signed_in() is False:
        raise MakerError(409, "not_signed_in", f"Nobody signed in to {known.name}. Try it again.")


def _runs(job: Job, command: list[str], seconds: float, more: dict[str, str] | None = None) -> bool:
    """Whether it ended well. What it says may hold an address for signing in, so it is kept nowhere."""

    # Where a newer PowerShell keeps its own commands. Windows' own one would look there, too, and miss some of its own.
    left_out = (*programs.NO_BROWSER, "PSMODULEPATH")
    environment = {name: value for name, value in programs.environment().items() if name.upper() not in left_out}
    process = subprocess.Popen(
        command, cwd=Path.home(), env={**environment, **(more or {})}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )  # fmt: skip
    until = time.monotonic() + seconds
    try:
        while time.monotonic() < until:
            job.go_on()
            with contextlib.suppress(subprocess.TimeoutExpired):
                return process.wait(0.1) == 0
        return False
    finally:
        end(process)
