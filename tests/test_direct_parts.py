"""Only part lists with plain translations may skip the full drawing library."""

from __future__ import annotations

import pytest
from conftest import draws

from open_maker.engine.errors import MakerError
from open_maker.engine.native import Native
from open_maker.engine.program import direct_parts

START = """from build123d import *
PARAMS = {"n":{"value":3, "min":1, "max":102, "step":1, "kind":"count", "label":"Pieces"}}
def build(p):
"""
BLOCKS = START + """    blocks = [Box(4, 5, i+1, align=(Align.MIN, Align.CENTER, Align.MIN)) for i in range(4)]
    return {"Piece " + str(i): Pos(i*8.25,0,0)*blocks[i%4] for i in range(p["n"])}
"""
BALLS = START + """    pieces = {"Base": Pos(-10,0,-1)*Box(4,8,2)}
    ball = Sphere(3.25)
    for i in range(p["n"]):
        pieces["Ball " + str(i)] = Pos(i*8.1,1.2,3.25)*ball
    return pieces
"""
PINS = START + """    pins = {}
    offsets = {}
    for i in range(p["n"]):
        offsets["Pin " + str(i)] = (16*i,0,7)
    pins.update(maker_copies(Cylinder(3,14), offsets))
    return pins
"""
ARM = START + """    base = Box(8,8,8)
    arm = Pos(0,17,p["n"]/2)*Box(2,3,p["n"])
    return {"Base":base,"Arm":{"shape":arm,"on":"Base","bends":{"round":[(0,17,0),(0,18,0)],"from":-30,"to":80,"at":10,"label":"Turn"}}}
"""


FITTED = START + """    low = (Align.CENTER,Align.CENTER,Align.MIN)
    case = Box(26, 20, 10, align=low) - Pos(0,0,2) * Box(22, 16, 10, align=low)
    lid = Pos(0,0,10) * Box(26,20,2,align=low) + Pos(0,0,8) * Box(21,15,3,align=low)
    return {"Case":case,"Lid":{"shape": lid, "opens":{"up":20}}}
"""
SPLIT = START + """    cut = Box(12,6,2) - Pos(0,0,0)*Box(2,12,4)
    return {"Halves":cut, "Stop":Pos(0,10,0)*Box(2,2,2)}
"""


@pytest.mark.parametrize("code", [
    BALLS.replace("Sphere(3.25)", "Sphere(3.25,90)"), BALLS.replace("Sphere(3.25)", "Cylinder(2,4,rotation=(20,0,0))"),
    BALLS.replace("Sphere(3.25)", "Box(7,7,7) - Cylinder(2,3)"),
    BALLS.replace("Sphere(3.25)", "Box(7,7,7) - Box(1,2,3) - Box(4,5,6)"),
    BALLS.replace("Sphere(3.25)", "Sphere(3.25).scale(2)"), BALLS.replace("return pieces", "return ball"),
    BALLS.replace("return pieces", "return {str(ball):ball}"),
    BALLS.replace("ball = Sphere(3.25)", "Sphere = Box\n    ball = Sphere(3,3,3)"),
    BALLS.replace("return pieces", "return {str(i):ball for i in range(8) if i != 3}"),
    "import math\n" + ARM, BLOCKS.replace("Align.MIN", "Align.NONE"),
    BALLS.replace("Pos(i*8.1,1.2,3.25)*ball", "[Box(2,3,4) for j in range(2)]").replace("Sphere(3.25)", "Pos(1,2,3)*Sphere(3.25)"),
    BALLS.replace("return pieces", 'return {"Group":[Box(i,2,3) for i in range(1,3)]}'),
    PINS.replace("(16*i,0,7)", "(Align.MIN,Align.MAX,Align.MIN)"),
    PINS.replace("offsets = {}", 'offsets = {"A":(Align.MAX,Align.MIN,Align.CENTER)}'),
])
def test_operations_with_other_meanings_keep_the_full_kernel(code: str) -> None:
    assert not direct_parts(code)


@draws
@pytest.mark.parametrize(("code", "n"), [(BALLS, 5), (BLOCKS, 101), (PINS, 4), (ARM, 11), (FITTED, 2), (SPLIT, 2)])
def test_translated_parts_match_the_full_kernel(engine: Native, code: str, n: int) -> None:
    baseline = "import math\n" + code
    assert direct_parts(code)
    assert not direct_parts(baseline)
    hand = {"n": n}
    before = engine.draw(baseline, hand)
    after = engine.draw(code, hand)
    assert after.parts == before.parts
    assert after.notes == before.notes
    assert after.stl == before.stl
    assert engine.rough(code, hand) == engine.rough(baseline, hand)


@draws
def test_cut_away_everything_fails_and_next_draw_succeeds(engine: Native) -> None:
    empty = SPLIT.replace("Box(2,12,4)", "Box(20,12,4)")
    assert direct_parts(empty)
    for code in (empty, "import math\n" + empty):
        with pytest.raises(MakerError) as caught:
            engine.draw(code)
        assert caught.value.code == "not_drawn"
    assert len(engine.draw(SPLIT).parts) == 2


@draws
def test_assembly_release_uses_an_already_loaded_empty_box_once() -> None:
    engine = Native()
    try:
        cold = engine.draw(BALLS, {"n": 3})
        assert engine._boxes._ahead is None
        engine._boxes._open_ahead()
        ready = engine._boxes._ahead
        assert ready
        ready.load()
        assert engine.rough(BALLS, {"n": 3})
        assert engine._boxes._ahead is ready
        final = engine.draw(BALLS, {"n": 3})
        assert engine._boxes._ahead is not ready
        assert final.parts == cold.parts and final.stl == cold.stl
    finally:
        engine.close()


def test_parallel_first_pass_does_not_suppress_finer_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib.util
    import sys
    import types

    from open_maker.engine import box

    spec = importlib.util.spec_from_file_location("run_design", box.RUNNER)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    for module in ("nanocct.StlAPI", "OCP.StlAPI"):
        writes = types.ModuleType(module)
        writes.StlAPI_Writer = lambda: types.SimpleNamespace(Write=lambda *_: True)
        monkeypatch.setitem(sys.modules, module, writes)
    made = []
    part = runner._Primitive(None)
    part.first_mesh = 100
    monkeypatch.setattr(runner, "_mesh", lambda _part, *step: made.append(step) or 300)
    assert runner._export(part, "x.stl", plenty=200)
    # The initial mesh needs no repeat until a finer mesh proves too dense.
    assert made == [runner.EXPORT_STEPS[1], runner.EXPORT_STEPS[2]]
