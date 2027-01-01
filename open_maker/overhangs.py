"""The same geometry test for design checks and for each object on a build plate."""

import numpy as np

from .engine.stl import Triangle
from .parts import rays
from .pieces import ON_THE_BED_MM, carried_mm2

STEEPEST = float(np.cos(np.radians(44)))  # Allow a little tolerance around a nominal 45° slope.
A_LITTLE_MM2 = 15.0


def surfaces(corners: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    twice = np.linalg.norm(cross, axis=1)
    bed = (corners[:, :, 2] <= corners[:, :, 2].min() + ON_THE_BED_MM).all(axis=1)
    return twice / 2, -cross[:, 2] / np.maximum(twice, 1e-12), bed


def measure(triangles: list[Triangle] | np.ndarray, corners: np.ndarray, area: np.ndarray, down: np.ndarray, bed: np.ndarray) -> tuple[float, bool]:
    """Steep area in mm² and whether it warrants enabling the slicer’s supports."""
    hangs = (down > STEEPEST) & ~bed
    hanging = float(area[hangs].sum())
    if hanging <= A_LITTLE_MM2:
        return hanging, False
    flat = hangs & (down >= 0.99999)
    heights = np.unique(np.round(corners[flat, 0, 2], decimals=3))
    if len(heights) > 24:
        return hanging, True
    return hanging, hanging - carried_mm2(triangles, STEEPEST) - _bridges(corners, heights) > A_LITTLE_MM2


def _bridges(corners: np.ndarray, heights: np.ndarray) -> float:
    lines = rays.grid(2, *rays.box_of(corners), fine=140)
    if lines is None or not len(heights):
        return 0
    through = rays.through(corners, lines)
    nx, ny = len(lines.u), len(lines.v)
    finished = 0.0
    for z in heights:
        below = np.zeros(nx * ny, dtype=bool)
        above = np.zeros(nx * ny, dtype=bool)
        hanging = np.zeros(nx * ny, dtype=bool)
        below[through.line[(through.begin <= z - 0.02) & (through.end >= z - 0.02)]] = True
        above[through.line[(through.begin <= z + 0.02) & (through.end >= z + 0.02)]] = True
        hanging[through.line[(abs(through.begin - z) < 0.005) & (through.into[:, 2] <= -0.99999)]] = True
        gap = (hanging & ~below).reshape(ny, nx)
        solid = (below & above).reshape(ny, nx)
        if not gap.any() or not solid.any():
            continue
        # Vertical samples find the roof. Measure between the actual walls just below it,
        # so the 10 mm limit doesn't depend on the grid spacing or the width of the model.
        below_z = np.array([z - 0.02])
        along_x = rays.through(corners, rays.Lines(0, lines.v, below_z))
        along_y = rays.through(corners, rays.Lines(1, below_z, lines.u))
        x = _short(gap, solid, lines.u, along_x)
        y = _short(gap.T, solid.T, lines.v, along_y)
        finished += float(np.maximum(x, y.T).sum())
    return finished * lines.cell


def _short(gaps: np.ndarray, solid: np.ndarray, samples: np.ndarray, walls: rays.Inside) -> np.ndarray:
    bridged = np.zeros_like(gaps, dtype=float)
    pitch = samples[1] - samples[0]
    spans = walls.begin[1:] - walls.end[:-1]
    paired = walls.line[1:] == walls.line[:-1]
    for i in np.flatnonzero(paired & (spans > 0) & (spans <= 10 + 1e-6)):
        row = walls.line[i]
        left, right = np.searchsorted(samples, (walls.end[i], walls.begin[i + 1]))
        if 0 < left < right < len(samples) and solid[row, left - 1] and solid[row, right] and gaps[row, left:right].all():
            # Weight the sampled cells by the measured span so the area also stays accurate.
            bridged[row, left:right] = spans[i] / ((right - left) * pitch)
    return bridged
