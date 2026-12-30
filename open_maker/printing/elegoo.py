"""The Saturn 4 Ultra as a local printer in the Print panel."""

from __future__ import annotations

import re
import secrets
import threading
import time
from typing import TYPE_CHECKING, Any

from ..engine.errors import MakerError
from . import sdcp
from .slicers.resin import MAX_FILE, PIXELS
from .sockets import Fault, Feature, Loaded, PrintState, State

if TYPE_CHECKING:
    from pathlib import Path

CHECKS = ("plate_empty", "enough_resin", "lid_on")
AFTER = ("gloves", "drip", "wash", "dry", "cure", "remove_supports")


class Discovery:
    def __init__(self) -> None:
        self._found: dict[str, sdcp.Device] = {}
        self._until = 0.0

    def search(self) -> list[dict[str, str]]:
        self._found = {secrets.token_urlsafe(18): device for device in sdcp.discover()}
        self._until = time.monotonic() + 120
        return [{"id": key, "name": item.name, "model": item.model, "address": item.address} for key, item in self._found.items()]

    def select(self, key: Any) -> Saturn:
        if not isinstance(key, str) or key not in self._found or time.monotonic() >= self._until:
            raise MakerError(404, "unknown_saturn", "Find the Saturn again and select it from the list.")
        return Saturn(self._found[key])


def _number(value: Any) -> int | None:
    return value if type(value) is int and 0 <= value <= 2**53 else None


def _report(raw: dict[str, Any]) -> PrintState:
    info = raw.get("PrintInfo")
    current = raw.get("CurrentStatus")
    modes = current if isinstance(current, list) else [current]
    if not isinstance(info, dict) or not modes or any(_number(mode) is None for mode in modes):
        raise ValueError
    step = _number(info.get("Status"))
    error = _number(info.get("ErrorNumber", 0))
    layer, layers = _number(info.get("CurrentLayer")), _number(info.get("TotalLayer"))
    elapsed, total = _number(info.get("CurrentTicks")), _number(info.get("TotalTicks"))
    state: State
    fault: Fault | None = None
    if step is None or error is None or (layer is not None and layers is not None and layer > layers):
        raise ValueError
    if error or step == 8:
        state = "failed"
        fault = {"kind": "other", "code": str(error) if error else "stopped",
                 "says": "Check the error on the Saturn." if error else "The print stopped."}
    elif 1 in modes and step in (0, 1, 2, 3, 4, 5, 6, 7, 10):
        state = "paused" if step == 6 else "heating" if step in (0, 1, 10) and not layer else "printing"
    elif modes == [0] and step in (0, 9):
        state = "done" if step == 9 else "ready"
    else:
        raise ValueError  # Transferring, testing or unknown. Never infer an idle machine.
    return {"state": state, "done": layer / layers if layers and layer is not None else None,
            "layer": layer, "layers": layers, "seconds_left": max(0, total - elapsed) // 1000 if total and elapsed is not None else None,
            "nozzle_c": None, "bed_c": None, "error": fault}


class Saturn:
    def __init__(self, device: sdcp.Device) -> None:
        self.device = device
        self.model = self._model()
        self.cancelled = threading.Event()
        self._uploaded: str | None = None
        self._clear: tuple[str, str, str] | None = None
        self._task: tuple[str, str] | None = None
        self.finished = False

    def _model(self) -> str:
        attr = sdcp.command(self.device, 1)
        # Firmware reports either separate axes or the resolution string in the v3 specification.
        axes = (_number(attr.get("ResolutionX")), _number(attr.get("ResolutionY")))
        resolution = attr.get("Resolution")
        if resolution is not None:
            match = re.fullmatch(r"([0-9]{4,5})[xX]([0-9]{4,5})", resolution) if isinstance(resolution, str) else None
            if not match or axes not in ((None, None), (int(match[1]), int(match[2]))):
                raise MakerError(409, "saturn_model", "Check the screen resolution on the Saturn.")
            axes = (int(match[1]), int(match[2]))
        for model, dimensions in PIXELS.items():
            variant = self.device.model.upper().split()[-1]
            if axes == dimensions and variant in ("ULTRA", model.split()[-1]):
                return model
        raise MakerError(409, "saturn_model", "Check the Saturn model and screen resolution before printing.")

    def close(self) -> None:
        self.cancelled.set()

    def _read(self, until: float | None = None) -> tuple[PrintState, tuple[str, str]]:
        try:
            raw = sdcp.command(self.device, 0, until=until) if until is not None else sdcp.command(self.device, 0)
            state = _report(raw)
            info = raw["PrintInfo"]
            file = info.get("Filename") or ""
            task = info.get("TaskId", info.get("TaskID", ""))
            if not isinstance(file, str) or not isinstance(task, (str, int)):
                raise ValueError
        except (MakerError, ValueError):
            self._clear = None
            self.finished = False
            raise
        identity = file.removeprefix("/local/"), str(task)
        if self._clear != (state["state"], *identity):
            self._clear = None
        self.finished = state["state"] == "done" and self._task == identity
        return state, identity

    def state(self) -> PrintState:
        try:
            return self._read()[0]
        except ValueError:
            return {"state": "unseen", "done": None, "layer": None, "layers": None, "seconds_left": None,
                    "nozzle_c": None, "bed_c": None,
                    "error": {"kind": "no_answer", "code": "printer_unseen", "says": "Check the Saturn and its connection."}}

    def loaded(self) -> list[Loaded]:
        return []

    def picture(self) -> bytes | None:
        return None

    def can(self) -> set[Feature]:
        return {"pause", "stop"}

    def light(self, on: bool) -> None:
        raise MakerError(409, "no_light", "The Saturn has no light control here.")

    def _require(self, *states: State) -> tuple[str, str, str]:
        try:
            state, identity = self._read()
        except ValueError:
            raise MakerError(409, "saturn_busy", "Check the current state on the Saturn before continuing.") from None
        if self.cancelled.is_set() or state["state"] not in states:
            raise MakerError(409, "saturn_busy", "Check the current state on the Saturn before continuing.")
        return state["state"], *identity

    def confirm(self, name: str) -> None:
        self._clear = None
        if name != self._uploaded:
            raise MakerError(409, "not_sent", "Send this plate again before printing.")
        self._clear = self._require("ready", "done")

    def _control(self, *states: State) -> None:
        _, file, task = self._require(*states)
        if self._task != (file, task):
            raise MakerError(409, "other_print", "This print wasn't verified here. Use the controls on the Saturn.")

    def send(self, file: Path) -> str:
        if file.suffix != ".goo" or not 0 < file.stat().st_size <= MAX_FILE:
            raise MakerError(422, "saturn_file", "Slice one plate for this Saturn first.")
        return self.upload(file.read_bytes(), self.cancelled)

    def upload(self, content: bytes, cancelled: threading.Event) -> str:
        if not 0 < len(content) <= MAX_FILE:
            raise MakerError(422, "saturn_file", "Slice one plate for this Saturn first.")
        self._require("ready", "done")
        if self._model() != self.model:
            raise MakerError(409, "saturn_model", "The printer changed. Open Print again.")
        name = sdcp.upload(self.device, content, cancelled)
        if cancelled.is_set():
            raise MakerError(409, "old_print", "This plate changed during the upload.")
        self._clear = None
        self._uploaded = name
        return name

    def start(self, name: str, word: str) -> None:
        # Starts has already checked and consumed the person's word. It stays on this computer.
        if not word or name != self._uploaded:
            raise MakerError(403, "confirm_print", "Send the plate and confirm this print.")
        self._require("ready", "done")
        if self._clear is None:
            raise MakerError(409, "plate_changed", "Check the plate, resin and lid again before starting.")
        self._clear = None
        self._task = None
        self._uploaded = None
        sdcp.command(self.device, 128, {"Filename": f"/local/{name}", "StartLayer": 0})

    def verify(self, name: str | None) -> PrintState:
        if not name:
            raise MakerError(409, "not_sent", "Send the plate before printing.")
        until = time.monotonic() + 60
        while time.monotonic() < until and not self.cancelled.is_set():
            try:
                state, identity = self._read(until)
            except ValueError:
                break
            if state["state"] in ("heating", "printing", "paused", "done") and identity[0] == name:
                self._task = identity
                return state
            if state["state"] not in ("ready", "done") or self.cancelled.wait(1):
                break
        raise MakerError(409, "start_unverified", "Check the Saturn. It did not confirm this plate is printing.")

    def pause(self) -> None:
        self._control("printing", "heating")
        sdcp.command(self.device, 129)

    def go_on(self) -> None:
        self._control("paused")
        sdcp.command(self.device, 131)

    def stop(self) -> None:
        self._control("heating", "printing", "paused")
        sdcp.command(self.device, 130)
