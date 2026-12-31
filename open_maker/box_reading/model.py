"""Reads one 3D file inside its box: STL, 3MF, OBJ or STEP. It writes bare corners, and what the file says about itself.

    python model.py <file> <kind> <corners> <answer>

Somebody else made the file, so nothing outside the box ever reads it. What comes out are numbers in millimetres: ``corners``
holds nine of them for each triangle, as 32-bit floats, and ``answer`` is a line of JSON.
"""

from __future__ import annotations

import json
import math
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

# With more than this it is only measured: a picture of it would take too long.
MOST_TRIANGLES = 600_000
UNPACKED_BYTES = 400_000_000
IN_MM = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0, "inch": 25.4, "foot": 304.8, "meter": 1000.0}
NO_UNIT = "This kind of file has no unit. Its numbers are taken as millimetres."


class Unreadable(ValueError):
    pass


def stl(file: Path) -> tuple[np.ndarray, str]:
    data = file.read_bytes()
    count = int.from_bytes(data[80:84], "little") if len(data) >= 84 else 0
    if count and len(data) >= 84 + 50 * count:
        facets = np.frombuffer(data, dtype=[("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("more", "<u2")], count=count, offset=84)
        return facets["corners"], NO_UNIT
    number = rb"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
    found = re.findall(rb"vertex\s+(%s)\s+(%s)\s+(%s)" % (number, number, number), data)
    if not data.lstrip()[:5].lower() == b"solid" or not found or len(found) % 3:
        raise Unreadable
    return np.array(found, dtype="S32").astype(np.float64).reshape(-1, 3, 3), NO_UNIT


def obj(file: Path) -> tuple[np.ndarray, str]:
    points: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    with file.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            words = line.split()
            if not words:
                continue
            if words[0] == "v":
                points.append((float(words[1]), float(words[2]), float(words[3])))
            elif words[0] == "f":
                around = [int(word.split("/", 1)[0]) for word in words[1:]]
                around = [at - 1 if at > 0 else len(points) + at for at in around]
                faces += [(around[0], around[at], around[at + 1]) for at in range(1, len(around) - 1)]
    chosen = np.array(faces, dtype=np.int64).reshape(-1, 3)
    if not len(chosen) or chosen.min() < 0 or chosen.max() >= len(points):
        raise Unreadable
    return np.array(points, dtype=np.float64)[chosen], NO_UNIT


def three_mf(file: Path) -> tuple[np.ndarray, str]:
    """Every object where the file puts it. Some slicers keep each part in a file of its own inside the packet."""

    with zipfile.ZipFile(file) as packed:
        names = {"/" + one.filename.lstrip("/"): one for one in packed.infolist()}
        if sum(one.file_size for one in names.values()) > UNPACKED_BYTES:
            raise Unreadable
        roots = {}
        for name, one in names.items():
            if name.lower().endswith(".model"):
                roots[name] = ElementTree.fromstring(packed.read(one))  # noqa: S314 - in the box, where memory and time have an end
    main = next((name for name in roots if name.lower() == "/3d/3dmodel.model"), None) or next((name for name, root in roots.items() if root.find("{*}build") is not None), None)
    if main is None:
        raise Unreadable

    def placed(corners: np.ndarray, how: str | None) -> np.ndarray:
        if not how:
            return corners
        turn = np.array([float(one) for one in how.split()]).reshape(4, 3)
        return corners @ turn[:3] + turn[3]

    def of(where: str, number: str | None, deep: int = 0) -> list[np.ndarray]:
        thing = next((one for one in roots[where].iterfind("{*}resources/{*}object") if one.get("id") == number), None)
        if thing is None or deep > 8:
            return []
        parts = []
        mesh = thing.find("{*}mesh")
        if mesh is not None:
            points = np.array([[float(one.get(axis, "nan")) for axis in "xyz"] for one in mesh.iterfind("{*}vertices/{*}vertex")], dtype=np.float64).reshape(-1, 3)
            corners = np.array([[int(one.get(corner, "-1")) for corner in ("v1", "v2", "v3")] for one in mesh.iterfind("{*}triangles/{*}triangle")], dtype=np.int64).reshape(-1, 3)
            if len(corners):
                if corners.min() < 0 or corners.max() >= len(points):
                    raise Unreadable
                parts.append(points[corners])
        for one in thing.iterfind("{*}components/{*}component"):
            parts += [placed(corners, one.get("transform")) for corners in of(elsewhere(one, where), one.get("objectid"), deep + 1)]
        return parts

    def elsewhere(one: ElementTree.Element, where: str) -> str:
        path = next((value for name, value in one.attrib.items() if name.endswith("}path")), where)
        return path if path in roots else where

    found = [placed(corners, item.get("transform")) for item in roots[main].iterfind("{*}build/{*}item") for corners in of(elsewhere(item, main), item.get("objectid"))]
    if not found:
        raise Unreadable
    unit = roots[main].get("unit", "millimeter")
    return np.concatenate(found) * IN_MM.get(unit, 1.0), "" if unit == "millimeter" else f"Its unit is the {unit}, and this is worked out in millimetres."


def _step_faces(points: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Keep shared edges paired when the float32 sent to the viewer flattens a triangle."""
    # Test the coordinates as sent, but do the arithmetic in double precision.
    sent = points.astype(np.float32).astype(np.float64)
    a, b, c = sent[corners].transpose(1, 0, 2)
    flat = ~np.cross(b - a, c - a).any(axis=1)
    if not flat.any():
        return corners
    if flat.all():
        raise Unreadable("A STEP face collapsed at display precision.")
    keep = (a != b).any(axis=1) & (a != c).any(axis=1) & (b != c).any(axis=1)
    rows = np.flatnonzero(flat & keep)
    if len(rows):
        # Three distinct points on a line. Dropping this triangle would leave
        # two short edges against one long one. Split the opposite triangle at
        # the existing middle point, only within this same STEP face.
        spans = sent[corners[rows]]
        spans = spans - np.roll(spans, -1, axis=1)
        longest = np.argmax(np.sum(spans ** 2, axis=2), axis=1)
        count = len(points)
        edges = corners * count + np.roll(corners, -1, axis=1)
        edges[flat] = -1
        order = np.argsort(edges, axis=None)
        keys = edges.reshape(-1)[order]
        reverse = corners[rows, (longest + 1) % 3] * count + corners[rows, longest]
        first = np.searchsorted(keys, reverse)
        paired = np.searchsorted(keys, reverse, side="right") == first + 1
        other, start = divmod(order[first[paired]], 3)
        if len(np.unique(other)) == len(other):
            rows = rows[paired]
            middle = corners[rows, (longest[paired] + 2) % 3]
            corners[rows] = corners[other]
            corners[rows, start] = middle
            corners[other, (start + 1) % 3] = middle
    return corners[keep]


def step(file: Path, *, include_surfaces: bool = False) -> tuple[np.ndarray, str]:
    try:
        from nanocct.BRep import BRep_Tool
        from nanocct.BRepMesh import BRepMesh_IncrementalMesh
        from nanocct.BRepTools import BRepTools
        from nanocct.IFSelect import IFSelect_RetDone
        from nanocct.STEPControl import STEPControl_Reader
        from nanocct.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
        from nanocct.TopExp import TopExp_Explorer
        from nanocct.TopLoc import TopLoc_Location
        from nanocct.TopoDS import Face

        arrays = True
    except ModuleNotFoundError:
        from OCP.BRep import BRep_Tool
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.BRepTools import BRepTools
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_Reader
        from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopLoc import TopLoc_Location
        from OCP.TopoDS import TopoDS

        arrays = False
        Face = TopoDS.Face if hasattr(TopoDS, "Face") else TopoDS.Face_s

    reader = STEPControl_Reader()
    if reader.ReadFile(str(file)) != IFSelect_RetDone:
        raise Unreadable
    reader.TransferRoots()
    shape = reader.OneShape()  # in millimetres: the reader works out the file's own unit
    if shape is None or shape.IsNull():
        raise Unreadable

    # A STEP product may carry datum sheets outside its solids. Keep these
    # in the reference view, and keep surface-only files readable as before.
    bodies, note = [], ""
    if not include_surfaces and TopExp_Explorer(shape, TopAbs_FACE, TopAbs_SOLID).More():
        solids = TopExp_Explorer(shape, TopAbs_SOLID)
        while solids.More():
            bodies.append(solids.Current())
            solids.Next()
        if bodies:
            note = "Only solids are shown. Separate sheets are available in the reference view."

    def triangles(deviation: float) -> np.ndarray:
        nonlocal note
        BRepMesh_IncrementalMesh(shape, deviation, False, 0.35, True)
        parts = []
        for body in bodies or [shape]:
            faces = TopExp_Explorer(body, TopAbs_FACE)
            while faces.More():
                face, place = Face(faces.Current()), TopLoc_Location()
                mesh = BRep_Tool.Triangulation_s(face, place)
                # A successful transfer can still leave one face without a triangulation.
                if mesh is None or not mesh.NbTriangles():
                    raise Unreadable("A STEP face could not be drawn.")
                if include_surfaces and not note and BRep_Tool.Surface_s(face) is None:
                    note = "Some STEP faces contain only triangles. Use them as a visual reference. Ask for the original CAD surfaces for exact edits."
                move = place.Transformation()
                if arrays:
                    # nanocct exposes the kernel buffers. Never edit them or
                    # retain a view after the triangulation is cleaned.
                    points = np.asarray(mesh.InternalNodes())
                    if not place.IsIdentity():
                        matrix = np.array([[move.Value(i, j) for j in range(1, 5)] for i in range(1, 4)])
                        points = points @ matrix[:, :3].T + matrix[:, 3]
                    corners = np.asarray(mesh.InternalTriangles(), dtype=np.int64) - 1
                else:
                    points = np.array([[at.X(), at.Y(), at.Z()] for at in (mesh.Node(number).Transformed(move) for number in range(1, mesh.NbNodes() + 1))])
                    corners = np.array([mesh.Triangle(number).Get() for number in range(1, mesh.NbTriangles() + 1)], dtype=np.int64) - 1
                if len(corners) <= MOST_TRIANGLES:
                    corners = _step_faces(points, corners)
                parts.append(points[corners[:, ::-1] if face.Orientation() == TopAbs_REVERSED else corners])
                faces.Next()
        if not parts:
            raise Unreadable
        return np.concatenate(parts)

    coarse = triangles(0.1)
    # On small references a 0.1 mm chord can visibly flatten a curved profile.
    # Refine once only with ample headroom. Keep the complete first mesh if
    # the finer one would turn a drawable reference into a bounds-only import.
    if len(coarse) <= MOST_TRIANGLES // 8 and np.ptp(coarse.reshape(-1, 3), axis=0).max() < 100:
        BRepTools.Clean_s(shape)
        fine = triangles(0.05)
        if len(fine) <= MOST_TRIANGLES:
            return fine, note
    return coarse, note


def main(file: str, kind: str, corners_file: str, answer_file: str) -> None:
    try:
        if kind == "step-reference":
            corners, says = step(Path(file), include_surfaces=True)
        else:
            corners, says = {"stl": stl, "3mf": three_mf, "obj": obj, "step": step}[kind](Path(file))
        points = np.asarray(corners, dtype=np.float64).reshape(-1, 3)
        low, high = points.min(axis=0), points.max(axis=0)
        if not np.isfinite([low, high]).all() or np.abs([low, high]).max() > 1e6 or math.isclose(float((high - low).max()), 0):
            raise Unreadable
        few = len(corners) <= MOST_TRIANGLES
        if few:
            Path(corners_file).write_bytes(np.asarray(corners, dtype="<f4").tobytes())
        answer = {"ok": True, "low": low.tolist(), "high": high.tolist(), "triangles": len(corners), "drawn": few, "says": says}
    except Exception as exc:  # noqa: BLE001 - whatever is wrong with it, it can't be read
        answer = {"ok": False, "why": f"{type(exc).__name__}: {exc}"[:300]}
    Path(answer_file).write_text(json.dumps(answer), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:5])
