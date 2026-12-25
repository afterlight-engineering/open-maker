"""A field of words: a name on a stand, a line on a sign."""

from __future__ import annotations

import pytest
from conftest import Ask, draws

from open_maker.engine import Rough
from open_maker.engine.errors import MakerError
from open_maker.engine.program import params_for, texts, validate_source
from open_maker.moving import slopes
from open_maker.scene.sizes import movers
from open_maker.server import Maker

# A plate with a name cut into it. build(p) gets the words, and the plate grows with them.
PLATE = '''\
from build123d import *

PARAMS = {
    "wide": {"value": 60, "min": 40, "max": 120, "step": 1, "label": "Width"},
    "name": {"label": "Name on the plate", "text": "Ada", "max": 20},
}


def build(p):
    assert isinstance(p["name"], str)
    plate = Box(p["wide"] + 4 * len(p["name"]), 20, 3)
    if p["name"].strip():
        plate -= Pos(0, 0, 1) * extrude(Text(p["name"], 6), 1)
    return plate
'''


def program(params: str) -> str:
    return f"from build123d import *\n\nPARAMS = {params}\n\n\ndef build(p):\n    return Box(1, 1, 1)\n"


def test_a_text_is_words_with_a_longest_length() -> None:
    schema = validate_source(PLATE)
    assert schema["name"] == {"value": "Ada", "label": "Name on the plate", "text": True, "longest": 20}
    assert texts(schema) == {"name"}
    assert validate_source(program('{"t": {"label": "Sign", "text": ""}}'))["t"]["longest"] == 40  # without max


SIDES = '{"left": {"label": "Left", "choices": ["None", "Pens", "Phone"], "value": 0, "picks": True}, "right": {"label": "Right", "choices": ["None", "Pens", "Phone"], "value": 0, "picks": True}, "name": {"label": "Name", "text": "", "only": ONLY}}'


def test_a_text_may_be_shown_only_with_other_sizes_on_any_one_of_them() -> None:
    either = validate_source(program(SIDES.replace("ONLY", '[{"left": 2}, {"right": [2]}]')))
    assert either["name"]["shown_with"] == [{"left": [2.0]}, {"right": [2.0]}]
    assert validate_source(program(SIDES.replace("ONLY", '{"left": [1, 2]}')))["name"]["shown_with"] == [{"left": [1.0, 2.0]}]
    assert params_for(either, {"left": 0, "right": 0, "name": "Ada"})["name"] == "Ada"  # hidden, it keeps its words


@pytest.mark.parametrize(
    ("only", "says"),
    [
        ("[]", "names the sizes it is shown with"),
        ('{"left": "phone"}', "names the sizes it is shown with"),
        ('[{"left": 2}, {}]', "names the sizes it is shown with"),
        ('{"name": 1}', "names the sizes it is shown with"),
        ('{"top": 1}', "which is no slider or choice"),
    ],
)
def test_a_text_shown_only_with_sizes_that_make_no_sense_is_refused(only: str, says: str) -> None:
    with pytest.raises(MakerError, match=says):
        validate_source(program(SIDES.replace("ONLY", only)))


@pytest.mark.parametrize(
    ("params", "says"),
    [
        ('{"t": {"label": "T", "text": 5}}', "Write it as words"),
        ('{"t": {"label": "T", "text": "' + "x" * 21 + '", "max": 20}}', "at most 20"),
        ('{"t": {"label": "T", "text": "two\\nlines"}}', "one line"),
        ('{"t": {"label": "T", "text": "", "max": 0}}', "from 1 to 80"),
        ('{"t": {"label": "T", "text": "", "max": 81}}', "from 1 to 80"),
        ('{"t": {"label": "T", "text": "", "max": 4.5}}', "from 1 to 80"),
        ('{"t": {"label": "", "text": ""}}', "1 to 80 characters"),
        ('{"t": {"label": "T", "text": "", "min": 0}}', "is a text"),
        ('{"t": {"label": "T", "text": "", "only": {"t": 1}}}', "names the sizes it is shown with"),
    ],
)
def test_a_text_that_makes_no_sense_is_refused_in_plain_words(params: str, says: str) -> None:
    with pytest.raises(MakerError, match=says):
        validate_source(program(params))


def test_a_text_takes_one_line_of_words_and_nothing_else() -> None:
    schema = validate_source(PLATE)
    assert params_for(schema, None) == {"wide": 60.0, "name": "Ada"}
    assert params_for(schema, {"wide": 60, "name": "Dr. B.S."}) == {"wide": 60.0, "name": "Dr. B.S."}
    assert params_for(schema, {"wide": 60, "name": ""})["name"] == ""
    for wrong, says in ((7, "Write it as words."), ("x" * 21, "Use at most 20 characters."), ("a\tb", "Use one line, without tabs or other unseen characters.")):
        with pytest.raises(MakerError) as caught:
            params_for(schema, {"wide": 60, "name": wrong})
        assert caught.value.fields == {"name": says}


def test_a_text_is_never_stretched_or_moved_by() -> None:
    class Engine:
        def rough(self, _program: str, sizes: dict[str, float | str]) -> Rough:
            asked.append(dict(sizes))
            return Rough([((0.0, 0.0, 0.0), (float(sizes["wide"]), 0.0, 0.0), (0.0, 20.0, 3.0))])

    asked: list[dict[str, float | str]] = []
    schema = validate_source(PLATE)
    assert list(slopes(Engine(), PLATE, schema, {"wide": 60.0, "name": "Ada"})) == ["wide"]  # type: ignore[arg-type]
    assert all(sizes["name"] == "Ada" for sizes in asked)
    assert movers({**schema, "name": {**schema["name"], "label": "Turn of the wheel"}}) == []


@draws
def test_new_words_draw_a_new_version_that_says_what_changed(ask: Ask, maker: Maker) -> None:
    drawn = maker.engine.draw(PLATE)
    assert drawn.sizes == {"wide": 60.0, "name": "Ada"}
    design = maker.designs.new("Plate")
    maker.designs.add(design, drawn, "First")

    status, said = ask("/api/resize", {"design": design.id, "number": 1, "sizes": {"name": "Grace"}})
    assert status == 200, said
    version = said["data"]["version"]
    assert version["sizes"] == {"wide": 60.0, "name": "Grace"} and version["why"] == "Name on the plate “Ada” to “Grace”"
    assert version["size_mm"][0] == pytest.approx(60 + 4 * 5)  # build(p) got the words
    assert maker.designs.version(maker.designs.open(design.id), 2).sizes["name"] == "Grace"  # and the version keeps them

    status, said = ask("/api/resize", {"design": design.id, "number": 2, "sizes": {"name": 5}})
    assert status == 422 and said["error"]["code"] == "bad_sizes"
    status, said = ask("/api/resize", {"design": design.id, "number": 2, "sizes": {"name": "x" * 21}})
    assert status == 422 and said["error"]["fields"] == {"name": "Use at most 20 characters."}
    status, said = ask("/api/unsaved", {"design": design.id, "number": 2, "sizes": {"name": "Lin"}})
    assert status == 200 and maker.designs.open(design.id).unsaved["2"]["sizes"] == {"name": "Lin"}
