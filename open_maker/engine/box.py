"""The locked box that a design's program runs in.

An AI wrote that program, so it is never trusted. The system itself holds the walls: on a Mac ``sandbox-exec``, and the
profile below is a list of what the program may do, on Windows an AppContainer (:mod:`box_windows`). Everything that is not
allowed is refused:

* it reads the drawing library, Python, the system's own libraries and fonts, and the folder of its one job
* it writes only into the folder of its one job
* it has no network, starts no other program, and sees no name in your home folder
* it is stopped after 30 seconds, or when it takes more than 2 GB of memory

What this does not promise is in SECURITY.md. Where there is no such box (Linux, for now), nothing is
drawn at all, rather than drawn without one.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..words import understood
from .errors import MakerError

WINDOWS = sys.platform == "win32"
if WINDOWS:
    from . import box_windows as walls
else:
    import resource

WALL_SECONDS = 30.0  # how long a person waits before a drawing is stopped
# Loading the drawing library does not count as drawing. The first time after an install macOS looks through each of its
# files, which can take a minute.
LOADING_SECONDS = 240.0
CPU_SECONDS = 120  # added up over every core, and the drawing library uses them all
MEMORY_BYTES = 2 * 1024**3
MAX_STL_BYTES = 25 * 1024**2  # about 500,000 triangles, more than any print shows
SANDBOX = Path("/usr/bin/sandbox-exec")
# A folder of its own, because a design's program can read the folder of the file that runs it.
RUNNER = Path(__file__).resolve().parents[1] / "box" / "run_design.py"

_SYSTEM = (
    "/usr/lib", "/usr/share/icu", "/usr/share/locale", "/System/Library", "/System/Volumes/Preboot/Cryptexes",
    "/System/Cryptexes", "/private/var/db/dyld", "/Library/Fonts",
)  # fmt: skip
_DEVICES = ("/dev/null", "/dev/random", "/dev/urandom")


class OutOfTime(MakerError):
    def __init__(self) -> None:
        super().__init__(422, "too_slow", f"The drawing took longer than {WALL_SECONDS:g} seconds. The computer may only have been busy, so try again as it is. Make the shape simpler if it happens twice.")


class TooMuch(MakerError):
    def __init__(self, what: str) -> None:
        super().__init__(422, "too_much", f"The drawing {what}. Make the shape simpler and try again.")


class NoBox(MakerError):
    def __init__(self, why: str) -> None:
        super().__init__(503, "no_box", f"Open Maker cannot draw on this computer: {why}")


def why_not() -> str | None:
    """Why nothing can be drawn here, or ``None`` when it can."""

    if sys.platform == "win32":
        return _refused_on_windows()
    if sys.platform != "darwin":
        return "it draws only on a Mac and on Windows for now. It runs programs that an AI wrote, and only does that inside a locked box."
    if not os.access(SANDBOX, os.X_OK):
        return "this Mac has no sandbox-exec, which locks the box that a drawing runs in."
    return _refused()


@lru_cache(maxsize=1)
def _refused() -> str | None:
    """Try the walls once, before the first drawing: a box that lets something through is not used."""

    probe = (
        "import os, socket, subprocess, sys\n"
        "from pathlib import Path\n"
        "def got_through(what):\n"
        "    try:\n"
        "        what()\n"
        "    except (OSError, RuntimeError):\n"
        "        return False\n"
        "    return True\n"
        "home, port = sys.argv[1], int(sys.argv[2])\n"
        "holes = [name for name, what in {\n"
        "    'read your home folder': lambda: os.listdir(home),\n"
        "    'read the list of users': lambda: Path('/etc/passwd').read_text(),\n"
        "    'write outside its folder': lambda: Path('/private/tmp/open-maker-hole').write_text(''),\n"
        "    'use the network': lambda: socket.create_connection(('127.0.0.1', port), 2).close(),\n"
        "    'start a program': lambda: subprocess.run(['/bin/ls'], capture_output=True, check=False),\n"
        "}.items() if got_through(what)]\n"
        "print('shut' if not holes else 'it could ' + ', '.join(holes))\n"
    )
    import socket

    with tempfile.TemporaryDirectory(prefix="open-maker-") as folder, socket.create_server(("127.0.0.1", 0)) as listening:
        root = Path(folder).resolve()
        script = root / "probe.py"
        script.write_text(probe, encoding="utf-8")
        command = [str(SANDBOX), "-p", profile(root), *_python(), str(script), str(Path.home()), str(listening.getsockname()[1])]
        try:
            tried = subprocess.run(command, cwd=root, env=_environment(root), capture_output=True, text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return "macOS did not start the locked box."
    said = tried.stdout.strip()
    if said == "shut":
        return None
    if said.startswith("it could "):
        return f"the locked box has a hole: {said}."
    return "macOS did not start the locked box. If Open Maker itself runs inside another sandbox, start it from the Terminal."


@lru_cache(maxsize=1)
def _refused_on_windows() -> str | None:
    """The same on Windows."""

    import socket

    with (
        tempfile.TemporaryDirectory(prefix="open-maker-", ignore_cleanup_errors=True) as folder,
        tempfile.TemporaryDirectory(prefix="open-maker-") as beside,
        socket.create_server(("127.0.0.1", 0)) as listening,
    ):
        root = Path(folder).resolve()
        Path(beside, "yours").write_text("yours", encoding="utf-8")
        script = root / "probe.py"
        script.write_text(walls.PROBE, encoding="utf-8")
        try:
            with (root / "said").open("w+b") as heard:
                tried = walls.Locked([*walls.python(), str(script), str(Path.home()), str(listening.getsockname()[1]), str(Path(beside).resolve())], root, MEMORY_BYTES, CPU_SECONDS, heard)
                try:
                    tried.wait(60)
                finally:
                    tried.close()
                heard.seek(0)
                said = heard.read(2000).decode("utf-8", "replace").strip()
        except walls.NoWalls as exc:
            return str(exc)
        except (OSError, subprocess.TimeoutExpired):
            return "Windows did not start the locked box."
    if said == "shut":
        return None
    return f"the locked box has a hole: {said}." if said.startswith("it could ") else "Windows did not start the locked box."


def _python() -> list[str]:
    return [sys.executable, "-I", "-B"]


def _environment(root: Path) -> dict[str, str]:
    """Nothing of yours is passed on: no key, no name, no path."""

    return {"PATH": "/usr/bin:/bin", "HOME": str(root), "XDG_CACHE_HOME": str(root), "TMPDIR": str(root), "LANG": "C.UTF-8"}


def _quoted(path: str) -> str:
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _runtime(*, resolved: bool = True) -> set[Path]:
    """Python and the drawing library: only the folders that hold them."""

    folders = {Path(sys.base_prefix), RUNNER.parent}
    folders.update(Path(entry) for entry in sys.path if entry.endswith("site-packages"))
    return {folder.resolve() if resolved else folder for folder in folders if folder.is_dir()}


def _on_the_way(path: str) -> set[str]:
    """Every folder and every link that is passed to get to ``path``. The kernel looks at each of them."""

    passed, left, at = set(), list(Path(path).parts[1:]), Path("/")
    while left:
        at = at / left.pop(0)
        passed.add(str(at))
        if at.is_symlink() and len(passed) < 500:
            to = Path(os.readlink(at))
            left = [*to.parts[to.is_absolute() :], *left]
            at = Path("/") if to.is_absolute() else at.parent
    return passed


def profile(root: Path) -> str:
    """What the program may do. The kernel compares real paths, so every path is resolved first."""

    readable = sorted({str(path) for path in _runtime()} | set(_SYSTEM) | {str(root)})
    environment = Path(sys.prefix)  # Python reads this one file there to find its library
    single = {*_DEVICES, "/", str(environment / "pyvenv.cfg"), str((environment / "pyvenv.cfg").resolve())}
    programs = {sys.executable, str(Path(sys.executable).resolve())}
    # To open a file, every folder above it has to be found first. That shows that the folder is there and no more.
    above = {"/"}.union(*(_on_the_way(path) for path in {*readable, *programs, *single, *(str(folder) for folder in _runtime(resolved=False))}))

    def rules(what: str, kind: str, paths: set[str] | list[str] | tuple[str, ...]) -> str:
        return f"(allow {what} " + " ".join(f"({kind} {_quoted(path)})" for path in sorted(paths)) + ")"

    return "\n".join(
        (
            "(version 1)",
            "(deny default)",
            "(allow sysctl-read)",
            "(allow process-info* (target self))",
            "(allow signal (target self))",
            rules("process-exec", "literal", programs),
            rules("file-read* file-test-existence", "subpath", readable),
            rules("file-read* file-test-existence", "literal", single | programs),
            rules("file-map-executable", "subpath", readable),
            rules("file-read-metadata file-test-existence", "literal", above),
            f"(allow file-write* (subpath {_quoted(str(root))}))",
            '(allow file-write-data (literal "/dev/null"))',
        )
    )


def _limits() -> None:
    for limit, wanted in ((resource.RLIMIT_CPU, CPU_SECONDS), (resource.RLIMIT_FSIZE, MAX_STL_BYTES), (resource.RLIMIT_CORE, 0)):
        _soft, hard = resource.getrlimit(limit)
        resource.setrlimit(limit, (wanted if hard == resource.RLIM_INFINITY else min(wanted, hard), hard))


def left(path: Path) -> bytes:
    """What a program in the box wrote. It could have put a link there, which would lead to a file of yours, because it is read here
    and not in the box. So a link isn't followed, nobody waits for a pipe, and it has to be a file of its own."""

    if WINDOWS:
        return walls.read(path, -1)
    handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        seen = os.fstat(handle)
        if not stat.S_ISREG(seen.st_mode) or seen.st_nlink != 1 or seen.st_size > MAX_STL_BYTES:
            raise PermissionError(f"{path.name} is not a file of its own, or too large")
        with os.fdopen(handle, "rb", closefd=False) as file:
            return file.read()
    finally:
        os.close(handle)


class Box:
    """For one drawing. It loads the drawing library as soon as it is opened, and then waits for its one job.

    Or for one program, while somebody moves a slider: then :meth:`rough` draws it again and again with other sizes.
    """

    def __init__(self) -> None:
        reason = why_not()
        if reason:
            raise NoBox(reason)
        self._folder = tempfile.TemporaryDirectory(prefix="open-maker-", ignore_cleanup_errors=WINDOWS)
        self.root = Path(self._folder.name).resolve()
        self._request, self._result = self.root / "request.json", self.root / "result.json"
        self.stl, self.step = self.root / "part.stl", self.root / "part.step"
        self._draws = ""  # the program that it draws again and again
        try:
            self._process = self._start()
        except BaseException:
            self._folder.cleanup()
            raise

    def _start(self) -> Any:
        job = [str(RUNNER), str(self._request), str(self._result)]
        if WINDOWS:
            try:
                return walls.Locked([*walls.python(), *job], self.root, MEMORY_BYTES, CPU_SECONDS)
            except walls.NoWalls as exc:
                raise NoBox(str(exc)) from exc
        return subprocess.Popen(
            [str(SANDBOX), "-p", profile(self.root), *_python(), *job],
            cwd=self.root,
            env=_environment(self.root),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=_limits,
            start_new_session=True,
        )

    @property
    def waits(self) -> bool:
        return self._process.poll() is None

    def draw(
        self,
        code: str,
        params: dict[str, Any],
        stopped: Callable[[], bool] = lambda: False,
        step_name: str = "",
        picks: dict[str, int] | None = None,
        shapes: bool = False,
        finish_with: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """What the runner says about it. The shape lies in ``stl`` then, and with a ``step_name`` also in ``step``: only the parts that ``picks`` show,
        each with the words of ``finish_with`` from the program's ``finish``. With ``shapes`` the exact shape of each part lies beside it (:meth:`shapes`)."""

        self._loaded(stopped)
        more: dict[str, Any] = {"step": str(self.step), "name": step_name, "picks": picks or {}} if step_name else {}
        if finish_with is not None:
            more["finish_with"] = finish_with
        self._hand_over(code, params, **more, **({"shapes": True} if shapes else {}))
        return self._done(stopped)

    def shapes(self, parts: int) -> list[bytes]:
        """The exact shape of each part, as :meth:`draw` kept them. Only another box reads them (:meth:`finish`)."""

        return [left(self.root / f"{self.stl.name}.{at}.brep") for at in range(parts)]

    def finish(self, code: str, params: dict[str, Any], shapes: list[tuple[str, bytes]], among: int, stopped: Callable[[], bool] = lambda: False) -> dict[str, Any]:
        """The program's ``finish`` for each of these parts, its name and the shape that another box kept: nothing is built anew.
        What it changed lies in ``stl`` then, one after the other. ``among``: how many parts the whole drawing has."""

        self._loaded(stopped)
        handed = []
        for at, (name, shape) in enumerate(shapes):
            # Nothing of the program has been at work in this folder yet, so nothing can stand where it is written
            path = self.root / f"shape.{at}.brep"
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0), 0o600)
            with os.fdopen(handle, "wb") as file:
                file.write(shape)
            handed.append([name, str(path)])
        self._hand_over(code, params, finish=handed, among=among)
        return self._done(stopped)

    def _done(self, stopped: Callable[[], bool]) -> dict[str, Any]:
        with contextlib.suppress(BrokenPipeError):
            self._process.stdin.close()  # type: ignore[union-attr]  # the end of its input is what the runner waits for
        until = time.monotonic() + WALL_SECONDS
        while self._process.poll() is None:
            if stopped():
                raise MakerError(409, "stopped", "You stopped this before it was drawn.")
            if time.monotonic() > until:
                raise OutOfTime
            if self._memory() > MEMORY_BYTES:
                raise TooMuch("needed more than 2 GB of memory")
            with contextlib.suppress(subprocess.TimeoutExpired):
                self._process.wait(0.1)
        return self._said()

    @property
    def drew(self) -> bool:
        return bool(self._draws)

    def load(self) -> None:
        self._loaded(lambda: False)

    def rough(self, code: str, params: dict[str, float], stopped: Callable[[], bool] = lambda: False) -> dict[str, Any]:
        """Less finely, and the box goes on waiting for the same program with other sizes.

        From the second time on a program has been at work in its folder. So nothing is written there from outside any more:
        the sizes go in through its input, and there is no way in for another program.
        """

        self._loaded(stopped)
        if not self._draws:
            self._hand_over(code, params)
            self._draws = code
        if self._draws != code:
            raise ValueError("A box draws one program only.")
        if WINDOWS:
            self._process.once_more()
        for old in (self._result, self.stl):
            old.unlink(missing_ok=True)
        with contextlib.suppress(BrokenPipeError):
            self._process.stdin.write(json.dumps(params).encode() + b"\n")  # type: ignore[union-attr]
            self._process.stdin.flush()  # type: ignore[union-attr]
        begun = looked = time.monotonic()
        while self._process.poll() is None and not self._result.exists():
            now = time.monotonic()
            if stopped():
                raise MakerError(409, "stopped", "You stopped this before it was drawn.")
            if now - begun > WALL_SECONDS:
                raise OutOfTime
            if now - looked > 0.25:
                looked = now
                if self._memory() > MEMORY_BYTES:
                    raise TooMuch("needed more than 2 GB of memory")
            time.sleep(0.004)
        return self._said()

    def _hand_over(self, code: str, params: dict[str, float], **more: Any) -> None:
        self._request.write_text(json.dumps({"code": code, "params": params, "stl": str(self.stl), **more}), encoding="utf-8")

    def _said(self) -> dict[str, Any]:
        ended = self._process.returncode
        over = self._process.too_much() if WINDOWS else {-signal.SIGXCPU: "computing", -signal.SIGXFSZ: "disk"}.get(ended, "")
        if over == "memory":
            raise TooMuch("needed more than 2 GB of memory")
        if over == "computing":
            raise TooMuch("needed too much computing")
        if over == "disk" or (self.stl.is_file() and self.stl.stat().st_size >= MAX_STL_BYTES):
            raise TooMuch("is more detailed than any print can show")
        try:
            if WINDOWS and self.stl.exists():
                left(self.stl)
            result = understood(left(self._result))
        except (OSError, ValueError) as exc:
            raise MakerError(422, "not_drawn", "The drawing ended without a result. Try again.") from exc
        if not isinstance(result, dict):
            raise MakerError(422, "not_drawn", "The drawing ended without a result. Try again.")
        return result

    def _loaded(self, stopped: Callable[[], bool]) -> None:
        until = time.monotonic() + LOADING_SECONDS
        while not (self.root / "ready").exists():
            if stopped():
                raise MakerError(409, "stopped", "You stopped this before it was drawn.")
            if self._process.poll() is not None or time.monotonic() > until:
                if WINDOWS:
                    with contextlib.suppress(OSError):
                        walls.look_again()
                raise MakerError(503, "not_loaded", "The drawing library could not be loaded. Try again. If it happens twice, delete the folder .venv and start Open Maker anew.")
            time.sleep(0.02)

    def _memory(self) -> int:
        """macOS takes no limit for this, so it is measured. Windows does, and ends the box by itself."""

        if WINDOWS:
            return 0
        try:
            shown = subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(self._process.pid)], capture_output=True, text=True, timeout=1, check=False)
            return int(shown.stdout.strip() or 0) * 1024
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return 0

    def close(self) -> None:
        if WINDOWS:
            self._process.close()
        else:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(self._process.pid, signal.SIGKILL)
            self._process.wait()
        if self._process.stdin:
            with contextlib.suppress(OSError):
                self._process.stdin.close()
        self._folder.cleanup()

    def __enter__(self) -> Box:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class Boxes:
    """One box at a time, and one that is opened ahead: loading the drawing library takes longer than most drawings.

    A box is opened ahead when somebody is at work (:meth:`soon`), and closed again after some quiet minutes. So
    nothing runs and nothing is held in memory while nobody draws.
    """

    QUIET_SECONDS = 240.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._drawing = threading.Lock()
        self._ahead: Box | None = None
        self._in_use: Box | None = None
        self.at_work = False
        self._timer: threading.Timer | None = None
        self._closed = False

    def soon(self) -> None:
        """Somebody is about to draw. Never fails: without a box ahead a drawing only takes a little longer."""

        threading.Thread(target=self._open_ahead, name="maker-box", daemon=True).start()

    def _open_ahead(self) -> None:
        with self._lock:
            if self._closed:
                return
            if self._ahead is None or not self._ahead.waits:
                self._drop()
                with contextlib.suppress(MakerError, OSError):
                    self._ahead = Box()
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self.QUIET_SECONDS, self.rest)
            self._timer.daemon = True
            self._timer.start()

    def _drop(self) -> None:
        if self._ahead:
            self._ahead.close()
            self._ahead = None

    def rest(self) -> None:
        with self._lock:
            self._drop()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._timer:
                self._timer.cancel()
            self._drop()
            if self._in_use:  # its limits are measured from here, so it may not outlive this program
                self._in_use.close()

    def take(self) -> Box:
        """The one that was opened ahead, or else a new one. Whoever takes it closes it."""

        with self._lock:
            box, self._ahead = self._ahead, None
        if box and not box.waits:
            box.close()
            box = None
        return box or Box()

    @contextlib.contextmanager
    def one(self):  # noqa: ANN201
        with self._drawing:
            self.at_work = True
            try:
                with self.take() as opened:
                    self._in_use = opened
                    yield opened
            finally:
                self._in_use = None
                self.at_work = False
            self.soon()
