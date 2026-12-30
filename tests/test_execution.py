"""A specialized draw still goes through the same isolated job and validation."""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pytest
from conftest import Ask, draws
from test_size import saved, spans
from test_vessel import VESSEL

from open_maker.designs import Designs
from open_maker.edits import Edit
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import size_mm
from open_maker.engine.native import Native
from open_maker.engine.program import direct_mesh
from open_maker.engine.stl import read_stl_bytes
from open_maker.server import Maker

SHORT = """
PARAMS = {"n":{"value":3,"kind":"count","min":1,"max":5,"step":1,"label":"Turns"}}
def build(p):
    return maker_coil(height=40, radius=10, wire_radius=1, turns=p["n"])
"""


def test_only_standalone_recipes_can_skip_loading_the_kernel() -> None:
    assert direct_mesh(SHORT)
    assert not direct_mesh("from build123d import *\n" + SHORT)
    assert not direct_mesh("def maker_coil(**args): return 1\n" + SHORT)
    assert not direct_mesh(SHORT.replace("maker_coil", "Box"))
    assert not direct_mesh(SHORT.replace("return maker_coil", "return 2 * maker_coil"))
    assert not direct_mesh(SHORT.replace("return maker_coil", "import build123d\n    return maker_coil"))


@draws
def test_direct_worker_is_fresh_and_does_not_consume_the_next_cad_worker(engine: Native) -> None:
    rough = engine.rough(SHORT, {"n": 2})
    assert rough and rough.triangles
    second = engine.rough(SHORT, {"n": 3})
    assert second and second.triangles != rough.triangles
    engine._boxes._open_ahead()
    spare = engine._boxes._ahead
    assert spare is not None
    first = engine.draw(SHORT, {"n": 2})
    assert engine._boxes._ahead is spare
    assert first.triangles != rough.triangles
    other = engine.draw(SHORT, {"n": 3})
    assert other.stl != first.stl
    assert engine.draw(SHORT, {"n": 2}).stl == first.stl
    normal = engine.draw("from build123d import *\n" + SHORT, {"n": 2})
    assert normal.stl == first.stl


@draws
def test_invalid_recipe_is_rejected_and_next_draw_recovers(engine: Native) -> None:
    for expr in ("True", "1.1", "1e309", "'2'"):
        with pytest.raises(MakerError) as error:
            engine.draw(SHORT.replace('p["n"]', expr))
        assert "turns" in (error.value.traceback or "")
    with pytest.raises(MakerError) as error:
        engine.draw(SHORT.replace("turns=", "count="))
    assert "named arguments" in (error.value.traceback or "")
    assert engine.draw(SHORT).triangles


@draws
def test_size_edit_and_step_export_use_matching_units(engine: Native) -> None:
    a = size_mm(engine.draw(SHORT).triangles)
    edits = [Edit(1, "scale", {"percent": 150})]
    large = engine.draw(SHORT, edits=edits)
    assert size_mm(large.triangles) == pytest.approx([value * 1.5 for value in a], abs=0.04)
    assert engine.step(SHORT, {}, "Coil", edits).startswith(b"ISO-10303-21;")


@draws
def test_scaled_recipe_still_uses_fresh_direct_jobs(engine: Native) -> None:
    engine._boxes._open_ahead()
    spare = engine._boxes._ahead
    assert spare
    large = [Edit(1, "scale", {"percent": 180})]
    first = engine.draw(SHORT, edits=large)
    assert engine._boxes._ahead is spare
    preview = engine.rough(SHORT, {}, edits=large)
    assert preview and size_mm(preview.triangles) == pytest.approx(size_mm(first.triangles), abs=0.05)
    small = engine.draw(SHORT, edits=[Edit(1, "scale", {"percent": 50})])
    assert size_mm(first.triangles) == pytest.approx([v * 3.6 for v in size_mm(small.triangles)], abs=0.05)
    assert engine.draw(SHORT, edits=large).stl == first.stl


@draws
@pytest.mark.parametrize("source", [SHORT, VESSEL])
def test_direct_recipes_survive_save_reopen_and_scaled_exports(ask: Ask, maker: Maker, source: str) -> None:
    design = maker.designs.new("Recipe")
    drawing = maker.engine.draw(source)
    maker.designs.add(design, drawing, "First")
    version = saved(ask, maker, design, 125)
    reopened = Designs(maker.designs.folder, maker.settings.mark_key())
    design = reopened.open(design.id)
    old, updated = (reopened.version(design, n) for n in (1, 2))
    assert updated.code == old.code == source
    assert updated.edits == version.edits
    assert old.size_mm == size_mm(drawing.triangles)
    assert updated.size_mm == pytest.approx([1.25 * v for v in old.size_mm], abs=0.06)
    assert size_mm(reopened.triangles(design, updated)) == updated.size_mm
    address = f"/api/designs/{design.id}/2"
    status, content = ask(f"{address}.stl")
    assert status == 200
    assert size_mm(read_stl_bytes(content)[1]) == updated.size_mm
    status, content = ask(f"{address}.3mf")
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(content)) as file:
        model = file.read("3D/3dmodel.model").decode()
    points = [tuple(map(float, point)) for point in re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', model)]
    assert spans(points) == pytest.approx(updated.size_mm, abs=0.002)
    status, step = ask(f"{address}.step")
    assert status == 200 and step.startswith(b"ISO-10303-21;")


def test_design_instructions_offer_only_explicit_recipes() -> None:
    instructions = (Path(__file__).parents[1] / "open_maker/ai/instructions.md").read_text(encoding="utf-8")
    assert all(name in instructions for name in ("maker_coil(", "maker_vessel(", "maker_copies("))
    assert "Preserve existing construction on edits." in instructions


@draws
def test_size_is_independent_of_the_loading_hint(engine: Native) -> None:
    edits = [Edit(1, "scale", {"percent": 200})]
    with_import = "import math\n" + SHORT
    assert engine.draw(with_import, edits=edits).stl == engine.draw(SHORT, edits=edits).stl
    too_tall = with_import.replace("height=40", "height=6000")
    with pytest.raises(MakerError) as error:
        engine.draw(too_tall, edits=edits)
    assert "10,000" in (error.value.traceback or "")


def test_worker_selection_accounts_for_edits_and_rounded_loft_enlargement() -> None:
    from open_maker.engine.program import ROUNDED_LOFT, direct_worker

    def scale(percent: int) -> list[dict]:
        return [{"kind": "scale", "numbers": {"percent": percent}}]

    assert direct_worker(SHORT, scale(300))
    assert not direct_worker(SHORT, scale(100) + scale(120))
    assert not direct_worker(SHORT, [{"kind": "another"}])
    assert direct_worker(ROUNDED_LOFT + "pass", scale(200))
    assert not direct_worker(ROUNDED_LOFT + "pass", scale(201))
