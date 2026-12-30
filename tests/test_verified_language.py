"""English edit requests are all-or-nothing, including every protected feature."""

import pytest

from open_maker.verified.language import Action, extract


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Reduce the bore to 5 mm and keep the width unchanged", [Action("bore", "set", 5, -1), Action("width", "keep")]),
        ("Narrow the base to 52 mm and keep the hole unchanged", [Action("width", "set", 52, -1), Action("bore", "keep")]),
        ("Make the vase 60 mm tall", [Action("height", "set", 60)]),
        ("Please make it 1.25 cm narrower.", [Action("width", "by", -12.5)]),
        ("INCREASE THE DEPTH BY .5 INCH", [Action("depth", "by", 12.7)]),
        (
            "Widen the bracket to 55 mm and enlarge the center hole to 8 mm",
            [Action("width", "set", 55, 1), Action("bore", "set", 8, 1)],
        ),
        (
            "Widen the enclosure to 72 mm while keeping the board mounts, port and lid gap unchanged",
            [Action("width", "set", 72, 1), Action("pitch", "keep"), Action("port", "keep"), Action("gap", "keep")],
        ),
        (
            "Set the mounting hole spacing to 34 mm and the lid clearance to 2 mm",
            [Action("pitch", "set", 34), Action("gap", "set", 2)],
        ),
        ("Move the port 2 mm to the right", [Action("port", "by", 2)]),
        ("Shift the port left by 2mm", [Action("port", "by", -2)]),
        ("Move port to the right by 1 cm", [Action("port", "by", 10)]),
        ("Set the diameter of the center hole to 7 mm", [Action("bore", "set", 7)]),
        ("Increase the diameter of the hole by 1 mm", [Action("bore", "by", 1)]),
        ("Make the central bore 4 mm in diameter", [Action("bore", "set", 4)]),
        ("Set vase height to 6cm", [Action("height", "set", 60)]),
        ("Shift port by .05 inches left", [Action("port", "by", -1.27)]),
        ("Move the port to X=-4mm", [Action("port", "set", -4)]),
        ("Set port position to 0 millimetres", [Action("port", "set", 0)]),
        ("Extend the arm by 12 mm", [Action("reach", "by", 12)]),
        ("Shorten the arm by 0.8cm", [Action("reach", "by", -8)]),
        ("Widen to 64 mm. Preserve the hole diameter.", [Action("width", "set", 64, 1), Action("bore", "keep")]),
        ("Keep the height unchanged and set width to 3 inches", [Action("height", "keep"), Action("width", "set", 76.2)]),
        ("Reduce the bore by 1 mm and keep the width the same", [Action("bore", "by", -1), Action("width", "keep")]),
    ],
)
def test_exact_actions(text, expected):
    assert extract(text) == tuple(expected)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Keep the port",
        "Don't widen to 52 mm",
        "Widen to 52 mm if possible",
        "Widen to 52 mm but not the base",
        "Make the vase taller",
        "Extend the arm by 12",
        "Make the part 2 inches or 55 mm wide",
        "Widen to 50 mm and sand the edges",
        "Widen to 50 mm. Preserve all the features.",
        "Change the port by 3 mm",
        "Move the port -2 mm left",
        "Set width to 2 mm and keep width",
        "Set width to 52 mm. Set width to 59 mm",
        "Decrease the width by -12mm",
        "Set bore radius to 3mm",
        "Set width to NaN mm",
        "Make it 9999999999999 mm wide",
        "Make it 1e3 mm wide",
        "Widen to 52mm and",
        "Make the vase 3.2m tall",
        "Widen to 55 mm, keep the port and all my other settings",
        "Widen to 3,5 cm",
        "Set the height to 24 mm and the depth to 5",
        "Widen the port to 3 mm",
        "Set height to X=7 mm",
        "Widen to 50mm and keep the base at 3mm",
        "Move the port left by 2 mm right",
        "Make it 45 mm wide and tilt the arm a bit",
        "Extend the arm by 10 mm at 45 degrees",
        "Enlarge the port by 2 mm",
        "Set the port to 4mm",
        "Widen by 0mm",
        "Make it 30.1234567 cm deep",
        "Make it 3 cm wide and set the width to 30 mm",
        "A" * 1024,
    ],
)
def test_refuse_ambiguity_and_residue(text):
    with pytest.raises(ValueError, match=r"\?"):
        extract(text)
