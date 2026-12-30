"""Performance numbers count only for completed, repeatable edits."""

import json
from pathlib import Path
from unittest.mock import Mock

import design_benchmark as bench
import pytest
from conftest import TRAY, draws

from open_maker.engine import Drawing, Rough
from open_maker.engine.geometry import binary_stl
from open_maker.engine.program import validate_source

CHECKS = [{"metric": "size_x", "min": 60, "max": 60}]


def command(tmp_path: Path) -> list[str]:
    fixture = tmp_path / "private.py"
    fixture.write_text(TRAY, encoding="utf-8")
    return [str(fixture), "--sizes", '{"width":60}', "--requirements", json.dumps(CHECKS), "--runs", "2"]


@draws
def test_benchmark_a_real_local_edit(tmp_path: Path, capsys) -> None:
    assert bench.main([*command(tmp_path)[:-1], "1"]) == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["ok"] and report["sizes"] == {"width": 60, "high": 10}
    assert report["samples"][0]["checks"][0]["measured"] == 60
    assert set(report["median_ms"]) == {"cold", "primed_preview", "final", "check"}
    assert report["median_ms"] == report["p95_ms"]
    assert "private.py" not in output and "build123d import" not in output


@pytest.fixture
def engine(monkeypatch):
    def shape(width: float) -> Drawing:
        a, b, c, d = (0., 0., 0.), (width, 0., 0.), (0., 1., 0.), (0., 0., 1.)
        faces = [(a, c, b), (a, b, d), (a, d, c), (b, c, d)]
        return Drawing(TRAY, validate_source(TRAY), {"width": width, "high": 10}, faces, binary_stl(faces), ())

    fake = Mock()
    fake.before, fake.after = shape(40), shape(60)
    fake.draw.side_effect = [fake.before, fake.after, fake.before, fake.after]
    fake.rough.return_value = Rough(fake.after.triangles)
    monkeypatch.setattr(bench, "Native", lambda: fake)
    return fake


def test_nonrepeatable_final_cannot_earn_a_timing_summary(engine, tmp_path: Path, capsys) -> None:
    engine.draw.side_effect = [engine.before, engine.after, engine.before, engine.after._replace(stl=b"changed")]
    assert bench.main(command(tmp_path)) == 1
    report = json.loads(capsys.readouterr().out)
    assert not report["ok"] and "median_ms" not in report
    assert engine.close.call_count == 2


@pytest.mark.parametrize("reason", ["wrong_size", "adjusted", "unchanged", "cancelled", "part_lost", "not_measured"])
def test_an_incomplete_edit_cannot_look_fast(reason, engine) -> None:
    result = engine.after
    checks = CHECKS
    if reason == "wrong_size":
        checks = [{"metric": "size_x", "min": 75}]
    elif reason == "adjusted":
        result = result._replace(notes=("A radius was reduced",))
    elif reason == "unchanged":
        result = result._replace(stl=engine.before.stl)
    elif reason == "cancelled":
        engine.rough.side_effect = [Rough(engine.before.triangles), None]
    elif reason == "part_lost":
        engine.rough.return_value = Rough(engine.after.triangles, [{"name": "Mount"}])
    elif reason == "not_measured":
        checks = [{"metric": "size_x", "min": 1, "part": "Mount"}]
    engine.draw.side_effect = [engine.before, result]
    report = bench.benchmark(TRAY, {"width": 60}, checks, 1)
    assert not report["ok"] and "median_ms" not in report and "p95_ms" not in report
    engine.close.assert_called_once()


@pytest.mark.parametrize("change", [{"other": 55}, {"width": 0}, {"width": 40}, None])
def test_reject_bad_inputs_before_opening_the_box(change, engine) -> None:
    with pytest.raises(ValueError):
        bench.benchmark(TRAY, change, CHECKS, 1)
    engine.draw.assert_not_called()


def test_unchanged_program_and_repeatable_geometry_earn_timings(engine) -> None:
    report = bench.benchmark(TRAY, {"width": 60}, CHECKS, 2)
    assert report["ok"]
    assert report["samples"][0]["peak_full_draw_bytes"] is None
    assert report["samples"][0]["stl_sha256"] == report["samples"][1]["stl_sha256"]
    assert set(report["versions"]) >= {"python", "build123d", "nanocct"}
    assert engine.close.call_count == 2
