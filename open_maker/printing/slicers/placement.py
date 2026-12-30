"""Suggest supports and a brim from the geometry that will be sliced."""

import numpy as np

from ... import overhangs
from ...engine.closed import bodies
from ...engine.stl import Triangle


def options(triangles: list[Triangle]) -> tuple[bool, bool]:
    corners = np.asarray(triangles, dtype=np.float64)
    if not len(corners):
        return False, False
    area, down, bed = overhangs.surfaces(corners)
    return overhangs.measure(triangles, corners, area, down, bed)[1], _needs_brim(triangles, corners, area, bed)


def needs_brim(triangles: list[Triangle]) -> bool:
    corners = np.asarray(triangles, dtype=np.float64)
    area, _, bed = overhangs.surfaces(corners)
    return _needs_brim(triangles, corners, area, bed)


def _needs_brim(triangles: list[Triangle], corners: np.ndarray, area: np.ndarray, bed: np.ndarray) -> bool:
    labels, volumes = bodies(triangles)
    for number in np.flatnonzero(volumes > 0):
        piece = labels == number
        if bed[piece].any() and _brim(corners[piece], area[piece], bed[piece]):
            return True
    return False


def areas(triangles: list[Triangle]) -> tuple[float, float]:
    """Contact and steep downward faces, before accounting for bridges."""
    area, down, bed = overhangs.surfaces(np.asarray(triangles, dtype=np.float64))
    return float(area[bed].sum()), float(area[(down > overhangs.STEEPEST) & ~bed].sum())


def _brim(corners: np.ndarray, areas: np.ndarray, bed: np.ndarray) -> bool:
    if areas[bed].sum() < 100:
        return True
    foot = np.ptp(corners[bed, :, :2].reshape(-1, 2), axis=0)
    return bool(np.ptp(corners[:, :, 2]) > 3 * foot.min())
