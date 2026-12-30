"""Challenge the local plan across turns and against a buildable program with hidden coupling."""

import pytest
from conftest import TRAY, draws
from test_verified_edit import draw, wired
from verified_cases import BRACKET, CASE

from open_maker.edits import Edit
from open_maker.verified.intent import previous
from open_maker.verified.language import extract
from open_maker.verified.planning import plan


@pytest.mark.parametrize(
    "text", ["Widen to 35 mm", "Decrease width by 65mm", "Set the depth to 30 mm", "Set the port position to 2mm"]
)
def test_unsupported_or_contradictory(maker, text):
    store = maker.designs
    design = store.new("Unknown")
    before = store.add(design, draw(TRAY), "Seed")
    with pytest.raises(ValueError, match=r"\?"):
        plan(before, store.triangles(design, before), extract(text))


@pytest.mark.parametrize("name,label", [("high", "Width"), ("width", "Depth")])
def test_ambiguous_schema(maker, name, label):
    store = maker.designs
    design = store.new("Ambiguous")
    before = store.add(design, draw(TRAY), "Seed")
    before.schema[name]["label"] = label
    with pytest.raises(ValueError, match=r"\?"):
        plan(before, store.triangles(design, before), extract("Widen to 55mm"))


@pytest.fixture
def local(maker, monkeypatch):
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider"))
    store = maker.designs
    design = store.new("Private test")

    def send(text):
        events = list(maker.say({"message": "/verify " + text, "design": design.id, "shown": design.shown}))
        assert events[-1][0] == "over" and not any(name == "trouble" for name, _ in events)
        return store.talk(design)[-1]["text"]

    return store, design, send


@wired
@draws
def test_finished_dimensions_and_lock(local, maker, monkeypatch):
    store, design, send = local
    scale = (Edit(1, "scale", {"percent": 150}),)
    store.add(design, maker.engine.draw(TRAY, edits=scale), "Seed")
    assert "width 69 mm" in send("Increase width by 9 mm while keeping the height unchanged")
    saved = store.version(design, 2)
    assert saved.sizes["width"] == 46 and saved.edits == scale
    record = previous(design, saved)
    op, keep = record["requested"]["operations"]
    assert op["from_mm"] == 60 and op["target_mm"] == 69
    assert keep["mode"] == "keep" and record["protected"][0]["min"] == 15
    monkeypatch.setattr(maker.engine, "draw", lambda *args: pytest.fail("unexpected rebuild"))
    assert "protected" in send("Make it 18mm tall")
    store.size_lock(design, 2, "width", True)
    assert "locked" in send("Widen by 3mm")
    assert design.shown == 2 and not (design.folder / "3").exists()


@wired
@draws
def test_saved_enclosure_guards(local, maker):
    store, design, send = local
    store.add(design, maker.engine.draw(CASE), "Seed")
    send("Widen to 68mm and keep board mounts, port and lid clearance")
    assert design.shown == 2
    send("Make it 4 mm wider")
    assert design.shown == 3
    assert "protected" in send("Move the port 2mm right")
    assert design.shown == 3 and not (design.folder / "4").exists()


@wired
@draws
def test_wrong_but_buildable_port(local, maker):
    store, design, send = local
    coupled = CASE.replace('p["port"],-21', 'p["port"] + (w-60)/4,-21')
    original = store.add(design, maker.engine.draw(coupled), "Seed")
    assert "section" in send("Widen to 68mm")
    assert design.shown == 1 and not (design.folder / "2").exists()
    assert store.version(design, 1) == original


@wired
@draws
def test_slot_with_correct_vertical_clearance(local, maker):
    store, design, send = local
    # The slot admits an 8 mm cylinder. Its 16 mm X span still violates the bore request.
    code = BRACKET.replace('Cylinder(p["radius"], 10)', '(Cylinder(3, 10) if p["radius"] == 3 else Box(16, 8, 10))')
    original = store.add(design, maker.engine.draw(code), "Seed")
    assert "section" in send("Set the hole diameter to 8mm")
    assert design.shown == 1 and not (design.folder / "2").exists()
    assert store.version(design, 1) == original
