"""A developer sweep report is useful only for the inputs and runtime it actually covered."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import parameter_sweep as sweep
import pytest
from conftest import draws
from test_in_use import block
from test_parameter_sweep import SINGLE

from open_maker.engine import Drawing
from open_maker.engine.native import Native
from open_maker.engine.program import validate_source

CHECKS = [{"metric": "size_z", "min": 5, "max": 5}]


def box(_self, code, sizes):
    return Drawing(code, validate_source(code), sizes, block((0, 0, 0), (sizes["copies"], 4, 5)).tolist(), b"", ())


@pytest.fixture
def complete(monkeypatch):
    monkeypatch.setattr(Native, "why_not", staticmethod(lambda: None))
    monkeypatch.setattr(Native, "draw", box)
    return sweep.sweep(SINGLE, draw=True, all_steps=True, checks=CHECKS)


def test_report_belongs_to_exact_program_controls_checks_and_scope(complete) -> None:
    record = complete["evidence"]
    assert record["defaults"] == {"copies": 2} and record["controls"] == validate_source(SINGLE)
    assert record["requirements"] == CHECKS and not record["scope"]["corners"]
    assert record["runtime"]["build123d"] and record["runtime"]["nanocct"] and record["worker_sha256"]
    assert sweep.matches(complete, SINGLE, CHECKS)
    assert not sweep.matches(complete, SINGLE + "\n", CHECKS)
    assert not sweep.matches(complete, SINGLE.replace('"value": 2', '"value": 1'), CHECKS)
    assert not sweep.matches(complete, SINGLE, [{"metric": "size_z", "max": 5}])
    assert not sweep.matches(complete, SINGLE, CHECKS, corners=True)
    assert not sweep.matches(complete, "", CHECKS)
    assert not sweep.matches(complete, SINGLE, [])


def test_changed_runtime_and_missing_checks_invalidate_old_evidence(complete, monkeypatch, tmp_path: Path) -> None:
    worker = tmp_path / "changed_worker.py"
    worker.write_text("# changed", encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(sweep.box, "RUNNER", worker)
        assert not sweep.matches(complete, SINGLE, CHECKS)
        worker.unlink()
        assert not sweep.matches(complete, SINGLE, CHECKS)
    monkeypatch.setattr(sweep, "version", lambda name: "newer")
    assert not sweep.matches(complete, SINGLE, CHECKS)


@pytest.mark.parametrize("change", [
    lambda r: r.update(truncated=True), lambda r: r["trials"].pop(),
    lambda r: r["trials"][0].update(notes=["rounded"]), lambda r: r["trials"][0].update(status="failed"),
    lambda r: r["trials"][1].update(sizes=r["trials"][0]["sizes"]),
    lambda r: r["trials"][0]["measurements"][0].update(measured=3),
    lambda r: r["evidence"]["defaults"].update(copies=9), lambda r: r.pop("evidence"),
    lambda r: r["evidence"]["runtime"].update(build123d="0"),
])
def test_changed_report_is_not_current(complete, change) -> None:
    change(complete)
    assert not sweep.matches(complete, SINGLE, CHECKS)


def test_live_mutation_of_worker_during_sweep_invalidates_report(complete, monkeypatch, tmp_path: Path) -> None:
    worker = tmp_path / "worker.py"
    worker.write_text("# before", encoding="utf-8")
    monkeypatch.setattr(sweep.box, "RUNNER", worker)

    def changed(*args):
        worker.write_text("# after", encoding="utf-8")
        return box(*args)

    monkeypatch.setattr(Native, "draw", changed)
    result = sweep.sweep(SINGLE, draw=True, all_steps=True, checks=CHECKS)
    assert not result["ok"] and not result["requirements_verified"] and "evidence" not in result


def test_cli_detects_program_changes_during_a_sweep(complete, monkeypatch, tmp_path: Path, capsys) -> None:
    program = tmp_path / "part.py"
    program.write_text(SINGLE, encoding="utf-8")

    def changed(*args):
        program.write_text(SINGLE + "\n", encoding="utf-8")
        return box(*args)

    monkeypatch.setattr(Native, "draw", changed)
    assert sweep.main([str(program), "--draw", "--all-steps", "--requirements", json.dumps(CHECKS)]) == 1
    assert "evidence" not in json.loads(capsys.readouterr().out)


def test_a_checksum_alone_cannot_replace_every_case(complete) -> None:
    record = complete.pop("evidence")
    complete["trials"].pop()
    record["report_sha256"] = sweep._digest(complete)
    complete["evidence"] = record
    assert not sweep.matches(complete, SINGLE, CHECKS)


@pytest.mark.parametrize("change", [
    {"metric": "size_y"}, {"part": "Wrong"}, {"x": 1}, {"min": 0}, {"max": None},
    {"measured": True}, {"measured": None}, {"measured": 50}, {"unit": "cm"}, {"code": "size_outside_limits"},
])
def test_freshly_recorded_bad_measurements_are_rejected(complete, change, monkeypatch) -> None:
    reading = {**complete["trials"][0]["measurements"][0], **change}
    monkeypatch.setattr(sweep.requirements, "evaluate", lambda *_: [reading])
    report = sweep.sweep(SINGLE, draw=True, all_steps=True, checks=CHECKS)
    assert not report["requirements_verified"] and "evidence" not in report
    record = complete.pop("evidence")
    complete["trials"][0]["measurements"] = [reading]
    record["report_sha256"] = sweep._digest(complete)
    complete["evidence"] = record
    assert not sweep.matches(complete, SINGLE, CHECKS)


def test_sampled_unmeasured_adjusted_or_skipped_ranges_do_not_get_evidence(complete, monkeypatch) -> None:
    for options in ({"all_steps": True}, {"all_steps": True, "draw": True}, {"draw": True, "checks": CHECKS}):
        assert "evidence" not in sweep.sweep(SINGLE, **options)
    for change in ({"notes": ("rounded",)}, {"sizes": {"copies": 1}}, {"edits": ("resize",)}):
        monkeypatch.setattr(Native, "draw", lambda *args, change=change: box(*args)._replace(**change))
        result = sweep.sweep(SINGLE, draw=True, all_steps=True, checks=CHECKS)
        assert not result["requirements_verified"] and "evidence" not in result


def test_verification_reads_a_bounded_report_without_running_cad(complete, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(Native, "draw", lambda *args: pytest.fail("verification ran a worker"))
    program, report = tmp_path / "part.py", tmp_path / "record.json"
    program.write_bytes(SINGLE.encode())  # Preserve the measured line endings on Windows too.
    report.write_text(json.dumps(complete), encoding="utf-8")
    args = [str(program), "--verify", str(report), "--requirements", json.dumps(CHECKS)]
    assert sweep.main(args) == 0
    assert json.loads(capsys.readouterr().out)["ok"]
    program.write_bytes(SINGLE.replace("\n", "\r\n").encode())
    assert sweep.main(args) == 1
    assert not json.loads(capsys.readouterr().out)["ok"]
    program.write_bytes(SINGLE.encode())
    for bad in ("[]", "null", "{", "{}"):
        report.write_text(bad, encoding="utf-8")
        assert sweep.main(args) == 1


@draws
def test_real_slider_sweep_round_trips_after_cad() -> None:
    checks = deepcopy(CHECKS)
    result = sweep.sweep(SINGLE, draw=True, all_steps=True, checks=checks, corners=True)
    checks.clear()
    assert sweep.matches(json.loads(json.dumps(result)), SINGLE, CHECKS, corners=True)
