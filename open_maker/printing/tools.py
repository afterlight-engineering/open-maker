"""Call the operations a plugin declares and read only the fields Open Maker expects."""

from __future__ import annotations

import base64
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast, get_args

from ..paths import within
from ..words import understood
from .sockets import ErrorKind, Feature, State
from .stdio import Client, Unseen, bad_answer

if TYPE_CHECKING:
    from ..printers.printer import Printer as PrinterChoice
    from .plugs import Installed
    from .sockets import Fault, Loaded, PrintState, Slice, SlicerHere, Use


def _text(value: Any, longest: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > longest or not value.isprintable():
        raise bad_answer()
    return value


def _object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise bad_answer()
    return value


def _number(value: Any, up_to: float = 1e9) -> float:
    if type(value) not in (int, float) or not 0 <= value <= up_to or not math.isfinite(value):
        raise bad_answer()
    return float(value)


def _integer(value: Any) -> int:
    if type(value) is not int or not 0 <= value <= 1_000_000_000:
        raise bad_answer()
    return value


def _maybe_int(value: Any) -> int | None:
    return None if value is None else _integer(value)


def _maybe_number(value: Any, up_to: float = 1e9) -> float | None:
    return None if value is None else _number(value, up_to)


def _fault(value: Any) -> Fault | None:
    if value is None:
        return None
    fault = _object(value)
    kind = fault.get("kind")
    return {
        "kind": cast(ErrorKind, kind if kind in get_args(ErrorKind) else "other"),
        "code": _text(fault.get("code")),
        "says": _text(fault.get("says"), 512),
    }


class Tools:
    def __init__(self, installed: Installed) -> None:
        self.calls = installed.plug.calls
        self.client = Client(installed)

    def close(self) -> None:
        self.client.close()

    def _call(self, operation: str, **arguments: Any) -> dict[str, Any]:
        tool = self.calls.get(operation)
        if tool is None:
            raise bad_answer()
        return self.client.call(tool, arguments)

    def _value(self, operation: str, **arguments: Any) -> Any:
        answer = self._call(operation, **arguments)
        if isinstance(ready := answer.get("structuredContent"), dict):
            return ready.get("value") if set(ready) == {"value"} else ready
        content = answer.get("content")
        if isinstance(content, list) and len(content) == 1:
            first = _object(content[0])
            if first.get("type") == "text" and isinstance(text := first.get("text"), str):
                try:
                    return understood(text)
                except ValueError:
                    raise bad_answer() from None
        raise bad_answer()


class PrinterTools(Tools):
    def state(self) -> PrintState:
        try:
            row = _object(self._value("state"))
        except Unseen:
            return {
                "state": "unseen", "done": None, "layer": None, "layers": None, "seconds_left": None,
                "nozzle_c": None, "bed_c": None, "error": {"kind": "no_answer", "code": "printer_unseen", "says": "I can't see the printer."},
            }
        state = row.get("state")
        if state not in get_args(State):
            raise bad_answer()
        return {
            "state": cast(State, state), "done": _maybe_number(row.get("done"), 1), "layer": _maybe_int(row.get("layer")),
            "layers": _maybe_int(row.get("layers")), "seconds_left": _maybe_int(row.get("seconds_left")),
            "nozzle_c": _maybe_number(row.get("nozzle_c"), 1000), "bed_c": _maybe_number(row.get("bed_c"), 1000), "error": _fault(row.get("error")),
        }

    def loaded(self) -> list[Loaded]:
        slots = self._value("loaded")
        if not isinstance(slots, list) or len(slots) > 64:
            raise bad_answer()
        return [{"slot": _integer(one.get("slot")), "material": _text(one.get("material")), "colour": _text(one.get("colour"), 12)}
                for one in map(_object, slots)]

    def picture(self) -> bytes | None:
        if "picture" not in self.calls:
            return None
        answer = self._call("picture")
        if answer.get("structuredContent") == {"value": None} or answer.get("content") == []:
            return None
        content = answer.get("content")
        if not isinstance(content, list) or len(content) != 1:
            raise bad_answer()
        first = _object(content[0])
        if first.get("type") != "image" or first.get("mimeType") != "image/jpeg" or not isinstance(data := first.get("data"), str):
            raise bad_answer()
        try:
            picture = base64.b64decode(data, validate=True)
        except ValueError:
            raise bad_answer() from None
        if not picture.startswith(b"\xff\xd8") or not picture.endswith(b"\xff\xd9"):
            raise bad_answer()
        return picture

    def can(self) -> set[Feature]:
        values = self._value("can")
        if not isinstance(values, list) or any(not isinstance(one, str) for one in values):
            raise bad_answer()
        needed = {"pause": {"pause", "go_on"}, "stop": {"stop"}, "light": {"light"}, "camera": {"picture"}}
        return {cast(Feature, one) for one in values if one in needed and needed[one] <= self.calls.keys()}

    def send(self, file: Path) -> str:
        return _text(self._value("send", file=str(file)))

    def start(self, name: str, word: str) -> None:
        self._call("start", name=name, word=word)

    def pause(self) -> None:
        self._call("pause")

    def go_on(self) -> None:
        self._call("go_on")

    def stop(self) -> None:
        self._call("stop")

    def light(self, on: bool) -> None:
        self._call("light", on=on)


class SlicerTools(Tools):
    def here(self) -> SlicerHere | None:
        value = self._value("here")
        if value is None:
            return None
        row = _object(value)
        return {"name": _text(row.get("name")), "version": _text(row.get("version"))}

    def settings(self, printer: PrinterChoice, material: str, use: Use) -> str:
        return _text(self._value("settings", printer=printer, material=material, use=use))

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> Slice:
        row = _object(self._value("slice", files=[str(file) for file in files], settings=settings, supports=supports, brim=brim))
        folder = files[0].parent.resolve()
        returned = Path(_text(row.get("file"), 1024))
        if returned.is_absolute():
            if not returned.is_relative_to(folder):
                raise bad_answer()
            returned = returned.relative_to(folder)
        file = within(folder, returned.as_posix())
        warnings = row.get("warnings")
        if not file.is_file() or not isinstance(warnings, list) or len(warnings) > 64:
            raise bad_answer()
        return {
            "file": file, "seconds": _integer(row.get("seconds")), "layers": _integer(row.get("layers")), "grams": _number(row.get("grams")),
            "supports_seconds": _integer(row.get("supports_seconds")), "warnings": [_text(one, 512) for one in warnings],
        }
