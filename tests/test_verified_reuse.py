"""History choices are explicit and limited to verified data from this design."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_verified_features import MESH, version

from open_maker.engine.errors import MakerError
from open_maker.verified import features, reuse
from open_maker.verified.edit import Revision
from open_maker.verified.intent import Request
from open_maker.verified.language import Action


@pytest.fixture
def history():
    old = version()
    before = replace(old, number=2, sizes=old.sizes | {"width": 64})
    versions = {1: old, 2: before}
    design = SimpleNamespace(id="design")
    store = SimpleNamespace(version=lambda d, number: versions[number], triangles=lambda d, v: MESH)
    return SimpleNamespace(designs=store, design=design), Revision(before, {}, None, []), versions


def record(request):
    return {
        "design": "design",
        "revision": 2,
        "parent": 1,
        "requested": {"sizes": request.sizes, "operations": list(request.operations), "checks": request.checks},
        "measured": [{"status": "pass"}],
    }


@pytest.mark.parametrize(
    "text",
    [
        "Reuse width from 1",
        "Use any size",
        "Reuse feature from version 1 then move it",
        "Reuse width and paint from version 1",
        "Reuse width from version 0",
        "Repeat the last verified change twice",
        "Reuse width from version ../1",
        "Reuse width from version 00001",
    ],
)
def test_no_partial_match(history, text):
    turn, base, _ = history
    assert reuse.plan(text, turn, base, MESH) is None


@pytest.mark.parametrize("fault", ["duplicate", "foreign", "different", "same"])
def test_invalid_source(history, fault):
    turn, base, versions = history
    words = "Reuse width from version 1"
    if fault == "duplicate":
        words = "Reuse width and width from version 1"
    if fault == "foreign":
        versions[1] = replace(versions[1], ours=False)
    if fault == "different":
        versions[1] = replace(versions[1], code="different")
    if fault == "same":
        words = "Reuse width from version 2"
    with pytest.raises((ValueError, MakerError)):
        reuse.plan(words, turn, base, MESH)


@pytest.mark.parametrize("sizes", [None, "drill", {}, {"hole_diameter": 2}, {"slot_length": 10, "slot_width": False}])
def test_malformed_cut(sizes):
    with pytest.raises(ValueError):
        reuse._recipe(sizes)


@pytest.mark.parametrize("value", [0, [], 1e301, True, None, "1", float("nan")])
def test_malformed_delta(value):
    with pytest.raises(ValueError):
        reuse._relative([{"feature": "width", "mode": "by", "value_mm": value}])


def test_repeat_rebuilds_prior_request(history, monkeypatch):
    turn, base, versions = history
    change = {"feature": "width", "mode": "by", "value_mm": 4, "from_mm": 60, "target_mm": 64, "slider": "width"}
    earlier = Request({"width": 64}, [{"metric": "size_x", "min": 64}], operations=(change,))
    latest = replace(base, intent=record(earlier))
    calls = []

    def plan(v, mesh, actions):
        calls.append(v.number)
        assert actions == (Action("width", "by", 4),)
        return earlier if v == versions[1] else Request({"width": 68}, [])

    monkeypatch.setattr(reuse.planning, "plan", plan)
    text = "Repeat the last verified change"
    assert reuse.plan(text, turn, latest, MESH)[1].sizes == {"width": 68}
    assert calls == [1, 2]
    latest.intent["requested"]["sizes"] = {"width": 61}
    with pytest.raises(ValueError):
        reuse.plan(text, turn, latest, MESH)


@pytest.mark.parametrize("name", ["Drill a 6 mm center hole", "Cut a 14 mm by 6 mm center slot"])
def test_reuse_feature_checks_the_program_and_mesh(history, monkeypatch, name):
    turn, base, versions = history
    plate = versions[1]
    code, req = features.plan(name, plate, MESH)
    versions[2] = replace(base.before, code=code, sizes=plate.sizes | req.sizes)
    shown = replace(base, before=plate)
    monkeypatch.setattr(reuse, "previous", lambda d, old: record(req))
    checked = []
    monkeypatch.setattr(reuse, "_results", lambda checks, mesh, parts: checked.append(checks))
    text = "Reuse feature from version 2"
    made, request = reuse.plan(text, turn, shown, MESH)
    assert made == code and request.sizes == req.sizes and checked == [req.checks]
    versions[2] = replace(versions[2], code=code + "\nextra = 1")
    with pytest.raises(ValueError):
        reuse.plan(text, turn, shown, MESH)


@pytest.mark.parametrize("subset", ["width", "depth", "depth, width", "width and depth"])
def test_measured_dimensions(history, monkeypatch, subset):
    turn, base, versions = history
    wanted = [key for key in ("width", "depth") if key in subset]
    calls = []

    def measure(rows, mesh, parts):
        key = {"size_x": "width", "size_y": "depth"}[rows[0]["metric"]]
        calls.append(key)
        return [{"measured": mesh.sizes[key]}]

    monkeypatch.setattr(reuse.planning, "_results", measure)
    turn.designs.triangles = lambda d, v: v
    code, req = reuse.plan(f"Reuse {subset} from version 1", turn, base, base.before)
    assert code == base.before.code
    assert req.sizes == {name: versions[1].sizes[name] for name in wanted}
    assert sorted(calls) == sorted(wanted * 2)
