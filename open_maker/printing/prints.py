"""From a reviewed slice to a print. One printer is open at a time, and nothing is ever sent to it a second time by itself."""

from __future__ import annotations

import secrets
import tempfile
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine.errors import MakerError
from ..system import put
from .sockets import Unseen
from .start import Starts
from .tools import PrinterTools

if TYPE_CHECKING:
    from ..plugins import Plugins
    from .plugs import Installed
    from .slicing import Slicing

ACTIONS = ("state", "send", "confirm", "start", "pause", "go-on", "stop", "light", "close")


class _Open:
    def __init__(self, name: str, plugin: Installed) -> None:
        self.id, self.name, self.plugin = secrets.token_urlsafe(18), name, plugin
        self.printer = PrinterTools(plugin)
        self.forget()

    def forget(self) -> None:
        """What was sent, and with it the yes of the person."""
        self.job = self.file = ""
        self.starts = Starts(self.printer)

    def about(self) -> dict[str, Any]:
        state, can, loaded = self.printer.state(), [], []
        if state["state"] != "unseen":
            try:
                can, loaded = sorted(self.printer.can()), self.printer.loaded()
            except Unseen:
                state = self.printer.state()
        return {"id": self.id, "state": state, "can": can, "loaded": loaded, "sent": self.job or None}


class Prints:
    def __init__(self, plugins: Plugins, slicing: Slicing) -> None:
        self._plugins, self._slicing = plugins, slicing
        self._one = threading.Lock()  # one thing after the other
        self._open: _Open | None = None
        self._closed = False

    @property
    def busy(self) -> bool:
        """Something is on its way to the printer. A print itself goes on without Open Maker."""
        return self._one.locked()

    def available(self) -> list[dict[str, Any]]:
        return [{"id": name, "allowed": one.allowed} for name, one in self._plugins.printing("printer").items()]

    def open(self, name: Any) -> dict[str, Any]:
        plugin = self._plugins.printing("printer").get(name) if isinstance(name, str) else None
        if plugin is None:
            raise MakerError(404, "unknown_printer", "Choose a printer that is switched on in Plugins.")
        with self._one:
            self._end()
            opened = _Open(name, plugin)
            self._open = opened
            if self._closed or self._plugins.printing("printer").get(name) != plugin:  # meanwhile
                self._end()
                raise Unseen("printer")
            try:
                return opened.about()
            except BaseException:
                self._end()
                raise

    def ask(self, action: str, given: dict[str, Any]) -> dict[str, Any]:
        with self._one:
            opened = self._open
            if opened and self._plugins.printing("printer").get(opened.name) != opened.plugin:
                self._end()
                opened = None
            if opened is None or opened.id != given.get("printer"):
                raise MakerError(404, "no_printer_open", "Open the printer again before you go on.")
            if action == "close":
                self._end()
                return {}
            if action in ("send", "confirm", "start"):
                return self._print(opened, action, given)
            if action == "pause":
                opened.printer.pause()
            elif action == "go-on":
                opened.printer.go_on()
            elif action == "stop":
                opened.printer.stop()
            elif action == "light":
                if type(on := given.get("on")) is not bool:
                    raise MakerError(422, "light_value", "Choose whether to turn the light on or off.")
                opened.printer.light(on)
            return opened.about()

    def _print(self, opened: _Open, action: str, given: dict[str, Any]) -> dict[str, Any]:
        job = given.get("job")
        try:
            # Looked at again each time: the design or the printer may have changed since the review.
            with self._slicing.download(job) as (name, stream, _length):  # type: ignore[arg-type]
                reviewed = stream.read()
        except MakerError:
            opened.forget()
            raise
        if action == "send":
            if opened.job != job:
                opened.forget()
                with tempfile.TemporaryDirectory(prefix="maker-print-", ignore_cleanup_errors=True) as folder:
                    put(Path(folder) / name, reviewed)
                    opened.file = opened.printer.send(Path(folder) / name)
                opened.job = job  # type: ignore[assignment]
            return {"sent": job}
        if opened.job != job:
            raise MakerError(409, "not_sent", "Send this file to the printer before you start it.")
        if action == "confirm":
            if given.get("plate_empty") is not True:
                raise MakerError(422, "confirm_plate", "Confirm that the plate is empty before you start.")
            return {"word": opened.starts.confirm(opened.file)}
        opened.starts.start(opened.file, given.get("word"))
        return {}

    def changed(self, name: str) -> None:
        """The plugin was switched off, or is another one now. This ends its program even in the middle of a call."""
        opened = self._open
        if opened and opened.name == name:
            opened.printer.close()

    def _end(self) -> None:
        opened, self._open = self._open, None
        if opened:
            opened.printer.close()

    def close(self) -> None:
        self._closed = True
        if opened := self._open:
            opened.printer.close()
