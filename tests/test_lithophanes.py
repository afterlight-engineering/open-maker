"""My lithophanes: photos kept beside the settings, each with the panel it was made for, its framing and a lit picture."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from conftest import Ask, draws
from test_brought import send  # noqa: F401 - a fixture
from test_lithophane_part import LAMP, PANEL
from test_relief import png

from open_maker import lithophanes, relief
from open_maker.engine import reading
from open_maker.engine.errors import MakerError
from open_maker.engine.program import SAMPLE, validate_source
from open_maker.lithophanes import Lithophanes, fits, geometry_of, lit
from open_maker.server import Maker

SMALL = relief.lithophane({"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25, "z": 8})
MEDIUM = relief.lithophane({"style": "curved", "inner_radius": 100.0, "arc": 90, "height": 125.0})
FLAT = relief.lithophane(PANEL)
has_sips = pytest.mark.skipif(sys.platform != "darwin" or not reading.can_read(), reason="photos are read with a program of macOS, and on Windows in another way (test_windows.py)")


def test_a_lithophane_keeps_its_panel_as_lithophane_geometry_says_it() -> None:
    assert geometry_of(SMALL) == {"schema": "lithophane-geometry.v1", "units": "mm", "style": "curved", "inner_radius": 76.554, "arc_degrees": 90.0, "height": 96.25, "thickness": 3.0, "min_thickness": 0.8}
    assert geometry_of(FLAT) == {"schema": "lithophane-geometry.v1", "units": "mm", "style": "flat", "width": 40.0, "height": 30.0, "thickness": 3.0, "min_thickness": 0.8}


@pytest.mark.parametrize(
    ("made_for", "shape", "fit"),
    [
        (SMALL, SMALL, True),
        (SMALL, MEDIUM, True),  # the same photo, framed the same way, in a larger window
        (SMALL, relief.lithophane({"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25, "thick": 2.0}), True),
        (FLAT, SMALL, False),  # another kind of lamp
        (SMALL, FLAT, False),
        (FLAT, relief.lithophane({**PANEL, "width": 41}), True),
    ],
)
def test_a_lithophane_fits_every_panel_of_its_kind(made_for: relief.Lithophane, shape: relief.Lithophane, fit: bool) -> None:
    assert fits(geometry_of(made_for), shape) is fit


def test_lit_thin_is_bright_and_thick_is_dark() -> None:
    red, green, blue = lit(np.array([[0.0, 0.5, 1.0]]), SMALL)[0].T
    assert red[0] < red[1] < red[2] == pytest.approx(1.0) and red[0] == pytest.approx(np.exp(-1.0 * 2.2) ** (1 / 2.2))
    assert red[0] > green[0] > blue[0] and blue[2] == pytest.approx(1.0)  # thick is a warm brown, as a photo of our lamp shows it


class Brought:
    """What waits to go with a message: here, one picture."""

    def __init__(self) -> None:
        self.waiting: dict[str, tuple[bytes, str, str]] = {"aaaaaaaaaaaa": (png(8, 6, lambda x, y: (255, 255, 255)), "png", "Grandma at the sea.png")}

    def take_picture(self, id_: str) -> tuple[bytes, str, str] | None:
        return self.waiting.pop(id_, None)


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lithophanes:
    # A photo with black on its left and light grey on its right: only the box reads photos, and here it gives these numbers
    monkeypatch.setattr(reading, "whole_grey", lambda *_: np.linspace(0, 0.8, 400)[None, :].repeat(300, axis=0))
    return Lithophanes(tmp_path / "lithophanes", Brought())  # type: ignore[arg-type]


def test_a_photo_is_kept_with_its_panel_and_its_lit_picture_and_given_to_a_panel_that_fits(library: Lithophanes) -> None:
    card = library.add("aaaaaaaaaaaa", SMALL)
    assert card["name"] == "Grandma at the sea" and card["geometry"] == geometry_of(SMALL) and card["fits"] and card["framing"] == lithophanes.FRAMING
    place = library.folder / card["id"]
    assert sorted(one.name for one in place.iterdir()) == ["about.json", "grey.npy", "lit.png", "photo.png"]
    assert library.picture(card["id"]).startswith(b"\x89PNG")
    columns, rows, _ = SMALL.window()
    grey = library.grey(card["id"], SMALL)
    assert grey is not None and grey.shape == (rows, columns) and grey[:, 0].max() < 0.2 and grey[:, -1].min() > 0.7
    assert library.grey("bbbbbbbbbbbb", SMALL) is None and library.grey("../../etc", SMALL) is None
    columns, rows, _ = MEDIUM.window()
    larger = library.grey(card["id"], MEDIUM)  # the medium lamp frames the same photo for its own window
    assert larger is not None and larger.shape == (rows, columns) and larger[:, 0].max() < 0.2 and larger[:, -1].min() > 0.7
    with pytest.raises(MakerError, match="made for another kind of lamp"):
        library.grey(card["id"], FLAT)


def test_a_lithophane_keeps_the_size_it_was_made_at_and_is_framed_anew_for_the_panel_it_is_framed_in(library: Lithophanes) -> None:
    card = library.add("aaaaaaaaaaaa", SMALL, 0)
    assert card["size"] == 0 and library.cards()[0]["size"] == 0
    framed = library.change(card["id"], {"zoom": 2}, MEDIUM, anew=False, size=1)
    assert framed["id"] == card["id"] and framed["size"] == 1 and framed["geometry"] == geometry_of(MEDIUM) and framed["framing"]["zoom"] == 2
    assert library.cards()[0]["size"] == 1 and library.cards()[0]["geometry"] == geometry_of(MEDIUM)
    unsized = library.change(card["id"], {}, SMALL, anew=True)
    assert "size" not in unsized and "size" not in next(one for one in library.cards() if one["id"] == unsized["id"])


def test_a_design_lists_all_of_them_and_says_which_were_made_for_another_kind_of_lamp(library: Lithophanes) -> None:
    library._brought.waiting["cccccccccccc"] = library._brought.waiting["aaaaaaaaaaaa"]  # type: ignore[attr-defined]
    flat, medium = library.add("aaaaaaaaaaaa", FLAT), library.add("cccccccccccc", MEDIUM)
    listed = {card["id"]: (card["fits"], card["says"]) for card in library.cards(SMALL) if card["id"] != SAMPLE}
    assert listed == {flat["id"]: (False, "Made for another kind of lamp"), medium["id"]: (True, "")}
    assert all(card["fits"] for card in library.cards())
    library.remove(flat["id"])
    assert [card["id"] for card in library.cards(SMALL)] == [medium["id"], SAMPLE]  # our sample comes last


def test_what_is_no_photo_or_a_damaged_folder_is_not_taken(library: Lithophanes) -> None:
    with pytest.raises(MakerError, match="Add a photo"):
        library.add("dddddddddddd", SMALL)
    card = library.add("aaaaaaaaaaaa", SMALL)
    about = library.folder / card["id"] / "about.json"
    about.write_text(json.dumps({**json.loads(about.read_text()), "geometry": {"style": "round"}}))
    assert library.cards() == [] and library.grey(card["id"], SMALL) is None
    with pytest.raises(MakerError, match="not here"):
        library.picture(card["id"])


def test_a_link_in_the_library_is_not_followed(library: Lithophanes, tmp_path: Path) -> None:
    card = library.add("aaaaaaaaaaaa", SMALL)
    place = library.folder / card["id"]
    secret = tmp_path / "secret.npy"
    (place / "grey.npy").rename(secret)
    (place / "grey.npy").symlink_to(secret)
    assert library.cards() == [] and library.grey(card["id"], SMALL) is None
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (library.folder / "eeeeeeeeeeee").symlink_to(elsewhere, target_is_directory=True)
    assert library.cards() == []


def test_a_library_holds_so_many(library: Lithophanes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lithophanes, "MOST", 1)
    library.add("aaaaaaaaaaaa", SMALL)
    with pytest.raises(MakerError, match="hold 1 photos"):
        library.add("aaaaaaaaaaaa", SMALL)


@draws
@has_sips
def test_a_photo_is_added_from_the_page_and_its_panel_is_drawn(ask: Ask, maker: Maker, send: Any) -> None:  # noqa: F811 - the fixture
    design = maker.designs.new("Lamp")
    maker.designs.add(design, maker.engine.draw(LAMP), "First")
    status, card = send("sea.png", png(120, 90, lambda x, y: (0, 0, 0) if x < 40 else (255, 255, 255)))
    assert status == 200 and card["kind"] == "picture"
    which = {"design": design.id, "number": 1, "photo": "photo"}
    added = ask("/api/lithophanes/add", {**which, "file": card["id"]})[1]["data"]
    one = added["lithophane"]
    assert one["fits"] and [card["id"] for card in added["lithophanes"]] == [one["id"], SAMPLE] and one["geometry"] == geometry_of(FLAT)
    assert ask(f"/api/lithophanes/{one['id']}.png")[1].startswith(b"\x89PNG")
    assert ask("/api/lithophanes/add", {**which, "file": card["id"]})[0] == 422  # it was taken, and is not waiting any more

    shown = ask("/api/resize", {"design": design.id, "number": 1, "sizes": {"photo": one["id"]}})[1]["data"]
    version = maker.designs.version(design, shown["design"]["shown"])
    panel = next(part for part in version.parts if part["name"] == "Panel")
    assert version.sizes["photo"] == one["id"] and panel["seam"] == FLAT.seam() and panel["triangles"] > 10_000
    assert ask("/api/lithophanes", which)[1]["data"]["lithophanes"][0]["fits"]

    looked = ask("/api/lithophanes/look", {**which, "id": one["id"], "framing": {"zoom": 2}})[1]["data"]
    assert looked["lit"].startswith("data:image/png;base64,") and looked["framing"]["zoom"] == 2.0
    assert ask(f"/api/lithophanes/{one['id']}/photo")[1][:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\xff\xd8\xff\xdb")
    again = ask("/api/lithophanes/change", {**which, "id": one["id"], "framing": {"grey": True}, "anew": True})[1]["data"]
    assert again["lithophane"]["id"] != one["id"] and len(again["lithophanes"]) == 3  # with our sample
    assert ask("/api/lithophanes/look", {**which, "id": one["id"], "framing": {"zoom": 9}})[0] == 422


def test_our_sample_comes_with_open_maker_goes_into_any_panel_and_stays_out_of_the_list_once_taken_away(library: Lithophanes) -> None:
    assert lithophanes.SAMPLE_PHOTO.stat().st_size < 400_000  # a photo of ours, small enough to come along
    assert library.cards() == []  # nothing asked for a panel yet
    sample = next(card for card in library.cards(SMALL) if card["id"] == SAMPLE)
    assert sample["sample"] and sample["name"] == "Sample" and sample["fits"] and sample["framing"] == lithophanes.FRAMING
    assert all(card["fits"] for card in library.cards(FLAT) if card["id"] == SAMPLE)  # any kind of lamp
    grey = library.grey(SAMPLE, FLAT)
    assert grey is not None and grey.shape == FLAT.window()[1::-1]
    library.remove(SAMPLE)
    assert [card for card in library.cards(SMALL) if card["id"] == SAMPLE] == [] and not (library.folder / SAMPLE).exists()
    again = library.grey(SAMPLE, SMALL)  # a design that starts with it, like our lamp, still draws: it comes with Open Maker
    assert again is not None and again.shape == SMALL.window()[1::-1] and library.cards(SMALL) == []


def test_a_photo_may_start_with_our_sample() -> None:
    schema = validate_source('PARAMS = {"photo": {"label": "Photo", "lithophane": "Panel", "start": "sample"}}\ndef build(p):\n    return Box(1, 1, 1)\n')
    assert schema["photo"]["value"] == SAMPLE
    with pytest.raises(MakerError, match="start may only be"):
        validate_source('PARAMS = {"photo": {"label": "Photo", "lithophane": "Panel", "start": "mine"}}\ndef build(p):\n    return Box(1, 1, 1)\n')
