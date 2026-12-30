"""Slice a local STL with PrusaSlicer, then convert and inspect the result with UVtools."""

from __future__ import annotations

import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from ...ai import programs
from ...designs import is_link, write
from ...engine.errors import MakerError
from ...paths import within
from ...printers import printer
from .. import resin_checks
from ..resin_checks import LAYER_MM, invalid

if TYPE_CHECKING:
    from .bambu import Running

NAME = "PrusaSlicer"
PIXELS = {"Elegoo Saturn 4 Ultra 12K": (11520, 5120), "Elegoo Saturn 4 Ultra 16K": (15120, 6230)}
MAX_FILE = 128 * 1024 * 1024
MAX_REPORT = 1024 * 1024
GOO_HEADER_BYTES = 195_477  # Version 3 stores its layer definitions after the previews and settings.
GOO_MAGIC = b"\x07\x00\x00\x00DLP\x00"


def _find(app: str, program: str) -> list[str] | None:
    candidates = []
    if sys.platform == "win32":
        program += ".exe"
        for root in (os.getenv("PROGRAMFILES"), os.getenv("PROGRAMFILES(X86)"), str(Path.home() / "AppData/Local/Programs")):
            if root and Path(root).is_absolute():
                candidates.append(str(Path(root) / app / program))
    elif sys.platform == "darwin":
        candidates.extend(str(root / f"{app}.app" / "Contents/MacOS" / program)
                          for root in (Path("/Applications"), Path.home() / "Applications"))
    for candidate in [*candidates, program]:
        command = programs.find(candidate)
        if command and len(command) == 1 and Path(command[0]).is_absolute():
            return command
    return None


def tools() -> tuple[list[str] | None, list[str] | None]:
    slicer = {"win32": "prusa-slicer-console", "darwin": "PrusaSlicer"}.get(sys.platform, "prusa-slicer")
    return _find(NAME, slicer), _find("UVtools", "UVtoolsCmd")


def profile(name: str) -> str:
    # Only catalogue values go into this file. The tilt-release profile uses UVtools'
    # motion placeholders. Exposure times are trial values for a 0.05 mm layer.
    width, depth, height = printer.listed()[name]["size"]
    x, y = PIXELS[name]
    return f"""printer_technology = SLA
printer_model = {name}
printer_settings_id = {name}
bed_shape = 0x0,{width}x0,{width}x{depth},0x{depth}
max_print_height = {height}
display_width = {width}
display_height = {depth}
display_pixels_x = {x}
display_pixels_y = {y}
display_mirror_x = 1
display_mirror_y = 0
display_orientation = landscape
sla_archive_format = SL1
layer_height = {LAYER_MM}
initial_layer_height = {LAYER_MM}
exposure_time = 2.5
initial_exposure_time = 30
supports_enable = 1
pad_enable = 1
pad_around_object = 1
printer_notes = START_CUSTOM_VALUES\\nBottomLiftHeight_0.05\\nLiftHeight_0.05\\nBottomLiftSpeed_0.05\\nLiftSpeed_0.05\\nRetractSpeed_0.05\\nEND_CUSTOM_VALUES
"""


def _output(work: Path, name: str) -> Path:
    file = within(work, name)
    if is_link(file) or not file.is_file() or not 0 < file.stat().st_size <= MAX_FILE:
        raise MakerError(422, "resin_file", "The resin slice is missing, empty or larger than 128 MB. Try a smaller plate.")
    return file


def _layers(file: Path) -> int:
    # Count actual layer images, excluding thumbnails. Never unpack the archive.
    with zipfile.ZipFile(file) as archive:
        images = [name for name in archive.namelist() if re.fullmatch(r"part[0-9]{5}\.png", name)]
    if not 1 <= len(images) <= 4400 or sorted(images) != [f"part{i:05}.png" for i in range(len(images))]:
        raise invalid()
    return len(images)


def _verify(properties: str, name: str, layers: int) -> None:
    x, y = PIXELS[name]
    width, depth, height = printer.listed()[name]["size"]
    expected = {"LayerCount": layers, "ResolutionX": x, "ResolutionY": y, "DisplayWidth": width, "DisplayHeight": depth,
                "MachineZ": height, "LayerHeight": LAYER_MM, "DisplayMirror": "Horizontally", "MachineName": name}
    lines = properties.splitlines()
    for key, value in expected.items():
        if [line for line in lines if line.startswith(key + ":")] != [f"{key}: {value}"]:
            raise invalid()


def slice_plate(model: bytes, name: str, running: Running) -> tuple[bytes, int, list[resin_checks.Row]]:
    prusa, uv = tools()
    if not prusa or not uv:
        raise MakerError(404, "slicer_missing", "Install PrusaSlicer and UVtools with UVtoolsCmd to slice for resin.")
    with tempfile.TemporaryDirectory(prefix="maker-resin-") as directory:
        work = Path(directory)

        def report(*args: str) -> str:
            with tempfile.TemporaryFile(dir=work) as output:
                if running.run([*uv, "--no-progress", *args], work, stdout=output):
                    raise MakerError(422, "uvtools_failed", "UVtools couldn't convert or check the plate. Check your UVtools version.")
                output.seek(0)
                data = output.read(MAX_REPORT + 1)
                if len(data) > MAX_REPORT:
                    raise invalid()
                return data.decode("utf-8", errors="replace")

        try:
            write(work / "part.stl", model)
            write(work / "saturn.ini", profile(name))
            if running.run([*prusa, "--threads", "2", "--datadir", "data", "--export-sla", "--load", "saturn.ini",
                            "--output", "part.sl1", "part.stl"], work):
                raise MakerError(422, "slicer_failed", "PrusaSlicer couldn't slice this plate. Check the model and the space for supports.")
            layers = _layers(_output(work, "part.sl1"))
            report("convert", "part.sl1", "goo", "part.goo")
            _output(work, "part.goo")
            properties = report("print-properties", "part.goo", "--partial-mode", "-n", "LayerCount", "ResolutionX", "ResolutionY",
                                "DisplayWidth", "DisplayHeight", "MachineZ", "LayerHeight", "DisplayMirror", "MachineName")
            _verify(properties, name, layers)
            findings = report("print-issues", "part.goo", "--islands", "--resin-traps", "--suction-cups",
                              "--touching-bounds", "--print-height", "--empty-layers")
            rows = resin_checks.measured(findings, layers)
            content = _output(work, "part.goo").read_bytes()
            if len(content) <= GOO_HEADER_BYTES or not content.startswith(b"V3.0" + GOO_MAGIC) or not content.endswith(GOO_MAGIC):
                raise invalid()
            return content, layers, rows
        except (OSError, zipfile.BadZipFile):
            raise invalid() from None
