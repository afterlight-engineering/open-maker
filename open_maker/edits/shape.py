"""Carries out what somebody changed by hand, on the shape that the program drew.

This file runs inside the locked box. Nothing of Open Maker can be read in there, so its text is handed in with the job
(:mod:`open_maker.engine.native`). That is why it imports the drawing library and nothing else.
"""

from __future__ import annotations

from build123d import Part

try:
    from nanocct import TopoDS
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_Transform
    from nanocct.gp import gp_Pnt, gp_Trsf
except ModuleNotFoundError:
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.gp import gp_Pnt, gp_Trsf  # pyright: ignore[reportAttributeAccessIssue]
    from OCP.TopoDS import TopoDS


def on_a_design(given, edits, solid):
    """What a program gave back, with these edits: one shape, or several parts by their names, each with what the program says about it.

    ``solid`` makes a part of whatever shape a program gives back.
    """

    if not isinstance(given, dict):
        return carry_out(solid(given), edits)
    parts = {name: dict(one) if isinstance(one, dict) else {"shape": one} for name, one in given.items()}
    if not all("shape" in one for one in parts.values()):
        return given  # the runner says what is wrong with it
    for name, one in parts.items():
        one["shape"] = carry_out(solid(one["shape"], f'The part "{name}" must be'), edits)
        for edit in edits:
            one.update({what: _larger(one[what], edit["numbers"]["percent"] / 100, what) for what in ("opens", "bends") if one.get(what)})
    return parts


def carry_out(part, edits):
    shape = part.wrapped
    for edit in edits:
        shape = DOES[edit["kind"]](shape, edit)
    return Part(TopoDS.Compound(shape))


def _larger(said, by, what):
    """What the program says about a part, when all of it grows: lengths and places do, and angles don't."""

    if isinstance(said, (int, float)):
        return said if isinstance(said, bool) else said * by
    if isinstance(said, dict):
        return {name: one if name == "turn" or (what == "bends" and name != "round") else _larger(one, by, name) for name, one in said.items()}
    return said if isinstance(said, str) else [_larger(one, by, what) for one in said]


def _scale(shape, edit):
    by = gp_Trsf()
    by.SetScale(gp_Pnt(0, 0, 0), edit["numbers"]["percent"] / 100)
    return BRepBuilderAPI_Transform(shape, by, True).Shape()


DOES = {"scale": _scale}
