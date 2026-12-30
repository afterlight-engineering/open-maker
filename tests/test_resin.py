"""Saturn slicing and checks through the local Open Maker session."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import BinaryIO

import pytest
from conftest import Ask
from test_designs import box_of
from test_parts import kept_in
from test_plugins import until
from test_printers import A1, SATURN, a_block

from open_maker.engine.errors import MakerError
from open_maker.engine.stl import read_stl_bytes
from open_maker.parts.named import Part
from open_maker.printers import printer
from open_maker.printing import resin_checks
from open_maker.printing.slicers import bambu, resin
from open_maker.server import Maker

OTHER = "Elegoo Saturn 4 Ultra 16K"
ESTIMATE = "/api/slicing/estimate"
GOO = b"V3.0\x07\x00\x00\x00DLP\x00" + bytes(200_000) + b"\x07\x00\x00\x00DLP\x00"
# Captured from UVtoolsCmd 7.2.4 on one plate with a floating block, a closed
# hollow sphere and a cup, sliced without supports to preserve the defects.
FAULTS = """Opening file part.goo: Done in 1.47s
Detecting issues: Done in 0.28s
Issues: 3
Island, 30, 20034px², {X=6207,Y=2497,Width=159,Height=126}
ResinTrap, 12-67  (56), 1333271px³, {X=5765,Y=2563,Width=148,Height=119}
SuctionCup, 12-79  (68), 6342968px³, {X=5075,Y=2434,Width=212,Height=169}
"""
PROPERTIES = f"""ResolutionX: 11520
ResolutionY: 5120
LayerHeight: 0.05
DisplayWidth: 218.88
DisplayHeight: 122.88
MachineZ: 220
DisplayMirror: Horizontally
LayerCount: 80
MachineName: {SATURN}
"""


def test_resin_checks_use_heights_of_the_affected_layers() -> None:
    rows = resin_checks.measured(FAULTS, 80)
    assert [row["id"] for row in rows] == ["islands", "resin_traps", "suction"]
    assert all(row["status"] == "look" for row in rows)
    assert [row["says"] for row in rows] == [f"At {span} mm above the plate." for span in ("1.55", "0.65–3.4", "0.65–4")]
    assert all(row["status"] == "good" for row in resin_checks.measured("Issues: 0\n", 80))


@pytest.mark.parametrize("bad", ["", "Exception", "Issues: 1", "Issues: 0\nunexpected", "Issues: 1\nUnknown, 0, x",
                                 "Issues: 1\nIsland, 80, x", "Issues: 1\nIsland, 2-5  (1), x", "Issues: 1\nEmptyLayer, 2, x"])
def test_an_incomplete_or_unexpected_report_never_counts_as_good(bad: str) -> None:
    with pytest.raises(MakerError):
        resin_checks.measured(bad, 80)


def test_local_slice_and_download_are_bound_to_the_design_and_printer(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 20, 20, 1)
    given = {"design": design.id, "number": 1}
    assert ask("/api/printer", {"name": A1})[0] == 200
    assert ask("/api/printer", {"name": SATURN, "design": design.id})[0] == 200
    assert "0.4 mm" in printer.for_the_ai(printer.listed()[SATURN])
    assert "drain" in printer.for_the_ai(printer.listed()[SATURN])
    assert "resin" not in printer.for_the_ai(printer.listed()[A1]).lower()
    assert "display_pixels_x = 15120" in resin.profile(OTHER) and "display_pixels_y = 6230" in resin.profile(OTHER)
    monkeypatch.setattr(resin, "tools", lambda: (["prusa"], ["uv"]))
    assert ask("/api/slicing/slicers", given)[1]["data"]["slicers"][0]["installed"]
    calls = []

    def run(self: bambu.Running, args: list[str], work: Path, *, stdout: BinaryIO | None = None) -> int:
        calls.append(work)
        if args[0] == "prusa":
            assert "--export-sla" in args
            config = (work / "saturn.ini").read_text()
            x = 11520 if len(calls) == 1 else 15120
            assert f"display_pixels_x = {x}" in config and "supports_enable = 1" in config
            assert read_stl_bytes((work / "part.stl").read_bytes())[0] == "binary"
            with zipfile.ZipFile(work / "part.sl1", "w") as archive:
                for index in range(80):
                    archive.writestr(f"part{index:05}.png", b"image")
        elif "convert" in args:
            (work / "part.goo").write_bytes(GOO)
        elif "print-properties" in args:
            assert stdout
            stdout.write(PROPERTIES.encode())
        else:
            assert stdout and {"print-issues", "--islands", "--resin-traps", "--suction-cups"}.issubset(args)
            stdout.write(FAULTS.encode())
        return 0

    monkeypatch.setattr(bambu.Running, "run", run)
    rows = ask("/api/check", given)[1]["data"]["rows"]
    assert "hangs" not in {row["id"] for row in rows}
    assert rows[-3:] == resin_checks.pending()
    assert ask("/api/check/supports", given)[1]["data"] == {"supports": None}
    assert not calls
    status, reply = ask(ESTIMATE, {**given, "slicer": resin.NAME})
    assert status == 200, reply
    data = reply["data"]
    assert data["layers"] == 80 and data["rows"] == ask("/api/check", given)[1]["data"]["rows"][-3:]
    assert len(calls) == 4 and not calls[0].exists()
    url = data["download"]
    assert ask(url) == (200, GOO)
    assert ask(url, Cookie="unknown")[0] == 403
    assert ask(url, Origin="https://elsewhere.example")[0] == 403
    assert ask("/api/slicing/resin/../part.stl")[0] == 404
    assert ask("/api/printer", {"name": OTHER, "design": design.id})[0] == 200
    assert ask(url)[0] == 404
    assert ask("/api/check", given)[1]["data"]["rows"][-3:] == resin_checks.pending()
    assert ask(ESTIMATE, given)[1]["error"]["code"] == "resin_report"
    assert ask("/api/printer", {"name": SATURN, "design": design.id})[0] == 200
    assert ask(url)[0] == 404
    monkeypatch.setenv("OPEN_MAKER_HOSTED", "1")
    assert ask(ESTIMATE, given)[0] == ask(url)[0] == 404


def test_resin_requires_a_specific_machine_and_local_programs(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 20, 20, 20)
    given = {"design": design.id, "number": 1}
    monkeypatch.setattr(resin, "tools", lambda: (None, None))
    assert ask("/api/printer", {"size": [100, 100, 200], "kind": "resin"})[0] == 200
    assert ask(ESTIMATE, given)[1]["error"]["code"] == "resin_printer"
    assert ask("/api/printer", {"name": SATURN})[0] == 200
    assert ask(ESTIMATE, given)[1]["error"]["code"] == "slicer_missing"
    for wrong in ({"slicer": "Bambu Studio"}, {"appimage": "/tmp/run"}, {"plate": True}, {"background": "yes"}):
        assert ask(ESTIMATE, {**given, **wrong})[0] == 422
    assert ask("/api/printing/slice", {**given, "slicer": resin.NAME})[0] == 422
    tall = a_block(maker, 10, 10, 221)
    assert ask(ESTIMATE, {**given, "design": tall.id})[1]["error"]["code"] == "too_large"


def test_only_measured_plates_count_and_failing_to_reslice_clears_results(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    design = kept_in(maker, (Part("A", box_of((0, 0, 0), (150, 100, 5))), Part("B", box_of((0, 0, 5), (150, 100, 10)))))
    given = {"design": design.id, "number": 1}
    assert ask("/api/printer", {"name": SATURN})[0] == 200
    assert ask(ESTIMATE, given)[1]["error"]["code"] == "choose_plate"

    def measure(model: bytes, *_: object) -> tuple[bytes, int, list[resin_checks.Row]]:
        assert len(read_stl_bytes(model)[1]) == 12
        return GOO, 80, resin_checks.measured("Issues: 0", 80)

    monkeypatch.setattr(resin, "slice_plate", measure)
    first = ask(ESTIMATE, {**given, "plate": 1})[1]["data"]
    assert first["parts"] == ["A"]
    assert "Plate 2" in ask("/api/check", given)[1]["data"]["rows"][-1]["says"]
    assert ask(ESTIMATE, {**given, "plate": 2})[1]["data"]["parts"] == ["B"]
    assert ask(first["download"])[0] == 404
    assert all(row["status"] == "good" for row in ask("/api/check", given)[1]["data"]["rows"][-3:])

    def failed(*_: object) -> None:
        raise resin_checks.invalid()

    monkeypatch.setattr(resin, "slice_plate", failed)
    assert ask(ESTIMATE, {**given, "plate": 2})[0] == 422
    assert all(row["status"] == "look" for row in ask("/api/check", given)[1]["data"]["rows"][-3:])


def test_another_profile_or_a_changed_layer_count_is_rejected() -> None:
    for bad in ("LayerCount", "MachineName", "ResolutionY", "LayerHeight", "DisplayMirror"):
        with pytest.raises(MakerError):
            resin._verify(PROPERTIES.replace(bad, "missing"), SATURN, 80)
    with pytest.raises(MakerError):
        resin._verify(PROPERTIES, SATURN, 79)


def test_changed_mesh_cannot_use_an_old_report_or_download(ask: Ask, maker: Maker, monkeypatch: pytest.MonkeyPatch) -> None:
    design = a_block(maker, 10, 10, 10)
    mesh = maker.designs.version(design, 1).folder / "part.stl"
    given = {"design": design.id, "number": 1}
    assert ask("/api/printer", {"name": SATURN})[0] == 200

    def measure(*_: object) -> tuple[bytes, int, list[resin_checks.Row]]:
        return GOO, 80, resin_checks.measured("Issues: 0", 80)

    monkeypatch.setattr(resin, "slice_plate", measure)
    ticket = ask(ESTIMATE, {**given, "background": True})[1]["data"]
    until(lambda: ask("/api/slicing/status", ticket)[1]["data"]["state"] == "done")
    url = ask("/api/slicing/status", ticket)[1]["data"]["result"]["download"]
    assert ask("/api/check", given)[1]["data"]["rows"][-3:] != resin_checks.pending()
    large = a_block(maker, 300, 300, 300)
    mesh.write_bytes(maker.designs.version(large, 1).stl)
    rows = ask("/api/check", given)[1]["data"]["rows"]
    assert next(row for row in rows if row["id"] == "fits")["status"] == "look"
    assert rows[-3:] == resin_checks.pending()
    assert ask(url)[0] == 404
    assert ask(ESTIMATE, given)[1]["error"]["code"] == "too_large"
    mesh.write_bytes(b"broken")
    assert ask(url)[0] == 404
    assert ask(ESTIMATE, given)[1]["error"]["code"] == "bad_mesh"


def test_resin_rejects_partial_archives_and_misdirected_output(tmp_path: Path) -> None:
    archive = tmp_path / "part.sl1"
    with zipfile.ZipFile(archive, "w") as out:
        out.writestr("part00000.png", b"first")
        out.writestr("part00002.png", b"third")
    with pytest.raises(MakerError):
        resin._layers(archive)
    outside = tmp_path / "outside.goo"
    outside.write_bytes(GOO)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(MakerError):
        resin._output(work, "../outside.goo")
    (work / "part.goo").touch()
    with pytest.raises(MakerError):
        resin._output(work, "part.goo")
