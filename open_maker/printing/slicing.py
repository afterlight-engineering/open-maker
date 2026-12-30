"""Native slices, one job per physical plate, using the design's print orientation."""

from __future__ import annotations

import hashlib
import secrets
import tempfile
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from .. import files
from ..designs import Design, Version
from ..engine.errors import MakerError
from ..engine.geometry import binary_stl
from ..engine.stl import read_stl_bytes
from ..parts import bed, named, save
from ..parts import turn as parts
from ..printers import printer
from ..printers.fit import fit
from . import advice, resin_checks, supports
from .jobs import SliceJobs, Source
from .slicers import bambu, placement, resin
from .slicers.settings import USES, Presets
from .sockets import Use

if TYPE_CHECKING:
    from ..parts.named import Part
    from ..server import Maker


@dataclass(frozen=True)
class Selection:
    name: str
    image: str
    use: str
    fingerprint: str = ""


@dataclass(frozen=True)
class Plate:
    number: int
    pieces: tuple[Part, ...]


def plates(pieces: tuple[Part, ...], room: printer.Room) -> list[Plate]:
    if not pieces:
        return [Plate(1, ())]
    layout = bed.laid(pieces, room.size)
    if layout.too_large:
        raise MakerError(422, "too_large", "Some parts do not fit on this printer. Check their sizes before slicing.")
    return [Plate(i + 1, tuple(part for part, (_, _, place) in zip(pieces, layout.parts, strict=True) if place.bed == i))
            for i in range(layout.beds)]


def _preset(slicer: bambu.InstalledSlicer, name: str, use: str, support: bool, brim: bool) -> Presets:
    return slicer.presets(name, cast(Use, use) if use in USES else None, support, brim)


class Slicing:
    def __init__(self, maker: Maker) -> None:
        self.maker = maker
        self.jobs = SliceJobs()
        self.running = bambu.Running(maker.settings.mark_key())
        self._goo: tuple[str, str, int, bytes, bytes] | None = None
        self._answers: dict[bytes, str] = {}
        self._last: dict[tuple[str, int, printer.Room, int], Selection] = {}

    def close(self) -> None:
        self.jobs.close()
        self.running.close()
        self._goo = None

    def request(self, given: dict[str, Any], *, cost: bool = False, prepare: bool = False) -> dict[str, Any]:
        if type(given.get("background", False)) is not bool:
            raise MakerError(422, "slicing_settings", "Choose whether to wait for the slice.")
        design = self.maker.designs.open(given.get("design"))
        version = self.maker.designs.version(design, given.get("number"))
        chosen = printer.chosen(self.maker.settings, design)
        if cost and (not chosen or not chosen.get("name") or chosen.get("kind") == "resin"):
            return {"supports": None}
        if chosen and chosen.get("kind") == "resin":
            if (prepare and not given.get("panel")) or given.get("slicer", resin.NAME) != resin.NAME:
                raise MakerError(422, "slicing_needs_filament", "Use PrusaSlicer and UVtools to export a resin plate.")
            if chosen["name"] not in resin.PIXELS:
                raise MakerError(422, "resin_printer", "Choose the Saturn 4 Ultra by name, including 12K or 16K.")
            plate = given.get("plate")
            if (plate is not None and (type(plate) is not int or plate < 1)) or given.get("appimage"):
                raise MakerError(422, "slicing_settings", "Choose an installed resin slicer and a valid plate.")
            resin_source = Source(self.maker, design, version, chosen)
            resin_token = self.maker.printing.begin_native(given.get("panel"), resin_source, saturn=chosen["name"]) if prepare else None

            def resin_work() -> dict[str, Any]:
                if resin_token:
                    self.maker.printing.check_native(resin_token)
                resin_source.check()
                result = self._resin(design, version, chosen, plate)
                if not resin_token:
                    return result
                url = result["download"]
                return {"job": self.maker.printing.resin_job(resin_token, {**result, "design": design.id, "number": version.number},
                                                             lambda: self.download(url))}

            return self.jobs.submit(resin_work, given.get("background") is True)
        if not chosen or not chosen.get("name"):
            raise MakerError(422, "no_printer_chosen", "Choose your printer by name in My workshop before slicing.")
        name, use, image = given.get("slicer", "" if cost else None), given.get("use", "" if cost else "auto"), given.get("appimage", "")
        intent = given.get("intent", "")
        plate = given.get("plate")
        if (not isinstance(name, str) or (not name and not cost) or not isinstance(use, str)
                or (use not in (*USES, "auto", "profile") and not (cost and use == ""))
                or not isinstance(image, str) or len(image) > 2048 or (image and not name)
                or not isinstance(intent, str) or len(intent) > 600 or (plate is not None and (type(plate) is not int or plate < 1))):
            raise MakerError(422, "slicing_settings", "Choose a slicer, plate and how you want the part to print.")
        selection = Selection(name, image, use)
        source = Source(self.maker, design, version, chosen)
        token = self.maker.printing.begin_native(given.get("panel"), source) if prepare else None

        def work() -> dict[str, Any]:
            if token:
                self.maker.printing.check_native(token)
            if printer.chosen(self.maker.settings, design) != chosen:
                raise MakerError(409, "printer_changed", "The chosen printer changed. Slice again.")
            room = printer.room(chosen)
            pieces = parts.printable_parts(self.maker.designs, design, version)
            if version.parts and not pieces:
                raise MakerError(422, "bad_parts", "This design's parts could not be read. Save a new version before slicing.")
            if not pieces and not fit(np.asarray(self.maker.designs.triangles(design, version)), room.size).goes:
                if cost:
                    return {"supports": None}
                raise MakerError(422, "too_large", "This design does not fit on the chosen printer.")
            beds = plates(pieces, room)
            if plate and plate > len(beds) or token and len(beds) > 1 and not plate:
                raise MakerError(422, "choose_plate", f"Choose one of the {len(beds)} plates to print.")
            selected = [beds[plate - 1]] if plate else beds
            if cost:
                return self._costs(design, version, chosen["name"], room, selected, selection, intent)
            slicer = bambu.available(name, image)
            if slicer is None:
                raise bambu.missing()
            results = [self._one(design, version, chosen["name"], room, one, selection, slicer, intent, token) for one in selected]
            if len(results) == 1:
                return results[0]
            return {"plates": results, "seconds": sum(row["seconds"] for row in results),
                    "grams": float(sum(Decimal(str(row["grams"])) for row in results)),
                    "layers": sum(row["layers"] for row in results),
                    "warnings": sorted({warning for row in results for warning in row["warnings"]})}

        def checked() -> dict[str, Any]:
            source.check()
            result = work()
            if not token:  # The print panel checks its source before accepting a job.
                source.check()
            return result

        return self.jobs.submit(checked, given.get("background") is True)

    def _resin(self, design: Design, version: Version, chosen: printer.Printer, plate: int | None) -> dict[str, Any]:
        room = printer.room(chosen)
        if self.maker.room(design) != room:
            raise MakerError(409, "printer_changed", "The printer changed. Slice again.")
        designs = self.maker.designs
        raw = version.stl
        key = resin_checks.identity(version, room, raw)
        try:
            mesh = read_stl_bytes(raw)[1]
        except ValueError:
            raise MakerError(422, "bad_mesh", "The saved mesh could not be read.") from None
        pieces = named.of(version.posed, mesh) if version.parts else (named.Part(design.title, mesh),)
        if not pieces:
            raise MakerError(422, "bad_parts", "The saved parts do not match the mesh.")
        layout = bed.laid(pieces, room.size)
        if layout.too_large:
            raise MakerError(422, "too_large", "Some parts do not fit on this resin printer.")
        if (plate is None and layout.beds > 1) or (plate and plate > layout.beds):
            raise MakerError(422, "choose_plate", f"Choose one of the {layout.beds} plates.")
        number = plate or 1
        model, names = [], []
        for name, triangles, place in layout.parts:
            if place.bed == number - 1:
                names.append(name)
                model.extend(tuple((x + place.x, y + place.y, z) for x, y, z in face) for face in triangles)
        previous = designs.resin_checks
        reports = dict(previous.plates) if previous.key == key else {}
        reports.pop(number, None)
        designs.resin_checks = resin_checks.Reports(key, layout.beds, reports)
        self._goo = None
        content, layers, rows = resin.slice_plate(binary_stl(model), chosen["name"], self.running)
        current = designs.version(designs.open(design.id), version.number)
        if self.maker.room(design) != room or resin_checks.identity(current, room) != key:
            raise MakerError(409, "slice_changed", "The printer or design changed. Slice again.")
        designs.resin_checks = resin_checks.Reports(key, layout.beds, {**reports, number: rows})
        url = f"/api/slicing/resin/{secrets.token_hex(16)}.goo"
        self._goo = url, design.id, version.number, key, content
        return {"printer": chosen["name"], "slicer": resin.NAME, "plate": number, "plates_total": layout.beds,
                "parts": names, "layers": layers, "layer_mm": resin_checks.LAYER_MM, "supports": True, "rows": rows,
                "download": url, "warnings": ["Trial exposure settings. Check the file against your resin and printer before printing."]}

    def download(self, path: str) -> bytes:
        saved = self._goo
        if saved and saved[0] == path:
            _, design_id, number, key, content = saved
            design = self.maker.designs.open(design_id)
            version = self.maker.designs.version(design, number)
            if resin_checks.identity(version, self.maker.room(design)) == key:
                return content
        raise MakerError(404, "resin_expired", "Slice this resin plate again to download it.")

    def _model(self, design: Design, version: Version, room: printer.Room, plate: Plate) -> tuple[bytes, bool, bool]:
        if not plate.pieces:
            mesh = self.maker.designs.triangles(design, version)
            return files.three_mf(mesh, design.title, design.filament), *placement.options(mesh)
        decisions = [placement.options(bed.lying(part)) for part in plate.pieces]
        model = save.three_mf(plate.pieces, design.title, room.size, design.filament, design.dressed)
        return model, any(support for support, _ in decisions), any(brim for _, brim in decisions)

    def _plan(self, design: Design, version: Version, name: str, room: printer.Room, plate: Plate, intent: str,
              presets: Presets, model: bytes) -> tuple[str, str, Presets]:
        choices = advice.choices(presets)
        if not intent.strip():
            intent = advice.goal(self.maker.designs, design, version)
        rows = parts.rows(self.maker.designs, design, version, room)
        prompt = advice.prompt(design, version, name, presets, choices, intent, rows, [part.name for part in plate.pieces])
        selected = self.maker.ais.for_a_turn()
        ai, how = selected
        key = hashlib.sha256(repr((ai.id, how, prompt, hashlib.sha256(model).digest())).encode()).digest()
        if key in self._answers:
            return advice.recommendation(self._answers[key], choices, presets)
        scratch = Design(secrets.token_urlsafe(12), self.maker.settings.folder / "advice", "", "")
        turn = advice.AdviceTurn(self.maker.engine, self.maker.designs, scratch, self.maker.plugins, prompt, watched=False)
        answer = self.maker.ais.advise(turn, selected)
        plan = advice.recommendation(answer, choices, presets)
        if len(self._answers) >= 32:
            del self._answers[next(iter(self._answers))]
        self._answers[key] = answer
        return plan

    def _one(self, design: Design, version: Version, name: str, room: printer.Room, plate: Plate, selection: Selection,
             slicer: bambu.InstalledSlicer, intent: str, token: str | None) -> dict[str, Any]:
        model, support, brim = self._model(design, version, room, plate)
        use, reason = selection.use, ""
        presets = _preset(slicer, name, use, support, brim)
        if use == "auto":
            use, reason, presets = self._plan(design, version, name, room, plate, intent, presets, model)
        details = {"plate": plate.number, "parts": [part.name for part in plate.pieces], "slicer": slicer.name,
                   "supports": support, "brim": brim, "plan": {"source": "ai" if selection.use == "auto" else "manual",
                                                             "use": use, "reason": reason, "settings": advice.settings(presets)}}
        fingerprint = slicer.fingerprint(model, presets)
        if token:
            self.maker.printing.check_native(token)
            folder = tempfile.TemporaryDirectory(prefix="maker-print-")
            try:
                file, measured = slicer.prepare(model, Path(folder.name), presets, self.running)
                if self.maker.room(design) != room:
                    raise MakerError(409, "printer_changed", "The chosen printer changed. Slice again.")
                job = self.maker.printing.prepared(token, folder, file, {**measured, **details, "design": design.id,
                                                                        "number": version.number, "printer": name})
            except BaseException:
                folder.cleanup()
                raise
            result = {"job": job}
        else:
            result = {**slicer.measure(model, version.folder, presets, self.running), **details}
        if len(self._last) >= 32:
            del self._last[next(iter(self._last))]
        self._last[design.id, version.number, room, plate.number] = Selection(slicer.name, selection.image, use, fingerprint)
        return result

    def _costs(self, design: Design, version: Version, name: str, room: printer.Room, beds: list[Plate],
               selection: Selection, intent: str) -> dict[str, Any]:
        rows = parts.rows(self.maker.designs, design, version, room)
        warnings = {row["id"] for row in rows if row["status"] == "look"}
        costs: list[dict[str, Any]] = []
        for plate in beds:
            pending = [(part["name"], f"hangs-{at}") for at, part in enumerate(version.parts, 1)
                       if f"hangs-{at}" in warnings and any(one.name == part["name"] for one in plate.pieces)]
            if not plate.pieces and "hangs" in warnings:
                pending = [(design.title, "hangs")]
            if not pending:
                continue
            last = self._last.get((design.id, version.number, room, plate.number))
            chosen = selection.name or (last.name if last else "")
            image = selection.image or (last.image if last and not selection.name else "")
            use = selection.use or (last.use if last and chosen == last.name else "every_day")
            model, support, brim = self._model(design, version, room, plate)
            same_plan = last if last and (chosen, image, use) == (last.name, last.image, last.use) else None
            for candidate in ([chosen] if chosen else bambu.SLICERS):
                try:
                    slicer = bambu.available(candidate, image)
                    if slicer is None:
                        continue
                    try:
                        presets = _preset(slicer, name, use, support if same_plan or use == "auto" else False, brim)
                    except MakerError as exc:
                        if exc.code != "slicing_incompatible" or selection.use or same_plan or use != "every_day":
                            raise
                        presets = _preset(slicer, name, "looks", False, brim)
                        use = "looks"
                    if same_plan and slicer.fingerprint(model, presets) != same_plan.fingerprint:
                        continue  # The profile or model changed. Don't show another setup's cost next to this estimate.
                except (MakerError, OSError):
                    continue
                break
            else:
                continue
            if use == "auto":
                use, _, presets = self._plan(design, version, name, room, plate, intent, presets, model)
            if presets.process.get("enable_support") != "0":
                presets = replace(presets, process={**presets.process, "enable_support": "0"})
            for part_name, row_id in pending:
                if len(plate.pieces) > 1:
                    piece = next(part for part in plate.pieces if part.name == part_name)
                    model, _, _ = self._model(design, version, room, Plate(plate.number, (piece,)))
                try:
                    cost = supports.compare(presets, lambda settings, data=model, engine=slicer: engine.measure(data, version.folder, settings, self.running), part_name)
                except (MakerError, OSError):
                    continue
                if cost is not None:
                    costs.append({**cost, "row": row_id, "plate": plate.number, "use": use, "slicer": slicer.name})
        if version.parts:
            return {"supports": None, "parts": costs}
        if not costs:
            return {"supports": None}
        first = costs[0]
        result: dict[str, Any] = {"supports": {key: first[key] for key in ("seconds", "grams", "part")}}
        if selection.use or selection.name or (design.id, version.number, room, 1) in self._last:
            result.update(use=first["use"], slicer=first["slicer"])
        return result
