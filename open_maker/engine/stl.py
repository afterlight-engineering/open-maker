"""Reading and writing STL files, and nothing else about them."""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable
from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

Triangle = tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    tuple[float, float, float],
]
# The topology validator is the authority for the distance below which vertices
# are treated as the same point.  Geometry producers import this value instead
# of carrying a second literal that can drift away from the validator.
DEFAULT_WELD_MM = 1e-3
VERTEX_GRID_DECIMALS = 5  # the final drawing snaps to a 1e-5 mm grid


def _records(data: bytes) -> np.ndarray | None:
    if len(data) < 84:
        return None
    triangle_count = struct.unpack_from("<I", data, 80)[0]
    expected_size = 84 + triangle_count * 50
    if expected_size != len(data):
        return None
    import numpy as np  # only here: most of what imports this file reads no shape

    records = np.frombuffer(data, dtype=[("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("more", "<u2")], count=triangle_count, offset=84)
    if not np.isfinite(records["corners"]).all():
        raise ValueError("A corner in the STL lies nowhere")
    return records


def snapped_binary_stl(data: bytes, header: bytes) -> bytes | None:
    """Make our own binary file from just the corners, before building the list of triangles."""

    records = _records(data)
    if records is None:
        return None
    import numpy as np

    payload = bytearray(len(data))  # discard the job's header, normals and attributes
    payload[:80] = header[:80].ljust(80, b"\0")
    struct.pack_into("<I", payload, 80, len(records))
    output = np.frombuffer(payload, dtype=records.dtype, offset=84)["corners"]
    # Scale float32 coordinates in float64. The 24 significant bits times 100000
    # fit exactly, so even half-grid ties round as in Python. Bound scratch memory.
    for first in range(0, len(records), 32768):
        block = slice(first, first + 32768)
        points = records["corners"][block].astype(np.float64)
        np.round(points, VERTEX_GRID_DECIMALS, out=points)
        output[block] = points + 0.0
    return bytes(payload)


def _read_binary_stl(data: bytes) -> list[Triangle] | None:
    records = _records(data)
    if records is None:
        return None

    # Adjacent faces usually share two corners. Compare the original bits so even
    # signed zeros stay distinct. Unpack all three keys in a single C-level pass.
    points: dict[bytes, tuple[float, float, float]] = {}

    def vertex(key: bytes) -> tuple[float, float, float]:
        point = points.get(key)
        if point is None:
            if len(points) >= 262_144:  # bound scratch space even for disconnected faces
                points.clear()
            point = points[key] = struct.unpack("<fff", key)
        return point

    return [(vertex(a), vertex(b), vertex(c)) for a, b, c in struct.iter_unpack("<12x12s12s12s2x", memoryview(data)[84:])]


def binary_corners(data: bytes) -> np.ndarray:
    """A read-only view of the same float32 triples the binary reader returns."""
    records = _records(data)
    if records is None:
        raise ValueError("Not a complete binary STL")
    return records["corners"]


def _read_ascii_stl(data: bytes) -> list[Triangle]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("STL must be valid ASCII text or standard binary STL") from exc

    content = [
        (line_number, line.strip())
        for line_number, line in enumerate(text.splitlines(), start=1)
        if line.strip()
    ]
    if not content:
        raise ValueError("STL must be valid ASCII text or standard binary STL")

    def keyword_and_tail(line: str) -> tuple[str, str]:
        parts = line.split(maxsplit=1)
        return parts[0].lower(), parts[1].strip() if len(parts) == 2 else ""

    def parse_vertex(stripped: str, line_number: int) -> tuple[float, float, float]:
        parts = stripped.split()
        if len(parts) != 4 or parts[0].lower() != "vertex":
            raise ValueError(f"Invalid vertex line in ASCII STL at line {line_number}")
        try:
            vertex = tuple(float(value) for value in parts[1:])
        except ValueError as exc:
            raise ValueError(f"Invalid vertex coordinates in ASCII STL at line {line_number}") from exc
        if not all(math.isfinite(value) for value in vertex):
            raise ValueError(f"Invalid vertex coordinates in ASCII STL at line {line_number}")
        return vertex

    first_line_number, first_content = content[0]
    first_keyword, solid_name = keyword_and_tail(first_content)
    if first_keyword != "solid":
        raise ValueError("STL must be valid ASCII text or standard binary STL")

    triangles: list[Triangle] = []
    index = 1
    while index < len(content):
        line_number, stripped = content[index]
        keyword, tail = keyword_and_tail(stripped)

        if keyword == "endsolid":
            if tail != solid_name:
                raise ValueError(
                    f"ASCII STL endsolid name does not match solid name at line {line_number}"
                )
            index += 1
            if index != len(content):
                trailing_line = content[index][0]
                raise ValueError(
                    f"ASCII STL contains content after endsolid at line {trailing_line}"
                )
            if not triangles:
                raise ValueError("STL does not contain any triangles")
            return triangles

        # Keep coordinate diagnostics precise even when a vertex is structurally
        # misplaced. A well-formed vertex outside a facet is still refused; it is
        # never accumulated into an invented triangle.
        if keyword == "vertex":
            parse_vertex(stripped, line_number)
            raise ValueError(
                "ASCII STL ended before a triangle was completed: vertex records "
                f"must appear inside a facet outer loop (line {line_number})"
            )

        facet_parts = stripped.split()
        if (
            len(facet_parts) != 5
            or facet_parts[0].lower() != "facet"
            or facet_parts[1].lower() != "normal"
        ):
            raise ValueError(
                f"Expected 'facet normal x y z' in ASCII STL at line {line_number}"
            )
        try:
            normal = tuple(float(value) for value in facet_parts[2:])
        except ValueError as exc:
            raise ValueError(
                f"Invalid facet normal in ASCII STL at line {line_number}"
            ) from exc
        if not all(math.isfinite(value) for value in normal):
            raise ValueError(f"Invalid facet normal in ASCII STL at line {line_number}")

        index += 1
        if index >= len(content):
            raise ValueError("ASCII STL ended before a facet outer loop was completed")
        loop_line_number, loop_line = content[index]
        if [part.lower() for part in loop_line.split()] != ["outer", "loop"]:
            raise ValueError(
                f"Expected 'outer loop' in ASCII STL at line {loop_line_number}"
            )

        triangle: list[tuple[float, float, float]] = []
        for _ in range(3):
            index += 1
            if index >= len(content):
                raise ValueError("ASCII STL ended before a triangle was completed")
            vertex_line_number, vertex_line = content[index]
            triangle.append(parse_vertex(vertex_line, vertex_line_number))

        index += 1
        if index >= len(content):
            raise ValueError("ASCII STL ended before endloop")
        endloop_line_number, endloop_line = content[index]
        if endloop_line.lower() != "endloop":
            raise ValueError(
                f"Expected 'endloop' in ASCII STL at line {endloop_line_number}"
            )

        index += 1
        if index >= len(content):
            raise ValueError("ASCII STL ended before endfacet")
        endfacet_line_number, endfacet_line = content[index]
        if endfacet_line.lower() != "endfacet":
            raise ValueError(
                f"Expected 'endfacet' in ASCII STL at line {endfacet_line_number}"
            )

        triangles.append(tuple(triangle))
        index += 1

    raise ValueError(
        f"ASCII STL solid opened at line {first_line_number} has no matching endsolid"
    )


def read_stl_bytes(data: bytes) -> tuple[str, list[Triangle]]:
    """The format, ``binary`` or ``ascii``, and the triangles."""

    binary_triangles = _read_binary_stl(data)
    if binary_triangles is not None:
        if not binary_triangles:
            raise ValueError("STL does not contain any triangles")
        return "binary", binary_triangles
    return "ascii", _read_ascii_stl(data)


def binary_stl_bytes(triangles: Iterable[Triangle], header: bytes) -> bytes:
    """Encode triangles as binary STL, refusing what float32 or the count field cannot hold."""

    # Leave room for the count, so a generator of snapped corners needn't
    # materialise a second copy of every face before writing the first one.
    payload = bytearray(header[:80].ljust(84, b"\0"))
    # Zero normals and attributes. Precompile once for the whole stream.
    encode = struct.Struct("<12x9f2x").pack
    count = 0
    for count, (a, b, c) in enumerate(triangles, 1):
        if count > 0xFFFFFFFF:
            raise ValueError("Mesh has too many triangles for binary STL")
        try:
            payload.extend(encode(*a, *b, *c))
        # A finite coordinate outside the float32 range raises OverflowError, which is not a struct.error.
        except (struct.error, OverflowError) as exc:
            raise ValueError("Mesh coordinates cannot be represented by binary STL") from exc
    struct.pack_into("<I", payload, 80, count)
    return bytes(payload)


def mesh_dimensions(triangles: Iterable[Triangle]) -> tuple[float, float, float]:
    """How long, deep and high it is."""

    # Bounds are needed for every named component. Visit each point once,
    # without building a second list or retaining the input stream.
    points = chain.from_iterable(triangles)
    first = next(points, None)
    if first is None:
        raise ValueError("An empty mesh has no dimensions")
    left, front, low = right, back, high = first
    for x, y, z in points:
        if x < left:
            left = x
        if x > right:
            right = x
        if y < front:
            front = y
        if y > back:
            back = y
        if z < low:
            low = z
        if z > high:
            high = z
    return right - left, back - front, high - low
