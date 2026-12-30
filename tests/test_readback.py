"""The final G-code can disagree with the settings sent to a slicer."""

from io import BytesIO
from zipfile import ZipFile

import pytest

from open_maker.engine.errors import MakerError
from open_maker.printing import readback

PROCESS = {"layer_height": 0.12, "wall_loops": 2, "sparse_infill_density": 15}
SUMMARY = {"process": PROCESS, "layers": 3}
CODE = b"""; CONFIG_BLOCK_START
; layer_height = 0.12
; wall_loops = 2
; sparse_infill_density = 15%
; initial_layer_print_height = 0.10
; CONFIG_BLOCK_END
; EXECUTABLE_BLOCK_START
G90
M83
G1 Z5 X3 E5
; CHANGE_LAYER
; Z_HEIGHT: 0.10
G1 Z.50
G1 Z.10
G1 X2 E.1 ; private note
; CHANGE_LAYER
; Z_HEIGHT: 0.22
G1 Z.22
G2 X4 Y0 I1 J0 E.2
; CHANGE_LAYER
; Z_HEIGHT: 0.34
G1 Z.34
G1 Y1 E.1
; MACHINE_END_GCODE_START
G1 Z200 X10 E1
; EXECUTABLE_BLOCK_END
"""


def packed(code: bytes) -> bytes:
    file = BytesIO()
    with ZipFile(file, "w") as archive:
        archive.writestr("Metadata/plate_1.gcode", code)
    return file.getvalue()


@pytest.mark.parametrize("code", [CODE, CODE.replace(b"; Z_HEIGHT: ", b";Z:").replace(b"; CHANGE_LAYER", b";LAYER_CHANGE")])
def test_native_layer_formats_first_layer_and_arc(code: bytes) -> None:
    assert readback.check(packed(code), "plate.gcode.3mf", SUMMARY) == {
        "status": "match", "settings": PROCESS, "layers": 3, "extruding_layers": 3,
        "first_layer_mm": 0.1, "layer_step_mm": 0.12, "issues": [],
    }


def test_detect_different_exported_process_and_layer_count() -> None:
    edited = {"layer_height": 0.2, "wall_loops": 4, "sparse_infill_density": 20}
    result = readback.check(packed(CODE), "p.3mf", {"process": edited, "layers": 4})
    assert result["status"] == "mismatch"
    assert set(result["issues"]) >= {*PROCESS, "layer_count"}
    assert result["settings"] == PROCESS


def test_layer_markers_alone_are_not_evidence_of_the_distance_between_extrusions() -> None:
    code = CODE.replace(b"G1 Z.22", b"G1 Z.3").replace(b"G1 Z.34", b"G1 Z.5")
    result = readback.check(packed(code), "p.3mf", SUMMARY)
    assert result["status"] == "mismatch"
    assert "layer_spacing" in result["issues"]
    assert result["layer_step_mm"] == 0.2


def test_absolute_e_reset_retractions_and_pure_prime_are_not_extrusions() -> None:
    code = CODE.replace(b"M83", b"M82").replace(b"G1 Z.10", b"G1 Z.10\nG92 E0")
    code = code.replace(b"G1 Y1 E.1", b"G1 E1\nG1 X4 E1.1\nG1 Y1 E.1")
    result = readback.check(packed(code), "p.3mf", SUMMARY)
    assert result["status"] == "incomplete"
    assert "extrusion_missing" in result["issues"] and result["extruding_layers"] == 2


@pytest.mark.parametrize("code", [
    CODE.replace(b"15%", b"15% private"), CODE.replace(b"2\n;", b"2\n; wall_loops = 3\n;"),
    CODE.replace(b"CONFIG_BLOCK_END", b"unknown"), CODE.replace(b"0.12", b"NaN"),
    CODE.replace(b"0.12", b"1" * 10_000), CODE.replace(b"0.12", b"0.12 private"),
])
def test_missing_or_ambiguous_settings_are_not_guessed_or_echoed(code: bytes) -> None:
    result = readback.check(packed(code), "p.3mf", SUMMARY)
    assert result["status"] == "incomplete"
    assert "settings_missing" in result["issues"]
    assert "private" not in str(result)


def test_variable_and_raft_spacing_do_not_claim_a_definite_mismatch() -> None:
    for code in (CODE.replace(b"G1 Z.34", b"G1 Z.36"), CODE.replace(b"; layer_height", b"; raft_layers = 3\n; layer_height")):
        result = readback.check(packed(code), "p.3mf", SUMMARY)
        assert result["status"] == "incomplete"
        assert "spacing_unknown" in result["issues"]
        assert "layer_step_mm" not in result


def test_missing_layers_and_corruption_after_the_last_move() -> None:
    result = readback.check(packed(b"; private"), "p.3mf", SUMMARY)
    assert result["status"] == "incomplete" and "layers_missing" in result["issues"]
    archive = packed(CODE + b";padding\n" * 4096 + b";tail")
    with pytest.raises(MakerError, match="preview"):
        readback.check(archive.replace(b";tail", b";fail"), "p.3mf", SUMMARY)


@pytest.mark.parametrize("change", [b"G20", b"G1 Z20000"])
def test_unmeasurable_motion_is_reported_without_losing_the_slice(change: bytes) -> None:
    result = readback.check(packed(CODE.replace(b"G1 Z.50", change)), "p.3mf", SUMMARY)
    assert result["status"] == "incomplete"
    assert "spacing_unknown" in result["issues"]


def test_settings_outside_the_config_block_do_not_count() -> None:
    code = CODE.replace(b"; wall_loops = 2", b"; wall_loops = 4") + b"; wall_loops = 2\n"
    result = readback.check(packed(code), "p.3mf", SUMMARY)
    assert result["status"] == "mismatch"
    assert result["issues"] == ["wall_loops"]


@pytest.mark.parametrize("feature", [b"; FEATURE: Support interface", b";TYPE:Support material"])
def test_supports_need_an_extruding_move_and_the_exported_flag(feature: bytes) -> None:
    code = CODE.replace(b"; CONFIG_BLOCK_END", b"; enable_support = 1\n; CONFIG_BLOCK_END")
    code = code.replace(b"G1 Z.10", feature + b"\nG1 Z.10").replace(b"G1 Z.22", b"; FEATURE: Outer wall\nG1 Z.22")
    summary = {**SUMMARY, "supports": True}
    result = readback.check(packed(code), "p.3mf", summary)
    assert result["status"] == "match" and result["support_layers"] == 1
    wrong = readback.check(packed(code), "p.3mf", {**summary, "supports": False})
    assert wrong["status"] == "mismatch" and "enable_support" in wrong["issues"]
    travel = code.replace(b"G1 X2 E.1", b"G1 X2\n; FEATURE: Outer wall\nG1 X3 E.1")
    missing = readback.check(packed(travel), "p.3mf", summary)
    assert missing["support_layers"] == 0 and "support_paths_missing" in missing["issues"]
    assert missing["status"] == "incomplete"
