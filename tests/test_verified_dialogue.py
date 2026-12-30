"""Local English requests and explicit answers to one unresolved question."""

import pytest

from open_maker.verified.dialogue import extract
from open_maker.verified.language import Action


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Could you make the vase 2 1/2 inches tall?", Action("height", "set", 63.5)),
        ('Make the bracket 3/8" wider', Action("width", "by", 9.525)),
        ("Would you please extend the arm by 1/4 in?", Action("reach", "by", 6.35)),
        ("I'd like the vase to be 6 cm tall, please.", Action("height", "set", 60)),
        ("I want it to be 65 mm wide", Action("width", "set", 65)),
        ("Can you add 2 mm to the width?", Action("width", "by", 2)),
        ("Take 0.2 cm off the height", Action("height", "by", -2)),
        ("Make it 20% wider", Action("width", "percent", 20)),
        ("Increase the width by 20 percent", Action("width", "percent", 20)),
        ("Reduce the height by 12.5%", Action("height", "percent", -12.5)),
        ("Shorten the arm by 25%", Action("reach", "percent", -25)),
    ],
)
def test_new_forms(text, expected):
    assert extract(text) == (expected,)


def test_compound():
    assert extract("Could you widen by 10% without changing the hole?") == (
        Action("width", "percent", 10),
        Action("bore", "keep"),
    )


@pytest.mark.parametrize(
    ("prior", "answer", "expected", "keyword"),
    [
        ("Make the vase taller", "60 mm", Action("height", "set", 60, 1), "height"),
        ("Make it a bit shorter", "by 1/2 inch", Action("height", "by", -12.7), "height"),
        ("Could you make the base wider?", "to 65mm", Action("width", "set", 65, 1), "width"),
        ("Move the port by 2 mm", "Left", Action("port", "by", -2), "left"),
    ],
)
def test_answers(prior, answer, expected, keyword):
    with pytest.raises(ValueError, match=keyword):
        extract(prior)
    with pytest.raises(ValueError):
        extract(answer)
    assert extract(answer, prior) == (expected,)
    assert extract("Make it 5 cm tall", prior) == (Action("height", "set", 50),)


@pytest.mark.parametrize(
    "text",
    [
        "Please don't make it 20% wider",
        "I want it to be 3/0 inches wide",
        "Make it 8/4 inches wide",
        "Make it 1/3 inch taller",
        "Make it 2-1/2 inches tall",
        "Could you make it 60 mm tall or 3 inches tall?",
        "Widen by -2%",
        "Reduce the width by 0%",
        "Widen to 20%",
        "Move the port 5% left",
        "Widen by 10% and shrink height by 2mm",
        "Widen by 10% without changing anything else",
        "Could you add 3mm to the width and shift the port?",
        "Make it 20 mm taller then erase the hole",
        " " * 513 + "Widen by 2 mm",
    ],
)
def test_no_guess(text):
    with pytest.raises(ValueError):
        extract(text, "Make it taller")


@pytest.mark.parametrize(
    "prior", ["Make it taller and wider", "Make it taller and keep the width", "Do not make it taller", "Set width to 4mm"]
)
def test_ambiguous_prior(prior):
    with pytest.raises(ValueError):
        extract("60 mm", prior)
