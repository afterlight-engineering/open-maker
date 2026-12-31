"""Run the published recipe as a normal user program, in the locked worker."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import draws

from open_maker.engine import requirements
from open_maker.engine.native import Native
from open_maker.engine.program import params_for, submitted, validate_source


def recipe() -> str:
    doc = (Path(__file__).resolve().parents[1] / "docs" / "component-recipes.md").read_text(encoding="utf-8")
    return submitted(doc.split("```python\n")[1].split("```")[0])


def test_mount_recipe_is_a_standalone_editable_design() -> None:
    schema = validate_source(recipe())
    assert params_for(schema, None) == {"height": 10, "bore": 4}
    assert set(schema) == {"height", "bore"}


@draws
@pytest.mark.parametrize(("height", "bore"), [(8, 3), (8, 5), (10, 4), (12, 3), (12, 5)])
def test_mounts_line_up_through_the_plate_and_cover(engine: Native, height: int, bore: int) -> None:
    result = engine.draw(recipe(), {"height": height, "bore": bore})
    assert [part.name for part in result.parts] == ["Base", "Cover"]
    assert not result.notes
    checks = [{"metric": "size_z", "min": height + 5, "max": height + 5},
              {"metric": "size_z", "part": "Base", "min": height + 3, "max": height + 3}]
    for x in (-12, 12):
        for part, target in (({}, bore), ({"part": "Cover"}, bore + 0.6)):
            checks.append({"metric": "clear_diameter_z", "x": x, "y": 0, "min": target - 0.06, "max": target + 0.01, **part})
    rows = requirements.evaluate(checks, result.triangles, result.parts)
    assert all(row["status"] == "pass" for row in rows), rows


@draws
def test_boss_can_be_drawn_by_itself(engine: Native) -> None:
    source = recipe().split("def build(")[0] + "def build(p):\n    return boss(p['height'], p['bore'])\n"
    result = engine.draw(source, {})
    rows = requirements.evaluate([{"metric": "clear_diameter_z", "x": 0, "y": 0, "min": 3.94, "max": 4.01},
                                  {"metric": "size_z", "min": 10, "max": 10}], result.triangles, result.parts)
    assert all(row["status"] == "pass" for row in rows)
