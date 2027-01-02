"""Finding and starting a program that the person installed themselves."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..settings import usual_folder
from ..system import LINUX, WINDOWS, end, path_now, put
from ..turn import Turn

# Where installers put programs. An app that is started from the Dock does not know the Terminal's PATH.
USUAL = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin", "~/.opencode/bin", "~/.npm-global/bin", "~/.bun/bin", "~/.cargo/bin")
if LINUX:
    USUAL = ("~/.local/bin", "/usr/local/bin", "~/.opencode/bin", "~/.npm-global/bin", "~/.bun/bin", "~/.cargo/bin", "/home/linuxbrew/.linuxbrew/bin", "/snap/bin")
if WINDOWS:
    USUAL = ("~/.local/bin", "~/AppData/Roaming/npm", "~/.opencode/bin", "~/.bun/bin", "~/.cargo/bin", "~/AppData/Local/cursor-agent", "~/AppData/Local/qwen-code/bin")
    # Codex' installer puts it into the first one, and the Codex app a copy into a folder for each version in the second one
    USUAL += ("~/AppData/Local/Programs/OpenAI/Codex/bin", "~/AppData/Local/OpenAI/Codex/bin/*")


def our_runtime(name: str) -> Path:
    """Where Open Maker puts Node.js or uv when it fetched them for plugins (``installs``). Nobody else finds it there: it stands on no PATH but the one that Open Maker hands on."""

    share = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "open-maker" if LINUX else usual_folder()
    return share / "programs" / name


def _our_runtimes() -> list[str]:
    return [str(our_runtime("node") if WINDOWS else our_runtime("node") / "bin"), str(our_runtime("uv"))]


def path() -> str:
    """Ours come last, so what a person has themselves always counts."""

    known = os.environ.get("PATH", "" if WINDOWS else "/usr/bin:/bin").split(os.pathsep)
    more = [*path_now(), *(folder for usual in USUAL for folder in _folders(Path(usual).expanduser()))]
    return os.pathsep.join(dict.fromkeys([*known, *more, *_our_runtimes()]))


def _folders(usual: Path) -> list[str]:
    """This one, or with a ``*`` each that is there, the newest first. One may go while we look, and a link may lead nowhere."""

    if usual.name != "*":
        return [str(usual)]
    since = {}
    for folder in usual.parent.glob("*"):
        with contextlib.suppress(OSError):
            since[str(folder)] = folder.stat().st_mtime
    return sorted(since, key=since.__getitem__, reverse=True)


def find(name: str) -> list[str] | None:
    """What starts it: the program, and on Windows sometimes what has to stand before everything else."""

    found = _which(name)
    return (_itself(Path(found)) if WINDOWS else [found]) if found else None


def _which(name: str) -> str | None:
    """Only in folders that the PATH names in full. Windows would look first where Open Maker was started, and there may lie anything."""

    if os.path.dirname(name):
        return shutil.which(name)
    found = (shutil.which(os.path.join(folder, name)) for folder in path().split(os.pathsep) if os.path.isabs(folder))
    return next((one for one in found if one), None)


def split(command: str) -> list[str]:
    """What somebody typed, in parts. In a path of Windows the backslash is no sign for the letter after it."""

    if not WINDOWS:
        return shlex.split(command)
    reads = shlex.shlex(command, posix=True, punctuation_chars=False)
    reads.whitespace_split, reads.escape, reads.commenters = True, "", ""
    return list(reads)


def join(command: list[str]) -> str:
    """The way back, for somebody who types it in the Terminal."""

    return subprocess.list2cmdline(command) if WINDOWS else shlex.join(command)


_HERE = r"%(?:~dp0|dp0%)\\?"
_A_PROGRAM = re.compile(rf'"{_HERE}([^"%]+\.exe)"', re.IGNORECASE)
_FOR_NODE = re.compile(rf'(?:"%_prog%"|"{_HERE}node\.exe"|\bnode)[ \t]+((?:--?[\w.=:-]+[ \t]+)*)"{_HERE}([^"%]+)"[ \t]+%\*', re.IGNORECASE)


def _itself(found: Path) -> list[str] | None:
    """On Windows npm puts a script for the command line in front of a program. That would read what is handed on as commands,
    and an AI is told what somebody wrote. So what stands behind it is started: a program, or Node with a file in JavaScript.
    Anything else is never started."""

    if found.suffix.lower() == ".exe":
        return [str(found)]
    with contextlib.suppress(OSError, UnicodeDecodeError):
        says = found.read_text(encoding="utf-8")
        if for_node := _FOR_NODE.findall(says):
            more, file = for_node[-1]
            node, script = _node(found.parent), found.parent / file
            return [node, *more.split(), str(script.resolve())] if node and "node" in says and script.is_file() else None
        starts = _A_PROGRAM.findall(says)
        behind = found.parent / starts[-1] if starts else None
        if behind and behind.is_file():
            return [str(behind.resolve())]
    return _with_its_own_node(found)


_A_VERSION = re.compile(r"(\d{4})\.(\d{1,2})\.(\d{1,2})(?:-\d\d-\d\d-\d\d)?-[0-9a-f]+")  # as Cursor calls the folders of its versions


def _with_its_own_node(found: Path) -> list[str] | None:
    """Cursor and Qwen Code bring a Node of their own, behind scripts of another kind: that of Cursor has PowerShell look for its newest
    version, and that of Qwen Code calls a second one. So both files are taken from where their makers put them, beside the script. That
    of npx is of a third kind, and there it is the same."""

    if found.stem.lower() == "npx":
        node, script = _node(found.parent), found.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        return [node, str(script)] if node and script.is_file() else None
    places: list[tuple[Path, Path]] = []
    if found.stem.lower() in ("cursor-agent", "agent"):  # Cursor puts the same script there under both names
        versions = [(tuple(map(int, its.groups())), folder) for folder in found.parent.glob("versions/*") if (its := _A_VERSION.fullmatch(folder.name))]
        places = [(folder / "node.exe", folder / "index.js") for _day, folder in sorted(versions, reverse=True)]
    elif found.stem.lower() == "qwen":
        its_own = found.parent.parent / "qwen-code"
        places = [(its_own / "node" / "node.exe", its_own / "lib" / "cli-entry.js")]
    return next(([str(node), str(script)] for node, script in places if node.is_file() and script.is_file()), None)


def _node(beside: Path) -> str | None:
    """The one that the script would take: beside itself, or else the first one on the path."""

    if (beside / "node.exe").is_file():
        return str(beside / "node.exe")
    found = _which("node")
    return found if found and found.lower().endswith(".exe") else None


def for_a_plugin(what: dict[str, Any], folder: Path) -> dict[str, Any]:
    """What a plugin starts, so that nobody else who uses this computer can put something in its place. By its full path, because a name
    alone may be looked for in other folders first. On Windows everybody may make a folder in ``C:\\`` and in ``C:\\ProgramData``. npx looks for
    packages in every folder above the one where it starts, up to the first with a package.json, so there is one in ours. uvx takes orders
    from a file for all users of the computer, and is told not to. A person's own go into the environment."""

    command, args = what["command"], what["args"]
    if WINDOWS and command.lower() == "cmd" and args[:1] == ["/c"] and len(args) > 1:  # it was only there for a script
        command, args = args[1], args[2:]
    found, name = find(command), Path(command).stem.lower()
    if name == "npx" and not (folder / "package.json").is_file():
        folder.mkdir(parents=True, exist_ok=True)
        put(folder / "package.json", b"{}\n")
    environment = {"UV_NO_CONFIG": "1", **what["env"]} if name in ("uv", "uvx") else what["env"]
    if found:
        command, args = found[0], [*found[1:], *args]
    return {"command": command, "args": args, "env": environment}


# To look whether an AI is ready, or to start it, must never open a sign-in in the browser. Somebody signs in themselves, in the Terminal.
NO_BROWSER = {"NO_OPEN_BROWSER": "1", "DEBIAN_FRONTEND": "noninteractive"}  # for Cursor, and for Gemini CLI


def environment() -> dict[str, str]:
    """As the person has it. Open Maker takes nothing away: how they sign in to their AI is between the two of them."""

    return {**os.environ, **NO_BROWSER, "PATH": path()}


def straight_to_us() -> dict[str, str]:
    """For a program that asks Open Maker something: whoever has a proxy sends everything there, and from there nobody finds back to this
    computer. What they have excepted themselves stays, whichever of the two names it stands under."""

    excepted = {name: os.environ.get(name) or os.environ.get(other) or "" for name, other in (("NO_PROXY", "no_proxy"), ("no_proxy", "NO_PROXY"))}
    return {name: its if its.strip() == "*" else ",".join(filter(None, (its, "127.0.0.1", "localhost"))) for name, its in excepted.items()}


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
