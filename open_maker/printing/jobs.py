"""There is one open Print panel, and one prepared file it may send."""

from __future__ import annotations

import contextlib
import secrets
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast, get_args

from ..designs import write
from ..engine.errors import MakerError
from .sockets import Use
from .start import Starts
from .stdio import Unseen
from .tools import PrinterTools, SlicerTools

if TYPE_CHECKING:
    from collections.abc import Callable

    from .plugs import Installed
    from .sockets import Slice


@dataclass
class Prepared:
    id: str
    slice: Slice
    sent: str | None = None

    def about(self) -> dict[str, Any]:
        return {"id": self.id, "sent": self.sent is not None, **{key: value for key, value in self.slice.items() if key != "file"}}


class Panel:
    def __init__(self, printer: Installed | None, slicer: Installed | None) -> None:
        self.id = secrets.token_urlsafe(18)
        self._cleanup = contextlib.ExitStack()
        try:
            self.printer = PrinterTools(printer) if printer else None
            if self.printer:
                self._cleanup.callback(self.printer.close)
            self.slicer = SlicerTools(slicer) if slicer else None
            if self.slicer:
                self._cleanup.callback(self.slicer.close)
        except BaseException:
            self._cleanup.close()
            raise
        self.starts = Starts(self.printer) if self.printer else None
        self.prepared: Prepared | None = None
        self._files: tempfile.TemporaryDirectory[str] | None = None

    def close(self) -> None:
        self._cleanup.close()
        self._forget_slice()

    def _forget_slice(self) -> None:
        self.prepared = None
        self.starts = Starts(self.printer) if self.printer else None
        if self._files is not None:
            self._files.cleanup()
            self._files = None

    def slice(self, made: bytes, chosen: dict[str, Any], material: str, use: Use, supports: bool, brim: bool) -> dict[str, Any]:
        if self.slicer is None:
            raise MakerError(409, "no_slicer", "Choose a slicer before slicing.")
        self._forget_slice()
        self._files = tempfile.TemporaryDirectory(prefix="maker-slice-")
        model = Path(self._files.name) / "design.3mf"
        try:
            write(model, made)
            settings = self.slicer.settings(chosen, material, use)
            result = self.slicer.slice([model], settings, supports, brim)
        except BaseException:
            self._forget_slice()
            raise
        self.prepared = Prepared(secrets.token_urlsafe(18), result)
        return self.prepared.about()

    def _job(self, id_: Any) -> Prepared:
        if self.prepared is None or self.prepared.id != id_:
            raise MakerError(409, "old_print", "Slice the design and use the current print job.")
        return self.prepared

    def act(self, action: str, given: dict[str, Any]) -> dict[str, Any]:
        if self.printer is None or self.starts is None:
            raise MakerError(409, "no_printer", "Choose a printer before printing.")
        if action in ("send", "confirm", "start"):
            job = self._job(given.get("job"))
            if action == "send":
                if job.sent is None:
                    job.sent = self.printer.send(job.slice["file"])
                return {"job": job.about()}
            if job.sent is None:
                raise MakerError(409, "not_sent", "Send this job before starting the print.")
            if action == "confirm":
                if given.get("plate_empty") is not True:
                    raise MakerError(422, "confirm_plate", "Confirm the plate is empty before starting.")
                return {"word": self.starts.confirm(job.sent)}
            word = given.get("word")
            self.starts.start(job.sent, word if isinstance(word, str) else None)
        elif action == "pause":
            self.printer.pause()
        elif action == "go-on":
            self.printer.go_on()
        elif action == "stop":
            self.printer.stop()
        elif action == "light":
            if type(on := given.get("on")) is not bool:
                raise MakerError(422, "light_value", "Choose whether to turn the light on or off.")
            self.printer.light(on)
        else:
            raise MakerError(404, "not_found", "Open Maker has no such address.")
        return {}

    def about(self) -> dict[str, Any]:
        state = self.printer.state() if self.printer else None
        capabilities, loaded = [], []
        if self.printer and state and state["state"] != "unseen":
            try:
                capabilities = sorted(self.printer.can())
                loaded = self.printer.loaded()
            except Unseen:
                state = self.printer.state()
                capabilities = []
        return {"id": self.id, "state": state, "job": self.prepared.about() if self.prepared else None,
                "can": capabilities, "loaded": loaded}


class Printing:
    def __init__(self, plugins: Callable[[], dict[str, Installed]]) -> None:
        self._plugins = plugins
        self._lock = threading.Lock()
        self._panel: Panel | None = None
        self._chosen: dict[str, Installed] = {}

    def _close(self) -> None:
        if self._panel is not None:
            panel, self._panel = self._panel, None
            self._chosen = {}
            panel.close()

    def close(self) -> None:
        with self._lock:
            self._close()

    def _known(self) -> dict[str, Installed]:
        found = self._plugins()
        if any(found.get(name) != plug for name, plug in self._chosen.items()):
            self._close()
        return found

    def changed(self, name: str) -> None:
        with self._lock:
            if name in self._chosen:
                self._close()

    def about(self) -> dict[str, Any]:
        with self._lock:
            found = self._known()
            return {
                "plugins": [{"name": name, "fills": one.plug.fills, "allowed": one.allowed} for name, one in found.items()],
                "panel": self._panel.about() if self._panel else None,
            }

    def post(self, action: str, given: dict[str, Any], model: Callable[[], tuple[bytes, dict[str, Any]]]) -> dict[str, Any]:
        with self._lock:
            found = self._known()
            if action == "open":
                return self._open(found, given)
            if self._panel is None or self._panel.id != given.get("panel"):
                raise MakerError(409, "old_print_panel", "Open Print again before continuing.")
            if action == "close":
                self._close()
                return {}
            if action == "slice":
                material, use = given.get("material"), given.get("use")
                if not isinstance(material, str) or not material.strip() or len(material) > 100 or use not in get_args(Use):
                    raise MakerError(422, "print_settings", "Choose a material and how you want it to print.")
                made, chosen = model()
                return {"job": self._panel.slice(made, chosen, material, cast(Use, use), given.get("supports") is True, given.get("brim") is True)}
            return self._panel.act(action, given)

    def _open(self, found: dict[str, Installed], given: dict[str, Any]) -> dict[str, Any]:
        chosen: dict[str, Installed] = {}
        printer = self._choice(found, given, "printer", chosen)
        slicer = self._choice(found, given, "slicer", chosen)
        if not chosen:
            raise MakerError(422, "no_print_plugin", "Choose a printer or slicer plugin.")
        self._close()
        panel = Panel(printer, slicer)
        try:
            about = panel.about()
        except BaseException:
            panel.close()
            raise
        self._panel, self._chosen = panel, chosen
        return {"panel": about}

    @staticmethod
    def _choice(found: dict[str, Installed], given: dict[str, Any], fills: str, chosen: dict[str, Installed]) -> Installed | None:
        name = given.get(fills)
        if name is None:
            return None
        plugin = found.get(name) if isinstance(name, str) else None
        if plugin is None or plugin.plug.fills != fills:
            raise MakerError(404, "no_print_plugin", "That printer or slicer plugin isn't available.")
        if not plugin.allowed:
            raise MakerError(403, "printing_plugin_not_allowed", "Allow this plugin's program before using it to print.")
        chosen[name] = plugin
        return plugin
