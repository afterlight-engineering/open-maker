"""One local workflow for a saved design, a selected filament printer and a physical plate."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import tempfile
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_args

from ..ai import advice_changed
from ..engine.errors import MakerError
from ..printers import printer
from ..system import put
from . import plates, process, slicers, supports
from .jobs import Artifact, Artifacts, SliceJobs, snapshot
from .sockets import Profiled, Use

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..ai import AdviceIdentity
    from ..designs import Design, Version
    from ..parts import bed
    from ..server import Maker
    from .registry import Session
    from .sockets import Slicer


def factories() -> dict[str, Callable[[], Slicer]]:
    return {name: partial(slicers.Native, engine) for name, engine in slicers.installed().items()}


@dataclass(frozen=True)
class _Request:
    operation: str
    given: dict[str, Any]
    chosen: printer.Printer
    design: Design
    version: Version
    identity: AdviceIdentity | None
    expected: str | None


class Slicing:
    def __init__(self, maker: Maker) -> None:
        self.maker = maker
        self.jobs = SliceJobs()
        self.outputs = Artifacts()
        self._confirmation: tuple[str, bytes, AdviceIdentity, float] | None = None

    def close(self) -> None:
        self.jobs.close()
        self.maker.slicers.close()
        self.outputs.close()

    def read(self, job: str) -> bytes:
        return self.outputs.reviewed(job).data

    def status(self, ticket: Any) -> dict[str, Any]:
        status = self.jobs.status(ticket)
        if job := status.get("result", {}).get("job"):
            self.outputs.reviewed(job)
        return status

    def request(self, operation: str, given: dict[str, Any]) -> dict[str, Any]:
        with self.maker._lock:
            self.maker.designs._stands_still()
            root = self.maker.designs.folder
        linked = None
        if operation == "supports" and "job" in given and given.keys() <= {"job", "background"}:
            linked = self.outputs.reviewed(given["job"])
            given = {**linked.setup, "background": given.get("background", False)}
        _validate(given)
        design = self.maker.designs.open(given.get("design"))
        version = self.maker.designs.version(design, given.get("number"))
        chosen = printer.chosen(self.maker.settings, design)
        if not chosen or chosen["kind"] != "filament":
            if operation == "supports":
                return {"supports": None}
            raise MakerError(422, "slicer_printer", "Choose a filament printer before slicing.")
        if given.get("printer", chosen["name"]) != chosen["name"]:
            raise MakerError(409, "printer_changed", "The chosen printer changed. Check the settings again.")
        identity = self.maker.ais.advice_identity() if operation == "advice" else None
        background = given.get("background", False)
        cli = identity[0] if identity is not None and identity[0] in ("codex", "claude-code") else None
        if "confirm_cli" in given and not cli:
            raise advice_changed()
        if cli and background:
            raise MakerError(409, "confirm_advice", "CLI advice needs your confirmation. Ask again without background mode.")
        geometry = operation != "filaments"
        initial = _state(design, version, geometry)

        def check() -> None:
            if identity is not None and self.maker.ais.advice_identity() != identity:
                raise advice_changed()
            current = self.maker.designs.open(design.id)
            if printer.chosen(self.maker.settings, current) != chosen:
                raise MakerError(409, "printer_changed", "The chosen printer changed. Slice again.")
            if current.shown != version.number or _state(current, self.maker.designs.version(current, version.number), geometry) != initial:
                raise MakerError(409, "design_changed", "The design changed. Save it and slice again.")

        def work() -> dict[str, Any]:
            try:
                check()
                previous = linked
                if operation == "supports" and given.keys() <= {"design", "number", "plate", "background"}:
                    previous = self.outputs.previous(given)
                if previous and not previous.fingerprint:
                    return {"supports": None}
                expected = previous.fingerprint if previous else None
                setup = previous.setup if previous else given
                if "slicer" not in setup:
                    setup = {**setup, "slicer": self.maker.slicers.default}
                if setup.get("printer", chosen["name"]) != chosen["name"]:
                    return {"supports": None}
                with self.maker.slicers.open(setup["slicer"], design) as session:
                    check()
                    request = _Request(operation, setup, chosen, design, version, identity, expected)
                    result = self._run(session, request, check)
                session.check_current()
                check()
                return self.outputs.publish(result) if isinstance(result, Artifact) else result
            except (MakerError, OSError) as exc:
                if operation == "supports":
                    return {"supports": None}
                if isinstance(exc, MakerError):
                    raise
                raise MakerError(422, "slice_failed", "The slicer could not read or save the plate. Try again.") from exc

        # A move and admission to the worker share the same lock. Never hold it during a slice.
        with self.maker._lock:
            self.maker.designs._stands_still()
            if root != self.maker.designs.folder:
                raise MakerError(409, "moving", "Your designs moved. Open the design and try again.")
            if cli and self.jobs.busy:
                raise MakerError(409, "slicer_busy", "Wait for slicing to finish, then confirm the CLI account again.")
            ticket, task = self.jobs.enqueue(work, background)
        return {"ticket": ticket} if background else self.jobs.wait(ticket, task)

    def _confirm_cli(self, request: _Request, revision: str, plate: bed.Laid) -> None:
        # A CLI can change signed-in accounts without changing its settings. Never queue a
        # send. Bind one fresh confirmation to the exact request and the facts being sent.
        identity = request.identity
        if not identity or identity[0] not in ("codex", "claude-code"):
            return
        given = {k: v for k, v in request.given.items() if k != "confirm_cli"}
        facts = json.dumps([given, request.chosen, revision, plates.dimensions(plate), len(plate.parts)], sort_keys=True)
        key = hashlib.sha256(facts.encode()).digest()
        previous, self._confirmation = self._confirmation, None
        if previous:
            token, expected, provider, expires = previous
            if time.monotonic() < expires and provider == identity and key == expected and request.given.get("confirm_cli") == token:
                return
        token = secrets.token_urlsafe(24)
        self._confirmation = token, key, identity, time.monotonic() + 60
        raise MakerError(409, "confirm_advice", f"Check the signed-in account in {identity[0]}. Confirm sending the goal and print facts to that account.",
                         fields={"confirm_cli": token, "provider": identity[0]})

    def _run(self, session: Session, request: _Request, check: Callable[[], None]) -> dict[str, Any] | Artifact:
        operation, given, chosen = request.operation, request.given, request.chosen
        design, version = request.design, request.version
        model, material = chosen["name"], given.get("material", "PLA")
        adapter = session.adapter
        library = adapter if isinstance(adapter, Profiled) else None
        if operation == "filaments":
            return {"filaments": library.filaments(model) if library else []}
        if not library and any(key in given for key in ("filament_profile", "plate_type", "colour")):
            raise MakerError(422, "slicing_profile", "This slicer manages its own filament and build plate.")
        edits = process.validate(given.get("process", {}), session.info["options"])
        room = printer.room(chosen)
        revision = ""
        exclusions = []
        if library:
            library.configure(filament_profile=given.get("filament_profile"), plate_type=given.get("plate_type"),
                              colour=given.get("colour"), arranged=plates.Layout.arranged)
            if isinstance(adapter, slicers.Native) and edits.get("sparse_infill_density") == 100:
                adapter.check_infill(model, material, edits)
            revision = library.revision(model, material)
            width, depth, height = library.volume(model)
            x, y, z = room.size
            room = room._replace(size=(min(width, x), min(depth, y), min(height, z)))
            exclusions = library.exclusions(model)

        def current() -> None:
            check()
            session.check()
            if library and library.revision(model, material) != revision:
                raise MakerError(409, "slicing_changed", "The slicer profile changed. Slice again.")

        plan = plates.plan(self.maker.designs, design, version, room, brim=given.get("brim"),
                           exclusions=exclusions, brim_width=edits.get("brim_width", 5.0))
        current()
        if operation == "plates":
            return {"plates": plan.listing(), "nozzle": library.nozzle(model) if library else None}
        plate = given.get("plate")
        if operation == "advice":
            from . import advice

            if not isinstance(adapter, slicers.Native):
                raise MakerError(422, "slicing_advice", "Choose a slicer with compatible process profiles.")
            selected = plan.beds[plan.index(plate)]
            presets = adapter.base(model, material)
            current()
            self._confirm_cli(request, revision, selected)
            result = advice.suggest(self.maker, plates.dimensions(selected), len(selected.parts), model,
                                    presets, given.get("intent", ""), identity=request.identity)
            current()
            return result
        body, total = plan.model(plate, stl=session.info["input"] == "stl")
        return self._measure(session, request, body, plan.listing()[(plate or 1) - 1], total, revision, edits, current)

    def _measure(self, session: Session, job: _Request, body: bytes, selected: dict[str, Any], total: int,
                 revision: str, edits: dict[str, Any], current: Callable[[], None]) -> dict[str, Any] | Artifact:
        operation, given, chosen = job.operation, job.given, job.chosen
        model, material = chosen["name"], given.get("material", "PLA")
        details = {"slicer": given["slicer"], "design": job.design.id, "number": job.version.number,
                   "printer": model, "material": material, "plate": selected["plate"], "plates": total, "parts": selected["parts"],
                   "brim": given.get("brim", selected["brim"]), "process": edits, "use": given.get("use", "every_day")}

        setup = {**given, "plate": selected["plate"], "printer": model}
        key = ""
        if revision:
            fingerprint = hashlib.sha256(body)
            fingerprint.update(json.dumps([session.info["version"], revision, chosen, details, given.get("filament_profile"),
                                           given.get("plate_type"), given.get("colour")], sort_keys=True).encode())
            key = fingerprint.hexdigest()
        if job.expected is not None and key != job.expected:
            return {"supports": None}

        def run(enabled: bool) -> Artifact:
            current()
            request = {**details, "supports": enabled}
            if existing := self.outputs.lookup(key, enabled):
                return existing
            with tempfile.TemporaryDirectory(prefix="open-maker-slice-") as folder:
                source = Path(folder).resolve() / ("model.stl" if session.info["input"] == "stl" else "design.3mf")
                put(source, body)
                result = session.slice(source, material, request["use"], supports=enabled, brim=request["brim"], process=edits)
                current()
                measured = {key: value for key, value in result.items() if key not in ("file", "supports_seconds")}
                summary = {"version": session.info["version"], **request, **measured}
                data = b""
                if operation == "slice":
                    if isinstance(session.adapter, slicers.Native):
                        data = session.adapter.reviewed
                    else:
                        # Let the plugin finish before taking ownership of its output.
                        session.close()
                        data = snapshot(result["file"], source.parent)
                    summary["job"] = secrets.token_urlsafe(24)
                return Artifact(key, data, summary, setup)

        if operation == "supports":
            if not revision or (job.expected is None and not selected["supports"]):
                return {"supports": None}
            names = selected["parts"]
            title = job.design.title if not names else names[0] if len(names) == 1 else f"Plate {selected['plate']}"
            return {"supports": supports.compare(run(False).result, run(True).result, title), "plate": selected["plate"],
                    "slicer": details["slicer"], "use": details["use"], "material": material}
        return run(given.get("supports", selected["supports"]))


def _state(design: Design, version: Version, geometry: bool) -> tuple[str, bytes]:
    if design.unsaved.get(str(version.number)):
        raise MakerError(409, "design_changed", "Save the changes before slicing.")
    details = [design.filament, design.dressed, design.title, design.archived, version.parts, version.bent, version.damaged_parts]
    return json.dumps(details, sort_keys=True), hashlib.sha256(version.stl).digest() if geometry else b""


def _validate(given: dict[str, Any]) -> None:
    allowed = {"slicer", "printer", "design", "number", "background", "material", "use", "process", "plate",
               "colour", "filament_profile", "plate_type", "supports", "brim", "intent", "confirm_cli"}
    error = MakerError(422, "slice_settings", "Check the printer, material and slice settings.")
    if given.keys() - allowed or given.get("use", "every_day") not in get_args(Use):
        raise error
    if "plate" in given and (type(given["plate"]) is not int or given["plate"] < 1):
        raise error
    for key in ("background", "supports", "brim"):
        if key in given and type(given[key]) is not bool:
            raise error
    for key in ("material", "filament_profile", "plate_type", "slicer"):
        if key in given and (not isinstance(value := given[key], str) or not value.strip() or len(value) > 256 or not value.isprintable()):
            raise error
    if "colour" in given and (not isinstance(given["colour"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", given["colour"])):
        raise error
    if not isinstance(given.get("intent", ""), str) or len(given.get("intent", "")) > 600:
        raise error
