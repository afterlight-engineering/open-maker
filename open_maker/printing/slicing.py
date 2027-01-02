"""One local workflow for a saved design, a selected filament printer and a physical plate."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
import tempfile
import time
import zlib
from concurrent.futures import wait
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import partial
from io import BytesIO
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, get_args
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from ..ai import OURS, advice_changed
from ..engine.errors import MakerError, envelope
from ..files import file_name
from ..parts import bed
from ..printers import printer
from ..system import put
from . import agent, plates, process, readback, slicers, supports, toolpaths
from .jobs import Artifact, Artifacts, Progress, Review, SliceJobs, check_size, snapshot
from .saved import SavedSlice, changed
from .slicers import multiplate, toolpath
from .sockets import Profiled, Unseen, Use

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from concurrent.futures import Future

    from ..ai import AdviceIdentity
    from ..designs import Design, Version
    from ..server import Maker
    from .registry import Session
    from .sockets import Slicer


CLI_PROVIDERS = ("codex", "claude-code")


def factories() -> dict[str, Callable[[], Slicer]]:
    return {name: partial(slicers.Native, engine) for name, engine in slicers.installed().items()}


@dataclass
class _Comparison:
    """What supports cost, measured in the background. It ends as soon as somebody wants the slicer."""
    session: Session | None = None
    task: Future[dict[str, Any]] | None = None
    stopped: bool = False
    later: bool = False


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
    saved: SavedSlice | None = None
    planned: dict[str, Any] | None = None
    guard: Callable[[], None] | None = None


LOOKS = 60  # seconds: longer than a slicer takes to say its version


class Slicing:
    def __init__(self, maker: Maker) -> None:
        self.maker = maker
        self.jobs = SliceJobs()
        self.outputs = Artifacts()
        self._preview = toolpaths.Preview()
        self._overview: tuple[str, bytes] | None = None
        # Only the slicing worker uses these. Retain no meshes or additional print files.
        self._last_layout: tuple[bytes, dict[str, Any]] | None = None
        self._last_slice: tuple[bytes, list[tuple[int, str, bool]]] | None = None
        self._confirmation: tuple[str, bytes, AdviceIdentity, float] | None = None
        self._comparing: _Comparison | None = None
        self._compared: dict[str, dict[str, Any] | None] = {}  # by fingerprint. None: the slicer could not do it

    def close(self) -> None:
        self.jobs.close()
        self.maker.slicers.close()
        self.outputs.close()
        self._overview = None

    def give_way(self, *, later: bool = True) -> None:
        """Nobody waits for what supports would cost: that comparison ends when somebody wants the slicer. ``later``: the page may ask for it again."""
        one, self._comparing = self._comparing, None
        if one is None:
            return
        one.later = later
        one.stopped = True
        if one.session:
            one.session.close()
        if later and one.task and one.task.running():  # one that still waits for its turn ends by itself then
            wait([one.task], timeout=10)

    def read(self, job: str) -> bytes:
        return self.outputs.reviewed(job).data

    def _check_review(self, item: Artifact, *, source: str | None = None) -> None:
        design = self.maker.designs.open(item.setup["design"])
        version = self.maker.designs.version(design, item.setup["number"])
        chosen = printer.chosen(self.maker.settings, design, for_slice=True)
        if source and source != agent.stamp(str(version.folder), item.state):
            raise agent.changed()
        if design.shown != version.number or item.state != _review_state(design, version, chosen):
            raise MakerError(409, "slicing_changed", "The design or printer changed. Slice again.")

    def thumbnail(self, job: str) -> bytes:
        item = self.outputs.reviewed(job)
        self._check_review(item)
        try:
            with ZipFile(BytesIO(item.data)) as source:
                toolpath.check_archive(source)
                picture = source.getinfo("Metadata/plate_1.png")
                if picture.file_size <= 1024**2:
                    data = source.read(picture)
                    if (data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") and len(data) >= 24
                            and all(0 < int.from_bytes(data[i:i + 4]) <= 2048 for i in (16, 20))):
                        return data
        except (BadZipFile, KeyError, ValueError, RuntimeError, EOFError, zlib.error):
            pass
        raise MakerError(404, "slice_thumbnail", "This plate has no preview image.")

    def preview(self, job: str, layer: str | None) -> dict[str, Any]:
        item = self.outputs.reviewed(job)
        self._check_review(item)
        result = self._preview.read(item.data, item.result["filename"], item.preview_key, layer)
        self._check_review(item)
        return dict(result)

    def preview_bytes(self, job: str, layer: str | None) -> bytes:
        # Keep one compact response, never the millions of Python coordinates.
        # Individual layers still use the seek index and their own commands.
        item = self.outputs.reviewed(job)
        cached = self._overview
        if layer is None and cached and cached[0] == item.preview_key:
            self._check_review(item)
            return cached[1]
        payload = envelope(data=self.preview(job, layer))
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        if layer is None:
            self._overview = (item.preview_key, body) if len(body) <= 32 * 1024**2 else None
        return body

    @contextmanager
    def download(self, job: str, *, gcode: bool = False) -> Iterator[tuple[str, IO[bytes], int]]:
        item = self.outputs.reviewed(job)
        self._check_review(item)
        name = item.result["filename"]
        if gcode and name.endswith(".3mf"):
            with toolpaths.plate(item.data, name, toolpath.MAX_UNPACKED) as (source, length):
                yield name.removesuffix(".3mf"), source, length
        else:
            with BytesIO(item.data) as source:
                yield name, source, len(item.data)

    def _batch(self, batch: str) -> Review:
        review = self.outputs.batch(batch)
        # Every plate was made in the same session from the same design snapshot.
        self._check_review(review.items[0])
        return review

    @contextmanager
    def download_batch(self, batch: str, *, gcode: bool = False) -> Iterator[tuple[str, IO[bytes], int]]:
        review = self._batch(batch)
        name = review.filename.removesuffix(".gcode.3mf") + "-gcode.zip" if gcode else review.filename
        # Finish and revalidate the entire download before sending headers.
        with tempfile.TemporaryFile() as output:
            with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=1) as archive:
                if gcode:
                    for item in review.items:
                        with self.download(item.result["job"], gcode=True) as (filename, source, _), archive.open(filename, "w") as target:
                            shutil.copyfileobj(source, target)
                else:
                    multiplate.combine(review.items, archive)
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

    def restore(self, given: dict[str, Any]) -> dict[str, Any]:
        design = self.maker.designs.open(given.get("design"))
        version = self.maker.designs.version(design, given.get("number"))
        try:
            saved = SavedSlice(self.maker.settings.folder, design.id, version.folder)
            setup = saved.open(given["saved"])
            if (setup["design"], setup["number"]) != (design.id, version.number) or not self.maker.slicers.native(setup["slicer"]):
                raise changed()
            result = self.request("slice", setup, saved=saved)
            return {"state": "done", "result": {**result, "saved": given["saved"]}}
        except MakerError:
            raise
        except (KeyError, ValueError, TypeError, OSError) as exc:
            raise changed() from exc

    def agent_plan(self, given: dict[str, Any]) -> dict[str, Any]:
        agent.validate(given)
        setup = dict(given)
        expected = setup.pop("expected_printer", None)
        design = self.maker.designs.open(setup.get("design"))
        if not design.shown or design.archived or setup.get("number", design.shown) != design.shown:
            raise agent.changed()
        setup["number"] = design.shown
        chosen = printer.chosen(self.maker.settings, design, for_slice=True)
        available = self.maker.slicers.installed()
        result = {"design": design.id, "number": design.shown}
        if not chosen or not chosen["name"] or chosen["kind"] != "filament":
            return {**result, "state": "needs_input", "code": "slicer_printer"}
        result["printer"] = setup["printer"] = chosen["name"]
        if expected is not None and expected != chosen["name"]:
            return {**result, "state": "needs_input", "code": "printer_changed"}
        slicer = setup.get("slicer", chosen.get("slicer")) or next(iter(available), None)
        if slicer not in available:
            return {**result, "state": "needs_input", "code": "unknown_slicer", "slicers": available}
        result["slicer"] = setup["slicer"] = slicer
        try:
            return {**result, **self.request("agent_plan", setup)}
        except MakerError as exc:
            if exc.code in ("mixed_filaments", "too_large", "excluded_area", "bad_mesh", "bad_parts", "slice_layout"):
                return {**result, "state": "blocked", "code": exc.code}
            if exc.code in ("slicing_presets_missing", "slicing_nozzle", "slicing_incompatible", "slicing_plate", "unsupported_bed"):
                return {**result, "state": "needs_input", "code": exc.code, "slicers": available}
            raise

    def agent_slice(self, snapshot: dict[str, Any], selection: dict[str, Any], guard: Callable[[], None] | None = None) -> dict[str, Any]:
        count = len(snapshot["plates"])
        if selection.keys() == {"all_plates"} and selection["all_plates"] is True:
            if count == 1:
                selection = {"plate": 1}
        elif selection.keys() != {"plate"} or type(selection["plate"]) is not int or not 1 <= selection["plate"] <= count:
            raise MakerError(422, "choose_plate", "Choose one numbered plate or all plates.")
        return self.request("slice", {**snapshot["setup"], **selection, "background": True}, planned=snapshot, guard=guard)

    def agent_review(self, snapshot: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        """Only the selected jobs, even when a single cached plate originally belonged to a batch."""
        def describe(item: Artifact) -> dict[str, Any]:
            return {key: value for key, value in item.result.items() if key != "saved"}

        if "batch" in result:
            review = self.outputs.batch(result["batch"])
            items = review.items
            selected = {"batch": result["batch"], "filename": review.filename, "files": [describe(item) for item in items]}
        else:
            item = self.outputs.reviewed(result["job"])
            items = [item]
            selected = describe(item)
        self._check_review(items[0], source=snapshot["source"])
        for item in items:
            # A cached UI request may have omitted defaults such as material and use.
            actual = {**item.setup, **item.result}
            if any(actual.get(key) != value for key, value in snapshot["setup"].items()):
                raise agent.changed()
            row = snapshot["plates"][item.result["plate"] - 1]
            if any(item.result[key] != row[key] for key in ("plate", "parts", "supports", "brim")):
                raise agent.changed()
        return {key: snapshot[key] for key in ("setup", "arrangement", "plates")} | {"result": selected}

    @slicers.catalog.once()
    def request(self, operation: str, given: dict[str, Any], *, saved: SavedSlice | None = None,
                planned: dict[str, Any] | None = None, guard: Callable[[], None] | None = None) -> dict[str, Any]:
        if operation == "filaments" and given.keys() == {"slicer", "printer", "nozzle"}:
            # The Print page can inspect factory profiles before a design or printer is chosen.
            _validate(given, operation)
            if not isinstance(given["printer"], str):
                raise MakerError(422, "slicer_printer", "Choose a filament printer.")
            engine, _ = printer.native(given["slicer"])
            if not engine:
                raise MakerError(404, "unknown_slicer", "Choose an installed slicer.")
            adapter = slicers.Native(replace(engine, diameter=given["nozzle"]))
            try:
                return self._filaments(adapter, given["printer"], None)
            except OSError as exc:
                raise MakerError(422, "slicing_presets_missing", "The slicer profiles could not be read. Try again.") from exc
        with self.maker._lock:
            self.maker.designs._stands_still()
            root = self.maker.designs.folder
        if operation == "advice" and ("job" in given or "batch" in given):
            return self._review_advice(given, root)
        linked = None
        if operation == "supports" and "job" in given and given.keys() <= {"job", "background"}:
            linked = self.outputs.reviewed(given["job"])
            given = {**linked.setup, "background": given.get("background", False)}
        _validate(given, operation)
        design = self.maker.designs.open(given.get("design"))
        version = self.maker.designs.version(design, given.get("number"))
        chosen = printer.chosen(self.maker.settings, design, for_slice=True)
        if not chosen or chosen["kind"] != "filament":
            if planned is not None:
                raise MakerError(409, "printer_changed", "The chosen printer changed. Check the settings again.")
            if operation == "supports":
                return {"supports": None}
            raise MakerError(422, "slicer_printer", "Choose a filament printer before slicing.")
        if given.get("printer", chosen["name"]) != chosen["name"]:
            raise MakerError(409, "printer_changed", "The chosen printer changed. Check the settings again.")
        identity = self.maker.ais.advice_identity() if operation == "advice" else None
        background = given.get("background", False)
        cli = identity is not None and identity[0] in CLI_PROVIDERS
        if identity is not None and "advice_provider" in given and given["advice_provider"] != identity[0]:
            raise advice_changed()
        if "confirm_cli" in given and not cli:
            raise advice_changed()
        if cli and background:
            raise MakerError(409, "confirm_advice", "CLI advice needs your confirmation. Ask again without background mode.")
        one = _Comparison() if operation == "supports" else None
        external = operation == "agent_plan" or planned is not None
        geometry = operation != "filaments"
        initial = _state(design, version, geometry)

        def same() -> None:
            if identity is not None and self.maker.ais.advice_identity() != identity:
                raise advice_changed()
            current = self.maker.designs.open(design.id)
            if printer.chosen(self.maker.settings, current, for_slice=True) != chosen:
                raise MakerError(409, "printer_changed", "The chosen printer changed. Slice again.")
            if current.shown != version.number or _state(current, self.maker.designs.version(current, version.number), geometry) != initial:
                raise MakerError(409, "design_changed", "The design changed. Save it and slice again.")

        @slicers.catalog.once()
        def work(progress: Progress) -> dict[str, Any]:
            def check() -> None:
                progress.check()
                if one and one.stopped:
                    raise Unseen
                same()

            try:
                check()
                if guard:
                    guard()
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
                if external and not self.maker.slicers.native(setup["slicer"]):
                    raise agent.changed()
                with self.maker.slicers.open(setup["slicer"], design, native_only=external, waits=0 if one else LOOKS) as session:
                    progress.ends = session.close
                    if one:
                        one.session = session
                    check()
                    request = _Request(operation, setup, chosen, design, version, identity, expected, progress, saved, planned, guard)
                    result = self._run(session, request, check)
                session.check_current()
                check()
                if not isinstance(result, Artifact | Review):
                    return result
                if not saved and not external and self.maker.slicers.native(setup["slicer"]):
                    try:
                        with self.maker.designs.held(), self.maker.designs._alone():
                            store = SavedSlice(self.maker.settings.folder, design.id, version.folder)
                            stored: str | bool = store.save(result, setup, check)
                    except (OSError, ValueError, KeyError, TypeError, MakerError):
                        # A read-only folder must never prevent manual download.
                        stored = False
                    check()
                    if isinstance(result, Review):
                        return {**self.outputs.publish(result), "saved": stored}
                    if result.result.get("saved") != stored:
                        result = replace(result, result={**result.result, "saved": stored})
                return self.outputs.publish(result)
            except (MakerError, OSError) as exc:
                if one:
                    return {"supports": None, "later": one.later or (isinstance(exc, MakerError) and exc.code == "slicer_busy")}
                if isinstance(exc, MakerError):
                    raise
                raise MakerError(422, "slice_failed", "The slicer could not read or save the plate. Try again.") from exc

        self.give_way(later=one is None)
        # A move and admission to the worker share the same lock. Never hold it during a slice.
        with self.maker._lock:
            self.maker.designs._stands_still()
            if root != self.maker.designs.folder:
                raise MakerError(409, "moving", "Your designs moved. Open the design and try again.")
            if guard:
                guard()
            if cli and self.jobs.busy:
                raise MakerError(409, "slicer_busy", "Wait for slicing to finish, then confirm the CLI account again.")
            ticket, task = self.jobs.enqueue(work, background)
            if one:
                one.task, self._comparing = task, one
        return {"ticket": ticket} if background else self.jobs.wait(ticket, task)

    def _review_advice(self, given: dict[str, Any], root: Path) -> dict[str, Any]:
        from . import advice

        key = "batch" if "batch" in given else "job"
        if given.keys() - {key, "advice_provider", "confirm_cli"} or not isinstance(given[key], str):
            raise MakerError(422, "slice_settings", "Choose a completed slice to review.")
        identity = self.maker.ais.advice_identity()
        if given.get("advice_provider") != identity[0] or ("confirm_cli" in given and identity[0] not in CLI_PROVIDERS):
            raise advice_changed()

        def work(_: Progress) -> dict[str, Any]:
            items = self._batch(given[key]).items if key == "batch" else [self.outputs.reviewed(given[key])]
            self._check_review(items[0])
            if any("readback" not in item.result for item in items):
                raise MakerError(422, "slicing_advice", "Choose a file sliced with OrcaSlicer or Bambu Studio.")
            facts = [advice.evidence(item.result) for item in items]
            self._confirm_cli(identity, given, facts)
            result = advice.review(self.maker, facts, identity)
            self._check_review(items[0])
            if self.maker.ais.advice_identity() != identity:
                raise advice_changed()
            return result

        self.give_way()
        with self.maker._lock:
            self.maker.designs._stands_still()
            if root != self.maker.designs.folder or self.jobs.busy:
                raise MakerError(409, "slicer_busy", "Wait for slicing to finish, then check the file again.")
            ticket, task = self.jobs.enqueue(work, False)
        return self.jobs.wait(ticket, task)

    def _confirm_cli(self, identity: AdviceIdentity | None, request: dict[str, Any], evidence: object) -> None:
        # A CLI can change signed-in accounts without changing its settings. Never queue a
        # send. Bind one fresh confirmation to the exact request and the facts being sent.
        if not identity or identity[0] not in CLI_PROVIDERS:
            return
        given = {k: v for k, v in request.items() if k != "confirm_cli"}
        facts = json.dumps([given, evidence], sort_keys=True)
        key = hashlib.sha256(facts.encode()).digest()
        previous, self._confirmation = self._confirmation, None
        if previous:
            token, expected, provider, expires = previous
            if time.monotonic() < expires and provider == identity and key == expected and request.get("confirm_cli") == token:
                return
        token = secrets.token_urlsafe(24)
        self._confirmation = token, key, identity, time.monotonic() + 60
        raise MakerError(409, "confirm_advice", f"Check the signed-in account in {identity[0]}. Confirm sending the goal and print facts to that account.",
                         fields={"confirm_cli": token, "provider": identity[0]})

    def _filaments(self, adapter: Slicer, model: str, colour: str | None) -> dict[str, Any]:
        profiles = adapter.filaments(model) if isinstance(adapter, Profiled) else []
        catalogued = self.maker.filaments.on
        result: dict[str, Any] = {"filaments": [slicers.colours.for_design(row, colour, catalogued) for row in profiles]}
        if isinstance(adapter, slicers.Native):
            result["layer_height"] = adapter.layer_height(model)
            result["defaults"] = process.defaults(adapter.engine.model(model).process())
        return result

    def _run(self, session: Session, request: _Request, check: Callable[[], None]) -> dict[str, Any] | Artifact | Review:
        operation, given, chosen = request.operation, request.given, request.chosen
        design, version = request.design, request.version
        model, material = chosen["name"], given.get("material", "PLA")
        adapter = session.adapter
        planning = operation == "agent_plan"
        if "nozzle" in given:
            if isinstance(adapter, slicers.Native):
                # The session owns the adapter. Leave the shared engine and catalogue unchanged.
                adapter.engine = replace(adapter.engine, diameter=given["nozzle"])
            elif not ((planning or request.planned) and isinstance(adapter, Profiled) and adapter.nozzle(model) == given["nozzle"]):
                raise MakerError(422, "slicing_nozzle", "This slicer manages its own nozzle.")
        if operation == "filaments":
            return self._filaments(adapter, model, given.get("colour"))
        report: dict[str, Any] = {}
        if planning:
            report = agent.checks(self.maker.designs, design, version, chosen)
            if "state" in report:
                return report
            report.update(agent.resolve(session, given, design, version, chosen))
            if "state" in report:
                return report
            material = given["material"]
        library = adapter if isinstance(adapter, Profiled) else None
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
            if planning:
                adapter.settings(chosen, material, given["use"], process=edits)
            revision = library.revision(model, material)
            width, depth, height = library.volume(model)
            x, y, z = room.size
            room = room._replace(size=(min(width, x), min(depth, y), min(height, z)))
            exclusions = library.exclusions(model)

        def current() -> None:
            slicers.catalog.again()
            check()
            session.check()
            if library and library.revision(model, material) != revision:
                raise MakerError(409, "slicing_changed", "The slicer profile changed. Slice again.")

        # A page reload requests both the saved slice and the editable layout.
        # Only reuse calculations for the same validated inputs. Still read and
        # check the file on disk, and give the reopened review fresh job IDs.
        stamp = b""
        if revision and not request.planned and operation in ("plates", "slice") and self.maker.slicers.native(given["slicer"]):
            state = _review_state(design, version, chosen)
            setup = {k: v for k, v in given.items() if k != "background"}
            inputs = [state, setup, session.info, revision, room, exclusions, edits]
            stamp = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).digest()
            if operation == "plates" and self._last_layout and self._last_layout[0] == stamp:
                current()
                return deepcopy(self._last_layout[1])
            if request.saved and self._last_slice and self._last_slice[0] == stamp:
                setup.pop("all_plates", None)
                items = []
                for index, (number, key, supports_on) in enumerate(self._last_slice[1]):
                    settings = {**setup, "plate": number, "printer": model}
                    _add_plate(items, request.saved.plate(index, key, supports_on, settings, state))
                current()
                return Review(items, file_name(design.title, version.number, "gcode.3mf")) if given.get("all_plates") else items[0]

        plan = plates.plan(self.maker.designs, design, version, room, brim=given.get("brim"), moves=given.get("layout"),
                           exclusions=exclusions, brim_width=edits.get("brim_width", 5.0))
        listing = plan.listing()
        current()
        if operation == "plates" or planning or request.planned:
            layout = {"plates": listing, "nozzle": library.nozzle(model) if library else None,
                      "arrangement": {"size": room.size, "spacing": bed.APART_MM, "exclusions": exclusions,
                                      "placements": plan.placements} if plan.placements else None}
            if operation == "plates":
                if stamp:
                    self._last_layout = stamp, deepcopy(layout)
                return layout
            bound = agent.capture(given, layout, str(version.folder), _review_state(design, version, chosen), revision, session.info["version"])
            if planning:
                return {**report, **given, "state": "ready", "engine_version": session.info["version"],
                        "plates": bound["plates"], "_snapshot": bound}
            if bound != request.planned:
                raise agent.changed()
            if request.guard:
                request.guard()
        plate = given.get("plate")
        if operation == "advice":
            from . import advice

            if not isinstance(adapter, slicers.Native):
                raise MakerError(422, "slicing_advice", "Choose a slicer with compatible process profiles.")
            selected = plan.beds[plan.index(plate)]
            presets = adapter.base(model, material)
            current()
            number = plan.index(plate) + 1
            checks = {"plates": plan.checks(listing), "selected_plate": number,
                      "sizes": [pose["size"] for pose in plan.placements if pose["plate"] == number]}
            self._confirm_cli(request.identity, given, [chosen, revision, plates.dimensions(selected), len(selected.parts), checks])
            result = advice.suggest(self.maker, plates.dimensions(selected), len(selected.parts), model if model in printer.listed() else "",
                                    presets, given.get("intent", ""), identity=request.identity, checks=checks)
            current()
            return {**result, "checks": checks}
        result: dict[str, Any] | Artifact | Review
        if given.get("all_plates"):
            setup = {key: value for key, value in given.items() if key != "all_plates"}
            result = self._slice_all(session, replace(request, given=setup), plan, listing, revision, edits, current)
        else:
            body, total = plan.model(plate, stl=session.info["input"] == "stl")
            result = self._measure(session, request, body, listing[(plate or 1) - 1], total, revision, edits, current)
        if stamp and isinstance(result, Artifact | Review):
            items = result.items if isinstance(result, Review) else [result]
            self._last_slice = stamp, [(item.setup["plate"], item.fingerprint, item.result["supports"]) for item in items]
        return result

    def _slice_all(self, session: Session, request: _Request, plan: plates.Layout, listing: list[dict[str, Any]],
                   revision: str, edits: dict[str, Any], current: Callable[[], None]) -> Review:
        pending: list[Artifact] = []
        for row in listing:
            number = row["plate"]
            request.progress(number, len(listing))
            try:
                body, total = plan.model(number, stl=session.info["input"] == "stl")
                item = self._measure(session, request, body, row, total, revision, edits, current, batch=True)
                if not isinstance(item, Artifact):
                    raise MakerError(422, "slice_failed", "No file was produced.")
                _add_plate(pending, item)
            except MakerError as exc:
                raise MakerError(exc.status, exc.code, f"Plate {number} of {len(listing)} failed. {exc}",
                                 fields={"plate": str(number), "plates": str(len(listing))}) from exc
            except Exception as exc:  # noqa: BLE001 - report which plate failed without exposing local diagnostics
                raise MakerError(422, "slice_failed", f"Plate {number} of {len(listing)} failed. Check the plate and try again.",
                                 fields={"plate": str(number), "plates": str(len(listing))}) from exc
        current()
        return Review(pending, file_name(request.design.title, request.version.number, "gcode.3mf"))

    def _measure(self, session: Session, job: _Request, body: bytes, selected: dict[str, Any], total: int,
                 revision: str, edits: dict[str, Any], current: Callable[[], None], *, batch: bool = False) -> dict[str, Any] | Artifact:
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
                                           given.get("plate_type"), given.get("colour"), given.get("nozzle")], sort_keys=True).encode())
            key = fingerprint.hexdigest()
        if job.expected is not None and key != job.expected:
            return {"supports": None}

        def run(enabled: bool) -> Artifact:
            current()
            request = {**details, "supports": enabled}
            if job.saved:
                return job.saved.plate(selected["plate"] - 1 if batch else 0, key, enabled, setup, state)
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
                        if not batch:
                            session.close()
                        data = snapshot(result["file"], source.parent)
                    summary["job"] = secrets.token_urlsafe(24)
                    suffix = "gcode.3mf" if result["file"].suffix.lower() == ".3mf" else "gcode"
                    plate = f"-plate-{selected['plate']}" if total > 1 else ""
                    name = file_name(job.design.title, job.version.number, suffix)
                    summary["filename"] = name.removesuffix("." + suffix) + plate + "." + suffix
                    if suffix == "gcode.3mf" and self.maker.slicers.native(given["slicer"]):
                        summary["readback"] = readback.check(data, summary["filename"], summary)
                return Artifact(key, data, summary, setup, state)

        if operation == "supports":
            if not revision or (job.expected is None and not selected["supports"]):
                return {"supports": None}
            names = selected["parts"]
            title = job.design.title if not names else names[0] if len(names) == 1 else f"Plate {selected['plate']}"
            if key not in self._compared:
                try:
                    found = supports.compare(run(False).result, run(True).result, title)
                except MakerError:
                    current()  # ended by somebody, or for an older shape: that says nothing about the slicer
                    found = None
                if len(self._compared) >= 32:
                    del self._compared[next(iter(self._compared))]
                self._compared[key] = found
            return {"supports": self._compared[key], "plate": selected["plate"],
                    "slicer": details["slicer"], "use": details["use"], "material": material}
        return run(given.get("supports", selected["supports"]))


def _add_plate(items: list[Artifact], item: Artifact) -> None:
    items.append(item)
    check_size(items)
    if any(item.result.get(key) != items[0].result.get(key) for key in ("version", "profile")):
        raise MakerError(409, "slicing_changed", "The exported slicer version or profile changed. Slice again.")


def _review_state(design: Design, version: Version, chosen: printer.Printer | None) -> str:
    details, geometry = _state(design, version, True)
    return json.dumps([details, geometry.hex(), chosen], sort_keys=True)


def _state(design: Design, version: Version, geometry: bool) -> tuple[str, bytes]:
    if design.unsaved.get(str(version.number)):
        raise MakerError(409, "design_changed", "Save the changes before slicing.")
    details = [design.filament, design.dressed, design.title, design.archived, version.parts, version.bent, version.damaged_parts]
    return json.dumps(details, sort_keys=True), hashlib.sha256(version.stl).digest() if geometry else b""


def _validate(given: dict[str, Any], operation: str) -> None:
    allowed = {"slicer", "printer", "design", "number", "background", "material", "use", "process", "plate",
               "colour", "filament_profile", "plate_type", "supports", "brim", "intent", "nozzle", "confirm_cli"}
    if operation == "advice" and given.get("advice_provider") in (*CLI_PROVIDERS, OURS, "api-key"):
        allowed.add("advice_provider")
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
