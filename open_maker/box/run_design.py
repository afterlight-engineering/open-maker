"""Runs one design's program inside its box, and writes the shape.

It lies in a folder of its own because the program can read that folder. Put nothing beside it.
"""

from __future__ import annotations

import builtins
import contextlib
import json
import os
import platform
import sys
import time
import traceback
import types
from pathlib import Path


def _imports(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002 - builtins hook signature
    if level == 0 and name in {"build123d", "math"}:
        return builtins.__import__(name, globals, locals, fromlist, level)
    raise ImportError("Only build123d and math may be imported.")


SAFE_BUILTINS = {
    "__import__": _imports,
    "abs": abs,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "range": range,
    "round": round,
    "set": set,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "ValueError": ValueError,
    # Pure helpers everyday CAD code reaches for; none can reach files, processes or the network.
    "all": all,
    "any": any,
    "divmod": divmod,
    "filter": filter,
    "isinstance": isinstance,
    "map": map,
    "pow": pow,
    "reversed": reversed,
    "sorted": sorted,
    "str": str,
}


# How finely a part is exported, finest first: how far a flat triangle may sit from the true curve, in millimetres, and
# the largest angle between neighbouring triangles, in radians. Printers resolve about 0.05 mm, so even the last step is
# finer than a print shows. Many small curved faces (a tyre tread) can still make hundreds of thousands of triangles,
# which take minutes to check, so a dense part gets the next step down.
EXPORT_STEPS = ((0.01, 0.1), (0.02, 0.2), (0.03, 0.35))
PLENTY_OF_TRIANGLES = 60_000
ROUGH = (0.06, 0.35)  # while somebody moves a slider: seen for a moment, and never kept


def _mesh(part, deviation: float, angle: float) -> int:  # noqa: ANN001
    """Mesh the part anew, and return how many triangles it has.

    build123d's export_stl scales its tolerance with each edge, so it can't promise a distance.
    """

    # Use the bindings build123d loaded. A shape belongs to one binding throughout its life.
    if "nanocct" in sys.modules:
        from nanocct.BRep import BRep_Tool
        from nanocct.BRepMesh import BRepMesh_IncrementalMesh
        from nanocct.BRepTools import BRepTools
        from nanocct.TopLoc import TopLoc_Location
    else:
        from OCP.BRep import BRep_Tool
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        from OCP.BRepTools import BRepTools
        from OCP.TopLoc import TopLoc_Location

    BRepTools.Clean_s(part.wrapped)  # the kernel would otherwise keep a finer mesh it already has
    BRepMesh_IncrementalMesh(part.wrapped, deviation, False, angle, True)
    meshes = (BRep_Tool.Triangulation_s(face.wrapped, TopLoc_Location()) for face in part.faces())
    return sum(mesh.NbTriangles() for mesh in meshes if mesh is not None)


def _export(part, path: str, rough: bool = False, plenty: int = PLENTY_OF_TRIANGLES) -> bool:  # noqa: ANN001
    """Write a binary STL in the finest step that is not too dense, or else in the coarsest.

    From the coarsest up: the finest mesh of a rippled pot takes 9 seconds, and all others together 1.
    """

    if "nanocct" in sys.modules:
        from nanocct.StlAPI import StlAPI_Writer
    else:
        from OCP.StlAPI import StlAPI_Writer

    first = part.first_mesh if isinstance(part, _Primitive) else None
    # A rectangular block has exactly two triangles per face at every step.
    if rough or (first is not None and part.kind == "block"):
        if first is None:
            _mesh(part, *ROUGH)
        return _written(StlAPI_Writer(), part, path)
    chosen, before = EXPORT_STEPS[-1], plenty
    for step in reversed(EXPORT_STEPS):
        triangles = first if first is not None else _mesh(part, *step)
        first = None
        if triangles > plenty:
            break
        chosen = step
        if triangles > 0.6 * plenty and triangles > 1.1 * before:
            break  # a round shape: the next step makes about twice as many, so it would only be thrown away
        before = triangles  # a shape of flat faces has as many at every step, and gets the finest
    if step != chosen:
        _mesh(part, *chosen)
    return _written(StlAPI_Writer(), part, path)


def _written(writer, part, path: str) -> bool:  # noqa: ANN001
    if hasattr(writer, "SetASCIIMode"):
        writer.SetASCIIMode(False)
    else:
        writer.ASCIIMode = False
    return writer.Write(part.wrapped, path)  # fails when the file passes the sandbox's size limit


def _trim_step_curves(part) -> None:  # noqa: ANN001
    """Keep just the span of each spline used by a split edge in the disposable STEP worker."""

    from nanocct.BRep import BRep_Builder, BRep_Tool
    from nanocct.Geom import Geom_BSplineCurve

    builder = BRep_Builder()
    for edge in part.edges():
        wrapped = edge.wrapped
        if not wrapped.Location().IsIdentity() or BRep_Tool.Degenerated_s(wrapped):
            continue
        curve, first, last = BRep_Tool.Curve_s(wrapped)
        if not isinstance(curve, Geom_BSplineCurve) or first >= last:
            continue
        if first <= curve.FirstParameter() and last >= curve.LastParameter():
            continue
        # Segment by knot insertion, without refitting. The original curve
        # may be shared by the other edges. Keep the 2D trim curves intact.
        span = curve.Copy()
        if not isinstance(span, Geom_BSplineCurve):
            continue
        span.Segment(first, last)
        if span.NbPoles() < curve.NbPoles():
            builder.UpdateEdge(wrapped, span, BRep_Tool.Tolerance_s(wrapped))
            builder.Range(wrapped, first, last, True)
    if not part.is_valid:
        raise ValueError("The split rim could not be transferred to STEP as a valid solid.")


def _step(shapes: list, path: str) -> bool:
    """The exact shapes, each with its name, for other CAD programs and for workshops that mill, cut or bend."""

    if "nanocct" in sys.modules:
        from nanocct.IFSelect import IFSelect_ReturnStatus
        from nanocct.Interface import Interface_Static
        from nanocct.STEPControl import STEPControl_AsIs, STEPControl_Writer
    else:
        from OCP.IFSelect import IFSelect_ReturnStatus
        from OCP.Interface import Interface_Static
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    for name, shape in shapes:
        if ROUNDING_HERE.split_rim:
            _trim_step_curves(shape)
        Interface_Static.SetCVal_s("write.step.product.name", name)
        if "nanocct" in sys.modules:
            from nanocct.BRep import BRep_Tool
            from nanocct.TopAbs import TopAbs_EDGE, TopAbs_VERTEX

            # An average can understate a seam's actual uncertainty and lose a face
            # on import. Report the native tolerances in mm without editing the solid.
            tolerance = max(BRep_Tool.MaxTolerance_s(shape.wrapped, kind) for kind in (TopAbs_EDGE, TopAbs_VERTEX))
            if 0 < tolerance <= EXPORT_STEPS[0][0]:
                writer.SetTolerance(tolerance)
            else:
                writer.UnsetTolerance()
        if writer.Transfer(shape.wrapped, STEPControl_AsIs) != IFSelect_ReturnStatus.IFSelect_RetDone:
            return False
    return writer.Write(path) == IFSelect_ReturnStatus.IFSelect_RetDone


def _named(given, name: str) -> list:  # noqa: ANN001
    """For the STEP file, whose names are plain letters: "Lamp-v2", or "Lamp-v2 Foot" and "Lamp-v2 Lower arm"."""

    if not isinstance(given, dict):
        return [(name, _solid(given))]
    plain = ["".join(letter for letter in str(one) if letter.isascii() and (letter.isalnum() or letter in " -")).strip() or f"part {at}" for at, one in enumerate(given, 1)]
    return [(f"{name} {its}", _solid(one["shape"] if isinstance(one, dict) else one)) for its, one in zip(plain, given.values(), strict=True)]


def _recipe_stl(triangles, scale: float) -> bytes:  # noqa: ANN001
    """Pack only the vertices. The parent reads and checks this like any other drawing."""
    import struct

    import numpy as np

    count = len(triangles)
    if not count or triangles.shape != (count, 3, 3) or 84 + count * 50 >= 25 * 1024**2:
        raise ValueError("The drawing is empty or too large for a 25 MiB STL. Simplify the profile.")
    data = bytearray(84 + count * 50)
    struct.pack_into("<I", data, 80, count)
    corners = np.ndarray((count, 3, 3), dtype="<f4", buffer=data, offset=96, strides=(50, 12, 4))
    np.multiply(triangles, scale, out=corners, dtype=np.float64)
    if not np.isfinite(corners).all():
        raise ValueError("A point of the shape is outside the range of an STL file.")
    return bytes(data)


class _Recipe:
    """A whole part, with named dimensions and a choice of mesh or solid construction."""

    def __init__(self, kind: str, fields: str, supplied: dict) -> None:
        import math

        if set(supplied) != set(fields.split()):
            raise ValueError(f"Give maker_{kind} these named arguments: {fields}.")
        values = []
        for name in fields.split():
            x = supplied[name]
            if type(x) not in (int, float) or abs(x) > 1_000_000 or not math.isfinite(x):
                raise ValueError(f"Give {name} a finite number between -1000000 and 1000000.")
            if name in ("turns", "flutes"):
                if x != int(x):
                    raise ValueError(f"Give {name} a whole number.")
                x = int(x)
            values.append(x)
        self.kind, self.values = kind, tuple(values)

    def mesh(self, rough: bool, scale: float = 1.0) -> bytes:
        if self.kind == "coil":
            return _coil_mesh(*self.values, rough=rough, scale=scale)
        return _vessel_mesh(*self.values, rough=rough, scale=scale)

    def solid(self):  # noqa: ANN202
        if self.kind == "coil":
            return _coil_solid(*self.values)
        return _vessel_solid(*self.values)


def maker_coil(**values) -> _Recipe:  # noqa: ANN003
    return _Recipe("coil", "height radius wire_radius turns", values)


def maker_vessel(**values) -> _Recipe:  # noqa: ANN003
    return _Recipe("vessel", "height base_diameter body_diameter rim_diameter flutes depth twist wall base", values)


def _write_part(shape, output: str, rough: bool, plenty: int = PLENTY_OF_TRIANGLES, whose: str = "build(p) must return") -> bool:  # noqa: ANN001
    if isinstance(shape, _Recipe):
        Path(output).write_bytes(shape.mesh(rough))
        return True
    return _export(_solid(shape, whose), output, rough, plenty)


def _coil_grid(height: float, radius: float, wire_radius: float, turns: int, rough: bool = False, scale: float = 1.0) -> tuple[int, int]:
    """Bound the tube's error and rule out overlapping turns before allocating any arrays."""
    import math

    if turns < 1 or wire_radius < 0.1 or radius < 2 * wire_radius or height <= 2 * wire_radius:
        raise ValueError("Use at least one turn, a wire radius of at least 0.1 mm, a coil radius at least twice that and a taller coil.")
    if max(radius + wire_radius, height) * max(scale, 1) > 10_000:
        raise ValueError("Reduce the coil to fit within 10,000 mm of the origin for accurate STL coordinates.")
    pitch = (height - 2 * wire_radius) / turns
    # The nearest sections on adjacent turns can be closer than the vertical pitch.
    # For a separation t between pi and tau, the horizontal chord is at least
    # 2 * radius * (tau - t) / pi. Minimize the squared chord plus squared rise.
    if pitch / math.hypot(1, pitch / (4 * radius)) <= 2 * wire_radius + 0.12:
        raise ValueError("Increase the coil pitch by increasing height, reducing wire radius or using fewer turns.")

    # A triangle spans angles u along the helix and v around its section. Bounding
    # second derivatives gives a chord error <= ((R+r)u² + 2ruv + rv²) / 8.
    # Reserve 0.002 mm for float32 and snapping. Round sections to full quadrants.
    outer = radius + wire_radius
    factor = max(1, scale) * (1 + math.sqrt(wire_radius / outer)) / (4 * (0.058 if rough else 0.028))
    along = turns * max(40, 4 * math.ceil(math.tau / 4 * math.sqrt(outer * factor)))
    around = max(40, 4 * math.ceil(math.tau / 4 * math.sqrt(wire_radius * factor)))
    if 84 + 50 * 2 * (along + 1) * around >= 25 * 1024**2:
        raise ValueError("The coil exceeds the 25 MiB STL limit. Reduce its radius or number of turns.")
    return along, around


def _coil_mesh(height: float, radius: float, wire_radius: float, turns: int, *, rough: bool = False, scale: float = 1.0) -> bytes:
    """Sweep a circle in the plane perpendicular to the tangent of a right-handed helix."""
    import math

    import numpy as np

    along, around = _coil_grid(height, radius, wire_radius, turns, rough, scale)
    rise = height - 2 * wire_radius
    slope = rise / (math.tau * turns)
    length = math.hypot(radius, slope)
    section = np.linspace(0, math.tau, around, endpoint=False)
    radial = radius + wire_radius * np.cos(section)
    offset = wire_radius * np.sin(section) / length
    phase = np.linspace(0, math.tau * turns, along + 1)[:, None]
    c, s = np.cos(phase), np.sin(phase)
    points = np.empty((along + 1, around + 1, 3), dtype="<f4")
    points[:, :-1, 0] = radial * c - slope * offset * s
    points[:, :-1, 1] = radial * s + slope * offset * c
    points[:, :-1, 2] = wire_radius + slope * phase - radius * offset
    points[:, -1] = points[:, 0]

    # Shared corners keep the seam closed. The end caps face opposite directions.
    faces = np.empty((2 * (along + 1) * around, 3, 3), dtype="<f4")
    a, b = faces[: 2 * along * around].reshape(2, along, around, 3, 3)
    a[:, :, 0] = b[:, :, 0] = points[:-1, :-1]
    a[:, :, 1] = points[:-1, 1:]
    a[:, :, 2] = b[:, :, 1] = points[1:, 1:]
    b[:, :, 2] = points[1:, :-1]
    start, end = faces[-2 * around :].reshape(2, around, 3, 3)
    start[:, 0], start[:, 1], start[:, 2] = (radius, 0, wire_radius), points[0, 1:], points[0, :-1]
    end[:, 0], end[:, 1], end[:, 2] = (radius, 0, height - wire_radius), points[-1, :-1], points[-1, 1:]
    return _recipe_stl(faces, scale)


def _coil_solid(height: float, radius: float, wire_radius: float, turns: int):  # noqa: ANN202
    """Use the same perpendicular profile for STEP and solid operations."""
    from build123d import Circle, Helix, Plane, Pos, sweep

    _coil_grid(height, radius, wire_radius, turns)
    rise = height - 2 * wire_radius
    path = Helix(rise / turns, rise, radius)
    section = Plane(origin=path @ 0, z_dir=path % 0) * Circle(wire_radius)
    return Pos(0, 0, wire_radius) * sweep(section, path=path, is_frenet=True)


def _vessel_profile(height: float, base_diameter: float, body_diameter: float, rim_diameter: float, flutes: int, depth: float, twist: float, wall: float, base: float) -> tuple[float, float, float, float, float, float, float]:
    """Crest diameters at the foot, halfway up and at the rim. The wall is a radial inset."""
    import math

    if any(not 10 <= value <= 500 for value in (height, base_diameter, body_diameter, rim_diameter)):
        raise ValueError("Choose a vessel height and diameters between 10 and 500 mm.")
    if flutes != int(flutes) or not 2 <= flutes <= 32 or depth < 0 or abs(twist) > 360:
        raise ValueError("Use 2 to 32 whole flutes, a nonnegative depth and at most one turn.")
    if not 0.5 <= base <= height - 0.5 or wall < 0.5:
        raise ValueError("Allow at least 0.5 mm each for the base, wall and open cavity.")

    a = base_diameter + rim_diameter - 2 * body_diameter
    b = (rim_diameter - base_diameter) / 2 - a
    c = base_diameter / 2
    radii = [c, rim_diameter / 2]
    if a and 0 < -b / (2 * a) < 1:
        radii.append(c - b**2 / (4 * a))
    inside = min(radii) - depth - wall
    if inside < 5:
        raise ValueError("Leave a 5 mm inner radius throughout. Increase the narrow diameter or reduce wall or flute depth.")
    return a, b, c, math.radians(twist), max(radii), inside, max(abs(b), abs(2 * a + b))


def _vessel_mesh(height: float, base_diameter: float, body_diameter: float, rim_diameter: float, flutes: int, depth: float, twist: float, wall: float, base: float, *, rough: bool = False, scale: float = 1.0) -> bytes:
    import math

    import numpy as np

    a, b, c, spin, radius, inside, slope = _vessel_profile(height, base_diameter, body_diameter, rim_diameter, flutes, depth, twist, wall, base)
    # In rotating coordinates, bound the norms of the three second derivatives.
    # Linear interpolation in u and t costs at most (U du² + T dt²)/8 mm.
    # Splitting each bilinear patch along its diagonal adds at most M du dt/4.
    first, second = depth * flutes / 2, depth * flutes**2 / 2
    u = radius + 2 * first + second
    mixed = slope + abs(spin) * (radius + first)
    t = max(2 * abs(a) + 2 * abs(spin) * slope + radius * spin**2, mixed**2 / u, 1.0)
    allowance = 4 * (0.055 if rough else 0.026) / (1 + mixed / math.sqrt(u * t)) / max(1, scale)
    # Limit the turning of the normal even on a small, deeply fluted neck.
    around = 1 + second / inside + (first / inside)**2 + abs(spin) * second / height
    along = abs(spin) * (1 + first / inside) + first * slope / inside**2 + 2 * abs(a) / height
    n = 2 * flutes * max(4, math.ceil(math.pi * max(math.sqrt(u / allowance), around / 0.18) / flutes))
    layers = math.ceil(max(math.sqrt(t / allowance), along / 0.15))
    if 84 + 50 * 4 * n * (layers + 1) >= 25 * 1024**2:
        raise ValueError("The accurate vessel mesh would be too large. Reduce the flute count, depth or twist.")

    angle = np.arange(n) * (math.tau / n)
    groove = (1 - np.cos(flutes * angle)) * (depth / 2)

    def rings(z0: float, inset: float) -> np.ndarray:
        z = np.linspace(z0, height, layers + 1)[:, None]
        level = z / height
        r = (a * level + b) * level + c - inset - groove
        phase = angle + level * spin
        return np.stack((r * np.cos(phase), r * np.sin(phase), np.broadcast_to(z, r.shape)), axis=-1)

    # Wind up the outside, in across the flat lip and down the cavity.
    points = np.concatenate((rings(0, 0), rings(base, wall)[::-1]))
    return _ring_stl(points, scale)


def _ring_stl(points, scale: float) -> bytes:  # noqa: ANN001
    import numpy as np

    layers = len(points) // 2 - 1
    n = len(points[0])
    base = points[-1, 0, 2]
    start = points[:-1]
    end = points[1:]
    right = np.roll(points, -1, axis=1)
    faces = np.empty((4 * (layers + 1), n, 3, 3), dtype="<f4")
    front, back = faces[:-2:2], faces[1:-2:2]
    front[:, :, 0], front[:, :, 1], front[:, :, 2] = start, right[:-1], end
    back[:, :, 0], back[:, :, 1], back[:, :, 2] = end, right[:-1], right[1:]
    faces[-2, :, 0], faces[-2, :, 1], faces[-2, :, 2] = right[0], points[0], (0, 0, 0)
    faces[-1, :, 0], faces[-1, :, 1], faces[-1, :, 2] = points[-1], right[-1], (0, 0, base)
    return _recipe_stl(faces.reshape(-1, 3, 3), scale)


def _loft_program(source: str) -> types.CodeType:
    """Keep the original section calculations. Replace only a supported sequence of solid operations."""
    import ast

    invalid = "This mesh needs two periodic spline lofts, a cut and a round on both top edges. Remove the rounded loft comment to use the full CAD kernel."
    tree = ast.parse(source)
    *prefix, build = tree.body
    if not isinstance(build, ast.FunctionDef) or len(build.body) < 6 or len(prefix) != 3:
        raise ValueError(invalid)
    if ast.unparse(prefix[0]) != "from build123d import *" or ast.unparse(prefix[1]) != "import math":
        raise ValueError(invalid)
    if not isinstance(prefix[2], ast.Assign) or ast.unparse(prefix[2].targets[0]) != "PARAMS":
        raise ValueError(invalid)
    section, outer, inner, cut, edges, result = build.body[-6:]
    if not isinstance(section, ast.FunctionDef) or not isinstance(result, ast.Return):
        raise ValueError(invalid)
    if build.decorator_list or section.decorator_list or sum(isinstance(n, ast.Return) for n in ast.walk(build)) != 2:
        raise ValueError(invalid)
    if any(isinstance(n, (ast.Import, ast.ImportFrom, ast.NamedExpr)) for n in ast.walk(build)):
        raise ValueError(invalid)
    protected = {"maker_rounded_loft", "Wire", "Edge", "Solid", "math"}
    if section.name in protected or any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id in protected for n in ast.walk(build)):
        raise ValueError(invalid)

    def assigned(node) -> str:  # noqa: ANN001
        if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
            raise ValueError(invalid)
        return node.targets[0].id

    def call(node, name: str, count: int = 1) -> list:  # noqa: ANN001
        if not isinstance(node, ast.Call) or ast.unparse(node.func) != name or node.keywords or len(node.args) != count:
            raise ValueError(invalid)
        return node.args

    end = section.body[-1]
    if not isinstance(end, ast.Return):
        raise ValueError(invalid)
    wire, = call(end.value, "Wire")
    if not isinstance(wire, ast.List) or len(wire.elts) != 1:
        raise ValueError(invalid)
    spline = wire.elts[0]
    if not isinstance(spline, ast.Call) or len(spline.args) != 1 or ast.unparse(spline) != f"Edge.make_spline({ast.unparse(spline.args[0])}, periodic=True)":
        raise ValueError(invalid)
    end.value = spline.args[0]
    if not isinstance(outer, ast.Assign) or not isinstance(inner, ast.Assign) or not isinstance(cut, ast.Assign) or not isinstance(edges, ast.Assign):
        raise ValueError(invalid)
    out, inside, part, lip = map(assigned, (outer, inner, cut, edges))
    if len({out, inside, part, lip}) != 4 or ast.unparse(cut.value) != f"{out}.cut({inside})":
        raise ValueError(invalid)
    for layer in (outer, inner):
        rings, = call(layer.value, "Solid.make_loft")
        if not isinstance(rings, ast.ListComp) or not isinstance(rings.elt, ast.Call) or ast.unparse(rings.elt.func) != section.name:
            raise ValueError(invalid)
        layer.value = rings
    top = edges.value
    if not isinstance(top, ast.ListComp) or len(top.generators) != 1 or len(top.generators[0].ifs) != 1:
        raise ValueError(invalid)
    edge, test = ast.unparse(top.elt), top.generators[0].ifs[0]
    if not isinstance(top.elt, ast.Name) or not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Gt):
        raise ValueError(invalid)
    limit = ast.unparse(test.comparators[0])
    if ast.unparse(top) != f"[{edge} for {edge} in {part}.edges() if {edge}.bounding_box().min.Z > {limit}]":
        raise ValueError(invalid)
    radius, chosen = call(result.value, f"{part}.fillet", 2)
    if ast.unparse(chosen) != lip:
        raise ValueError(invalid)
    result.value = ast.Call(ast.Name("maker_rounded_loft", ast.Load()),
                            args=[ast.Name(out, ast.Load()), ast.Name(inside, ast.Load()), radius, test.comparators[0]], keywords=[])
    build.body = [*build.body[:-3], result]
    tree.body.pop(0)
    return compile(ast.fix_missing_locations(tree), "<custom CAD>", "exec")


class _RoundedLoft(_Recipe):
    def __init__(self, outside: list, inside: list, radius: float, limit: float) -> None:
        self.outside, self.inside = outside, inside
        self.limited = False
        self.radius, self.limit = radius, limit

    def mesh(self, rough: bool, scale: float = 1) -> bytes:
        import math

        import numpy as np

        bad = "Use evenly spaced horizontal sections, a clear cavity and a smaller round. Remove the rounded loft comment to use the full CAD kernel."
        radius = self.radius
        if not 0.1 <= radius <= 1 or not 0 < scale <= 2:
            raise ValueError(bad)
        if not 18 <= len(self.outside) <= 64 or len(self.outside) != len(self.inside):
            raise ValueError(bad)
        count = len(self.outside[0])
        if not 48 <= count <= 192 or any(len(s) != count for s in self.outside + self.inside):
            raise ValueError(bad)
        data = np.asarray([self.outside, self.inside], dtype=float)
        if data.shape != (2, len(self.outside), count, 3) or not np.isfinite(data).all():
            raise ValueError(bad)
        z = data[:, :, 0, 2]
        base, height = z[1, 0], z[0, -1]
        if z[0, 0] != 0 or not 1 <= base <= height / 10 or not 30 <= height <= 500 or z[1, -2] >= height or z[1, -1] <= height:
            raise ValueError(bad)
        if not base < self.limit < height or not np.allclose(data[..., 2], z[:, :, None], rtol=0, atol=1e-8):
            raise ValueError(bad)
        if not np.allclose(np.diff(z, n=2), 0, atol=1e-8):
            raise ValueError(bad)
        xy = data[..., 0] + 1j * data[..., 1]
        angle = np.arange(count) * (math.tau / count)
        radial = xy * np.exp(-1j * angle)
        if np.max(abs(radial.imag)) > 1e-7 or radial.real.min() < 5 or radial.real.max() > 150:
            raise ValueError(bad)

        # Cubic splines through each periodic ring, parameterized by chord length.
        chord = abs(np.roll(xy, -1, axis=2) - xy)
        prev = np.roll(chord, 1, axis=2)
        slope = (np.roll(xy, -1, axis=2) - xy) / chord
        # OCCT's periodic interpolant has a shared tangent at its seam,
        # determined by a cubic through the first four points. Its second
        # derivatives can differ on the two sides.
        u = np.cumsum(np.pad(chord[..., :3], ((0, 0), (0, 0), (1, 0))), axis=2)
        weights = 1 / np.prod(u[..., :, None] - u[..., None, :] + np.eye(4), axis=-1)
        deriv = -weights[..., 1:] / weights[..., :1] / u[..., 1:]
        seam = np.sum(deriv * (xy[..., 1:4] - xy[..., :1]), axis=2)
        rhs = 6 * np.diff(slope, axis=2)
        left = 6 * (slope[..., 0] - seam) / chord[..., 0]
        right = 6 * (seam - slope[..., -1]) / chord[..., -1]
        second = np.zeros((*xy.shape[:2], count + 1), dtype=complex)
        for _ in range(18):
            second[..., 0] = (left - second[..., 1]) / 2
            second[..., -1] = (right - second[..., -2]) / 2
            second[..., 1:-1] = (rhs - prev[..., 1:] * second[..., :-2] - chord[..., 1:] * second[..., 2:]) / (2 * (prev + chord)[..., 1:])
        turn = np.max(np.maximum(abs(second[..., :-1]), abs(second[..., 1:])) * chord**2)
        bend = np.max(abs(np.diff(xy, n=2, axis=1)))
        tolerance = (0.10 if rough else 0.023) / max(scale, 1)
        around = max(1, math.ceil(math.sqrt(turn / (4 * tolerance))))
        up = max(1, math.ceil(math.sqrt(bend / (4 * tolerance))))
        n = count * around
        steps = up * (z.shape[1] - 1)
        arc = max(3, math.ceil(2.6 * math.sqrt(radius / (6 * tolerance))))
        if 84 + 50 * 4 * n * (steps + arc + 1) >= 25 * 1024**2:
            raise ValueError(bad)
        # Align the splines by distance around each ring, like a smooth loft.
        lengths = np.cumsum(chord, axis=2)
        targets = lengths[..., -1, None] * (np.arange(n) / n)
        ix = np.array([[np.searchsorted(u, v) for u, v in zip(table, target, strict=True)]
                       for table, target in zip(lengths, targets, strict=True)])
        before = np.indices(xy.shape[:2])[..., None]
        ids = (before[0], before[1], ix)
        after = (before[0], before[1], (ix+1) % count)
        t = 1 + (targets - lengths[ids]) / chord[ids]
        cubic = ((1-t)**3 - (1-t)) * second[ids] + (t**3 - t) * second[before[0], before[1], ix+1]
        rings = xy[ids] * (1-t) + xy[after] * t + chord[ids]**2 * cubic / 6
        if np.max(abs(np.diff(rings, axis=1)) / np.diff(z)[:, :, None]) > 1:
            raise ValueError(bad)

        def wall(k: int) -> np.ndarray:
            # Smooth through-sections lofts use a clamped cubic interpolant.
            # End tangents come from the polynomial through the nearest eight
            # sections and the opposite end. Keep their unequal chord spacing.
            points = np.column_stack((rings[k], z[k]))
            dz = z[k, 1] - z[k, 0]
            chords = abs(np.diff(rings[k], axis=0))
            spans = np.sqrt(np.mean(chords**2, axis=1) + dz**2)
            knots = np.concatenate(([0.0], np.cumsum(spans)))
            matrix = np.eye(len(points))
            rhs = np.zeros_like(points)
            slopes = np.diff(points, axis=0) / spans[:, None]
            row = np.arange(1, len(points)-1)
            matrix[row, row-1] = spans[1:]
            matrix[row, row] = 2 * (spans[:-1] + spans[1:])
            matrix[row, row+1] = spans[:-1]
            rhs[1:-1] = 3 * (spans[1:, None] * slopes[:-1] + spans[:-1, None] * slopes[1:])

            def end_slope(xs: np.ndarray, edge: np.ndarray) -> np.ndarray:
                weights = 1 / np.prod(xs[:, None] - xs + np.eye(len(xs)), axis=1)
                derivatives = weights[1:] / weights[0] / (xs[0] - xs[1:])
                return derivatives @ (edge[1:] - edge[0])

            for direction in (1, -1):
                ids = np.array([*range(8), -1])
                xs = knots[::direction][ids]
                edge = points[::direction][ids]
                slope = end_slope(xs, edge)
                # The high-order estimate can amplify oscillations as a rib
                # passes the seam. Limit its contribution beyond a local cubic
                # to 0.2 mm in the endpoint Hermite term (peak weight 4/27).
                # Blend the entire ring together so adjacent normals stay smooth.
                local = end_slope(xs[:4], edge[:4])
                excess = (4 / 27) * abs(xs[1] - xs[0]) * np.max(abs(slope - local))
                if excess > 0.2:
                    self.limited = True
                    slope = local + (slope - local) * (0.2 / excess)
                rhs[::direction][0] = slope
            tangent = np.linalg.solve(matrix, rhs)
            j = np.arange(n)

            def at(level: np.ndarray) -> np.ndarray:
                s = (level - z[k, 0]) / dz
                i = np.clip(s.astype(int), 0, len(points)-2)
                f = s - i
                for _ in range(3):
                    error = f**2*(3-2*f) + f*(1-f)*((1-f)*tangent[i, -1].real - f*tangent[i+1, -1].real) * spans[i] / dz
                    f += s - i - error
                return points[i, j] + (points[i+1, j]-points[i, j])*f**2*(3-2*f) + f*(1-f)*spans[i]*((1-f)*tangent[i, j]-f*tangent[i+1, j])

            # A rolling ball touches the horizontal top and the curved side.
            # At the touch point P its centre P - r*normal sits at height H-r.
            level = np.full(n, height - radius)

            def touch(level: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
                contact = at(level)
                ds = at(level+0.001) - at(level-0.001)
                across = contact[(j+1)%n] - contact[(j-1)%n] - ds * (level[(j+1)%n]-level[(j-1)%n]) / 0.002
                normal = (-1j if k == 0 else 1j) * across / abs(across)
                vertical = -(ds * normal.conjugate()).real / 0.002
                nz = vertical / np.sqrt(1+vertical**2)
                return contact, normal, nz

            for _ in range(5):
                level = height - radius + radius * touch(level)[2]
            contact, normal, nz = touch(level)
            if np.max(abs(height - radius + radius * nz - level)) > 0.001:
                raise ValueError(bad)
            centre = contact - radius * normal * np.sqrt(1-nz*nz)
            theta = np.linspace(np.arccos(nz), 0, arc+1)
            lip = centre + radius * normal * np.sin(theta)
            lip_z = height - radius + radius * np.cos(theta)
            levels = np.linspace(z[k, 0], level, steps, endpoint=False)
            side = np.vstack((at(levels), lip))
            return np.stack([side.real, side.imag, np.vstack((levels, lip_z))], axis=-1)

        outer, inner = wall(0), wall(1)
        # Compare radial extents at common angles and heights. A folded ring,
        # a closed mouth or side contact cannot be cut by this construction.
        angles = np.arange(n) * (math.tau / n)

        def sections(side: np.ndarray) -> np.ndarray:
            coords = side[..., 0] + 1j * side[..., 1]
            radians = np.unwrap(np.angle(coords), axis=1)
            if not np.isfinite(side).all() or np.min(np.diff(radians, axis=1)) <= 0 or np.min(np.diff(side[..., 2], axis=0)) <= 0:
                raise ValueError(bad)
            return np.array([np.interp(angles, a, abs(p), period=math.tau) for p, a in zip(coords, radians, strict=True)])

        outside, inside = sections(outer), sections(inner)
        heights = outer[..., 2].mean(axis=1)
        inner_heights = inner[..., 2].mean(axis=1)
        aligned = np.array([np.interp(inner_heights, heights, col) for col in outside.T]).T
        if np.min(aligned - inside) < 0.5:
            raise ValueError(bad)
        # STEP follows mesh export in the same job. Share the full-precision
        # points, including the contact between each side and the rounded lip.
        if not rough:
            self.sides = outer, inner, arc
        return _ring_stl(np.concatenate((outer, inner[::-1])), scale)

    def solid(self):  # noqa: ANN202
        import numpy as np
        from build123d import Face, Shell, Solid, Wire
        from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeFace
        from nanocct.Geom import Geom_BSplineSurface
        from nanocct.gp import gp_Pnt
        from nanocct.NCollection import NCollection_Array1, NCollection_Array2
        from scipy.interpolate import make_interp_spline

        # Preserve the limiter used for STL. Rebuilding the original loft here
        # lets the kernel extrapolate a different tangent near the mouth.
        outer, inner, arc = self.sides

        def axis(values: np.ndarray) -> tuple:
            positions, counts = np.unique(values, return_counts=True)
            knots = NCollection_Array1[float](1, len(positions))
            mult = NCollection_Array1[int](1, len(counts))
            for i, (place, count) in enumerate(zip(positions, counts, strict=True), 1):
                knots.SetValue(i, float(place))
                mult.SetValue(i, int(count))
            return knots, mult

        def patch(band: np.ndarray, levels: np.ndarray) -> Face:
            n = band.shape[1]
            side = make_interp_spline(levels, band)
            uk, um = axis(np.arange(n + 1))
            vk, vm = axis(side.t)
            points = np.moveaxis(side.c, 1, 0)
            # SciPy repeats the first three poles at the end. OCCT handles
            # the wrap itself when the angular parameter is periodic.
            around = make_interp_spline(np.arange(n + 1), np.concatenate((points, points[:1])), bc_type="periodic")
            poles = NCollection_Array2[gp_Pnt](1, n, 1, len(side.c))
            for i, row in enumerate(around.c[:n], 1):
                for j, p in enumerate(row, 1):
                    poles.SetValue(i, j, gp_Pnt(*p))
            surface = Geom_BSplineSurface(poles, uk, vk, um, vm, 3, 3, True, False)
            return Face(BRepBuilderAPI_MakeFace(surface, 1e-7).Face())

        def side(wall: np.ndarray) -> tuple[Face, Face, Wire, Wire]:
            steps = len(wall) - arc - 1
            # Keep up to two samples per original interval to bound STEP
            # size. Give the short fillet its own patch and every sample.
            spans = min(steps, 2 * (len(self.outside) - 1))
            rings = np.rint(np.linspace(0, steps, spans + 1)).astype(int)
            body = patch(wall[rings], rings)
            lip = patch(wall[steps:], np.arange(arc + 1))
            foot = min((e for e in body.edges() if e.is_closed), key=lambda e: e.position_at(0).Z)
            rim = max((e for e in lip.edges() if e.is_closed), key=lambda e: e.position_at(0).Z)
            return body, lip, Wire([foot]), Wire([rim])

        outside, outer_lip, foot, rim = side(outer)
        inside, inner_lip, floor, mouth = side(inner)
        solid = Solid(Shell([outside, outer_lip, inside, inner_lip, Face(foot), Face(floor), Face(rim, [mouth])]))
        if not solid.is_valid:
            raise ValueError("The rounded loft could not be joined into a valid solid.")
        return solid


def _vessel_solid(height: float, base_diameter: float, body_diameter: float, rim_diameter: float, flutes: int, depth: float, twist: float, wall: float, base: float):  # noqa: ANN202
    """Two smooth spline surfaces sewn to the same three flat closures as the mesh."""
    import math

    import numpy as np
    from build123d import Face, Shell, Solid, Wire
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from nanocct.Geom import Geom_BSplineSurface
    from nanocct.gp import gp_Pnt
    from nanocct.NCollection import NCollection_Array1, NCollection_Array2

    a, b, c, spin, radius, _, slope = _vessel_profile(height, base_diameter, body_diameter, rim_diameter, flutes, depth, twist, wall, base)
    # Cubic Hermite interpolation error ≤ max fourth derivative × step⁴ / 384.
    # Both directions get 0.0008 mm. The seam, floor and lip share their actual edges.
    u4 = radius + depth / 2 * (flutes + 1)**4
    t4 = radius * spin**4 + 4 * slope * abs(spin)**3 + 12 * abs(a) * spin**2
    n = max(8, math.ceil(math.tau * (u4 / (384 * 0.0008))**0.25))
    levels = max(1, math.ceil((t4 / (384 * 0.0008))**0.25))
    if (3 * n + 1) * (3 * levels + 1) > 90_000:
        raise ValueError("The vessel needs too many spline points. Reduce flute count, depth or twist.")

    def axis(count: int, start: float, stop: float):
        knots = NCollection_Array1[float](1, count + 1)
        mult = NCollection_Array1[int](1, count + 1)
        for i in range(count + 1):
            knots.SetValue(i + 1, i)
            mult.SetValue(i + 1, 4 if i in (0, count) else 3)
        # Each span's two inner poles come from endpoint derivatives.
        delta = np.tile([0.0, 1.0, -1.0], count + 1)[:-2] * ((stop - start) / (3 * count))
        return np.linspace(start, stop, 3 * count + 1) - delta, delta, knots, mult

    u, du, uk, um = axis(n, 0.0, math.tau)
    u[-1] = u[0] = 0.0
    rotation = np.exp(1j * u)
    wave = depth / 2 * (np.cos(flutes * u) - 1)
    angles = rotation * (1 + 1j * du)
    grooves = angles * wave - rotation * du * (depth * flutes / 2) * np.sin(flutes * u)

    def side(z0: float, inset: float) -> tuple[Face, Wire, Wire]:
        t, dt, tk, tm = axis(levels, z0 / height, 1.0)
        rotation = np.exp(1j * spin * t)
        phases = rotation * (1 + 1j * spin * dt)
        profile = ((a * t + b) * t + c - inset) * phases + rotation * dt * (2 * a * t + b)
        xy = np.outer(angles, profile) + np.outer(grooves, phases)
        poles = NCollection_Array2[gp_Pnt](1, len(u), 1, len(t))
        z = (t + dt) * height
        for i, row in enumerate(xy, 1):
            for j, p in enumerate(row, 1):
                poles.SetValue(i, j, gp_Pnt(p.real, p.imag, z[j - 1]))
        surface = Geom_BSplineSurface(poles, uk, tk, um, tm, 3, 3)
        face = Face(BRepBuilderAPI_MakeFace(surface, 1e-7).Face())
        bottom, top = sorted((e for e in face.edges() if e.is_closed), key=lambda e: e.position_at(0).Z)
        return face, Wire([bottom]), Wire([top])

    outside, foot, rim = side(0, 0)
    inside, floor, mouth = side(base, wall)
    solid = Solid(Shell([outside, inside, Face(foot), Face(floor), Face(rim, [mouth])]))
    if not solid.is_valid:
        raise ValueError("The vessel could not be joined into a valid solid. Reduce depth or twist.")
    return solid


class _Primitive:
    """A single native solid with only the two operations our mesh writer needs."""

    def __init__(self, wrapped, kind: str = "") -> None:
        self.wrapped = wrapped
        self.kind = kind
        self.first_mesh: int | None = None

    def __add__(self, other: _Primitive) -> _Primitive:
        from nanocct.BRepAlgoAPI import BRepAlgoAPI_Fuse

        fuse = BRepAlgoAPI_Fuse()
        fuse.SetFuzzyValue(1e-6)  # build123d 0.15 TOLERANCE
        return self._combine(other, fuse)

    def __sub__(self, other: _Primitive) -> _Primitive:
        from nanocct.BRepAlgoAPI import BRepAlgoAPI_Cut

        return self._combine(other, BRepAlgoAPI_Cut())

    def _combine(self, other: _Primitive, operation) -> _Primitive:
        """A single pair of axis-aligned blocks, following build123d's Boolean and clean steps."""
        from nanocct.NCollection import NCollection_List
        from nanocct.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
        from nanocct.TopoDS import TopoDS_Shape

        for put, shape in ((operation.SetArguments, self), (operation.SetTools, other)):
            items = NCollection_List[TopoDS_Shape]()
            items.Append(shape.wrapped)
            put(items)
        operation.SetRunParallel(True)
        operation.Build()
        clean = ShapeUpgrade_UnifySameDomain(operation.Shape(), True, True, True)
        clean.AllowInternalEdges(False)
        clean.Build()
        return _Primitive(clean.Shape())

    def faces(self):
        from nanocct import TopoDS
        from nanocct.TopAbs import TopAbs_FACE
        from nanocct.TopExp import TopExp_Explorer

        it = TopExp_Explorer(self.wrapped, TopAbs_FACE)
        while it.More():
            yield _Primitive(TopoDS.Face(it.Current()))
            it.Next()


class _Offset:
    def __init__(self, x, y, z) -> None:
        import math

        from nanocct.gp import gp_Trsf, gp_Vec
        from nanocct.TopLoc import TopLoc_Location

        if not all(math.isfinite(v) for v in (x, y, z)):
            raise ValueError("Give three finite offsets in mm.")
        transform = gp_Trsf()
        transform.SetTranslation(gp_Vec(x, y, z))
        self.location = TopLoc_Location(transform)

    def __mul__(self, shape: _Primitive) -> _Primitive:
        return _Primitive(shape.wrapped.Moved(self.location), shape.kind)


def _primitives() -> dict:
    """The same three OCCT constructors, XY frame and alignment as build123d."""
    import math

    from nanocct.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
    from nanocct.gp import gp_Ax2, gp_Dir, gp_Pnt

    plane = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1), gp_Dir(1, 0, 0))
    middle = (0, 0, 0)

    def place(make, dimensions, center, half, align):
        if not all(math.isfinite(v) for v in dimensions):
            raise ValueError("Use finite dimensions in mm.")
        offsets = [abs(size) * side - origin for size, side, origin in zip(half, align, center, strict=True)]
        kind = "block" if make is BRepPrimAPI_MakeBox else "round"
        return _Offset(*offsets) * _Primitive(make(plane, *dimensions).Shape(), kind)

    def box(x, y, z, align=middle):
        half = (x / 2, y / 2, z / 2)
        return place(BRepPrimAPI_MakeBox, (x, y, z), half, half, align)

    def sphere(r, align=middle):
        return place(BRepPrimAPI_MakeSphere, (r, -math.pi / 2, math.pi / 2, math.tau), middle, (r, r, r), align)

    def cylinder(r, h, align=middle):
        return place(BRepPrimAPI_MakeCylinder, (r, h, math.tau), (0, 0, h / 2), (r, r, h / 2), align)

    return {"Pos": _Offset, "Box": box, "Sphere": sphere, "Cylinder": cylinder, "Align": types.SimpleNamespace(MIN=1, CENTER=0, MAX=-1)}


class _Placement:
    def __init__(self, batch: object, placed) -> None:  # noqa: ANN001
        self._batch, self._placed = batch, placed


def maker_copies(shape, positions: dict) -> dict:  # noqa: ANN001
    """Named translations of the same part. Each offset is relative to its original position."""
    import math

    if not isinstance(positions, dict) or not positions:
        raise ValueError("Give maker_copies a nonempty dictionary of names and (x, y, z) offsets.")
    original = _solid(shape, "The part to repeat must be")
    batch = object()
    copies = {}
    for name, offset in positions.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Give every copy a name.")
        if not isinstance(offset, (list, tuple)) or len(offset) != 3 or not all(type(x) in (int, float) and math.isfinite(x) for x in offset):
            raise ValueError(f"Give {name} three finite offsets in mm.")
        if isinstance(original, _Primitive):
            moved = _Offset(*offset) * original
        else:
            from build123d import Pos

            moved = Pos(*offset) * original
        copies[name] = _Placement(batch, moved)
    return copies


def _write_placed(shape: _Placement, path: str) -> bool:
    """A translation shares the prototype's OCCT triangulation. Apply its location before rounding to STL."""
    if "nanocct" in sys.modules:
        from nanocct.StlAPI import StlAPI_Writer
    else:
        from OCP.StlAPI import StlAPI_Writer

    return _written(StlAPI_Writer(), shape._placed, path)


def _solid(shape, whose: str = "build(p) must return"):  # noqa: ANN001, ANN202
    """Whatever build123d calls it: a shape with a volume. It may be several solids, one beside or inside the other."""

    if isinstance(shape, _Placement):
        shape = shape._placed
    if isinstance(shape, _Primitive):
        from nanocct.BRepGProp import BRepGProp
        from nanocct.GProp import GProp_GProps

        properties = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape.wrapped, properties)
        if not properties.Mass() > 0:
            raise ValueError(f"{whose} a solid build123d Part.")
        return shape
    from build123d import BuildPart, Compound, Part, Solid

    if isinstance(shape, _Recipe):
        shape = shape.solid()
    if isinstance(shape, BuildPart):
        shape = shape.part  # a builder context: take what it built
    if isinstance(shape, (list, tuple)) and shape:
        shape = Compound([_solid(one, whose) for one in shape])
    if isinstance(shape, (Solid, Compound)) and not isinstance(shape, Part):
        shape = Part((shape if isinstance(shape, Compound) else Compound([shape])).wrapped)  # any 3D shape prints as a part
    if not isinstance(shape, Part) or not shape.volume > 0:
        raise ValueError(f"{whose} a solid build123d Part, got {type(shape).__name__}")
    return shape


SAID = ("lies_on", "opens", "on", "bends")  # about a part, beside its shape


def _first_pass(given: dict, rough: bool):  # noqa: ANN202
    """Mesh independent faces together in OCCT. Keep each part's own placement and triangle order."""
    if len(given) < 4 or not all(isinstance(value, _Primitive) and value.kind for value in given.values()):
        yield from given.items()
        return
    from itertools import batched

    from nanocct.BRep import BRep_Builder, BRep_Tool
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_Copy
    from nanocct.BRepMesh import BRepMesh_IncrementalMesh
    from nanocct.TopLoc import TopLoc_Location
    from nanocct.TopoDS import TopoDS_Compound

    # Bound simultaneous triangulations independently of the number of parts.
    # Moved shapes can share faces. Each needs its own topology before OCCT
    # writes to those faces from several threads.
    builder = BRep_Builder()
    for group in batched(given.items(), 16):
        compound = TopoDS_Compound()
        builder.MakeCompound(compound)
        copies = []
        for name, part in group:
            shape = _Primitive(BRepBuilderAPI_Copy(part.wrapped, False, False).Shape(), part.kind)
            builder.Add(compound, shape.wrapped)
            copies.append((name, shape))
        deviation, angle = ROUGH if rough else EXPORT_STEPS[-1]
        BRepMesh_IncrementalMesh(compound, deviation, False, angle, True)
        for name, shape in copies:
            meshes = (BRep_Tool.Triangulation_s(face.wrapped, TopLoc_Location()) for face in shape.faces())
            shape.first_mesh = sum(mesh.NbTriangles() for mesh in meshes if mesh is not None)
            yield name, shape


def _export_parts(given: dict, output: str, rough: bool = False) -> list:
    """Several parts, each with its name, one after the other in one file. What is said about each goes back beside it.

    ``{"Box": box, "Lid": {"shape": lid, "lies_on": "top", "opens": {"up": 40}}}``. Open Maker itself looks whether that makes sense.
    """

    if not given:
        raise ValueError("A design needs at least one part.")
    told, triangles = [], []
    previous = None
    for at, (name, one) in enumerate(_first_pass(given, rough)):
        more = one if isinstance(one, dict) else {"shape": one}
        if "shape" not in more or set(more) - {"shape", *SAID}:
            raise ValueError(f'The part "{name}" is either a shape, or {{"shape": ...}} with any of these: {", ".join(SAID)}')
        alone = f"{output}.{at}"
        shape = more["shape"]
        if isinstance(shape, _Placement) and shape._batch is previous:
            written = _write_placed(shape, alone)
        else:
            written = _write_part(shape, alone, rough, min(PLENTY_OF_TRIANGLES, 2 * PLENTY_OF_TRIANGLES // len(given)), f'The part "{name}" must be')
        previous = shape._batch if isinstance(shape, _Placement) else None
        if not written:
            raise ValueError("build123d could not write the STL")
        corners = Path(alone).read_bytes()[84:]
        os.unlink(alone)
        triangles.append(corners)
        told.append({"name": str(name), "triangles": len(corners) // 50, **{one: _plain(more.get(one)) for one in SAID}})
    with open(output, "wb") as file:
        file.write(b"\0" * 80 + sum(one["triangles"] for one in told).to_bytes(4, "little"))
        file.writelines(triangles)
    return told


def _plain(said):  # noqa: ANN001, ANN202
    """Words and numbers, so that it can be written down. A build123d Vector is three numbers."""

    if said is None or isinstance(said, (str, int, float)):
        return said
    if isinstance(said, dict):
        return {str(name): _plain(one) for name, one in said.items()}
    try:
        return [_plain(one) for one in said]
    except TypeError:
        raise ValueError(f"What is said about a part takes words and numbers, not {type(said).__name__}") from None


def _older_calls(cad) -> None:
    """Keep calls in saved programs working on the newer versions we have checked."""

    if cad.__version__ not in {"0.13.0", "0.15.0"}:
        return

    # The old Location result held two triples, where iteration now gives two Vectors.
    cad.Vector.to_tuple = cad.Vertex.to_tuple = lambda point: tuple(point)
    cad.Location.to_tuple = lambda location: tuple(map(tuple, location))
    cad.Edge.to_wire = lambda edge: cad.Wire([edge])
    cad.Wire.to_wire = lambda wire: wire

    def make_plane(cls, plane=cad.Plane.XY):
        return cls(plane)

    cad.Face.make_plane = classmethod(make_plane)

    def renamed(call, old, new):
        def translated(*args, **kwargs):
            if old in kwargs and new not in kwargs:
                kwargs[new] = kwargs.pop(old)
            return call(*args, **kwargs)

        return translated

    cad.BuildLine.__init__ = renamed(cad.BuildLine.__init__, "workplane", "placement")
    if cad.__version__ != "0.15.0":
        return
    cad.make_hull = renamed(cad.make_hull, "edges", "limits")
    cad.Wire.make_convex_hull = classmethod(renamed(cad.Wire.make_convex_hull.__func__, "edges", "limits"))

    def inserted(call, index, old_type=cad.Mode, default=None):
        # A new argument comes before mode (or alignment for Circle). Supply its default
        # only when the value in that position unmistakably belongs to the old argument.
        def shifted(*args, **kwargs):
            if len(args) > index and isinstance(args[index], old_type):
                args = (*args[:index], default, *args[index:])
            return call(*args, **kwargs)

        return shifted

    cad.Circle.__init__ = inserted(cad.Circle.__init__, 3, (cad.Align, tuple, list, type(None)), 0)
    cad.Hole.__init__ = inserted(cad.Hole.__init__, 3)
    for tool in (cad.CounterBoreHole, cad.CounterSinkHole, cad.JernArc):
        tool.__init__ = inserted(tool.__init__, 5)
    cad.thicken = inserted(cad.thicken, 5)

    def compatible(sweep, names, after):
        # Only the section and the path (and the class for a method) can still be positional.
        def sweep_along(*args, **kwargs):
            if len(args) > after + len(names):
                raise TypeError("Too many arguments for sweep.")
            for name, value in zip(names, args[after:], strict=False):
                if name in kwargs:
                    raise TypeError(f"sweep got two values for {name}.")
                kwargs[name] = value
            if isinstance(kwargs.get("binormal"), (cad.Edge, cad.Wire)) and "guide" not in kwargs:
                kwargs["guide"] = kwargs.pop("binormal")
            return sweep(*args[:after], **kwargs)

        return sweep_along

    cad.sweep = compatible(cad.sweep, ("multisection", "is_frenet", "transition", "normal", "binormal", "clean", "mode"), 2)
    cad.Solid.sweep = classmethod(compatible(cad.Solid.sweep.__func__, ("inner_wires", "make_solid", "is_frenet", "mode", "transition"), 3))
    cad.Solid.sweep_multi = classmethod(compatible(cad.Solid.sweep_multi.__func__, ("make_solid", "is_frenet", "binormal"), 3))
    for owner in (cad.Face, cad.Shell):
        owner.sweep = classmethod(compatible(owner.sweep.__func__, ("transition",), 3))


# Rounding that does not fit is the most common way for a build to fail, and one edge of many is enough. So an
# edge or corner that cannot be rounded stays sharp, the others are rounded, and the result says how many were left.
ROUNDING = {"Mixin3D": {"fillet": 1, "chamfer": 2}, "Face": {"fillet_2d": 1, "chamfer_2d": 2}, "Wire": {"fillet_2d": 1, "chamfer_2d": 2}}
ROUNDING_SECONDS = 5.0  # for looking which ones fit; what has not been tried by then stays sharp


def _rim_splits(shape, loops: list, caller: types.FrameType):  # noqa: ANN001, ANN202
    """OCCT can stall following a closed spline around a hollow loft. Give it shorter spans of the same surfaces."""

    if caller.f_code.co_name != "build" or len(loops) != 2 or "nanocct" not in sys.modules:
        return None
    import dis

    import build123d as cad

    if not isinstance(shape, cad.Solid) or not all(edge.geom_type == cad.GeomType.BSPLINE and edge.is_closed for edge in loops):
        return None
    # Splitting changes edge indices. Only do it when the program immediately returns the result.
    if next((op.opname for op in dis.get_instructions(caller.f_code) if op.offset > caller.f_lasti), None) != "RETURN_VALUE":
        return None
    # Two separate rims, or one edge passed twice, are not the lip of a shell.
    if loops[0] == loops[1] or not any(
        face.geom_type == cad.GeomType.PLANE and set(face.edges()) == set(loops) for face in shape.faces()
    ):
        return None
    return _divisions(shape, loops)


def _divisions(shape, loops: list):  # noqa: ANN001, ANN202
    # A transition can land on a seam. Change the spacing, never the radius.
    found = False
    for count in (8, 10, 12, 6):
        try:
            divided = _split_rim(shape, loops, count)
        except Exception:  # noqa: BLE001 - reject any division the kernel could not validate
            divided = None
        if divided:
            found = True
            yield divided
    if not found:
        # Some periodic surfaces cannot be divided into valid faces. Keep those faces
        # intact and split only their boundary curves before falling back to a sharp lip.
        with contextlib.suppress(Exception):
            divided = _split_edges(shape, sorted(loops, key=lambda edge: edge.length), 8)
            if divided:
                yield divided


def _split_rim(shape, loops: list, count: int):  # noqa: ANN001, ANN202
    import build123d as cad
    from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideClosed

    divide = ShapeUpgrade_ShapeDivideClosed(shape.wrapped)
    divide.SetNbSplitPoints(count - 1)
    if not divide.Perform():
        return None
    solid = shape.cast(divide.Result())
    if not isinstance(solid, cad.Solid) or not solid.is_valid or not _within_export_tolerance(solid):
        return None
    groups = [shape.cast(divide.GetContext().Apply(edge.wrapped)).edges() for edge in loops]
    return _mapped_rim(solid, loops, groups, count)


def _within_export_tolerance(solid, original=None, radius: float = 0) -> bool:  # noqa: ANN001
    from nanocct.BRep import BRep_Tool
    from nanocct.TopAbs import TopAbs_EDGE, TopAbs_VERTEX

    limit = EXPORT_STEPS[0][0]
    if original is not None:
        # Preserve build123d's check against the original solid. A split can itself
        # raise vertex tolerances and must not grant the fillet more latitude.
        limit = min(limit, max(radius / 10, 10 * BRep_Tool.MaxTolerance_s(original.wrapped, TopAbs_VERTEX)))
    return BRep_Tool.MaxTolerance_s(solid.wrapped, TopAbs_VERTEX) <= limit and BRep_Tool.MaxTolerance_s(solid.wrapped, TopAbs_EDGE) <= EXPORT_STEPS[0][0]


def _split_edges(shape, loops: list, count: int):  # noqa: ANN001, ANN202
    import build123d as cad
    from nanocct.BRepAdaptor import BRepAdaptor_Curve
    from nanocct.BRepAlgoAPI import BRepAlgoAPI_Splitter
    from nanocct.NCollection import NCollection_List
    from nanocct.TopoDS import TopoDS_Shape

    split = BRepAlgoAPI_Splitter()
    split.SetNonDestructive(True)
    inputs = NCollection_List[TopoDS_Shape]()
    inputs.Append(shape.wrapped)
    split.SetArguments(inputs)
    points = NCollection_List[TopoDS_Shape]()
    for edge in loops:
        curve = BRepAdaptor_Curve(edge.wrapped)
        first, last = curve.FirstParameter(), curve.LastParameter()
        for i in range(1, count):
            p = curve.Value(first + (last - first) * i / count)
            points.Append(cad.Vertex(p.X(), p.Y(), p.Z()).wrapped)
    split.SetTools(points)
    split.Build()
    if not split.IsDone():
        return None
    solids = shape.cast(split.Shape()).solids()
    if len(solids) != 1:
        return None
    solid = solids[0]
    if not solid.is_valid or len(solid.faces()) != len(shape.faces()) or not _within_export_tolerance(solid):
        return None
    groups = [[shape.cast(edge) for edge in split.Modified(old.wrapped)] for old in loops]
    return _mapped_rim(solid, loops, groups, count)


def _mapped_rim(solid, loops: list, groups: list, count: int):  # noqa: ANN001, ANN202
    mapped = {edge for group in groups for edge in group}
    if len(mapped) != 2 * count or not mapped.issubset(solid.edges()):
        return None
    if any(len(group) != count or abs(sum(edge.length for edge in group) - old.length) > 1e-6 * max(1, old.length)
           for old, group in zip(loops, groups, strict=True)):
        return None
    return solid, groups


class Rounding:
    """build123d's own rounding methods, each made to do what it can. For this process only, which is thrown away."""

    def __init__(self) -> None:
        self.applied = False
        self.begin()

    def begin(self) -> None:
        """Another drawing."""

        self.left_sharp = 0
        self.split_rim = False
        self.smaller = 0
        self.first_reduction: tuple[float, float] | None = None
        self.until: float | None = None

    def apply(self) -> None:
        import build123d

        if self.applied:
            return
        self.applied = True
        _older_calls(build123d)
        for owner in (build123d.Part, build123d.Face, build123d.Wire):
            for base in owner.__mro__:
                for name, place in ROUNDING.get(base.__name__, {}).items():
                    if name in vars(base) and not hasattr(vars(base)[name], "strict"):
                        setattr(base, name, self._as_far_as_it_fits(vars(base)[name], place))
        build123d.RectangleRounded = self._rectangle(build123d.RectangleRounded)

    def _as_far_as_it_fits(self, strict, place: int):  # noqa: ANN001, ANN202
        """``place``: where the method takes its edges or corners, counted after ``self``."""

        def rounded(shape, *given, **named):  # noqa: ANN001, ANN002, ANN003, ANN202
            which = "edge_list" if "edge_list" in named else "vertices" if "vertices" in named else None
            corners = list(named[which] if which else given[place])
            original = shape
            split, divisions = None, iter(())
            if strict.__name__ == "fillet":
                with contextlib.suppress(Exception):  # keep the ordinary path if the kernel cannot split this surface
                    divisions = _rim_splits(shape, corners, sys._getframe(1)) or iter(())
                    split = next(divisions, None)
                if split:
                    shape, corners = split

            def with_these(some):  # noqa: ANN001, ANN202
                if split:  # count a complete loop as one edge if it has to stay sharp
                    some = [edge for group in some for edge in group]
                result = strict(shape, *given, **{**named, which: some}) if which else strict(shape, *given[:place], some, *given[place + 1 :], **named)
                if split:
                    radius = named["radius"] if "radius" in named else given[0]
                    if not _within_export_tolerance(result, original, radius):
                        raise ValueError("Rounding exceeded the export tolerance.")
                    self.split_rim = True
                return result

            try:
                return with_these(corners)
            except Exception:  # noqa: BLE001 - the CAD kernel has many
                if self.until is None:
                    self.until = time.monotonic() + ROUNDING_SECONDS
                if split:
                    while time.monotonic() < self.until:
                        alternate = next(divisions, None)
                        if not alternate or time.monotonic() >= self.until:
                            break
                        shape, corners = alternate
                        with contextlib.suppress(Exception):
                            return with_these(corners)
                    shape, corners = split
                kept, result = self._those_that_fit(with_these, corners, [], shape)
                self.left_sharp += len(corners) - len(kept)
                return result if kept else original

        rounded.strict = strict
        return rounded

    def _those_that_fit(self, with_these, some: list, kept: list, result):  # noqa: ANN001, ANN202
        """Add as many of ``some`` as fit to those that do, halving the ones that do not."""

        if some and time.monotonic() < self.until:
            try:
                return [*kept, *some], with_these([*kept, *some])
            except Exception:  # noqa: BLE001
                if len(some) > 1:
                    for half in (some[: len(some) // 2], some[len(some) // 2 :]):
                        kept, result = self._those_that_fit(with_these, half, kept, result)
        return kept, result

    def _rectangle(self, strict):  # noqa: ANN001, ANN202
        class RectangleRounded(strict):
            """With the largest corners that fit, when those asked for do not."""

            def __init__(inner, width, height, radius, *more, **named) -> None:  # noqa: ANN001, ANN002, ANN003, N805
                fitted = min(radius, 0.499 * min(width, height))
                super().__init__(width, height, fitted, *more, **named)
                if fitted < radius:
                    self.smaller += 1
                    if self.first_reduction is None:
                        self.first_reduction = float(radius), float(fitted)

        return RectangleRounded


ROUNDING_HERE = Rounding()
BY_HAND: dict = {}


def _by_hand(text: str) -> types.ModuleType:
    """Open Maker's own functions for what somebody changed by hand (`open_maker/edits/shape.py`).

    Their text comes with the job, because nothing may lie beside this file. It is loaded once, before the design's program runs.
    """

    if text not in BY_HAND:
        ours = types.ModuleType("by_hand")
        exec(compile(text, "<by hand>", "exec"), ours.__dict__)  # noqa: S102 - written by us, and handed in by the parent
        BY_HAND[text] = ours
    return BY_HAND[text]


def main(argv: list[str], sizes: dict | None = None) -> int:
    """Draw what the request says. ``sizes``: the same program once more, roughly, with these."""

    request_path, result_path = map(Path, argv[1:3])
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        source = request["code"]
        params = request["params"] if sizes is None else sizes
        output = request["stl"]
        ROUNDING_HERE.begin()
        direct = "--direct-mesh" in argv or (sizes is None and request.get("direct_parts") is True)
        if not direct:
            ROUNDING_HERE.apply()
        edits = request.get("edits", [])
        by_hand = _by_hand(request["by_hand"]) if edits and not direct else None
        namespace = {"__builtins__": SAFE_BUILTINS, "__name__": "custom_cad", "maker_coil": maker_coil, "maker_vessel": maker_vessel, "maker_copies": maker_copies}
        # Only the direct_parts grammar starts with this import. Leave line numbers intact.
        if direct and source.startswith("from build123d import *\n"):
            namespace.update(_primitives())
            source = "\n" + source.partition("\n")[2]
        # STEP loads the kernel even for recipes. Match direct_worker for Size edits.
        step_loft = request.get("step") and (
            not edits or len(edits) == 1 and edits[0]["kind"] == "scale" and edits[0]["numbers"]["percent"] <= 200
        )
        if (direct or step_loft) and source.startswith("# Open Maker: rounded loft mesh\n"):
            program = _loft_program(source)
            namespace["maker_rounded_loft"] = _RoundedLoft
        else:
            program = compile(source, "<custom CAD>", "exec")
        exec(program, namespace, namespace)  # noqa: S102 - source passed the parent AST policy
        given, parts = namespace["build"](params), None
        scaled = isinstance(given, _Recipe) and len(edits) == 1 and edits[0]["kind"] == "scale"
        if direct and edits and not scaled:
            raise ValueError("Only a single Size edit can be applied directly.")
        if scaled:
            # Loading the kernel must not change a Size edit. Scale points once
            # and refine the mesh for enlargements. STEP also needs the scaled solid.
            Path(output).write_bytes(given.mesh(sizes is not None, edits[0]["numbers"]["percent"] / 100))
            if sizes is None and request.get("step"):
                given = _by_hand(request["by_hand"]).on_a_design(given, edits, _solid)
        else:
            if by_hand:
                given = by_hand.on_a_design(given, edits, _solid)
            if isinstance(given, dict):
                parts = _export_parts(given, output, sizes is not None)
            elif not _write_part(given, output, sizes is not None):
                raise ValueError("build123d could not write the STL")
        if sizes is None and request.get("step") and not _step(_named(given, request["name"]), request["step"]):
            raise ValueError("build123d could not write the STEP file")
        result = {"ok": True, "left_sharp": ROUNDING_HERE.left_sharp, "parts": parts}
        if isinstance(given, _RoundedLoft) and given.limited:
            result["loft_limited"] = True
        if ROUNDING_HERE.first_reduction is not None:
            result["smaller"] = [ROUNDING_HERE.smaller, *ROUNDING_HERE.first_reduction]
    except Exception as exc:  # Child sends a structured, parent-sanitised failure only.  # noqa: BLE001
        result = {"ok": False, "exception": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}
    beside = result_path.with_suffix(".new")
    beside.write_text(json.dumps(result), encoding="utf-8")
    os.replace(beside, result_path)  # whole or not there: somebody may be waiting for it
    return 0


def wait() -> None:
    """Load the drawing library, which takes longer than most drawings, and draw when the input ends.

    While somebody moves a slider the input stays open, and each line of it holds the sizes for one more rough drawing.
    A box draws one program only: a line can bring sizes, and never another program.
    """

    if sys.platform != "darwin":  # the box doesn't know who you are, and the drawing library asks, to look for your fonts
        os.getlogin = lambda: "nobody"
    if sys.platform == "win32":
        platform.system = lambda: "Windows"  # it would ask a service of Windows, wait for a second, and be refused
    # Finding round shapes in a scan is the one part that needs a machine-learning library. No drawing asks for it.
    scans = types.ModuleType("build123d.brep_from_stl")
    scans.detect_primitives = None  # type: ignore[attr-defined]
    sys.modules[scans.__name__] = scans
    with contextlib.suppress(ImportError):  # the job says so itself, in its own words
        if "--direct-mesh" not in sys.argv:
            import build123d  # noqa: F401
        elif "--prepare-parts" in sys.argv:
            _primitives()
            from nanocct import BRepMesh, StlAPI  # noqa: F401
        elif "--prepare-mesh" in sys.argv:
            import numpy  # noqa: F401
    Path(sys.argv[2]).with_name("ready").touch()
    for line in sys.stdin.buffer:
        main(sys.argv, json.loads(line))


if __name__ == "__main__":
    wait()
    status = main(sys.argv)
    sys.stderr.flush()
    # At once: Python would take half a second to tidy up the drawing library, for a process that is thrown away.
    os._exit(status)
