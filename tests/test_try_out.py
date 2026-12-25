"""The shapes for trying our designs in a browser: every combination that is sound, and nothing else."""

from __future__ import annotations

import json
import sys
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_designs import box_of

from open_maker.engine import Drawing, Rough
from open_maker.engine.geometry import binary_stl
from open_maker.parts import named

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import try_out  # noqa: E402

SHA = "0" * 64
PACKED = "00a09f9000003f40000000b8000000020300000f0f0100002b2b0000000b000000000000"


class Blocks:
    """In the place of the engine: a block as wide and as high as the sizes say. At 30 by 30 a second one hangs in the air."""

    def draw(self, program: str) -> Drawing:
        sizes = {"width": 20.0, "wall": 2.0, "height": 20.0}
        schema = {name: {"value": value, "min": 1, "max": 90, "step": 1, "label": name} for name, value in sizes.items()}
        shape = self.rough(program, sizes).triangles
        return Drawing(program, schema, sizes, shape, binary_stl(shape), ())

    def rough(self, _program: str, sizes: dict[str, float]) -> Rough:
        assert sizes["wall"] == 2, "a size without a slider stays as it is"
        shape = box_of((0, 0, 0), (sizes["width"], 20, sizes["height"]))
        air = [tuple((x, y, z + 60) for x, y, z in one) for one in shape] if sizes["width"] == sizes["height"] == 30 else []
        (a, b, c), *others = shape
        return Rough([((a[0], a[1], a[2] + 1e-9), b, c), *others, *air])  # some corners come out a little beside themselves

    def close(self) -> None:
        pass


def packed_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stops: dict[str, tuple[float, ...]]) -> dict[str, Any]:
    monkeypatch.setattr(try_out, "Native", Blocks)
    monkeypatch.setattr(try_out, "SHOWN", {"block": stops})
    source = tmp_path / "designs"
    source.mkdir()
    for kind in ("webp", "py"):
        (source / f"{SHA}.{kind}").write_bytes(b"it")
    files = dict.fromkeys(("day", "night", "shade", "program", "shape"), SHA)
    (source / "list.json").write_text(json.dumps({"format": 1, "designs": [{"name": name, "title": "A block", "colour": "Red", "files": files} for name in ("another", "block")]}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["try_out.py", str(source), str(tmp_path / "window"), str(tmp_path / "shapes")])
    assert try_out.main() == 0
    (only,) = json.loads((tmp_path / "window" / "designs.json").read_text(encoding="utf-8"))["designs"]
    return only


def test_every_combination_is_there_but_the_unsound_ones(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    only = packed_out(tmp_path, monkeypatch, {"width": (20, 30), "height": (10, 20, 30)})
    assert list(only["shapes"]) == ["20 10", "20 20", "20 30", "30 10", "30 20"]
    assert "block 30 30: " in capsys.readouterr().out
    assert only["shapes"]["30 10"]["size_mm"] == [30, 20, 10]
    assert only["sizes"]["height"] == {"value": 20, "min": 10, "max": 30, "step": 10, "label": "height"}
    other = zlib.decompress((tmp_path / "shapes" / only["shapes"]["30 10"]["file"]).read_bytes())
    assert np.frombuffer(other, "<u4", 2, 16).tolist() == [8, 12], "corners that belong together are one"
    assert {file.name for file in (tmp_path / "shapes").iterdir()} == {one["file"] for one in only["shapes"].values()}


def test_a_design_that_begins_between_two_stops_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit, match="begins"):
        packed_out(tmp_path, monkeypatch, {"width": (10, 30), "height": (10, 20)})


def test_a_packed_shape_is_the_shape() -> None:
    """The same bytes are read in `web/src/try/try.test.tsx`, by what reads them on the page."""

    mesh = named.mesh([((-1, 0, 0), (9, 0, 0), (-1, 300, 0)), ((9, 0, 0), (-1, 0, 0), (0, 0, 7.5))], [])
    plain = zlib.decompress(try_out.packed(mesh))
    assert np.frombuffer(plain, "<f4", 4).tolist() == pytest.approx([-1, 0, 0, 0.005])
    assert np.frombuffer(plain, "<u4", 2, 16).tolist() == [4, 2]
    assert plain[24:].hex() == PACKED
