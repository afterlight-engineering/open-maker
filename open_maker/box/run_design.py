"""Runs one design's program inside its box, and writes the shape.

It lies in a folder of its own because the program can read that folder. Put nothing beside it.
"""

from __future__ import annotations

import builtins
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

    from OCP.StlAPI import StlAPI_Writer

    if rough:
        _mesh(part, *ROUGH)
        return _written(StlAPI_Writer(), part, path)
    chosen, before = EXPORT_STEPS[-1], plenty
    for step in reversed(EXPORT_STEPS):
        triangles = _mesh(part, *step)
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
    writer.ASCIIMode = False
    return writer.Write(part.wrapped, path)  # fails when the file passes the sandbox's size limit


def _step(shapes: list, path: str) -> bool:
    """The exact shapes, each with its name, for other CAD programs and for workshops that mill, cut or bend."""

    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    for name, shape in shapes:
        Interface_Static.SetCVal_s("write.step.product.name", name)
        if writer.Transfer(shape.wrapped, STEPControl_AsIs) != IFSelect_ReturnStatus.IFSelect_RetDone:
            return False
    return writer.Write(path) == IFSelect_ReturnStatus.IFSelect_RetDone


def _named(given, name: str) -> list:  # noqa: ANN001
    """For the STEP file, whose names are plain letters: "Lamp-v2", or "Lamp-v2 Foot" and "Lamp-v2 Lower arm"."""

    if not isinstance(given, dict):
        return [(name, _solid(given))]
    plain = ["".join(letter for letter in str(one) if letter.isascii() and (letter.isalnum() or letter in " -")).strip() or f"part {at}" for at, one in enumerate(given, 1)]
    return [(f"{name} {its}", _solid(one["shape"] if isinstance(one, dict) else one)) for its, one in zip(plain, given.values(), strict=True)]


def _shown(given, picks: dict):  # noqa: ANN001, ANN202
    """For the STEP file: only the parts that these choices show (``picks``: each choice, and its number), and none that is bought. Open Maker has looked at each ``when`` already."""

    if not isinstance(given, dict):
        return given

    def holds(when) -> bool:  # noqa: ANN001
        return all(picks.get(key) in (ones if isinstance(ones, list) else [ones]) for key, ones in (when or {}).items())

    return {name: one for name, one in given.items() if not isinstance(one, dict) or (holds(one.get("when")) and not one.get("bought"))}  # what is bought is not made


def _solid(shape, whose: str = "build(p) must return"):  # noqa: ANN001, ANN202
    """Whatever build123d calls it: a shape with a volume. It may be several solids, one beside or inside the other."""

    from build123d import BuildPart, Compound, Part, Solid

    if isinstance(shape, BuildPart):
        shape = shape.part  # a builder context: take what it built
    if isinstance(shape, (list, tuple)) and shape:
        shape = Compound([_solid(one, whose) for one in shape])
    if isinstance(shape, (Solid, Compound)) and not isinstance(shape, Part):
        shape = Part((shape if isinstance(shape, Compound) else Compound([shape])).wrapped)  # any 3D shape prints as a part
    if not isinstance(shape, Part) or not shape.volume > 0:
        raise ValueError(f"{whose} a solid build123d Part, got {type(shape).__name__}")
    return shape


MOST_PARTS = 32  # all that the program draws. Open Maker shows 12 of them at most, those that its choices pick (parts/named.py)
SAID = ("lies_on", "opens", "on", "bends", "when", "group", "fit", "bought", "colour", "relief", "print", "locked", "label")  # about a part, beside its shape


def _export_parts(given: dict, output: str, rough: bool = False, shapes: bool = False) -> list:
    """Several parts, each with its name, one after the other in one file. What is said about each goes back beside it.

    ``{"Box": box, "Lid": {"shape": lid, "lies_on": "top", "opens": {"up": 40}}}``. Open Maker itself looks whether that makes sense.
    With ``shapes`` the exact shape of each goes beside it, too, for the words that ``finish`` puts on it later (:func:`_finished`).
    """

    if not 1 <= len(given) <= MOST_PARTS:
        raise ValueError(f"A design has 1 to {MOST_PARTS} parts, not {len(given)}")
    told, triangles = [], []
    for at, (name, one) in enumerate(given.items()):
        more = one if isinstance(one, dict) else {"shape": one}
        if "shape" not in more or set(more) - {"shape", *SAID}:
            raise ValueError(f'The part "{name}" is either a shape, or {{"shape": ...}} with any of these: {", ".join(SAID)}')
        alone, solid = f"{output}.{at}", _solid(more["shape"], f'The part "{name}" must be')
        if not _export(solid, alone, rough, _plenty(len(given))):
            raise ValueError("build123d could not write the STL")
        if shapes and not _write_shape(solid, f"{alone}.brep"):
            raise ValueError("build123d could not keep the shape")
        corners = Path(alone).read_bytes()[84:]
        os.unlink(alone)
        triangles.append(corners)
        told.append({"name": str(name), "triangles": len(corners) // 50, **{one: _plain(more.get(one)) for one in SAID}})
    with open(output, "wb") as file:
        file.write(b"\0" * 80 + sum(one["triangles"] for one in told).to_bytes(4, "little"))
        file.writelines(triangles)
    return told


def _plenty(parts: int) -> int:
    """How many triangles a part may have before it gets the next coarser step: the whole stays as easy to check."""

    return min(PLENTY_OF_TRIANGLES, 2 * PLENTY_OF_TRIANGLES // parts)


def _write_shape(solid, path: str) -> bool:  # noqa: ANN001
    from OCP.BinTools import BinTools

    return bool(BinTools.Write_s(solid.wrapped, path)) and os.path.getsize(path) > 0


def _read_shape(path: str):  # noqa: ANN202
    from build123d import Part
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape

    shape = TopoDS_Shape()
    BinTools.Read_s(shape, path)
    if shape.IsNull():
        raise ValueError("The shape of a part was lost. Try again.")
    return Part(shape)


def _finish(finish, name: str, solid, params: dict):  # noqa: ANN001, ANN202
    """What ``finish`` makes of one part: the same shape when it leaves it as it is."""

    done = finish(name, solid, params)
    return done if done is solid else _solid(done, f'For "{name}", finish(name, shape, p) must return')


def _finished(finish, handed: list, params: dict, output: str, among: int) -> list:  # noqa: ANN001
    """The words on the parts that are shown, each kept from an earlier drawing (``handed``: its name and where its shape lies).

    Only what ``finish`` changed is written, one after the other in one file. ``among``: how many parts the drawing has, so that
    each is as fine as it was.
    """

    told, triangles = [], []
    for at, (name, path) in enumerate(handed):
        solid = _read_shape(path)
        done = _finish(finish, str(name), solid, params)
        if done is solid:
            told.append({"name": str(name), "same": True})
            continue
        alone = f"{output}.{at}"
        if not _export(done, alone, False, _plenty(among)):
            raise ValueError("build123d could not write the STL")
        corners = Path(alone).read_bytes()[84:]
        os.unlink(alone)
        triangles.append(corners)
        told.append({"name": str(name), "triangles": len(corners) // 50})
    with open(output, "wb") as file:
        file.write(b"\0" * 80 + (sum(len(one) for one in triangles) // 50).to_bytes(4, "little"))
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


# Rounding that does not fit is the most common way for a build to fail, and one edge of many is enough. So an
# edge or corner that cannot be rounded stays sharp, the others are rounded, and the result says how many were left.
ROUNDING = {"Mixin3D": {"fillet": 1, "chamfer": 2}, "Face": {"fillet_2d": 1, "chamfer_2d": 2}, "Wire": {"fillet_2d": 1, "chamfer_2d": 2}}
ROUNDING_SECONDS = 5.0  # for looking which ones fit; what has not been tried by then stays sharp


class Rounding:
    """build123d's own rounding methods, each made to do what it can. For this process only, which is thrown away."""

    def __init__(self) -> None:
        self.applied = False
        self.begin()

    def begin(self) -> None:
        """Another drawing."""

        self.left_sharp = 0
        self.until: float | None = None

    def apply(self) -> None:
        import build123d

        if self.applied:
            return
        self.applied = True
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

            def with_these(some):  # noqa: ANN001, ANN202
                return strict(shape, *given, **{**named, which: some}) if which else strict(shape, *given[:place], some, *given[place + 1 :], **named)

            try:
                return with_these(corners)
            except Exception:  # noqa: BLE001 - the CAD kernel has many
                if self.until is None:
                    self.until = time.monotonic() + ROUNDING_SECONDS
                kept, result = self._those_that_fit(with_these, corners, [], shape)
                self.left_sharp += len(corners) - len(kept)
                return result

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
                super().__init__(width, height, min(radius, 0.499 * min(width, height)), *more, **named)

        return RectangleRounded


ROUNDING_HERE = Rounding()


def main(argv: list[str], sizes: dict | None = None) -> int:
    """Draw what the request says. ``sizes``: the same program once more, roughly, with these."""

    request_path, result_path = map(Path, argv[1:3])
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        source = request["code"]
        params = request["params"] if sizes is None else sizes
        output = request["stl"]
        ROUNDING_HERE.begin()
        ROUNDING_HERE.apply()
        namespace = {"__builtins__": SAFE_BUILTINS, "__name__": "custom_cad"}
        exec(compile(source, "<custom CAD>", "exec"), namespace, namespace)  # noqa: S102 - source passed the parent AST policy
        if sizes is None and request.get("finish"):  # nothing is built: the parts are there, and only get their words
            finished = _finished(namespace["finish"], request["finish"], params, output, int(request["among"]))
            result = {"ok": True, "left_sharp": ROUNDING_HERE.left_sharp, "finished": finished}
        else:
            given, parts = namespace["build"](params), None
            if isinstance(given, dict):
                parts = _export_parts(given, output, sizes is not None, sizes is None and bool(request.get("shapes")))
            elif not _export(_solid(given), output, sizes is not None):
                raise ValueError("build123d could not write the STL")
            if sizes is None and request.get("step"):
                chosen = _shown(given, request.get("picks") or {})
                if isinstance(chosen, dict) and request.get("finish_with") is not None:
                    chosen = {name: _finish(namespace["finish"], str(name), _solid(one["shape"] if isinstance(one, dict) else one), request["finish_with"]) for name, one in chosen.items()}
                if not _step(_named(chosen, request["name"]), request["step"]):
                    raise ValueError("build123d could not write the STEP file")
            result = {"ok": True, "left_sharp": ROUNDING_HERE.left_sharp, "parts": parts}
    except Exception as exc:  # Child sends a structured, parent-sanitised failure only.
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

    if sys.platform == "win32":  # the box doesn't know who you are, and the drawing library asks, to look for your fonts
        os.getlogin = lambda: "nobody"
        platform.system = lambda: "Windows"  # it would ask a service of Windows, wait for a second, and be refused
    # Finding round shapes in a scan is the one part that needs a machine-learning library. No drawing asks for it.
    scans = types.ModuleType("build123d.brep_from_stl")
    scans.detect_primitives = None  # type: ignore[attr-defined]
    sys.modules[scans.__name__] = scans
    try:
        import build123d  # noqa: F401
        from OCP.BinTools import BinTools  # noqa: F401
        from OCP.BRepMesh import BRepMesh_IncrementalMesh  # noqa: F401
        from OCP.BRepTools import BRepTools  # noqa: F401
        from OCP.StlAPI import StlAPI_Writer  # noqa: F401
    except ImportError:
        pass  # the job says so itself, in its own words
    Path(sys.argv[2]).with_name("ready").touch()
    for line in sys.stdin.buffer:
        main(sys.argv, json.loads(line))


if __name__ == "__main__":
    wait()
    status = main(sys.argv)
    sys.stderr.flush()
    # At once: Python would take half a second to tidy up the drawing library, for a process that is thrown away.
    os._exit(status)
