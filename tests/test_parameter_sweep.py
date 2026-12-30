"""The sampler proposes sizes. The normal validator and isolated worker decide what happens."""

from __future__ import annotations

import json
from pathlib import Path

import parameter_sweep as sweep
import pytest
from conftest import TRAY, draws
from test_relationships import PLATE, REPEATED

from open_maker.engine.box import NoBox, TooMuch
from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native

SINGLE = '''from build123d import *
PARAMS = {"copies": {"kind": "count", "value": 2, "min": 1, "max": 3, "step": 1, "label": "Copies"}}
def build(p):
    return Box(p["copies"], 4, 5)
'''


def test_an_endpoint_sample_cannot_certify_a_range_and_pairs_are_separate() -> None:
    tiny = TRAY.replace('"min": 20, "max": 80', '"min": 39, "max": 41').replace('"min": 4, "max": 30', '"min": 9, "max": 11')
    sample = sweep.sweep(tiny)
    assert not sample["full_mesh_coverage"]
    report = sweep.sweep(tiny, all_steps=True, corners=True)
    assert report["ok"] and len(report["trials"]) == 9 and not report["full_mesh_coverage"]
    assert len([r for r in report["trials"] if r["reason"] == "corner"]) == 4
    for one in report["controls"].values():
        assert one == {"planned": 3, "drawn": 0, "rejected": 0, "failed": 0, "adjusted": 0}
    assert not sweep.sweep(tiny, corners=True)["ok"]


@draws
def test_only_actual_successful_mesh_builds_can_cover_a_control() -> None:
    report = sweep.sweep(SINGLE, all_steps=True, draw=True)
    assert report["full_mesh_coverage"] and report["controls"]["copies"]["drawn"] == 3
    linked = SINGLE.replace('"copies": {', '"copies": {"max_from":"other","max_factor":1,').replace(
        '"label": "Copies"}', '"label": "Copies"}, "other":{"kind":"count","value":2,"min":2,"max":2,"step":1,"label":"Cap"}')
    report = sweep.sweep(linked, all_steps=True, draw=True)
    assert not report["full_mesh_coverage"] and report["controls"]["copies"]["rejected"] == 1
    assert report["controls"]["other"]["drawn"] == 1


def test_selection_never_executes_the_program_or_opens_a_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Native, "__init__", lambda self: pytest.fail("No worker is needed for selection."))
    code = SINGLE.replace("def build", "bad = 1 / 0\ndef build").replace('"max": 3', '"max": 9007199254740991')
    report = sweep.sweep(code)
    assert report == sweep.sweep(code)
    assert report["ok"] and not report["draw"]
    assert [row["sizes"]["copies"] for row in report["trials"]] == [2, 1, 9007199254740991]
    assert all(row["status"] == "validated" and type(row["sizes"]["copies"]) is int for row in report["trials"])
    fixed = SINGLE.replace('"min": 1, "max": 3', '"min": 2, "max": 2')
    assert len(sweep.sweep(fixed)["trials"]) == 1


@pytest.mark.parametrize("bad", ["PARAMS = {}\ndef build(p): return 1", REPEATED, "import os\n" + TRAY])
def test_invalid_programs_have_a_reason_and_no_trials(bad: str) -> None:
    result = sweep.sweep(bad)
    assert not result["ok"] and not result["trials"]
    assert result["error"]["code"] == "custom_cad_refused"


def test_relationship_pairs_are_deduplicated_and_include_the_boundary_and_the_next_step() -> None:
    rows = sweep.sweep(PLATE)["trials"]
    at = {(row["sizes"]["width"], row["sizes"]["radius"]): row for row in rows}
    assert len(at) == len(rows)
    assert at[20, 9.9]["status"] == "validated"
    assert at[40, 15]["status"] == "validated"
    assert at[20, 10]["status"] == "rejected"
    assert "9.9 mm" in at[20, 10]["error"]["fields"]["radius"]
    assert "Increase Width" in at[2, 1]["error"]["fields"]["radius"]


def test_paired_counts_stay_whole_at_a_noisy_decimal_boundary() -> None:
    code = PLATE.replace('"length"', '"count"').replace('"width": {', '"width": {"kind": "count", ')
    code = code.replace('"step": 0.1', '"step": 1').replace('"max": 15', '"max": 32').replace('"max": 40', '"max": 50')
    code = code.replace('"max_factor": 0.5, "max_offset": -0.1', '"max_factor": 0.58')
    rows = sweep.sweep(code)["trials"]
    assert any(row["sizes"] == {"width": 50, "radius": 29} and row["status"] == "validated" for row in rows)
    assert any(row["sizes"] == {"width": 50, "radius": 30} and row["status"] == "rejected" for row in rows)


def test_cli_requires_a_path_and_caps_the_trials(capsys: pytest.CaptureFixture[str]) -> None:
    path = str(Path(__file__).parent / "hinges" / "free-037.py")
    for args in ([], [path, "--trials", "0"], [path, "--trials", "33"], [path, "--all-steps", "--trials", "1"]):
        with pytest.raises(SystemExit):
            sweep.main(args)
    assert sweep.main([path, "--trials", "2"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert len(report["trials"]) == 2 and report["truncated"]
    assert sweep.main([path, "--all-steps"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["all_steps"] and not report["truncated"] and len(report["trials"]) > 32
    assert sweep.main([path + ".missing"]) != 0
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "input"


def test_all_steps_include_off_grid_ends_and_defaults_but_draw_each_combination_once() -> None:
    code = TRAY.replace('"value": 40, "min": 20, "max": 80, "step": 1', '"value": 0.25, "min": 0.1, "max": 0.45, "step": 0.1')
    code = code.replace('"min": 4, "max": 30', '"min": 9, "max": 11')
    report = sweep.sweep(code, all_steps=True)
    rows = report["trials"]
    assert not report["truncated"] and report["ok"] and len(rows) == 8
    assert rows[0]["covers"] == {"width": 0.25, "high": 10}
    assert [row["covers"]["width"] for row in rows if "width" in row["covers"]] == [0.25, 0.1, 0.2, 0.3, 0.4, 0.45]
    assert [row["covers"]["high"] for row in rows if "high" in row["covers"]] == [10, 9, 11]
    assert all(row["sizes"]["width"] == 0.25 or row["sizes"]["high"] == 10 for row in rows)


def test_all_steps_fails_before_opening_a_worker_if_the_full_run_would_be_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Native, "__init__", lambda self: pytest.fail("No partial sweep."))
    for program in (SINGLE.replace('"max": 3', '"max": 9007199254740991'), TRAY.replace('"max": 80', '"max": 700').replace('"max": 30', '"max": 700')):
        result = sweep.sweep(program, all_steps=True, draw=True)
        assert not result["ok"] and not result["trials"] and result["error"]["code"] == "trial_limit"


def test_an_unavailable_worker_is_reported_without_a_partial_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked() -> None:
        raise PermissionError("No isolated worker")

    monkeypatch.setattr(Native, "why_not", staticmethod(blocked))
    report = sweep.sweep(TRAY, draw=True)
    assert not report["ok"] and report["truncated"] and not report["trials"]
    assert report["error"]["code"] == "no_box"


def test_failed_drawings_are_distinct_from_rejected_sizes(monkeypatch: pytest.MonkeyPatch) -> None:
    tried = []

    def refuse(self: Native, code: str, sizes: dict[str, float]) -> None:
        tried.append(sizes)
        raise MakerError(422, "not_drawn", "No shape")

    monkeypatch.setattr(Native, "why_not", staticmethod(lambda: None))
    monkeypatch.setattr(Native, "draw", refuse)
    report = sweep.sweep(PLATE, draw=True)
    assert not report["ok"] and not report["truncated"]
    assert tried == [row["sizes"] for row in report["trials"] if row["status"] == "failed"]
    assert 1 < len(tried) < len(report["trials"])


@pytest.mark.parametrize("error", [TooMuch("memory"), NoBox("Unavailable"), MakerError(503, "not_loaded", "No CAD library")])
def test_a_worker_limit_stops_the_sweep_and_closes_the_engine(error: MakerError, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fail(self: Native, *args: object) -> None:
        calls.append("draw")
        raise error

    monkeypatch.setattr(Native, "why_not", staticmethod(lambda: None))
    monkeypatch.setattr(Native, "draw", fail)
    monkeypatch.setattr(Native, "close", lambda self: calls.append("closed"))
    report = sweep.sweep(TRAY, draw=True)
    assert not report["ok"] and report["truncated"]
    assert calls == ["draw", "closed"]
    assert report["trials"][0]["error"]["code"] == error.code


@draws
def test_final_mesh_dimensions_follow_the_requested_count() -> None:
    report = sweep.sweep(SINGLE, draw=True, trials=2)
    assert report["ok"] and report["truncated"]
    first, second = report["trials"]
    assert first["status"] == second["status"] == "drawn"
    assert first["size_mm"] == [2, 4, 5] and second["size_mm"] == [1, 4, 5]
    assert first["triangles"] > 0 and first["peak_bytes"] >= 0


@draws
def test_only_passing_builds_can_suggest_a_setting_and_failures_stay_visible() -> None:
    report = sweep.sweep(SINGLE, all_steps=True, draw=True, checks=[{"metric": "size_x", "max": 2}])
    assert report["full_mesh_coverage"] and not report["ok"] and not report["requirements_verified"]
    by_count = {row["sizes"]["copies"]: row for row in report["trials"]}
    assert by_count[3]["measurements"][0]["status"] == "fail"
    assert by_count[3]["measurements"][0]["measured"] == 3
    assert by_count[3]["suggestion"] == {"copies": {"from": 3, "to": 2}}
    assert "suggestion" not in by_count[2]
    unknown = sweep.sweep(SINGLE, trials=1, draw=True, checks=[{"metric": "size_x", "part": "Missing", "min": 1}])
    assert not unknown["ok"] and not unknown["requirements_verified"]
    assert "suggestion" not in unknown["trials"][0]
    assert unknown["trials"][0]["measurements"][0]["status"] == "not_checked"


@draws
def test_full_draw_and_pass_required_for_measurement_coverage() -> None:
    check = [{"metric": "size_z", "min": 5, "max": 5}]
    sampled = sweep.sweep(SINGLE, trials=1, draw=True, checks=check)
    assert sampled["ok"] and not sampled["requirements_verified"]
    result = sweep.sweep(SINGLE, all_steps=True, draw=True, checks=check)
    assert result["ok"] and result["requirements_verified"]
    assert all(row["measurements"][0]["measured"] == 5 for row in result["trials"])


def test_corners_include_linked_edges_without_inflating_single_control_coverage() -> None:
    report = sweep.sweep(PLATE, all_steps=True, corners=True)
    rows = {(r["sizes"]["width"], r["sizes"]["radius"]): r for r in report["trials"]}
    assert rows[12, 5.9]["status"] == "validated"
    assert rows[12, 6]["status"] == "rejected"
    assert report["controls"] == sweep.sweep(PLATE, all_steps=True)["controls"]
    assert len(rows) == len(report["trials"])


@draws
def test_pair_repair_only_proposes_a_measured_change_without_touching_the_other_inputs() -> None:
    tiny = SINGLE.replace('"label": "Copies"}', '"label": "Copies"}, "depth":{"value":4,"min":3,"max":5,"step":1,"label":"Depth"}')
    tiny = tiny.replace('p["copies"], 4', 'p["copies"], p["depth"]')
    report = sweep.sweep(tiny, draw=True, all_steps=True, corners=True, checks=[{"metric": "size_x", "max": 2}])
    rows = {(r["sizes"]["copies"], r["sizes"]["depth"]): r for r in report["trials"]}
    assert not report["requirements_verified"] and not report["ok"]
    assert rows[3, 5]["suggestion"] == {"copies": {"from": 3, "to": 2}}
    assert rows[2, 5]["met"] and "suggestion" not in rows[2, 5]
    assert rows[3, 5]["sizes"] == {"copies": 3, "depth": 5}


def test_invalid_or_dry_measurement_requests_run_no_jobs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "plate.py"
    source.write_text(SINGLE, encoding="utf-8")
    for extra in (["bad"], ["null"], ["[]", "--draw"], ['[{"metric":"size_y","min":1}]']):
        assert sweep.main([str(source), "--requirements", *extra]) == 1
        report = json.loads(capsys.readouterr().out)
        assert not report["ok"] and report["trials"] == []
