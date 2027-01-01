"""Scan a mesh in one pass when the release includes the native scan for this platform."""

from __future__ import annotations

import ctypes
import platform
import sys
from pathlib import Path

import numpy as np


def _load():
    target = {
        ("darwin", "arm64"): "aarch64-macos",
        ("darwin", "x86_64"): "x86_64-macos",
        ("linux", "x86_64"): "x86_64-linux",
        ("win32", "AMD64"): "x86_64-windows-gnu",
    }.get((sys.platform, platform.machine()))
    path = Path(__file__).with_name(f"trace-{target}.so")
    if not path.is_file():
        return None, None
    try:
        library = ctypes.CDLL(str(path))
    except OSError:  # the host may forbid loading a shared library
        return None, None
    scan = library.trace
    pointer, number = ctypes.c_void_p, ctypes.c_int
    scan.argtypes = [pointer, number, number, pointer, number, pointer, number, pointer, pointer, number, *([pointer] * 5)]
    scan.restype = number
    merge = library.neighbours
    merge.argtypes = [pointer, pointer, number, pointer, pointer, number, pointer, pointer]
    merge.restype = number
    return scan, merge


_scan, _merge = _load()


def stretches(mesh: np.ndarray, axis: int, u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, ...] | None:
    count = len(u) * len(v)
    if _scan is None or not 0 < count <= 100_000 or not 0 <= axis < 3 or len(mesh) >= 2**31 - 1:
        return None
    if mesh.shape[1:] != (3, 3) or mesh.dtype != np.float64 or u.ndim != 1 or v.ndim != 1:
        return None
    mesh, u, v = (np.require(x, dtype=np.float64, requirements=["C", "A"]) for x in (mesh, u, v))
    heads = np.zeros(count, dtype=np.int32)
    # Index zero marks the end. Two hits form a stretch. An unmatched
    # entry can use the last slot, but the scan then discards that line.
    capacity = 16 * count + 1
    hits = np.empty((capacity, 2), dtype=np.float64)
    result = [np.empty(capacity // 2, dtype=dtype) for dtype in (np.int64, np.float64, np.float64, np.int32, np.int32)]
    n = _scan(mesh.ctypes.data, len(mesh), axis, u.ctypes.data, len(u), v.ctypes.data, len(v),
              heads.ctypes.data, hits.ctypes.data, capacity, *(x.ctypes.data for x in result))
    return tuple(x[:n] for x in result) if n >= 0 else None


def neighbours(a: np.ndarray, x: np.ndarray, b: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    count = len(a) + len(b)
    if _merge is None or count >= 2**31 or x.shape != (len(a),) or y.shape != (len(b),) or a.ndim != 1 or b.ndim != 1:
        return None
    a, b = (np.require(i, dtype=np.int64, requirements=["C", "A"]) for i in (a, b))
    x, y = (np.require(i, dtype=np.float64, requirements=["C", "A"]) for i in (x, y))
    left, right = np.empty(count, dtype=np.int32), np.empty(count, dtype=np.int32)
    n = _merge(a.ctypes.data, x.ctypes.data, len(a), b.ctypes.data, y.ctypes.data, len(b), left.ctypes.data, right.ctypes.data)
    return left[:n], right[:n]
