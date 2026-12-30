"""The layer slider should still inspect a large sliced file."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from open_maker.engine.errors import MakerError
from open_maker.printing import toolpaths


def test_large_slice_streams_all_heights_and_can_fetch_an_exact_layer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plate = tmp_path / "large.gcode.3mf"
    with ZipFile(plate, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("Metadata/plate_1.gcode", (b";" + b"x" * 4096 + b"\n") * 4096 + b"G91\nM83\n" + b"".join(
            f"; Z_HEIGHT: {n}\nG1 Z1\n; FEATURE: Outer wall\nG1 X1 E1\nG1 Y1\n".encode() for n in range(1, 16)))
    monkeypatch.setattr(toolpaths, "MAX_SEGMENTS", 8)
    reader = toolpaths.Preview()
    overview = reader.read(plate.read_bytes(), plate.name, plate.name)
    assert [layer["height"] for layer in overview["layers"]] == list(range(1, 16))
    assert overview.get("stride", 1) > 1 and overview["layers"][-1]["paths"]
    assert sum(len(path) // 6 for layer in overview["layers"] for path in layer["paths"].values()) <= 8
    for n in (7, 1, 15, 3):
        layer, = reader.read(plate.read_bytes(), plate.name, plate.name, str(n))["layers"]
        assert layer == {"height": n, "paths": {"Outer wall": [n-1, n-1, n, n, n-1, n], "Travel": [n, n-1, n, n, n, n]},
                         "moves": [("Outer wall", 1), ("Travel", 1)]}
    for invalid in ("-1", "16", "0", "other"):
        with pytest.raises(MakerError):
            reader.read(plate.read_bytes(), plate.name, plate.name, invalid)


def test_size_limits_still_apply_to_individual_layers_and_unpacked_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "big.gcode"
    path.write_bytes(b";Z:1\nM83\nG1 X1 E1\nG1 X2 E1\n")
    reader = toolpaths.Preview()
    monkeypatch.setattr(toolpaths, "MAX_SEGMENTS", 1)
    with pytest.raises(MakerError):
        reader.read(path.read_bytes(), path.name, path.name)
    monkeypatch.setattr(toolpaths, "MAX_SEGMENTS", 3)
    monkeypatch.setattr(toolpaths, "MAX_LAYER_SEGMENTS", 1)
    with pytest.raises(MakerError):
        reader.read(path.read_bytes(), path.name, path.name)
    monkeypatch.setattr(toolpaths, "MAX_LAYER_SEGMENTS", 3)
    monkeypatch.setattr(toolpaths, "MAX_BYTES", 5)
    with pytest.raises(MakerError):
        reader.read(path.read_bytes(), path.name, path.name)


def test_layer_index_tracks_the_right_job_and_limits_browser_buffers(tmp_path: Path) -> None:
    reader = toolpaths.Preview()
    first = tmp_path / "first.gcode"
    second = tmp_path / "second.gcode"
    first.write_text("M83\n;Z:1\nG1 X1 E1\n;Z:2\nG1 X2 E1\n")
    second.write_text("M83\n;Z:1\nG1 X9 E1\n")
    indexed = reader.read(first.read_bytes(), first.name, first.name)
    reader.read(second.read_bytes(), second.name, second.name)
    assert reader.read(first.read_bytes(), first.name, first.name, "2")["layers"] == indexed["layers"][1:]
    second.write_text("M83\n;Z:1\n" + "".join(f";TYPE:role {n}\nG1 X{n} E1\n" for n in range(1, 201)))
    with pytest.raises(MakerError):
        reader.read(second.read_bytes(), second.name, second.name)


@pytest.mark.parametrize("code", [b"\xff", b";Z:bad\n", b";Z:1\nG1 X1\n", b"G20\n;Z:1\nG1 X1 E1\n"])
def test_unsupported_or_invalid_gcode_never_returns_an_empty_success(tmp_path: Path, code: bytes) -> None:
    file = tmp_path / "invalid.gcode"
    file.write_bytes(code)
    with pytest.raises(MakerError):
        toolpaths.Preview().read(file.read_bytes(), file.name, file.name)


def test_an_invalid_archive_member_has_no_preview(tmp_path: Path) -> None:
    data = b";Z:1\nG1 X1 E1\n"
    file = tmp_path / "slice.gcode.3mf"
    with ZipFile(file, "w") as archive:
        archive.writestr("Metadata/plate_1.gcode", data)
    file.write_bytes(file.read_bytes().replace(data, data.replace(b"X1", b"X2")))
    with pytest.raises(MakerError):
        toolpaths.Preview().read(file.read_bytes(), file.name, file.name)

def test_path_widths_follow_extrusions_and_survive_individual_layer_requests(tmp_path: Path) -> None:
    file = tmp_path / "plate.gcode"
    file.write_bytes(b"M83\n;Z_HEIGHT:0.2\n;FEATURE:Wall\n;LINE_WIDTH:0.48\nG1 X1 E1\nG1 X2\n"
                     b";LINE_WIDTH:0.42\nG1 X3 E1\n;Z:0.4\n;TYPE:Wall\nG1 X4 E1\n;WIDTH:0.55\nG1 X5 E1\n")
    reader = toolpaths.Preview()
    first, second = reader.read(file.read_bytes(), file.name, file.name)["layers"]
    assert first.get("widths") == {"Wall": [0.48, 0.42]}
    assert second.get("widths") == {"Wall": [0.42, 0.55]}
    assert reader.read(file.read_bytes(), file.name, file.name, "2")["layers"] == [second]


def test_motion_commands_are_indexed_only_for_the_requested_layer(tmp_path: Path) -> None:
    path = tmp_path / "two.gcode"
    path.write_text("M83\n;Z:0.2\nG1 X1 E1\n;Z:0.4\nG1 Z0.4\nG1 X2 E1 ; private note\nG3 X4 Y0 I1 J0 E2\nG1 X5\n")
    reader = toolpaths.Preview()
    assert "commands" not in reader.read(path.read_bytes(), path.name, path.name)
    result = reader.read(path.read_bytes(), path.name, path.name, "2")
    assert result["commands"] == [(1, 6, "G1 X2 E1"), (37, 7, "G3 X4 Y0 I1 J0 E2"), (38, 8, "G1 X5")]
    assert sum(n for _, n in result["layers"][0]["moves"]) == 38
    assert reader.read(path.read_bytes(), path.name, path.name, "1")["commands"] == [(1, 3, "G1 X1 E1")]


def test_live_layer_endings_match_source_commands_even_when_paths_are_thinned(monkeypatch: pytest.MonkeyPatch) -> None:
    code = b"M83\nG91\n" + b"".join(
        f";Z:{z}\nG1 Z1\nG1 X1 E1 ; private note\nG3 X2 Y0 I1 J0 E2\nG1 X1\n".encode() for z in range(1, 12))
    monkeypatch.setattr(toolpaths, "MAX_SEGMENTS", 110)
    reader = toolpaths.Preview()
    overview = reader.read(code, "part.gcode", "job")
    assert overview["stride"] > 1
    for layer, ending in enumerate(overview["endings"], start=1):
        assert ending["count"] == 3
        assert ending["moves"] == reader.read(code, "part.gcode", "job", str(layer))["commands"]
    long = b"M83\nG91\n;Z:1\n" + b"G1 X1 E1\n" * 100
    last = reader.read(long, "long.gcode", "two")["endings"][0]
    assert last["count"] == 100 and len(last["moves"]) == 24
    assert last["moves"][-1] == (100, 103, "G1 X1 E1")


def test_detailed_round_walls_keep_every_layer_in_the_overview() -> None:
    # Small circular supports alongside curved walls can make hundreds of
    # thousands of drawing segments from just a few thousand G-code moves.
    code = b"M83\n" + b"".join(
        f";Z:{n / 5}\nG1 Z{n / 5}\n;TYPE:Outer wall\nG2 I38 E1\n;TYPE:Support\n".encode()
        + b"".join(f"G1 X{x}\nG2 I1 E1\n".encode() for x in range(1, 10))
        + b"G1 X0\n" for n in range(1, 451))
    reader = toolpaths.Preview()
    result = reader.read(code, "cup.gcode", "cup")
    assert len(result["layers"]) == 450 and result.get("stride", 1) == 1
    assert all({"Outer wall", "Support"} <= layer["paths"].keys() for layer in result["layers"])
    assert result["layers"][24] == reader.read(code, "cup.gcode", "cup", "25")["layers"][0]
