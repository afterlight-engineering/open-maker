"""Reads files that come from outside, each in a locked box of its own.

A photo, a PDF or a 3D file was made by somebody else, and what reads it can have a hole. So nothing of it is read in
Open Maker itself. What comes out of the box is plain: corners in millimetres, words, or a picture made anew.

* 3D files are read by ``box_reading/model.py``, in the same kind of box as a design's program (:mod:`box`)
* a PDF by the Mac's own library, one page at a time, through ``box_reading/pdf.js``
* a photo by ``sips``, which belongs to macOS

The last two are programs of Apple. Their box is narrower: no Python, and nothing of Open Maker but the one script.
Windows and Linux have nothing like them that works in a box. There ``box_reading/pdf.py`` and ``box_reading/photo.py`` do the same with
libraries of others, in the box that 3D files are read in, too.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import numpy as np

from .. import hosted
from ..words import understood
from . import box
from .errors import MakerError
from .photo import NotAPhoto, only_the_picture

if not box.WINDOWS:
    import resource

SCRIPTS = Path(__file__).resolve().parents[1] / "box_reading"
SIPS, OSASCRIPT = "/usr/bin/sips", "/usr/bin/osascript"
BY_PYTHON = box.WINDOWS or box.LINUX
PICTURE_SIDE = 2048  # an AI sees no more of a picture than that
PICTURE_BYTES = 2_000_000  # as it goes to the AI, so that ten of them fit into one message
MODEL_SECONDS, PAGE_SECONDS, PICTURE_SECONDS = 60, 20, 30
# What only an iPhone's HEIC needs: macOS unpacks it in a service of its own, outside of the box, and hands the picture back in
# shared memory. Without these two sips says that all went well, and the picture is black.
_HEIC = '(allow mach-lookup (global-name "com.apple.coremedia.videodecoder"))\n(allow iokit-open (iokit-user-client-class "IOSurfaceRootUserClient"))'
_ONE_BY_ONE = threading.Lock()  # ten files at once would hold up the whole computer


class Unreadable(MakerError):
    def __init__(self, message: str) -> None:
        super().__init__(422, "unreadable", message)


class Shape(NamedTuple):
    low: list[float]
    high: list[float]
    count: int  # of its triangles
    triangles: np.ndarray | None  # none when it has too many for a picture
    says: str  # about its unit, when there is something to say

    @property
    def size_mm(self) -> list[float]:
        return [round(b - a, 2) for a, b in zip(self.low, self.high, strict=True)]


class Page(NamedTuple):
    words: str
    picture: bytes | None  # JPEG
    of: int  # how many pages there are


def can_read() -> bool:
    """Photos and PDFs."""

    return box.why_not() is None


def model(file: Path | bytes, kind: str, *, include_surfaces: bool = False) -> Shape:
    """The outer sizes of an STL, 3MF, OBJ or STEP file, and its triangles."""

    with _job(file, kind, box.why_not() is None) as (root, copy):
        script = shutil.copy(SCRIPTS / "model.py", root / "model.py")
        # Accompanying STEP sheets belong in a reference picture, outside a solid's mesh.
        mode = "step-reference" if kind == "step" and include_surfaces else kind
        job = [str(script), str(copy), mode, str(root / "corners"), str(root / "answer")]
        _run_in_python(job, root, MODEL_SECONDS)
        try:
            said = understood(box.left(root / "answer"))
            low, high = ([float(one) for one in said[name]] for name in ("low", "high"))
            corners = np.frombuffer(box.left(root / "corners"), dtype="<f4").reshape(-1, 3, 3) if said["drawn"] else None
            if len(low) != 3 or len(high) != 3 or (corners is not None and not np.isfinite(corners).all()):
                raise ValueError
            return Shape(low, high, int(said["triangles"]), corners, str(said["says"])[:200])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise Unreadable("No shape could be read from it. It may be damaged, or not what its name says.") from exc


def page(file: Path, number: int) -> Page:
    with _job(file, "pdf") as (root, copy):
        if BY_PYTHON:
            return _page_by_python(root, copy, number)
        script, words, picture = shutil.copy(SCRIPTS / "pdf.js", root / "pdf.js"), root / "words.txt", root / "page.jpg"
        said = _run([*_apples(OSASCRIPT, root), "-l", "JavaScript", str(script), str(copy), str(number), str(words), str(picture)], root, PAGE_SECONDS).strip()
        if said == "locked":
            raise Unreadable("This PDF is locked with a password.")
        if not said.isdigit():
            raise Unreadable("This PDF could not be read. It may be damaged.")
        text = _left(words).decode("utf-8", "replace")
        seen = None
        with contextlib.suppress(OSError, NotAPhoto):
            seen = only_the_picture(_left(picture), "image/jpeg")
        return Page(text, seen, int(said))


def photo(file: Path, kind: str) -> tuple[str, bytes]:
    """A new picture of the same, small enough for an AI, without place, time and camera: its type and its bytes."""

    if BY_PYTHON and kind == "heic":  # Windows' own reader doesn't start in the box, and what is inside HEIC is under patents
        where = "here" if hosted.on() else "on Windows" if box.WINDOWS else "on Linux"  # a server is a Linux, and the visitor's computer is something else
        raise Unreadable(f"An iPhone’s HEIC pictures can’t be read {where} for now. Save it as a JPEG and add that one.")
    with _job(file, kind) as (root, copy):
        if BY_PYTHON:
            return _photo_by_python(root, copy, kind)
        sips = _apples(SIPS, root, _HEIC if kind == "heic" else "")
        asked = _run([*sips, "-g", "pixelWidth", "-g", "pixelHeight", str(copy)], root, PICTURE_SECONDS)
        sides = [int(one) for one in re.findall(r"pixel(?:Width|Height): (\d+)", asked)]
        if len(sides) != 2 or min(sides) < 1:
            raise Unreadable("This picture could not be read. It may be damaged.")
        # Always by at least one point: without a change of size sips hands the work to the graphics chip, which the box
        # doesn't let it reach, and the picture stays empty.
        side = str(max(1, min(max(sides) - 1, PICTURE_SIDE)))
        for media_type, how in (("image/png", ["png"]), ("image/jpeg", ["jpeg", "-s", "formatOptions", "85"])):
            if media_type == "image/png" and kind != "png":  # a drawing keeps its sharp lines, a photo would only grow
                continue
            made = root / f"made.{how[0]}"
            _run([*sips, "-Z", side, "-s", "format", *how, str(copy), "--out", str(made)], root, PICTURE_SECONDS)
            if kind == "heic" and _is_black(made, root):
                raise Unreadable("This Mac could not unpack the picture. Save it as a JPEG and add that one.")
            with contextlib.suppress(OSError, NotAPhoto):
                picture = only_the_picture(_left(made), media_type)
                if len(picture) <= PICTURE_BYTES:
                    return media_type, picture
        raise Unreadable("This picture could not be read. It may be damaged.")


def _page_by_python(root: Path, copy: Path, number: int) -> Page:
    script, words, picture, answer = shutil.copy(SCRIPTS / "pdf.py", root / "pdf.py"), root / "words.txt", root / "page.jpg", root / "answer"
    _run_in_python([str(script), str(copy), str(number), str(words), str(picture), str(answer)], root, PAGE_SECONDS)
    said = _left(answer).decode("utf-8", "replace")
    if said == "locked":
        raise Unreadable("This PDF is locked with a password.")
    if not said.isdigit():
        raise Unreadable("This PDF could not be read. It may be damaged.")
    seen = None
    with contextlib.suppress(NotAPhoto):
        seen = only_the_picture(_left(picture), "image/jpeg")
    return Page(_left(words).decode("utf-8", "replace"), seen, int(said))


def _photo_by_python(root: Path, copy: Path, kind: str) -> tuple[str, bytes]:
    script = shutil.copy(SCRIPTS / "photo.py", root / "photo.py")
    _run_in_python([str(script), str(copy), kind, str(PICTURE_SIDE), str(root)], root, PICTURE_SECONDS)
    for media_type in ("image/png", "image/jpeg"):
        with contextlib.suppress(NotAPhoto):
            picture = only_the_picture(_left(root / f"made.{media_type.removeprefix('image/')}"), media_type)
            if len(picture) <= PICTURE_BYTES:
                return media_type, picture
    raise Unreadable("This picture could not be read. It may be damaged.")


def _left(file: Path) -> bytes:
    """What the box left there, or nothing."""

    try:
        return box.left(file)
    except OSError:
        return b""


def _is_black(picture: Path, root: Path) -> bool:
    """Whether nothing came of it. A new macOS may name its service another way, and nobody would notice otherwise."""

    small = root / "small.bmp"
    _run([*_apples(SIPS, root), "-z", "16", "16", "-s", "format", "bmp", str(picture), "--out", str(small)], root, PICTURE_SECONDS)
    with contextlib.suppress(OSError):
        content = box.left(small)
        return max(content[int.from_bytes(content[10:14], "little") :][: 16 * 16 * 3], default=0) < 8
    return True


@contextlib.contextmanager
def _job(file: Path | bytes, ending: str, can: bool | None = None) -> Iterator[tuple[Path, Path]]:
    """A folder for this one file, deleted afterwards. The box sees the copy in it, and not where the file really lies."""

    if not (can_read() if can is None else can):
        raise Unreadable("Files of this kind can only be read on a Mac, on Windows and on Linux for now.")
    with _ONE_BY_ONE, tempfile.TemporaryDirectory(prefix="open-maker-", ignore_cleanup_errors=box.WINDOWS) as folder:
        root = Path(folder).resolve()
        copy = root / f"file.{ending}"
        if isinstance(file, bytes):
            copy.write_bytes(file)
        else:
            shutil.copyfile(file, copy)
        yield root, copy


def _apples(program: str, root: Path, more: str = "") -> list[str]:
    """A program of macOS in its box: it reads the system's libraries and its one folder, writes only there, and has no network."""

    readable = sorted({*box._SYSTEM, "/usr/share", "/Library/ColorSync", str(root)})
    above = {"/", "/System/Volumes/Data"}.union(*(box._on_the_way(path) for path in (*readable, program)))  # JavaScript asks for the second one, and only whether it is there

    def paths(kind: str, which: set[str] | list[str] | tuple[str, ...]) -> str:
        return " ".join(f"({kind} {box._quoted(path)})" for path in sorted(which))

    rules = "\n".join(
        (
            "(version 1)",
            "(deny default)",
            "(allow sysctl-read)",
            "(allow process-info* (target self))",
            "(allow signal (target self))",
            f"(allow process-exec {paths('literal', {program})})",
            f"(allow file-read* file-test-existence file-map-executable {paths('subpath', readable)})",
            f"(allow file-read* file-test-existence {paths('literal', {program, '/', *box._DEVICES})})",
            f"(allow file-read-metadata file-test-existence {paths('literal', above)})",
            f"(allow file-write* (subpath {box._quoted(str(root))}))",
            '(allow file-write-data (literal "/dev/null"))',
            *([more] if more else []),
        )
    )
    return [str(box.SANDBOX), "-p", rules, program]


def _limits() -> None:
    box._limits()
    if not box.LINUX:  # there each thread counts, and numpy needs some. The filter of its box refuses to start anything
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))  # it starts nothing, and can't change that


def _run(command: list[str], root: Path, seconds: float) -> str:
    """What the program printed. How it ended doesn't matter: whoever asked looks at what it left."""

    with (root / "said").open("w+b") as said:
        process = subprocess.Popen(command, cwd=root, env=box._environment(root), stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.DEVNULL, preexec_fn=_limits, start_new_session=True)
        until = time.monotonic() + seconds
        try:
            while process.poll() is None:
                if time.monotonic() > until:
                    raise Unreadable("Reading it took too long.")
                if box.memory_of(process.pid) > box.MEMORY_BYTES:
                    raise Unreadable("It is too large to read.")
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(0.1)
        finally:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        said.seek(0)
        return said.read(100_000).decode("utf-8", "replace")


def _run_in_python(job: list[str], root: Path, seconds: float) -> None:
    if box.WINDOWS:
        _run_on_windows(job, root, seconds)
    else:
        _run(box.locked(root, job), root, seconds)


def _run_on_windows(job: list[str], root: Path, seconds: float) -> None:
    try:
        process = box.walls.Locked([*box.walls.python(), *job], root, box.MEMORY_BYTES, seconds * 2)
    except OSError as exc:
        raise Unreadable("Windows did not start the locked box, so nothing was read.") from exc
    try:
        process.wait(seconds)
        if process.too_much():
            raise Unreadable("It is too large to read.")
    except subprocess.TimeoutExpired:
        raise Unreadable("Reading it took too long.") from None
    finally:
        process.close()

