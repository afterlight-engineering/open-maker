"""A lithophane: a photo pressed into a thin panel, thick where the photo is dark and thin where it is light.

Light shines through it from behind, so the photo shows when it is lit. The panel is a closed mesh made here, from the
photo's brightness (:func:`open_maker.engine.reading.grey`), and not in the locked box: a photo is far more detail than a
design's program could draw in time, and numbers are all this module ever sees.

It stands where a design draws it: the light at the origin and the picture towards -Y, so that one looks at it from -Y.
Curved, it goes round the light at ``inner_radius``. Flat, its smooth back stands ``distance`` in front of the light. Its foot
is at ``z``. A strip at its foot and at each end has the full thickness, for the slot that holds it, and the outermost column
always has it, so that the ends of the panel are flat. The strips are as wide as on the lamps made by the maker of the
lamps (:meth:`Lithophane.strips`), so that a photo prepared for those fits these the same.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from .engine.errors import MakerError
from .engine.geometry import is_number

STEP_MM = 0.2  # between two points of the picture: the grid of the maker of our lamps, so the same photo gives the same panel.
MOST = 1_000_000  # triangles: a medium lamp (100 mm round, 125 mm high) stays under it. Past that, the points lie further apart
STRIP_STEP_MM = 0.2  # the grid the strips in the slot are measured on, as the maker of the lamps does, so the picture is the same size


@dataclass(frozen=True)
class Lithophane:
    style: str  # "curved" or "flat"
    height: float
    inner_radius: float = 0.0  # curved
    arc: float = 0.0  # curved, in degrees
    width: float = 0.0  # flat
    distance: float = 0.0  # flat: from the light to its smooth back
    thin: float = 0.8  # where the photo is white
    thick: float = 3.0  # where the photo is black, and in the slot
    hidden_bottom: float = 6.0  # in the slot, at its foot
    hidden_ends: float = 2.5  # in the slot, at each end
    z: float = 0.0  # where its foot stands

    @property
    def across(self) -> float:
        """How wide the panel is, along its surface."""

        return self.inner_radius * math.radians(self.arc) if self.style == "curved" else self.width

    def strips(self) -> tuple[float, float]:
        """How wide the strips in the slot are, at each end and at the foot, in millimetres.

        They are whole steps of a 0.2 mm grid, as the maker of the lamps measures them, so that the picture one sees is
        exactly as wide and as high as on a lamp made there, whatever the grid of the picture itself.
        """

        across, up = self.across / math.ceil(self.across / STRIP_STEP_MM), self.height / math.ceil(self.height / STRIP_STEP_MM)
        return max(1, round(self.hidden_ends / across)) * across, round(self.hidden_bottom / up) * up

    def window(self) -> tuple[int, int, float]:
        """What one sees of it: columns, rows, and width by height. Ask the photo for exactly this (``reading.grey``)."""

        ends, foot = self.strips()
        wide, high = self.across - 2 * ends, self.height - foot
        step = max(STEP_MM, math.sqrt(2 * self.across * self.height / MOST))
        return math.ceil(wide / step) + 1, math.ceil(high / step) + 1, wide / high

    def grid(self) -> tuple[np.ndarray, np.ndarray]:
        """Where the columns stand along the panel and the rows up it. The picture's are evenly spaced; the strips' points
        only lie as close as a curve needs, and its foot is one row, for it is flat.

        Between the strip and the picture is one step of the picture, as on a lamp made by its maker.
        """

        ends, foot = self.strips()
        columns, rows, _ = self.window()
        seen = np.linspace(ends, self.across - ends, columns)
        between = seen[1] - seen[0]
        side = np.linspace(0, max(0.0, ends - between), max(1, math.ceil((ends - between) / between) + 1))
        along = np.concatenate((side, seen, self.across - side[::-1]))
        up = np.linspace(foot, self.height, rows)
        below = np.array([]) if foot == 0 else np.array([0.0]) if foot <= up[1] - up[0] else np.array([0.0, foot - (up[1] - up[0])])
        return along, np.concatenate((below, up))

    def seam(self) -> int:
        """How many of :func:`triangles` are the end at column 0, the viewer's left: the first ones. A slicer puts its
        seam there, where the panel goes into the slot (``paint_seam`` in a 3MF)."""

        return len(self.grid()[1])

    def front(self) -> range:
        """Which of :func:`triangles` are the photo's face: those right after the seam's end. It never stands out more than
        ``thick - thin`` from where it is thinnest, so where it leans out over what is below, it is by that much at most."""

        along, up = self.grid()
        return range(self.seam(), self.seam() + 2 * (len(along) - 1) * (len(up) - 1))


def lithophane(said: Any) -> Lithophane:
    """What a design says about its lithophane, checked. Plain words when something is wrong."""

    if not isinstance(said, dict):
        raise _refused("A lithophane is described by its sizes, such as {\"style\": \"curved\", \"inner_radius\": 76.6, \"arc\": 90, \"height\": 96.25}.")
    style = said.get("style")
    needs = {"curved": ("inner_radius", "arc", "height"), "flat": ("width", "height")}.get(style)
    if needs is None:
        raise _refused("A lithophane is \"curved\" or \"flat\".")
    known = {"style", "height", "thin", "thick", "hidden_bottom", "hidden_ends", "z", *needs, "distance"}
    if set(said) - known:
        raise _refused(f"A lithophane doesn't know {sorted(set(said) - known)[0]}.")
    if any(name not in said for name in needs):
        raise _refused(f"A {style} lithophane needs {', '.join(needs)}.")
    numbers = {name: value for name, value in said.items() if name != "style"}
    if not all(is_number(value) for value in numbers.values()):
        raise _refused("The sizes of a lithophane are numbers, in millimetres and degrees.")
    made = Lithophane(style=style, **{name: float(value) for name, value in numbers.items()})
    if not (0 < made.thin <= made.thick <= 20 and 1 <= made.height <= 600 and 1 <= made.across <= 600):
        raise _refused("A lithophane is 1 to 600 mm wide and high, and thin may not be thicker than thick.")
    if style == "curved" and not (made.inner_radius > 0 and 0 < made.arc < 360):
        raise _refused("A curved lithophane needs a radius and an arc of less than 360 degrees.")
    if style == "flat" and made.distance < 0:
        raise _refused("A flat lithophane stands in front of the light, at a distance of 0 or more.")
    ends, foot = made.strips()
    if min(made.hidden_bottom, made.hidden_ends) < 0 or made.across - 2 * ends < 2 * STEP_MM or made.height - foot < 2 * STEP_MM:
        raise _refused("The strips in the slot leave nothing of the picture to see.")
    return made


def triangles(grey: np.ndarray, shape: Lithophane) -> np.ndarray:
    """The closed panel, as triangles (n by 3 corners by x, y, z). ``grey`` is :meth:`Lithophane.window` of the photo."""

    along, up = shape.grid()
    columns, rows = len(along), len(up)
    seen = np.asarray(grey, dtype=np.float64)
    wide, high, _ = shape.window()
    if seen.shape != (high, wide) or not np.isfinite(seen).all():
        raise _refused("The photo's grid doesn't fit this lithophane.")
    ends, foot = (columns - wide) // 2, rows - high
    thickness = np.full((rows, columns), shape.thick)
    # Dark is thick, like LithophaneMaker makes them. The photo's top row is the panel's top.
    thickness[foot:, ends : ends + wide] = shape.thick - np.clip(seen[::-1], 0, 1) * (shape.thick - shape.thin)
    front = _surface(shape, along, up, thickness)
    back = _surface(shape, along, np.array([0.0, shape.height]), np.zeros((2, columns)))
    count = rows * columns
    points = np.concatenate((front.reshape(-1, 3), back.reshape(-1, 3)))
    face, rear = np.arange(count).reshape(rows, columns), count + np.arange(2 * columns).reshape(2, columns)
    corners = np.concatenate(
        (
            _fan(rear[0, 0], rear[1, 0], face[:, 0])[:, ::-1],  # the seam's end first (:meth:`Lithophane.seam`)
            _quads(face),
            _quads(rear)[:, ::-1],
            _strip(rear[0], face[0]),
            _strip(face[-1], rear[-1]),
            _fan(rear[0, -1], rear[1, -1], face[:, -1]),
        )
    )
    # A tenth of a micrometre is far finer than any printer, and the page gets half as many digits to read
    mesh = np.round(points, 4)[corners]
    if np.einsum("ij,ij->i", mesh[:, 0], np.cross(mesh[:, 1], mesh[:, 2])).sum() < 0:  # every face to the outside
        mesh = mesh[:, ::-1]
    return mesh


def envelope(shape: Lithophane, pieces: int = 48) -> np.ndarray:
    """The plain panel at its full thickness, in few triangles: every photo's panel lies inside it. What measures how the
    parts go together takes this, for a photo's panel has a million triangles and moves no differently."""

    along = np.linspace(0.0, shape.across, pieces + 1 if shape.style == "curved" else 2)
    ends = np.array([0.0, shape.height])
    front = _surface(shape, along, ends, np.full((2, len(along)), shape.thick))
    back = _surface(shape, along, ends, np.zeros((2, len(along))))
    count = 2 * len(along)
    points = np.concatenate((front.reshape(-1, 3), back.reshape(-1, 3)))
    face, rear = np.arange(count).reshape(2, -1), count + np.arange(count).reshape(2, -1)
    corners = np.concatenate((_quads(face), _quads(rear)[:, ::-1], _strip(rear[0], face[0]), _strip(face[1], rear[1]),
                              _quads(np.stack((rear[:, 0], face[:, 0]), axis=1)), _quads(np.stack((face[:, -1], rear[:, -1]), axis=1))))
    mesh = points[corners]
    if np.einsum("ij,ij->i", mesh[:, 0], np.cross(mesh[:, 1], mesh[:, 2])).sum() < 0:
        mesh = mesh[:, ::-1]
    return mesh


def _surface(shape: Lithophane, along: np.ndarray, up: np.ndarray, thickness: np.ndarray) -> np.ndarray:
    """Points at ``thickness`` in front of the smooth back. Column 0 is on the left, seen from -Y, which is -X."""

    u, z = np.meshgrid(along, up + shape.z)
    if shape.style == "curved":
        turn = u / shape.inner_radius - math.radians(shape.arc) / 2  # 0 straight ahead, on -Y
        radius = shape.inner_radius + thickness
        return np.stack((radius * np.sin(turn), -radius * np.cos(turn), z), axis=-1)
    return np.stack((u - shape.width / 2, -(shape.distance + thickness), z), axis=-1)


def _quads(at: np.ndarray) -> np.ndarray:
    a, b, c, d = at[:-1, :-1].ravel(), at[:-1, 1:].ravel(), at[1:, 1:].ravel(), at[1:, :-1].ravel()
    return np.concatenate((np.column_stack((a, b, c)), np.column_stack((a, c, d))))


def _strip(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    return _quads(np.stack((first, second)))


def _fan(low: int, high: int, column: np.ndarray) -> np.ndarray:
    """One end: the front's column, up to the top, closed by the back's two corners. Its front is straight (``thick``)."""

    return np.concatenate((np.column_stack((np.full(len(column) - 1, low), column[1:], column[:-1])), [[low, high, column[-1]]]))


def _refused(message: str) -> MakerError:
    return MakerError(422, "lithophane_refused", message)
