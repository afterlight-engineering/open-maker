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
    overview = reader.read(plate)
    assert [layer["height"] for layer in overview["layers"]] == list(range(1, 16))
    assert overview.get("stride", 1) > 1 and overview["layers"][-1]["paths"]
    assert sum(len(path) // 6 for layer in overview["layers"] for path in layer["paths"].values()) <= 8
    for n in (7, 1, 15, 3):
        layer, = reader.read(plate, str(n))["layers"]
        assert layer == {"height": n, "paths": {"Outer wall": [n-1, n-1, n, n, n-1, n], "Travel": [n, n-1, n, n, n, n]},
                         "moves": [("Outer wall", 1), ("Travel", 1)]}
    for invalid in ("-1", "16", "0", "other"):
        with pytest.raises(MakerError):
            reader.read(plate, invalid)


def test_size_limits_still_apply_to_individual_layers_and_unpacked_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "big.gcode"
    path.write_bytes(b";Z:1\nM83\nG1 X1 E1\nG1 X2 E1\n")
    reader = toolpaths.Preview()
    monkeypatch.setattr(toolpaths, "MAX_SEGMENTS", 1)
    with pytest.raises(MakerError):
        reader.read(path)
    monkeypatch.setattr(toolpaths, "MAX_SEGMENTS", 3)
    monkeypatch.setattr(toolpaths, "MAX_BYTES", 5)
    with pytest.raises(MakerError):
        reader.read(path)


def test_layer_index_tracks_the_right_job_and_limits_browser_buffers(tmp_path: Path) -> None:
    reader = toolpaths.Preview()
    first = tmp_path / "first.gcode"
    second = tmp_path / "second.gcode"
    first.write_text("M83\n;Z:1\nG1 X1 E1\n;Z:2\nG1 X2 E1\n")
    second.write_text("M83\n;Z:1\nG1 X9 E1\n")
    indexed = reader.read(first)
    reader.read(second)
    assert reader.read(first, "2")["layers"] == indexed["layers"][1:]
    second.write_text("M83\n;Z:1\n" + "".join(f";TYPE:role {n}\nG1 X{n} E1\n" for n in range(1, 201)))
    with pytest.raises(MakerError):
        reader.read(second)


@pytest.mark.parametrize("code", [b"\xff", b";Z:bad\n", b";Z:1\nG1 X1\n", b"G20\n;Z:1\nG1 X1 E1\n"])
def test_unsupported_or_invalid_gcode_never_returns_an_empty_success(tmp_path: Path, code: bytes) -> None:
    file = tmp_path / "invalid.gcode"
    file.write_bytes(code)
    with pytest.raises(MakerError):
        toolpaths.Preview().read(file)


def test_an_invalid_archive_member_has_no_preview(tmp_path: Path) -> None:
    data = b";Z:1\nG1 X1 E1\n"
    file = tmp_path / "slice.gcode.3mf"
    with ZipFile(file, "w") as archive:
        archive.writestr("Metadata/plate_1.gcode", data)
    file.write_bytes(file.read_bytes().replace(data, data.replace(b"X1", b"X2")))
    with pytest.raises(MakerError):
        toolpaths.Preview().read(file)
