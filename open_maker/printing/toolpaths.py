"""Read the movements from a sliced plate. The G-code is only read as data."""

from __future__ import annotations

import math
import re
import threading
import zlib
from collections import deque
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from io import BytesIO
from typing import IO, NamedTuple, NotRequired, TypedDict
from zipfile import BadZipFile, ZipFile

from ..engine.errors import MakerError

MAX_BYTES = 256 * 1024 * 1024
MAX_LINE = 1024 * 1024
# A single G2/G3 move can draw hundreds of short segments. Allow the full
# overview up to 48 MB of instance matrices, while bounding layer seeks separately.
MAX_SEGMENTS = 750_000
MAX_LAYER_SEGMENTS = 250_000
MAX_LAYERS = 5_000
MAX_ROLES = 128  # The viewer allocates one buffer and an offset per layer for each role.
PLATE = re.compile(r"Metadata/plate_[1-9][0-9]*\.gcode")
WORD = re.compile(r"([XYZEFIJP])([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))")
MOTION = re.compile(r"^(G[0123]|G92)(?=[ \tXYZEFIJP]|$)")
BOUNDS = 10_000


class Layer(TypedDict):
    height: float
    paths: dict[str, list[float]]
    widths: NotRequired[dict[str, list[float]]]
    moves: list[tuple[str, int]]


type Point = tuple[float, float, float]


def _unsupported() -> MakerError:
    return MakerError(422, "preview_format", "This slicer file doesn’t have a supported single-plate layer preview.")


def _size() -> MakerError:
    return MakerError(422, "preview_size", "This sliced file is too large to preview here.")


type Command = tuple[int, int, str]


class Ending(TypedDict):
    count: int
    moves: list[Command]


class Stack(TypedDict):
    layers: list[Layer]
    stride: NotRequired[int]
    commands: NotRequired[list[Command]]
    endings: NotRequired[list[Ending]]


class Start(NamedTuple):
    offset: int
    line: int
    xyz: Point
    e: float
    relative: bool
    relative_e: bool
    width: float


@contextmanager
def plate(data: bytes, name: str, most: int = 0) -> Iterator[tuple[IO[bytes], int]]:
    """``most``: for who doesn't draw all of it, a file may be larger."""

    most = most or MAX_BYTES
    try:
        if len(data) > most:
            raise _size()
        if name.lower().endswith(".3mf"):
            with ZipFile(BytesIO(data)) as archive:
                plates = [member for member in archive.infolist() if PLATE.fullmatch(member.filename)]
                if len(plates) != 1 or not plates[0].file_size:
                    raise _unsupported()
                if plates[0].file_size > most:
                    raise _size()
                with archive.open(plates[0]) as handle:
                    yield handle, plates[0].file_size
        elif name.lower().endswith(".gcode"):
            with BytesIO(data) as stream:
                yield stream, len(data)
        else:
            raise _unsupported()
    except MakerError:
        raise
    except (OSError, ValueError, BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        raise _unsupported() from exc


class Preview:
    """Keep only the last job's layer offsets and machine state. Paths stay in the browser."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.last: str | None = None
        self.starts: list[Start] = []

    def read(self, data: bytes, name: str, job: str, layer: str | None = None) -> Stack:
        with self.lock, plate(data, name) as (handle, _):
            if layer is not None and not re.fullmatch(r"[1-9][0-9]{0,3}", layer):
                raise _unsupported()
            if layer is None or job != self.last:
                plot = Plot()
                endings: list[Ending] = []
                _draw(handle, plot, endings=endings if layer is None else None)
                if not plot.has_extrusion:
                    raise _unsupported()
                self.last, self.starts = job, plot.starts
                if layer is None:
                    result: Stack = {"layers": plot.layers, "endings": endings}
                    if plot.stride > 1:
                        result["stride"] = plot.stride
                    return result
            number = int(layer)
            if not 1 <= number <= len(self.starts):
                raise _unsupported()
            start = self.starts[number - 1]
            handle.seek(start.offset)
            detail = Plot(start.xyz, start.e, start.relative, start.relative_e, start.width)
            commands = _draw(handle, detail, first_line=start.line)
            return {"layers": detail.layers, "commands": commands}


def _arc(a: Point, b: Point, words: dict[str, float], clockwise: bool) -> Iterable[Point]:
    cx, cy = a[0] + words.get("I", 0), a[1] + words.get("J", 0)
    radius = math.hypot(a[0] - cx, a[1] - cy)
    turns = words.get("P", 1)
    if not radius or not 1 <= turns <= 10 or abs(radius - math.hypot(b[0] - cx, b[1] - cy)) > 0.1:
        raise _unsupported()
    start = math.atan2(a[1] - cy, a[0] - cx)
    end = math.atan2(b[1] - cy, b[0] - cx)
    direction = -1 if clockwise else 1
    sweep = (direction * (end - start)) % math.tau or math.tau
    sweep += (turns - 1) * math.tau
    steps = max(2, min(360, math.ceil(sweep / (math.pi / 36))))
    for step in range(1, steps):
        fraction = step / steps
        angle = start + direction * sweep * fraction
        yield (cx + radius * math.cos(angle), cy + radius * math.sin(angle), a[2] + (b[2] - a[2]) * fraction)
    yield b


@dataclass
class Plot:
    xyz: Point = (0, 0, 0)
    e: float = 0
    relative: bool = False
    relative_e: bool = False
    width: float = 0
    role: str = "Extrusion"
    layer: Layer | None = None
    layers: list[Layer] = field(default_factory=list)
    segments: int = 0
    layer_segments: int = 0
    has_extrusion: bool = False
    roles: set[str] = field(default_factory=set)
    starts: list[Start] = field(default_factory=list)
    stride: int = 1

    def omit(self, layer: Layer) -> None:
        self.segments -= sum(len(path) // 6 for path in layer["paths"].values())
        layer["paths"].clear()
        layer.pop("widths", None)
        layer["moves"].clear()

    def make_room(self) -> None:
        # Thin the overview by whole layers. Never shorten or join individual paths.
        while self.segments >= MAX_SEGMENTS:
            if self.stride >= len(self.layers):
                raise _size()
            for index in range(self.stride - 1, len(self.layers) - 1, self.stride * 2):
                self.omit(self.layers[index])
            self.stride *= 2

    def height(self, text: str, offset: int, line: int) -> None:
        height = float(text)
        if not 0 < height <= BOUNDS:
            raise _unsupported()
        if len(self.layers) == MAX_LAYERS:
            raise _size()
        if self.layer and len(self.layers) % self.stride:
            self.omit(self.layer)
        self.starts.append(Start(offset, line, self.xyz, self.e, self.relative, self.relative_e, self.width))
        self.layer_segments = 0
        self.role = "Extrusion"
        self.layer = {"height": height, "paths": {}, "moves": []}
        self.layers.append(self.layer)

    def move(self, command: str, words: dict[str, float]) -> int:
        x, y, z = self.xyz
        relative = command != "G92" and self.relative
        end = (
            words.get("X", 0) + x if relative else words.get("X", x),
            words.get("Y", 0) + y if relative else words.get("Y", y),
            words.get("Z", 0) + z if relative else words.get("Z", z),
        )
        if any(abs(coordinate) > BOUNDS for coordinate in end):
            raise _unsupported()
        start, self.xyz = self.xyz, end
        extrusion = 0.0
        if "E" in words:
            extrusion = words["E"] if self.relative_e else words["E"] - self.e
            self.e = self.e + words["E"] if command != "G92" and self.relative_e else words["E"]
        if self.layer is None or command == "G92":
            return 0
        arc = command in ("G2", "G3")
        if not arc and start[:2] == end[:2]:
            return 0
        role = self.role if extrusion > 0 else "Travel"
        self.has_extrusion |= extrusion > 0
        if role not in self.layer["paths"]:
            self.roles.add(role)
            if len(self.roles) > MAX_ROLES:
                raise _size()
        points = _arc(start, end, words, command == "G2") if arc else (end,)
        path = self.layer["paths"].setdefault(role, [])
        count = 0
        for point in points:
            if self.layer_segments == MAX_LAYER_SEGMENTS:
                raise _size()
            self.layer_segments += 1
            if self.segments == MAX_SEGMENTS:
                self.make_room()
            path.extend(round(value, 4) for value in (*start, *point))
            count += 1
            self.segments += 1
            start = point
        if extrusion > 0 and (self.width or "widths" in self.layer):
            widths = self.layer.setdefault("widths", {})
            if role not in widths:
                widths[role] = [0.0] * (len(path) // 6 - count)
            widths[role].extend([self.width] * count)
        moves = self.layer["moves"]
        if moves and moves[-1][0] == role:
            moves[-1] = (role, moves[-1][1] + count)
        else:
            moves.append((role, count))
        return count


def _draw(handle: IO[bytes], plot: Plot, *, first_line: int | None = None, endings: list[Ending] | None = None) -> list[Command]:
    # Keep the last visible moves even for layers omitted from the overview.
    # Halving the window for large jobs bounds the index to 24,000 commands.
    commands: list[Command] = []
    window = 24
    tail: deque[Command] = deque(maxlen=window)
    moves = segments = 0

    def finish_layer() -> None:
        nonlocal tail, window
        if endings is None or not plot.layer:
            return
        if len(endings) * window >= 24_000:
            window //= 2
            for entry in endings:
                entry["moves"] = entry["moves"][-window:]
            tail = deque(tail, maxlen=window)
        endings.append({"count": moves, "moves": list(tail)})
        tail.clear()

    line = (first_line or 1) - 1
    offset = 0
    while raw := handle.readline(MAX_LINE + 1):
        line += 1
        start = offset
        offset += len(raw)
        if len(raw) > MAX_LINE or offset > MAX_BYTES:
            raise _size()
        move, _, comment = raw.decode("utf-8").partition(";")
        move, comment = move.strip(), comment.strip()
        if comment == "MACHINE_END_GCODE_START":
            break
        key, separator, value = comment.partition(":")
        if separator and key in ("Z_HEIGHT", "Z"):
            if first_line and plot.layer:
                break
            finish_layer()
            moves = segments = 0
            plot.height(value, start, line)
        elif separator and key in ("LINE_WIDTH", "WIDTH"):
            width = float(value) if re.fullmatch(r" *[0-9]{0,2}\.[0-9]+| *[0-9]{1,2}", value) else 0
            plot.width = width if 0 < width <= 10 else 0
        elif separator and key in ("FEATURE", "TYPE"):
            role = value.strip()
            if 0 < len(role) <= 48 and role.isprintable():
                plot.role = "Extrusion" if role in ("Custom", "Travel") else role
        if move in ("G90", "G91"):
            plot.relative = plot.relative_e = move == "G91"
        elif move in ("M82", "M83"):
            plot.relative_e = move == "M83"
        elif move == "G20":
            raise _unsupported()
        elif found := MOTION.match(move):
            words = {key: float(value) for key, value in WORD.findall(move[found.end():])}
            if any(abs(value) > 1_000_000 for value in words.values()):
                raise _unsupported()
            # plot.segments can fall as older paths are sampled. Count each arc
            # locally so its source line still matches the full layer.
            count = plot.move(found[1], words)
            if count and (first_line or endings is not None):
                moves += 1
                segments += count
                command = move if len(move) <= 128 and move.isascii() and move.isprintable() else "Command unavailable"
                if first_line:
                    commands.append((segments, line, command))
                else:
                    tail.append((segments, line, command))
    finish_layer()
    return commands
