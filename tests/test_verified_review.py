"""Exercise the local report on saved V10 versions, including a real CAD section."""

import json
from importlib.util import find_spec

import pytest
from conftest import TRAY, draws
from test_verified_edit import draw
from test_verified_progress import PLATE

from open_maker.engine.errors import MakerError
from open_maker.verified.review import _recorded
from open_maker.words import understood

PATH = "/api/verified-review"


@pytest.fixture
def local(maker, monkeypatch):
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr(maker.ais, "for_a_turn", lambda: pytest.fail("provider"))
    monkeypatch.setattr(maker, "_not_used_up", lambda: pytest.fail("meter"))
    return maker.designs.new("Review")


def save(maker, design, message):
    events = dict(maker.say({"design": design.id, "shown": design.shown, "message": "/verify " + message, "verifiedEdit": True}))
    assert "version" in events, events
    return {"design": design.id, "shown": design.shown}


@pytest.fixture
def tray(maker, local, monkeypatch):
    maker.designs.add(local, draw(TRAY), "First")
    monkeypatch.setattr(maker.engine, "draw", draw)
    return save(maker, local, "width 52 mm x keep z")


def test_local_report_is_read_only(ask, maker, tray, local, monkeypatch):
    history = maker.designs.talk(local)
    monkeypatch.setattr(maker.engine, "draw", lambda *a: pytest.fail("drawing"))
    status, response = ask(PATH, tray)
    assert status == 200
    view = response["data"]
    assert view["parent"] == 1 and view["revision"] == 2 and view["source"] == "user"
    assert view["state"] == "current" and view["make"] == {"state": "missing"}
    width, height = view["checks"]
    assert width["value"] == 52 and width["roles"] == ["edit"] and width["unit"] == "mm"
    assert height["roles"] == ["protected"] and height["metric"] == "size_z"
    assert maker.designs.talk(local) == history and local.shown == 2
    assert ask(PATH, {**tray, "shown": True})[0] == 422
    assert ask(PATH, {**tray, "grams": 0})[0] == 422
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "0")
    assert ask(PATH, tray)[0] == 409
    monkeypatch.setenv("OPEN_MAKER_VERIFIED_EDITS", "1")
    monkeypatch.setattr("open_maker.hosted.on", lambda: True)
    with pytest.raises(MakerError):
        maker.post(PATH, tray)


def test_manual_save_draft_undo_and_reopen(maker, local, tray):
    store = maker.designs
    store.change(local, 2, {"width": 55}, {})
    with pytest.raises(MakerError):
        maker.post(PATH, tray)
    store.change(local, 2, {}, {})
    store.add(local, draw(TRAY, {"width": 55, "high": 10}), "By hand")
    assert maker.post(PATH, {**tray, "shown": 3})["state"] == "missing"
    with pytest.raises(MakerError):
        maker.post(PATH, tray)
    store.show(local, 2)
    assert maker.post(PATH, tray)["checks"][0]["value"] == 52
    store.show(local, 1)
    assert maker.post(PATH, {**tray, "shown": 1})["state"] == "missing"


@pytest.mark.parametrize(
    "damage", ["mesh", "pose", "same_size", "copied", "revision", "unit", "missing", "value", "limits", "partial"]
)
def test_never_promote_recorded_values(maker, tray, local, damage):
    folder = local.folder / "2"
    path = folder / "version.json"
    about = understood(path.read_bytes())
    old = about["intent"]
    if damage == "pose":
        about["bent"] = {"Arm": 25}
    elif damage == "same_size":
        about["sizes"]["width"] = 60
    elif damage == "mesh":
        (folder / "part.stl").write_bytes(draw(TRAY).stl)  # different even if the in-memory mesh is cached
    elif damage == "copied":
        old["design"] = "other"
    elif damage == "revision":
        old["revision"] = 1
    elif damage == "unit":
        old["measured"][0]["unit"] = "inch"
    elif damage == "missing":
        old["measured"].pop()
    elif damage == "limits":
        old["requested"]["checks"][0]["min"] = 44
    elif damage == "partial":
        old["measured"][0].pop("status")
    else:
        old["measured"][0]["measured"] = 31
    if damage not in ("pose", "same_size"):
        about.pop("review_mark")  # Also exercise remeasurement of early V10 records.
    path.write_text(json.dumps(about))
    with pytest.raises(MakerError):
        maker.post(PATH, tray)


def test_older_v10_records_are_remeasured_without_assuming_slice_identity(maker, tray, local):
    path = local.folder / "2" / "version.json"
    about = understood(path.read_bytes())
    about.pop("review_mark")
    path.write_text(json.dumps(about))
    view = maker.post(PATH, tray)
    assert view["checks"][0]["value"] == 52 and view["make"]["state"] == "missing"


@draws
def test_review_reopens_a_measured_cut(maker, local):
    maker.designs.add(local, maker.engine.draw(PLATE), "Start")
    request = save(maker, local, "Drill a 6 mm hole at x 8 mm y 4 mm")
    view = maker.post(PATH, request)
    assert view["source"] == "local plate cut"
    assert any(r["metric"] == "section" for r in view["checks"])
    assert len({r["id"] for r in view["checks"]}) == len(view["checks"])


with_slicer = pytest.mark.skipif(find_spec("open_maker.printing.slicing") is None, reason="requires plate review backend")


@with_slicer
@draws
def test_verified_plate_to_retained_estimates(maker, local):
    from test_local_slicing import A1, Local, Registry

    adapter = Local()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: adapter})
    maker.post("/api/printer", {"name": A1})
    maker.designs.add(local, maker.engine.draw(PLATE), "Start")
    request = save(maker, local, "Widen by 5 mm")
    setup = {"design": local.id, "number": 2, "material": "PLA", "process": {"wall_loops": 3}}

    def review():
        return maker.post(PATH, request)["make"]

    assert review()["state"] == "missing"
    for enabled in (False, True):
        maker.post("/api/printing/slice", {**setup, "supports": enabled})
    result = review()
    assert result["state"] == "recorded" and result["seconds"] == 240 and result["grams"] == 3.6
    assert result["plates"][0]["delta"] == {"seconds": 120, "grams": 0.4, "part": "Plate 1"}
    assert "file" not in str(result) and "job" not in str(result)
    assert len(adapter.runs) == 2
    adapter.revision_id = "different"
    maker.post("/api/printing/slice", {**setup, "supports": False})
    assert review()["plates"][0]["delta"] is None
    maker.post("/api/printing/slice", {**setup, "supports": True, "process": {"wall_loops": 4}})
    assert review()["plates"][0]["delta"] is None
    later = save(maker, local, "Widen by 5 mm")
    assert maker.post(PATH, later)["make"]["state"] == "missing"


@with_slicer
def test_only_total_a_whole_batch(maker):
    from test_slice_batch import A1, Plates, Registry, request_for

    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": Plates})
    maker.post("/api/printer", {"name": A1})
    setup = request_for(maker, 3)
    batch = maker.post("/api/printing/slice", setup)["batch"]
    args = maker.slicing, setup["design"], 1
    assert "grams" not in _recorded(*args, None)
    view = _recorded(*args, batch)
    assert view["total"] == 3 and view["grams"] == pytest.approx(9.6) and view["seconds"] == 360
    assert _recorded(maker.slicing, "another", 1, batch)["state"] == "missing"
    design = maker.designs.open(setup["design"])
    mesh = design.folder / "1" / "part.stl"
    original = mesh.read_bytes()
    mesh.write_bytes(b"changed")
    assert _recorded(*args, batch)["state"] == "stale"
    mesh.write_bytes(original)
    assert _recorded(*args, batch)["state"] == "recorded"
    maker.slicing.outputs.close()
    assert _recorded(*args, None)["state"] == "missing"
    assert _recorded(*args, batch)["state"] == "stale"
