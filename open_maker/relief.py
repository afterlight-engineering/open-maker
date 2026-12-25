"""A lithophane: a photo pressed into a thin panel, thick where the photo is dark and thin where it is light.

Light shines through it from behind, so the photo shows when it is lit. The panel is a closed mesh made here, from the
photo's brightness (:func:`open_maker.engine.reading.grey`), and not in the locked box: a photo is far more detail than a
design's program could draw in time, and numbers are all this module ever sees.

It stands where a design draws it: the light at the origin and the picture towards -Y, so that one looks at it from -Y.
Curved, it goes round the light at ``inner_radius``. Flat, its smooth back stands ``distance`` in front of the light. Its foot
is at ``z``. A strip at its foot and at each end has the full thickness, for the slot that holds it, and the outermost column
always has it, so that the ends of the panel are flat.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from .engine.errors import MakerError
from .engine.geometry import is_number

STEP_MM = 0.3  # between two points of the picture. A 0.4 mm nozzle draws no finer, and a medium lamp stays under MOST
MOST = 450_000  # triangles on the picture's side. Past that, the points lie further apart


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

    def grid(self) -> tuple[int, int, float, float]:
        """Columns and rows of the whole panel, and how far apart they are across and up."""

        step = max(STEP_MM, math.sqrt(2 * self.across * self.height / MOST))
        columns, rows = math.ceil(self.across / step) + 1, math.ceil(self.height / step) + 1
        return columns, rows, self.across / (columns - 1), self.height / (rows - 1)

    def window(self) -> tuple[int, int, float]:
        """What one sees of it: columns, rows, and width by height. Ask the photo for exactly this (``reading.grey``)."""

        columns, rows, across, up = self.grid()
        ends, foot = self._hidden(across, up)
        return columns - 2 * ends, rows - foot, (columns - 2 * ends - 1) * across / ((rows - foot - 1) * up)

    def _hidden(self, across: float, up: float) -> tuple[int, int]:
        return max(1, round(self.hidden_ends / across)), round(self.hidden_bottom / up)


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
    columns, rows, across, up = made.grid()
    ends, foot = made._hidden(across, up)
    if min(made.hidden_bottom, made.hidden_ends) < 0 or columns - 2 * ends < 2 or rows - foot < 2:
        raise _refused("The strips in the slot leave nothing of the picture to see.")
    return made


def triangles(grey: np.ndarray, shape: Lithophane) -> np.ndarray:
    """The closed panel, as triangles (n by 3 corners by x, y, z). ``grey`` is :meth:`Lithophane.window` of the photo."""

    columns, rows, across, up = shape.grid()
    ends, foot = shape._hidden(across, up)
    seen = np.asarray(grey, dtype=np.float64)
    if seen.shape != (rows - foot, columns - 2 * ends) or not np.isfinite(seen).all():
        raise _refused("The photo's grid doesn't fit this lithophane.")
    thickness = np.full((rows, columns), shape.thick)
    # Dark is thick, like LithophaneMaker makes them. The photo's top row is the panel's top.
    thickness[foot:, ends : columns - ends] = shape.thick - np.clip(seen[::-1], 0, 1) * (shape.thick - shape.thin)
    front = _surface(shape, np.arange(columns) * across, np.arange(rows) * up, thickness)
    back = _surface(shape, np.arange(columns) * across, np.array([0.0, shape.height]), np.zeros((2, columns)))
    count = rows * columns
    points = np.concatenate((front.reshape(-1, 3), back.reshape(-1, 3)))
    face, rear = np.arange(count).reshape(rows, columns), count + np.arange(2 * columns).reshape(2, columns)
    corners = np.concatenate(
        (
            _quads(face),
            _quads(rear)[:, ::-1],
            _strip(rear[0], face[0]),
            _strip(face[-1], rear[-1]),
            _fan(rear[0, 0], rear[1, 0], face[:, 0])[:, ::-1],
            _fan(rear[0, -1], rear[1, -1], face[:, -1]),
        )
    )
    mesh = points[corners]
    if np.einsum("ij,ij->i", mesh[:, 0], np.cross(mesh[:, 1], mesh[:, 2])).sum() < 0:  # every face to the outside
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
