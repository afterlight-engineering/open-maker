"""Checks belong to the final triangles, with every rotation, offset and scale already applied."""

from __future__ import annotations

import math

import pytest
from test_in_use import block, moved

from open_maker.engine import requirements
from open_maker.engine.errors import MakerError
from open_maker.engine.requirements import SCHEMA, evaluate, validate
from open_maker.parts.named import Part

WIDTH = {"metric": "size_x", "max": 10}
COUNT = {"metric": "part_count", "min": 1}
SHAPE = block((0, 0, 0), (10, 7, 2))


def test_part_counts_do_not_inherit_the_millimetre_limit() -> None:
    checks = [{"metric": "part_count", key: 1_000_001} for key in ("min", "max")]
    assert validate(checks) == checks
    assert [r["status"] for r in evaluate(checks, SHAPE.tolist(), ())] == ["fail", "pass"]
    for key in ("min", "max"):
        assert "maximum" not in SCHEMA["items"]["properties"][key]
        with pytest.raises(MakerError):
            validate([{"metric": "size_x", key: 1_000_001}])


def test_tool_schema_names_the_supported_metrics_and_bounds_the_request() -> None:
    assert SCHEMA["type"] == "array" and (SCHEMA["minItems"], SCHEMA["maxItems"]) == (1, 12)
    item = SCHEMA["items"]
    assert item["required"] == ["metric"] and item["additionalProperties"] is False
    assert set(item["properties"]["metric"]["enum"]) == {"size_x", "size_y", "size_z", "part_count", "clear_diameter_z", "floor_thickness_z", "pocket_depth_z"}


OPENING = {"metric": "clear_diameter_z", "x": 0, "y": 0, "min": 3.9, "max": 4.1}


def test_projected_clearance_requires_an_open_path_through_every_layer() -> None:
    rim = [face for low, high in [((-5, -4, 0), (-2, 4, 2)), ((2, -4, 0), (5, 4, 2)),
                                  ((-2, -4, 0), (2, -2, 2)), ((-2, 2, 0), (2, 4, 2))]
           for face in block(low, high).tolist()]
    cap = block((-5, -4, 3), (5, 4, 4)).tolist()
    checks = [OPENING, {**OPENING, "part": "Mount"}, {**OPENING, "part": "Mount", "x": -1}]
    results = evaluate(checks, rim + cap, (Part("Mount", rim), Part("Cover", cap)))
    assert [r["measured"] for r in results] == pytest.approx([0, 4, 2])
    assert [r["status"] for r in results] == ["fail", "pass", "fail"]
    # Removing a side must not turn a through hole into a passing external gap.
    assert evaluate([OPENING], rim[:-12], ())[0]["status"] == "not_checked"


def test_projected_clearance_moves_with_the_saved_pose() -> None:
    faces = block((2, 0, 0), (10, 8, 2)).tolist()
    joint = {"label": "Swing", "round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 120, "at": 90}
    results = evaluate([{**OPENING, "x": -4, "y": 6}, {**OPENING, "x": 6, "y": 4}], faces, (Part("Arm", faces, bends=joint),))
    assert results[0]["measured"] == 0 and results[1]["status"] == "not_checked"


@pytest.mark.parametrize("spec", [
    {**WIDTH, "x": 2}, {**COUNT, "y": 3}, {"metric": "clear_diameter_z", "x": 0, "min": 1},
    {**OPENING, "y": True}, {**OPENING, "x": 1e10}, {**OPENING, "x": math.nan}, {**OPENING, "min": 0},
])
def test_bad_projected_measurements(spec) -> None:
    with pytest.raises(MakerError):
        validate([spec])


def test_a_bent_arm_carries_its_child_and_changes_the_whole_design_bounds() -> None:
    joint = {"label": "Elbow", "round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 120, "at": 90}
    arm = Part("Arm", SHAPE.tolist(), bends=joint)
    tip = Part("Tip", (SHAPE + (10, 0, 0)).tolist(), on="Arm")
    base = Part("Base", SHAPE.tolist())
    checks = [{"metric": "size_x", "min": 17}, {"metric": "size_y", "max": 19}, {**WIDTH, "part": "Tip"}]
    results = evaluate(checks, arm.triangles + tip.triangles + base.triangles, (arm, tip, base))
    assert [r["measured"] for r in results] == pytest.approx([17, 20, 7])
    assert [r["status"] for r in results] == ["pass", "fail", "pass"]


def test_limits_in_order_on_the_final_design_and_its_named_parts() -> None:
    arm = Part("Arm", moved(SHAPE * 1.5, math.pi / 2, x=40, z=-3).tolist())
    base = Part("Base", SHAPE.tolist())
    checks = [
        {"metric": "size_x", "min": 40, "max": 40},
        {"metric": "size_y", "part": "Arm", "min": 15},
        {"metric": "size_z", "part": "Arm", "max": 2.99},
        {**WIDTH, "part": "Base"},
        {**COUNT, "max": 1},
    ]
    results = evaluate(checks, arm.triangles + base.triangles, (arm, base))
    assert [r["status"] for r in results] == ["pass", "pass", "fail", "pass", "fail"]
    assert [r["measured"] for r in results] == pytest.approx([40, 15, 3, 10, 2])
    assert [r["unit"] for r in results] == ["mm", "mm", "mm", "mm", "parts"]
    assert [r.get("part") for r in results] == [None, "Arm", "Arm", "Base", None]
    assert results[2]["code"] == "size_outside_limits"
    assert results[2]["hint"] and results[4]["hint"]
    for check, result in zip(checks, results, strict=True):
        assert result["metric"] == check["metric"]
        assert result["min"] == check.get("min")
        assert result["max"] == check.get("max")


def test_unlabelled_design_is_one_part_even_with_separate_solids() -> None:
    triangles = SHAPE.tolist() + (SHAPE + 50).tolist()
    checks = [{**COUNT, "max": 1}, {"metric": "part_count", "min": 2}, {**WIDTH, "part": "Box"}]
    one, two, box = evaluate(checks, triangles, ())
    assert one["status"] == "pass" and one["measured"] == 1
    assert two["status"] == "fail" and two["code"] == "part_count_outside_limits"
    assert box["status"] == "not_checked" and box["measured"] is None


def test_names_have_to_match_exactly() -> None:
    part = Part("Líd", SHAPE.tolist())
    wrong, right = evaluate([{**WIDTH, "part": name} for name in ("líd", "Líd")], part.triangles, (part,))
    assert wrong["code"] == "part_not_found" and wrong["status"] == "not_checked" and wrong["hint"]
    assert right["measured"] == 10 and right["status"] == "pass"


def test_float32_endpoints_allow_only_roundoff_and_do_not_use_display_rounding() -> None:
    exact = {"metric": "size_z", "min": 0.1, "max": 0.1}
    for height, status in ((0.1, "pass"), (0.10004, "fail"), (0.09996, "fail")):
        mesh = block((0, 0, 0), (1, 1, height)).astype("float32").tolist()
        result, = evaluate([exact], mesh, ())
        assert result["status"] == status
        assert result["measured"] == max(p[2] for f in mesh for p in f)
        assert requirements.passed([exact], [result]) is (status == "pass")


def test_passing_measurements_match_in_order_with_no_substitutions() -> None:
    checks = [WIDTH, COUNT]
    rows = evaluate(checks, SHAPE.tolist(), ())
    assert requirements.passed(checks, rows)
    assert not requirements.passed(checks, rows[::-1])
    assert not requirements.passed(checks, [])
    assert not requirements.passed(checks, [rows[0], {"status": "pass"}])
    for wrong in (1.5, True, math.nan, "1"):
        assert not requirements.passed(checks, [rows[0], {**rows[1], "measured": wrong}])


@pytest.mark.parametrize("broken", [None, [], [()], [[(0, 0, 0)] * 3] * 4, (SHAPE * math.nan).tolist(),
                                    [(("a", 3, 4), (1, 2, 3), (1, 5, 6))] * 4])
def test_unusable_mesh_never_passes_including_part_count(broken) -> None:
    for result in evaluate([WIDTH, COUNT], broken, ()):
        assert result["status"] == "not_checked" and result["measured"] is None and result["hint"]


def test_part_data_has_to_belong_to_the_mesh() -> None:
    for parts in ((Part("Arm", []),), (Part("Arm", (SHAPE * 2).tolist()),)):
        for result in evaluate([COUNT, {**WIDTH, "part": "Arm"}], SHAPE.tolist(), parts):
            assert result["status"] == "not_checked"


def test_missing_and_circular_supports_and_broken_joints_cannot_pass() -> None:
    one = Part("A", SHAPE.tolist(), on="B")
    two = Part("B", (SHAPE + 12).tolist(), on="A")
    bent = one._replace(on=None, bends={"round": [[0, 0, 0]] * 2, "at": 0, "from": 0, "to": 90})
    for parts in ((one,), (one, two), (bent,)):
        count, = evaluate([COUNT], [face for part in parts for face in part.triangles], parts)
        assert count["status"] == "not_checked"


def test_a_long_part_is_measured_to_its_very_last_face() -> None:
    mount = Part("Mount", SHAPE.tolist())
    joint = {"round": [[0, 0, 0], [0, 0, 1]], "from": 0, "to": 90, "at": 90}
    arm = Part("Arm", [face for n in range(180) for face in (SHAPE + (12 * n, 0, 0)).tolist()], bends=joint)
    checks = [{"metric": "size_y", "part": "Arm", "min": 2158}]
    result, = evaluate(checks, mount.triangles + arm.triangles, (mount, arm))
    assert result["measured"] == pytest.approx(2158) and result["status"] == "pass"


def test_no_measurement_on_a_mesh_larger_than_the_worker_could_return() -> None:
    result, = evaluate([COUNT], SHAPE.tolist() * 44_000, ())
    assert result["status"] == "not_checked"


def test_twelve_checks_fit_and_validation_keeps_the_callers_values_unchanged() -> None:
    raw = [WIDTH.copy() for _ in range(12)]
    assert validate(raw) == raw
    assert len(evaluate(raw, SHAPE.tolist(), ())) == 12
    assert raw == [WIDTH] * 12


@pytest.mark.parametrize("raw", [
    None, {}, WIDTH, [], [WIDTH] * 13, [WIDTH, None], ["size_x"], [{"min": 1}], [{"metric": "size_y"}],
    [{**WIDTH, "metric": "volume"}], [{**WIDTH, "metric": []}], [{**WIDTH, "min": 11}], [{**WIDTH, "min": -1}],
    [{**WIDTH, "unexpected": 1}], [{**COUNT, "part": "Box"}], [{**COUNT, "min": 2.4}], [{**COUNT, "max": 0}],
    [{**COUNT, "min": 0}], *[[{**WIDTH, "part": p}] for p in (None, False, [], "", " ", " Lid", "A\nB", "x"*41)],
    *[[{**WIDTH, "max": x}] for x in (False, True, None, "5", [], math.nan, math.inf, -math.inf, 10**400, 1_000_001)],
])
def test_bad_contracts_are_rejected_before_any_measurement(raw) -> None:
    with pytest.raises(MakerError) as error:
        evaluate(raw, [], ())
    assert (error.value.status, error.value.code) == (422, "bad_requirements")


@pytest.mark.parametrize("count", [12, 13, 24, 48, 99, 100, 101])
def test_count_and_last_piece_on_large_assemblies(count: int) -> None:
    parts = [Part(f"Pad {i}", (SHAPE + [12 * i, 0, 0]).tolist()) for i in range(count)]
    checks = [{**COUNT, "min": count, "max": count}, {**WIDTH, "part": parts[-1].name}]
    triangles = [triangle for part in parts for triangle in part.triangles]
    total, width = evaluate(checks, triangles, parts)
    assert total["status"] == "pass" and total["measured"] == count
    assert width["status"] == "pass" and width["measured"] == 10
