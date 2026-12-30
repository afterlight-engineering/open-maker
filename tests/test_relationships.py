"""New slider definitions and preserved versions take the same route to the drawing worker."""

from __future__ import annotations

import pytest
from conftest import TRAY, draws

from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native
from open_maker.engine.program import params_for, validate_source
from open_maker.server import Maker
from open_maker.turn import Turn

REPEATED = TRAY.replace('"value": 40', '"value": 55, "value": 40')
BOUND = '"max_from": "width", "max_factor": 0.5, "max_offset": -0.1'
PLATE = '''from build123d import *
PARAMS = {
    "radius": {"kind": "length", "value": 4, "min": 1, "max": 15, "step": 0.1, "label": "Radius",
               "max_from": "width", "max_factor": 0.5, "max_offset": -0.1},
    "width": {"value": 20, "min": 2, "max": 40, "step": 1, "label": "Width"},
}
def build(p):
    return Box(p["width"], 40, 2) - Cylinder(p["radius"], 6)
'''


@pytest.mark.parametrize(
    ("code", "name"),
    [
        (TRAY + "\nPARAMS = {}\n", "PARAMS"),
        (TRAY + "\nPARAMS: dict = {}\n", "PARAMS"),
        (TRAY.replace('"width": {', '"width": {}, "width": {'), "width"),
        (REPEATED, "value"),
    ],
)
def test_new_programs_name_the_duplicate_before_drawing(code: str, name: str, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(maker.engine, "draw", lambda *args, **kwargs: pytest.fail("Ambiguous program reached the engine"))
    design = maker.designs.new("Tray")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "A tray")
    result = turn.use("draw", {"program": code})
    assert result.failed and name in result.text and "line" in result.text
    with pytest.raises(MakerError, match=name):
        maker.post("/api/program", {"design": design.id, "code": code})
    assert not design.versions


@draws
def test_saved_programs_with_duplicate_keys_can_still_be_resized(maker: Maker) -> None:
    design = maker.designs.new("Tray")
    maker.designs.add(design, maker.engine.draw(REPEATED), "Legacy")
    saved = maker.post("/api/resize", {"design": design.id, "number": 1, "sizes": {"width": 45}})
    assert saved["version"]["size_mm"] == [45, 20, 10]
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Make it wider")
    assert not turn.use("resize", {"sizes": {"width": 50}}).failed
    assert turn.use("draw", {"program": REPEATED}).failed
    assert design.shown == 3


def test_only_linked_sliders_gain_fields_and_both_limits_apply() -> None:
    schema = validate_source(PLATE.replace(BOUND, '"max_from": "width"'))
    assert schema["radius"]["max_factor"] == 1 and schema["radius"]["max_offset"] == 0
    assert set(schema["width"]) == {"label", "min", "max", "step", "value"}
    assert params_for(schema, None) == {"radius": 4, "width": 20}
    with pytest.raises(MakerError) as error:
        params_for(schema, {"radius": 16, "width": 20})
    assert error.value.fields == {"radius": "Use 1 to 15 mm."}
    with pytest.raises(MakerError) as error:
        params_for(schema, {"radius": 5, "width": 4})
    assert error.value.fields == {"radius": "Use at most 4 mm for Width 4 mm."}


@pytest.mark.parametrize("rule", [
    '"max_from": "unknown"', '"max_from": "radius"', '"max_from": True', '"max_from": []',
    '"max_offset": 1', '"max_factor": 1', '"max_from": "width", "max_fator": 1',
    '"max_from": "width", "max_factor": False', '"max_from": "width", "max_factor": 0',
    '"max_from": "width", "max_factor": -1', '"max_from": "width", "max_factor": 1e999',
    '"max_from": "width", "max_offset": False', '"max_from": "width", "max_offset": -1e999',
    '"max_from": "width", "max_factor": 1e299',
])
def test_bad_rules_name_the_slider(rule: str) -> None:
    with pytest.raises(MakerError, match=r"PARAMS\.radius"):
        validate_source(PLATE.replace(BOUND, rule))


def test_rules_need_compatible_units_and_literal_numbers() -> None:
    with pytest.raises(MakerError, match="kind"):
        validate_source(PLATE.replace('"length"', '"angle"'))
    with pytest.raises(MakerError, match="literal"):
        validate_source(PLATE.replace("0.5", "float('0.5')"))


def test_relationships_check_supplied_values_once_without_computing_other_values() -> None:
    reciprocal = PLATE.replace('"label": "Width"', '"label": "Width", "max_from": "radius", "max_factor": 5')
    schema = validate_source(reciprocal)
    assert params_for(schema, {"width": 10, "radius": 4.9}) == {"width": 10, "radius": 4.9}
    with pytest.raises(MakerError) as error:
        params_for(schema, {"width": 21, "radius": 4})
    assert error.value.fields == {"width": "Use at most 20 mm for Radius 4 mm."}
    with pytest.raises(MakerError) as error:
        params_for(schema, {"width": 2, "radius": 1})
    assert error.value.fields and "Increase Width" in error.value.fields["radius"]
    with pytest.raises(MakerError) as error:
        params_for(schema, {"width": True, "radius": 1})
    assert error.value.fields == {"width": "Enter a finite number in millimetres."}


def test_a_decimal_boundary_does_not_round_the_input_and_counts_remain_whole() -> None:
    schema = validate_source(PLATE.replace("0.5", "0.7").replace("-0.1", "0"))
    assert params_for(schema, {"width": 3, "radius": 2.1})["radius"] == 2.1
    with pytest.raises(MakerError):
        params_for(schema, {"width": 3, "radius": 2.10001})
    counts = PLATE.replace('"length"', '"count"').replace('"value": 20', '"kind": "count", "value": 20').replace('"step": 0.1', '"step": 1')
    schema = validate_source(counts)
    assert type(params_for(schema, {"width": 10, "radius": 4.0})["radius"]) is int
    with pytest.raises(MakerError) as error:
        params_for(schema, {"width": 10, "radius": 5})
    assert error.value.fields == {"radius": "Use at most 4 for Width 10."}


def test_defaults_and_merged_edits_must_be_valid_before_any_build(engine: Native) -> None:
    invalid = PLATE.replace('"value": 20', '"value": 10').replace('"value": 4', '"value": 5')
    for attempt in (
        lambda: validate_source(invalid),
        lambda: engine.draw(invalid, {"radius": 3}),
        lambda: engine.rough(PLATE, {"width": 10, "radius": 5}),
        lambda: engine.draw(PLATE, {"width": 10, "radius": 5}),
        lambda: engine.step(PLATE, {"width": 10, "radius": 5}, "Plate"),
    ):
        with pytest.raises(MakerError) as error:
            attempt()
        assert error.value.code == "validation_error"
        assert error.value.fields == {"radius": "Use at most 4.9 mm for Width 10 mm."}


@draws
def test_manual_and_ai_edits_preserve_settings_and_report_the_pair(maker: Maker) -> None:
    design = maker.designs.new("Plate")
    first = {"design": design.id, "number": 1}
    maker.post("/api/program", {**first, "code": PLATE.replace(BOUND, "")})
    maker.post("/api/resize", {**first, "sizes": {"radius": 5}})
    linked = maker.post("/api/program", {**first, "code": PLATE})["version"]
    assert linked["sizes"]["radius"] == 5 and linked["schema"]["radius"]["max_from"] == "width"
    change = {"design": design.id, "number": 3, "sizes": {"width": 10}}
    for path in ("/api/moving", "/api/resize", "/api/unsaved"):
        with pytest.raises(MakerError) as error:
            maker.post(path, change)
        assert error.value.fields == {"radius": "Use at most 4.9 mm for Width 10 mm."}
    assert not design.unsaved
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Narrow it")
    result = turn.use("resize", {"sizes": {"width": 10}})
    assert result.failed and "radius: Use at most 4.9 mm" in result.text and design.shown == 3
    assert not turn.use("resize", {"sizes": {"width": 10, "radius": 4}}).failed
    saved = maker.designs.version(design, 4)
    assert saved.sizes == {"radius": 4, "width": 10} and saved.size_mm == [10, 40, 2]


@draws
def test_ai_preserves_typed_values_when_controls_are_relabelled_or_rebounded(maker: Maker) -> None:
    design = maker.designs.new("Plate")
    maker.designs.add(design, maker.engine.draw(PLATE, {"width": 22.7, "radius": 5.25}), "Edited")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Give the controls clearer names")
    revised = PLATE.replace('"Radius"', '"Bore radius"').replace('"step": 0.1', '"step": 0.5').replace('"max": 40', '"max": 45')
    assert not turn.use("draw", {"program": revised}).failed
    assert maker.designs.version(design, 2).sizes == {"width": 22.7, "radius": 5.25}
    # A tighter range conflicts with the actual radius. Do not silently reset it to 4.
    answer = turn.use("draw", {"program": revised.replace('"max": 15', '"max": 5')})
    assert answer.failed and "radius" in answer.text and design.shown == 2
    assert not turn.use("draw", {"program": revised.replace('"value": 4,', '"value": 5,')}).failed
    assert maker.designs.version(design, 3).sizes == {"width": 22.7, "radius": 5}
