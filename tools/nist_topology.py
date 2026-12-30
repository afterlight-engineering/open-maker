"""Read the STEP topology before meshing, only in the benchmark's locked reader."""

import json
import sys
from collections import Counter
from pathlib import Path

from nanocct.BRep import BRep_Tool
from nanocct.BRepCheck import BRepCheck_Analyzer
from nanocct.IFSelect import IFSelect_RetDone
from nanocct.STEPControl import STEPControl_Reader
from nanocct.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_SOLID
from nanocct.TopExp import TopExp_Explorer
from nanocct.TopLoc import TopLoc_Location
from nanocct.TopoDS import Face


def inspect(file: str) -> dict:
    reader = STEPControl_Reader()
    if reader.ReadFile(file) != IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError("No STEP geometry was read.")
    shape = reader.OneShape()
    if shape.IsNull():
        raise ValueError("The STEP file is empty.")
    check = BRepCheck_Analyzer(shape)
    solids = sum(1 for _ in TopExp_Explorer(shape, TopAbs_SOLID))
    issues: Counter[str] = Counter()
    faces = triangulated_only = 0
    for kind in (TopAbs_SOLID, TopAbs_SHELL, TopAbs_FACE):
        for item in TopExp_Explorer(shape, kind):
            for status in check.Result(item).Status():
                if status.name != "BRepCheck_NoError":
                    issues[status.name] += 1
            if kind == TopAbs_FACE:
                faces += 1
                face = Face(item)
                if BRep_Tool.Surface_s(face) is None and BRep_Tool.Triangulation_s(face, TopLoc_Location()) is not None:
                    triangulated_only += 1
    return {
        "native_valid": solids > 0 and faces > 0 and check.IsValid(),
        "solids": solids, "faces": faces, "triangulated_only": triangulated_only, "issues": issues,
    }


if __name__ == "__main__":
    Path("answer").write_text(json.dumps(inspect(sys.argv[1])))
