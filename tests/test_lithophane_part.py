"""A part that a photo goes into: its ``relief`` says where the panel stands, and a photo in PARAMS chooses the photo.

Chosen, the photo's panel takes the place of the part's shape everywhere a version goes, and the box draws nothing for it.
"""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from conftest import Ask, draws
from test_designs import box_of
from test_parts import meshes

from open_maker import checks, relief
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.engine.program import params_for, photos, validate_source
from open_maker.engine.stl import read_stl_bytes
from open_maker.parts import named
from open_maker.server import Maker

PANEL = {"style": "flat", "width": 40, "height": 30, "distance": 0, "z": 5}
PHOTO = "0123456789ab"
SPACES = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}

# A base, and the plain panel that stands on it until there is a photo: just where the photo's panel would stand.
LAMP = f'''\
from build123d import *

PARAMS = {{
    "wide": {{"value": 50, "min": 45, "max": 60, "step": 1, "label": "Width"}},
    "photo": {{"label": "Photo", "lithophane": "Panel"}},
}}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def build(p):
    return {{
        "Base": Box(p["wide"], 20, 5, align=LOW),
        "Panel": {{"shape": Pos(0, -1.5, 5) * Box(40, 3, 30, align=LOW), "on": "Base", "relief": {PANEL!r}}},
    }}
'''


def grey(_photo: str, shape: relief.Lithophane) -> np.ndarray:
    columns, rows, _ = shape.window()
    return np.linspace(0, 1, columns)[None, :].repeat(rows, axis=0)  # black on the left, white on the right


def test_a_photo_in_params_is_a_choice_that_build_never_gets() -> None:
    schema = validate_source(LAMP)
    assert schema["photo"] == {"value": "", "label": "Photo", "lithophane": "Panel", "text": True, "longest": 12, "picks": True}
    assert photos(schema) == {"photo": "Panel"}
    assert params_for(schema, None)["photo"] == "" and params_for(schema, {"wide": 50, "photo": PHOTO})["photo"] == PHOTO


def test_a_photo_may_name_the_choice_that_sets_how_big_its_panel_is() -> None:
    sized = LAMP.replace('"photo": {"label": "Photo", "lithophane": "Panel"}', '"size": {"label": "Size", "choices": ["Small", "Medium"], "value": 0}, "photo": {"label": "Photo", "lithophane": "Panel", "sized_by": "size"}')
    assert validate_source(sized)["photo"]["sized_by"] == "size" and "sized_by" not in validate_source(LAMP)["photo"]
    picked = sized.replace('"value": 0}, "photo"', '"value": 0, "picks": True}, "photo"')
    with pytest.raises(MakerError, match="which is no choice in PARAMS that draws the design anew"):
        validate_source(picked)


@pytest.mark.parametrize("photo", ["../../etc", "0123456789AB", "photo", "0123456789abc"])
def test_a_photo_is_one_of_my_lithophanes_and_nothing_else(photo: str) -> None:
    with pytest.raises(MakerError) as found:
        params_for(validate_source(LAMP), {"wide": 50, "photo": photo})
    assert found.value.fields["photo"] in ("Choose one of your lithophanes.", "Use at most 12 characters.")


@pytest.mark.parametrize(
    ("photo", "says"),
    [
        ('{"label": "Photo", "lithophane": "Panel", "value": "x"}', "needs label and lithophane"),
        ('{"label": "Photo", "lithophane": ""}', "the name of the part"),
        ('{"label": "", "lithophane": "Panel"}', "label must be 1 to 80"),
        ('{"label": "Photo", "lithophane": "Panel"}, "other": {"label": "Other", "lithophane": "panel"}', "go into the same part"),
        ('{"label": "Photo", "lithophane": "Panel", "sized_by": "tall"}', "which is no choice"),
        ('{"label": "Photo", "lithophane": "Panel", "sized_by": "wide"}', "which is no choice"),  # a slider
        ('{"label": "Photo", "lithophane": "Panel", "sized_by": 3}', "the name of the choice"),
        ('{"label": "Photo", "lithophane": "Panel"}, "two": {"label": "Two", "lithophane": "B"}, "three": {"label": "Three", "lithophane": "C"}', "at most 2"),  # each a panel in memory
    ],
)
def test_a_photo_that_says_too_little_or_too_much_is_refused(photo: str, says: str) -> None:
    code = LAMP.replace('{"label": "Photo", "lithophane": "Panel"}', photo)
    with pytest.raises(MakerError, match=says):
        validate_source(code)


def test_relief_is_checked_where_the_part_is_read_and_a_bought_part_has_none() -> None:
    found = named.read([{"name": "Base", "triangles": 12}, {"name": "Panel", "triangles": 12, "relief": PANEL}], 24)
    assert found[1]["relief"] == PANEL and found[0]["relief"] is None and found[1]["seam"] == 0
    with pytest.raises(MakerError, match="“Panel”: A lithophane is \"curved\" or \"flat\""):
        named.read([{"name": "Panel", "triangles": 12, "relief": {**PANEL, "style": "round"}}], 12)
    with pytest.raises(MakerError, match="is bought, so no photo goes into it"):
        named.read([{"name": "Base", "triangles": 12}, {"name": "Panel", "triangles": 12, "bought": "A light", "relief": PANEL}], 24)


def test_the_seam_is_kept_and_read_again() -> None:
    triangles = box_of((0, 0, 0), (40, 20, 5)) + box_of((0, 0, 5), (10, 10, 8))
    parts = named.divided(named.read([{"name": "Base", "triangles": 12}, {"name": "Panel", "triangles": 12}], 24), triangles)
    kept = named.kept([parts[0], parts[1]._replace(seam=4)])
    assert "seam" not in kept[0] and kept[1]["seam"] == 4
    again = named.again(json.loads(json.dumps(kept)))
    assert [part.seam for part in named.divided(again, triangles)] == [0, 4]
    with pytest.raises(MakerError, match="seam is how many of its first triangles"):
        named.read([{"name": "Panel", "triangles": 12, "seam": 13}], 12)


def engine_with(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, said: list[dict[str, Any]], shapes: list[list[Any]]) -> tuple[Native, list[int]]:
    """An engine whose box draws these parts, counting how often it is asked."""

    asked: list[int] = []

    class Box:
        stl = tmp_path / "part.stl"

        def draw(self, *_: Any) -> dict[str, Any]:
            asked.append(1)
            return {"ok": True, "left_sharp": 0, "parts": said}

    Box.stl.write_bytes(binary_stl([triangle for shape in shapes for triangle in shape]))
    engine = Native()
    monkeypatch.setattr(engine._boxes, "one", lambda: contextlib.nullcontext(Box()))
    return engine, asked


SAID = [{"name": "Base", "triangles": 12}, {"name": "Panel", "triangles": 12, "on": "Base", "relief": PANEL}]
SHAPES = [box_of((-25, -10, 0), (25, 10, 5)), box_of((-20, -3, 5), (20, 0, 35))]


def test_without_a_photo_the_part_is_its_plain_shape_and_with_one_the_photos_panel_without_the_box(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    engine, asked = engine_with(monkeypatch, tmp_path, SAID, SHAPES)
    engine.photos = grey
    plain = engine.draw(LAMP)
    assert [len(part.triangles) for part in plain.parts] == [12, 12] and plain.parts[1].seam == 0

    lit = engine.draw(LAMP, {"photo": PHOTO})
    shape = relief.lithophane(PANEL)
    panel = relief.triangles(grey(PHOTO, shape), shape)
    assert asked == [1]  # the box drew once, for both
    assert lit.parts[0].triangles == plain.parts[0].triangles and np.array_equal(np.array(lit.parts[1].triangles), panel)
    assert lit.parts[1].seam == shape.seam() and lit.parts[1].on == "Base" and lit.sizes["photo"] == PHOTO
    assert len(lit.triangles) == 12 + len(panel) and len(read_stl_bytes(lit.stl)[1]) == 12 + len(panel)
    assert engine.draw(LAMP).parts[1].triangles == plain.parts[1].triangles and asked == [1]  # and back again


ALONE = LAMP.replace('"photo": {"label"', '"lamp": {"label": "Lamp", "choices": ["None", "A lamp"], "value": 0, "picks": True},\n    "photo": {"label"', 1)


def test_a_lamp_that_is_only_its_lithophane_so_far_keeps_it_as_a_part_standing_as_in_the_lamp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    engine, _ = engine_with(monkeypatch, tmp_path, [{**SAID[0], "when": {"lamp": 1}}, SAID[1]], SHAPES)
    engine.photos = grey
    for photo in ("", PHOTO):  # the plain panel, and the photo's
        alone = engine.draw(ALONE, {"photo": photo})
        assert [(part.name, part.on, part.relief) for part in alone.parts] == [("Panel", None, PANEL)]  # so it lights up, without the base
        assert alone.triangles == alone.parts[0].triangles  # not laid down to be printed: it stands
    assert [part.name for part in engine.draw(ALONE, {"lamp": 1}).parts] == ["Base", "Panel"]
    kept = named.kept(alone.parts)
    assert [one["name"] for one in named.again(json.loads(json.dumps(kept)))] == ["Panel"]  # and so it is read again from its files
    assert named.again(json.loads(json.dumps([{**kept[0], "relief": None}]))) == []  # one part that is no lithophane is the design itself


def test_a_photo_that_is_not_there_any_more_or_no_relief_is_said_in_plain_words(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    engine, _ = engine_with(monkeypatch, tmp_path, SAID, SHAPES)
    engine.photos = lambda _photo, _shape: None
    with pytest.raises(MakerError, match="not among your lithophanes any more"):
        engine.draw(LAMP, {"photo": PHOTO})
    plain, _ = engine_with(monkeypatch, tmp_path, [SAID[0], {**SAID[1], "relief": None}], SHAPES)
    with pytest.raises(MakerError, match="puts a photo into “Panel”, but no part of that name says its relief"):
        plain.draw(LAMP)


@draws
def test_the_photos_panel_is_what_is_shown_checked_and_saved(ask: Ask, maker: Maker) -> None:
    maker.engine.photos = grey
    drawn = maker.engine.draw(LAMP, {"photo": PHOTO})
    design = maker.designs.new("Lamp")
    maker.designs.add(design, drawn, "With a photo")
    shape = relief.lithophane(PANEL)
    panel = len(relief.triangles(grey(PHOTO, shape), shape))

    shown = ask(f"/api/designs/{design.id}/1")[1]["data"]
    assert [(one["name"], one["triangles"], one.get("seam")) for one in shown["mesh"]["parts"]][1] == ("Panel", panel, shape.seam())
    version = maker.designs.version(design, 1)  # read again from its files
    assert version.sizes["photo"] == PHOTO and [one["seam"] for one in version.parts] == [0, shape.seam()]
    objects = meshes(ask(f"/api/designs/{design.id}/1.3mf")[1])
    assert [name for name, _, _ in objects] == ["Base", "Panel"] and len(triangles := objects[1][1].findall(".//m:triangle", SPACES)) == panel
    assert [one.get("paint_seam") for one in triangles[: shape.seam() + 1]] == ["4"] * shape.seam() + [None]  # the slicer puts the seam into the slot
    rows = {row["id"]: row for row in ask("/api/check", {"design": design.id, "number": 1})[1]["data"]["rows"]}
    assert rows["solid-2"]["says"] == f"None of its {panel * 3 // 2:,} edges is open." and rows["fits-2"]["says"].startswith("40 × 3 × 30 mm")


def test_the_relief_of_a_photo_leans_out_a_little_at_a_time_and_is_not_counted_as_hanging() -> None:
    shape = relief.lithophane({"style": "curved", "inner_radius": 60, "arc": 90, "height": 40})
    wide, high, _ = shape.window()
    stripes = np.tile(((np.arange(high) // 4) % 2).astype(float)[:, None], (1, wide))  # black and white bands: a step out at every edge
    panel = [tuple(map(tuple, one)) for one in relief.triangles(stripes, shape)]
    hangs = {row["id"]: row for row in checks.look(panel)}["hangs"]
    assert hangs["status"] == "look"  # every step out on its own looks down steeply
    leant = {row["id"]: row for row in checks.look(panel, leaning=(shape.front(), shape.thick - shape.thin))}["hangs"]
    assert leant["status"] == "good" and leant["says"].startswith("0 cm² hang in the air. Its relief leans out 2.2 mm at most")
    too_far = {row["id"]: row for row in checks.look(panel, leaning=(shape.front(), checks.LEANS_MM + 1))}["hangs"]
    assert too_far["status"] == "look"  # further than a printer steps out, it hangs after all
