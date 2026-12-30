"""Storage and geometry tests with explicit meshes. No model and no CAD process."""

import inspect
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from conftest import TRAY
from test_designs import box_of

from open_maker.designs import Designs
from open_maker.engine import Drawing
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.program import params_for, validate_source
from open_maker.turn import Turn
from open_maker.verified.edit import Rejected, capture, edit
from open_maker.verified.intent import Request, parse, previous
from open_maker.words import understood

wired = pytest.mark.skipif("intent" not in inspect.signature(Designs.add).parameters, reason="needs the separate storage patch")


def draw(code, sizes=None, stopped=None, edits=()):
    schema = validate_source(code)
    sizes = params_for(schema, sizes)
    tris = box_of((0, 0, 0), (sizes["width"], 20, sizes["high"]))
    return Drawing(code, schema, sizes, tris, binary_stl(tris), (), edits=tuple(edits))


@pytest.fixture
def turn(maker, monkeypatch):
    design = maker.designs.new("Trial")
    maker.designs.add(design, draw(TRAY), "First")
    monkeypatch.setattr(maker.engine, "draw", draw)
    return Turn(maker.engine, maker.designs, design, maker.plugins, "Test")


def width(n):
    return Request({"width": n}, [{"metric": "size_x", "min": n, "max": n}])


@pytest.mark.parametrize(
    "text",
    [
        "/verify width",
        "wider",
        "/verify width 52 x",
        "/verify width 52 mm x and move port",
        "/verify other 52 mm x",
        "/verify width 52 mm x keep x",
        "/verify width nan mm x",
    ],
)
def test_unclear(turn, text):
    base = capture(turn)
    request = parse(text, base.before)
    assert request.unresolved
    with pytest.raises(MakerError, match="Specify"):
        edit(turn, base, request)
    assert turn.design.shown == 1


def test_exact(turn):
    base = capture(turn)
    assert parse("/verify width 52 mm x", base.before) == width(52)
    assert base.intent is None


def test_draft_and_foreign(turn):
    base = capture(turn)
    turn.designs.change(turn.design, 1, {"width": 60}, {})
    with pytest.raises(MakerError, match="manual"):
        edit(turn, base, width(50))
    turn.designs.change(turn.design, 1, {}, {})
    (base.before.folder / "part.py").write_text(TRAY + "\n")
    with pytest.raises(MakerError) as err:
        capture(turn)
    assert err.value.code == "not_ours"


@wired
def test_inheritance_pose_and_scope(turn):
    base = capture(turn)
    turn.protected = [{"metric": "size_x", "max": 52}]
    first = edit(turn, capture(turn), parse("/verify width 52 mm x keep z", base.before))
    store, design = turn.designs, turn.design
    saved = previous(design, store.version(design, first.number))
    assert saved["revision"] == 2 and saved["parent"] == 1
    assert len(saved["measured"]) == 3
    assert saved["protected"] == [{"metric": "size_z", "min": 10, "max": 10}]
    turn.protected.clear()
    another = edit(turn, capture(turn), width(55))
    assert another.number == 3
    with pytest.raises(Rejected) as failure:
        edit(turn, capture(turn), Request({"high": 12}, [{"metric": "size_z", "min": 12}]))
    assert failure.value.rows[-1]["measured"] == 12
    assert not (design.folder / "4").exists()
    store.show(design, 1)
    assert capture(turn).intent is None
    assert store.version(design, 1) == base.before


@wired
@pytest.mark.parametrize("failure", ["size", "missing", "lock", "changed", "stop", "draft", "limit"])
def test_no_publish(turn, failure, monkeypatch):
    base, store, design = capture(turn), turn.designs, turn.design
    request = width(56)

    def interrupt(*args):
        if failure == "stop":
            turn.stop()
        if failure == "lock":
            store.size_lock(design, 1, "width", True)
        if failure == "changed":
            store.add(design, draw(TRAY), "Manual")
            store.show(design, 1)
        if failure == "draft":
            store.change(design, 1, {"width": 48}, {})
        if failure == "limit":
            raise MakerError(422, "drawing_memory", "Limit")
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", interrupt)
    if failure == "size":
        request.checks[0].update(min=57, max=57)
    if failure == "missing":
        request.checks[0]["part"] = "Lid"
    with pytest.raises(MakerError) as err:
        edit(turn, base, request)
    assert (
        err.value.code
        == {
            "size": "size_outside_limits",
            "missing": "part_not_found",
            "lock": "stale",
            "changed": "stale",
            "stop": "stopped",
            "draft": "draft",
            "limit": "drawing_memory",
        }[failure]
    )
    assert design.shown == 1 and len(design.versions) == (2 if failure == "changed" else 1)
    assert not (design.folder / str(len(design.versions) + 1)).exists()


@wired
def test_concurrent(turn, monkeypatch):
    barrier = Barrier(2, timeout=4)
    base = capture(turn)

    def together(*args):
        barrier.wait()
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", together)

    def attempt(n):
        try:
            return edit(turn, base, width(n)).number
        except MakerError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(attempt, (54, 56))) == {2, "stale"}
    assert len(turn.design.versions) == 2


@wired
def test_other_store(turn, monkeypatch):
    store, design = turn.designs, turn.design
    other = Designs(store.folder, store._key)
    other.one_at_a_time = store.one_at_a_time

    def between(*args):
        other.add(other.open(design.id), draw(TRAY), "Other window")
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", between)
    with pytest.raises(MakerError, match="changed"):
        edit(turn, capture(turn), width(52))
    assert store.version(design, 2).why == "Other window"


@wired
@pytest.mark.parametrize("filename", ["version.json", "design.json"])
def test_failed_write(turn, monkeypatch, filename):
    from open_maker import designs

    store, design = turn.designs, turn.design
    original = designs.put

    def full(path, content):
        if path.name == filename:
            raise OSError("disk full")
        original(path, content)

    monkeypatch.setattr(designs, "put", full)
    with pytest.raises(MakerError, match="could not save"):
        edit(turn, capture(turn), width(52))
    assert store._load(design.id, design.folder).shown == design.shown == 1
    assert len(design.versions) == 1
    monkeypatch.setattr(designs, "put", original)
    assert edit(turn, capture(turn), width(53)).number == 3


@wired
@pytest.mark.parametrize("damage", [None, {}, {"format": 2}])
def test_migration(turn, damage):
    import json

    path = capture(turn).before.folder / "version.json"
    path.write_text(json.dumps({**understood(path.read_bytes()), "intent": damage}))
    with pytest.raises(MakerError, match="cannot be read"):
        capture(turn)
    assert understood(path.read_bytes())["intent"] == damage


@wired
def test_no_retry_on_unknown_or_invalid_link(turn, monkeypatch):
    from test_relationships import PLATE

    count = []

    def watch(*args):
        count.append(1)
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", watch)
    with pytest.raises(Rejected):
        edit(turn, capture(turn), Request({"width": 44}, [{"part": "Ghost", "metric": "size_x", "min": 24, "max": 24}], fit=True))
    assert len(count) == 1
    schema = validate_source(PLATE)
    turn.designs.add(turn.design, draw(TRAY)._replace(program=PLATE, schema=schema, sizes=params_for(schema, None)), "Linked")
    with pytest.raises(MakerError) as err:
        edit(turn, capture(turn), width(6))
    assert err.value.code == "validation_error" and "radius" in err.value.fields
    assert len(count) == 1


@wired
def test_retry_exhaustion(turn, monkeypatch):
    tried = []

    def offset(*args):
        result = draw(*args)
        tried.append(result.sizes["width"])
        tris = box_of((0, 0, 0), (result.sizes["width"] + 1, 20, 10))
        return result._replace(triangles=tris, stl=binary_stl(tris))

    monkeypatch.setattr(turn.engine, "draw", offset)
    with pytest.raises(Rejected):
        edit(turn, capture(turn), Request({"width": 50}, width(50).checks, fit=True))
    assert len(set(tried)) == 2 and turn.design.shown == 1


@wired
def test_refuse_incomplete_measurement(turn, monkeypatch):
    from open_maker.engine import requirements

    monkeypatch.setattr(requirements, "evaluate", lambda *args: [])
    with pytest.raises(MakerError, match="reliably"):
        edit(turn, capture(turn), width(51))
    assert len(turn.design.versions) == 1


@wired
def test_unreadable_manifest_during_draw(turn, monkeypatch):
    path = turn.design.folder / "design.json"

    def damage(*args):
        path.write_bytes(b"partial")
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", damage)
    with pytest.raises(MakerError):
        edit(turn, capture(turn), width(55))
    assert path.read_bytes() == b"partial" and len(turn.design.versions) == 1


@wired
def test_samples_share_one_computation(monkeypatch):
    from open_maker.parts import rays
    from open_maker.verified import sections

    calls = []
    old = rays.through

    def measure(*args):
        calls.append(1)
        return old(*args)

    monkeypatch.setattr(rays, "through", measure)
    mesh = box_of((-5, -2, 0), (-2, 2, 4)) + box_of((2, -2, 0), (5, 2, 4))
    rows = sections.evaluate(sections.opening("x", 0.14, 1.3, 0, 4, 0.01), mesh, ())
    assert len(calls) == 1 and [r["measured"] for r in rows] == [-2, 2]


def optional_height():
    return Request(
        {"width": 56, "high": 12},
        [*width(56).checks, {"metric": "size_z", "min": 10, "max": 10}],
        restore_on_miss="high",
    )


@wired
def test_optional_length_retry(turn, monkeypatch):
    from open_maker.verified.edit import evaluate

    base = capture(turn)
    request = optional_height()
    calls = []

    def count(*args):
        calls.append(args[1])
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", count)
    candidate = evaluate(turn, base, request)
    assert turn.design.shown == 1 and not (turn.design.folder / "2").exists()
    assert candidate.drawn.sizes == {"width": 56, "high": 10}
    assert calls == [request.sizes, candidate.drawn.sizes]
    saved = edit(turn, base, request)
    record = previous(turn.design, saved)
    assert record["requested"]["sizes"]["high"] == 12
    assert record["requested"]["restore_on_miss"] == "high"
    assert record["assumed"][0]["retry"] == 10
    assert all(row["status"] == "pass" for row in record["measured"])
    assert saved.number == 2 and saved.sizes == candidate.drawn.sizes


@wired
@pytest.mark.parametrize(
    "mode", ["off", "unknown", "fit", "lock", "multi", "retry_fails", "stop", "stale", "missing", "operation"]
)
def test_optional_length_refuses(turn, monkeypatch, mode):
    from dataclasses import replace

    req = optional_height()
    if mode == "off":
        req = replace(req, restore_on_miss=None)
    if mode == "unknown":
        req = replace(req, restore_on_miss="missing")
    if mode == "fit":
        req = replace(req, fit=True)
    if mode == "operation":
        req = replace(req, operations=({"slider": "high"},))
    if mode == "lock":
        turn.designs.size_lock(turn.design, 1, "high", True)
    if mode == "multi":
        req.checks[0]["min"] = req.checks[0]["max"] = 55
    if mode == "retry_fails":
        req.checks[1]["min"] = req.checks[1]["max"] = 11
    if mode == "missing":
        req.checks[1]["part"] = "missing"
    calls = []

    def between(*args):
        calls.append(args[1])
        if mode == "stop":
            turn.stop()
        if mode == "stale":
            turn.designs.size_lock(turn.design, 1, "width", True)
        return draw(*args)

    monkeypatch.setattr(turn.engine, "draw", between)
    with pytest.raises(MakerError):
        edit(turn, capture(turn), req)
    assert len(calls) <= (2 if mode == "retry_fails" else 1)
    if mode == "retry_fails":
        assert len(calls) == 2
    assert turn.design.shown == 1 and not (turn.design.folder / "2").exists()


@wired
def test_optional_length_first_pass_and_transient_limit(turn):
    request = optional_height()
    request.checks[1].update(min=12, max=12)
    saved = edit(turn, capture(turn), request)
    assert previous(turn.design, saved)["assumed"] == []
    assert saved.sizes == request.sizes
    turn.designs.show(turn.design, 1)
    turn.protected = [{"metric": "size_z", "min": 11}]
    with pytest.raises(Rejected):
        edit(turn, capture(turn), optional_height())
    assert turn.design.shown == 1 and not (turn.design.folder / "3").exists()
