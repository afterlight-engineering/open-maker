"""Reads files that come from outside, each in a locked box of its own.

A photo, a PDF or a 3D file was made by somebody else, and what reads it can have a hole. So nothing of it is read in
Open Maker itself. What comes out of the box is plain: corners in millimetres, words, or a picture made anew.

* 3D files are read by ``box_reading/model.py``, in the same kind of box as a design's program (:mod:`box`)
* a PDF by the Mac's own library, one page at a time, through ``box_reading/pdf.js``
* a photo by ``sips``, which belongs to macOS

The last two are programs of Apple. Their box is narrower: no Python, and nothing of Open Maker but the one script.
Windows has nothing like them that works in a box. There ``box_reading/pdf.py`` and ``box_reading/photo.py`` do the same with
libraries of others, in the box that 3D files are read in, too.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

import numpy as np

from ..words import understood
from . import box
from .errors import MakerError
from .photo import NotAPhoto, only_the_picture

if not box.WINDOWS:
    import resource

SCRIPTS = Path(__file__).resolve().parents[1] / "box_reading"
SIPS, OSASCRIPT = "/usr/bin/sips", "/usr/bin/osascript"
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

    return sys.platform in ("darwin", "win32") and box.why_not() is None


def model(file: Path, kind: str) -> Shape:
    """The outer sizes of an STL, 3MF, OBJ or STEP file, and its triangles."""

    with _job(file, kind, box.why_not() is None) as (root, copy):
        script = shutil.copy(SCRIPTS / "model.py", root / "model.py")
        job = [str(script), str(copy), kind, str(root / "corners"), str(root / "answer")]
        if box.WINDOWS:
            _run_on_windows(job, root, MODEL_SECONDS)
        else:
            _run([*box._python(), *job], box.profile(root), root, MODEL_SECONDS)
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
        script, words, picture = shutil.copy(SCRIPTS / "pdf.js", root / "pdf.js"), root / "words.txt", root / "page.jpg"
        if box.WINDOWS:
            return _page_on_windows(root, copy, number)
        said = _run([OSASCRIPT, "-l", "JavaScript", str(script), str(copy), str(number), str(words), str(picture)], _apples(OSASCRIPT, root), root, PAGE_SECONDS).strip()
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

    if box.WINDOWS and kind == "heic":  # its own reader doesn't start in the box, and what is inside HEIC is under patents
        raise Unreadable("An iPhone’s HEIC pictures can’t be read on Windows for now. Save it as a JPEG and add that one.")
    with _job(file, kind) as (root, copy):
        if box.WINDOWS:
            return _photo_on_windows(root, copy, kind)
        locked = _apples(SIPS, root) + (f"\n{_HEIC}" if kind == "heic" else "")
        asked = _run([SIPS, "-g", "pixelWidth", "-g", "pixelHeight", str(copy)], locked, root, PICTURE_SECONDS)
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
            _run([SIPS, "-Z", side, "-s", "format", *how, str(copy), "--out", str(made)], locked, root, PICTURE_SECONDS)
            if kind == "heic" and _is_black(made, root):
                raise Unreadable("This Mac could not unpack the picture. Save it as a JPEG and add that one.")
            with contextlib.suppress(OSError, NotAPhoto):
                picture = only_the_picture(_left(made), media_type)
                if len(picture) <= PICTURE_BYTES:
                    return media_type, picture
        raise Unreadable("This picture could not be read. It may be damaged.")


def grey(file: Path, kind: str, columns: int, rows: int, aspect: float) -> np.ndarray:
    """How bright a photo is, as ``rows`` by ``columns`` numbers from 0 (black) to 1 (white), the top row first.

    The middle of the photo is taken, as wide as ``aspect`` (width by height) says. A turned photo is turned first. The box
    only makes the photo smaller and writes it as a BMP, a plain list of pixels, which is read here without any library.
    """

    if not (0 < columns <= GREY_MOST and 0 < rows <= GREY_MOST and 0.05 < aspect < 20):
        raise Unreadable("A grid of that size can’t be made from a photo.")
    # Large enough that the middle covers the grid, whichever way the camera turned it. sips turns it after this.
    pixels = _grey_pixels(file, kind, 2 * max(columns, rows), lambda sides: max(_long_side(width, height, columns, rows, aspect) for width, height in (sides, sides[::-1])))
    return _middle(pixels, columns, rows, aspect)


def whole_grey(file: Path, kind: str, longest: int = PICTURE_SIDE) -> np.ndarray:
    """How bright all of a photo is, its longer side at most ``longest`` pixels, turned as the camera said: to be framed later
    without reading the photo again (``lithophanes.py``)."""

    if not 1 < longest <= 4 * GREY_MOST:
        raise Unreadable("A grid of that size can’t be made from a photo.")
    return _grey_pixels(file, kind, longest, lambda _sides: longest)


def _grey_pixels(file: Path, kind: str, on_windows: int, wanted: Callable[[list[int]], int]) -> np.ndarray:
    if box.WINDOWS and kind == "heic":
        raise Unreadable("An iPhone’s HEIC pictures can’t be read on Windows for now. Save it as a JPEG and add that one.")
    with _job(file, kind) as (root, copy):
        if box.WINDOWS:
            script = shutil.copy(SCRIPTS / "photo.py", root / "photo.py")
            _run_on_windows([str(script), str(copy), kind, str(on_windows), str(root), "bmp"], root, PICTURE_SECONDS)
        else:
            locked = _apples(SIPS, root) + (f"\n{_HEIC}" if kind == "heic" else "")
            asked = _run([SIPS, "-g", "pixelWidth", "-g", "pixelHeight", str(copy)], locked, root, PICTURE_SECONDS)
            sides = [int(one) for one in re.findall(r"pixel(?:Width|Height): (\d+)", asked)]
            if len(sides) != 2 or min(sides) < 1:
                raise Unreadable("This picture could not be read. It may be damaged.")
            side = str(max(1, min(max(sides) - 1, wanted(sides), GREY_MOST * 4)))  # always a change of size: see photo()
            _run([SIPS, "-Z", side, "-s", "format", "bmp", str(copy), "--out", str(root / "made.bmp")], locked, root, PICTURE_SECONDS)
        pixels = _bmp(_left(root / "made.bmp"))
    if pixels is None:
        raise Unreadable("This picture could not be read. It may be damaged.")
    return pixels


GREY_MOST = 2000  # columns or rows: a lithophane of 600 mm at 0.3 mm


def _long_side(width: int, height: int, columns: int, rows: int, aspect: float) -> int:
    crop_width, crop_height = (height * aspect, height) if width / height > aspect else (width, width / aspect)
    return int(max(width, height) * max(columns / crop_width, rows / crop_height)) + 2


def _bmp(content: bytes) -> np.ndarray | None:
    """The brightness of an uncompressed BMP of 24 or 32 bits, the top row first, or None when it isn't one."""

    if len(content) < 54 or content[:2] != b"BM":
        return None
    start, width, height = int.from_bytes(content[10:14], "little"), int.from_bytes(content[18:22], "little", signed=True), int.from_bytes(content[22:26], "little", signed=True)
    bits, packed = int.from_bytes(content[28:30], "little"), int.from_bytes(content[30:34], "little")
    if bits not in (24, 32) or packed not in (0, 3) or not 0 < width <= 4 * GREY_MOST or not 0 < abs(height) <= 4 * GREY_MOST:
        return None
    stride = (bits * width + 31) // 32 * 4
    if start < 54 or start + stride * abs(height) > len(content):
        return None
    rows = np.frombuffer(content, np.uint8, stride * abs(height), start).reshape(abs(height), stride)[:, : width * bits // 8]
    blue, green, red = (rows.reshape(abs(height), width, bits // 8)[..., channel].astype(np.float64) for channel in range(3))
    seen = (red * 0.299 + green * 0.587 + blue * 0.114) / 255  # as Pillow and most programs make grey of colour
    return seen if height < 0 else seen[::-1]


def _middle(pixels: np.ndarray, columns: int, rows: int, aspect: float) -> np.ndarray:
    """The middle of the picture, as wide as ``aspect`` says, sampled at ``columns`` by ``rows`` points between its edges."""

    height, width = pixels.shape
    crop_width, crop_height = (height * aspect, height) if width / height > aspect else (width, width / aspect)
    # Pixel centres lie at half a pixel; the outermost points of the grid sit on the edges of the middle.
    across = (width - crop_width) / 2 + np.linspace(0, crop_width, columns) - 0.5
    down = (height - crop_height) / 2 + np.linspace(0, crop_height, rows) - 0.5
    x, y = np.clip(across, 0, width - 1), np.clip(down, 0, height - 1)
    left, top = np.minimum(x.astype(int), width - 2 if width > 1 else 0), np.minimum(y.astype(int), height - 2 if height > 1 else 0)
    right, bottom = np.minimum(left + 1, width - 1), np.minimum(top + 1, height - 1)
    dx, dy = (x - left)[None, :], (y - top)[:, None]
    upper = pixels[top][:, left] * (1 - dx) + pixels[top][:, right] * dx
    lower = pixels[bottom][:, left] * (1 - dx) + pixels[bottom][:, right] * dx
    return np.clip(upper * (1 - dy) + lower * dy, 0, 1)


def _page_on_windows(root: Path, copy: Path, number: int) -> Page:
    script, words, picture, answer = shutil.copy(SCRIPTS / "pdf.py", root / "pdf.py"), root / "words.txt", root / "page.jpg", root / "answer"
    _run_on_windows([str(script), str(copy), str(number), str(words), str(picture), str(answer)], root, PAGE_SECONDS)
    said = _left(answer).decode("utf-8", "replace")
    if said == "locked":
        raise Unreadable("This PDF is locked with a password.")
    if not said.isdigit():
        raise Unreadable("This PDF could not be read. It may be damaged.")
    seen = None
    with contextlib.suppress(NotAPhoto):
        seen = only_the_picture(_left(picture), "image/jpeg")
    return Page(_left(words).decode("utf-8", "replace"), seen, int(said))


def _photo_on_windows(root: Path, copy: Path, kind: str) -> tuple[str, bytes]:
    script = shutil.copy(SCRIPTS / "photo.py", root / "photo.py")
    _run_on_windows([str(script), str(copy), kind, str(PICTURE_SIDE), str(root)], root, PICTURE_SECONDS)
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
    _run([SIPS, "-z", "16", "16", "-s", "format", "bmp", str(picture), "--out", str(small)], _apples(SIPS, root), root, PICTURE_SECONDS)
    with contextlib.suppress(OSError):
        content = box.left(small)
        return max(content[int.from_bytes(content[10:14], "little") :][: 16 * 16 * 3], default=0) < 8
    return True


@contextlib.contextmanager
def _job(file: Path, ending: str, can: bool | None = None) -> Iterator[tuple[Path, Path]]:
    """A folder for this one file, deleted afterwards. The box sees the copy in it, and not where the file really lies."""

    if not (can_read() if can is None else can):
        raise Unreadable("Files of this kind can only be read on a Mac or on Windows for now.")
    with _ONE_BY_ONE, tempfile.TemporaryDirectory(prefix="open-maker-", ignore_cleanup_errors=box.WINDOWS) as folder:
        root = Path(folder).resolve()
        copy = root / f"file.{ending}"
        shutil.copyfile(file, copy)
        yield root, copy


def _apples(program: str, root: Path) -> str:
    """The box for a program of macOS: it reads the system's libraries and its one folder, writes only there, and has no network."""

    readable = sorted({*box._SYSTEM, "/usr/share", "/Library/ColorSync", str(root)})
    above = {"/", "/System/Volumes/Data"}.union(*(box._on_the_way(path) for path in (*readable, program)))  # JavaScript asks for the second one, and only whether it is there

    def paths(kind: str, which: set[str] | list[str] | tuple[str, ...]) -> str:
        return " ".join(f"({kind} {box._quoted(path)})" for path in sorted(which))

    return "\n".join(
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
        )
    )


def _limits() -> None:
    box._limits()
    _soft, hard = resource.getrlimit(resource.RLIMIT_NPROC)
    resource.setrlimit(resource.RLIMIT_NPROC, (0, hard))  # it starts nothing


def _run(command: list[str], profile: str, root: Path, seconds: float) -> str:
    """What the program printed. How it ended doesn't matter: whoever asked looks at what it left."""

    with (root / "said").open("w+b") as said:
        process = subprocess.Popen([str(box.SANDBOX), "-p", profile, *command], cwd=root, env=box._environment(root), stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.DEVNULL, preexec_fn=_limits, start_new_session=True)
        until = time.monotonic() + seconds
        try:
            while process.poll() is None:
                if time.monotonic() > until:
                    raise Unreadable("Reading it took too long.")
                if _memory(process.pid) > box.MEMORY_BYTES:
                    raise Unreadable("It is too large to read.")
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(0.1)
        finally:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        said.seek(0)
        return said.read(100_000).decode("utf-8", "replace")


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


def _memory(process: int) -> int:
    try:
        shown = subprocess.run(["/bin/ps", "-o", "rss=", "-p", str(process)], capture_output=True, text=True, timeout=1, check=False)
        return int(shown.stdout.strip() or 0) * 1024
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0
