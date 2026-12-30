"""There is one open Print panel, and one prepared file it may send."""

from __future__ import annotations

import contextlib
import hashlib
import secrets
import tempfile
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast, get_args

from ..designs import write
from ..engine.errors import MakerError, error_payload
from ..printers import printer as machines
from . import elegoo
from .sockets import Use
from .start import Starts
from .stdio import Unseen
from .tools import PrinterTools, SlicerTools

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..designs import Design, Version
    from ..server import Maker
    from .plugs import Installed
    from .sockets import Slice


class Source:
    """The saved shape, how its parts lie and the printer for which it was sliced."""

    def __init__(self, maker: Maker, design: Design, version: Version, chosen: machines.Printer) -> None:
        self.maker, self.design, self.number = maker, design.id, version.number
        self.chosen = chosen
        self._key = self._identity(version)

    @staticmethod
    def _identity(version: Version) -> bytes:
        digest = hashlib.sha256(version.stl)
        digest.update(repr((version.folder, version.posed)).encode())
        return digest.digest()

    def check(self) -> None:
        designs = self.maker.designs
        design = designs.open(self.design)
        if machines.chosen(self.maker.settings, design) != self.chosen or self._identity(designs.version(design, self.number)) != self._key:
            raise MakerError(409, "slice_changed", "The printer or design changed. Slice again.")


def _digest(file: Path) -> bytes:
    try:
        with file.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest()
    except OSError:
        raise MakerError(409, "old_print", "The print file is no longer available. Slice again.") from None


@dataclass
class Prepared:
    id: str
    slice: Slice | dict[str, Any]
    digest: bytes | None = None
    sent: str | None = None
    plate: Callable[[], bytes] | None = None
    sending: threading.Event | None = None
    started: bool = False

    def about(self) -> dict[str, Any]:
        return {"id": self.id, "sent": self.sent is not None, **{key: value for key, value in self.slice.items() if key != "file"}}


class Panel:
    def __init__(self, printer: Installed | elegoo.Saturn | None, slicer: Installed | None) -> None:
        self.id = secrets.token_urlsafe(18)
        self._cleanup = contextlib.ExitStack()
        try:
            self.printer = printer if isinstance(printer, elegoo.Saturn) else None
            if printer is not None and not isinstance(printer, elegoo.Saturn):
                self.printer = PrinterTools(printer)
            if self.printer:
                self._cleanup.callback(self.printer.close)
            self.slicer = SlicerTools(slicer) if slicer else None
            if self.slicer:
                self._cleanup.callback(self.slicer.close)
        except BaseException:
            self._cleanup.close()
            raise
        self.starts = Starts(self.printer) if self.printer else None
        self.watching = False
        self.source: Source | None = None
        self.prepared: Prepared | None = None
        self._files: tempfile.TemporaryDirectory[str] | None = None
        self.pending: str | None = None

    def close(self) -> None:
        self._cleanup.close()
        self._forget_slice()

    def _forget_slice(self) -> None:
        self.pending = None
        if self.prepared and self.prepared.sending:
            self.prepared.sending.set()
        self.source = None
        self.prepared = None
        self.starts = Starts(self.printer) if self.printer else None
        if self._files is not None:
            self._files.cleanup()
            self._files = None

    def slice(self, made: bytes, source: Source, material: str, use: Use, supports: bool, brim: bool) -> dict[str, Any]:
        if self.slicer is None:
            raise MakerError(409, "no_slicer", "Choose a slicer before slicing.")
        self._forget_slice()
        self._files = tempfile.TemporaryDirectory(prefix="maker-slice-")
        model = Path(self._files.name) / "design.3mf"
        try:
            write(model, made)
            settings = self.slicer.settings(source.chosen, material, use)
            result = self.slicer.slice([model], settings, supports, brim)
            digest = _digest(result["file"])
            source.check()
        except BaseException:
            self._forget_slice()
            raise
        self.source = source
        self.prepared = Prepared(secrets.token_urlsafe(18), result, digest)
        return self.prepared.about()

    def _job(self, id_: Any) -> Prepared:
        if self.prepared is None or self.prepared.id != id_:
            raise MakerError(409, "old_print", "Slice the design and use the current print job.")
        job = self.prepared
        try:
            if self.source:
                self.source.check()
            if job.digest is not None and _digest(job.slice["file"]) != job.digest:
                raise MakerError(409, "old_print", "The print file changed. Slice again.")
        except MakerError:
            self._forget_slice()
            raise
        return job

    def act(self, action: str, given: dict[str, Any]) -> dict[str, Any]:
        if self.printer is None or self.starts is None:
            raise MakerError(409, "no_printer", "Choose a printer before printing.")
        if action in ("send", "confirm", "start"):
            job = self._job(given.get("job"))
            if action == "send":
                if job.sent is None:
                    job.sent = self.printer.send(job.slice["file"])
                return {"job": job.about()}
            if job.plate:
                job.plate()  # Recheck the saved design and selected machine before confirming or starting.
            if job.sent is None:
                raise MakerError(409, "not_sent", "Send this job before starting the print.")
            if action == "confirm":
                if given.get("plate_empty") is not True:
                    raise MakerError(422, "confirm_plate", "Confirm the plate is empty before starting.")
                if isinstance(self.printer, elegoo.Saturn):
                    if job.started:
                        raise MakerError(409, "already_started", "Clear the plate and slice again before the next print.")
                    if any(given.get(key) is not True for key in elegoo.CHECKS):
                        raise MakerError(422, "confirm_resin", "Confirm the plate is empty, there is enough resin and the lid is on.")
                    self.printer.confirm(job.sent)
                return {"word": self.starts.confirm(job.sent)}
            word = given.get("word")
            try:
                self.starts.start(job.sent, word if isinstance(word, str) else None)
            except MakerError as exc:
                if isinstance(self.printer, elegoo.Saturn):
                    if exc.code == "saturn_refused":
                        job.sent = None  # A definite refusal permits a new upload and a fresh confirmation.
                    elif exc.code == "printer_unseen":
                        self.watching = True
                        job.started = True  # The command may have reached the machine.
                raise
            job.started = True
            self.watching = True
        elif action == "pause":
            self.printer.pause()
        elif action == "go-on":
            self.printer.go_on()
        elif action == "stop":
            if isinstance(self.printer, elegoo.Saturn) and given.get("confirmed") is not True:
                raise MakerError(422, "confirm_stop", "Confirm that you want to stop this print.")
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
        if state and state["state"] != "unseen":
            self.watching = state["state"] in ("heating", "printing", "paused")
        capabilities, loaded = [], []
        if self.printer and state and state["state"] != "unseen":
            try:
                capabilities = sorted(self.printer.can())
                loaded = self.printer.loaded()
            except Unseen:
                state = self.printer.state()
                capabilities = []
        result: dict[str, Any] = {"id": self.id, "state": state, "job": self.prepared.about() if self.prepared else None,
                                  "can": capabilities, "loaded": loaded}
        if isinstance(self.printer, elegoo.Saturn):
            result.update(printer=self.printer.model, confirmations=list(elegoo.CHECKS),
                          after=list(elegoo.AFTER) if self.printer.finished else [])
        return result


class Printing:
    def __init__(self, plugins: Callable[[], dict[str, Installed]]) -> None:
        self._plugins = plugins
        self._discovery = elegoo.Discovery()
        self._active = 0
        self._lock = threading.Lock()
        self._panel: Panel | None = None
        self._chosen: dict[str, Installed] = {}

    @property
    def busy(self) -> bool:
        """An update must wait for transfers, commands and any print still being watched."""
        if not self._lock.acquire(blocking=False):
            return True
        try:
            if self._active:
                return True
            panel = self._panel
            if panel and panel.watching and panel.printer:
                try:
                    panel.watching = panel.printer.state()["state"] not in ("done", "ready", "failed")
                except MakerError:
                    return True
                return panel.watching
            return False
        finally:
            self._lock.release()

    def _close(self) -> None:
        if self._panel is not None:
            panel, self._panel = self._panel, None
            self._chosen = {}
            panel.close()

    def close(self) -> None:
        with self._lock:
            self._close()

    def printer_changed(self, design: Design | None) -> None:
        with self._lock:
            panel = self._panel
            if panel and panel.source and (design is None or design.id == panel.source.design):
                try:
                    panel.source.check()
                except MakerError:
                    panel._forget_slice()

    def changed(self, name: str) -> None:
        with self._lock:
            if name in self._chosen:
                self._close()

    def begin_native(self, panel: Any, source: Source, *, saturn: str | None = None) -> str:
        with self._lock:
            self._known()
            if not self._panel or self._panel.id != panel or not self._panel.printer:
                raise MakerError(409, "old_print_panel", "Open Print and choose a printer first.")
            printer = self._panel.printer
            if (isinstance(printer, elegoo.Saturn) and printer.model != saturn) or (saturn and not isinstance(printer, elegoo.Saturn)):
                raise MakerError(422, "slicing_wrong_printer", "Choose the same printer for the design and the print.")
            self._panel._forget_slice()
            self._panel.source = source
            self._panel.pending = secrets.token_urlsafe(18)
            return self._panel.pending

    def _pending(self, token: str) -> Panel:
        self._known()
        if not self._panel or self._panel.pending != token or not self._panel.source:
            raise MakerError(409, "old_print_panel", "This print changed during slicing. Open Print again.")
        # Check before publishing the job, while it is still private to the worker.
        self._panel.source.check()
        return self._panel

    def check_native(self, token: str) -> None:
        with self._lock:
            self._pending(token)

    def prepared(self, token: str, files: tempfile.TemporaryDirectory[str], file: Path, result: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            panel = self._pending(token)
            panel.pending = None
            panel._files = files
            panel.prepared = Prepared(token, {**result, "file": file}, _digest(file))
            return panel.prepared.about()

    def resin_job(self, token: str, result: dict[str, Any], plate: Callable[[], bytes]) -> dict[str, Any]:
        with self._lock:
            panel = self._pending(token)
            panel.pending = None
            panel.prepared = Prepared(token, result, plate=plate)
            return panel.prepared.about()

    def _known(self) -> dict[str, Installed]:
        found = self._plugins()
        if any(found.get(name) != plug for name, plug in self._chosen.items()):
            self._close()
        return found

    def about(self) -> dict[str, Any]:
        with self._lock:
            found = self._known()
            return {
                "plugins": [{"name": name, "fills": one.plug.fills, "allowed": one.allowed} for name, one in found.items()],
                "panel": self._panel.about() if self._panel else None,
            }

    def post(self, action: str, given: dict[str, Any], model: Callable[[], tuple[bytes, Source]]) -> dict[str, Any]:
        with self._lock:
            self._active += 1
        try:
            return self._post(action, given, model)
        finally:
            with self._lock:
                self._active -= 1

    def _post(self, action: str, given: dict[str, Any], model: Callable[[], tuple[bytes, Source]]) -> dict[str, Any]:
        with self._lock:
            found = self._known()
            if action == "discover":
                return {"printers": self._discovery.search()}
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
                made, source = model()
                return {"job": self._panel.slice(made, source, material, cast(Use, use), given.get("supports") is True, given.get("brim") is True)}
            panel, printer = self._panel, self._panel.printer
            if not isinstance(printer, elegoo.Saturn) or action not in ("send", "start"):
                return panel.act(action, given)
            job = panel._job(given.get("job"))
            if action == "start":
                panel.act(action, given)
                transfer = None
            else:
                if job.sent:
                    return {"job": job.about()}
                if job.sending is not None or job.plate is None:
                    raise MakerError(409, "plate_unavailable", "Wait for the current plate to finish sending.")
                content = job.plate()
                job.sending = threading.Event()
                transfer = (content, job.sending)

        # A resin file can take minutes. Keep status, close and stop available throughout.
        if transfer is None:
            return {"state": printer.verify(job.sent)}
        content, cancel = transfer
        try:
            uploaded = printer.upload(content, cancel)
        except BaseException:
            with self._lock:
                job.sending = None
            raise
        with self._lock:
            job.sending = None
            if self._panel is not panel or panel.prepared is not job or cancel.is_set():
                raise MakerError(409, "old_print", "This plate changed during the upload.")
            job.sent = uploaded
            return {"job": job.about()}

    def _open(self, found: dict[str, Installed], given: dict[str, Any]) -> dict[str, Any]:
        chosen: dict[str, Installed] = {}
        if "saturn" in given:
            if "printer" in given or "slicer" in given:
                raise MakerError(422, "saturn_only", "Choose a single printer.")
            printer = self._discovery.select(given["saturn"])
        else:
            printer = self._choice(found, given, "printer", chosen)
        slicer = self._choice(found, given, "slicer", chosen)
        if printer is None and slicer is None:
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


class SliceJobs:
    """One local slicer at a time. Keep a bounded history for callers that poll."""

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="maker-slice")
        self._lock = threading.Lock()
        self._jobs: dict[str, Future[dict[str, Any]]] = {}
        self._closed = False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._worker.shutdown(wait=False, cancel_futures=True)

    @property
    def busy(self) -> bool:
        with self._lock:
            return any(not future.done() for future in self._jobs.values())

    def submit(self, work: Callable[[], dict[str, Any]], background: bool) -> dict[str, Any]:
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing.")
            if sum(not future.done() for future in self._jobs.values()) >= 8:
                raise MakerError(409, "slicer_busy", "The slicing queue is full. Try again when a job finishes.")
            if len(self._jobs) >= 32:
                del self._jobs[next(key for key, future in self._jobs.items() if future.done())]
            ticket = secrets.token_urlsafe(18)
            task = self._worker.submit(work)
            self._jobs[ticket] = task
        if background:
            return {"ticket": ticket}
        try:
            return task.result()
        finally:
            with self._lock:
                self._jobs.pop(ticket, None)

    def status(self, ticket: Any) -> dict[str, Any]:
        with self._lock:
            future = self._jobs.get(ticket) if isinstance(ticket, str) else None
        if future is None or future.cancelled():
            raise MakerError(404, "unknown_slice", "This slicing job is no longer available.")
        if not future.done():
            return {"state": "running" if future.running() else "waiting"}
        try:
            return {"state": "done", "result": future.result()}
        except MakerError as exc:
            return {"state": "failed", "error": error_payload(exc)["error"]}
        except Exception:  # noqa: BLE001 - keep the worker's exception and local paths off the page
            return {"state": "failed", "error": {"code": "slice_failed", "message": "Slicing failed. Try again."}}
