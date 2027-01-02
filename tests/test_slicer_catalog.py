"""The printer list and the factory settings come from the same installed slicer."""

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from conftest import LEADS_OUT

from open_maker.engine.errors import MakerError
from open_maker.printing import slicers
from open_maker.printing.registry import Registry
from open_maker.printing.slicers import Native, bambu, catalog
from open_maker.printing.slicing import factories
from open_maker.server import Maker

MODEL = "Example Desk"
MACHINE = "Desk fine nozzle"


def saved(path: Path, data: dict[str, Any]) -> None:
    """Always later than what was there. On Linux two quick saves can get the same time, and then the second isn't noticed."""

    path.parent.mkdir(parents=True, exist_ok=True)
    before = path.stat().st_mtime_ns if path.exists() else 0
    path.write_text(json.dumps(data), encoding="utf-8")
    if path.stat().st_mtime_ns <= before:
        os.utime(path, ns=(before + 1_000_000, before + 1_000_000))


def vendor(root: Path, name: str, width: int = 190) -> None:
    manifest: dict[str, Any] = {"name": name}
    for kind, pages in {
        "machine_model": [{"name": MODEL}],
        "machine": [
            {"name": "base", "instantiation": "false", "printable_area": ["0x0", f"{width}x0", f"{width}x210", "0x210"], "printable_height": "220"},
            {"name": MACHINE, "inherits": "base", "printer_model": MODEL, "nozzle_diameter": ["0.6"],
             "default_print_profile": "Fine", "default_filament_profile": ["Basic"], "print_host": "private"}],
        "process": [{"name": "Fine", "compatible_printers": [MACHINE], "top_shell_layers": "5"}],
        "filament": [{"name": "Basic", "filament_type": ["PLA"]}, {"name": "PETG", "filament_type": ["PETG"], "compatible_printers": [MACHINE]},
                     {"name": "Wrong", "filament_type": ["ABS"], "compatible_printers": ["Different"]}],
    }.items():
        items = []
        for i, page in enumerate(pages):
            path = f"{kind}/{i}.json"
            saved(root / name / path, {"type": kind, "instantiation": "true", **page})
            items.append({"name": page["name"], "sub_path": path})
        manifest[kind + "_list"] = items
    saved(root / f"{name}.json", manifest)


def test_native_lists_and_defaults_are_isolated_by_installation(tmp_path: Path) -> None:
    for name, width in [("OrcaSlicer", 190), ("Bambu Studio", 245)]:
        engine = bambu.InstalledSlicer(name, [], tmp_path / name / "profiles")
        vendor(engine.profiles, "Example", width)
        assert catalog.rows(engine) == [{"name": MODEL, "kind": "filament", "size": [width, 210, 220],
                                         "maker": "Example", "nozzles": [0.6], "slicer": name}]
        presets = engine.presets(MODEL, None, False, False, "PETG")
        assert presets.machine["name"] == MACHINE and "print_host" not in presets.machine
        assert presets.process["top_shell_layers"] == "5"
        assert presets.filaments[0]["name"] == "PETG"
        with pytest.raises(MakerError):
            Native(engine).base(MODEL, "ABS")
        with pytest.raises(MakerError):
            Native(engine).base("Another Desk", "PLA")


def test_factory_profile_does_not_borrow_the_plate_from_another_printer(tmp_path: Path) -> None:
    engine = bambu.InstalledSlicer("OrcaSlicer", [], tmp_path / "profiles")
    vendor(engine.profiles, "Example")
    saved(tmp_path / "OrcaSlicer/OrcaSlicer.conf", {"app": {"curr_bed_type": "3"}, "presets": {"machine": "Other 0.4 nozzle"}})
    assert "curr_bed_type" not in engine.presets(MODEL, None, False, False).process


def test_bad_vendors_do_not_replace_a_valid_model_and_manifest_changes_reload(tmp_path: Path) -> None:
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path)
    vendor(tmp_path, "Example")
    saved(tmp_path / "Bad.json", {"machine_list": [{"sub_path": "../private.json"}]})
    assert len(catalog.rows(engine)) == 1
    (tmp_path / "Example.json").unlink()
    assert catalog.rows(engine) == []


def test_orca_packed_profile_selection_uses_the_engine_to_apply_presets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from open_maker.printing.slicers import orca_cache

    engine = bambu.InstalledSlicer("OrcaSlicer", [], tmp_path / "profiles")
    engine.profiles.mkdir()
    cache = engine.profiles / "NewBrand.opc"
    cache.write_bytes(b"example")
    monkeypatch.setattr(orca_cache, "read", lambda path: {
        "model": [{"name": MODEL}],
        "machine": [{"name": MACHINE, "printer_model": MODEL, "nozzle_diameter": ["0.6"], "default_print_profile": "Standard",
                     "default_filament_profile": ["Desk PLA"], "printable_area": ["0x0", "220x0", "220x210", "0x210"], "printable_height": "200"}],
        "process": [{"name": "Standard", "compatible_printers": [MACHINE]}],
        "filament": [{"name": "Desk PLA", "filament_type": ["PLA"]}],
    })
    assert catalog.rows(engine)[0]["size"] == [220, 210, 200]
    preset = engine.presets(MODEL, None, False, False, "PLA")
    assert preset.models == ({"vendor": "NewBrand", "model": MODEL, "nozzle_diameter": "0.6"},)
    assert preset.bundles == (cache,)
    assert [one["inherits"] for one in (preset.machine, preset.process, *preset.filaments)] == [MACHINE, "Standard", "Desk PLA"]


def test_nozzle_list_only_offers_resolvable_presets_and_rejects_unknown_sizes(tmp_path: Path) -> None:
    from dataclasses import replace

    vendor(tmp_path, "Example")
    data = catalog._json(tmp_path / "Example.json")
    data["machine"].append({**data["machine"][1], "name": "Missing process", "nozzle_diameter": ["0.4"]})
    entry = catalog._models(tmp_path / "Example.json", data, "Bambu Studio", {})[MODEL]
    assert entry.row["nozzles"] == [0.6] and not entry.row.get("unavailable")
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path)
    with pytest.raises(MakerError):
        replace(engine, diameter=0.2).model(MODEL)
    assert Native(engine).nozzle(MODEL) == 0.6


def test_equal_dual_nozzles_keep_both_diameters_and_reserve_unreachable_edges(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    path = tmp_path / "Example/machine/1.json"
    machine = {**catalog._json(tmp_path / "Example.json")["machine"][1], "nozzle_diameter": ["0.4", "0.4"],
               "extruder_printable_area": ["0x0,180x0,180x210,0x210", "20.5x0,190x0,190x210,20.5x210"],
               "extruder_printable_height": ["210", "220"]}
    saved(path, machine)
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path)
    native = Native(engine)
    assert native.nozzle(MODEL) == 0.4
    assert native.volume(MODEL) == [190, 210, 210]
    assert sorted(native.exclusions(MODEL)) == [(0, 0, 20.5, 210), (180, 0, 190, 210)]
    assert native.base(MODEL, "PLA").machine["nozzle_diameter"] == ["0.4", "0.4"]
    for change in ({"nozzle_diameter": ["0.4", "0.6"]}, {"extruder_printable_area": []},
                   {"extruder_printable_area": ["bad", "bad"]}, {"extruder_printable_height": ["210", "bad"]}):
        saved(path, {**machine, **change})
        assert catalog.rows(engine)[0]["unavailable"]


def test_non_rectangular_beds_cannot_be_sliced(tmp_path: Path) -> None:
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path)
    vendor(tmp_path, "Example")
    saved(tmp_path / "Example/machine/0.json", {"type": "machine", "name": "base", "printable_area": [
        "-60x-100", "-120x0", "-60x100", "60x100", "120x0", "60x-100"], "printable_height": "180"})
    row, = catalog.rows(engine)
    assert row["unavailable"]
    assert row["reason"] == "Unsupported bed layout"
    with pytest.raises(MakerError):
        Native(engine).exclusions(MODEL)


def test_unmatched_vendor_model_is_visible_but_cannot_slice(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    (tmp_path / "Example/machine/1.json").unlink()
    row, = catalog.rows(bambu.InstalledSlicer("Bambu Studio", [], tmp_path))
    assert row["unavailable"] and row["size"] == [] and row["name"] == MODEL
    assert row["reason"] == "No machine profile"


def test_orca_preset_can_inherit_from_the_system_filament_library() -> None:
    shared = [{"name": "Parent", "instantiation": "false", "filament_type": ["PLA"]}]
    raw = [{"name": "Vendor PLA", "inherits": "Parent"}]
    assert catalog._flatten(raw, catalog._flatten(shared, templates=True))["Vendor PLA"]["filament_type"] == ["PLA"]


def test_saved_spool_and_process_are_never_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path / "profiles")
    vendor(engine.profiles, "Example")
    monkeypatch.setattr("open_maker.printers.slicers.where", lambda: pytest.fail("Read a personal slicer profile"))
    home = tmp_path / "BambuStudio"
    saved(home / "BambuStudio.conf", {"presets": {"machine": MACHINE, "process": "Custom", "filaments": ["Mine"]}})
    user = home / "user/test"
    saved(user / "machine" / f"{MACHINE}.json", {"printer_model": MODEL, "nozzle_diameter": ["0.6"]})
    saved(user / "process/Custom.json", {"wall_loops": "7"})
    saved(user / "filament/Mine.json", {"filament_type": ["PLA"], "filament_vendor": ["Example"], "access_code": "secret"})
    native = Native(engine)
    assert native.filaments(MODEL) == [
        {"name": "Basic", "material": "PLA"},
        {"name": "PETG", "material": "PETG"},
    ]
    native.base(MODEL, "PETG")
    assert "wall_loops" not in engine.presets(MODEL, None, False, False, "PETG").process
    with pytest.raises(MakerError):
        native.base(MODEL, "ABS")
    saved(user / "machine" / f"{MACHINE}.json", {"printer_model": MODEL, "nozzle_diameter": ["0.2"]})
    assert [row["name"] for row in native.filaments(MODEL)] == ["Basic", "PETG"]


def test_profile_picker_preserves_slicer_material_names(tmp_path: Path) -> None:
    engine = bambu.InstalledSlicer("OrcaSlicer", [], tmp_path / "profiles")
    vendor(engine.profiles, "Example")
    saved(engine.profiles / "Example/filament/0.json", {"type": "filament", "name": "Basic", "filament_type": ["PLA Basic"]})
    assert Native(engine).filaments(MODEL) == [{"name": "Basic", "material": "PLA Basic"}, {"name": "PETG", "material": "PETG"}]


def test_an_explicitly_unsupported_plate_is_different_from_missing_plate_data(tmp_path: Path) -> None:
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path / "profiles")
    vendor(engine.profiles, "Example")
    saved(engine.profiles / "Example/filament/0.json", {"type": "filament", "name": "Basic", "filament_type": ["PLA"], "cool_plate_temp": ["0"]})
    basic, petg = Native(engine).filaments(MODEL)
    assert basic["plates"] == []
    assert "plates" not in petg


def test_an_installed_process_label_can_begin_with_a_decimal_point() -> None:
    name = ".20mm Standard"
    options = catalog._flatten([{"name": name, "layer_height": "0.2"}, {"name": "../bad"}, {"name": ".private"}])
    assert list(options) == [name]


def test_stale_default_uses_a_process_explicitly_for_the_machine(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    saved(tmp_path / "Example/process/0.json", {"type": "process", "name": "Fine", "compatible_printers": [MACHINE], "layer_height": "0.22"})
    engine = bambu.InstalledSlicer("Bambu Studio", [], tmp_path)
    model = catalog.index(engine.name, tmp_path)[MODEL]
    model.machine["default_print_profile"] = "Removed"
    model.processes["Wrong machine"] = {"name": "Wrong machine", "compatible_printers": ["Other"], "layer_height": "0.2"}
    assert model.presets("PLA").process["name"] == "Fine"
    del model.processes["Fine"]
    with pytest.raises(MakerError):
        model.presets("PLA")


def test_profiles_are_looked_for_once_in_one_piece_of_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vendor(tmp_path, "Example")
    looked, real = [], catalog._index
    monkeypatch.setattr(catalog, "_index", lambda *which: looked.append(which) or real(*which))
    engine = bambu.InstalledSlicer("OrcaSlicer", [], tmp_path)
    for times in (1, 2):
        with catalog.once():
            assert [engine.model(MODEL).row["size"] for _ in range(3)] == [[190, 210, 220]] * 3
        assert len(looked) == times
    with catalog.once():
        before = engine.model(MODEL).process()
        fine = tmp_path / "Example" / "process" / "0.json"
        page = json.loads(fine.read_text(encoding="utf-8"))
        saved(fine, {**page, "top_shell_layers": "9"})
        os.utime(fine, (1, 1))
        assert engine.model(MODEL).process() == before
        catalog.again()
        assert engine.model(MODEL).process()["top_shell_layers"] == "9"


def test_the_first_read_is_one_for_everybody(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vendor(tmp_path, "Example")
    read, real = [], catalog._models

    def slowly(file: Path, *more: Any) -> Any:
        read.append(file)
        time.sleep(0.3)
        return real(file, *more)

    monkeypatch.setattr(catalog, "_models", slowly)
    with ThreadPoolExecutor(3) as several:
        found = list(several.map(lambda _: list(catalog.index("OrcaSlicer", tmp_path)), range(3)))
    assert found == [[MODEL]] * 3 and len(read) == 1


def test_a_request_about_a_design_looks_for_its_profiles_twice_at_most(maker: Maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Once when it is taken and once when it is worked on. It was eleven times."""

    from test_printers import a_block

    vendor(tmp_path / "profiles", "Example")
    engine = bambu.InstalledSlicer("OrcaSlicer", ["orca-slicer"], tmp_path / "profiles")
    monkeypatch.setattr(slicers, "installed", lambda: {"OrcaSlicer": engine})
    monkeypatch.setattr(bambu.InstalledSlicer, "version", lambda *_, **__: "2.5.0")
    maker.slicers = Registry(maker.plugins, discover=factories)
    maker.post("/api/printer", {"name": MODEL, "size": [190, 210, 220], "kind": "filament", "slicer": "OrcaSlicer"})
    design = a_block(maker, 25, 15, 10)
    looked, real = [], catalog._index
    monkeypatch.setattr(catalog, "_index", lambda *which: looked.append(which) or real(*which))
    assert maker.post("/api/printing/filaments", {"slicer": "OrcaSlicer", "printer": MODEL, "design": design.id, "number": 1})["filaments"]
    assert 0 < len(looked) <= 2


def test_colours_follow_the_installed_product_not_the_material(tmp_path: Path) -> None:
    orange = {"fila_id": "GFA00", "fila_type": "PLA Basic", "fila_color_code": "10300",
              "fila_color_name": {"en": "Orange"}, "fila_color": ["#FF6A13FF"], "other": "private"}
    for name in ("OrcaSlicer", "Bambu Studio"):
        engine = bambu.InstalledSlicer(name, [], tmp_path / name / "profiles")
        vendor(engine.profiles, "BBL")
        base = engine.profiles / "BBL/filament"
        saved(base / "0.json", {"type": "filament", "name": "Basic", "filament_type": ["PLA"], "filament_id": "GFA00", "filament_vendor": ["Bambu Lab"]})
        saved(base / "1.json", {"type": "filament", "name": "PETG", "filament_type": ["PLA"], "filament_id": "GFA00",
                                "filament_vendor": ["Generic"], "compatible_printers": [MACHINE]})
        palette = base / "filaments_color_codes.json"
        native = Native(engine)
        assert "colours" not in native.filaments(MODEL)[0]
        saved(palette, {"data": [orange, dict(orange, fila_id="GFA01", fila_type="PLA Matte"),
                                 None, dict(orange, fila_id=[]), dict(orange, fila_color_code="12345", fila_color=["#fff", "#12345678"]),
                                 dict(orange, fila_color_name="Orange"), orange]})
        basic, generic = native.filaments(MODEL)
        assert basic["colours"] == [{"maker": "Bambu Lab", "id": "bbl:GFA00:10300", "name": "Orange", "line": "PLA Basic",
                                     "material": "PLA", "finish": "", "hexes": ["#ff6a13"]}]
        assert "colours" not in generic
        palette.write_text("{", encoding="utf-8")
        assert "colours" not in native.filaments(MODEL)[0]


@pytest.mark.parametrize("setting", ["GFSA01", "GFSA01_04"])
def test_orca_colours_from_the_packed_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str) -> None:
    from open_maker.printing.slicers import orca_cache

    engine = bambu.InstalledSlicer("OrcaSlicer", [], tmp_path / "profiles")
    engine.profiles.mkdir()
    (engine.profiles / "BBL.opc").write_bytes(b"example")
    monkeypatch.setattr(orca_cache, "read", lambda path: {
        "model": [{"name": MODEL}],
        "machine": [{"name": MACHINE, "printer_model": MODEL, "nozzle_diameter": ["0.6"], "default_print_profile": "Standard",
                     "default_filament_profile": ["Bambu PLA Matte @BBL Desk"], "printable_area": ["0x0", "220x0", "220x210", "0x210"], "printable_height": "200"}],
        "process": [{"name": "Standard", "compatible_printers": [MACHINE]}],
        "filament": [{"name": "Bambu PLA Matte @BBL Desk", "filament_type": ["PLA"], "filament_vendor": ["Bambu Lab"], "setting_id": setting},
                     {"name": "Bambu PLA Silk @BBL Desk", "filament_type": ["PLA"], "filament_vendor": ["Bambu Lab"],
                      "setting_id": "GFSA01_05", "compatible_printers": [MACHINE]}],
    })
    saved(engine.profiles / "BBL/filament/filaments_color_codes.json", {"data": [
        {"fila_id": "GFA01", "fila_type": "PLA Matte", "fila_color_code": "11111", "fila_color_name": {"en": "Two"},
         "fila_color": ["#11000080", "#AA0000FF"]}]})
    home = tmp_path / "OrcaSlicer"
    saved(home / "OrcaSlicer.conf", {"models": [{"vendor": "BBL", "model": MODEL, "nozzle_diameter": "0.6"}],
                                    "presets": {"machine": MACHINE, "process": "Standard", "filament": "Mine"}})
    saved(home / "user/test/machine" / f"{MACHINE}.json", {"printer_model": MODEL, "nozzle_diameter": ["0.6"]})
    saved(home / "user/test/filament/Mine.json", {"inherits": "Bambu PLA Matte @BBL Desk"})
    factory, conflicting = Native(engine).filaments(MODEL)
    assert "colours" not in conflicting  # The packed setting ID contradicts the product line.
    assert factory["colours"] == [{"maker": "Bambu Lab", "id": "bbl:GFA01:11111", "name": "Two", "line": "PLA Matte",
                                                     "material": "PLA", "finish": "matte", "hexes": ["#110000", "#aa0000"]}]
    assert all("setting_id" not in page for page in engine.presets(MODEL, None, False, False).filaments)


@pytest.mark.parametrize("path", LEADS_OUT)
def test_a_manifest_cannot_load_a_profile_from_outside_its_folder(tmp_path: Path, path: str) -> None:
    saved(tmp_path / "Example.json", {"machine_list": [{"name": "unsafe", "sub_path": path + "/model.json"}]})
    assert catalog._json(tmp_path / "Example.json")["machine"] == []


def test_exclusions_and_revisions_follow_changes_inside_the_installed_profile(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    program = tmp_path / "studio"
    program.touch()
    native = Native(bambu.InstalledSlicer("Bambu Studio", [str(program)], tmp_path))
    before = native.revision(MODEL, "PLA")
    assert native.exclusions(MODEL) == []
    assert before == native.revision(MODEL, "PLA")
    base = {"type": "machine", "name": "base", "printable_area": ["0x0", "190x0", "190x210", "0x210"], "printable_height": "220"}
    saved(tmp_path / "Example/machine/0.json", {**base, "bed_exclude_area": ["0x0", "10x0", "10x20", "0x20"]})
    assert native.revision(MODEL, "PLA") != before
    assert native.exclusions(MODEL) == [(0, 0, 10, 20)]
    saved(tmp_path / "Example/machine/0.json", {**base, "bed_exclude_area": ["0x0"]})
    assert native.exclusions(MODEL) == []
    for invalid in ({"bed_exclude_area": ["1x2"]}, {"printable_area": ["-95x0", "95x0", "95x210", "-95x210"]}):
        saved(tmp_path / "Example/machine/0.json", {**base, **invalid})
        with pytest.raises(MakerError):
            native.exclusions(MODEL)


def test_factory_template_includes_are_flattened_without_loading_personal_options(tmp_path: Path) -> None:
    vendor(tmp_path, "Example")
    saved(tmp_path / "Example/machine/0.json", {"type": "machine", "name": "base", "include": ["startup"]})
    saved(tmp_path / "Example/machine/start.json", {"name": "startup", "instantiation": "false", "machine_start_gcode": "G28", "post_process": ["private"]})
    saved(tmp_path / "Example.json", {"machine_list": [{"name": "startup", "sub_path": "machine/start.json"}, {"name": "base", "sub_path": "machine/0.json"}]})
    pages = catalog._flatten(catalog._json(tmp_path / "Example.json")["machine"])
    assert pages["base"]["machine_start_gcode"] == "G28"
    assert "post_process" not in pages["base"] and "include" not in pages["base"]
