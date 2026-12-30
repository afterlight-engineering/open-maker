"""Explicit local integration test. Both installed engines must produce a file."""

import os
import zipfile
from io import BytesIO

import pytest
from test_designs import box_of
from test_parts import Part, kept_in
from test_printers import A1, a_block

from open_maker.server import Maker
from open_maker.words import understood


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires installed A1 profiles")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_installed_nozzle_applies_to_profiles_and_export(maker: Maker, slicer: str) -> None:
    maker.post("/api/printer", {"name": A1})
    design = a_block(maker, 30, 30, 5)
    try:
        jobs = set()
        for diameter, layer in [(0.2, 0.1), (0.6, 0.2), (0.8, 0.24)]:
            request = {"design": design.id, "number": 1, "slicer": slicer, "printer": A1, "material": "PLA", "nozzle": diameter}
            choices = maker.post("/api/printing/filaments", request)
            assert choices["layer_height"]["min"] <= layer <= choices["layer_height"]["max"]
            profile = next(row for row in choices["filaments"] if row["material"] == "PLA")
            request["filament_profile"] = profile["name"]
            assert maker.post("/api/printing/plates", request)["nozzle"] == diameter
            result = maker.post("/api/printing/slice", dict(request, process={"layer_height": layer}))
            with zipfile.ZipFile(BytesIO(maker.slicing.read(result["job"]))) as archive:
                project = understood(archive.read("Metadata/project_settings.config"))
                assert project["nozzle_diameter"] == [str(diameter)]
                assert float(project["layer_height"]) == layer
                defaults = choices["defaults"]
                assert {"top_shell_layers", "outer_wall_speed", "fuzzy_skin", "seam_position"} <= defaults.keys()
                for key, value in defaults.items():
                    raw = project[key]
                    actual = raw[0] if isinstance(raw, list) else raw
                    assert (actual if isinstance(value, str) else float(actual)) == value, key
            jobs.add(result["job"])
        assert len(jobs) == 3
    finally:
        maker.slicing.close()


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires installed X2D profiles")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_x2d_single_filament_with_two_equal_nozzles(maker: Maker, slicer: str) -> None:
    model = "Bambu Lab X2D"
    maker.post("/api/printer", {"name": model, "slicer": slicer, "kind": "filament", "size": [256, 256, 256]})
    request = {"design": a_block(maker, 30, 30, 5).id, "number": 1, "slicer": slicer, "printer": model, "material": "PLA"}
    try:
        profile = maker.post("/api/printing/filaments", request)["filaments"][0]
        result = maker.post("/api/printing/slice", dict(request, filament_profile=profile["name"]))
        assert result["profile"]["printer"] == model and result["layers"] > 0
        with zipfile.ZipFile(BytesIO(maker.slicing.read(result["job"]))) as archive:
            project = understood(archive.read("Metadata/project_settings.config"))
            assert project["nozzle_diameter"] == ["0.4", "0.4"]
            assert project["filament_type"] == ["PLA"]
            assert b"G1 X" in archive.read("Metadata/plate_1.gcode")
    finally:
        maker.slicing.close()


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires both local slicer installations")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_installed_slicer_keeps_both_print_orientations_and_positions(maker: Maker, slicer: str) -> None:
    maker.post("/api/printer", {"name": A1})
    design = kept_in(maker, (Part("Base", box_of((0, 0, 0), (35, 24, 5))),
                             Part("Side", box_of((0, 0, 5), (4, 23, 34)), "left")))
    request = {"design": design.id, "number": 1, "slicer": slicer, "material": "PLA",
               "process": {"layer_height": 0.2, "wall_loops": 3}}
    try:
        result = maker.post("/api/printing/slice", request)
        assert result["profile"]["printer"] == A1 and result["layers"] == 25
        assert result["seconds"] > 0 and result["grams"] > 0
        with zipfile.ZipFile(BytesIO(maker.slicing.read(result["job"]))) as archive:
            assert b"G1 X" in archive.read("Metadata/plate_1.gcode")
            settings = understood(archive.read("Metadata/project_settings.config"))
            assert settings["wall_loops"] == "3" and settings["nozzle_diameter"] == ["0.4"]
            plate = understood(archive.read("Metadata/plate_1.json"))
            bounds = {part["name"]: part["bbox"] for part in plate["bbox_objects"]}
            assert set(bounds) == {"Base", "Side"}
            assert bounds["Base"] == pytest.approx([110.5, 102, 145.5, 126], abs=0.001)
            assert bounds["Side"] == pytest.approx([113.5, 131, 142.5, 154], abs=0.001)
        assert maker.post("/api/printing/slice", request)["job"] == result["job"]
    finally:
        maker.slicing.close()


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires both local slicer installations")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
@pytest.mark.parametrize("printer", ["Creality Ender-3 V2", "Creality K1", "Elegoo Neptune 4", "Bambu Lab P1S"])
def test_multipart_factory_profiles(maker: Maker, slicer: str, printer: str) -> None:
    maker.post("/api/printer", {"name": printer})
    design = kept_in(maker, (Part("Base", box_of((0, 0, 0), (35, 24, 5))),
                             Part("Side", box_of((0, 0, 5), (4, 23, 34)), "left")))
    try:
        result = maker.post("/api/printing/slice", {"design": design.id, "number": 1, "slicer": slicer})
        assert result["profile"]["printer"] == printer
        with zipfile.ZipFile(BytesIO(maker.slicing.read(result["job"]))) as archive:
            plate = understood(archive.read("Metadata/plate_1.json"))
            assert {part["name"] for part in plate["bbox_objects"]} == {"Base", "Side"}
    finally:
        maker.slicing.close()


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires both local slicer installations")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_short_bridge_with_forced_supports(maker: Maker, slicer: str) -> None:
    from test_slicing_plates import bridge

    from open_maker.engine import Drawing
    from open_maker.engine.geometry import binary_stl

    maker.post("/api/printer", {"name": A1})
    design = maker.designs.new("Bridge")
    mesh = bridge(2)
    maker.designs.add(design, Drawing("PARAMS = {}", {}, {}, mesh, binary_stl(mesh), ()), "First")
    request = {"design": design.id, "number": 1, "slicer": slicer}
    try:
        without = maker.post("/api/printing/slice", {**request, "supports": False})
        with_supports = maker.post("/api/printing/slice", {**request, "supports": True})
        comparison = maker.post("/api/check/supports", {"job": with_supports["job"]})["supports"]
        assert comparison["seconds"] == with_supports["seconds"] - without["seconds"]
        assert comparison["grams"] == pytest.approx(with_supports["grams"] - without["grams"])
    finally:
        maker.slicing.close()


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires both installed slicers")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_support_paths_follow_the_orientation_in_one_batch(maker: Maker, slicer: str) -> None:
    from test_slicing_plates import bridge

    maker.post("/api/printer", {"name": A1})
    design = kept_in(maker, (Part("Flat", bridge(10), "top"), Part("Upright", bridge(10))))
    request = {"design": design.id, "number": 1, "slicer": slicer, "all_plates": True,
               "layout": [{"name": name, "plate": i, "x": 128, "y": 128} for i, name in enumerate(("Flat", "Upright"), 1)]}
    try:
        batch = maker.post("/api/printing/slice", request)
        flat, upright = batch["files"]
        assert not flat["supports"] and flat["readback"]["support_layers"] == 0
        assert upright["supports"] and upright["readback"]["support_layers"] > 0
        with maker.slicing.download_batch(batch["batch"]) as (_, stream, _), zipfile.ZipFile(stream) as archive:
            assert b"; enable_support = 0" in archive.read("Metadata/plate_1.gcode")
            assert b"; enable_support = 1" in archive.read("Metadata/plate_2.gcode")
    finally:
        maker.slicing.close()
