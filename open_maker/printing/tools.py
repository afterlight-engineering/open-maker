"""Call the operations a plugin declares and read only the fields Open Maker expects."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast, get_args

from ..engine.geometry import is_number
from ..words import understood
from .result import text, whole
from .sockets import ErrorKind, Feature, State, Unseen, bad_answer
from .stdio import SLICE_SECONDS, Client

if TYPE_CHECKING:
    from pathlib import Path

    from ..printers.printer import Printer as PrinterChoice
    from .plugs import Installed
    from .sockets import Fault, Loaded, PrintState, Use


def _object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise bad_answer()
    return value


class _Tools:
    def __init__(self, installed: Installed) -> None:
        self.calls = installed.plug.calls
        self.client = Client(installed)

    def close(self) -> None:
        self.client.close()

    def _call(self, operation: str, **arguments: Any) -> dict[str, Any]:
        tool = self.calls.get(operation)
        if tool is None:
            raise bad_answer()
        return self.client.call(tool, arguments, SLICE_SECONDS if operation == "slice" else None)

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


class SlicerTools(_Tools):
    def here(self) -> dict[str, Any] | None:
        value = self._value("here")
        return None if value is None else _object(value)

    def settings(self, printer: PrinterChoice, material: str, use: Use, *, process: dict[str, Any]) -> str:
        value = self._value("settings", printer=printer, material=material, use=use, **({"process": process} if process else {}))
        if not isinstance(value, str):
            raise bad_answer()
        return value

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> dict[str, Any]:
        return _object(self._value("slice", files=[str(file) for file in files], settings=settings, supports=supports, brim=brim))


def _number(value: Any, most: float) -> float | None:
    if value is not None and (not is_number(value) or not 0 <= value <= most):
        raise bad_answer()
    return None if value is None else float(value)


def _whole(value: Any) -> int | None:
    return None if value is None else whole(value)


def _fault(value: Any) -> Fault | None:
    if value is None:
        return None
    fault = _object(value)
    kind = fault.get("kind")
    return {"kind": cast("ErrorKind", kind if kind in get_args(ErrorKind) else "other"), "code": text(fault.get("code")), "says": text(fault.get("says"), 512)}


class PrinterTools(_Tools):
    def state(self) -> PrintState:
        try:
            row = _object(self._value("state"))
        except Unseen as exc:
            return {"state": "unseen", "done": None, "layer": None, "layers": None, "seconds_left": None, "nozzle_c": None, "bed_c": None,
                    "error": {"kind": "no_answer", "code": exc.code, "says": str(exc)}}
        if (state := row.get("state")) not in get_args(State):
            raise bad_answer()
        return {"state": cast("State", state), "done": _number(row.get("done"), 1), "layer": _whole(row.get("layer")), "layers": _whole(row.get("layers")),
                "seconds_left": _whole(row.get("seconds_left")), "nozzle_c": _number(row.get("nozzle_c"), 1000), "bed_c": _number(row.get("bed_c"), 1000),
                "error": _fault(row.get("error"))}

    def loaded(self) -> list[Loaded]:
        slots = self._value("loaded")
        if not isinstance(slots, list) or len(slots) > 64:
            raise bad_answer()
        return [{"slot": whole(one.get("slot")), "material": text(one.get("material")), "colour": text(one.get("colour"), 12)} for one in map(_object, slots)]

    def can(self) -> set[Feature]:
        """What the plugin has no tool for gets no button, whatever it says."""
        says = self._value("can")
        if not isinstance(says, list):
            raise bad_answer()
        needs = {"pause": {"pause", "go_on"}, "stop": {"stop"}, "light": {"light"}}
        return {feature for feature in get_args(Feature) if feature in says and needs[feature] <= self.calls.keys()}

    def send(self, file: Path) -> str:
        return text(self._value("send", file=str(file)))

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
