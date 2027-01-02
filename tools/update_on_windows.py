"""Does the app for Windows that people have bring itself up to this commit? Only for a computer that is thrown away afterwards:

    python tools/release.py --code made
    python tools/update_on_windows.py made

It installs the app of BEFORE as everybody got it, and starts its window without showing it. In the place of GitHub it finds what lies in
`made`, signed with a key for this one time, which the installed app is told to trust. Then the app is started once more, as somebody does it.
What it says about each step is for whoever reads the run. It ends with 1 when something isn't as it should be.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# The newest version with the same libraries (uv.lock): one with others says that it needs a new app, and there is nothing to try.
BEFORE, ITS = "0.3.4", "47bbc033f4b4f1e04147444113227be8621410c63fa4fba15d2986248787666c"
FILE = f"https://github.com/afterlight-engineering/open-maker/releases/download/v{BEFORE}/Open-Maker-{BEFORE}-windows-x64.exe"
wrong: list[str] = []


def check(what: str, right: bool, more: object = "") -> None:
    print("ok   " if right else "WRONG", what, more, flush=True)
    if not right:
        wrong.append(what)


def until(look: Callable[[], Any], seconds: float) -> Any:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if found := look():
                return found
        except (OSError, ValueError, KeyError, TypeError, StopIteration):
            pass  # it isn't written yet
        time.sleep(0.5)
    return None


def main(made: Path) -> int:
    here = Path(os.environ["LOCALAPPDATA"])
    settings, program = here / "Open Maker", here / "Open Maker" / "program"
    lines = (made / "latest").read_text(encoding="utf-8")
    newer = {name: re.search(rf"^{name} (\S+)$", lines, re.MULTILINE)[1] for name in ("version", "number")}  # type: ignore[index]

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as held:
        file = Path(held) / FILE.rsplit("/", 1)[-1]
        urllib.request.urlretrieve(FILE, file)
        if hashlib.sha256(file.read_bytes()).hexdigest() != ITS:
            raise SystemExit("This is not the app that people got.")
        subprocess.run([str(file), "/S"], check=True)
        app = until(lambda: next((here / "Programs").rglob("Uninstall Open Maker.exe")).with_name("Open Maker.exe"), 120)  # that one comes last
        if not app or not app.is_file():
            raise SystemExit("It installed nothing.")
        inside, python = app.parent / "resources" / "open-maker" / "app", app.parent / "resources" / "open-maker" / "python" / "python.exe"

        # A key for this one time, which the installed app is told to trust
        key = Path(held) / "key"
        keygen = str(Path(os.environ["SYSTEMROOT"]) / "System32" / "OpenSSH" / "ssh-keygen.exe")
        subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", "once", "-f", str(key)], check=True)
        subprocess.run([keygen, "-q", "-Y", "sign", "-f", str(key), "-n", "open-maker-release", str(made / "latest")], check=True, stdin=subprocess.DEVNULL)
        public = " ".join(key.with_suffix(".pub").read_text(encoding="utf-8").split()[:2])
        installer = inside / "install.sh"
        text, count = re.subn(r"^  signed_by='.*'$", f"  signed_by='open-maker {public}'", installer.read_text(encoding="utf-8"), flags=re.MULTILINE)
        installer.write_text(text, encoding="utf-8", newline="\n")
        check("the installed app trusts the key of this try", count == 1)

        hub = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=str(made)))
        threading.Thread(target=hub.serve_forever, daemon=True).start()
        env = {**os.environ, "OPEN_MAKER_UNSEEN": "1", "OPEN_MAKER_FROM": f"http://127.0.0.1:{hub.server_address[1]}"}

        def start() -> tuple[subprocess.Popen[bytes], dict[str, str]]:
            for old in settings.glob("running-*.json"):
                old.unlink()
            began = time.monotonic()
            window = subprocess.Popen([str(app)], env=env)
            running = until(lambda: json.loads(next(settings.glob("running-*.json")).read_text(encoding="utf-8")), 180)
            if not running:
                raise SystemExit("The window does not start Open Maker.")
            print(f"      runs after {time.monotonic() - began:.0f} s, version {running['version']}", flush=True)
            return window, running

        def end(window: subprocess.Popen[bytes]) -> None:
            subprocess.run(["taskkill", "/PID", str(window.pid), "/T", "/F"], capture_output=True, check=False)
            time.sleep(5)

        def looked() -> float:
            """Open Maker looks for a new version when its page is loaded. So this says that the window got in."""

            return json.loads((settings / "settings.json").read_text(encoding="utf-8"))["looked"]["at"]

        window, running = start()
        check(f"it is {BEFORE}, as people have it", running["version"] == BEFORE)
        there = lambda: re.search(r"^number (\S+)$", (program / "current" / ".release").read_text(encoding="utf-8"), re.MULTILINE)[1] == newer["number"]  # type: ignore[index]  # noqa: E731
        check("it fetches the new one by itself, tries it and puts it in place", bool(until(there, 300)))
        if wrong:
            print(json.loads((settings / "settings.json").read_text(encoding="utf-8")).get("update_failed"))
        end(window)

        print("=== the next start", flush=True)
        before = looked()
        kept = json.loads((settings / "settings.json").read_text(encoding="utf-8"))
        kept["looked"]["at"] = before - 86400  # a day later
        (settings / "settings.json").write_text(json.dumps(kept), encoding="utf-8")
        window, running = start()
        check(f"it is {newer['version']} now", running["version"] == newer["version"])
        check("the app's own window gets in and loads the page", bool(until(lambda: looked() > before, 90)))
        address = running["tools"].removesuffix("tools")
        for path in ("", "api/health", "api/designs"):
            try:
                with urllib.request.urlopen(address + path, timeout=20) as answer:
                    said = answer.status
            except urllib.error.HTTPError as refused:
                said = refused.code
            check(f"somebody else gets nothing at /{path}", said == 403, said)
        check("it counts as one that runs, so the next start takes it again", (program / "on-trial").read_text(encoding="utf-8").strip() == "")
        end(window)
        drawn = subprocess.run([str(python), "-I", "-m", "open_maker_where", "--try"], capture_output=True, text=True, timeout=300, check=False)
        check("it draws in the locked box", drawn.returncode == 0, (drawn.stdout + drawn.stderr).strip()[-300:])
        hub.shutdown()
    print("ALL WELL" if not wrong else f"WRONG: {', '.join(wrong)}", flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.platform != "win32" or not os.environ.get("GITHUB_ACTIONS") or len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(Path(sys.argv[1]).resolve()))
