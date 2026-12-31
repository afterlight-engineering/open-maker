"""The locked box that a design's program runs in.

An AI wrote that program, so it is never trusted. The system itself holds the walls: on a Mac ``sandbox-exec``, and the
profile below is a list of what the program may do, on Windows an AppContainer (:mod:`box_windows`), and on Linux Landlock and
seccomp (:mod:`box_linux`). Everything that is not allowed is refused:

* it reads the drawing library, Python, the system's own libraries and fonts, and the folder of its one job
* it writes only into the folder of its one job
* it has no network, starts no other program, and sees no name in your home folder
* it is stopped after 30 seconds (60 on a server, which may have fewer cores), or when it takes more than 2 GB of memory

What this does not promise is in SECURITY.md. Where there is no such box, nothing is drawn at all, rather than drawn without one.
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
from typing import Any, Literal

from .. import hosted
from ..words import understood
from . import MEMORY_BYTES, box_linux
from .errors import MakerError

WINDOWS, LINUX = sys.platform == "win32", sys.platform.startswith("linux")
if WINDOWS:
    from . import box_windows as walls
if sys.platform != "win32":  # written out, so that the check of the kinds of values understands it
    import resource

WALL_SECONDS = 60.0 if hosted.on() else 30.0  # how long a person waits before a drawing is stopped. A server may have fewer cores
# Loading the drawing library does not count as drawing. The first time after an install macOS looks through each of its
# files, which can take a minute.
LOADING_SECONDS = 240.0
CPU_SECONDS = 120  # added up over every core, and the drawing library uses them all
MAX_STL_BYTES = 25 * 1024**2  # about 500,000 triangles, more than any print shows
SANDBOX = Path("/usr/bin/sandbox-exec")
# A folder of its own, because a design's program can read the folder of the file that runs it.
RUNNER = Path(__file__).resolve().parents[1] / "box" / "run_design.py"

_SYSTEM = (
    "/usr/lib", "/usr/share/icu", "/usr/share/locale", "/System/Library", "/System/Volumes/Preboot/Cryptexes",
    "/System/Cryptexes", "/private/var/db/dyld", "/Library/Fonts",
)  # fmt: skip
_DEVICES = ("/dev/null", "/dev/random", "/dev/urandom")


SYSTEM_NAME = "Linux" if LINUX else "macOS"
# More to try before the first drawing. Nothing but the filter of `box_linux` refuses the last four.
_ONLY_ON_LINUX = (
    "    'read what your other programs were started with': lambda: Path(f'/proc/{os.getppid()}/environ').read_bytes(),\n"
    "    'signal another program': lambda: os.kill(os.getppid(), 0),\n"
    "    'change who may read a file': lambda: os.chmod(__file__, 0o600),\n"
    "    'make a link that leads out': lambda: os.symlink('/etc/passwd', __file__ + '.link'),\n"
    "    'open a file in the fourth way': lambda: os.open(__file__, 3),\n"  # with it a file of yours could be emptied (box_linux.py)
)


class OutOfTime(MakerError):
    def __init__(self) -> None:
        super().__init__(422, "too_slow", f"The drawing took longer than {WALL_SECONDS:g} seconds, so it was stopped. Draw something clearly simpler: fewer cuts and copies, no patterns, no fine rounding.")


class TooMuch(MakerError):
    def __init__(self, resource: Literal["memory", "computing", "disk", "writes"]) -> None:
        if resource == "memory":
            super().__init__(422, "drawing_memory", "The drawing reached the 2 GB memory limit. Ask your AI to rebuild it with less memory and keep the same dimensions.")
        else:
            if resource == "computing":
                what = "needed too much computing"
            elif resource == "writes" and sys.platform == "win32":
                what = f"reached the {walls.MAX_WRITTEN // 1024**2} MiB write limit across all files"
            else:
                what = f"reached the {MAX_STL_BYTES // 1024**2} MiB file size limit"
            super().__init__(422, "too_much", f"The drawing {what}. Simplify fine detail while keeping the required parts and dimensions.")


class NoBox(MakerError):
    def __init__(self, why: str) -> None:
        super().__init__(503, "no_box", f"Open Maker cannot draw on this computer: {why}")


def why_not() -> str | None:
    """Why nothing can be drawn here, or ``None`` when it can."""

    if sys.platform == "win32":
        return _refused_on_windows()
    if LINUX:
        return box_linux.why_not() or _refused()
    if sys.platform != "darwin":
        return "it draws only on a Mac, on Windows and on Linux for now. It runs programs that an AI wrote, and only does that inside a locked box."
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
        "    'write outside its folder': lambda: Path(sys.argv[3]).write_text(''),\n"
        "    'use the network': lambda: socket.create_connection(('127.0.0.1', port), 2).close(),\n"
        "    'start a program': lambda: subprocess.run(['/bin/ls'], capture_output=True, check=False),\n"
        + (_ONLY_ON_LINUX if LINUX else "")
        + "}.items() if got_through(what)]\n"
        "print('shut' if not holes else 'it could ' + ', '.join(holes))\n"
    )
    import socket

    with tempfile.TemporaryDirectory(prefix="open-maker-") as folder, socket.create_server(("127.0.0.1", 0)) as listening:
        root = Path(folder).resolve()
        script = root / "probe.py"
        script.write_text(probe, encoding="utf-8")
        outside = "/tmp/open-maker-hole" if LINUX else "/private/tmp/open-maker-hole"  # noqa: S108 - it is never made
        command = locked(root, [str(script), str(Path.home()), str(listening.getsockname()[1]), outside])
        try:
            tried = subprocess.run(command, cwd=root, env=_environment(root), capture_output=True, text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return f"{SYSTEM_NAME} did not start the locked box."
    said = tried.stdout.strip()
    if said == "shut":
        return None
    if said.startswith("it could "):
        return f"the locked box has a hole: {said}."
    return f"{SYSTEM_NAME} did not start the locked box. If Open Maker itself runs inside another sandbox, start it from the Terminal."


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


def _environment(root: Path, *, drawing: bool = False) -> dict[str, str]:
    """Nothing of yours is passed on: no key, no name, no path."""

    env = {"PATH": "/usr/bin:/bin", "HOME": str(root), "XDG_CACHE_HOME": str(root), "TMPDIR": str(root), "LANG": "C.UTF-8"}
    if drawing and sys.platform == "darwin":
        # Loading the CAD library frees hundreds of MiB of temporary buffers.
        # Don't keep those allocations cached in each waiting worker.
        env["MallocLargeCache"] = "0"
    return env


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


def locked(root: Path, job: list[str]) -> list[str]:
    """What is started on a Mac or on Linux, for a job of Python in a box."""

    if LINUX:
        return box_linux.command(_python(), sorted(str(path) for path in _runtime()), root, job)
    return [str(SANDBOX), "-p", profile(root), *_python(), *job]


def _limits() -> None:
    # The hard ones as well, or the program in the box could raise its limits again. For computing it is a little higher: at the first one
    # the program is told, and Open Maker sees why it ended.
    for limit, wanted, more in ((resource.RLIMIT_CPU, CPU_SECONDS, 5), (resource.RLIMIT_FSIZE, MAX_STL_BYTES, 0), (resource.RLIMIT_CORE, 0, 0)):
        _soft, hard = resource.getrlimit(limit)
        most = sys.maxsize if hard == resource.RLIM_INFINITY else hard
        resource.setrlimit(limit, (min(wanted, most), min(wanted + more, most)))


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


def memory_of(process: int) -> int:
    """How much it takes, in bytes. 0 when that can't be found out."""

    try:
        if LINUX:
            return int(Path(f"/proc/{process}/statm").read_text(encoding="ascii").split()[1]) * resource.getpagesize()
        shown = subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(process)], capture_output=True, text=True, timeout=1, check=False)
        return int(shown.stdout.strip() or 0) * 1024
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return 0


class Box:
    """For one drawing. It loads the drawing library as soon as it is opened, and then waits for its one job.

    Or for one program, while somebody moves a slider: then :meth:`rough` draws it again and again with other sizes.
    """

    def __init__(self, *, direct: bool = False, preload: Literal["parts", "mesh"] | None = None) -> None:
        self.direct = direct or preload is not None
        self._preload = preload
        self.direct_parts = False
        reason = why_not()
        if reason:
            raise NoBox(reason)
        self._folder = tempfile.TemporaryDirectory(prefix="open-maker-", ignore_cleanup_errors=WINDOWS)
        self.root = Path(self._folder.name).resolve()
        self._request, self._result = self.root / "request.json", self.root / "result.json"
        self.stl, self.step = self.root / "part.stl", self.root / "part.step"
        self.peak_bytes = 0
        self._draws = ""  # the program that it draws again and again
        try:
            self._process = self._start()
        except BaseException:
            self._folder.cleanup()
            raise

    def _start(self) -> Any:
        job = [str(RUNNER), str(self._request), str(self._result)]
        if self.direct:
            job.append("--direct-mesh")
        if self._preload:
            job.append("--prepare-" + self._preload)
        if WINDOWS:
            try:
                return walls.Locked([*walls.python(), *job], self.root, MEMORY_BYTES, CPU_SECONDS)
            except walls.NoWalls as exc:
                raise NoBox(str(exc)) from exc
        return subprocess.Popen(
            locked(self.root, job),
            cwd=self.root,
            env=_environment(self.root, drawing=True),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=_limits,
            start_new_session=True,
        )

    @property
    def waits(self) -> bool:
        return self._process.poll() is None

    def draw(self, code: str, params: dict[str, float], stopped: Callable[[], bool] = lambda: False, step_name: str = "", **by_hand: Any) -> dict[str, Any]:
        """What the runner says about it. The shape lies in ``stl`` then, and with a ``step_name`` also in ``step``.
        ``by_hand``: what somebody changed, and how that is done (``open_maker/edits``)."""

        self._loaded(stopped)
        if self.direct_parts and not step_name:
            by_hand["direct_parts"] = True
        self._hand_over(code, params, **({"step": str(self.step), "name": step_name} if step_name else {}), **by_hand)
        with contextlib.suppress(BrokenPipeError):
            self._process.stdin.close()  # type: ignore[union-attr]  # the end of its input is what the runner waits for
        until = time.monotonic() + WALL_SECONDS
        while self._process.poll() is None:
            if stopped():
                raise MakerError(409, "stopped", "You stopped this before it was drawn.")
            if time.monotonic() > until:
                raise OutOfTime
            self.peak_bytes = max(self.peak_bytes, self._memory())
            if self.peak_bytes > MEMORY_BYTES:
                raise TooMuch("memory")
            with contextlib.suppress(subprocess.TimeoutExpired):
                self._process.wait(0.1)
        return self._said()

    @property
    def drew(self) -> bool:
        return bool(self._draws)

    def load(self) -> None:
        self._loaded(lambda: False)

    def rough(self, code: str, params: dict[str, float], stopped: Callable[[], bool] = lambda: False, **by_hand: Any) -> dict[str, Any]:
        """Less finely, and the box goes on waiting for the same program with other sizes. ``by_hand`` stays as it is the first time.

        From the second time on a program has been at work in its folder. So nothing is written there from outside any more:
        the sizes go in through its input, and there is no way in for another program.
        """

        self._loaded(stopped)
        if not self._draws:
            self._hand_over(code, params, **by_hand)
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
                self.peak_bytes = max(self.peak_bytes, self._memory())
                if self.peak_bytes > MEMORY_BYTES:
                    raise TooMuch("memory")
            time.sleep(0.004)
        return self._said()

    def _hand_over(self, code: str, params: dict[str, float], **more: Any) -> None:
        self._request.write_text(json.dumps({"code": code, "params": params, "stl": str(self.stl), **more}), encoding="utf-8")

    def _said(self) -> dict[str, Any]:
        ended = self._process.returncode
        over = self._process.too_much() if WINDOWS else {-signal.SIGXCPU: "computing", -signal.SIGXFSZ: "disk"}.get(ended, "")
        if over == "memory":
            raise TooMuch("memory")
        if over == "computing":
            raise TooMuch("computing")
        if over == "disk":
            raise TooMuch("writes" if WINDOWS else "disk")
        # A writer can catch a short write and leave a partial file at the limit.
        # Check both outputs without following links from inside the worker.
        for path in (self.stl, self.step):
            with contextlib.suppress(FileNotFoundError):
                info = path.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_size >= MAX_STL_BYTES:
                    raise TooMuch("disk")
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
        """macOS takes no limit for this, and Linux only one that counts what is never used. So it is measured. Windows ends the box by itself."""

        return self._process.peak_bytes if WINDOWS else memory_of(self._process.pid)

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

    def soon(self, *, mesh: bool = False) -> None:
        """Somebody is about to draw. Never fails: without a box ahead a drawing only takes a little longer."""

        threading.Thread(target=self._open_ahead, kwargs={"mesh": mesh}, name="maker-box", daemon=True).start()

    def prepare_direct(self, *, parts: bool) -> None:
        """Start imports during a drag. Use only the existing spare slot, without sending a program."""
        with self._lock:
            if self._closed or self.at_work or (self._ahead and self._ahead.waits):
                return
            self._drop()
            with contextlib.suppress(MakerError, OSError):
                self._ahead = Box(preload="parts" if parts else "mesh")
                self._rest_later()

    def _open_ahead(self, *, mesh: bool = False) -> None:
        with self._lock:
            if self._closed or (mesh and self.at_work):
                return
            # A finished slider edit may change which imports are useful for
            # the next one. Only the single unused spare can be replaced.
            if self._ahead is None or not self._ahead.waits or self._ahead.direct != mesh:
                self._drop()
                with contextlib.suppress(MakerError, OSError):
                    self._ahead = Box(preload="mesh") if mesh else Box()
            self._rest_later()

    def _rest_later(self) -> None:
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
        if box and (box.direct or not box.waits):
            box.close()
            box = None
        return box or Box()

    @contextlib.contextmanager
    def one(self, *, direct: bool = False, prefer_loaded: bool = False):  # noqa: ANN201
        with self._drawing:
            self.at_work = True
            try:
                # A translated assembly has the same mesh on both paths. Use a
                # fresh full worker if already loaded, never wait for its imports.
                ready = None
                if direct:
                    with self._lock:
                        spare = self._ahead
                        if spare and spare.waits:
                            if spare.direct:
                                ready, self._ahead = spare, None
                            elif prefer_loaded and (spare.root / "ready").exists():
                                # A full worker can also evaluate the checked assembly
                                # grammar. STEP and ordinary designs still use build123d.
                                ready, self._ahead = spare, None
                                ready.direct_parts = True
                with (ready or (Box(direct=True) if direct else self.take())) as opened:
                    self._in_use = opened
                    yield opened
            finally:
                self._in_use = None
                self.at_work = False
            if not direct or (ready is not None and not ready.direct):
                self.soon()
