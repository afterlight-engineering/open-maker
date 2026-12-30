"""Check the file and estimates returned by either kind of slicer."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..engine.geometry import is_number
from ..paths import within
from .sockets import bad_answer

if TYPE_CHECKING:
    from os import stat_result

    from .sockets import Slice

_Stamp = tuple[int, int, int, int]


def _stamp(info: stat_result) -> _Stamp:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def existing(folder: Path) -> set[_Stamp]:
    """Remember files in this private job before the slicer runs, including nested outputs."""

    def unreadable(error: OSError) -> None:
        raise bad_answer() from error

    found: set[_Stamp] = set()
    try:
        for root, folders, files in folder.resolve().walk(on_error=unreadable):
            folders[:] = [name for name in folders if not (root / name).is_junction()]
            for name in files:
                file = root / name
                if not file.is_symlink():
                    found.add(_stamp(file.stat()))
    except (OSError, RuntimeError):
        raise bad_answer() from None
    return found


def text(value: Any, longest: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > longest or not value.isprintable():
        raise bad_answer()
    return value


def _integer(value: Any) -> int:
    if type(value) is not int or not 0 <= value <= 1_000_000_000:
        raise bad_answer()
    return value


def checked(row: dict[str, Any], model: Path, before: set[_Stamp]) -> Slice:
    """The caller supplies a private job folder. A model can never double as its sliced output."""
    folder = model.parent.resolve()
    name = text(row.get("file"), 1024)
    if (returned := Path(name)).is_absolute():
        for parent in (model.parent.absolute(), folder):
            if returned.is_relative_to(parent):
                name = returned.relative_to(parent).as_posix()
                break
        else:
            raise bad_answer()
    try:
        file = within(folder, name)
        if file.suffix.lower() not in (".gcode", ".3mf") or not file.is_file() or file.is_symlink() or file.samefile(model):
            raise bad_answer()
        info = file.stat()
        if not info.st_size or _stamp(info) in before:
            raise bad_answer()
    except (OSError, RuntimeError):
        raise bad_answer() from None
    warnings, grams = row.get("warnings"), row.get("grams")
    if not isinstance(warnings, list) or len(warnings) > 64 or grams is None or not is_number(grams) or not 0 <= grams <= 1e9:
        raise bad_answer()
    seconds, layers = _integer(row.get("seconds")), _integer(row.get("layers"))
    supports = _integer(row.get("supports_seconds"))
    if not layers or supports > seconds:
        raise bad_answer()
    result: Slice = {
        "file": file, "seconds": seconds, "layers": layers, "grams": float(grams),
        "supports_seconds": supports, "warnings": [text(one, 512) for one in warnings],
    }

    if "version" in row:
        result["version"] = text(row["version"])
    if "profile" in row:
        profile = row["profile"]
        if not isinstance(profile, dict):
            raise bad_answer()
        result["profile"] = {key: text(profile[key]) for key in ("printer", "filament", "plate", "nozzle") if key in profile}
    return result
