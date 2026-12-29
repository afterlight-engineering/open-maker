"""Read the selected slicer presets and flatten them into temporary CLI settings."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeGuard

from ...engine.errors import MakerError
from ...paths import stays, within
from ...printers.slicers import _read

if TYPE_CHECKING:
    from ..sockets import Use

USES = {
    "looks": {"layer_height": "0.12", "wall_loops": "2"},
    "every_day": {"layer_height": "0.2", "wall_loops": "2", "sparse_infill_density": "15%"},
    "strong": {"layer_height": "0.2", "wall_loops": "4", "sparse_infill_density": "40%"},
}
_BAMBU_PLATES = {"1": "Cool Plate", "2": "Engineering Plate", "3": "High Temp Plate", "4": "Textured PEI Plate", "5": "Supertack Plate", "6": "3D Effect Plate"}
_ORCA_PLATES = {**_BAMBU_PLATES, "5": "Textured Cool Plate", "6": "Supertack Plate"}
_LOCAL = re.compile(r"password|access_code|api_key|print_?host|host_(?:type|user|key)|token|serial_number|certificate|post_process", re.I)
_NOZZLE = re.compile(r"\s+\d+(?:\.\d+)? nozzle$", re.I)


def _missing() -> MakerError:
    return MakerError(422, "slicing_presets_missing", "Choose a matching printer, filament and process in your slicer, then try again.")


def _name(value: Any) -> TypeGuard[str]:
    return isinstance(value, str) and 0 < len(value) <= 160 and not value.startswith(".") and not set(value) & set('/\\:"*?<>|') and stays(value)


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9+]", "", name.lower())


@dataclass(frozen=True)
class Presets:
    machine: dict[str, Any]
    process: dict[str, Any]
    filaments: tuple[dict[str, Any], ...]
    models: tuple[dict[str, str], ...] = ()
    bundles: tuple[Path, ...] = ()


NOZZLE = re.compile(r"\b(\d+(?:\.\d+)?)\s+nozzle$", re.I)


def _sizes(value: Any) -> list[float]:
    found: list[float] = []
    for one in value if isinstance(value, list) else [value]:
        if isinstance(one, str) and re.fullmatch(r"\d*\.?\d+", one):
            one = float(one)
        if isinstance(one, (int, float)) and not isinstance(one, bool) and 0 < one <= 10:
            found.append(float(one))
    return found


def nozzle(presets: Presets) -> list[float]:
    machine = presets.machine
    if sizes := _sizes(machine.get("nozzle_diameter")):
        return sizes
    found = NOZZLE.search(str(machine.get("name", "")))  # OrcaSlicer may keep the inherited data packed
    return _sizes(found[1]) if found else []


def compatible(presets: Presets, preset: dict[str, str]) -> bool:
    nozzles = nozzle(presets)
    if not nozzles:
        return False
    minimum = max(_sizes(presets.machine.get("min_layer_height")), default=0)
    maximum = min(_sizes(presets.machine.get("max_layer_height")), default=min(nozzles) * 0.8)
    return minimum <= float(preset["layer_height"]) <= maximum


class Profiles:
    def __init__(self, home: Path, bundled: Path) -> None:
        self.home = home
        self.roots = (*sorted((home / "user").glob("*")), *sorted((home / "system").glob("*")), *sorted(bundled.glob("*")))
        self.packed = {file.name: within(root, file.name) for root in (bundled, home / "system") for file in root.glob("*.opc") if file.is_file()} if home.name == "OrcaSlicer" else {}

    def _files(self, kind: str, name: str) -> Iterator[tuple[Path, Path]]:
        for root in self.roots:
            folder = root / kind
            yield root.parent, folder / f"{name}.json"
            if kind == "filament":
                yield root.parent, folder / "base" / f"{name}.json"

    def _page(self, kind: str, name: Any) -> dict[str, Any]:
        if not _name(name):
            raise _missing()
        for root, path in self._files(kind, name):
            if path.is_file():
                return _read(within(root, path.relative_to(root).as_posix()))
        return {}

    def flatten(self, kind: str, name: str) -> dict[str, Any]:
        pages: list[dict[str, Any]] = []
        seen: set[str] = set()
        current: Any = name
        parent = None
        while current:
            if not _name(current) or current in seen or len(seen) >= 24:
                raise _missing()
            seen.add(current)
            page = self._page(kind, current)
            if not page:
                if not self.packed:
                    raise _missing()
                parent = current
                break
            pages.append(page)
            current = page.get("inherits")
        merged = {key: value for page in reversed(pages) for key, value in page.items() if key != "inherits" and not _LOCAL.search(key)}
        if parent:
            return {**merged, "name": name, "type": kind, "from": "User", "inherits": parent, "instantiation": "true", "version": "02.05.00.00"}
        return {**merged, "name": name, "type": kind, "from": "system", "instantiation": "true"}

    def selected(self, printer: str, use: Use | None, supports: bool, brim: bool) -> Presets:
        preferences = _read(self.home / f"{self.home.name}.conf")
        saved = preferences.get("presets")
        if not isinstance(saved, dict):
            raise _missing()
        machine, process = saved.get("machine"), saved.get("process")
        filaments = saved.get("filaments")
        if self.home.name == "OrcaSlicer" and not filaments:
            numbered = [saved[key] for key in sorted(saved) if re.fullmatch(r"filament_[0-9]{2}", key)]
            filaments = [saved.get("filament"), *numbered]
        if not _name(machine) or not _name(process) or not isinstance(filaments, list) or not 0 < len(filaments) <= 16:
            raise _missing()
        machine_config = self.flatten("machine", machine)
        model = machine_config.get("printer_model") or _NOZZLE.sub("", machine_config.get("inherits", machine))
        if printer and (not isinstance(model, str) or _plain(printer) != _plain(model)):
            raise MakerError(422, "slicing_wrong_printer", "Choose the same printer in Open Maker and your slicer, then try again.")
        process_config = self.flatten("process", process)
        app = preferences.get("app")
        bed = saved.get("curr_bed_type") or (app.get("curr_bed_type") if isinstance(app, dict) else None)
        plates = _ORCA_PLATES if self.home.name == "OrcaSlicer" else _BAMBU_PLATES
        if isinstance(bed, str) and bed in plates:
            process_config["curr_bed_type"] = plates[bed]
        filament_configs = tuple(self.flatten("filament", name) for name in filaments if _name(name))
        if len(filament_configs) != len(filaments):
            raise _missing()
        for config in (process_config, *filament_configs):
            printers = config.get("compatible_printers")
            if isinstance(printers, list) and printers and machine not in printers:
                raise _missing()
        if use is not None and not compatible(Presets(machine_config, process_config, filament_configs), USES[use]):
            raise MakerError(422, "slicing_incompatible", "Choose a layer height that fits this nozzle, or use the slicer's own profile.")
        process_config.update(USES[use] if use is not None else {}, enable_support="1" if supports else "0", support_type="tree(auto)", brim_type="outer_only" if brim else "no_brim", post_process=[])
        if brim and str(process_config.get("brim_width") or "0") in ("0", "0.0"):
            process_config["brim_width"] = "5"
        if any(preset.get("inherits") for preset in (machine_config, process_config, *filament_configs)):
            entries = preferences.get("models")
            models = tuple(self._models(entries)) if isinstance(entries, list) else ()
            if not models:
                raise _missing()
            vendors = {one["vendor"] for one in models} | {"OrcaFilamentLibrary"}
            bundles = tuple(self.packed[name] for vendor in sorted(vendors) if (name := f"{vendor}.opc") in self.packed)
            if not bundles or sum(file.stat().st_size for file in bundles) > 128 * 1024 * 1024:
                raise _missing()
            return Presets(machine_config, process_config, filament_configs, models, bundles)
        return Presets(machine_config, process_config, filament_configs)

    @staticmethod
    def _models(entries: list[Any]) -> Iterator[dict[str, str]]:
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            vendor, model, nozzle = (entry.get(key) for key in ("vendor", "model", "nozzle_diameter"))
            if _name(vendor) and _name(model) and isinstance(nozzle, str) and re.fullmatch(r"[0-9.; ]{1,80}", nozzle):
                yield {"vendor": vendor, "model": model, "nozzle_diameter": nozzle}
