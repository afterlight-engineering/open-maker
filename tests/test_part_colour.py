"""A part may say what it is printed in, like the white panel of a lamp. That counts until somebody chooses otherwise."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import pytest
from conftest import TRAY, Ask, draws
from test_colour import GREEN, LEMON, turn, worn

from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.filaments.match import Wish, nearest
from open_maker.filaments.shelf import Filaments
from open_maker.filaments.tool import as_the_program_says
from open_maker.parts import named
from open_maker.parts.named import Part
from open_maker.server import Maker

WHITE = {"name": "White", "hex": "#f3f1ea"}


def read(colour: Any, **more: Any) -> dict[str, Any]:
    return named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "colour": colour, **more}], 2)[1]


def test_a_part_says_its_colour_by_one_of_our_names_or_in_six_digits() -> None:
    assert read("white")["colour"] == WHITE and read(" WHITE ")["colour"] == WHITE
    assert read("#ABCDEF")["colour"] == {"name": "#abcdef", "hex": "#abcdef"} and read("abcdef")["colour"]["hex"] == "#abcdef"
    assert named.read([{"name": "Base", "triangles": 1}], 1)[0]["colour"] is None


@pytest.mark.parametrize("colour", ["fuchsia", "#abcde", 7, ["#ffffff"], ""])
def test_a_colour_that_is_neither_is_refused_in_plain_words(colour: Any) -> None:
    with pytest.raises(MakerError, match=r"colour is six digits like \"#f3f1ea\", or one of teal, white, black"):
        read(colour)


def test_what_is_bought_has_no_colour_to_print() -> None:
    with pytest.raises(MakerError, match="is bought, so it neither bends, has a fit nor a colour"):
        read("white", bought="A light")


def test_the_colour_is_kept_with_the_version() -> None:
    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    kept = named.kept(named.divided(named.read([{"name": "Base", "triangles": 1}, {"name": "Panel", "triangles": 1, "colour": "white"}], 2), [triangle, triangle]))
    assert kept[1]["colour"] == WHITE and "colour" not in kept[0]
    assert named.again(kept)[1]["colour"] == WHITE
    assert named.again([kept[0], {**kept[1], "colour": {"name": "Lamp white", "hex": "#FFFFFF"}}])[1]["colour"] == {"name": "Lamp white", "hex": "#ffffff"}


def dressed_by(maker: Maker, design: Any) -> Any:
    """A version of a tree with a star, the star white as its program says, without the box."""

    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    parts = (Part("Tree", [triangle]), Part("Star", [triangle], colour=WHITE))
    return maker.designs.add(design, Drawing(TRAY, {}, {}, [triangle] * 2, binary_stl([triangle] * 2), (), parts), "x")


def test_the_ai_draws_a_part_in_the_colour_of_its_program_unless_it_says_another(maker: Maker) -> None:
    first = turn(maker, "a small tree with a star")
    version = dressed_by(maker, first.design)
    first.made.append(version.number)
    says = first._paint(GREEN, [], ["Tree", "Star"], {"Star": WHITE})
    white = nearest(Wish("White", WHITE["hex"])).filament["name"]
    assert worn(first.design) == {"Star": white} and "“Star” is shown in" in says

    again = turn(maker, "a lemon star", first.design)
    again.made.append(dressed_by(maker, first.design).number)
    again._paint(GREEN, [{"part": "Star", **LEMON}], ["Tree", "Star"], {})  # the star has one already, so the program's counts no more
    assert worn(first.design) == {"Star": "Bahama Yellow"}


def test_the_persons_colour_counts_more_than_the_programs(maker: Maker, ask: Ask) -> None:
    filaments = Filaments(maker.settings, maker.designs)
    design = maker.designs.new("Tree")
    version = dressed_by(maker, design)
    as_the_program_says(filaments, design, version.parts)
    assert worn(design) == {"Star": nearest(Wish("White", WHITE["hex"])).filament["name"]} and not design.dressed["Star"].get("by_hand")

    ask("/api/filaments/paint", {"design": design.id, "part": "Star", "name": "Red", "hex": "#c0392b"})
    as_the_program_says(filaments, design, version.parts)
    assert worn(design) == {"Star": "Red"}

    ask("/api/filaments/paint", {"design": design.id, "name": "Olive", "hex": "#6b6a3c"})  # one colour for all of it
    as_the_program_says(filaments, design, dressed_by(maker, design).parts)
    assert design.dressed == {} and design.filament["name"] == "Olive"


# A lamp: a base, and a panel that its program prints in white, shown with the second choice.
LAMP = '''\
from build123d import *

PARAMS = {
    "wide": {"value": 40, "min": 20, "max": 60, "step": 1, "label": "Width"},
    "panel": {"label": "Panel", "choices": ["None", "Flat"], "value": 0, "picks": True},
}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def build(p):
    return {
        "Base": Box(p["wide"], 20, 5, align=LOW),
        "Cup": {"shape": Pos(p["wide"] / 2 + 10, 0, 0) * Cylinder(5, 10, align=LOW)},
        "Panel": {"shape": Pos(0, 0, 5) * Box(30, 2, 40, align=LOW), "when": {"panel": 1}, "colour": "#ffffff", "lies_on": "back"},
    }
'''


@draws
def test_a_pick_that_shows_a_part_with_its_own_colour_dresses_it_and_the_3mf_has_it(ask: Ask, maker: Maker) -> None:
    design = maker.designs.new("Lamp")
    maker.designs.add(design, maker.engine.draw(LAMP), "First")
    assert design.dressed == {}
    status, said = ask("/api/resize", {"design": design.id, "number": 1, "sizes": {"panel": 1}})
    assert status == 200 and [one["name"] for one in said["data"]["version"]["mesh"]["parts"]] == ["Base", "Cup", "Panel"]
    panel = said["data"]["design"]["dressed"]["Panel"]
    assert panel["name"] == nearest(Wish("#ffffff", "#ffffff")).filament["name"] and "by_hand" not in panel
    model = zipfile.ZipFile(io.BytesIO(ask(f"/api/designs/{design.id}/2.3mf")[1])).read("3D/Objects/object_1.model").decode()
    assert panel["hexes"][0].upper() in model.upper()

    other = maker.designs.new("Lamp by hand")
    status, said = ask("/api/program", {"design": other.id, "code": LAMP.replace('"value": 0, "picks"', '"value": 1, "picks"')})  # a program written by hand
    assert status == 200 and said["data"]["design"]["dressed"]["Panel"]["name"] == panel["name"]
