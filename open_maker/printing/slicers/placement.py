"""Suggest supports and a brim from the geometry that will be sliced."""

import numpy as np

from ...checks import A_LITTLE_MM2, ON_THE_BED_MM, STEEPEST
from ...engine.stl import Triangle
from ...parts import rays
from ...pieces import bodies, carried_mm2


def options(triangles: list[Triangle]) -> tuple[bool, bool]:
    corners = np.asarray(triangles, dtype=np.float64)
    if not len(corners):
        return False, False
    labels, volumes = bodies(triangles)
    pieces = [corners[labels == number] for number in range(len(volumes)) if volumes[number] > 0]
    return any(_supports(piece) for piece in pieces), any(_brim(piece) for piece in pieces)


def _surfaces(corners: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    twice = np.linalg.norm(cross, axis=1)
    bed = (corners[:, :, 2] <= corners[:, :, 2].min() + ON_THE_BED_MM).all(axis=1)
    return twice / 2, -cross[:, 2] / np.maximum(twice, 1e-12), bed


def _brim(corners: np.ndarray) -> bool:
    areas, _, bed = _surfaces(corners)
    if areas[bed].sum() < 100:
        return True
    foot = np.ptp(corners[bed, :, :2].reshape(-1, 2), axis=0)
    return bool(np.ptp(corners[:, :, 2]) > 3 * foot.min())


def _supports(corners: np.ndarray) -> bool:
    area, down, bed = _surfaces(corners)
    hangs = (down > STEEPEST) & ~bed
    hanging = float(area[hangs].sum())
    if hanging <= A_LITTLE_MM2:
        return False
    flat = hangs & (down >= 0.99999)
    heights = np.unique(np.round(corners[flat, 0, 2], decimals=3))
    if len(heights) > 24:
        return True
    return hanging - carried_mm2(corners.tolist(), STEEPEST) - _bridges(corners, heights) > A_LITTLE_MM2


def _bridges(corners: np.ndarray, heights: np.ndarray) -> float:
    if not len(heights):
        return 0
    # Align the grid with the broadest upright face. Turning a bridge on the bed
    # must not make its span longer just because the grid crosses it diagonally.
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    walls = normals[np.abs(normals[:, 2]) < 1e-8, :2]
    if len(walls):
        largest = walls[np.argmax(np.linalg.norm(walls, axis=1))]
        if np.linalg.norm(largest) > 0:
            x, y = largest / np.linalg.norm(largest)
            corners = corners @ np.array([[x, -y, 0], [y, x, 0], [0, 0, 1]])
    lines = rays.grid(2, *rays.box_of(corners), fine=140)
    if lines is None:
        return 0
    through = rays.through(corners, lines)
    nx, ny = len(lines.u), len(lines.v)
    finished = 0
    for z in heights:
        below = np.zeros(nx * ny, dtype=bool)
        above = np.zeros(nx * ny, dtype=bool)
        hanging = np.zeros(nx * ny, dtype=bool)
        below[through.line[(through.begin <= z - 0.02) & (through.end >= z - 0.02)]] = True
        above[through.line[(through.begin <= z + 0.02) & (through.end >= z + 0.02)]] = True
        hanging[through.line[(abs(through.begin - z) < 0.005) & (through.into[:, 2] <= -0.99999)]] = True
        gap = (hanging & ~below).reshape(ny, nx)
        solid = (below & above).reshape(ny, nx)
        bridged = _short(gap, solid, float(lines.u[1] - lines.u[0])) | _short(gap.T, solid.T, float(lines.v[1] - lines.v[0])).T
        finished += int(bridged.sum())
    return finished * lines.cell


def _short(gaps: np.ndarray, solid: np.ndarray, pitch: float) -> np.ndarray:
    bridged = np.zeros_like(gaps)
    for row, gap in enumerate(gaps):
        edges = np.flatnonzero(np.diff(np.r_[False, gap, False]))
        for left, right in zip(edges[::2], edges[1::2], strict=True):
            if left and right < len(gap) and (right - left) * pitch <= 10 + 1e-6 and solid[row, left - 1] and solid[row, right]:
                bridged[row, left:right] = True
    return bridged
