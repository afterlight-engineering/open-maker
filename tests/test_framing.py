"""Make a lithophane: the photo framed in the panel's window, its sides filled, its background grey and its levels, in numbers.

The photo was read in the box once, when it was added. All of this is done on its brightness, and seen lit at once.
"""

from __future__ import annotations

import base64
from pathlib import Path

import numpy as np
import pytest
from test_lithophanes import SMALL, Brought

from open_maker.engine import reading
from open_maker.engine.errors import MakerError
from open_maker.lithophanes import FRAMING, Lithophanes, frame, framed, framing_of

ASPECT = 1.25


def ramp(height: int = 300, width: int = 400) -> np.ndarray:
    """Dark on the left, light on the right."""

    return np.linspace(0, 1, width)[None, :].repeat(height, axis=0)


CUT = {"fill": False, "grey": False}  # the middle of the photo, as wide as the window, and nothing else done


def test_at_first_all_of_the_photo_is_there_and_cut_it_is_the_middle_as_wide_as_the_window() -> None:
    assert framing_of({}) == FRAMING and FRAMING["fill"] and FRAMING["grey"]
    assert frame(400, 300, ASPECT, FRAMING) == pytest.approx((0, -10, 400, 320))  # all of it, nothing cut off
    assert frame(400, 300, ASPECT, {**FRAMING, **CUT}) == pytest.approx((12.5, 0, 375, 300))
    seen = framed(ramp(), 50, 40, ASPECT, CUT)
    # each point is the middle of its share: the first 12.5 + 3.75 pixels in, the last as far from the right
    assert seen.shape == (40, 50) and seen[0, 0] == pytest.approx(15.75 / 399, abs=0.002) and seen[0, -1] == pytest.approx(383.25 / 399, abs=0.002)


def test_the_frame_moves_and_zooms_and_stays_on_the_photo() -> None:
    assert frame(400, 300, ASPECT, {**FRAMING, **CUT, "zoom": 2.0, "x": 0.25}) == pytest.approx((6.25, 75, 187.5, 150))
    assert frame(400, 300, ASPECT, {**FRAMING, **CUT, "zoom": 2.0, "x": 0.0})[0] == pytest.approx(0)  # as far left as it may
    assert frame(400, 300, ASPECT, {**FRAMING, **CUT, "zoom": 2.0, "x": 0.75})[0] == pytest.approx(300 - 93.75)
    left, right = framed(ramp(), 50, 40, ASPECT, {**CUT, "zoom": 2.0, "x": 0.0}), framed(ramp(), 50, 40, ASPECT, {**CUT, "zoom": 2.0, "x": 1.0})
    assert left.mean() < 0.3 < 0.7 < right.mean()


def test_fill_the_sides_takes_all_of_a_portrait_and_draws_its_background_on() -> None:
    portrait = np.full((400, 200), 0.8)
    portrait[150:250, 70:130] = 0.1  # somebody in front of a light wall
    assert frame(200, 400, ASPECT, {**FRAMING, "fill": True}) == pytest.approx((-150, 0, 500, 400))
    seen = framed(portrait, 100, 80, ASPECT, {"fill": True})
    assert np.allclose(seen[:, :20], 0.8, atol=0.01) and np.allclose(seen[:, -20:], 0.8, atol=0.01)  # the wall goes on
    assert seen[40, 50] < 0.2  # all of them is there, not cut off
    assert framed(portrait, 100, 80, ASPECT, CUT)[40, 50] < 0.2 and framed(portrait, 100, 80, ASPECT, CUT)[0, 50] == pytest.approx(0.8)


def test_a_white_background_becomes_an_even_grey_and_white_inside_stays() -> None:
    photo = np.full((300, 375), 1.0)
    photo[60:240, 90:285] = 0.2  # a dark coat
    photo[120:150, 170:200] = 1.0  # with a white collar
    seen = framed(photo, 125, 100, ASPECT, {"grey": True})
    assert np.allclose(seen[:10], 0.5) and np.allclose(seen[:, :10], 0.5)
    assert seen[45, 62] == pytest.approx(1.0) and seen[60, 60] == pytest.approx(0.2)
    assert framed(photo, 125, 100, ASPECT, CUT)[0, 0] == pytest.approx(1.0)


def test_levels_make_what_is_dark_black_and_what_is_light_white() -> None:
    seen = framed(np.full((30, 40), 0.3) + np.eye(30, 40) * 0.4, 40, 30, 40 / 30, {"low": 0.3, "high": 0.7})
    assert seen.min() == pytest.approx(0.0) and seen.max() == pytest.approx(1.0)


@pytest.mark.parametrize(
    "said",
    [{"zoom": 0.5}, {"zoom": 9}, {"x": 2}, {"low": 0.6, "high": 0.5}, {"low": 0.5, "high": 0.52}, {"fill": 1}, {"crop": True}, {"x": float("nan")}, "middle"],
)
def test_a_framing_that_makes_no_sense_is_refused(said: object) -> None:
    with pytest.raises(MakerError):
        framing_of(said)


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lithophanes:
    monkeypatch.setattr(reading, "whole_grey", lambda *_: ramp(600, 800))
    return Lithophanes(tmp_path / "lithophanes", Brought())  # type: ignore[arg-type]


def test_it_is_seen_lit_before_it_is_kept_and_kept_with_the_lithophane(library: Lithophanes) -> None:
    card = library.add("aaaaaaaaaaaa", SMALL)
    before = (library.folder / card["id"] / "lit.png").read_bytes()
    looked = library.look(card["id"], {**CUT, "zoom": 2.0, "x": 0.0}, SMALL)
    assert base64.b64decode(looked["lit"].split(",", 1)[1]).startswith(b"\x89PNG") and looked["frame"]["left"] == pytest.approx(0) and looked["frame"]["width"] == pytest.approx(600 * SMALL.window()[2] / 2 / 800)
    assert library.cards()[0]["framing"] == FRAMING  # only looked at

    kept = library.change(card["id"], {**CUT, "zoom": 2.0, "x": 0.0}, SMALL, anew=False)
    assert kept["id"] == card["id"] and library.cards()[0]["framing"]["zoom"] == 2.0
    assert (library.folder / card["id"] / "lit.png").read_bytes() != before
    grey = library.grey(card["id"], SMALL)
    assert grey is not None and grey.mean() < 0.3  # the panel has the left of the photo now


def test_framed_anew_it_is_another_lithophane_and_the_one_before_stays(library: Lithophanes) -> None:
    card = library.add("aaaaaaaaaaaa", SMALL)
    other = library.change(card["id"], {"grey": True, "low": 0.1}, SMALL, anew=True)
    assert other["id"] != card["id"] and {one["id"]: one["framing"]["low"] for one in library.cards()} == {card["id"]: 0.0, other["id"]: 0.1}
    assert library.photo(other["id"])[0] == "image/png"


def test_the_soft_edge_of_a_white_background_goes_grey_as_well() -> None:
    photo = np.full((512, 640), 1.0)
    photo[101:412, 161:480] = 0.9  # a light rim, as a photo has where it was made smaller, between the coarse cells where the background is looked for
    photo[104:409, 164:477] = 0.2  # round a dark coat
    seen = framed(photo, 640, 512, 640 / 512, {"grey": True})
    assert np.allclose(seen[101:104, 200:400], 0.5) and np.allclose(seen[200:300, 161:164], 0.5)
    assert np.allclose(seen[409:412, 200:400], 0.5) and np.allclose(seen[200:300, 477:480], 0.5)
    assert np.allclose(seen[150:350, 200:400], 0.2)


def test_a_photo_made_smaller_takes_in_all_its_pixels_so_a_fine_pattern_is_no_specks() -> None:
    checks = (np.indices((900, 1200)).sum(axis=0) % 2).astype(np.float64)  # a checked shirt, one pixel each, seen far smaller
    seen = framed(checks, 160, 120, 1200 / 900, {"fill": False, "grey": False})
    assert np.allclose(seen, 0.5, atol=0.02)  # its grey, and not some points black and some white

    stripes = np.zeros((600, 800))
    stripes[:, 400:] = 1.0  # a hard edge stays where it is and stays sharp, without rings past black and white
    seen = framed(stripes, 200, 150, 800 / 600, {"fill": False, "grey": False})
    assert seen.min() >= 0 and seen.max() <= 1 and seen[:, 97].max() < 0.05 and seen[:, 102].min() > 0.95


def test_a_photo_just_as_large_as_the_panel_is_taken_as_it_is() -> None:
    photo = np.random.default_rng(3).random((40, 50))
    assert np.allclose(framed(photo, 50, 40, 50 / 40, {"fill": False, "grey": False}), photo)


def portrait_on_white(height: int = 400, width: int = 300) -> np.ndarray:
    """Somebody in a dark coat that reaches the bottom and both sides of the photo, before a white wall."""

    photo = np.full((height, width), 1.0)
    photo[100:220, 110:190] = 0.3  # the head
    photo[220:, :] = 0.15  # the coat
    return photo


def test_at_first_a_portrait_lies_on_an_even_grey_and_its_coat_goes_on_beyond_it_as_we_did_by_hand() -> None:
    photo = portrait_on_white()
    photo[300:, 140:160] = 1.0  # a white shirt that reaches the bottom
    seen = framed(photo, 125, 100, ASPECT)
    beside = frame(300, 400, ASPECT, FRAMING)[0] / frame(300, 400, ASPECT, FRAMING)[2] * -125  # how many columns lie beside the photo
    assert beside == pytest.approx(25)
    assert np.allclose(seen[:40, :24], 0.5) and np.allclose(seen[:40, -24:], 0.5)  # beside the wall grey
    assert seen[70:, :24].max() < 0.2 and seen[70:, -24:].max() < 0.2  # beside the coat the coat goes on, and doesn't stop at the photo
    assert np.allclose(seen[:10, 50:75], 0.5) and seen[80:, 50:58].max() < 0.2  # the wall grey, the coat as it is
    assert seen[90:, 61:64].min() > 0.9  # the shirt reaches the bottom and stays white: from below nothing is background
    assert max(seen[:, :24].max(), seen[:, -24:].max()) <= 0.5 + 1e-9  # where the shoulder meets the wall, the filled rows leave no light band


def test_beside_a_photo_without_a_white_background_its_sides_go_on_as_they_are() -> None:
    dark = np.full((400, 300), 0.3)
    dark[150:250, 100:200] = 0.7
    seen = framed(dark, 125, 100, ASPECT)
    assert np.allclose(seen[:, :25], 0.3, atol=0.01) and np.allclose(seen[:, -25:], 0.3, atol=0.01)


def test_the_soft_edge_round_hair_goes_grey_and_leaves_no_bright_rim() -> None:
    photo = np.full((300, 375), 1.0)
    photo[60:240, 90:285] = 0.1  # dark hair
    for ring, light in enumerate((0.75, 0.65, 0.55)):  # its soft edge, lighter outwards
        photo[59 - ring, 90:285] = photo[240 + ring, 90:285] = light
        photo[60:240, 89 - ring] = photo[60:240, 285 + ring] = light
    seen = framed(photo, 375, 300, ASPECT, {"grey": True})
    assert seen[57:60, 150:250].max() <= 0.5 and seen[150:200, 87:90].max() <= 0.5  # nothing lighter than the grey round it
    assert np.allclose(seen[100:200, 150:250], 0.1)
