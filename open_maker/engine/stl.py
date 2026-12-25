"""Reading and writing STL files, and nothing else about them."""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable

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
# One triangle in a binary STL: its normal, its three corners and two bytes nobody reads.
_RECORD = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("attribute", "<u2")])


def _read_binary_stl(data: bytes) -> list[Triangle] | None:
    if len(data) < 84:
        return None
    triangle_count = struct.unpack_from("<I", data, 80)[0]
    expected_size = 84 + triangle_count * 50
    if expected_size != len(data):
        return None
    corners = np.frombuffer(data, _RECORD, triangle_count, 84)["corners"]
    if not np.isfinite(corners).all():
        raise ValueError("A corner in the STL lies nowhere")
    return triangles_of(corners)


def triangles_of(corners: np.ndarray) -> list[Triangle]:
    """Triangles as everything here holds them, from n by 3 corners by x, y, z: a hundred times faster than one by one."""

    points = list(map(tuple, np.asarray(corners, dtype=np.float64).reshape(-1, 3).tolist()))
    return list(zip(points[0::3], points[1::3], points[2::3], strict=True))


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


def binary_stl_bytes(triangles: Iterable[Triangle] | np.ndarray, header: bytes) -> bytes:
    """Encode triangles as binary STL, refusing what float32 or the count field cannot hold."""

    corners = _corners(triangles)
    if len(corners) > 0xFFFFFFFF:
        raise ValueError("Mesh has too many triangles for binary STL")
    records = np.zeros(len(corners), _RECORD)
    with np.errstate(over="ignore", invalid="ignore"):
        records["corners"] = corners
    # A finite coordinate outside the float32 range becomes infinite there. One that was infinite already stays so.
    if not np.array_equal(np.isfinite(records["corners"]), np.isfinite(corners)):
        raise ValueError("Mesh coordinates cannot be represented by binary STL")
    return header[:80].ljust(80, b"\0") + struct.pack("<I", len(corners)) + records.tobytes()


def _corners(triangles: Iterable[Triangle] | np.ndarray) -> np.ndarray:
    if isinstance(triangles, np.ndarray):
        corners = triangles.astype(np.float64, copy=False)
    else:
        mesh = triangles if isinstance(triangles, list | tuple) else list(triangles)
        try:
            corners = np.fromiter((value for triangle in mesh for corner in triangle for value in corner), np.float64, 9 * len(mesh))
        except (TypeError, ValueError) as exc:
            raise ValueError("Mesh coordinates cannot be represented by binary STL") from exc
    if corners.size % 9:
        raise ValueError("Mesh coordinates cannot be represented by binary STL")
    return corners.reshape(-1, 3, 3)


def mesh_dimensions(triangles: Iterable[Triangle] | np.ndarray) -> tuple[float, float, float]:
    """How long, deep and high it is."""

    try:
        points = _corners(triangles).reshape(-1, 3)
    except ValueError:
        points = np.empty((0, 3))
    if not len(points):
        raise ValueError("An empty mesh has no dimensions")
    return tuple(float(extent) for extent in points.max(axis=0) - points.min(axis=0))  # type: ignore[return-value]
