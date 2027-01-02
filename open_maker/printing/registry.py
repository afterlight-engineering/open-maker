"""One short-lived session per probe or slice. Listing never starts a program."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, get_args

from ..engine.errors import MakerError
from ..printers import printer
from . import process as controls
from .result import checked, existing, text
from .sockets import Unseen, Use
from .tools import SlicerTools

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from ..designs import Design
    from ..plugins import Plugins
    from .sockets import Slice, Slicer

    Factories = dict[str, Callable[[], Slicer]]


class Session:
    def __init__(self, adapter: Slicer, choice: Callable[[], printer.Printer | None], current: Callable[[], bool]) -> None:
        self.adapter, self._choice, self._current = adapter, choice, current
        self._closing = threading.Lock()
        self._printer = choice()
        self.closed = False
        self.info: dict[str, Any] = {}

    def check(self) -> None:
        if self.closed:
            raise Unseen()
        self.check_current()

    def check_current(self) -> None:
        """Recheck the selection even after the adapter has finished closing."""
        if not self._current():
            raise Unseen()
        if self._printer != self._choice():
            raise MakerError(409, "printer_changed", "The printer changed. Check the settings again.")

    def slice(self, model: Path, material: str, use: Use, *, supports: bool, brim: bool, process: dict[str, Any] | None = None) -> Slice:
        """Only a backend job supplies a model path. The printer always comes from this design."""
        self.check()
        if not self._printer or self._printer["kind"] != "filament":
            raise MakerError(422, "slicer_printer", "Choose a filament printer before slicing.")
        if model.suffix.lower() != "." + self.info["input"] or not model.is_file():
            raise MakerError(422, "slice_model", "This slicer needs a different model file.")
        if use not in get_args(Use) or type(supports) is not bool or type(brim) is not bool or not isinstance(material, str) or not material.strip() or len(material) > 256 or not material.isprintable():
            raise MakerError(422, "slice_settings", "Check the material and slice settings.")
        edits = controls.validate({} if process is None else process, self.info["options"])
        profile = text(self.adapter.settings(self._printer, material, use, process=edits))
        before = existing(model.parent)
        self.check()
        result = self.adapter.slice([model], profile, supports, brim)
        self.check()
        return checked(result, model, before)

    def close(self) -> None:
        with self._closing:
            if not self.closed:
                self.closed = True
                self.adapter.close()


class Registry:
    def __init__(self, plugins: Plugins, builtins: Factories | None = None, *, discover: Callable[[], Factories] | None = None) -> None:
        self._plugins, self._discover = plugins, discover
        self._builtins = discover() if discover else builtins or {}
        self._active: dict[str, Session | None] = {}
        self._lock = threading.Lock()
        self._free = threading.Condition(self._lock)
        self._closed = False
        plugins.printing_changed = self.changed

    @property
    def default(self) -> str:
        # Only an explicit selection may start a community slicer.
        first = next(iter(self._builtins), None)
        if not first:
            raise MakerError(422, "choose_slicer", "Choose a slicer.")
        return first

    def native(self, name: str) -> bool:
        return name in self._builtins

    def installed(self) -> list[str]:
        # Replace only the factory snapshot. Active jobs keep their adapter and reservation.
        with self._lock:
            if self._discover:
                self._builtins = self._discover()
            return list(self._builtins)

    def available(self) -> list[dict[str, Any]]:
        builtins = self.installed()
        listed = [{"id": name, "allowed": True, "native": True} for name in builtins]
        return listed + [{"id": name, "allowed": item.allowed} for name, item in self._plugins.printing().items() if name not in builtins]

    @contextmanager
    def open(self, name: str, design: Design | None = None, *, native_only: bool = False, waits: float = 0) -> Iterator[Session]:
        """``waits``: so many seconds for somebody who only looks at this slicer at the moment, such as another window that asks its version."""

        if not isinstance(name, str):
            raise MakerError(422, "choose_slicer", "Choose a slicer.")
        with self._lock:
            self._free.wait_for(lambda: self._closed or name not in self._active, waits)
            if self._closed:
                raise Unseen()
            if name in self._active:
                raise MakerError(409, "slicer_busy", "This slicer is busy. Try again when it finishes.")
            if native_only and self._discover:
                self._builtins = self._discover()
            factory = self._builtins.get(name)
            if native_only and not factory:
                raise MakerError(404, "unknown_slicer", "Choose an installed slicer.")
            self._active[name] = None  # reserve through startup and shutdown, without blocking other slicers
        session = None
        try:
            plugin = None if factory else self._plugins.printing().get(name)

            def current() -> bool:
                return not self._closed and (plugin is None or self._plugins.printing().get(name) == plugin)

            if factory:
                adapter = factory()
            elif plugin:
                adapter = SlicerTools(plugin)
            else:
                raise MakerError(404, "unknown_slicer", "Choose an installed slicer.")
            session = Session(adapter, lambda: printer.chosen(self._plugins.settings, design), current)
            with self._lock:
                self._active[name] = session
            session.check()
            here = adapter.here()
            if here is None:
                raise Unseen()
            session.info = {"name": text(here.get("name")), "version": text(here.get("version")), **controls.capabilities(here)}
            if factory and name == "Bambu Studio":
                # Every pattern on the Print panel needs less than 100% in Bambu Studio.
                for option in session.info["options"]:
                    if option["key"] == "sparse_infill_density":
                        option["max"] = 99
            session.check()
            yield session
        finally:
            try:
                if session:
                    session.close()
            finally:
                with self._lock:
                    del self._active[name]
                    self._free.notify_all()

    def changed(self, name: str) -> None:
        with self._lock:
            session = self._active.get(name)
        if session and name not in self._builtins:
            session.close()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._free.notify_all()
            sessions = [active for active in self._active.values() if active]
        for session in sessions:
            session.close()
