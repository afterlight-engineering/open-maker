"""Whether a mesh is closed all around, in a tenth of a second.

Every new version is held to this. It does not look for faces that cross each other, which takes far longer:
a slicer usually copes with those, and says so when it does not.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from .stl import DEFAULT_WELD_MM, Triangle

SMALLEST_PIECE_MM3 = 0.001  # anything less is a trace of how the kernel draws, not a piece


def is_closed(triangles: Sequence[Triangle] | np.ndarray, side_by_side: bool = False) -> bool:
    """Every edge has exactly two faces, facing the same way, and no face is empty or there twice.

    ``side_by_side``: several closed solids may share an edge or a face where they stand against each other. Then there are four
    faces at an edge, or six, and still as many that walk it in one direction as in the other.
    """

    corners = np.asarray(triangles, dtype=np.float64)
    if corners.ndim != 3 or corners.shape[1:] != (3, 3) or not len(corners) or not np.isfinite(corners).all():
        return False
    if not _have_area(corners).all():
        return False
    points = corners.reshape(-1, 3)
    if _paired(_welded(points).reshape(-1, 3), side_by_side):
        return True
    # A fine rounding can have several distinct corners in one weld cell. Keep the
    # original faces only if they pair exactly, even for parts standing together.
    exact = _numbered(points).reshape(-1, 3)
    if not _paired(exact, False):
        return False
    # Two coincident triangles facing opposite ways would also pair all their edges.
    return len(np.unique(np.sort(exact, axis=1), axis=0)) == len(exact)


def exact_index(corners: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Reuse the ordinary closure check's weld labels only if they preserve every coordinate."""

    triangles = corners.astype(np.float64)
    if not len(triangles) or not np.isfinite(triangles).all() or not _have_area(triangles).all():
        return None
    points = triangles.reshape(-1, 3)
    labels = _welded(points)
    if not _paired(labels.reshape(-1, 3), False):
        return None
    vertices = np.empty((int(labels.max()) + 1, 3), dtype=np.float64)
    vertices[labels] = points
    # A narrow seam may be closed topologically without having identical
    # points. In that case the ordinary reader must keep both originals.
    return (vertices, labels) if np.array_equal(vertices[labels], points) else None


def indexed_closed(points: np.ndarray, faces: np.ndarray) -> bool:
    """The first closure check on a complete index of the scrubbed corners.

    Every point occurs in faces, so the weld grid has exactly the same origin.
    Recheck failures with the ordinary reader for thin features and cleanup.
    """

    vertices = points.astype(np.float64)
    if not len(faces) or not np.isfinite(vertices).all() or not _have_area(vertices[faces]).all():
        return False
    return _paired(_welded(vertices)[faces], False)


def _paired(faces: np.ndarray, side_by_side: bool) -> bool:
    following = np.roll(faces, -1, axis=1)
    if (faces == following).any():
        return False
    # An edge as one number, for each direction it can be walked in.
    count = int(faces.max()) + 1
    start, end = faces.reshape(-1), following.reshape(-1)
    walked, back = np.sort(start * count + end), np.sort(end * count + start)
    return bool((side_by_side or (walked[1:] != walked[:-1]).all()) and np.array_equal(walked, back))


def open_edges(triangles: Sequence[Triangle]) -> int:
    """How many edges don't have a face on both sides."""

    faces = _welded(np.asarray(triangles, dtype=np.float64).reshape(-1, 3)).reshape(-1, 3)
    count = int(faces.max()) + 1
    start, end = faces.reshape(-1), np.roll(faces, -1, axis=1).reshape(-1)
    _, at, times = np.unique(np.minimum(start, end) * count + np.maximum(start, end), return_index=True, return_counts=True)
    return int((times[start[at] != end[at]] % 2).sum())


def bodies(triangles: Sequence[Triangle]) -> tuple[np.ndarray, np.ndarray]:
    """For each triangle the number of the body that it belongs to, and the volume of each body.

    What holds on to each other in one corner is one body. A hollow inside has a surface of its own too, but it faces inwards, so its
    volume is negative.
    """

    corners = np.asarray(triangles, dtype=np.float64)
    faces = _welded(corners.reshape(-1, 3)).reshape(-1, 3)
    count = int(faces.max()) + 1
    joined = coo_matrix((np.ones(2 * len(faces)), (np.repeat(faces[:, 0], 2), faces[:, 1:].reshape(-1))), shape=(count, count))
    pieces, of_corner = connected_components(joined, directed=False)
    of_face = of_corner[faces[:, 0]]
    return of_face, np.bincount(of_face, weights=np.einsum("ij,ij->i", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])) / 6, minlength=pieces)


def without_empty_faces(triangles: Sequence[Triangle]) -> list[Triangle]:
    """The mesh without faces that have the same corner twice, which are no part of any surface.

    The CAD kernel leaves one at the tip of every rounded corner and ball.
    """

    return [face for face in triangles if face[0] != face[1] and face[1] != face[2] and face[2] != face[0]]


def welded(triangles: Sequence[Triangle]) -> list[Triangle]:
    """The mesh with corners that are almost at the same place made one, without faces that vanish in that or are there twice.

    The kernel makes such faces at the tips of an egg shape. No corner moves by more than 0.002 mm. Whether the result is closed is for :func:`is_closed` to say.
    """

    corners = np.asarray(triangles, dtype=np.float64)
    if not len(corners) or not np.isfinite(corners).all():
        return list(triangles)
    faces = _welded(corners.reshape(-1, 3)).reshape(-1, 3)
    left = ~(faces == np.roll(faces, -1, axis=1)).any(axis=1)
    corners, faces = corners[left], faces[left]
    if not len(faces):
        return []
    a, b, c = np.sort(faces, axis=1).T
    count = int(faces.max()) + 1
    once = np.sort(np.unique((a * count + b) * count + c, return_index=True)[1])
    corners, faces = corners[once].reshape(-1, 3), faces[once].reshape(-1)
    _, first, of_corner = np.unique(faces, return_index=True, return_inverse=True)
    return [tuple(map(tuple, face)) for face in corners[first][of_corner.reshape(-1)].reshape(-1, 3, 3).tolist()]


def _welded(points: np.ndarray) -> np.ndarray:
    """The number of each corner. Corners in the same cell of the weld grid are one."""

    cells = np.rint((points - points.min(axis=0)) / DEFAULT_WELD_MM).astype(np.int64)
    # Sort the triples once if each coordinate fits in 21 bits. The packed
    # number has the same X, Y, Z ordering as _numbered, without collisions.
    if cells.min() >= 0 and cells.max() < 1 << 21:
        keys = (cells[:, 0] << 42) | (cells[:, 1] << 21) | cells[:, 2]
        return np.unique(keys, return_inverse=True)[1].reshape(-1)
    return _numbered(cells)


def _numbered(points: np.ndarray) -> np.ndarray:
    """Give identical triples the same corner number."""

    numbers = np.zeros(len(points), dtype=np.int64)
    for axis in range(3):  # three sorts of plain numbers are several times faster than one of whole rows
        _, along = np.unique(points[:, axis], return_inverse=True)
        _, numbers = np.unique(numbers * (int(along.max()) + 1) + along.reshape(-1), return_inverse=True)
        numbers = numbers.reshape(-1)
    return numbers


def _have_area(corners: np.ndarray) -> np.ndarray:
    """Which triangles are more than a line."""

    sides = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0], corners[:, 2] - corners[:, 1]
    longest = np.max([np.einsum("ij,ij->i", side, side) for side in sides], axis=0)
    normal = np.cross(sides[0], sides[1])
    area = np.sqrt(np.einsum("ij,ij->i", normal, normal))
    return np.isfinite(area) & (area > np.spacing(longest))
