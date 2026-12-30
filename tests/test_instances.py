"""Translations of a single component still reach the normal validation and export paths."""

from __future__ import annotations

import numpy as np
import pytest
from conftest import draws

from open_maker.edits import Edit
from open_maker.engine.closed import is_closed
from open_maker.engine.errors import MakerError
from open_maker.parts import named
from open_maker.server import Maker

COPIES = """from build123d import *
PARAMS={"gap": {"value":20, "min":12, "max":30, "step":1, "label":"Gap"}}
def build(p):
    g=p["gap"]
    peg=Pos(1,2,3)*Cylinder(3,6)
    pts={"Left":(-g,0,0), "Right":[g,0,0], "Spare":(0,g,0)}
    parts=maker_copies(peg,pts)
    parts["Right"]={"shape":parts["Right"], "opens":{"up":10}}
    return parts
"""


@draws
def test_placed_cylinders_keep_their_offsets_names_and_scale(maker: Maker) -> None:
    for gap in (12, 30):
        preview = maker.engine.rough(COPIES, {"gap": gap})
        assert preview is not None
        pieces = named.divided(preview.parts, preview.triangles)
        final = maker.engine.draw(COPIES, {"gap": gap})
        for group in (pieces, final.parts):
            assert [item.name for item in group] == ["Left", "Right", "Spare"]
            for part, offset in zip(group, ((-gap, 0, 0), (gap, 0, 0), (0, gap, 0)), strict=True):
                assert is_closed(part.triangles)
                v = np.asarray(part.triangles).reshape(-1, 3) - offset - [1, 2, 3]
                np.testing.assert_allclose(np.linalg.norm(v[:, :2], axis=1), 3, atol=0.0001)
                np.testing.assert_allclose([v[:, 2].min(), v[:, 2].max()], [-3, 3])
    scale = [Edit(1, "scale", {"percent": 125})]
    ordinary = COPIES.replace("maker_copies(peg,pts)", "{name: Pos(*offset)*peg for name, offset in pts.items()}")
    scaled = maker.engine.draw(COPIES, edits=scale)
    assert scaled.parts == maker.engine.draw(ordinary, edits=scale).parts
    assert scaled.parts[1].opens == {"to": "up", "by": 12.5}
    step = maker.engine.step(COPIES, {}, "Pegs", scale)
    assert step.count(b"MANIFOLD_SOLID_BREP") == 3
    for name in (b"Left", b"Right", b"Spare"):
        assert b"Pegs " + name in step


@draws
def test_multiple_prototypes_and_a_regular_part_can_share_a_drawing(maker: Maker) -> None:
    program = """from build123d import *
PARAMS={"span":{"value":2,"min":1,"max":3,"step":1,"label":"Span"}}
def build(p):
    blocks=maker_copies(Box(p["span"],4,6),{"A":(0,0,0),"B":(10,0,0),"C":(20,0,0)})
    pegs=maker_copies(Box(1,1,1),{"D":(30,0,0),"E":(40,0,0)})
    return {"A":blocks["A"],"B":blocks["B"],"D":pegs["D"],"E":pegs["E"],"F":Box(2,2,2),"C":blocks["C"]}
"""
    parts = maker.engine.draw(program).parts
    assert [p.name for p in parts] == list("ABDEFC")
    widths = [np.ptp(np.asarray(p.triangles).reshape(-1, 3), axis=0).tolist() for p in parts]
    assert widths == [[2, 4, 6], [2, 4, 6], [1, 1, 1], [1, 1, 1], [2, 2, 2], [2, 4, 6]]


@draws
def test_invalid_offsets_never_yield_an_empty_or_partial_drawing(maker: Maker) -> None:
    build = COPIES.partition("    pts=")[0]
    for positions in ("{}", '{"A":(0,0,0),"B":(0,1)}', '{"A":(True,0,0)}', '{"A":(1e400,0,0)}'):
        with pytest.raises(MakerError) as caught:
            maker.engine.draw(build + f"    return maker_copies(peg,{positions})")
        assert caught.value.code == "not_drawn"
        assert "offsets" in str(caught.value.traceback)
