"""The comparison has to flag a lost edit even if the original drawing still builds."""

from __future__ import annotations

import kernel_benchmark as bench
import pytest
from conftest import draws

from open_maker.engine.native import Native
from open_maker.engine.program import validate_source


def test_each_benchmark_changes_a_declared_slider() -> None:
    for code, change in bench.CASES.values():
        schema = validate_source(code)
        assert change and all(schema[name]["value"] != value for name, value in change.items())


def test_an_incomplete_trial_never_counts_as_a_success(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(name: str) -> dict:
        raise ValueError(f"{name} failed")

    monkeypatch.setattr(bench, "trial", broken)
    result = bench.benchmark(1)
    assert not result["ok"]
    assert result["cases"]["vase"]["errors"] == ["vase failed"]
    assert "median_ms" not in result["cases"]["vase"]


@draws
def test_a_stale_bracket_with_the_same_size_and_similar_volume_fails(engine: Native) -> None:
    before = engine.draw(bench.BRACKET)
    with pytest.raises(ValueError, match="holes"):
        bench.measure("bracket", before, edited=True)


@draws
@pytest.mark.parametrize("name", bench.CASES)
def test_the_benchmark_measures_an_actual_edit(name: str) -> None:
    data = bench.trial(name)
    assert data["before"] != data["after"]
    assert data["preview"] and min(data["ms"].values()) > 0
