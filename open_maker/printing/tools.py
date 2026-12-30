"""Call the operations a plugin declares and read only the fields Open Maker expects."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..words import understood
from .sockets import bad_answer
from .stdio import Client

if TYPE_CHECKING:
    from pathlib import Path

    from ..printers.printer import Printer as PrinterChoice
    from .plugs import Installed
    from .sockets import Use


def _object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise bad_answer()
    return value


class SlicerTools:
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
