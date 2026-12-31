"""Only the page that asks for a binary mesh receives one."""

from __future__ import annotations

import json
import struct

import pytest
from conftest import Ask

from open_maker.server import Maker

BINARY = "application/vnd.open-maker.mesh-v1"


@pytest.mark.parametrize(("point", "width"), [(0.125, 4), (0.1, 8), (1e100, 8)])
def test_moving_binary_keeps_full_precision_and_metadata(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch, point: float, width: int) -> None:
    vertices = [-0.0, point, -3.125, 5, 1, 6, 0, 1, 0] * 2
    parts = [{"name": "Base", "triangles": 1}, {"name": "Tête 角", "triangles": 1, "on": "Base", "bends": {"from": -25, "to": 45}}]
    indices = [1, 0, 2, 3, 4, 5]
    data = {"mesh": {"vertices": vertices, "indices": indices, "parts": parts}, "size_mm": [3, 1, 6]}
    monkeypatch.setattr(maker.moving, "draw", lambda _: data)
    status, wire = ask("/api/moving", {}, Accept=BINARY)
    assert status == 200 and isinstance(wire, bytes)
    meta, nv, ni, itemsize = struct.unpack_from("<4I", wire)
    assert (nv, ni, itemsize) == (len(vertices), len(indices), width)
    offset = 16 + (meta + 7) // 8 * 8
    assert wire[16 + meta : offset] == bytes(offset - 16 - meta)
    said = json.loads(wire[16 : 16 + meta])
    assert said["data"]["mesh"] == {"parts": parts}
    floats = struct.unpack_from(f"<{nv}{'f' if width == 4 else 'd'}", wire, offset)
    assert struct.pack(f"<{nv}d", *floats) == struct.pack(f"<{nv}d", *vertices)
    said["data"]["mesh"].update(vertices=list(floats), indices=list(struct.unpack(f"<{ni}I", wire[offset + nv * width :])))
    assert said["data"] == data
    # The cached drawing is untouched and the previous page still gets JSON.
    for accept in ("*/*", "application/json", BINARY + ";q=0", "application/vnd.open-maker.mesh-v2"):
        assert ask("/api/moving", {}, Accept=accept) == (200, said)


def test_moving_keeps_json_for_obsolete_draws_and_errors(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    assert ask("/api/moving", {}, Accept=BINARY, Cookie="")[0] == 403
    status, error = ask("/api/moving", {}, Accept=BINARY)
    assert status >= 400 and not error["ok"] and error["error"]["message"]
    monkeypatch.setattr(maker.moving, "draw", lambda _: {"mesh": None})
    assert ask("/api/moving", {}, Accept=BINARY) == (200, {"ok": True, "error": None, "data": {"mesh": None}})
