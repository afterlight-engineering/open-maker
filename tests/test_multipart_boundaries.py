"""Real named solids across the former limit and the change from two to three digits."""

from __future__ import annotations

import io
import json
import re
import zipfile
from xml.etree import ElementTree

import numpy as np
import pytest
from conftest import Ask, draws
from test_designs import box_of

from open_maker import checks
from open_maker.designs import Designs
from open_maker.engine import reading
from open_maker.engine.closed import bodies, is_closed
from open_maker.engine.stl import read_stl_bytes
from open_maker.parts import look, named
from open_maker.parts.bed import APART_MM
from open_maker.parts.measure import measure
from open_maker.printers.printer import Room
from open_maker.server import Maker
from open_maker.turn import Turn

GRID = """from build123d import *
PARAMS = {"count": {"kind": "count", "value": 101, "min": 1, "max": 101, "step": 1, "label": "Block count"}}

def build(p):
    blocks = [Box(10, 8, 2 + i, align=(Align.CENTER, Align.CENTER, Align.MIN)) for i in range(5)]
    return {"Block " + str(i + 1): Pos(8 + 16 * (i % 11), 8 + 16 * (i // 11), 0) * blocks[i % 5] for i in range(p["count"])}
"""


def bounds(index: int) -> tuple[list[int], list[int]]:
    x, y = 8 + 16 * (index % 11), 8 + 16 * (index // 11)
    return [x - 5, y - 4, 0], [x + 5, y + 4, 2 + index % 5]


def check_grid(parts: tuple[named.Part, ...], count: int) -> None:
    assert len(parts) == count
    for i, part in enumerate(parts):
        assert part.name == f"Block {i + 1}"
        assert is_closed(part.triangles)
        points = np.asarray(part.triangles).reshape(-1, 3)
        np.testing.assert_allclose([points.min(axis=0), points.max(axis=0)], bounds(i))


@draws
def test_warm_previews_and_new_builds_keep_the_last_block(maker: Maker) -> None:
    for count in (12, 13, 12, 24, 99, 100, 101, 12):
        preview = maker.engine.rough(GRID, {"count": count})
        assert preview is not None
        check_grid(named.divided(preview.parts, preview.triangles), count)
        check_grid(maker.engine.draw(GRID, {"count": count}).parts, count)


def check_bed(packed: bytes, bed_size: tuple[float, ...], count: int) -> None:
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        model = ElementTree.fromstring(archive.read("3D/3dmodel.model"))
    objects, items = model.findall(".//{*}object"), model.findall(".//{*}item")
    assert len(objects) == len(items) == count
    placed = []
    for i, (obj, item) in enumerate(zip(objects, items, strict=True)):
        assert obj.get("name") == f"Block {i + 1}"
        assert obj.get("id") == item.get("objectid") == str(i + 1)
        vertices = np.array([[float(v.attrib[axis]) for axis in "xyz"] for v in obj.findall(".//{*}vertex")])
        faces = [[int(t.attrib[key]) for key in ("v1", "v2", "v3")] for t in obj.findall(".//{*}triangle")]
        transform = np.fromstring(item.attrib["transform"], sep=" ").reshape(4, 3)
        printed = vertices @ transform[:3] + transform[3]
        assert is_closed(printed[faces])
        low, high = printed.min(axis=0), printed.max(axis=0)
        assert low[2] == 0 and np.all(low >= 0) and np.all(high <= bed_size)
        np.testing.assert_allclose(sorted(high - low), [2 + i % 5, 8, 10])
        for start, end in placed:
            assert np.any(np.maximum(low[:2] - end[:2], start[:2] - high[:2]) >= APART_MM)
        placed.append((low, high))


@draws
@pytest.mark.parametrize("count", [24, 99, 100, 101])
def test_parts_survive_refused_edits_reopening_and_export(maker: Maker, ask: Ask, count: int) -> None:
    design = maker.designs.new("Grid")
    built = maker.engine.draw(GRID, {"count": count})
    maker.designs.add(design, built, "Grid")
    turn = Turn(maker.engine, maker.designs, design, maker.plugins, "Keep all the blocks")
    limits = [{"metric": "part_count", "min": count, "max": count}]
    report = json.loads(turn.use("check", {"requirements": limits, "protect": True}).text)
    assert report["protected"] == limits and report["requirements"][0]["measured"] == count
    labels = {row["id"]: row["label"] for row in report["print_checks"]}
    assert [labels[f"solid-{i}"] for i in range(1, count + 1)] == [f"Block {i}: closed all around" for i in range(1, count + 1)]
    fewer = turn.use("resize", {"sizes": {"count": count - 1}})
    assert fewer.failed and "part_count" in fewer.text and str(count - 1) in fewer.text
    empty = turn.use("draw", {"program": GRID.split("    return")[0] + "    return {}\n"})
    assert empty.failed and "at least one part" in empty.text
    assert not (design.folder / "2").exists()

    reopened = Designs(maker.designs.folder, maker.settings.mark_key())
    again = reopened.open(design.id)
    assert again.shown == len(again.versions) == 1
    version = reopened.version(again, 1)
    assert version.ours and version.sizes == {"count": count} and version.stl == built.stl
    assert version.size_mm == [170, 16 * ((count - 1) // 11) + 8, 6]
    check_grid(named.divided(version.parts, reopened.triangles(again, version)), count)

    url = f"/api/designs/{design.id}/1"
    assert ask(url + ".stl") == (200, version.stl)
    status, packed = ask(url + "/parts.zip")
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        assert archive.namelist() == [f"Grid-v1-Block-{i}.stl" for i in range(1, count + 1)]
        for i, filename in enumerate(archive.namelist(), 1):
            single = archive.read(filename)
            assert ask(f"{url}/parts/{i}.stl") == (200, single)
            assert read_stl_bytes(single)[1] == built.parts[i - 1].triangles
    status, packed = ask(url + ".3mf")
    assert status == 200
    check_bed(packed, maker.room(design).size, count)

    status, step = ask(url + ".step")
    assert status == 200 and step.count(b"MANIFOLD_SOLID_BREP") == count
    assert list(map(int, re.findall(rb"PRODUCT\('Grid-v1 Block (\d+)(?: \d+)?'", step))) == list(range(1, count + 1))
    imported = reading.model(version.folder / "part.step", "step")
    assert imported.size_mm == version.size_mm and imported.triangles is not None and is_closed(imported.triangles)
    labels, volumes = bodies(imported.triangles)
    assert len(volumes) == count
    positions = []
    for i, volume in enumerate(volumes):
        points = imported.triangles[labels == i].reshape(-1, 3)
        assert volume > 0
        positions.append((points.min(axis=0).tolist(), points.max(axis=0).tolist()))
    np.testing.assert_allclose(sorted(positions), sorted(bounds(i) for i in range(count)))


def test_only_matching_printed_shapes_share_checks_within_one_report(monkeypatch: pytest.MonkeyPatch) -> None:
    parts = (
        named.Part("Floor", box_of((0, 0, 0), (10, 8, 2))),
        named.Part("High", box_of((24, 0, 7), (34, 8, 9))),
        named.Part("Upright", box_of((48, 0, 0), (58, 8, 2)), "left"),
        named.Part("Wider", box_of((72, 0, 0), (82.00001, 8, 2))),
        named.Part("Inside out", [face[::-1] for face in box_of((96, 0, 0), (106, 8, 2))]),
    )
    measured = measure(parts)
    actual, calls = checks.look, []

    def counted(triangles: list, room: Room) -> list[dict[str, str]]:
        calls.append(room)
        return actual(triangles, room)

    monkeypatch.setattr(checks, "look", counted)
    rows = {row["id"]: row for row in look.rows(parts, measured)}
    assert len(calls) == 4
    assert rows["solid-2"]["label"].startswith("High:")
    assert rows["air-2"]["label"] == "High"
    assert "air-1" not in rows
    assert rows["pieces-5"]["status"] == "look"
    assert rows["fits-1"]["says"] != rows["fits-3"]["says"]
    smaller = Room((30, 30, 5), "a small printer")
    second = {row["id"]: row for row in look.rows(parts, measured, smaller)}
    assert second["fits-1"]["status"] == "good" and second["fits-3"]["status"] == "look"
    assert smaller.says in second["fits-1"]["says"]


def test_repeated_shapes_keep_their_own_warning_coordinates() -> None:
    parts = [named.Part(f"Piece {x}", box_of((x, 0, 0), (x + 10, 8, 2)) + box_of((x, 0, 7), (x + 10, 8, 9))) for x in (0, 24)]
    rows = {row["id"]: row for row in look.rows(parts, measure(parts))}
    assert "(5, 4, 8)" in rows["pieces-1"]["says"]
    assert "(29, 4, 8)" in rows["pieces-2"]["says"]
