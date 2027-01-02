"""Run an installed Bambu Studio or OrcaSlicer and read its sliced 3MF."""

from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, TypedDict
from xml.etree import ElementTree

from ...ai import programs
from ...designs import write
from ...engine.errors import MakerError
from ...paths import within
from ...system import end, end_tree
from ...words import understood
from ..jobs import snapshot
from . import catalog, mac, toolpath
from .settings import USES, _missing, compatible, nozzle

if TYPE_CHECKING:
    from .settings import Presets

SLICERS = {
    "OrcaSlicer": ("OrcaSlicer", "orca-slicer"),
    "Bambu Studio": ("BambuStudio", "bambu-studio"),
}
LIMIT = 300
_GCODE_HEADER = 256 * 1024
_XML_LIMIT = 4 * 1024 * 1024
_VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{1,31}\Z")
_VERSION_LIMIT = 65536
_WARNING = re.compile(r"[a-zA-Z0-9_]{1,100}\Z")
_LAYER = re.compile(r"^;\s*total layer(?:s)? (?:number|count)\s*[:=]\s*(\d+)\s*$", re.MULTILINE | re.IGNORECASE)
_TIME = re.compile(r"(?:total estimated time|estimated printing time(?: \(normal mode\))?)\s*[:=]\s*([^;\r\n]+)", re.IGNORECASE)
_GRAMS = re.compile(r"^;\s*(?:total filament weight|filament used)\s*\[g\]\s*[:=]\s*([0-9. ,]+)\s*$", re.MULTILINE | re.IGNORECASE)


class Measures(TypedDict):
    seconds: int
    layers: int
    grams: float
    warnings: list[str]
    version: str


def missing() -> MakerError:
    return MakerError(404, "slicer_missing", "Open Maker couldn't find that slicer. Download the 3MF or install Bambu Studio or OrcaSlicer.")


def _windows_version(program: Path) -> str:
    """The GUI executable can be silent. Keep the leading zeroes used in its sliced 3MF."""
    if sys.platform != "win32":
        return ""
    import ctypes
    import struct

    api = ctypes.WinDLL("version.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    size = api.GetFileVersionInfoSizeW(str(program), None)
    if not 0 < size <= 1024 * 1024:
        return ""
    data = ctypes.create_string_buffer(size)
    if not api.GetFileVersionInfoW(str(program), 0, size, data):
        return ""
    value, length = ctypes.c_void_p(), ctypes.c_uint()

    def query(key: str) -> bool:
        return bool(api.VerQueryValueW(data, key, ctypes.byref(value), ctypes.byref(length)) and value.value)

    if query(r"\VarFileInfo\Translation") and 0 < length.value <= size and length.value % 4 == 0:
        for language, page in struct.iter_unpack("<HH", ctypes.string_at(value, length.value)):
            if query(rf"\StringFileInfo\{language:04x}{page:04x}\FileVersion") and 1 <= length.value <= 33:
                return ctypes.wstring_at(value, length.value).rstrip("\0")
    return ""


def _orca_log_version(log: Path) -> str:
    """Windows OrcaSlicer can report its version only in the startup log."""
    try:
        info = log.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > _VERSION_LIMIT:
            return ""
        with log.open("rb") as source:
            data = source.read(_VERSION_LIMIT + 1)
    except OSError:
        return ""
    if len(data) != info.st_size:
        return ""
    prefix = "cli mode, Current OrcaSlicer Version "
    versions = {line.removeprefix(prefix) for line in data.decode("utf-8", "replace").splitlines() if line.startswith(prefix)}
    if len(versions) != 1:
        return ""
    version = versions.pop()
    return version if len(version) <= 32 and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,4}(?:[-+][0-9A-Za-z.+-]+)?", version) else ""


_versions: dict[tuple[str | int, ...], str] = {}


@dataclass(frozen=True)
class InstalledSlicer:
    name: str
    command: list[str]
    profiles: Path
    mac_bundle: bool = False
    diameter: float | None = None

    def verify(self) -> None:
        if self.mac_bundle:
            mac.verify(self.name, Path(self.command[0]))

    def version(self, running: Running, *, by_starting: bool = False) -> str:
        """Starting it takes seconds, so each program is asked once. What it says in the sliced file is compared with that later."""
        try:
            its = Path(self.command[0]).stat()
            key = (*self.command, its.st_size, its.st_mtime_ns)
        except OSError:  # found by its name alone
            return self._version(running, by_starting)
        if by_starting or self.mac_bundle or key not in _versions:
            _versions[key] = self._version(running, by_starting)
        return _versions[key]

    def _version(self, running: Running, by_starting: bool) -> str:
        program = Path(self.command[0])
        if program.parent.name == "MacOS" and not by_starting:
            if self.mac_bundle:
                mac.verify_metadata(self.name, program)
            try:
                data = plistlib.loads((program.parent.parent / "Info.plist").read_bytes())
                version = data.get("CFBundleShortVersionString") if isinstance(data, dict) else None
                if isinstance(version, str) and _VERSION.fullmatch(version):
                    return version
            except (OSError, ValueError, plistlib.InvalidFileException):
                pass
        self.verify()
        windows_exe = sys.platform == "win32" and program.is_absolute() and program.suffix.lower() == ".exe"
        with tempfile.TemporaryDirectory(prefix="maker-version-") as folder, tempfile.TemporaryFile(dir=folder) as output:
            prefix = mac.sandbox(program, Path(folder)) if self.mac_bundle else []
            args = [*prefix, *self.command, "--datadir", folder]
            log = Path(folder) / "version.log" if windows_exe and self.name == "OrcaSlicer" else None
            if log:
                args.extend(["--debug", "3", "--logfile", str(log)])
            status = running.run([*args, "--help"], Path(folder), output)
            output.seek(0)
            help_text = output.read(_VERSION_LIMIT).decode("utf-8", "replace")
            said = f"{self.name} ended with {status}. {help_text[-500:].strip() or (log.read_text(encoding='utf-8', errors='replace')[-500:] if log and log.is_file() else 'It said nothing.')}"
            brand = r"OrcaSlicer" if self.name == "OrcaSlicer" else r"Bambu ?Studio"
            found = re.search(brand + r"[ -]+(?:version +)?v?([0-9]+(?:\.[0-9]+){1,4}[-+a-z0-9.]*)", help_text, re.I)
            if found and _VERSION.fullmatch(found[1]):
                return found[1]
            if windows_exe and status == 0:  # it says nothing, or on a computer without a graphics card only something about that
                version = (_orca_log_version(log) if log else "") or _windows_version(program)
                if _VERSION.fullmatch(version):
                    return version
        raise MakerError(422, "slicer_version", "Open Maker couldn't read the slicer's version. Check the installed slicer.", traceback=said)

    def model(self, printer: str) -> catalog.Model:
        model = catalog.installed(self).get(printer)
        if not model or model.row.get("unavailable"):
            raise _missing()
        if self.diameter is not None and self.diameter != model.row["nozzles"][0]:
            alternative = model.alternatives.get(self.diameter)
            if alternative is None:
                raise MakerError(422, "slicing_nozzle", "Choose a nozzle available for this printer in the selected slicer.")
            return alternative
        return model

    def presets(self, printer: str, use: str | None, supports: bool, brim: bool, material: str = "") -> Presets:
        presets = self.model(printer).presets(material)
        if use:
            if not compatible(presets, USES[use]):
                raise MakerError(422, "slicing_incompatible", "Choose a layer height that fits this nozzle.")
            presets.process.update(USES[use])
        presets.process.update(enable_support="1" if supports else "0", support_type="tree(auto)",
                               brim_type="outer_only" if brim else "no_brim", print_sequence="by layer", post_process=[])
        if brim:
            presets.process["brim_width"] = "5"
        return presets

    def prepare(self, model: bytes, folder: Path, presets: Presets, running: Running) -> tuple[Path, bytes, Measures]:
        """A job uses fresh output in a private folder."""
        with tempfile.TemporaryDirectory(prefix="work-", dir=folder) as name:
            self.verify()
            prefix = mac.sandbox(Path(self.command[0]), Path(name)) if self.mac_bundle else []
            output = _slice([*prefix, *self.command], Path(name), model, presets, running)
            data = snapshot(output, Path(name))
            measured = measurements(BytesIO(data))
            target = folder / "plate.gcode.3mf"
            os.replace(output, target)
        return target, data, measured


def _candidates(name: str) -> list[str]:
    app, executable = SLICERS[name]
    if sys.platform == "darwin":
        return [str(folder / f"{bundle}.app" / "Contents" / "MacOS" / app)
                for folder in (Path("/Applications"), Path.home() / "Applications") for bundle in dict.fromkeys((app, name))]
    if sys.platform == "win32":
        roots = (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), str(Path.home() / "AppData" / "Local" / "Programs"))
        return [str(Path(root) / name / (executable + ".exe")) for root in roots if root and Path(root).is_absolute()]
    return [executable, "OrcaSlicer" if name == "OrcaSlicer" else "BambuStudio", str(our_folder(name) / "AppRun")]


def our_folder(name: str) -> Path:
    """Where Open Maker puts a slicer on Windows and Linux (``installs``). On Windows it is the usual place for one person alone."""
    if sys.platform == "win32":
        return Path.home() / "AppData" / "Local" / "Programs" / name
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "open-maker" / "programs" / SLICERS[name][1]  # Bambu Studio doesn't start from a path with a space


def in_folder(name: str, folder: Path) -> InstalledSlicer:
    """The one that was unpacked there. It may not have its final place yet."""
    app, executable = SLICERS[name]
    # On Linux its makers' own way in, which says where the libraries lie that it brings along.
    inside = Path("Contents", "MacOS", app) if sys.platform == "darwin" else Path(executable + ".exe" if sys.platform == "win32" else "AppRun")
    return _slicer(name, [str(folder / inside)])


def available(name: str) -> InstalledSlicer | None:
    if name not in SLICERS:
        return None
    command = next((found for candidate in _candidates(name) if (found := programs.find(candidate))), None)
    return _slicer(name, command) if command else None


def _slicer(name: str, command: list[str]) -> InstalledSlicer:
    if sys.platform == "darwin":
        return InstalledSlicer(name, command, Path(command[0]).parents[1] / "Resources" / "profiles", mac_bundle=True)
    folder = Path(command[0]).resolve().parent
    roots = (folder / "resources", folder.parent / "Resources", folder.parent / "share" / SLICERS[name][1])
    # An extracted OrcaSlicer AppImage puts bin and lowercase resources side by side.
    if sys.platform == "linux" and name == "OrcaSlicer" and folder.name == "bin" and (folder.parent / "AppRun").is_file():
        roots += (folder.parent / "resources",)
    profiles = next((root / "profiles" for root in roots if (root / "profiles").is_dir()), folder / "resources" / "profiles")
    return InstalledSlicer(name, command, profiles)


def _environment(work: Path) -> dict[str, str]:
    names = ("SystemRoot", "WINDIR", "ComSpec", "LANG", "LC_ALL", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "LD_LIBRARY_PATH")
    environment = {key: os.environ[key] for key in names if key in os.environ}
    environment["PATH"] = programs.path()
    for variable, folder in {
        "HOME": "home", "USERPROFILE": "home", "APPDATA": "roaming", "LOCALAPPDATA": "local",
        "XDG_CONFIG_HOME": "config", "XDG_CACHE_HOME": "cache", "CFFIXED_USER_HOME": "home",
        "TEMP": "temp", "TMP": "temp", "TMPDIR": "temp",
    }.items():
        location = work / folder
        location.mkdir(exist_ok=True)
        environment[variable] = str(location)
    return environment


class Running:
    """Own the slicer process from launch until it finishes or Open Maker closes."""

    def __init__(self, patience: float = 10) -> None:
        self._lock = threading.Lock()
        self._patience = patience  # seconds for something that only says a few words
        self._process: subprocess.Popen | None = None
        self._closed = False

    def cancelled(self) -> bool:
        with self._lock:
            return self._closed

    def _end(self, process: subprocess.Popen) -> None:
        end(process)
        if sys.platform == "darwin":
            # The leader may have exited before its helpers.
            end_tree(process.pid, strongly=True, ended=process.poll() is not None)
        self._process = None

    def run(self, args: list[str], work: Path, output: IO[bytes] | None = None) -> int:
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing. Open it again to slice.")
            try:
                process = subprocess.Popen(args, cwd=work, env=_environment(work), start_new_session=True,
                                           stdin=subprocess.DEVNULL, stdout=output or subprocess.DEVNULL, stderr=output or subprocess.DEVNULL,
                                           creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            except (OSError, ValueError):
                raise missing() from None
            self._process = process
        try:
            return process.wait(timeout=self._patience if output else LIMIT)
        except subprocess.TimeoutExpired:
            raise MakerError(504, "slicer_timeout", "The slicer took too long and was stopped.") from None
        finally:
            with self._lock:
                if self._process is process:
                    self._end(process)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._process is not None:
                self._end(self._process)


def _slice(command: list[str], work: Path, model: bytes, presets: Presets, running: Running) -> Path:
    # On macOS the slicer may change its working directory during startup.
    work = work.absolute()
    write(work / "design.3mf", model)
    profiles = Path()
    data = work / "profiles"
    data.mkdir()
    if presets.bundles:
        # Orca resolves presets by file identity within its data directory. Let its
        # own loader read the binary caches and combine the presets in this copy.
        system = data / "system"
        system.mkdir(parents=True)
        for source in presets.bundles:
            shutil.copyfile(source, system / source.name)
        write(data / "OrcaSlicer.conf", json.dumps({"models": presets.models}))
        profiles = Path("profiles/user/default")

    def keep(kind: str, label: str, values: dict) -> str:
        file = profiles / kind / f"{label}.json" if presets.bundles else Path(f"{label}.json")
        if presets.bundles:
            values = {**values, "name": f"Open Maker {label}", "version": values.get("version") or "02.05.00.00"}
        write(work / file, json.dumps(values))
        return str(work / file)

    machine = keep("machine", "machine", presets.machine)
    process = keep("process", "process", presets.process)
    filenames = [keep("filament", f"filament-{index}", filament) for index, filament in enumerate(presets.filaments)]
    bed = presets.process.get("curr_bed_type") or presets.machine.get("curr_bed_type")
    bed_option = ["--curr-bed-type", bed] if isinstance(bed, str) and 0 < len(bed) < 80 and bed.isprintable() else []
    # Orca keeps the inherited colour unless it is specified on the command line.
    colour_option = ["--filament-colour", presets.colour] if presets.colour else []
    args = [*command, "--datadir", str(data), "--slice", "0", "--orient", "0", "--arrange", "0" if presets.arranged else "1",
            "--load-settings", f"{machine};{process}", "--load-filaments", ";".join(filenames),
            *bed_option, *colour_option, "--export-3mf", str(work / "sliced.3mf"), str(work / "design.3mf")]
    status = running.run(args, work)
    output = within(work, "sliced.3mf")
    if status != 0 or not output.is_file() or output.is_symlink():
        if presets.arranged:
            raise MakerError(422, "slicer_failed", "The slicer couldn't slice this plate. Open the 3MF in your slicer and check the layout and settings.")
        raise MakerError(422, "slicer_failed", "The slicer couldn't slice this design. Download the 3MF and open it in your slicer to see why.")
    return output


def _time(value: str) -> int:
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return int(value) if value.isdecimal() else sum(int(count) * units[unit] for count, unit in re.findall(r"(\d+)\s*([dhms])", value))


def measurements(file: Path | BytesIO) -> Measures:
    """Read bounded metadata and the G-code header without extracting an archive."""
    try:
        with zipfile.ZipFile(file) as sliced:
            toolpath.check_archive(sliced)
            info = sliced.getinfo("Metadata/slice_info.config")
            if info.file_size > _XML_LIMIT:
                raise ValueError
            data = sliced.read(info).decode("utf-8")
            if "<!" in data:
                raise ValueError
            xml = ElementTree.fromstring(data)  # noqa: S314 - bounded UTF-8, with declarations and entities rejected above
            with sliced.open("Metadata/plate_1.gcode") as gcode:
                header = gcode.read(_GCODE_HEADER).decode("utf-8", errors="replace")
        plates = xml.findall("plate")
        if len(plates) != 1:
            raise ValueError
        plate = plates[0]
        values = {one.get("key"): one.get("value", "") for one in plate.findall("metadata")}
        timing, layers, weight = _TIME.search(header), _LAYER.search(header), _GRAMS.search(header)
        seconds = _time(values.get("prediction") or (timing[1].strip() if timing else ""))
        grams = sum(float(one) for one in (values.get("weight") or (weight[1] if weight else "")).split(","))
        versions = {one.get("key"): one.get("value", "") for one in xml.findall("header/header_item")}
        version = versions.get("OrcaSlicer-Version") or versions.get("X-BBL-Client-Version", "")
        warnings = sorted({message.replace("_", " ") for one in plate.findall("warning") if _WARNING.fullmatch(message := one.get("msg", ""))})
        if not layers or not 0 < int(layers[1]) < 1e6 or not 0 < seconds < 1e8 or not 0 < grams < 1e7:
            raise ValueError
        return {"seconds": seconds, "layers": int(layers[1]), "grams": grams, "warnings": warnings, "version": version if _VERSION.fullmatch(version) else ""}
    except (OSError, KeyError, ValueError, RuntimeError, ElementTree.ParseError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise MakerError(502, "slice_unreadable", "Open Maker couldn't read the sliced file's time, layers and filament weight.") from exc


def verify_profile(file: Path | BytesIO, presets: Presets, model: str, material: str) -> dict[str, Any]:
    """Packed profiles are only fully resolved in the exported project."""
    try:
        with zipfile.ZipFile(file) as archive, archive.open("Metadata/project_settings.config") as source:
            data = source.read(1_000_001)
            if len(data) > 1_000_000:
                raise ValueError
            project = understood(data)
        if (not isinstance(project, dict) or project.get("printer_model") != model or project.get("filament_type") != [material]
                or project.get("nozzle_diameter") != [str(size) for size in nozzle(presets)]):
            raise ValueError
        plate = presets.process.get("curr_bed_type")
        if plate and project.get("curr_bed_type") != plate:
            raise ValueError
        filament, = presets.filaments
        if filament.get("inherits"):
            # Orca names our temporary file in filament_settings_id and records its
            # actual source between the process and printer in inherits_group.
            if project.get("inherits_group") != [presets.process["inherits"], filament["inherits"], presets.machine["inherits"]]:
                raise ValueError
        elif (project.get("filament_settings_id") != [filament["name"]] or project.get("printer_settings_id") != presets.machine["name"]
              or project.get("print_settings_id") != presets.process["name"]):
            raise ValueError
        return project
    except (OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise MakerError(422, "slicing_profile", "The sliced file doesn’t match the printer, nozzle, plate, process or filament profile. Review the setup and slice again.") from exc


def verify_objects(model: bytes, file: Path | BytesIO, layers: int, cancelled: Callable[[], bool]) -> None:
    """A plate needs every build item and, for several objects, a separate G-code label for each."""
    path = "3D/3dmodel.model"
    try:
        # Our writer always puts the build last, after the potentially large meshes.
        with zipfile.ZipFile(BytesIO(model)) as source, source.open(path) as stream:
            stream.seek(max(0, source.getinfo(path).file_size - _XML_LIMIT))
            build = stream.read(_XML_LIMIT).partition(b"<build>")[2]
            expected = build.count(b"<item ")
            if not expected:
                raise ValueError

        with zipfile.ZipFile(file) as archive:
            if archive.getinfo(path).file_size > _XML_LIMIT:
                raise ValueError
            data = archive.read(path).decode("utf-8")
            if "<!" in data:
                raise ValueError
            root = ElementTree.fromstring(data)  # noqa: S314 - bounded UTF-8 without declarations or entities
            items = root.findall("{*}build/{*}item")
            if sum(item.get("printable", "1") in ("1", "true") for item in items) != expected:
                raise ValueError
            toolpath.verify(archive, expected, layers, cancelled)
    except MakerError:
        raise
    except (OSError, KeyError, ValueError, RuntimeError, ElementTree.ParseError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise MakerError(422, "slicing_objects", "Open Maker couldn't verify every object's toolpath. Try another slicer or check the layout in your slicer.") from exc
