"""Small, synthetic Orca v2 profiles. No slicer is installed or run by these tests."""

import struct
import zlib
from pathlib import Path

import pytest

from open_maker.printing.slicers.orca_cache import read


def text(value: str) -> bytes:
    data = value.encode()
    return struct.pack("<Q", len(data)) + data


def strings(*values: str) -> bytes:
    return struct.pack("<Q", len(values)) + b"".join(map(text, values))


def packed(body: bytes) -> bytes:
    return struct.pack("<4sIQI", b"ZCRO", 2, len(body), zlib.crc32(body)) + body


def sample(*, presets: bool = False) -> bytes:
    stamps = struct.pack("<I", 2) + text("Test") + text("1.2.3")
    options = strings("nozzle_diameter", "printable_area", "printer_model", "printable_height", "machine_start_gcode",
                      "compatible_printers", "filament_type", "layer_height", "other_enum", "filament_vendor", "textured_plate_temp")
    dictionary = options + struct.pack("<Q11H", 11, 0x4001, 0x4006, 3, 1, 3, 0x4003, 0x4003, 1, 9, 0x4003, 0x4002) + strings("", "normal")
    model = text("Mini") + text("Test Mini") + text("TM") + b"\0" + text("Test") + strings("0.4") + strings("PLA")
    vendor = struct.pack("<Q", 1) + text("Test") * 3 + text("1.2.3") + text("") * 2 + struct.pack("<Q", 1)
    vendors = vendor + model + strings() + text("") * 9 + strings() * 2
    rows = struct.pack("<III", 0, 0, 1)
    if presets:
        # A named enum and an unnamed one each precede a setting we need.
        tail = text("") + strings("template") + text("") + text("true") + text("") * 2 + strings()
        process = text("Normal") + text("") + struct.pack("<IHIHHd", 2, 8, 1, 1, 7, 0.2) + tail
        filament = text("Simple PLA") + text("") + struct.pack("<IHIHiH", 5, 8, 1, 0, -1, 6) + strings("PLA")
        filament += struct.pack("<H", 5) + strings("Mini 0.4") + struct.pack("<H", 9) + strings("Vendor") + struct.pack("<HQi", 10, 1, 65) + tail
        one = struct.pack("<I", 1)
        rows = one + process + one + filament + one
    config = struct.pack("<IHQd", 5, 0, 1, 0.4) + struct.pack("<HQ4d", 1, 2, 0, 0, 180, 175.5)
    config += struct.pack("<H", 2) + text("Test Mini") + struct.pack("<HdH", 3, 120, 4) + text("ignored")
    machine = text("Mini 0.4") + text("machine/x.json") + config + text("base") + strings() + text("") + text("true") + text("") * 2 + strings()
    return stamps + dictionary + vendors + rows + machine + bytes(8)


def test_reads_dimensions_and_defaults_without_importing_machine_commands(tmp_path: Path) -> None:
    file = tmp_path / "Test.opc"
    file.write_bytes(packed(sample()))
    data = read(file)
    assert data["model"][0]["name"] == "Test Mini"
    assert data["model"][0]["default_materials"] == ["PLA"]
    assert data["machine"] == [{
        "name": "Mini 0.4", "inherits": "base", "instantiation": "true", "nozzle_diameter": ["0.4"],
        "printer_model": "Test Mini", "printable_area": ["0x0", "180x175.5"], "printable_height": "120",
    }]
    assert data["process"] == data["filament"] == []


def test_skips_both_enum_encodings_and_keeps_process_and_material_compatibility(tmp_path: Path) -> None:
    file = tmp_path / "Test.opc"
    file.write_bytes(packed(sample(presets=True)))
    data = read(file)
    assert data["process"] == [{"name": "Normal", "layer_height": "0.2", "includes": ["template"], "instantiation": "true"}]
    assert data["filament"] == [{
        "name": "Simple PLA", "textured_plate_temp": ["65"], "filament_vendor": ["Vendor"], "filament_type": ["PLA"], "compatible_printers": ["Mini 0.4"],
        "includes": ["template"], "instantiation": "true",
    }]


def test_reads_packed_reach_for_each_extruder(tmp_path: Path) -> None:
    file = tmp_path / "Test.opc"
    data = sample().replace(text("machine_start_gcode"), text("extruder_printable_area"))
    data = data.replace(struct.pack("<4H", 3, 1, 3, 0x4003), struct.pack("<4H", 3, 1, 0x400a, 0x4003))
    areas = struct.pack("<Q", 2) + b"".join(struct.pack("<Q4d", 2, x, 0, 180, 175.5) for x in [0, 20.5])
    file.write_bytes(packed(data.replace(text("ignored"), areas)))
    assert read(file)["machine"][0]["extruder_printable_area"] == ["0x0,180x175.5", "20.5x0,180x175.5"]


def test_refuses_damaged_unsupported_or_ambiguous_profiles(tmp_path: Path) -> None:
    file = tmp_path / "Test.opc"
    body = sample()
    packet = packed(body)
    for invalid in (
        b"", packet[:18], packet[:-1], packet + b"x", packet[:-1] + b"x",
        b"????" + packet[4:], packet[:4] + struct.pack("<I", 3) + packet[8:],
        packed(struct.pack("<I", 3) + body[4:]), packed(body[:-1]), packed(body + b"?"),
        packed(body.replace(text("Test"), text("Other"))),
        packed(body[:4] + b"\xff" * 8 + body[12:]),
        packed(body.replace(text("true"), text("invalid"))),
        packed(body.replace(struct.pack("<IHQd", 5, 0, 1, 0.4), struct.pack("<IHQd", 5, 20, 1, 0.4))),
        packed(body.replace(struct.pack("<d", 0.4), struct.pack("<d", float("nan")))),
        packed(body.replace(struct.pack("<QH", 11, 0x4001), struct.pack("<QH", 11, 0x4002))),
    ):
        file.write_bytes(invalid)
        with pytest.raises(ValueError):
            read(file)


def test_read_setting_id_for_matching_bambu_swatches(tmp_path: Path) -> None:
    file = tmp_path / "Test.opc"
    body = sample(presets=True).replace(text("true") + text("") * 2, text("true") + text("GFSA01_04") + text(""))
    file.write_bytes(packed(body))
    assert read(file)["filament"][0]["setting_id"] == "GFSA01_04"

def test_process_choice_is_read_by_name_from_the_vendor_dictionary(tmp_path: Path) -> None:
    file = tmp_path / "Test.opc"
    body = sample(presets=True).replace(text("other_enum"), text("seam_position")).replace(text("normal"), text("back"))
    file.write_bytes(packed(body))
    assert read(file)["process"][0]["seam_position"] == "back"
