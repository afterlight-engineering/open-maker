"""The overhang check measures the same file twice with the local slicer."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from test_printers import A1, a_block
from test_slicing import bridge

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.printing import supports
from open_maker.printing.slicers import bambu
from open_maker.printing.slicers.settings import Presets

if TYPE_CHECKING:
    from pathlib import Path

    from conftest import Ask

    from open_maker.designs import Design
    from open_maker.printing.slicers.bambu import Measures
    from open_maker.server import Maker


def overhang(maker: Maker, gap: int = 3) -> Design:
    design = maker.designs.new("Lid with an overhang")
    triangles = bridge(gap)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, triangles, binary_stl(triangles), ()), "First")
    return design


def measured(seconds: int, grams: float, version: str = "2.5.5") -> Measures:
    return {"seconds": seconds, "grams": grams, "layers": 20, "warnings": [], "version": version}


@pytest.mark.parametrize("seconds", [12, 240, 3120])
def test_it_compares_identical_presets_except_for_supports(seconds: int) -> None:
    used = []
    preset = Presets({"name": A1}, {"enable_support": "0", "support_type": "tree(auto)", "brim_type": "outer_only"}, ({"name": "PLA"},))

    def measure(chosen: Presets) -> Measures:
        used.append(chosen)
        return measured(120, 3.2) if chosen.process["enable_support"] == "0" else measured(120 + seconds, 3.6)

    assert supports.compare(preset, measure, "Lid") == {"seconds": seconds, "grams": 0.4, "part": "Lid"}
    before, after = used
    assert before is preset and before.process["enable_support"] == "0"
    assert after.process == {**before.process, "enable_support": "1"}
    assert before.machine == after.machine and before.filaments == after.filaments


def test_estimates_from_different_slicer_versions_are_never_compared() -> None:
    results = iter((measured(100, 1, "2.5.4"), measured(250, 2)))
    assert supports.compare(Presets({}, {"enable_support": "0"}, ()), lambda _: next(results), "Lid") is None


def test_the_existing_overhang_check_stays_available_when_slicing_fails(ask: Ask, maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    design, flat = overhang(maker), a_block(maker, 30, 30, 30)
    check = {"design": design.id, "number": 1}
    assert ask("/api/printer", {"name": A1})[0] == 200
    rows = ask("/api/check", check)[1]["data"]["rows"]
    assert supports.warned(rows)
    monkeypatch.setattr(bambu, "available", lambda *_: None)
    assert ask("/api/check/supports", check)[1]["data"] == {"supports": None}
    local = bambu.InstalledSlicer("Bambu Studio", [], tmp_path)
    monkeypatch.setattr(bambu, "available", lambda name, *_: local if name == local.name else None)
    monkeypatch.setattr(bambu.InstalledSlicer, "presets", lambda *_: Presets({}, {"enable_support": "0"}, ()))
    runs = []

    def measure(slicer: bambu.InstalledSlicer, model: bytes, folder: Path, preset: Presets, running: bambu.Running) -> Measures:
        runs.append((model, folder, preset.process["enable_support"]))
        if preset.process["enable_support"] == "1":
            raise MakerError(504, "slicer_timeout", "The slicer stopped.")
        return measured(120, 3.2)

    monkeypatch.setattr(bambu.InstalledSlicer, "measure", measure)
    assert ask("/api/check/supports", {**check, "design": flat.id})[1]["data"] == {"supports": None}
    assert not runs
    assert ask("/api/check/supports", check)[1]["data"] == {"supports": None}
    assert ask("/api/check", check)[1]["data"]["rows"] == rows
    assert [run[2] for run in runs] == ["0", "1"]
    assert runs[0][:2] == runs[1][:2]

    monkeypatch.setattr(bambu.InstalledSlicer, "measure", lambda _slicer, _model, _folder, preset, _running:
                        measured(120, 3.2) if preset.process["enable_support"] == "0" else measured(3240, 3.6))
    assert ask("/api/check/supports", check)[1]["data"] == {"supports": {"seconds": 3120, "grams": 0.4, "part": design.title}}


@pytest.mark.parametrize(("seconds", "grams"), [(100, 2.0), (200, 0.5)])
def test_an_unreliable_difference_is_not_a_support_cost(seconds: int, grams: float) -> None:
    results = iter((measured(120, 1), measured(seconds, grams)))
    assert supports.compare(Presets({}, {"enable_support": "0"}, ()), lambda _: next(results), "Lid") is None
