"""What a design's program may say: ``PARAMS``, one ``build(p)``, build123d and math.

This is the first filter, not the wall. It stops honest mistakes early and in plain words. The wall is the box that
the program runs in (:mod:`box`), because a library's own modules lead around any filter like this one.
"""

from __future__ import annotations

import ast
import math
import re
from typing import Any

from .errors import MakerError
from .geometry import is_number

MAX_SOURCE_CHARS = 60_000
_SAFE_IMPORTS = {"build123d", "math"}
_DANGEROUS_NAMES = {"open", "exec", "eval", "__import__", "os", "sys", "subprocess", "socket", "sockets"}
_PARAM_KEYS = {"value", "min", "max", "step", "label"}
BOUND_KEYS = {"max_from", "max_factor", "max_offset"}
_UNITS = {"length": " mm", "angle": "°", "count": "", "ratio": "", "percent": "%"}
_PARAM_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
_PATH = re.compile(r'''(?:"(?:~|/)[^"]*"|'(?:~|/)[^']*'|(?:~|/)[^\s:]+)''')
_ALLOWED_NODES = {
    ast.Module,
    ast.Import,
    ast.ImportFrom,
    ast.alias,
    ast.Assign,
    ast.AnnAssign,
    ast.FunctionDef,
    ast.arguments,
    ast.arg,
    ast.Return,
    ast.Expr,
    ast.Pass,
    ast.If,
    ast.For,
    ast.While,
    ast.With,
    ast.withitem,
    ast.Break,
    ast.Continue,
    ast.AugAssign,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Constant,
    ast.Dict,
    ast.List,
    ast.Tuple,
    ast.Set,
    ast.Subscript,
    ast.Slice,
    ast.Attribute,
    ast.Call,
    ast.keyword,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.USub,
    ast.UAdd,
    ast.Not,
    ast.And,
    ast.Or,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
    ast.Is,
    ast.IsNot,
    ast.Raise,
    # Everyday Python CAD code: comprehensions, unpacking, conditionals, f-strings, lambdas, and
    # build123d's boolean operators (& intersect, | fuse). Imports, dunders and builtins stay checked.
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
    ast.comprehension,
    ast.Starred,
    ast.IfExp,
    ast.Lambda,
    ast.JoinedStr,
    ast.FormattedValue,
    ast.Assert,
    ast.NamedExpr,
    ast.BitAnd,
    ast.BitOr,
    ast.BitXor,
    ast.Invert,
    ast.LShift,
    ast.RShift,
    ast.MatMult,
}


def source(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise MakerError(422, "validation_error", "There is no program. It needs build123d code.", fields={"code": "Enter build123d code."})
    if len(raw) > MAX_SOURCE_CHARS:
        raise MakerError(422, "validation_error", "The program is too long.", fields={"code": f"Use at most {MAX_SOURCE_CHARS} characters."})
    return raw


def _parse(code: str) -> ast.Module:
    try:
        return ast.parse(code, filename="<custom CAD>", mode="exec")
    except SyntaxError as exc:
        raise MakerError(422, "custom_cad_refused", f"The program has a syntax error on line {exc.lineno or 1}.") from exc


def _declarations(tree: ast.Module) -> list[ast.Assign | ast.AnnAssign]:
    return [
        statement
        for statement in tree.body
        if isinstance(statement, (ast.Assign, ast.AnnAssign))
        for target in _assignment_targets(statement)
        if isinstance(target, ast.Name) and target.id == "PARAMS"
    ]


def submitted(raw: Any) -> str:
    """Catch ambiguity before literal_eval drops repeated keys. Saved versions keep their original interpretation."""

    code = source(raw)
    declarations = _declarations(_parse(code))
    if len(declarations) > 1:
        _refuse(f"PARAMS is repeated on line {declarations[1].lineno}. Keep just one declaration.")
    if declarations and isinstance(params := declarations[0].value, ast.Dict):
        for mapping in [params, *params.values]:
            if not isinstance(mapping, ast.Dict):
                continue
            seen: set[str] = set()
            for key in mapping.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    if key.value in seen:
                        _refuse(f"PARAMS repeats {key.value[:64]!r} on line {key.lineno}. Keep just one entry.")
                    seen.add(key.value)
    return code


def validate_source(code: str) -> dict[str, dict[str, float | str]]:
    """Apply the source-level allowlist and return a normalised ``PARAMS`` map."""

    tree = _parse(code)
    for node in ast.walk(tree):
        if type(node) not in _ALLOWED_NODES:
            _refuse(f"This Python construct is not allowed: {type(node).__name__}.")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _check_import(node)
        if isinstance(node, ast.Name):
            if node.id in _DANGEROUS_NAMES:
                _refuse(f"{node.id} is not allowed in a design's program.")
            if node.id.startswith("export_"):
                _refuse("The program doesn't save files. Open Maker does that.")
            if node.id.startswith("__") and node.id.endswith("__"):
                _refuse("Dunder names are not allowed in a design's program.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
            _refuse("Dunder attribute access is not allowed in a design's program.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("export_"):
            _refuse("The program doesn't save files. Open Maker does that.")

    declarations = _declarations(tree)
    params_node = declarations[0].value if declarations else None
    if params_node is None:
        _refuse("The program must declare PARAMS.")
    try:
        raw_params = ast.literal_eval(params_node)
    except (ValueError, TypeError) as exc:
        raise MakerError(422, "custom_cad_refused", "PARAMS must be a literal parameter map.") from exc
    schema = _param_schema(raw_params)

    build_functions = [statement for statement in tree.body if isinstance(statement, ast.FunctionDef) and statement.name == "build"]
    if len(build_functions) != 1:
        _refuse("The program must declare exactly one build(p) function.")
    function = build_functions[0]
    if (
        len(function.args.posonlyargs) + len(function.args.args) != 1
        or function.args.args[0].arg != "p"
        or function.args.vararg
        or function.args.kwarg
        or function.args.kwonlyargs
        or function.args.defaults
        or function.args.kw_defaults
    ):
        _refuse("build must take exactly one parameter map, p.")
    return schema


ROUNDED_LOFT = "# Open Maker: rounded loft mesh\n"


def direct_mesh(code: str) -> bool:
    """A loading hint for an already checked standalone recipe. The same code runs in the same sandbox."""

    if code.startswith(ROUNDED_LOFT):
        return True
    if "maker_coil" not in code and "maker_vessel" not in code:
        return False
    tree = _parse(code)
    if len(tree.body) != 2 or not _declarations(tree):
        return False
    build = tree.body[1]
    if not isinstance(build, ast.FunctionDef) or build.name != "build" or build.decorator_list or len(build.body) != 1:
        return False
    only = build.body[0]
    if not isinstance(only, ast.Return) or not isinstance(only.value, ast.Call):
        return False
    name = only.value.func
    return isinstance(name, ast.Name) and name.id in {"maker_coil", "maker_vessel"}


def direct_worker(code: str, edits: list[dict[str, Any]] | None) -> bool:
    """Use the same loading decision for a preview and a fresh final. STEP always uses build123d."""
    if not edits:
        return direct_mesh(code) or direct_parts(code)
    if len(edits) != 1 or edits[0]["kind"] != "scale":
        return False
    if code.startswith(ROUNDED_LOFT) and edits[0]["numbers"]["percent"] > 200:
        return False
    return direct_mesh(code)


def direct_parts(code: str) -> bool:
    """Recognize a small assembly grammar. No code or dimensions are evaluated here.

    Shapes can only be named, placed or used in one Boolean on two boxes.
    No shape inspection, mutation, conditional selection or chained Booleans.
    """
    if not code.startswith("from build123d import *\n") or ("Pos(" not in code and "maker_copies(" not in code):
        return False
    tree = _parse(code)
    if len(tree.body) != 3 or not _declarations(tree):
        return False
    declaration, build = tree.body[1:]
    if not isinstance(declaration, ast.Assign) or len(declaration.targets) != 1:
        return False
    if not isinstance(build, ast.FunctionDef) or build.decorator_list or build.returns or not build.args.args or build.args.args[0].annotation:
        return False

    variables: dict[str, str] = {}
    arity = {"Box": 3, "Cylinder": 2, "Sphere": 1}
    # Lists of shapes need Compound. Alignment constants must not become numeric offsets.
    entries = {"shape", "data", "dict"}

    def bind(target: ast.expr, kind: str) -> bool:
        if not isinstance(target, ast.Name) or target.id in {*arity, "p", "range", "Pos", "str", "Align", "maker_copies"}:
            return False
        return bool(kind) and variables.setdefault(target.id, kind) == kind

    def loop(target: ast.expr, it: ast.expr) -> bool:
        return (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range"
                and not it.keywords and all(value(x) == "data" for x in it.args) and bind(target, "data"))

    def box(node: ast.expr) -> bool:
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            node = node.right
        return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Box"

    def value(node: ast.expr) -> str:
        match node:
            case ast.Name(id=name):
                return variables.get(name, "")
            case ast.Constant() | ast.Subscript(value=ast.Name(id="p"), slice=ast.Constant()):
                return "data"
            case ast.UnaryOp(operand=x) if value(x) == "data":
                return "data"
            case ast.Tuple(elts=items) if len(items) == 3 and all(
                isinstance(x, ast.Attribute) and x.attr in {"MIN", "CENTER", "MAX"} and isinstance(x.value, ast.Name) and x.value.id == "Align" for x in items
            ):
                return "alignment"
            case ast.List(elts=items) | ast.Tuple(elts=items) if all(value(x) == "data" for x in items):
                return "data"
            case ast.Dict(keys=keys, values=items) if all(k and value(k) == "data" for k in keys) and all(value(x) in entries for x in items):
                return "dict"
            case ast.BinOp(left=ast.Call(func=ast.Name(id="Pos"), args=args, keywords=[]), op=ast.Mult(), right=shape):
                if len(args) == 3 and all(value(x) == "data" for x in args) and value(shape) == "shape":
                    return "shape"
            case ast.BinOp(left=x, right=y, op=op):
                left, right = value(x), value(y)
                if left == right == "data":
                    return "data"
                if left == right == "shape" and isinstance(op, ast.Add | ast.Sub) and box(x) and box(y):
                    return "shape"
            case ast.Call(func=ast.Name(id="str"), args=[x], keywords=[]) if value(x) == "data":
                return "data"
            case ast.Call(func=ast.Name(id="maker_copies"), args=[shape, points], keywords=[]):
                if value(shape) == "shape" and value(points) == "dict":
                    return "dict"
            case ast.Call(func=ast.Name(id=name), args=args, keywords=kw) if arity.get(name) == len(args):
                if kw and not (len(kw) == 1 and kw[0].arg == "align" and value(kw[0].value) == "alignment"):
                    return ""
                if all(value(x) == "data" for x in args):
                    return "shape"
            case ast.Subscript(value=xs, slice=i) if value(xs) == "shapes" and value(i) == "data":
                return "shape"
            case ast.ListComp(generators=[g]) | ast.DictComp(generators=[g]) if not g.ifs and loop(g.target, g.iter):
                if isinstance(node, ast.ListComp) and value(node.elt) == "shape":
                    return "shapes"
                if isinstance(node, ast.DictComp) and value(node.key) == "data" and value(node.value) == "shape":
                    return "dict"
        return ""

    def statement(node: ast.stmt) -> bool:
        match node:
            case ast.Assign(targets=[ast.Subscript(value=xs, slice=i)], value=v):
                return value(xs) == "dict" and value(i) == "data" and value(v) in entries
            case ast.Assign(targets=[target], value=v):
                return bind(target, value(v))
            case ast.Expr(value=ast.Call(func=ast.Attribute(value=xs, attr="update"), args=[v], keywords=[])):
                return value(xs) == value(v) == "dict"
            case ast.For(target=target, iter=it, body=body, orelse=[]):
                return loop(target, it) and all(map(statement, body))
        return False

    last = build.body[-1]
    try:
        return isinstance(last, ast.Return) and last.value is not None and all(map(statement, build.body[:-1])) and value(last.value) == "dict"
    except RecursionError:
        return False


def params_for(schema: dict[str, dict[str, float | str]], raw: Any) -> dict[str, float]:
    """Accept only declared finite slider values, within their published bounds."""

    if raw is None:
        raw = {name: spec["value"] for name, spec in schema.items()}
    if not isinstance(raw, dict):
        raise MakerError(422, "validation_error", "Enter the custom design dimensions.", fields={"params": "Enter custom dimensions."})
    fields: dict[str, str] = {}
    values: dict[str, float] = {}
    for name, spec in schema.items():
        value = raw.get(name)
        kind = spec.get("kind", "length")
        if not is_number(value):
            fields[name] = "Enter a finite number in millimetres." if kind == "length" else "Enter a finite number."
            continue
        numeric = float(value)
        if not float(spec["min"]) <= numeric <= float(spec["max"]):
            fields[name] = f"Use {_number(spec['min'])} to {_number(spec['max'])}{_UNITS[str(kind)]}."
        elif kind == "count" and not numeric.is_integer():
            fields[name] = "Enter a whole number."
        else:
            values[name] = int(numeric) if kind == "count" else numeric

    # Check all pairs against the same proposed sizes. Never move one slider to accommodate another.
    for name, spec in schema.items():
        other = spec.get("max_from")
        if not isinstance(other, str) or name not in values or other not in values:
            continue
        limit = float(spec["max_factor"]) * values[other] + float(spec["max_offset"])
        kind = str(spec.get("kind", "length"))
        if kind == "count":
            limit = math.floor(limit + 1e-12)
        elif math.isclose(values[name], limit, rel_tol=1e-12, abs_tol=1e-12):
            continue
        if values[name] > limit:
            label, unit = schema[other]["label"], _UNITS[kind]
            if limit < float(spec["min"]):
                fields[name] = f"Increase {label}. No {spec['label']} fits at {values[other]:.12g}{unit}."
            else:
                fields[name] = f"Use at most {limit:.12g}{unit} for {label} {values[other]:.12g}{unit}."
    for name in sorted(set(raw) - set(schema)):
        fields[name] = "This custom design field is not supported."
    if fields:
        raise MakerError(422, "validation_error", "Check the highlighted dimensions.", fields=fields)
    return values


def _check_import(node: ast.Import | ast.ImportFrom) -> None:
    names = [alias.name for alias in node.names]
    if any(name.startswith("_") or (alias.asname or "").startswith("_") for alias, name in zip(node.names, names)):
        _refuse("Private names cannot be imported.")  # e.g. from build123d import __builtins__
    module = node.module if isinstance(node, ast.ImportFrom) else None
    forbidden = set(names) | ({module} if module else set())
    blocked = sorted(name for name in forbidden if name in _DANGEROUS_NAMES)
    if blocked:
        _refuse(f"{blocked[0]} is not allowed in a design's program.")
    allowed = module in _SAFE_IMPORTS if module is not None else all(name in _SAFE_IMPORTS for name in names)
    if getattr(node, "level", 0) or not allowed:
        _refuse("Only build123d and math may be imported.")


def _assignment_targets(node: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
    return node.targets if isinstance(node, ast.Assign) else [node.target]


def _param_schema(raw: Any) -> dict[str, dict[str, float | str]]:
    if not isinstance(raw, dict) or not raw:
        _refuse("PARAMS must contain at least one slider definition.")
    schema: dict[str, dict[str, float | str]] = {}
    for name, item in raw.items():
        if not isinstance(name, str) or not _PARAM_NAME.fullmatch(name):
            _refuse("Each PARAMS name must use letters, numbers and underscores.")
        if not isinstance(item, dict) or not _PARAM_KEYS.issubset(item):
            _refuse(f"PARAMS.{name} needs value, min, max, step and label.")
        if unknown := set(item) - _PARAM_KEYS - {"kind"} - BOUND_KEYS:
            _refuse(f"PARAMS.{name} has an unsupported field: {next(iter(unknown))!r}.")
        kind = item.get("kind", "length")
        if not isinstance(kind, str) or kind not in _UNITS:
            _refuse(f"PARAMS.{name}.kind must be one of {', '.join(_UNITS)}.")
        numbers: dict[str, float] = {}
        for key in ("value", "min", "max", "step"):
            value = item[key]
            if not is_number(value):
                _refuse(f"PARAMS.{name}.{key} must be a finite number.")
            if kind == "count":
                if value < 0 or not float(value).is_integer():
                    _refuse(f"PARAMS.{name}.{key} must be a nonnegative whole number for a count.")
                if value >= 2**53:  # largest safe integer in the browser is 2**53 - 1
                    _refuse(f"PARAMS.{name}.{key} is too large for a count slider.")
            numbers[key] = float(value)
        if numbers["min"] > numbers["max"] or not numbers["min"] <= numbers["value"] <= numbers["max"] or numbers["step"] <= 0:
            _refuse(f"PARAMS.{name} has invalid slider bounds.")
        label = item["label"]
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
            _refuse(f"PARAMS.{name}.label must be 1 to 80 characters.")
        schema[name] = {**numbers, "label": label.strip()}
        if "kind" in item:
            schema[name]["kind"] = kind

    # A limit may name a later slider. Check both ends of its range so the calculation stays finite throughout.
    for name, item in raw.items():
        if BOUND_KEYS.isdisjoint(item):
            continue
        other = item.get("max_from")
        if not isinstance(other, str) or other not in schema or name == other:
            _refuse(f"PARAMS.{name}.max_from must name another slider.")
        if schema[name].get("kind", "length") != schema[other].get("kind", "length"):
            _refuse(f"PARAMS.{name}.max_from must name a slider of the same kind.")
        factor, offset = item.get("max_factor", 1), item.get("max_offset", 0)
        if not is_number(factor) or factor <= 0:
            _refuse(f"PARAMS.{name}.max_factor must be a positive finite number.")
        if not is_number(offset):
            _refuse(f"PARAMS.{name}.max_offset must be a finite number.")
        if not all(is_number(factor * float(schema[other][end]) + offset) for end in ("min", "max")):
            _refuse(f"PARAMS.{name} needs a finite limit across the range of {other}.")
        schema[name].update(max_from=other, max_factor=float(factor), max_offset=float(offset))
    if any("max_from" in spec for spec in schema.values()):
        params_for(schema, None)
    return schema


def safe_traceback(exception: str, detail: str) -> str:
    lines = re.findall(r'<custom CAD>"?, line (\d+)', detail)
    position = f"Line {lines[-1]}: " if lines else ""  # the deepest frame in the person's code
    text = _PATH.sub("<path>", exception.strip())[:240]
    return f"{position}{text or 'An error without words'}"


def _number(value: float | str) -> str:
    return f"{float(value):g}"


def _refuse(message: str) -> None:
    raise MakerError(422, "custom_cad_refused", message)
