"""The colour of a thing: from what an AI says it looks like to a filament that somebody can buy, and whose choice counts."""

from __future__ import annotations

import json

import pytest
from conftest import TRAY, Ask, draws
from things import THINGS

from open_maker.designs import Design
from open_maker.engine import Drawing
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.filaments.eye import between
from open_maker.filaments.filament import name_of
from open_maker.filaments.match import LIMIT, Wish, nearest, said, wish
from open_maker.filaments.ours import COLOURS
from open_maker.filaments.shelf import believable, everything
from open_maker.filaments.shelf import looks as in_a_word
from open_maker.parts.named import Part
from open_maker.server import Maker
from open_maker.turn import TOOLS, Turn

LEMON = {"name": "lemon yellow", "hex": "#f2d43a"}
ORANGE = {"name": "orange", "hex": "#f08a1c"}
SPACE = 1e-4


def test_the_distance_is_the_one_of_ciede2000() -> None:
    """From the table that Sharma, Wu and Dalal gave with it, above all the pairs where a wrong program goes wrong."""

    for one, other, far in (
        ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0), ((50, 0, 0), (50, -1, 2), 2.3669),
        ((50, 2.49, -0.001), (50, -2.49, 0.0009), 7.1792), ((50, 2.49, -0.001), (50, -2.49, 0.0011), 7.2195), ((50, -0.001, 2.49), (50, 0.0009, -2.49), 4.8045),
        ((50, 2.5, 0), (73, 25, -18), 27.1492), ((50, 2.5, 0), (56, -27, -3), 31.9030), ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644), ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
    ):  # fmt: skip
        assert between(one, other) == pytest.approx(far, abs=SPACE) and between(other, one) == pytest.approx(far, abs=SPACE)


@pytest.mark.parametrize(("thing", "value", "looks"), THINGS)
def test_a_thing_gets_plain_pla_in_its_own_colour(thing: str, value: str, looks: str) -> None:
    found = nearest(Wish(thing, value))
    its = found.filament
    assert found.apart <= LIMIT, thing
    assert its["material"] in ("PLA", "PLA+") and its["finish"] == "" and not its["fill"] and len(its["hexes"]) == 1
    assert in_a_word(its) in looks.split("/"), f"{thing}: {name_of(its)}"


def test_numakers_comes_first_and_the_next_maker_when_it_is_clearly_off() -> None:
    assert nearest(Wish("tomato", "#d6301f")).filament["maker"] == "Numakers"  # although Bambu Lab's red is a little nearer
    assert nearest(Wish("aubergine", "#432650")).filament["maker"] == "Bambu Lab"  # the nearest of Numakers is a dark blue
    assert nearest(Wish("sky", "#8ec5e8")).filament["maker"] not in ("Numakers", "Bambu Lab")  # there it would be silver


def test_what_the_person_names_is_looked_for_by_its_name() -> None:
    def asked(words: str, value: str, name: str = "") -> str:
        return name_of(nearest(Wish(name or words, value, words)).filament)

    assert asked("Bambu's matte lilac", "#b9a2d8", "Bambu matte lilac") == "Bambu Lab · PLA Matte · Lilac Purple"
    assert asked("forest green", "#228b22") == "Numakers · PLA+ · Forest Green"
    assert asked("silk gold", "#d4a937") == "Bambu Lab · PLA Silk · Gold"
    assert asked("PETG black", "#1a1a1a") == "Bambu Lab · PETG · Black"
    assert asked("rot", "#cc2222", "red") == "Numakers · PLA+ · Nuclear Red"
    assert asked("polar white", "#f4f7fa") == "Numakers · PLA+ · Cool White"  # and not the maker Polar Filament
    assert asked("lemon yellow", "#f2d43a") == "Numakers · PLA+ · Bahama Yellow"  # its Lemon Yellow is an orange
    off = nearest(Wish("Numakers aubergine", "#432650", "aubergine from Numakers"))
    assert off.filament["maker"] == "Numakers" and off.nearer["name"] == "Indigo Purple"
    assert nearest(Wish("Numakers matte red", "#c02020", "matte red from Numakers")).without == "matte"


def test_silk_and_petg_only_when_the_person_said_so() -> None:
    assert name_of(nearest(Wish("Bambu silk gold PETG", "#d4a937")).filament).split(" · ")[1] in ("PLA+", "PLA Basic", "PLA")
    assert nearest(Wish("black", "#222222", "", bends=True)).filament["material"].startswith("TPU")
    assert wish({**LEMON, "material": "PETG"}) == Wish("lemon yellow", "#f2d43a")


def test_what_an_ai_says_wrongly_holds_nothing_up() -> None:
    for wrong in (None, "yellow", [], {}, {"name": "yellow"}, {"name": "yellow", "hex": "yellow"}, {"hex": 7}):
        assert wish(wrong) is None
    assert wish({"hex": "F2D43A", "asked": ["x"]}) == Wish("#f2d43a", "#f2d43a")


def test_the_persons_words_count_when_they_are_really_there() -> None:
    assert said("red", "A RED hook, please") and said("forest green", "make it forest green.") and said("लाल", "एक लाल हुक")
    assert not said("red", "a shred of doubt") and not said("green forest", "forest green") and not said("", "red")


# Whose choice counts


def turn(maker: Maker, message: str, design=None) -> Turn:  # noqa: ANN001
    return Turn(maker.engine, maker.designs, design or maker.designs.new(message), maker.plugins, message)


def add(now: Turn, colour: dict | None) -> str:
    """A drawing without the box: only what comes after it."""

    triangle = [((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))]
    now.made.append(now.designs.add(now.design, Drawing(TRAY, {}, {}, triangle, b"", ()), "x").number)
    return now._paint(colour)


def test_the_colour_follows_the_design_until_the_person_chooses_one(maker: Maker, ask: Ask) -> None:
    first = turn(maker, "a lemon")
    assert add(first, LEMON) == "Shown in Numakers · PLA+ · Bahama Yellow."
    design = first.design
    assert design.filament["name"] == "Bahama Yellow" and not design.painted
    assert add(turn(maker, "a little rounder", design), {"name": "yellow", "hex": "#f4d03c"}) == ""  # the same colour, so it doesn't jump
    add(turn(maker, "make it an orange", design), ORANGE)
    assert design.filament["name"] == nearest(Wish("", ORANGE["hex"])).filament["name"] != "Bahama Yellow"

    ask("/api/filaments/paint", {"design": design.id, "name": "Olive", "hex": "#6b6a3c"})
    add(turn(maker, "now a lemon again", design), LEMON)
    assert design.filament["name"] == "Olive"
    maker.designs._open.clear()
    kept = maker.designs.open(design.id)
    assert kept.painted and kept.filament["name"] == "Olive" and json.loads((kept.folder / "design.json").read_text(encoding="utf-8"))["painted"] is True


def test_a_colour_that_the_person_says_counts_like_one_they_press(maker: Maker, ask: Ask) -> None:
    red = {"name": "red", "hex": "#c81e1e", "asked": "red"}
    first = turn(maker, "a red hook")
    add(first, red)
    design = first.design
    assert design.painted and design.filament["name"] == "Nuclear Red"
    add(turn(maker, "a bit longer", design), LEMON)
    assert design.filament["name"] == "Nuclear Red"
    add(turn(maker, "in forest green, please", design), {"name": "forest green", "hex": "#1f7a3d", "asked": "forest green"})
    assert design.filament["name"] == "Forest Green"
    ask("/api/filaments/paint", {"design": design.id, "id": "numakers/pla-plus/thanos-purple"})
    add(turn(maker, "5 mm longer", design), red)  # it only remembers the red from the beginning
    assert design.filament["name"] == "Thanos Purple"


def test_words_from_before_the_first_drawing_count_too(maker: Maker) -> None:
    now = turn(maker, "5 mm")
    maker.designs.say(now.design, {"who": "you", "text": "A red hook"}, {"who": "ai", "text": "", "questions": [{"question": "How thick is the shelf?"}]})
    add(now, {"name": "red", "hex": "#c81e1e", "asked": "red"})
    assert now.design.painted


def test_a_colour_pressed_while_the_ai_goes_on_stays(maker: Maker, ask: Ask) -> None:
    now, red = turn(maker, "a red hook"), {"name": "red", "hex": "#c81e1e", "asked": "red"}
    add(now, red)
    ask("/api/filaments/paint", {"design": now.design.id, "id": "numakers/pla-plus/thanos-purple"})
    add(now, red)
    assert now.design.filament["name"] == "Thanos Purple"


def test_a_design_from_before_keeps_what_it_has(maker: Maker) -> None:
    old = maker.designs.new("Hook")
    add(turn(maker, "a hook", old), None)
    assert old.filament is None and "colour" not in maker.designs.all()[0]
    add(turn(maker, "longer", old), LEMON)
    assert old.filament is None
    add(turn(maker, "and yellow", old), {**LEMON, "asked": "yellow"})
    assert old.filament["name"] == "Bahama Yellow" and maker.designs.all()[0]["colour"] == "#ffcc33"


def test_another_colour_alone_needs_no_drawing(maker: Maker) -> None:
    now = turn(maker, "make it forest green")
    said = now.use("filaments", {"colour": {"name": "forest green", "hex": "#228b22", "asked": "forest green"}})
    assert not said.failed and "Numakers · PLA+ · Forest Green" in said.text and now.design.painted
    said = now.use("filaments", {"colour": {"name": "Numakers matte aubergine", "hex": "#432650", "asked": "matte aubergine from Numakers"}})
    assert "none with matte" in said.text and "Nearer is Bambu Lab · PLA Basic · Indigo Purple" in said.text


def test_the_ai_hears_whose_colour_it_is_and_what_the_last_ones_were(maker: Maker) -> None:
    first = turn(maker, "a lemon")
    add(first, LEMON)
    assert "nearest to its colour: Numakers · PLA+ · Bahama Yellow" in first.context(whole=False)
    assert "Their last designs are Numakers · PLA+ · Bahama Yellow." in turn(maker, "a hook").context(whole=True)
    maker.filaments.paint(first.design, {"id": "numakers/pla-plus/thanos-purple"})
    assert "They chose its filament themselves" in first.context(whole=False)


def test_without_the_plugin_it_is_a_plain_colour(maker: Maker) -> None:
    maker.filaments.switch(False)
    now = turn(maker, "a lemon")
    assert add(now, LEMON) == "" and now.design.filament["hexes"] == ["#f2d43a"] and now.design.filament["maker"] == ""


# A colour for each part

GREEN = {"name": "leaf green", "hex": "#3f8a3a"}


def dress(now: Turn, *colours: dict, main: dict | None = GREEN, parts: tuple[str, ...] = ("Tree", "Star")) -> str:
    """A drawing in several parts without the box."""

    triangle = ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    now.made.append(now.designs.add(now.design, Drawing(TRAY, {}, {}, [triangle] * len(parts), binary_stl([triangle] * len(parts)), (), tuple(Part(name, [triangle]) for name in parts)), "x").number)
    return now._paint(main, list(colours), list(parts))


def worn(design: Design) -> dict[str, str]:
    return {part: one["name"] for part, one in design.dressed.items()}


def test_the_ai_dresses_the_parts_and_the_person_changes_them(maker: Maker, ask: Ask) -> None:
    first = turn(maker, "a small tree with a star")
    says = dress(first, {"part": "star", **LEMON}, {"part": "Bell", **ORANGE}, "nonsense")
    design = first.design
    assert says.startswith("Shown in Numakers") and "“Star” is shown in Numakers · PLA+ · Bahama Yellow." in says
    assert worn(design) == {"Star": "Bahama Yellow"}  # there is no bell
    assert "So far: Star in Numakers · PLA+ · Bahama Yellow." in first.context(whole=False)

    assert ask("/api/filaments/paint", {"design": design.id, "part": "Star", "name": "Red", "hex": "#c0392b"})[1]["data"]["design"]["dressed"]["Star"]["name"] == "Red"
    dress(turn(maker, "a little taller", design), {"part": "Star", **LEMON}, {"part": "Tree", **ORANGE})
    assert worn(design) == {"Star": "Red", "Tree": nearest(Wish("", ORANGE["hex"])).filament["name"]}  # theirs stays, and the other one is still for the AI to choose
    dress(turn(maker, "and a yellow star, please", design), {"part": "Star", **LEMON, "asked": "yellow star"})
    assert worn(design)["Star"] == "Bahama Yellow" and design.dressed["Star"]["by_hand"]
    assert ask("/api/filaments/paint", {"design": design.id, "part": "Bell", "name": "Red", "hex": "#c0392b"})[0] == 404


def test_one_colour_for_all_of_it_takes_the_ones_of_the_parts_away_and_stays(maker: Maker, ask: Ask) -> None:
    first = turn(maker, "a small tree with a star")
    dress(first, {"part": "Star", **LEMON})
    design = first.design
    ask("/api/filaments/paint", {"design": design.id, "name": "Olive", "hex": "#6b6a3c"})
    dress(turn(maker, "a little taller", design), {"part": "Star", **LEMON})
    assert design.filament["name"] == "Olive" and not design.dressed
    dress(turn(maker, "each part in its own colour", design), {"part": "Star", **LEMON, "asked": "each part in its own colour"})
    assert worn(design) == {"Star": "Bahama Yellow"}


def test_one_colour_for_the_rest_leaves_the_parts_with_their_own_alone(maker: Maker, ask: Ask) -> None:
    first = turn(maker, "a small tree with a star")
    dress(first, {"part": "Star", **LEMON})
    design = first.design
    ask("/api/filaments/paint", {"design": design.id, "part": "Star", "name": "Red", "hex": "#c0392b"})
    ask("/api/filaments/paint", {"design": design.id, "name": "Olive", "hex": "#6b6a3c", "keep": True})
    assert design.filament["name"] == "Olive" and worn(design) == {"Star": "Red"}
    ask("/api/filaments/paint", {"design": design.id, "name": "Olive", "hex": "#6b6a3c"})
    assert not design.dressed


def test_the_ai_hears_which_parts_keep_their_own_colour(maker: Maker, ask: Ask) -> None:
    """It gave a design a grey green, told the person that the case was grey green, and the case was still red."""

    first = turn(maker, "a small tree with a star")
    assert "of their own" not in dress(first, {"part": "Star", **LEMON})  # it just said so itself
    design = first.design
    told = dress(turn(maker, "all of it in orange", design), main=ORANGE)
    assert "still in one of their own: “Star” in Numakers · PLA+ · Bahama Yellow. If" in told and "Tree" not in told
    assert "of their own" not in dress(turn(maker, "the star, too", design), {"part": "Star", **ORANGE}, main=ORANGE)
    assert worn(design) == {"Star": design.filament["name"]}  # in the same step
    ask("/api/filaments/paint", {"design": design.id, "part": "Star", "name": "Red", "hex": "#c0392b"})
    assert "“Star” in Red, which the person chose." in dress(turn(maker, "a little taller", design), {"part": "Star", **LEMON}, main=ORANGE)
    assert "of their own" not in dress(turn(maker, "without the star", design), parts=("Tree",))


def test_a_part_with_a_new_name_takes_the_colour_of_the_design_and_the_old_one_comes_back(maker: Maker, ask: Ask) -> None:
    first = turn(maker, "a small tree with a star")
    dress(first, {"part": "Star", **LEMON})
    design = first.design
    dress(turn(maker, "a bigger star", design), parts=("Tree", "Big star"))
    assert "So far none has" in turn(maker, "?", design).context(whole=False)
    add(turn(maker, "all in one piece", design), GREEN)
    assert ask(f"/api/designs/{design.id}/3.3mf")[0] == 200 and "of its own" not in turn(maker, "?", design).context(whole=False)
    ask("/api/show", {"design": design.id, "number": 1})
    assert worn(design) == {"Star": "Bahama Yellow"} and "So far: Star in" in turn(maker, "?", design).context(whole=False)


def test_the_ai_can_paint_one_part_without_a_drawing(maker: Maker) -> None:
    now = turn(maker, "a small tree with a star")
    dress(now)
    assert "Each part can have a colour of its own" in now.context(whole=False)  # its conversation may be from before there were any
    assert not now.use("filaments", {"colour": LEMON, "part": "Star"}).failed and worn(now.design) == {"Star": "Bahama Yellow"}
    chosen = now.use("filaments", {"choose": "numakers/pla-silk/bronze", "part": "Star"}).text
    assert chosen.startswith("Chosen, and the person sees that part in it: Numakers · PLA Silk · Bronze") and worn(now.design) == {"Star": "Bronze"}
    wrong = now.use("filaments", {"choose": "numakers/pla-plus/thanos-purple", "part": "Bell"})
    assert wrong.failed and "Its parts are: Tree, Star." in wrong.text
    now.use("filaments", {"colour": GREEN})
    assert not now.design.dressed


def test_the_colours_of_the_parts_outlive_an_older_open_maker(maker: Maker) -> None:
    first = turn(maker, "a small tree with a star")
    dress(first, {"part": "Star", **LEMON})
    design, mine = first.design, maker.designs
    assert mine.all()[0]["dressed"] == {"Star": "#ffcc33"} and "dressed" not in json.loads((design.folder / "design.json").read_text(encoding="utf-8"))
    assert mine.duplicate(design).dressed == design.dressed
    for _ in range(2):  # as that one does, which knows nothing of them: design.json is written anew
        mine._open.clear()
        assert worn(mine.open(design.id)) == {"Star": "Bahama Yellow"}
        mine.rename(mine.open(design.id), "Tree", by_hand=True)
    (design.folder / "colours.json").write_text('{"parts": {"Star": 3}}', encoding="utf-8")
    mine._open.clear()
    assert not mine.open(design.id).dressed


def test_the_field_stands_in_the_tool_for_drawing() -> None:
    draw = next(tool for tool in TOOLS if tool["name"] == "draw")["input_schema"]
    assert "colour" in draw["required"] and draw["properties"]["colour"]["required"] == ["name", "hex"]


@draws
def test_a_design_of_ours_opens_in_the_filament_nearest_to_its_picture(ask: Ask, maker: Maker, engine: Native, monkeypatch: pytest.MonkeyPatch) -> None:
    assert all(nearest(Wish(name, value)).apart <= LIMIT for name, value in COLOURS.items())
    drawn = engine.draw(TRAY)
    monkeypatch.setattr(maker.ours, "drawn", lambda _name: ("Desk tray", drawn))
    monkeypatch.setattr(maker.ours, "all", lambda: [{"name": "tray", "title": "Desk tray", "colour": "Red"}])
    design = ask("/api/examples", {"name": "tray"})[1]["data"]["design"]
    assert design["filament"]["name"] == "Nuclear Red" and not maker.designs.open(design["id"]).painted


def test_a_grey_that_is_blue_in_the_data_is_not_offered() -> None:
    assert not believable("Light Grey", ["#536c8b"]) and not believable("Silver", ["#eaaacb"])
    assert believable("Light Gray", ["#8c969d"]) and believable("Blue Grey", ["#688197"]) and believable("Lemon Yellow", ["#f9a800"])
    every = everything()[1]
    assert "esun/pla-basic/light-gray" not in every and "numakers/pla-plus/light-gray" in every


@draws
def test_a_drawing_comes_to_the_page_in_its_colour(maker: Maker) -> None:
    now = turn(maker, "a lemon")
    said = now.use("draw", {"title": "Lemon", "program": TRAY, "change": "First", "colour": LEMON})
    assert json.loads(said.text)["colour"] == "Shown in Numakers · PLA+ · Bahama Yellow."
    told = [what for kind, what in (now.events.get_nowait() for _ in range(now.events.qsize())) if kind == "version"]
    assert told[0]["design"]["filament"]["hexes"] == ["#ffcc33"]
