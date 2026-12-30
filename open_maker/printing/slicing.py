"""One local workflow for a saved design, a selected filament printer and a physical plate."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, get_args
from zipfile import ZipFile

from ..ai import advice_changed
from ..engine.errors import MakerError
from ..files import file_name
from ..parts import bed
from ..printers import printer
from ..system import put
from . import plates, process, slicers, supports, toolpaths
from .jobs import Artifacts, SliceJobs
from .sockets import Profiled, Use

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from ..ai import AdviceIdentity
    from ..designs import Design, Version
    from ..server import Maker
    from .jobs import Artifact, Progress, Review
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
    progress: Progress


class Slicing:
    def __init__(self, maker: Maker) -> None:
        self.maker = maker
        self.jobs = SliceJobs()
        self.outputs = Artifacts()
        self._preview = toolpaths.Preview()

    def close(self) -> None:
        self.jobs.close()
        self.maker.slicers.close()
        self.outputs.close()

    def file(self, job: str) -> Path:
        return self.outputs.reviewed(job).file

    def _check_review(self, item: Artifact) -> None:
        design = self.maker.designs.open(item.setup["design"])
        version = self.maker.designs.version(design, item.setup["number"])
        chosen = printer.chosen(self.maker.settings, design)
        if design.shown != version.number or item.state != _review_state(design, version, chosen):
            raise MakerError(409, "slicing_changed", "The design or printer changed. Slice again.")

    def preview(self, job: str, layer: str | None) -> dict[str, Any]:
        with self.outputs.reading(job) as item:
            self._check_review(item)
            result = self._preview.read(item.file, layer)
            if not item.present():
                raise MakerError(409, "slicing_changed", "The file changed while reading the preview. Slice again.")
            self._check_review(item)
            return dict(result)

    @contextmanager
    def download(self, job: str, *, gcode: bool = False) -> Iterator[tuple[str, IO[bytes], int]]:
        with self.outputs.reading(job) as item:
            self._check_review(item)
            name = item.result["filename"]
            if gcode and name.endswith(".3mf"):
                with toolpaths.plate(item.file) as (source, length):
                    yield name.removesuffix(".3mf"), source, length
            else:
                with item.file.open("rb") as source:
                    yield name, source, item.file.stat().st_size

    def _batch(self, batch: str) -> Review:
        review = self.outputs.batch(batch)
        # Every plate was made in the same session from the same design snapshot.
        self._check_review(review.items[0])
        return review

    @contextmanager
    def download_batch(self, batch: str, *, gcode: bool = False) -> Iterator[tuple[str, IO[bytes], int]]:
        review = self._batch(batch)
        name = review.filename.removesuffix(".zip") + "-gcode.zip" if gcode else review.filename
        # Finish the ZIP before sending headers. A damaged or expired plate cancels the download.
        with tempfile.TemporaryFile() as output:
            with ZipFile(output, "w") as archive:
                for item in review.items:
                    with self.download(item.result["job"], gcode=gcode) as (filename, source, _), archive.open(filename, "w", force_zip64=True) as target:
                        shutil.copyfileobj(source, target)
            self._batch(batch)
            length = output.tell()
            output.seek(0)
            yield name, output, length

    def status(self, ticket: Any) -> dict[str, Any]:
        status = self.jobs.status(ticket)
        result = status.get("result", {})
        if job := result.get("job"):
            self._check_review(self.outputs.reviewed(job))
        if batch := result.get("batch"):
            self._batch(batch)
        return status

    def request(self, operation: str, given: dict[str, Any]) -> dict[str, Any]:
        linked = None
        if operation == "supports" and "job" in given and given.keys() <= {"job", "background"}:
            linked = self.outputs.reviewed(given["job"])
            given = {**linked.setup, "background": given.get("background", False)}
        _validate(given, operation)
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
        snapshot = _state(design, version)

        def check() -> None:
            if identity is not None and self.maker.ais.advice_identity() != identity:
                raise advice_changed()
            current = self.maker.designs.open(design.id)
            if printer.chosen(self.maker.settings, current) != chosen:
                raise MakerError(409, "printer_changed", "The chosen printer changed. Slice again.")
            if current.shown != version.number or _state(current, version) != snapshot:
                raise MakerError(409, "design_changed", "The design changed. Save it and slice again.")

        def work(progress: Progress) -> dict[str, Any]:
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
                if setup.get("all_plates") and not self.maker.slicers.native(setup["slicer"]):
                    raise MakerError(422, "slice_batch", "Choose an installed slicer to slice all plates.")
                if "layout" in setup and not self.maker.slicers.native(setup["slicer"]):
                    raise MakerError(422, "slice_layout", "Choose an installed slicer to arrange objects.")
                with self.maker.slicers.open(setup["slicer"], design) as session:
                    check()
                    request = _Request(operation, setup, chosen, design, version, identity, expected, progress)
                    result = self._run(session, request, check)
                    session.check()
                    check()
                    return result
            except (MakerError, OSError) as exc:
                if operation == "supports":
                    return {"supports": None}
                if isinstance(exc, MakerError):
                    raise
                raise MakerError(422, "slice_failed", "The slicer could not read or save the plate. Try again.") from exc

        return self.jobs.submit(work, given.get("background", False))

    def _run(self, session: Session, request: _Request, check: Callable[[], None]) -> dict[str, Any]:
        operation, given, chosen = request.operation, request.given, request.chosen
        design, version = request.design, request.version
        model, material = chosen["name"], given.get("material", "PLA")
        adapter = session.adapter
        if "nozzle" in given:
            if not isinstance(adapter, slicers.Native):
                raise MakerError(422, "slicing_nozzle", "This slicer manages its own nozzle.")
            # The session owns the adapter. Leave the shared engine and catalogue unchanged.
            adapter.engine = replace(adapter.engine, diameter=given["nozzle"])
        library = adapter if isinstance(adapter, Profiled) else None
        if operation == "filaments":
            profiles = library.filaments(model) if library else []
            catalogued = self.maker.filaments.on
            result: dict[str, Any] = {"filaments": [slicers.colours.for_design(row, given.get("colour"), catalogued) for row in profiles]}
            if isinstance(adapter, slicers.Native):
                result["layer_height"] = adapter.layer_height(model)
                result["defaults"] = process.defaults(adapter.engine.model(model).process())
            return result
        if not library and any(key in given for key in ("filament_profile", "plate_type", "colour")):
            raise MakerError(422, "slicing_profile", "This slicer manages its own filament and build plate.")
        edits = process.validate(given.get("process", {}), session.info["options"])
        room = printer.room(chosen)
        revision = ""
        exclusions = []
        if library:
            library.configure(filament_profile=given.get("filament_profile"), plate_type=given.get("plate_type"),
                              colour=given.get("colour"), arranged=plates.Layout.arranged)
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

        def layout(brim: bool) -> plates.Layout:
            return plates.plan(self.maker.designs, design, version, room, brim=brim, moves=given.get("layout"),
                               exclusions=exclusions, brim_width=edits.get("brim_width", 5.0))

        plan = layout(given.get("brim", False))
        listing = plan.listing()
        auto_brim = "brim" not in given and any(row["brim"] for row in listing)
        if auto_brim:
            plan = layout(True)
            listing = plan.listing()
        current()
        if operation == "plates":
            return {"plates": listing, "nozzle": library.nozzle(model) if library else None,
                    "arrangement": {"size": room.size, "spacing": bed.APART_MM, "exclusions": exclusions,
                                    "placements": plan.placements} if plan.placements else None}
        if given.get("all_plates"):
            setup = {key: value for key, value in given.items() if key != "all_plates"}
            setup.setdefault("brim", auto_brim)
            setup.setdefault("supports", any(row["supports"] for row in listing))
            return self._slice_all(session, replace(request, given=setup), plan, listing, revision, edits, current)
        plate = given.get("plate")
        body, total = plan.model(plate)
        selected = listing[(plate or 1) - 1]
        if session.info["input"] == "stl":
            if version.parts:
                raise MakerError(422, "slice_parts", "This slicer needs a single STL. Export the multipart model as a 3MF.")
            body = version.stl
        if operation == "advice":
            from . import advice

            if not isinstance(adapter, slicers.Native):
                raise MakerError(422, "slicing_advice", "Choose a slicer with compatible process profiles.")
            checks = {"plates": plan.checks(listing), "selected_plate": selected["plate"],
                      "sizes": [pose["size"] for pose in plan.placements if pose["plate"] == selected["plate"]]}
            result = advice.suggest(self.maker, design, version, model if model in printer.listed() else "", adapter.base(model, material),
                                    given.get("intent", ""), selected["parts"], identity=request.identity, checks=checks)
            current()
            return {**result, "checks": checks}
        return self._measure(session, request, body, selected, total, revision, edits, current)

    def _slice_all(self, session: Session, request: _Request, plan: plates.Layout, listing: list[dict[str, Any]],
                   revision: str, edits: dict[str, Any], current: Callable[[], None]) -> dict[str, Any]:
        pending: list[Artifact] = []
        try:
            for row in listing:
                number = row["plate"]
                request.progress(number, len(listing))
                try:
                    body, total = plan.model(number)
                    result = self._measure(session, request, body, row, total, revision, edits, current, pending)
                    if any(result.get(key) != pending[0].result.get(key) for key in ("version", "profile")):
                        raise MakerError(409, "slicing_changed", "The exported slicer version or profile changed. Slice again.")
                except MakerError as exc:
                    raise MakerError(exc.status, exc.code, f"Plate {number} of {len(listing)} failed. {exc}") from exc
                except Exception as exc:  # noqa: BLE001 - report which plate failed without exposing local diagnostics
                    raise MakerError(422, "slice_failed", f"Plate {number} of {len(listing)} failed. Check the plate and try again.") from exc
            current()
            return self.outputs.complete(pending, file_name(request.design.title, request.version.number, "zip"))
        except BaseException:
            for item in pending:
                item.expire()
            raise

    def _measure(self, session: Session, job: _Request, body: bytes, selected: dict[str, Any], total: int,
                 revision: str, edits: dict[str, Any], current: Callable[[], None], pending: list[Artifact] | None = None) -> dict[str, Any]:
        operation, given, chosen = job.operation, job.given, job.chosen
        model, material = chosen["name"], given.get("material", "PLA")
        details = {"slicer": given["slicer"], "design": job.design.id, "number": job.version.number,
                   "printer": model, "material": material, "plate": selected["plate"], "plates": total, "parts": selected["parts"],
                   "brim": given.get("brim", selected["brim"]), "process": edits, "use": given.get("use", "every_day")}

        setup = {**given, "plate": selected["plate"], "printer": model}
        state = _review_state(job.design, job.version, chosen)
        key = ""
        if revision:
            fingerprint = hashlib.sha256(body)
            fingerprint.update(json.dumps([session.info["version"], revision, state, details, given.get("filament_profile"),
                                           given.get("plate_type"), given.get("colour")], sort_keys=True).encode())
            key = fingerprint.hexdigest()
        if job.expected is not None and key != job.expected:
            return {"supports": None}

        def run(enabled: bool) -> dict[str, Any]:
            current()
            request = {**details, "supports": enabled}
            if pending is None and (existing := self.outputs.lookup(key, enabled, reviewing=operation == "slice")):
                return existing
            folder = tempfile.TemporaryDirectory(prefix="open-maker-slice-")
            try:
                source = Path(folder.name) / ("model.stl" if session.info["input"] == "stl" else "design.3mf")
                put(source, body)
                result = session.slice(source, material, request["use"], supports=enabled, brim=request["brim"], process=edits)
                current()
                measured = {key: value for key, value in result.items() if key not in ("file", "supports_seconds")}
                summary = {"version": session.info["version"], **request, **measured}
                if operation == "supports":
                    folder.cleanup()
                    return summary
                suffix = "gcode.3mf" if result["file"].suffix.lower() == ".3mf" else "gcode"
                plate = f"-plate-{selected['plate']}" if total > 1 else ""
                name = file_name(job.design.title, job.version.number, suffix)
                summary["filename"] = name.removesuffix("." + suffix) + plate + "." + suffix
                return self.outputs.keep(key, folder, result["file"], summary, setup, state, pending)
            except BaseException:
                folder.cleanup()
                raise

        if operation == "supports":
            if not selected["supports"] or not revision:
                return {"supports": None}
            names = selected["parts"]
            title = job.design.title if not names else names[0] if len(names) == 1 else f"Plate {selected['plate']}"
            return {"supports": supports.compare(run(False), run(True), title), "plate": selected["plate"],
                    "slicer": details["slicer"], "use": details["use"], "material": material}
        return run(given.get("supports", selected["supports"]))


def _review_state(design: Design, version: Version, chosen: printer.Printer | None) -> str:
    return json.dumps([_state(design, version), chosen], sort_keys=True)


def _state(design: Design, version: Version) -> str:
    if design.unsaved.get(str(version.number)):
        raise MakerError(409, "design_changed", "Save the changes before slicing.")
    return json.dumps([design.filament, design.dressed, design.title, design.archived], sort_keys=True)


def _validate(given: dict[str, Any], operation: str) -> None:
    allowed = {"slicer", "printer", "design", "number", "background", "material", "use", "process", "plate",
               "colour", "filament_profile", "plate_type", "supports", "brim", "intent", "nozzle"}
    if operation == "slice" and "plate" not in given and given.get("all_plates") is True:
        allowed.add("all_plates")
    if operation in ("plates", "slice", "advice", "supports") and isinstance(given.get("layout"), list):
        allowed.add("layout")
    error = MakerError(422, "slice_settings", "Check the printer, material and slice settings.")
    if given.keys() - allowed or given.get("use", "every_day") not in get_args(Use):
        raise error
    if "plate" in given and (type(given["plate"]) is not int or given["plate"] < 1):
        raise error
    if "nozzle" in given and (type(given["nozzle"]) not in (int, float) or not 0 < given["nozzle"] <= 10):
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
