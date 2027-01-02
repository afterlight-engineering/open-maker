"""Local slicer profiles, estimates and the desktop entry point."""

from __future__ import annotations

import json
import os
import plistlib
import socket
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import a_program
from test_designs import box_of
from test_plugins import until
from test_slicer_catalog import MODEL, saved, vendor

from open_maker.engine.errors import MakerError
from open_maker.parts import save
from open_maker.parts.named import Part
from open_maker.printing.slicers import Native, _bed_warning, bambu, mac, toolpath
from open_maker.printing.slicers.settings import Presets

A1 = "Bambu Lab A1"


START = b"; EXECUTABLE_BLOCK_START\n; CHANGE_LAYER\n; FEATURE: Inner wall\n"
MOVE = b"G1 X12 Y34 E0.24\n"
END = b"; EXECUTABLE_BLOCK_END\n"


def sliced(file: Path, xml: str | None = None, head: str | None = None) -> Path:
    info = '<config><header><header_item key="X-BBL-Client-Version" value="02.09.01.70"/></header><plate><metadata key="prediction" value="347"/><metadata key="weight" value="0.76"/><warning msg="overhang_needs_support"/></plate></config>'
    with zipfile.ZipFile(file, "w") as out:
        out.writestr("Metadata/slice_info.config", info if xml is None else xml)
        out.writestr("Metadata/plate_1.gcode", "; total layer number: 50\n" if head is None else head)
    return file


def test_measurements_read_bambu_metadata_and_orca_comments(tmp_path: Path) -> None:
    file = tmp_path / "sliced.3mf"
    assert bambu.measurements(sliced(file)) == {"seconds": 347, "layers": 50, "grams": 0.76, "version": "02.09.01.70", "warnings": ["overhang needs support"]}
    result = bambu.measurements(sliced(file, "<config><plate/></config>", "; estimated printing time (normal mode) = 2m 5s\n; total layers count = 31\n; filament used [g] = 1.1, 2.2\n"))
    assert (result["seconds"], result["layers"], result["grams"]) == (125, 31, pytest.approx(3.3))
    with pytest.raises(MakerError, match="couldn't read"):
        bambu.measurements(sliced(file, '<!DOCTYPE config [<!ENTITY bad "bad">]><config><plate/></config>'))


def test_slicing_stops_a_hung_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bambu, "LIMIT", 0.1)
    with pytest.raises(MakerError, match="was stopped"):
        bambu._slice([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, b"3MF", Presets({}, {}, ({},)), bambu.Running())


def test_closing_open_maker_stops_a_slicer_that_is_working(tmp_path: Path) -> None:
    running = bambu.Running()
    with ThreadPoolExecutor(max_workers=1) as jobs:
        result = jobs.submit(running.run, [sys.executable, "-c", "from pathlib import Path; import time; Path('ready').touch(); time.sleep(30)"], tmp_path)
        try:
            until((tmp_path / "ready").is_file)
        finally:
            running.close()
        assert result.result(timeout=5) != 0


def test_linux_orca_appimage_profiles_are_a_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = tmp_path / "bin" / "orca-slicer"
    executable.parent.mkdir()
    executable.touch()
    monkeypatch.setattr(bambu.sys, "platform", "linux")
    monkeypatch.setattr(bambu.programs, "find", lambda name: [str(executable)])
    profiles = tmp_path / "resources" / "profiles"
    profiles.mkdir(parents=True)
    # An unrelated resources folder next to bin is not an extracted AppImage.
    if not (tmp_path / "Resources").exists():  # Only distinguish the spellings on a case-sensitive filesystem.
        engine = bambu.available("OrcaSlicer")
        assert engine and engine.profiles != profiles
    (tmp_path / "AppRun").touch()
    engine = bambu.available("OrcaSlicer")
    # A case-insensitive volume can return the same directory as Resources.
    assert engine and engine.profiles.samefile(profiles)
    local = executable.parent / "resources" / "profiles"
    local.mkdir(parents=True)
    engine = bambu.available("OrcaSlicer")
    assert engine and engine.profiles == local


def test_both_mac_bundle_names_and_linux_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bambu.sys, "platform", "darwin")
    found = [name.replace(chr(92), "/") for name in bambu._candidates("Bambu Studio")]
    assert "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio" in found
    assert "/Applications/Bambu Studio.app/Contents/MacOS/BambuStudio" in found
    monkeypatch.setattr(bambu.sys, "platform", "linux")
    assert "orca-slicer" in bambu._candidates("OrcaSlicer")
    assert "bambu-studio" in bambu._candidates("Bambu Studio")


@pytest.mark.parametrize(("first", "later", "description"), [
    (["65"], ["65"], "set the High Temp Plate to 65 °C"),
    (["70"], [], "set the High Temp Plate to 70 °C on the first layer"),
    (None, ["65"], "set the High Temp Plate to 65 °C after the first layer"),
    (["0"], ["invalid"], "flagged the High Temp Plate setting"),
])
def test_bed_warning_uses_only_available_exported_temperatures(first: Any, later: Any, description: str) -> None:
    project = {"curr_bed_type": "High Temp Plate", "hot_plate_temp_initial_layer": first, "hot_plate_temp": later,
               "temperature_vitrification": ["45"], "textured_plate_temp": ["55"]}
    assert _bed_warning("OrcaSlicer", project, "PLA") == f"High bed temperature. OrcaSlicer {description} for PLA."


@pytest.mark.parametrize("packed", [True, False])
def test_export_must_match_the_selected_plate_and_filament_profile(tmp_path: Path, packed: bool) -> None:
    filament = {"name": "Matte PLA", **({"inherits": "Matte PLA"} if packed else {})}
    machine = {"name": "A1", "nozzle_diameter": ["0.4"]}
    process = {"name": "Standard", "curr_bed_type": "Textured PEI Plate"}
    if packed:
        machine["inherits"] = "A1"
        process["inherits"] = "Standard"
    presets = Presets(machine, process, (filament,))
    expected = {"printer_model": A1, "nozzle_diameter": ["0.4"], "filament_type": ["PLA"],
                "curr_bed_type": "Textured PEI Plate", "filament_settings_id": ["Open Maker filament-0" if packed else "Matte PLA"],
                "print_settings_id": "Standard", "printer_settings_id": "A1",
                "inherits_group": ["Standard", "Matte PLA" if packed else "", "A1"]}
    file = tmp_path / "sliced.3mf"

    def verify(changes: dict[str, Any]) -> None:
        with zipfile.ZipFile(file, "w") as archive:
            archive.writestr("Metadata/project_settings.config", json.dumps({**expected, **changes}))
        bambu.verify_profile(file, presets, A1, "PLA")

    verify({})
    for wrong in ({"printer_model": "Other"}, {"nozzle_diameter": ["0.2"]}, {"filament_type": ["ABS"]},
                  {"inherits_group": ["Different", "Matte PLA", "A1"]} if packed else {"print_settings_id": "Different"},
                  {"inherits_group": ["Standard", "Matte PLA", "Other"]} if packed else {"printer_settings_id": "Other"}):
        with pytest.raises(MakerError):
            verify(wrong)
    with pytest.raises(MakerError):
        verify({"curr_bed_type": "Cool Plate"})
    with pytest.raises(MakerError):
        verify({"inherits_group": ["Standard", "Silk PLA", "A1"]} if packed else {"filament_settings_id": ["Silk PLA"]})


def test_silent_windows_slicer_uses_validated_file_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "Bambu Studio.exe"
    installed = bambu.InstalledSlicer("Bambu Studio", [str(program)], tmp_path)
    running = bambu.Running()
    monkeypatch.setattr(running, "run", lambda *args: 0)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(bambu, "_windows_version", lambda path: "02.09.01.70" if path == program else "")
    assert installed.version(running) == "02.09.01.70"
    monkeypatch.setattr(running, "run", lambda *args: 1)
    with pytest.raises(MakerError, match="version"):
        installed.version(running)
    monkeypatch.setattr(running, "run", lambda *args: 0)
    monkeypatch.setattr(bambu, "_windows_version", lambda path: "invalid version")
    with pytest.raises(MakerError, match="version"):
        installed.version(running)


def test_windows_orca_reads_its_private_log_only_when_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    installed = bambu.InstalledSlicer("OrcaSlicer", [str(tmp_path / "orca-slicer.exe")], tmp_path)
    running = bambu.Running()
    folders = []
    help_text = b""

    def run(args: list[str], work: Path, output) -> int:
        folders.append(work)
        assert args[-1] == "--help" and Path(args[args.index("--datadir") + 1]) == work
        log = Path(args[args.index("--logfile") + 1])
        assert log.parent == work and not log.exists()
        log.write_bytes(b"startup\r\ncli mode, Current OrcaSlicer Version 2.5.5\r\n")
        output.write(help_text)
        return 0

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(running, "run", run)
    monkeypatch.setattr(bambu, "_windows_version", lambda path: "")
    assert installed.version(running) == "2.5.5"
    help_text = b"OrcaSlicer-2.6.0:\n"
    assert installed.version(running) == "2.6.0"
    assert len(folders) == 2 and folders[0] != folders[1] and not any(folder.exists() for folder in folders)


def test_windows_orca_without_a_graphics_card_still_says_its_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On a server, in a virtual computer or over Remote Desktop it ends well, and speaks of nothing but graphics."""

    installed = bambu.InstalledSlicer("OrcaSlicer", [str(tmp_path / "orca-slicer.exe")], tmp_path)
    running = bambu.Running()

    def run(args: list[str], _work: Path, output) -> int:
        output.write(b"System OpenGL library released\n\nLoading MESA OpenGL library: C:\\x\\mesa\\opengl32.dll\n\nMESA OpenGL library was not loaded\n")
        Path(args[args.index("--logfile") + 1]).write_bytes(b"cli mode, Current OrcaSlicer Version 2.5.4\n")
        return 0

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(running, "run", run)
    monkeypatch.setattr(bambu, "_windows_version", lambda path: "")
    assert installed.version(running) == "2.5.4"


@pytest.mark.parametrize("problem", ["missing", "failed", "unrelated", "invalid", "conflicting", "oversized", "linked"])
def test_unreliable_orca_log_cannot_supply_a_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str) -> None:
    installed = bambu.InstalledSlicer("OrcaSlicer", [str(tmp_path / "orca-slicer.exe")], tmp_path)
    running = bambu.Running()
    valid = b"cli mode, Current OrcaSlicer Version 2.5.5\n"

    def run(args: list[str], work: Path, output) -> int:
        log = Path(args[args.index("--logfile") + 1])
        if problem == "linked":
            other = work / "other.log"
            other.write_bytes(valid)
            log.hardlink_to(other)
        elif problem != "missing":
            log.write_bytes({"unrelated": b"OrcaSlicer version 2.5.5\n",
                             "invalid": valid.rstrip() + b" extra\n",
                             "conflicting": valid + valid.replace(b"2.5.5", b"2.6.0"),
                             "oversized": valid + b"x" * 65536}.get(problem, valid))
        return 1 if problem == "failed" else 0

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(running, "run", run)
    monkeypatch.setattr(bambu, "_windows_version", lambda path: "")
    with pytest.raises(MakerError) as error:
        installed.version(running)
    assert error.value.code == "slicer_version"


def test_a_slicer_is_asked_for_its_version_once(tmp_path: Path) -> None:
    """Each start takes seconds, and opening Prepare needs it three times."""

    asked = tmp_path / "asked"
    engine = bambu.InstalledSlicer("OrcaSlicer", [str(a_program(tmp_path / "slicer", f"open({str(asked)!r}, 'a').write('x'); print('OrcaSlicer-2.5.0:')"))], tmp_path)
    for _ in range(3):
        assert engine.version(bambu.Running()) == "2.5.0"
    assert asked.read_text() == "x"
    assert engine.version(bambu.Running(), by_starting=True) == "2.5.0" and asked.read_text() == "xx"  # to see that it starts
    program = Path(engine.command[0])
    os.utime(program, (1, 1))  # another one took its place
    assert engine.version(bambu.Running()) == "2.5.0" and asked.read_text() == "xxx"


def test_version_probe_is_private_and_reports_process_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MY_SECRET", "private")
    probe = """import os
from pathlib import Path
assert 'MY_SECRET' not in os.environ
for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME', 'TMP', 'TEMP', 'TMPDIR'):
    folder = Path(os.environ[key])
    assert folder.is_dir() and folder.resolve().parent.samefile(Path.cwd())
print('OrcaSlicer-2.5.0:')
"""
    native = Native(bambu.InstalledSlicer("OrcaSlicer", [sys.executable, "-c", probe], tmp_path))
    here = native.here()
    assert here["version"] == "2.5.0"
    assert here["capabilities"]["input"] == "3mf" and here["capabilities"]["schema"] == 1
    assert "fuzzy_skin" in here["capabilities"]["options"]
    native.close()


@pytest.mark.parametrize("engine", ["Bambu Studio", "OrcaSlicer"])
def test_profiles_and_process_are_checked_against_the_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, engine: str) -> None:
    vendor(tmp_path, "Example")
    saved(tmp_path / "Example/filament/0.json", {"type": "filament", "name": "Basic", "filament_type": ["PLA"], "hot_plate_temp": ["60"]})
    native = Native(bambu.InstalledSlicer(engine, ["studio"], tmp_path))
    printer = {"name": MODEL}
    mesh = tmp_path / "one.3mf"
    mesh.write_bytes(save.three_mf([Part("Base", box_of((0, 0, 0), (35, 24, 5)))], "Plate"))
    model = '<model><build><item objectid="2" printable="1"/></build></model>'
    changes = {}
    calls = []

    def run(self, args: list[str], work: Path) -> int:
        assert Path(args[-1]).read_bytes() == mesh.read_bytes()
        assert args[args.index("--arrange") + 1] == "0"
        assert args[args.index("--orient") + 1] == "0"
        assert Path(args[args.index("--datadir") + 1]).parent == work
        assert args[args.index("--filament-colour") + 1] == "#ABCDEF"
        process = json.loads(Path(args[args.index("--load-settings") + 1].split(";")[1]).read_text())
        assert process["layer_height"] == "0.16" and process["outer_wall_speed"] == ["60"]
        assert process["wall_loops"] == "4" and process["sparse_infill_density"] == "17%"
        assert process["enable_support"] == "1" and process["brim_type"] == "outer_only"
        assert process["brim_width"] == "5" and process["post_process"] == []
        assert process["print_sequence"] == "by layer" and process["support_top_z_distance"] == "0"
        calls.append(process)
        project = {**process, "printer_model": MODEL, "printer_settings_id": "Desk fine nozzle", "print_settings_id": "Fine", "filament_type": ["PLA"], "filament_settings_id": ["Basic"],
                   "nozzle_diameter": ["0.6"], "curr_bed_type": "High Temp Plate", "filament_colour": ["#abcdef"], **changes}
        with zipfile.ZipFile(sliced(Path(args[-2]), head="; total layer number: 1\n" + (START + MOVE + END).decode()), "a") as archive:
            archive.writestr("Metadata/project_settings.config", json.dumps(project))
            archive.writestr("3D/3dmodel.model", model)
        return 0

    monkeypatch.setattr(bambu.Running, "run", run)
    edits = {"layer_height": 0.16, "outer_wall_speed": 60, "sparse_infill_density": 17, "support_top_z_distance": 0.0}
    for invalid in ({"plate_type": "Cool Plate"}, {"filament_profile": "PETG"}, {"colour": "blue"}):
        with pytest.raises(MakerError):
            native.configure(**invalid)
            native.settings(printer, "PLA", "strong", process=edits)
    native.configure(filament_profile="Basic", plate_type="High Temp Plate", colour="#abcdef", arranged=True)
    with pytest.raises(MakerError):
        native.settings(printer, "PLA", "strong", process={"post_process": "unsafe"})
    assert not calls
    monkeypatch.setattr(bambu.InstalledSlicer, "version", lambda self, running: "02.09.01.70")
    assert native.here()["version"] == "02.09.01.70"
    settings = native.settings(printer, "PLA", "strong", process=edits)
    result = native.slice([mesh], settings, True, True)
    assert result["version"] == "02.09.01.70"
    assert result["profile"] == {"printer": MODEL, "filament": "Basic", "nozzle": "0.6", "plate": "High Temp Plate"}
    assert result["warnings"] == ["overhang needs support"]
    for key, value in (("layer_height", "0.2"), ("brim_type", "no_brim"), ("enable_support", "0"), ("outer_wall_speed", ["20"]), ("print_sequence", "by object"), ("support_type", "normal(auto)")):
        changes.clear()
        changes[key] = value
        with pytest.raises(MakerError, match="settings"):
            native.slice([mesh], settings, True, True)
    changes.clear()
    model = '<model><build><item objectid="2" printable="0"/></build></model>'
    with pytest.raises(MakerError, match="object"):
        native.slice([mesh], settings, True, True)
    monkeypatch.setattr(bambu.InstalledSlicer, "version", lambda self, running: "02.09.01.71")
    native.here()
    with pytest.raises(MakerError, match="version"):
        native.slice([mesh], settings, True, True)
    native.close()


def test_incompatible_edits_and_stale_settings_are_rejected_before_launch(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    saved(tmp_path / "Example/machine/0.json", {"type": "machine", "name": "base", "max_layer_height": ["0.15"],
          "printable_area": ["0x0", "190x0", "190x210", "0x210"], "printable_height": "220"})
    native = Native(bambu.InstalledSlicer("Bambu Studio", [], tmp_path))
    with pytest.raises(MakerError, match="layer height"):
        native.settings({"name": MODEL}, "PLA", "strong", process={"layer_height": 0.16})
    previous = native.settings({"name": MODEL}, "PLA", "strong", process={"layer_height": 0.12})
    native.configure(colour="#F2A532")
    with pytest.raises(MakerError, match="changed"):
        native.slice([tmp_path / "model.3mf"], previous, False, False)


def test_each_arranged_object_must_be_printable_and_have_its_own_toolpath(tmp_path: Path) -> None:
    base = Part("Base", box_of((0, 0, 0), (35, 24, 5)))
    side = Part("Side", box_of((0, 0, 5), (4, 23, 34)), "left")
    model = save.three_mf([base, side], "A & B")
    file = tmp_path / "plate.gcode.3mf"
    item = '<item objectid="2" printable="1"/>'
    both = item + '<item objectid="4" printable="1"/>'
    first = b"; start printing object, unique label id: 8\n"
    second = b"; start printing object, unique label id: 12\r\n"

    def verify(items: str, code: bytes) -> None:
        xml = f'<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><build>{items}</build></model>'
        with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("3D/3dmodel.model", xml)
            archive.writestr("Metadata/plate_1.gcode", START + code + END)
        bambu.verify_objects(model, file, 1, lambda: False)

    # The second label may be beyond the header used for time and weight.
    verify(both, first * 3 + MOVE * 30000 + second + MOVE)
    verify(both, b"; printing object Side id:1 copy 0\n" + MOVE + b"; printing object Base id:0 copy 0\n" + MOVE)
    verify(both, b"EXCLUDE_OBJECT_START NAME=Side_id_1_copy_0\n" + MOVE + b"EXCLUDE_OBJECT_START NAME=Base_id_0_copy_0\n" + MOVE)
    for items, code in (
        (both, first + MOVE + second), (both, first + second), (both, first + MOVE + first + MOVE),
        (both, b"; printing object Side id:1 copy 0\n" + MOVE + b"; printing object Base id:2 copy 0\n" + MOVE),
        (both, b"EXCLUDE_OBJECT_START NAME=Side_id_1_copy_0\n" + MOVE),
        (item, first + MOVE + second + MOVE), (both.replace('printable="1"', 'printable="0"', 1), first + MOVE + second + MOVE),
        (both, b""), (both, first * 4), (both, first + b"; a note " + second),
        (both, first + MOVE + second + MOVE + first.replace(b"8", b"9") + MOVE), (both, first + MOVE + b";" * 100000 + b"\n" + second + MOVE),
    ):
        with pytest.raises(MakerError, match="object"):
            verify(items, code)


def test_what_printed_already_is_not_looked_at_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A large plate has millions of moves, and the first one of each object is enough."""

    looked, real = [], toolpath._POSITION
    monkeypatch.setattr(toolpath, "_POSITION", SimpleNamespace(search=lambda move: looked.append(move) or real.search(move)))
    label = b"; start printing object, unique label id: %d\n"
    with zipfile.ZipFile(tmp_path / "plate.3mf", "w") as out:
        out.writestr(toolpath.GCODE, START + label % 1 + MOVE * 500 + label % 2 + MOVE * 500 + label % 1 + MOVE * 500 + END)
    with zipfile.ZipFile(tmp_path / "plate.3mf") as file:
        toolpath.verify(file, 2, 1, lambda: False)
    assert len(looked) == 3


def test_native_volume_is_a_copy_of_the_factory_dimensions(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    native = Native(bambu.InstalledSlicer("OrcaSlicer", [], tmp_path))
    native.volume(MODEL)[0] = 7
    assert native.volume(MODEL) == [190, 210, 220]
    assert native.nozzle(MODEL) == 0.6


def test_a_large_file_has_more_time_to_be_checked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Else a slice that went well would be thrown away on a slow computer."""

    code = START + (b"; " + b"x" * 97 + b"\n") * 30_000 + MOVE + END  # three million bytes
    with zipfile.ZipFile(tmp_path / "large.3mf", "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr(toolpath.GCODE, code)
    clock = iter(range(0, 10**6, 2))  # two seconds for each look: 61 in all
    monkeypatch.setattr(toolpath.time, "monotonic", lambda: next(clock) * 1.03)
    with zipfile.ZipFile(tmp_path / "large.3mf") as file:
        toolpath.verify(file, 1, 1, lambda: False)


def test_single_object_needs_a_complete_toolpath(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = save.three_mf([Part("Base", box_of((0, 0, 0), (35, 24, 5)))], "Test")
    file = tmp_path / "plate.3mf"

    def verify(code: bytes, *, checksum: bytes = b"", cancelled: bool = False) -> None:
        with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr("3D/3dmodel.model", '<model><build><item objectid="2"/></build></model>')
            out.writestr(toolpath.GCODE, b"; total layer number: 1\n" + code)
            if checksum:
                out.writestr(toolpath.GCODE + ".md5", checksum)
        bambu.verify_objects(model, file, 1, lambda: cancelled)

    valid = START + MOVE + END
    verify(valid)
    for code in (b"", START + MOVE, START + END, START + b"G1 E3\n" + END, START + b"G1 X2 E-0.4\n" + END,
                 START + b"G1 X E0.3\n" + END, START + b"; FEATURE: Custom\n" + MOVE + END, valid + MOVE, valid.replace(b"Inner wall", b"Skirt")):
        with pytest.raises(MakerError, match="object"):
            verify(code)
    with pytest.raises(MakerError, match="object"):
        verify(valid, checksum=b"0" * 32)
    with pytest.raises(MakerError, match="closing"):
        verify(valid, cancelled=True)
    with zipfile.ZipFile(file, "a") as archive:
        archive.writestr("extra", b"data", compress_type=zipfile.ZIP_LZMA)
    with pytest.raises(MakerError, match="object"):
        bambu.verify_objects(model, file, 1, lambda: False)
    monkeypatch.setattr(toolpath, "SECONDS", -1)
    with pytest.raises(MakerError, match="too long"):
        verify(valid)
    monkeypatch.setattr(toolpath, "MAX_UNPACKED", 100)
    with pytest.raises(MakerError, match="object"):
        verify(valid)


@pytest.mark.parametrize("pattern", [None, "grid", "gyroid"])
def test_bambu_checks_the_effective_infill_before_launch(tmp_path: Path, pattern: str | None) -> None:
    vendor(tmp_path, "Example")
    saved(tmp_path / "Example/process/0.json", {"name": "Fine", "type": "process", "sparse_infill_pattern": "grid"})
    edits = {"sparse_infill_density": 100, **({"sparse_infill_pattern": pattern} if pattern else {})}
    for engine in ("Bambu Studio", "OrcaSlicer"):
        native = Native(bambu.InstalledSlicer(engine, ["studio"], tmp_path))
        if engine == "Bambu Studio":
            with pytest.raises(MakerError, match="99%"):
                native.settings({"name": MODEL}, "PLA", "every_day", process=edits)
        else:
            assert native.settings({"name": MODEL}, "PLA", "every_day", process=edits)
        assert native.settings({"name": MODEL}, "PLA", "every_day", process={**edits, "sparse_infill_density": 99})


@pytest.mark.skipif(sys.platform != "darwin", reason="Mac process groups")
@pytest.mark.parametrize("how", ["exit", "timeout", "close"])
def test_mac_slicer_leaves_no_helper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str) -> None:
    running = bambu.Running()
    child = """from pathlib import Path
import time, signal
signal.signal(signal.SIGTERM, signal.SIG_IGN)
Path('ready').touch()
time.sleep(1)
Path('finished').touch()
"""
    parent = f"""import subprocess, sys, time
from pathlib import Path
subprocess.Popen([sys.executable, "-c", {child!r}])
while not Path('ready').exists():
    time.sleep(0.01)
time.sleep({0 if how == "exit" else 10})
"""
    monkeypatch.setattr(bambu, "LIMIT", 0.7 if how == "timeout" else 5)
    with ThreadPoolExecutor(max_workers=1) as jobs:
        result = jobs.submit(running.run, [sys.executable, "-c", parent], tmp_path)
        until((tmp_path / "ready").exists)
        if how == "close":
            running.close()
        if how == "timeout":
            with pytest.raises(MakerError, match="too long"):
                result.result(timeout=5)
        else:
            assert (result.result(timeout=5) == 0) is (how == "exit")
    running.close()
    time.sleep(1.1)
    assert not (tmp_path / "finished").exists()


@pytest.mark.parametrize("name", ["OrcaSlicer", "Bambu Studio"])
def test_unchanged_mac_profiles_share_one_probe_but_launch_still_verifies(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Even consecutive edits of the same size need distinct timestamps on every test filesystem.
    modified = 1_700_000_000

    def write(path: Path, data: bytes) -> None:
        nonlocal modified
        modified += 2
        path.write_bytes(data)
        os.utime(path, (modified, modified))

    contents = tmp_path.resolve() / "Studio.app/Contents"
    executable = contents / "MacOS/Studio"
    executable.parent.mkdir(parents=True)
    write(executable, b"app")
    plist = contents / "Info.plist"
    write(plist, plistlib.dumps({"CFBundleShortVersionString": "2.5.0"}))
    profiles = contents / "Resources/profiles"
    profiles.mkdir(parents=True)
    profile = profiles / "vendor.json"
    write(profile, b"one")
    calls = []

    def verify(command, **kwargs):
        calls.append(command)
        if profile.read_bytes() == b"bad":
            raise OSError
        if profile.read_bytes() == b"updating":
            write(profile, b"new")

    monkeypatch.setattr(mac.subprocess, "run", verify)

    def probe():
        return bambu.InstalledSlicer(name, [str(executable)], profiles, mac_bundle=True).version(bambu.Running())

    assert probe() == probe() == "2.5.0"
    assert len(calls) == 1
    write(profile, b"bad")
    for _ in range(2):
        with pytest.raises(MakerError, match="verify"):
            probe()
    assert len(calls) == 3
    write(profile, b"two")
    assert probe() == "2.5.0"
    write(executable, b"updated")
    assert probe() == "2.5.0"
    write(plist, plistlib.dumps({"CFBundleShortVersionString": "2.6.0"}))
    assert probe() == "2.6.0"
    assert len(calls) == 6
    write(profile, b"updating")
    with pytest.raises(MakerError, match="changed"):
        probe()
    assert probe() == "2.6.0"
    assert len(calls) == 8

    # An execution must never rely on a cached metadata check.
    def reject(*args, **kwargs):
        raise OSError

    monkeypatch.setattr(mac.subprocess, "run", reject)
    engine = bambu.InstalledSlicer(name, [str(executable)], profiles, mac_bundle=True)
    with pytest.raises(MakerError, match="verify"):
        engine.prepare(b"test", tmp_path, Presets({}, {}, ()), bambu.Running())


def test_mac_signature_checked_before_probe_and_launch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = tmp_path.resolve() / "OrcaSlicer.app/Contents/MacOS/OrcaSlicer"
    engine = bambu.InstalledSlicer("OrcaSlicer", [str(executable)], tmp_path, mac_bundle=True)
    seen = []

    def reject(command, **kwargs):
        seen.append(command)
        raise OSError

    monkeypatch.setattr(mac.subprocess, "run", reject)
    monkeypatch.setattr(bambu.Running, "run", lambda *args: pytest.fail("launched"))
    with pytest.raises(MakerError, match="verify"):
        engine.version(bambu.Running())
    with pytest.raises(MakerError, match="verify"):
        engine.prepare(b"test", tmp_path, Presets({}, {}, ()), bambu.Running())
    assert len(seen) == 2
    assert all(call[0] == "/usr/bin/codesign" and "XQK7C38HH5" in call[-2] and "com.orcaslicer.OrcaSlicer" in call[-2] for call in seen)


@pytest.mark.skipif(sys.platform != "darwin", reason="Mac sandbox")
def test_mac_slicer_can_only_write_inside_its_job(tmp_path: Path) -> None:
    work = tmp_path / "job"
    work.mkdir()
    command = mac.sandbox(Path("/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer"), work)
    assert bambu.Running().run([*command, "/usr/bin/touch", str(work / "inside")], work) == 0
    assert bambu.Running().run([*command, "/usr/bin/touch", str(tmp_path / "outside")], work) != 0
    assert not (tmp_path / "outside").exists()


@pytest.mark.skipif(sys.platform != "darwin", reason="Mac sandbox")
def test_mac_slicer_cannot_connect_to_a_local_listener(tmp_path: Path) -> None:
    sandbox = mac.sandbox(Path("/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer"), tmp_path)
    with socket.create_server(("127.0.0.1", 0)) as listener:
        connect = ["/usr/bin/nc", "-z", "-w", "2", "127.0.0.1", str(listener.getsockname()[1])]
        assert bambu.Running().run(connect, tmp_path) == 0
        assert bambu.Running().run([*sandbox, *connect], tmp_path) != 0
