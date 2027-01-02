"""Read each installed slicer's factory models and resolve their own presets.

The public list contains measurements and names only. Keep inheritance within a
vendor: several vendors have a different preset called fdm_machine_common.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ...designs import is_link
from ...engine.errors import MakerError
from ...paths import within
from ...printers.printer import LARGEST, SMALLEST
from ...printers.slicers import _bounds, _number, _read, _size
from . import mac, orca_cache
from .settings import _LOCAL, PLATE_FIELDS, Presets, _missing, _name, _sizes

if TYPE_CHECKING:
    from .bambu import InstalledSlicer

Page = dict[str, Any]
Pages = dict[str, Page]
_KINDS = ("machine", "process", "filament")


def _json(file: Path) -> dict[str, list[Page]]:
    if is_link(file.with_suffix("")):
        return {}
    manifest = _read(file)
    result: dict[str, list[Page]] = {}
    for kind in ("machine_model", *_KINDS):
        entries = manifest.get(kind + "_list")
        if not isinstance(entries, list):
            continue
        pages: list[Page] = []
        for entry in entries:
            if not isinstance(entry, dict) or not _name(entry.get("name")):
                continue
            path = entry.get("sub_path")
            if not isinstance(path, str) or not path.endswith(".json"):
                continue
            try:
                page = _read(within(file.with_suffix(""), path))
            except MakerError:
                continue
            if page.get("name") == entry["name"] and (page.get("type") == kind or "type" not in page and page.get("instantiation") == "false"):
                pages.append({key: value for key, value in page.items() if not _LOCAL.search(key)})
        result["model" if kind == "machine_model" else kind] = pages
    return result


def _flatten(pages: list[Page], shared: Pages | None = None, *, templates: bool = False) -> Pages:
    def label(value: Any) -> bool:
        # Packed presets are dictionary keys only. Dremel names its processes .20mm, .10mm, etc.
        return _name(value) or (isinstance(value, str) and value.startswith(".") and value[1:2].isdigit() and _name(value[1:]))

    raw = {page["name"]: page for page in pages if label(page.get("name"))}
    done: Pages = {}

    def resolve(name: str, depth: int = 0) -> Page:
        if name in done:
            return done[name]
        if shared and name not in raw and name in shared:
            return shared[name]
        if depth > 24 or name not in raw:
            raise ValueError
        page = raw[name]
        result: Page = {}
        parent = page.get("inherits")
        if parent:
            if not label(parent):
                raise ValueError
            result.update(resolve(parent, depth + 1))
        includes = page.get("includes", page.get("include", []))
        if isinstance(includes, list):
            for entry in includes:
                if label(entry):
                    result.update(resolve(entry, depth + 1))
        result.update(page)
        for key in ("inherits", "includes", "include"):
            result.pop(key, None)
        done[name] = result
        return result

    usable: Pages = {}
    for name, page in raw.items():
        if not templates and page.get("instantiation") in ("false", False):
            continue
        try:
            usable[name] = resolve(name)
        except ValueError:
            continue
    return usable


def _names(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.split(";")
    return [item for item in value if _name(item)] if isinstance(value, list) else []


def _fits(page: Page, machine: str) -> bool:
    allowed = page.get("compatible_printers")
    return not allowed or isinstance(allowed, list) and machine in allowed


@dataclass
class Model:
    row: Page
    vendor: Path
    machine: Page
    processes: Pages
    filaments: Pages
    materials: list[str]
    alternatives: dict[float, Model] = field(default_factory=dict)

    def process(self) -> Page:
        if self.row.get("unavailable"):
            raise _missing()
        machine = self.machine["name"]
        default = self.machine.get("default_print_profile")
        process = self.processes.get(default) if isinstance(default, str) else None
        if not process or not _fits(process, machine):
            # Some vendors rename a default without updating the machine that references it.
            # Only consider processes that explicitly list this exact machine and nozzle.
            options = [(abs(height - 0.2), page) for page in self.processes.values()
                       if machine in _names(page.get("compatible_printers")) for height in _sizes(page.get("layer_height"))]
            process = min(options, key=lambda item: item[0])[1] if options else None
        if not process:
            raise _missing()
        return process

    def presets(self, material: str) -> Presets:
        process = self.process()
        filaments = tuple(page for page in self.compatible_filaments()
                          if not material or _names(page.get("filament_type")) == [material])
        if not filaments:
            raise _missing()
        return self._selected(process, filaments)

    def compatible_filaments(self) -> list[Page]:
        """Preserve the slicer's defaults first. A vendor can contain many unrelated machines."""
        machine = self.machine["name"]
        choices = _names(self.machine.get("default_filament_profile")) + self.materials
        available = []
        for name in dict.fromkeys((*choices, *self.filaments)):
            page = self.filaments.get(name)
            if not page or not _fits(page, machine) or len(_names(page.get("filament_type"))) != 1:
                continue
            if name in choices or machine in _names(page.get("compatible_printers")):
                available.append(self._config("filament", page))
        return available

    def _config(self, kind: str, page: Page) -> Page:
        if self.vendor.suffix == ".json":
            return {**page, "from": "system", "instantiation": "true"}
        # Orca loads the complete original preset itself in a private datadir.
        kept = {k: page[k] for k in ("nozzle_diameter", "min_layer_height", "max_layer_height", "filament_type", "filament_vendor", *PLATE_FIELDS) if k in page}
        return {**kept, "type": kind, "from": "User", "instantiation": "true", "name": page["name"], "inherits": page["name"]}

    def _selected(self, process: Page, filaments: tuple[Page, ...]) -> Presets:
        models: tuple[dict[str, str], ...] = ()
        bundles: tuple[Path, ...] = ()
        if self.vendor.suffix == ".opc":
            models = ({"vendor": self.vendor.stem, "model": self.row["name"], "nozzle_diameter": str(self.row["nozzles"][0])},)
            library = self.vendor.with_name("OrcaFilamentLibrary.opc")
            bundles = (self.vendor, library) if library.is_file() and not is_link(library) else (self.vendor,)
        return Presets(self._config("machine", self.machine), self._config("process", process), filaments, models, bundles)


def _shared_reach(machine: Page) -> tuple[float, float, float, float, float] | None:
    """A single spool may use either nozzle. Keep the bed origin and reserve the edges outside their overlap."""
    areas = machine.get("extruder_printable_area")
    heights = machine.get("extruder_printable_height")
    if len(_sizes(machine.get("nozzle_diameter"))) == 1:
        if areas:
            raise _missing()
        return None
    if not isinstance(areas, list) or len(areas) != 2 or not isinstance(heights, list) or len(heights) != 2:
        raise _missing()
    bed = _bounds(machine.get("printable_area"))
    if not bed:
        raise _missing()
    left, right, front, back = bed
    top = float(LARGEST)
    for area, height in zip(areas, heights, strict=True):
        bounds = _bounds(area.split(",")) if isinstance(area, str) else None
        z = _number(height)
        if not bounds or z is None or not SMALLEST <= z <= LARGEST:
            raise _missing()
        left, right = max(left, bounds[0]), min(right, bounds[1])
        front, back = max(front, bounds[2]), min(back, bounds[3])
        top = min(top, z)
    if left >= right or front >= back:
        raise _missing()
    return left, right, front, back, top


def exclusions(machine: Page) -> list[tuple[float, float, float, float]]:
    """The slicers describe each reserved rectangle with four corners."""
    points = machine.get("bed_exclude_area", [])
    if points == ["0x0"]:  # A single point is the factory placeholder for no reserved area.
        points = []
    if not isinstance(points, list) or len(points) % 4:
        raise _missing()
    result = []
    for start in range(0, len(points), 4):
        bounds = _bounds(points[start:start + 4])
        if not bounds:
            raise _missing()
        left, right, bottom, top = bounds
        result.append((left, bottom, right, top))
    if reach := _shared_reach(machine):
        left, right, front, back, _ = reach
        bounds = _bounds(machine["printable_area"])
        if not bounds:
            raise _missing()
        _, width, _, depth = bounds
        for zone in [(0, 0, left, depth), (right, 0, width, depth), (0, 0, width, front), (0, back, width, depth)]:
            if zone[2] > zone[0] and zone[3] > zone[1]:
                result.append(zone)
    return result


def _surface(machine: Page) -> Page:
    bounds = _bounds(machine.get("printable_area"))
    if not bounds or bounds[0] or bounds[2]:
        return {}
    size = _size({key: machine.get(key) for key in ("printable_area", "printable_height")})
    if not size or not all(SMALLEST <= edge <= LARGEST for edge in size):
        return {}
    try:
        if reach := _shared_reach(machine):
            size[2] = min(size[2], reach[4])
        exclusions(machine)
    except MakerError:
        return {}
    return {"size": size}


def _models(file: Path, data: dict[str, list[Page]], engine: str, library: Pages) -> dict[str, Model]:
    machines = _flatten(data.get("machine", []))
    processes = _flatten(data.get("process", []))
    filaments = _flatten(data.get("filament", []), library)
    if library:
        filaments = {**{key: p for key, p in library.items() if p.get("instantiation") == "true"}, **filaments}
    variants: dict[str, dict[float, Page]] = {}
    for machine in machines.values():
        name = machine.get("printer_model")
        diameters = machine.get("nozzle_diameter")
        sizes = _sizes(diameters)
        count = len(diameters) if isinstance(diameters, list) else 1
        if _name(name):
            options = variants.setdefault(name, {})
            if len(sizes) == count and count in (1, 2) and len(set(sizes)) == 1:
                options.setdefault(sizes[0], machine)
    found = {}
    for model in data.get("model", []):
        name = model.get("name")
        if not _name(name):
            continue
        options = variants.get(name, {})
        nozzles = sorted(options, key=lambda n: (n != 0.4, n))
        maker = "Bambu Lab" if file.stem == "BBL" else file.stem
        row: Page = {"name": name, "maker": maker, "kind": "filament", "slicer": engine}
        materials = _names(model.get("default_materials"))
        reason = "Unsupported nozzle setup" if name in variants else "No machine profile"
        default: Model | None = None
        for diameter in nozzles:
            machine = options[diameter]
            shape = _surface(machine)
            if not shape:
                reason = "Unsupported bed layout"
                continue
            entry = Model(dict(row, **shape, nozzles=[diameter]), file, machine, processes, filaments, materials)
            try:
                entry.presets("")
            except MakerError:
                reason = "No compatible process or filament"
                continue
            if default is None:
                default = entry
            elif entry.row["size"] == default.row["size"]:
                # A nozzle change must not silently change the saved build volume.
                default.alternatives[diameter] = entry
                default.row["nozzles"].append(diameter)
        found[name] = default or Model(dict(row, unavailable=True, reason=reason, nozzles=[], size=[]),
                                       file, {}, processes, filaments, materials)
    return found


@lru_cache(maxsize=4)
def _load(engine: str, files: tuple[tuple[Path, int], ...], executable: Path | None) -> dict[str, Model]:
    # Verify before reading a new catalogue. Reuse the verified data for repeated
    # lookups. Probing and launching the app still have their own fresh checks.
    if executable is not None:
        mac.verify(engine, executable)
    models: dict[str, Model] = {}
    library: Pages = {}
    for file, _ in files:
        try:
            data = orca_cache.read(file) if file.suffix == ".opc" else _json(file)
            if file.stem == "OrcaFilamentLibrary":
                library = _flatten(data.get("filament", []), templates=True)
            else:
                models.update(_models(file, data, engine, library))
        except (OSError, ValueError, MakerError):
            continue
    return models


_loading = {name: threading.Lock() for name in ("OrcaSlicer", "Bambu Studio")}  # the first read takes long, and one is enough for everybody
_looked = threading.local()


@contextmanager
def once() -> Iterator[None]:
    """One piece of work asks for the same profiles again and again. Until it ends, or says :func:`again`, they are looked for a single time."""

    before = getattr(_looked, "found", None)
    _looked.found = {}
    try:
        yield
    finally:
        _looked.found = before


def again() -> None:
    """Somebody may have changed them meanwhile."""

    if getattr(_looked, "found", None) is not None:
        _looked.found = {}


def _stamps(folder: str | Path) -> Iterator[tuple[str, int]]:
    """Each page and when it was written. A listing brings that along, so none of some thousand files is opened for it."""

    with os.scandir(folder) as inside:
        for one in inside:
            if one.is_symlink() or one.is_junction():
                continue
            if one.is_dir(follow_symlinks=False):
                yield from _stamps(one.path)
            elif one.name.lower().endswith(".json"):
                yield one.path, one.stat(follow_symlinks=False).st_mtime_ns


def index(engine: str, root: Path, executable: Path | None = None) -> dict[str, Model]:
    held = getattr(_looked, "found", None)
    if held is not None and (engine, root, executable) in held:
        return held[engine, root, executable]
    found = _index(engine, root, executable)
    if held is not None:
        held[engine, root, executable] = found
    return found


def _index(engine: str, root: Path, executable: Path | None) -> dict[str, Model]:
    files: dict[str, tuple[Path, int]] = {}
    if is_link(root):
        return {}
    for pattern in (("*.json", "*.opc") if engine == "OrcaSlicer" else ("*.json",)):
        for file in root.glob(pattern):
            if _name(file.stem) and not is_link(file) and file.is_file():
                stamp = file.stat().st_mtime_ns
                if file.suffix == ".json" and (folder := file.with_suffix("")).is_dir() and not is_link(folder):
                    stamp = hash((stamp, tuple(sorted(_stamps(folder)))))
                files[file.stem] = (file, stamp)
    order = sorted(files, key=lambda key: (key != "OrcaFilamentLibrary", key != "BBL", key.casefold()))
    with _loading.setdefault(engine, threading.Lock()):
        return _load(engine, tuple(files[key] for key in order), executable)


def installed(engine: InstalledSlicer) -> dict[str, Model]:
    return index(engine.name, engine.profiles, Path(engine.command[0]) if engine.mac_bundle else None)


def rows(engine: InstalledSlicer) -> list[Page]:
    return [entry.row.copy() for entry in installed(engine).values()]
