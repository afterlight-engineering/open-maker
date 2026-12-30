"""Synthetic wall sections for feature checks. The CAD integration tests exercise real solids."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_designs import box_of

from open_maker.designs import Version
from open_maker.edits import Edit
from open_maker.engine.errors import MakerError
from open_maker.parts import named
from open_maker.verified import enclosure, sections


def fixture(port=2, gap=1, pitch=24, width=56):
    edge = width / 2
    base = (
        box_of((-edge, 13, 0), (edge, 15, 18))
        + box_of((-edge, -13, 0), (-edge + 2, 13, 18))
        + box_of((edge - 2, -13, 0), (edge, 13, 18))
        + box_of((-edge, -15, 0), (edge, -13, 6))
        + box_of((-edge, -15, 12), (edge, -13, 18))
        + box_of((-edge, -15, 6), (port - 4, -13, 12))
        + box_of((port + 4, -15, 6), (edge, -13, 12))
    )
    for x in (-pitch / 2, pitch / 2):
        base += box_of((x - 3, -3, 0), (x - 1, 3, 6)) + box_of((x + 1, -3, 0), (x + 3, 3, 6))
        base += box_of((x - 1, -3, 0), (x + 1, -1, 6)) + box_of((x - 1, 1, 0), (x + 1, 3, 6))
    lid = box_of((-edge, -15, 18 + gap), (edge, 15, 20 + gap))
    parts = (named.Part("Base", base), named.Part("Lid", lid))
    sizes = {"port": port, "gap": gap, "pitch": pitch, "width": width}
    version = Version(1, "", {}, sizes, [], [], "", "", True, Path("."), named.kept(parts))
    return version, base + lid


def verified(checks, version, mesh):
    rows = sections.evaluate(checks, mesh, named.of(version.parts, mesh))
    return all(r["status"] == "pass" for r in rows)


def test_preserve_on_wider_base_and_move_the_port():
    version, mesh = fixture()
    checks = enclosure.plan(version, mesh, {"port": -3, "gap": 1, "width": 64})
    assert len(checks) == 4
    assert verified(checks, *fixture(port=-3, width=64))
    assert not verified(checks, *fixture(port=2, width=64))
    assert not verified(checks, *fixture(gap=2, port=-3, width=64))
    requested = enclosure.plan(version, mesh, {"gap": 2})
    assert verified(requested, *fixture(port=-3, gap=2))


def test_symmetric_mounts_and_other_features_together():
    core = pytest.importorskip("open_maker.engine.requirements")
    if not hasattr(core, "OPENING"):
        pytest.skip("requires the vertical path metric")
    version, mesh = fixture()
    target = {"port": -1, "gap": 2, "pitch": 30}
    rows = enclosure.plan(version, mesh, target)
    paths = [r for r in rows if r["metric"] == "clear_diameter_z"]
    checks = [r for r in rows if r["metric"] == "section"]
    assert [r["x"] for r in paths] == [-15, 15] and len(checks) == 12
    after, model = fixture(**target)
    assert verified(checks, after, model)
    assert all(r["status"] == "pass" for r in core.evaluate(paths, model, named.of(after.parts, model)))
    assert not verified(checks, *fixture(port=-1, gap=2))
    assert len(enclosure.plan(version, mesh, {"pitch": 24})) == 10
    wider, new_mesh = fixture(width=72)
    keep = {"pitch": 24, "port": 2, "gap": 1}
    assert enclosure.plan(version, mesh, keep) == enclosure.plan(wider, new_mesh, keep)


@pytest.mark.parametrize("fault", ["unknown", "empty", "parts", "pose", "port", "gap", "nan", "mesh", "size"])
def test_uncertain_source_is_rejected(fault):
    version, mesh = fixture()
    targets = {"port": 4, "gap": 2}
    if fault == "unknown":
        targets["other"] = 1
    if fault == "empty":
        targets.clear()
    if fault == "parts":
        version = replace(version, parts=[])
    if fault == "pose":
        version.parts[1]["on"] = "Base"
    if fault in ("port", "gap"):
        version.sizes[fault] += 1
    if fault == "nan":
        targets["gap"] = float("nan")
    if fault == "mesh":
        mesh[0] = ((0.0, 0.0, float("nan")),) * 3
    if fault == "size":
        mesh = mesh * 600
    with pytest.raises(MakerError):
        enclosure.plan(version, mesh, targets)


def test_existing_manual_scale_changes_slider_units_but_not_world_targets():
    version, mesh = fixture(port=4, gap=2)
    scaled = replace(version, sizes={"port": 2, "gap": 1}, edits=(Edit(1, "scale", {"percent": 200}),))
    checks = enclosure.plan(scaled, mesh, {"port": -4, "gap": 3})
    assert verified(checks, *fixture(port=-4, gap=3))
    assert not verified(checks, *fixture(port=-2, gap=1.5))


def test_slot_open_at_the_top_is_ambiguous():
    version, mesh = fixture()
    del mesh[4 * 12 : 5 * 12]  # remove the box forming the top of the front wall
    version.parts[0]["triangles"] -= 12
    with pytest.raises(MakerError):
        enclosure.plan(version, mesh, {"port": 4})
