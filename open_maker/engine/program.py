"""What a design's program may say: ``PARAMS`` (sliders and choices, see docs/parts.md), one ``build(p)``, perhaps one ``finish(name, shape, p)``, build123d and math.

This is the first filter, not the wall. It stops honest mistakes early and in plain words. The wall is the box that
the program runs in (:mod:`box`), because a library's own modules lead around any filter like this one.
"""

from __future__ import annotations

import ast
import re
from typing import Any

from .errors import MakerError
from .geometry import is_number

MAX_SOURCE_CHARS = 60_000
_SAFE_IMPORTS = {"build123d", "math"}
_DANGEROUS_NAMES = {"open", "exec", "eval", "__import__", "os", "sys", "subprocess", "socket", "sockets"}
_PARAM_KEYS = {"value", "min", "max", "step", "label"}
_CHOICE_KEYS = {"value", "choices", "label"}  # and "picks": True for a choice that only picks which parts are shown, and "groups" for headings
MOST_CHOICES, LONGEST_CHOICE = 12, 40
LONGEST_TEXT = 80  # a name on a stand, a line on a sign: never a letter
PHOTO = re.compile(r"[0-9a-f]{12}\Z")  # one of My lithophanes. No photo is ""
MOST_PHOTOS = 2  # each one a panel that Open Maker makes itself, outside the box, so this keeps its memory in bounds
SAMPLE = "5a3b1e000001"  # our sample lithophane, a photo of ours that comes with Open Maker (`open_maker/samples`)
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


def validate_source(code: str) -> dict[str, dict[str, Any]]:
    """Apply the source-level allowlist and return a normalised ``PARAMS`` map."""

    try:
        tree = ast.parse(code, filename="<custom CAD>", mode="exec")
    except SyntaxError as exc:
        raise MakerError(422, "custom_cad_refused", f"The program has a syntax error on line {exc.lineno or 1}.") from exc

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

    params_node = next(
        (
            statement.value
            for statement in tree.body
            if isinstance(statement, (ast.Assign, ast.AnnAssign))
            and any(isinstance(target, ast.Name) and target.id == "PARAMS" for target in _assignment_targets(statement))
        ),
        None,
    )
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
    finishing = _finishing(tree)
    if len(finishing) > 1:
        _refuse("The program may declare one finish(name, shape, p) function, not more.")
    if finishing and not _takes(finishing[0], ("name", "shape", "p")):
        _refuse("finish must take a part's name, its shape and the parameter map: finish(name, shape, p).")
    if finishing and not wording(schema):
        _refuse("finish(name, shape, p) puts words on the parts that are shown, so PARAMS needs a text for it.")
    from ..parts import printing  # noqa: PLC0415 - the parts know the words of the slicers, and nothing of the engine needs them before

    try:
        printing.of_program(code)  # how it is printed: checked now, so that a wrong word is told while drawing and not at the download
    except MakerError as exc:
        _refuse(str(exc))
    return schema


def finishes(code: str) -> bool:
    """Whether the program has a ``finish(name, shape, p)``: then ``build(p)`` never gets the words, and only the parts that
    are shown get them, each from ``finish``. The program has passed :func:`validate_source`."""

    return bool(_finishing(ast.parse(code, filename="<custom CAD>", mode="exec")))


def _finishing(tree: ast.Module) -> list[ast.FunctionDef]:
    return [statement for statement in tree.body if isinstance(statement, ast.FunctionDef) and statement.name == "finish"]


def _takes(function: ast.FunctionDef, names: tuple[str, ...]) -> bool:
    given = function.args
    return [one.arg for one in given.args] == list(names) and not (given.posonlyargs or given.vararg or given.kwarg or given.kwonlyargs or given.defaults or given.kw_defaults)


def params_for(schema: dict[str, dict[str, Any]], raw: Any) -> dict[str, float | str]:
    """Accept only declared finite slider values, within their published bounds. A choice is the number of one of its choices,
    and a text is a line of words."""

    if raw is None:
        return offered(schema, {name: spec["value"] if "text" in spec else float(spec["value"]) for name, spec in schema.items()})
    if not isinstance(raw, dict):
        raise MakerError(422, "validation_error", "Enter the custom design dimensions.", fields={"params": "Enter custom dimensions."})
    fields: dict[str, str] = {}
    values: dict[str, float | str] = {}
    for name, spec in schema.items():
        value = raw.get(name)
        if "text" in spec:
            wrong = text_fault(spec, value)
            if wrong:
                fields[name] = wrong
            else:
                values[name] = value
            continue
        if not is_number(value):
            fields[name] = "Choose one of its choices." if "choices" in spec else "Enter a finite number in millimetres."
            continue
        numeric = float(value)
        if "choices" in spec and (numeric != int(numeric) or not 0 <= numeric < len(spec["choices"])):
            fields[name] = "Choose one of its choices."
        elif not float(spec["min"]) <= numeric <= float(spec["max"]):
            fields[name] = f"Use {_number(spec['min'])} to {_number(spec['max'])} mm."
        else:
            values[name] = numeric
    for name in sorted(set(raw) - set(schema)):
        fields[name] = "This custom design field is not supported."
    if fields:
        raise MakerError(422, "validation_error", "Check the highlighted dimensions.", fields=fields)
    return offered(schema, values)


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


def text_fault(spec: dict[str, Any], value: Any) -> str | None:
    """What is wrong with a text for this field, in a few words, or nothing."""

    if not isinstance(value, str):
        return "Write it as words."
    if len(value) > spec["longest"]:
        return f"Use at most {spec['longest']} characters."
    if not value.isprintable():
        return "Use one line, without tabs or other unseen characters."
    if "lithophane" in spec and value and not PHOTO.match(value):
        return "Choose one of your lithophanes."
    return None


def given_well(spec: dict[str, Any], value: Any) -> bool:
    """A number for a slider or a choice, words for a text. Whether it is in its range is :func:`params_for`'s to say."""

    return isinstance(value, str) if "text" in spec else is_number(value)


def as_given(spec: dict[str, Any], value: Any) -> float | str:
    return value if "text" in spec else float(value)


def texts(schema: dict[str, dict[str, Any]]) -> set[str]:
    """The fields of words. Nothing lies between two texts, so nothing is stretched or guessed for them."""

    return {name for name, size in schema.items() if "text" in size}


def wording(schema: dict[str, dict[str, Any]]) -> set[str]:
    """The texts that are words, like a name on a stand. A photo is kept as a text too, but it only picks one of My lithophanes."""

    return texts(schema) - set(photos(schema))


def pickers(schema: dict[str, dict[str, Any]]) -> set[str]:
    """The choices that only pick which parts are shown. ``build(p)`` never gets them, so changing one draws nothing."""

    return {name for name, size in schema.items() if size.get("picks")}


def _param_schema(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict) or not raw:
        _refuse("PARAMS must contain at least one slider definition.")
    schema: dict[str, dict[str, Any]] = {}
    for name, item in raw.items():
        if not isinstance(name, str) or not _PARAM_NAME.fullmatch(name):
            _refuse("Each PARAMS name must use letters, numbers and underscores.")
        if isinstance(item, dict) and "choices" in item:
            schema[name] = _choice(name, item)
            continue
        if isinstance(item, dict) and "text" in item:
            schema[name] = _text(name, item)
            continue
        if isinstance(item, dict) and "lithophane" in item:
            schema[name] = _photo(name, item)
            continue
        if not isinstance(item, dict) or set(item) != _PARAM_KEYS:
            _refuse("Each PARAMS value needs value, min, max, step and label.")
        numbers: dict[str, float] = {}
        for key in ("value", "min", "max", "step"):
            value = item[key]
            if not is_number(value):
                _refuse(f"PARAMS.{name}.{key} must be a finite number.")
            numbers[key] = float(value)
        if numbers["min"] > numbers["max"] or not numbers["min"] <= numbers["value"] <= numbers["max"] or numbers["step"] <= 0:
            _refuse(f"PARAMS.{name} has invalid slider bounds.")
        label = item["label"]
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
            _refuse(f"PARAMS.{name}.label must be 1 to 80 characters.")
        schema[name] = {**numbers, "label": label.strip()}
    into = [size["lithophane"].casefold() for size in schema.values() if "lithophane" in size]
    if len(into) != len(set(into)):
        _refuse("Two photos in PARAMS go into the same part. Each part takes one photo.")
    if len(into) > MOST_PHOTOS:
        _refuse(f"PARAMS has {len(into)} photos. A design takes at most {MOST_PHOTOS}: each makes a panel of up to a million triangles.")
    for name, size in schema.items():
        for other in {other for when in [*size.get("only", {}).values(), *size.get("shown_with", [])] for other in when}:
            if "text" in schema.get(other, {"text": True}):
                _refuse(f"PARAMS.{name}.only names {other}, which is no slider or choice in PARAMS.")
        sized_by = schema.get(size.get("sized_by", ""), {}) if "sized_by" in size else None
        if sized_by is not None and ("choices" not in sized_by or "picks" in sized_by):
            _refuse(f"PARAMS.{name}.sized_by names {size['sized_by']}, which is no choice in PARAMS that draws the design anew.")
    return schema


def _text(name: str, item: dict[str, Any]) -> dict[str, Any]:
    """``{"label": "Name on the stand", "text": "", "max": 40}``: a field of words. ``build(p)`` gets the words."""

    if not {"label", "text"} <= set(item) <= {"label", "text", "max", "only"}:
        _refuse(f"PARAMS.{name} is a text: it needs label and text, and may say max and only.")
    longest, label = item.get("max", 40), item["label"]
    if type(longest) is not int or not 1 <= longest <= LONGEST_TEXT:
        _refuse(f"PARAMS.{name}.max is how many characters it takes, from 1 to {LONGEST_TEXT}.")
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
        _refuse(f"PARAMS.{name}.label must be 1 to 80 characters.")
    spec = {"value": item["text"], "label": label.strip(), "text": True, "longest": longest, **({"shown_with": _shown_with(name, item["only"])} if "only" in item else {})}
    wrong = text_fault(spec, item["text"])
    if wrong:
        _refuse(f"PARAMS.{name}.text is the words it starts with. {wrong}")
    return spec


def _shown_with(name: str, said: Any) -> list[dict[str, list[float]]]:
    """``{"left": [3, 4, 5]}``: a text that is shown only while other sizes are so, like a name only with a phone stand. A list of
    them, ``[{"left": [3, 4, 5]}, {"right": [3, 4, 5]}]``, shows it while any one of them holds: a stand on either side.

    Kept as that list. Hidden, it keeps its words, and ``build(p)`` and ``finish`` still get them, so a program draws them only
    where they go. Whether those sizes are there is looked at in :func:`_param_schema`.
    """

    wrong = f"PARAMS.{name}.only names the sizes it is shown with, like {{\"left\": [3, 4, 5]}}, or a list of those for any one of them."
    whens = said if isinstance(said, list) else [said]
    if not 1 <= len(whens) <= MOST_CHOICES:
        _refuse(wrong)
    return [_sizes_when(name, when, wrong) for when in whens]


def _sizes_when(name: str, when: Any, wrong: str) -> dict[str, list[float]]:
    """``{"size": 0, "left": [3, 4]}``: other sizes, each one number or a list of them, all of which have to hold."""

    if not isinstance(when, dict) or not when:
        _refuse(wrong)
    sizes: dict[str, list[float]] = {}
    for other, values in when.items():
        listed = values if isinstance(values, list) else [values]
        if not isinstance(other, str) or other == name or not 1 <= len(listed) <= MOST_CHOICES or not all(is_number(one) for one in listed):
            _refuse(wrong)
        sizes[other] = [float(one) for one in listed]
    return sizes


def _photo(name: str, item: dict[str, Any]) -> dict[str, Any]:
    """``{"label": "Photo", "lithophane": "Lithophane"}``: one of My lithophanes, for the part of that name, which says its ``relief``.

    ``build(p)`` never gets it: the photo's panel takes the place of that part's shape, made outside the box. Kept, it is the
    number of the photo, or "" for none, like a text that only picks.
    """

    if not {"label", "lithophane"} <= set(item) <= {"label", "lithophane", "sized_by", "start"}:
        _refuse(f"PARAMS.{name} is a photo: it needs label and lithophane, the name of the part it goes into, and may say sized_by and start.")
    if item.get("start", "sample") != "sample":
        _refuse(f"PARAMS.{name}.start may only be \"sample\": then a new design starts with our sample lithophane in it.")
    part, label = item["lithophane"], item["label"]
    if not isinstance(part, str) or not 1 <= len(part.strip()) <= 40:
        _refuse(f"PARAMS.{name}.lithophane is the name of the part the photo goes into, 1 to 40 characters.")
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
        _refuse(f"PARAMS.{name}.label must be 1 to 80 characters.")
    sized_by = item.get("sized_by")
    if sized_by is not None and not (isinstance(sized_by, str) and _PARAM_NAME.fullmatch(sized_by)):
        _refuse(f"PARAMS.{name}.sized_by is the name of the choice that sets how big its panel is, like \"size\".")
    return {"value": SAMPLE if item.get("start") == "sample" else "", "label": label.strip(), "lithophane": " ".join(part.split()), "text": True, "longest": 12, "picks": True, **({"sized_by": sized_by} if sized_by else {})}


def photos(schema: dict[str, dict[str, Any]]) -> dict[str, str]:
    """The photos in PARAMS: the name of each, and the part it goes into."""

    return {name: size["lithophane"] for name, size in schema.items() if "lithophane" in size}


def _choice(name: str, item: dict[str, Any]) -> dict[str, Any]:
    """``{"label": "Size", "choices": ["Small", "Medium"], "value": 0}``: buttons instead of a slider. ``build(p)`` gets the number of the one chosen."""

    if not _CHOICE_KEYS <= set(item) <= _CHOICE_KEYS | {"picks", "groups", "only"} or item.get("picks", True) is not True:
        _refuse(f"PARAMS.{name} is a choice: it needs value, choices and label, and may say \"picks\": True, \"groups\" and \"only\".")
    choices, value, label = item["choices"], item["value"], item["label"]
    if not isinstance(choices, list) or not 2 <= len(choices) <= MOST_CHOICES or not all(isinstance(one, str) and 1 <= len(one.strip()) <= LONGEST_CHOICE for one in choices):
        _refuse(f"PARAMS.{name}.choices must be a list of 2 to {MOST_CHOICES} words, each 1 to {LONGEST_CHOICE} characters.")
    if type(value) is not int or not 0 <= value < len(choices):
        _refuse(f"PARAMS.{name}.value is the number of the choice it starts with, from 0 to {len(choices) - 1}.")
    if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
        _refuse(f"PARAMS.{name}.label must be 1 to 80 characters.")
    groups = _groups(name, item.get("groups"), len(choices))
    only = _only(name, item.get("only"), [one.strip() for one in choices])
    # As a slider it would have these numbers, so everything that only knows sliders works with it, too.
    return {"value": float(value), "min": 0.0, "max": float(len(choices) - 1), "step": 1.0, "label": label.strip(), "choices": [one.strip() for one in choices], **({"picks": True} if "picks" in item else {}), **({"groups": groups} if groups else {}), **({"only": only} if only else {})}


def _only(name: str, said: Any, choices: list[str]) -> dict[str, dict[str, list[float]]] | None:
    """``{"MagSafe big": {"size": 0}}``: a choice that is offered only while other sizes are so, one number or a list of them.

    Kept by the number of the choice, ``{"5": {"size": [0.0]}}``. The first choice is always offered, so that one that isn't
    can move to the nearest one before it (:func:`offered`). Whether those sizes are there is looked at in :func:`_param_schema`.
    """

    if said is None:
        return None
    wrong = f"PARAMS.{name}.only names a choice and the sizes it is offered with, like {{\"MagSafe big\": {{\"size\": 0}}}}. The first choice is always offered."
    if not isinstance(said, dict) or not said:
        _refuse(wrong)
    only: dict[str, dict[str, list[float]]] = {}
    for choice, when in said.items():
        at = choices.index(choice.strip()) if isinstance(choice, str) and choice.strip() in choices else 0
        if at == 0:
            _refuse(wrong)
        only[str(at)] = _sizes_when(name, when, wrong)
    return only


def offered(schema: dict[str, dict[str, Any]], values: dict[str, Any]) -> dict[str, Any]:
    """The sizes, where a choice that isn't offered with the others (its ``only``) has moved to the nearest one before it that is:
    MagSafe big becomes MagSafe on a lamp that has one stand for every phone."""

    moved = dict(values)
    for name, spec in schema.items():
        only = spec.get("only")
        if not only or not is_number(moved.get(name)):
            continue
        at = int(moved[name])
        while at > 0 and not all(is_number(moved.get(other)) and float(moved[other]) in ones for other, ones in only.get(str(at), {}).items()):
            at -= 1
        moved[name] = float(at)
    return moved


def _groups(name: str, said: Any, choices: int) -> dict[str, list[int]] | None:
    """``{"Holders": [1, 2], "Phone stands": [3, 4, 5]}``: headings in the list of choices. A choice in none of them stands above them."""

    if said is None:
        return None
    wrong = f"PARAMS.{name}.groups gives headings the numbers of their choices, like {{\"Holders\": [1, 2]}}, each choice under one heading at most."
    if not isinstance(said, dict) or not 1 <= len(said) <= MOST_CHOICES:
        _refuse(wrong)
    groups: dict[str, list[int]] = {}
    for heading, ones in said.items():
        if not isinstance(heading, str) or not 1 <= len(heading.strip()) <= LONGEST_CHOICE or heading.strip() in groups:
            _refuse(wrong)
        if not isinstance(ones, list) or not ones or not all(type(one) is int and 0 <= one < choices for one in ones):
            _refuse(wrong)
        groups[heading.strip()] = ones
    every = [one for ones in groups.values() for one in ones]
    if len(every) != len(set(every)):
        _refuse(wrong)
    return groups


def safe_traceback(exception: str, detail: str) -> str:
    lines = re.findall(r'<custom CAD>"?, line (\d+)', detail)
    position = f"Line {lines[-1]}: " if lines else ""  # the deepest frame in the person's code
    text = _PATH.sub("<path>", exception.strip())[:240]
    return f"{position}{text or 'An error without words'}"


def _number(value: float | str) -> str:
    return f"{float(value):g}"


def _refuse(message: str) -> None:
    raise MakerError(422, "custom_cad_refused", message)
