"""Draw a part from several sides as one PNG, so a design can be judged by eye.

A small software renderer over NumPy (already there for the drawing library): no browser,
no GPU and no new dependency. It is for looking at a form, never for measuring it.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Iterator
from typing import NamedTuple, Sequence

import numpy as np

from .stl import Triangle


class View(NamedTuple):
    """A camera direction in the part's model frame: -Y is the front and Z is up."""

    name: str
    turn: float  # degrees around Z; 0 looks at the front, 90 at the right side
    lift: float  # degrees above the horizon


#: Reading order of the sheet: top left, top right, bottom left, bottom right.
SHEET = (View("front three-quarter", 35, 22), View("front", 0, 8), View("right side", 90, 4), View("back three-quarter", 215, 28))
PAPER = np.array([0.955, 0.945, 0.925])
CLAY = np.array([0.80, 0.47, 0.33])
CREASE_COS = np.cos(np.radians(32))
SAMPLES = 2  # supersampling per axis


def sheet_png(triangles: Sequence[Triangle], *, tile: int = 520, views: Sequence[View] = SHEET, columns: int = 2) -> bytes:
    """The part seen from ``views``, laid out in rows of ``columns`` square tiles, all at one scale."""

    mesh = _Mesh(triangles)
    tiles = [_draw(mesh, view, tile) for view in views]
    while len(tiles) % columns:
        tiles.append(np.broadcast_to(PAPER, (tile, tile, 3)))
    rows = [np.concatenate(tiles[start : start + columns], axis=1) for start in range(0, len(tiles), columns)]
    return _png(np.concatenate(rows, axis=0))


def busiest_png(triangles: Sequence[Triangle], *, tile: int, views: Sequence[View], tints: Sequence[Sequence[float]] | None = None) -> bytes:
    """The one of ``views`` in which the most goes on: where light and shade change most, as at a hollow, a slot or a ledge.

    ``tints``: the colour of each triangle, red, green and blue from 0 to 1, as the filament it is printed in. Without them all is clay.
    """

    mesh = _Mesh(triangles, tints)
    return _png(max((_draw(mesh, view, tile) for view in views), key=lambda seen: float(np.abs(np.diff(seen, axis=0)).sum() + np.abs(np.diff(seen, axis=1)).sum())))


def stacked_png(rows: Sequence[tuple[Sequence[Triangle], Sequence[View]]], *, tile: int = 520) -> bytes:
    """Several meshes under each other, each in a row of its own and as large as it fits. All rows have as many views."""

    return _png(np.concatenate([np.concatenate([_draw(_Mesh(triangles), view, tile) for view in views], axis=1) for triangles, views in rows], axis=0))


FRAME = np.array([0.12, 0.36, 0.92])  # blue, which nothing else in a picture is
#: From where each side of a part is seen, tilted a little so that heights and depths show.
SIDES = {
    "top": View("top", 0, 65), "bottom": View("bottom", 0, -65), "front": View("front", 0, 15), "back": View("back", 180, 15),
    "right": View("right", 90, 15), "left": View("left", 270, 15),
}  # fmt: skip


def looking_at(mesh: _Mesh, middle: np.ndarray) -> View:
    """For a spot that faces several ways, as on an edge: from where it lies, seen from the middle of the part."""

    x, y, z = (middle - mesh.middle) / np.maximum(mesh.half, 1e-9)
    if max(abs(x), abs(y), abs(z)) < 0.05:
        return SHEET[0]
    lift = float(np.degrees(np.arctan2(z, np.hypot(x, y))))
    return View("mixed", float(np.degrees(np.arctan2(x, -y))) if np.hypot(x, y) > 0.05 else 0.0, float(np.clip(lift if abs(lift) > 15 else 15, -65, 65)))


def marked_png(triangles: Sequence[Triangle], low: Sequence[float], high: Sequence[float], facing: str, *, tile: int = 480, thick: int = 3) -> bytes:
    """The whole part from one side, with a frame of ``thick`` pixels around the box from ``low`` to ``high``."""

    mesh = _Mesh(triangles)
    view = SIDES.get(facing) or looking_at(mesh, (np.asarray(low, dtype=np.float64) + np.asarray(high)) / 2)
    picture = _draw(mesh, view, tile).copy()
    corners = np.array(np.meshgrid(*zip(low, high, strict=True), indexing="ij"), dtype=np.float64).reshape(3, -1).T - mesh.middle
    across, up, _ = _frame(view) @ corners.T * (tile * FILLS / mesh.radius)
    left, right = (int(np.clip(tile / 2 + edge, 0, tile - 1)) for edge in (across.min() - thick, across.max() + thick))
    top, bottom = (int(np.clip(tile / 2 - edge, 0, tile - 1)) for edge in (up.max() + thick, up.min() - thick))
    if thick:
        spot = picture[top : bottom + 1, left : right + 1]
        spot[:thick] = spot[-thick:] = spot[:, :thick] = spot[:, -thick:] = FRAME
    return _png(picture)


class _Mesh:
    def __init__(self, triangles: Sequence[Triangle], tints: Sequence[Sequence[float]] | None = None) -> None:
        points = np.asarray(triangles, dtype=np.float64)
        self.tints = None if tints is None else np.asarray(tints, dtype=np.float64).reshape(len(points), 3)
        if points.ndim != 3 or not len(points):
            raise ValueError("A part needs triangles to draw.")
        low, high = points.reshape(-1, 3).min(axis=0), points.reshape(-1, 3).max(axis=0)
        self.middle, self.half = (low + high) / 2, (high - low) / 2
        self.points = points - self.middle
        self.radius = float(np.linalg.norm(high - low)) / 2 or 1.0
        faces = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
        self.normals = _smooth(points, faces)


AT_ONCE = 2_000_000  # pixels, or pairs of corners, that are worked on together


def _portions(numbers: np.ndarray) -> Iterator[slice]:
    """Stretches of ``numbers`` that come to about :data:`AT_ONCE` together."""

    until, start = np.cumsum(numbers), 0
    while start < len(numbers):
        done = until[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(until, done + AT_ONCE, side="right")))
        yield slice(start, stop)
        start = stop


def _counting(numbers: np.ndarray) -> np.ndarray:
    """``[2, 3]`` gives ``[0, 1, 0, 1, 2]``."""

    ends = np.cumsum(numbers)
    return np.arange(ends[-1] if len(ends) else 0) - np.repeat(ends - numbers, numbers)


def _smooth(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Corner normals averaged over neighbouring faces, except across a real crease."""

    unit = faces / np.maximum(np.linalg.norm(faces, axis=1, keepdims=True), 1e-12)
    corners = np.round(points.reshape(-1, 3), 4)
    _, vertex = np.unique(corners, axis=0, return_inverse=True)
    vertex = vertex.reshape(-1)
    around = np.argsort(vertex, kind="stable")  # the corners, those of one point after the other
    size = np.bincount(vertex)
    begin = (np.cumsum(size) - size)[vertex[around]]
    # Every corner looks at all corners of its point. At the hub of a large fan it does not: its faces are coplanar already.
    looks = np.where(size[vertex[around]] > 400, 0, size[vertex[around]])
    result = np.repeat(unit[:, None, :], 3, axis=1).reshape(-1, 3)
    for part in _portions(looks):
        one = np.repeat(np.arange(part.start, part.stop), looks[part])
        own, other = around[one], around[begin[one] + _counting(looks[part])]
        near = (unit[own // 3] * unit[other // 3]).sum(axis=1) > CREASE_COS
        own, other = own[near], faces[other[near] // 3]
        total = np.stack([np.bincount(own, weights=other[:, axis], minlength=len(result)) for axis in range(3)], axis=1)
        smoothed = around[part][looks[part] > 0]
        result[smoothed] = total[smoothed]
    length = np.maximum(np.linalg.norm(result, axis=1, keepdims=True), 1e-12)
    return (result / length).reshape(-1, 3, 3)


def _frame(view: View) -> np.ndarray:
    """What is right, up and towards the camera in a picture, as rows."""

    turn, lift = np.radians(view.turn), np.radians(view.lift)
    toward = np.array([np.sin(turn) * np.cos(lift), -np.cos(turn) * np.cos(lift), np.sin(lift)])  # part to camera
    right = np.array([np.cos(turn), np.sin(turn), 0.0])
    return np.stack([right, np.cross(toward, right), toward])


FILLS = 0.46  # of a tile, by half of the part's longest way across


def _draw(mesh: _Mesh, view: View, tile: int) -> np.ndarray:
    size = tile * SAMPLES
    frame = _frame(view)
    placed = mesh.points @ frame.T
    scale = size * FILLS / mesh.radius
    x = size / 2 + placed[..., 0] * scale
    y = size / 2 - placed[..., 1] * scale
    z = placed[..., 2] * scale
    normals = mesh.normals @ frame.T

    depth, seen = np.full(size * size, -np.inf), np.zeros((size * size, 3))
    tint = None if mesh.tints is None else np.broadcast_to(CLAY, (size * size, 3)).copy()
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    left, right = np.maximum(x.min(axis=1).astype(int), 0), np.minimum(x.max(axis=1).astype(int) + 2, size)
    top, bottom = np.maximum(y.min(axis=1).astype(int), 0), np.minimum(y.max(axis=1).astype(int) + 2, size)
    toward_us = np.flatnonzero((area < -1e-9) & (left < right) & (top < bottom))
    wide = (right - left)[toward_us]
    pixels = wide * (bottom - top)[toward_us]  # of the box around each face
    for part in _portions(pixels):
        face = np.repeat(toward_us[part], pixels[part])
        down, along = np.divmod(_counting(pixels[part]), np.repeat(wide[part], pixels[part]))
        column, row = left[face] + along, top[face] + down
        px, py = column + 0.5 - x[face, 0], row + 0.5 - y[face, 0]
        b = (px * (y[face, 2] - y[face, 0]) - (x[face, 2] - x[face, 0]) * py) / area[face]
        c = ((x[face, 1] - x[face, 0]) * py - px * (y[face, 1] - y[face, 0])) / area[face]
        a = 1 - b - c
        inside = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
        face, a, b, c, at = face[inside], a[inside], b[inside], c[inside], (row * size + column)[inside]
        height = a * z[face, 0] + b * z[face, 1] + c * z[face, 2]
        nearer = height > depth[at]
        face, a, b, c, at, height = face[nearer], a[nearer], b[nearer], c[nearer], at[nearer], height[nearer]
        np.maximum.at(depth, at, height)
        # Of two at the same height the first one stays, so it is written last.
        won = np.flatnonzero(height == depth[at])[::-1]
        corner = normals[face[won]]
        seen[at[won]] = a[won, None] * corner[:, 0] + b[won, None] * corner[:, 1] + c[won, None] * corner[:, 2]
        if tint is not None and mesh.tints is not None:
            tint[at[won]] = mesh.tints[face[won]]
    return _shade(depth.reshape(size, size), seen.reshape(size, size, 3), size, None if tint is None else tint.reshape(size, size, 3)).reshape(tile, SAMPLES, tile, SAMPLES, 3).mean(axis=(1, 3))


def _shade(depth: np.ndarray, normals: np.ndarray, size: int, tint: np.ndarray | None = None) -> np.ndarray:
    part = np.isfinite(depth)
    unit = normals / np.maximum(np.linalg.norm(normals, axis=2, keepdims=True), 1e-9)
    key = np.clip(unit @ _unit(-0.45, 0.65, 0.62), 0, 1)
    fill = np.clip(unit @ _unit(0.8, 0.1, 0.55), 0, 1)
    light = 0.30 + 0.62 * key + 0.20 * fill
    # Hollows read darker: compare each point with the average depth around it, at two sizes.
    floor = depth[part].min() if part.any() else 0.0
    solid = np.where(part, depth, floor)
    for reach, strength in ((size // 90, 0.9), (size // 28, 0.5)):
        light *= 1 - np.clip((_blur(solid, reach) - solid) / (reach * 6.0), 0, 0.5) * strength
    picture = np.broadcast_to(PAPER, (size, size, 3)).copy()
    picture[part] = np.clip((CLAY if tint is None else tint) * light[..., None], 0, 1)[part] ** 0.92
    return picture


def _unit(*vector: float) -> np.ndarray:
    return np.array(vector) / np.linalg.norm(vector)


def _blur(values: np.ndarray, reach: int) -> np.ndarray:
    """A box blur, as running sums along each axis."""

    for axis in (0, 1):
        padded = np.concatenate([values.take([0] * (reach + 1), axis=axis), values, values.take([-1] * reach, axis=axis)], axis=axis)
        total = np.cumsum(padded, axis=axis)
        span = 2 * reach + 1
        count = values.shape[axis]
        values = (total.take(range(span, span + count), axis=axis) - total.take(range(count), axis=axis)) / span
    return values


def _png(picture: np.ndarray) -> bytes:
    pixels = np.round(np.clip(picture, 0, 1) * 255).astype(np.uint8)
    height, width, _ = pixels.shape
    raw = b"".join(b"\0" + row.tobytes() for row in pixels)

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
