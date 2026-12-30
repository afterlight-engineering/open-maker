"""Run an installed Bambu Studio or OrcaSlicer and read its sliced 3MF."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, TypedDict
from xml.etree import ElementTree

from ... import ask_linux
from ...ai import programs
from ...designs import write
from ...engine.errors import MakerError
from ...paths import within
from ...printers.slicers import NAMES, where
from ...system import end
from .settings import Profiles

if TYPE_CHECKING:
    from io import BufferedReader

    from ..sockets import Use
    from .settings import Presets

SLICERS = {
    "Bambu Studio": ("BambuStudio", "bambu-studio", "https://bambulab.com/en/download/studio"),
    "OrcaSlicer": ("OrcaSlicer", "orca-slicer", "https://github.com/OrcaSlicer/OrcaSlicer/releases"),
}
LIMIT = 300
_GCODE_HEADER = 256 * 1024
_XML_LIMIT = 4 * 1024 * 1024
_VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{1,31}\Z")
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


@dataclass(frozen=True)
class InstalledSlicer:
    name: str
    command: list[str]
    profiles: Path

    def presets(self, printer: str, use: Use | None, supports: bool, brim: bool) -> Presets:
        return Profiles(where() / NAMES[self.name], self.profiles).selected(printer, use, supports, brim)

    def prepare(self, model: bytes, folder: Path, presets: Presets, running: Running) -> tuple[Path, Measures]:
        """A job uses fresh output in a private folder. A design's own cached file is only for estimates."""
        with tempfile.TemporaryDirectory(prefix="work-", dir=folder) as name:
            output = _slice(self.command, Path(name), model, presets, running)
            measured = measurements(output)
            target = folder / "sliced.3mf"
            os.replace(output, target)
        return target, measured

    def fingerprint(self, model: bytes, presets: Presets) -> str:
        executable = Path(self.command[0])
        versions = []
        for program in (executable, *sorted(executable.parent.glob("BambuStudio*.dll")), *sorted(executable.parent.glob("OrcaSlicer*.dll")), *presets.bundles):
            stat = program.stat()
            versions.append([str(program), stat.st_size, stat.st_mtime_ns])
            if program.suffix.lower() == ".appimage":
                versions[-1].append(_image_digest(program).hex())
        settings = json.dumps([1, self.name, versions, asdict(presets)], sort_keys=True, default=str).encode()
        return hashlib.sha256(hashlib.sha256(model).digest() + settings).hexdigest()

    def measure(self, model: bytes, folder: Path, presets: Presets, running: Running) -> Measures:
        key = self.fingerprint(model, presets)
        cached = within(folder, f"slice-{key}.3mf")
        seal = within(folder, f"slice-{key}.mac")
        if cached.is_file() and seal.is_file():
            try:
                with cached.open("rb") as stream, seal.open("rb") as saved:
                    if hmac.compare_digest(saved.read(33), running.stamp(key, stream)):
                        stream.seek(0)
                        return measurements(stream)
            except (MakerError, OSError):
                pass
        with tempfile.TemporaryDirectory(prefix="maker-slice-") as name:
            work = Path(name)
            output = _slice(self.command, work, model, presets, running)
            measured = measurements(output)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stage:
                temporary = Path(stage.name)
            try:
                shutil.copyfile(output, temporary)
                with output.open("rb") as stream:
                    mark = running.stamp(key, stream)
                os.replace(temporary, cached)
                write(seal, mark)
            finally:
                temporary.unlink(missing_ok=True)
        return measured


def _candidates(name: str) -> list[str]:
    app, executable, _ = SLICERS[name]
    if sys.platform == "darwin":
        return [str(folder / f"{bundle}.app" / "Contents" / "MacOS" / app)
                for folder in (Path("/Applications"), Path.home() / "Applications") for bundle in dict.fromkeys((app, name))]
    if sys.platform == "win32":
        roots = (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), str(Path.home() / "AppData" / "Local" / "Programs"))
        return [str(Path(root) / name / (executable + ".exe")) for root in roots if root and Path(root).is_absolute()]
    return [executable, "OrcaSlicer"] if name == "OrcaSlicer" else [executable, "BambuStudio"]


def available(name: str, image: str = "") -> InstalledSlicer | None:
    if name not in SLICERS:
        return None
    if image:
        file = Path(image)
        brand = ("orca" if name == "OrcaSlicer" else "bambu")
        if sys.platform != "linux" or not file.is_absolute() or file.suffix.lower() != ".appimage" or not file.name.lower().startswith(brand):
            raise MakerError(422, "slicer_path", "Choose an absolute path to the selected slicer's Linux AppImage.")
    command = next((found for candidate in ([image] if image else _candidates(name)) if (found := programs.find(candidate))), None)
    if command is None:
        return None
    folder = Path(command[0]).resolve().parent
    roots = (folder / "resources", folder.parent / "Resources", folder.parent / "share" / SLICERS[name][1])
    profiles = next((root / "profiles" for root in roots if (root / "profiles").is_dir()), folder / "resources" / "profiles")
    return InstalledSlicer(name, command, profiles)


def _choose_image() -> Path | None:
    """Only a person at this computer can choose what to run. The page cannot answer for them."""
    title = "Open Maker: choose the slicer AppImage you trust to run"
    for name, options in (("zenity", ["--file-selection", f"--title={title}"]), ("kdialog", ["--title", title, "--getopenfilename"])):
        command = next((found for folder in ask_linux.WHERE.split(":") if (found := programs.find(str(Path(folder) / name)))), None)
        if not command:
            continue
        try:
            answer = subprocess.run([*command, *options], stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        path = os.fsdecode(answer.stdout).rstrip("\r\n")
        return Path(path) if answer.returncode == 0 and path else None
    raise MakerError(422, "slicer_picker", "Install Zenity or KDialog to choose an AppImage, or use the installed slicer.")


def _image_digest(file: Path) -> bytes:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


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
    environment["DOTNET_PROCESSOR_COUNT"] = "2"  # Limit concurrent full-resolution resin images in UVtools.
    return environment


class Running:
    """Own the slicer process from launch until it finishes or Open Maker closes."""

    def __init__(self, key: bytes | None = None) -> None:
        self._images: dict[Path, bytes] = {}
        self._cache_key = hmac.digest(key or secrets.token_bytes(32), b"Open Maker slice cache", "sha256")
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._closed = False

    def stamp(self, key: str, stream: BufferedReader) -> bytes:
        """A cache travels with a design. Trust only a slice made here for these exact inputs."""
        return hmac.digest(self._cache_key, key.encode() + hashlib.file_digest(stream, "sha256").digest(), "sha256")

    def approve_image(self, file: Path) -> None:
        try:
            resolved = file.resolve(strict=True)
            digest = _image_digest(resolved)
            if self._images.get(resolved) == digest:
                return
            selected = _choose_image()
            if selected and selected.resolve(strict=True) == resolved == file.resolve(strict=True) and _image_digest(resolved) == digest:
                self._images[resolved] = digest
                return
        except OSError:
            raise missing() from None
        raise MakerError(403, "slicer_not_chosen", "Choose the same trusted AppImage on this computer before running it.")

    def run(self, args: list[str], work: Path, *, stdout: BinaryIO | None = None) -> int:
        if sys.platform == "linux" and args[0].lower().endswith(".appimage"):
            self.approve_image(Path(args[0]))
        with self._lock:
            if self._closed:
                raise MakerError(409, "slicing_closed", "Open Maker is closing. Open it again to slice.")
            try:
                process = subprocess.Popen(args, cwd=work, env=_environment(work), start_new_session=True,
                                           stdin=subprocess.DEVNULL, stdout=stdout if stdout is not None else subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            except (OSError, ValueError):
                raise missing() from None
            self._process = process
        try:
            return process.wait(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            raise MakerError(504, "slicer_timeout", "The slicer took more than five minutes and was stopped.") from None
        finally:
            with self._lock:
                if self._process is process:
                    end(process)
                    self._process = None

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if self._process is not None:
                end(self._process)
                self._process = None


def _slice(command: list[str], work: Path, model: bytes, presets: Presets, running: Running) -> Path:
    write(work / "design.3mf", model)
    profiles = Path()
    profile_args = []
    if presets.bundles:
        # Orca resolves presets by file identity within its data directory. Let its
        # own loader read the binary caches and combine the presets in this copy.
        data = work / "profiles"
        system = data / "system"
        system.mkdir(parents=True)
        for source in presets.bundles:
            shutil.copyfile(source, system / source.name)
        write(data / "OrcaSlicer.conf", json.dumps({"models": presets.models}))
        profiles = Path("profiles/user/default")
        profile_args = ["--datadir", str(data)]

    def keep(kind: str, label: str, values: dict) -> str:
        file = profiles / kind / f"{label}.json" if presets.bundles else Path(f"{label}.json")
        if presets.bundles:
            values = {**values, "name": f"Open Maker {label}", "version": values.get("version") or "02.05.00.00"}
        write(work / file, json.dumps(values))
        return file.as_posix()

    machine = keep("machine", "machine", presets.machine)
    process = keep("process", "process", presets.process)
    filenames = [keep("filament", f"filament-{index}", filament) for index, filament in enumerate(presets.filaments)]
    bed = presets.process.get("curr_bed_type") or presets.machine.get("curr_bed_type")
    bed_option = ["--curr-bed-type", bed] if isinstance(bed, str) and 0 < len(bed) < 80 and bed.isprintable() else []
    args = [*command, *profile_args, "--slice", "0", "--arrange", "1", "--load-settings", f"{machine};{process}", "--load-filaments", ";".join(filenames),
            *bed_option, "--export-3mf", "sliced.3mf", "design.3mf"]
    status = running.run(args, work)
    output = within(work, "sliced.3mf")
    if status != 0 or not output.is_file():
        raise MakerError(422, "slicer_failed", "The slicer couldn't slice this design. Download the 3MF and open it in your slicer to see why.")
    return output


def _time(value: str) -> int:
    units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return int(value) if value.isdecimal() else sum(int(count) * units[unit] for count, unit in re.findall(r"(\d+)\s*([dhms])", value))


def measurements(file: Path | BinaryIO) -> Measures:
    """Read bounded metadata and the G-code header without extracting an archive."""
    try:
        with zipfile.ZipFile(file) as sliced:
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
    except (OSError, KeyError, ValueError, RuntimeError, ElementTree.ParseError, zipfile.BadZipFile) as exc:
        raise MakerError(502, "slice_unreadable", "Open Maker couldn't read the sliced file's time, layers and filament weight.") from exc
