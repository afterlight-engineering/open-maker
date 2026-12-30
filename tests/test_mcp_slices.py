"""Drive the actual MCP bridge and local window through the same slice."""

from __future__ import annotations

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from typing import Any
from zipfile import ZipFile

import pytest
import test_mcp
from conftest import TRAY, Ask, draws
from test_mcp import Agent, Visitors
from test_plugins import until
from test_printers import A1, MINI, a_block
from test_slice_batch import Plates, request_for

from open_maker import mcp_server, mcp_slices, outside
from open_maker.engine.errors import MakerError
from open_maker.mcp_server import Link
from open_maker.printing.registry import Registry
from open_maker.server import Maker, Server

visitor = test_mcp.visitors


@pytest.fixture(autouse=True)
def short_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outside, "NEWS_SECONDS", 2)


@pytest.fixture
def adapter(maker: Maker) -> Plates:
    local = Plates()
    maker.slicers = Registry(maker.plugins, {"OrcaSlicer": lambda: local})
    maker.post("/api/printer", {"name": A1})
    return local


def call(visitor: Visitors, name: str, *, error: str = "", **args: Any) -> dict:
    answer = visitor.use(name, {"by": "Guest", **args})
    assert answer.failed == bool(error), answer.text
    data = json.loads(answer.text)
    if error:
        assert data["code"] == error
    return data


def client(server: Server) -> Agent:
    # The external client exists before our test process starts hosting Open Maker.
    maker = server.maker
    bridge = Agent("--designs", str(maker.designs.folder), "--settings", str(maker.settings.folder))
    bridge.ask("initialize", protocolVersion="2025-11-25", clientInfo={"name": "codex"})
    mcp_server.let_in(server)
    return bridge


def receive(ask: Ask, design: str, went: bool, after: int = 0) -> dict:
    response = ask("/api/outside", {"after": after})[1]["data"]
    if not response["wish"]:
        response = ask("/api/outside", {"after": response["at"]})[1]["data"]
    wish = response["wish"]
    assert wish and wish["design"] == design
    assert ask("/api/outside", {"claim": wish["number"]})[1]["data"]["claimed"]
    status, result = ask("/api/printing/review", {"design": design, "review": wish["review"]})
    assert status == 200, result
    review = result["data"]
    assert ask("/api/printing?preview=" + review["files"][0]["job"])[0] == 200
    ask("/api/outside", {"number": wish["number"], "went": went})
    return review


@pytest.mark.parametrize("selection", [{"all_plates": True}, {"plate": 2}])
def test_stdio_to_preview_and_download(ask: Ask, maker: Maker, server: Server, adapter: Plates,
                                       monkeypatch: pytest.MonkeyPatch, selection: dict) -> None:
    design = request_for(maker, 2)["design"]
    agent = client(server)
    addresses = []
    monkeypatch.setattr(mcp_server.webbrowser, "open", lambda address: addresses.append(address) or True)
    monkeypatch.setattr(Visitors, "_in_the_app", lambda *_: pytest.fail("The desktop process would lose the slice."))
    monkeypatch.setenv(mcp_server.BACKGROUND, "yes")
    try:
        plan = json.loads(agent.use("plan_slice", design=design, number=1, material="PLA", expected_printer=A1))
        assert plan["state"] == "ready" and "_snapshot" not in plan and len(plan["plates"]) == 2
        assert not adapter.runs
        adapter.release.clear()
        ticket = json.loads(agent.use("slice", plan=plan["plan"], **selection))
        try:
            until(lambda: bool(adapter.runs))
            assert json.loads(agent.use("slice_status", **ticket))["state"] == "running"
            assert json.loads(agent.use("slice", plan=plan["plan"], **selection)) == ticket
        finally:
            adapter.release.set()
        until(lambda: not maker.slicing.jobs.busy)
        done = json.loads(agent.use("slice_status", **ticket))
        assert done["state"] == "done" and "job" not in str(done)
        assert done == json.loads(agent.use("slice_status", **ticket))
        assert done["seconds"] == sum(row["seconds"] for row in done["plates"])
        assert str(maker.settings.folder) not in str(done)
        with ThreadPoolExecutor(1) as pool:
            opening = pool.submit(agent.use, "open_window", design=design, review=done["review"])
            until(lambda: bool(addresses))
            review = receive(ask, design, "plate" in selection)
            assert json.loads(opening.result()) == {"state": "opened" if "plate" in selection else "pending"}
        assert done["review"] not in addresses[0] and "?word=" in addresses[0]
        rows = review["files"]
        assert [row["plate"] for row in rows] == ([2] if "plate" in selection else [1, 2])
        for row, data in zip(rows, adapter.produced, strict=True):
            assert ask("/api/printing/download?job=" + row["job"]) == (200, data)
            with ZipFile(BytesIO(data)) as archive:
                assert ask("/api/printing/download?format=gcode&job=" + row["job"]) == (200, archive.read("Metadata/plate_1.gcode"))
        if "plate" in selection:
            assert "bundle" not in rows[0]
        else:
            status, joined = ask("/api/printing/download?batch=" + rows[0]["bundle"]["id"])
            assert status == 200
            with ZipFile(BytesIO(joined)) as combined:
                for n, data in enumerate(adapter.produced, 1):
                    with ZipFile(BytesIO(data)) as plate:
                        assert combined.read(f"Metadata/plate_{n}.gcode") == plate.read("Metadata/plate_1.gcode")
        assert len(adapter.runs) == len(rows)
    finally:
        adapter.release.set()
        agent.leave()


def test_concurrent_submit_one_ticket_and_only_owner_can_use_it(visitor: Visitors, maker: Maker, adapter: Plates) -> None:
    design = request_for(maker, 2)["design"]
    plan = call(visitor, "plan_slice", design=design)["plan"]
    with ThreadPoolExecutor(4) as pool:
        tickets = list(pool.map(lambda _: call(visitor, "slice", plan=plan, plate=1), range(4)))
    assert tickets == [tickets[0]] * 4
    assert tickets[0]["ticket"] != plan
    call(visitor, "slice_status", ticket=plan, error="unknown_slice")
    call(visitor, "slice", plan=tickets[0]["ticket"], plate=1, error="unknown_slice")
    call(visitor, "slice", plan=plan, plate=2, error="slice_settings")
    call(visitor, "slice_status", **tickets[0], _bridge="someone else", error="unknown_slice")
    until(lambda: not maker.slicing.jobs.busy)
    assert len(adapter.runs) == 1
    done = call(visitor, "slice_status", **tickets[0])
    call(visitor, "open_window", design="other", review=done["review"], error="unknown_slice")
    maker.post("/api/printer", {"name": MINI})
    call(visitor, "open_window", design=design, review=done["review"], error="slicing_changed")
    call(visitor, "slice_status", **tickets[0], error="slicing_changed")


def test_wrong_versions_reserved_keys_and_expiry(visitor: Visitors, maker: Maker, adapter: Plates,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    design = request_for(maker, 2)["design"]
    for extra in ({"program": "no"}, {"printer": A1}, {"request": "extra"}, {"number": True}):
        call(visitor, "plan_slice", design=design, error="slice_settings", **extra)
    call(visitor, "plan_slice", design=design, number=2, error="slicing_changed")
    monkeypatch.setattr(mcp_slices, "PLAN_SECONDS", -1)
    plan = call(visitor, "plan_slice", design=design)["plan"]
    call(visitor, "slice", plan=plan, plate=1, error="unknown_slice")
    for extra in ({}, {"all_plates": False}, {"plate": 1, "all_plates": True}, {"plate": True}):
        call(visitor, "slice", plan=plan, error="slice_settings", **extra)
    assert not adapter.runs


@pytest.mark.parametrize("submitted", [False, True])
def test_stop_invalidates_held_plans_and_reviews(visitor: Visitors, maker: Maker, adapter: Plates,
                                                 monkeypatch: pytest.MonkeyPatch, submitted: bool) -> None:
    monkeypatch.setattr(mcp_server, "HOLD_SECONDS", 30)
    design = request_for(maker, 2)["design"]
    work = visitor._begin(maker.designs.open(design), {}, "Guest", "Slice this", "Guest")
    try:
        call(visitor, "plan_slice", design=design, _bridge="other", error="busy")
        plan = call(visitor, "plan_slice", design=design)["plan"]
        ticket = call(visitor, "slice", plan=plan, plate=1) if submitted else None
        until(lambda: not maker.slicing.jobs.busy)
        maker.post("/api/stop", {"design": design})
        if ticket:
            review = call(visitor, "slice_status", **ticket)["review"]
            call(visitor, "open_window", design=design, review=review, error="stopped")
            assert len(adapter.runs) == 1
        else:
            call(visitor, "slice", plan=plan, plate=1, error="stopped")
            assert not adapter.runs
    finally:
        work.finish()


def test_nested_agent_cannot_read_slicing_guide() -> None:
    assert mcp_server._answer("resources/list", {}, inside=True) == {"resources": []}
    assert mcp_server._answer("resources/read", {"uri": mcp_slices.GUIDE}, inside=True) is None


def test_queue_refusal_does_not_consume_a_plan(visitor: Visitors, maker: Maker, adapter: Plates) -> None:
    design = request_for(maker, 2)["design"]
    plan = call(visitor, "plan_slice", design=design)["plan"]
    release = threading.Event()
    jobs = maker.slicing.jobs
    try:
        for _ in range(8):
            jobs.enqueue(lambda _: {"released": release.wait(10)}, True)
        call(visitor, "slice", plan=plan, all_plates=True, error="slicer_busy")
        assert not adapter.runs
    finally:
        release.set()
    until(lambda: not jobs.busy)
    ticket = call(visitor, "slice", plan=plan, all_plates=True)
    until(lambda: not jobs.busy)
    assert call(visitor, "slice_status", **ticket)["state"] == "done"
    assert len(adapter.runs) == 2


@draws
def test_draw_and_review_in_the_desktop_owner(server: Server, maker: Maker, adapter: Plates,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "secret", "local-app")
    monkeypatch.setattr(outside, "the_app", lambda: None)
    monkeypatch.setattr(mcp_server.webbrowser, "open", lambda *_: pytest.fail("A desktop review stays in the app."))
    agent = client(server)
    try:
        design = test_mcp.design_of(agent.use("draw", title="Tray", program=TRAY, change="First"))
        assert agent.use("read_design", design=design).startswith("Version: 1")
        plan = json.loads(agent.use("plan_slice", design=design, number=1))
        ticket = json.loads(agent.use("slice", plan=plan["plan"], all_plates=True))
        until(lambda: not maker.slicing.jobs.busy)
        done = json.loads(agent.use("slice_status", **ticket))
        with ThreadPoolExecutor(1) as pool:
            opening = pool.submit(agent.use, "open_window", design=design, review=done["review"])
            # Finishing the drawing also notifies the desktop, just before the review request.
            news = maker.outside.hear({})
            if not news["wish"]:
                news = maker.outside.hear({"after": news["at"]})
            wish = news["wish"]
            assert wish and wish["design"] == design and design not in maker.turns
            assert maker.outside.hear({"claim": wish["number"]})["claimed"]
            maker.outside.hear({"number": wish["number"], "went": True})
            assert json.loads(opening.result()) == {"state": "opened"}
        assert len(adapter.runs) == 1
    finally:
        agent.leave()


@pytest.mark.parametrize(("walls", "expected"), [(2, "match"), (3, "mismatch"), (None, "incomplete")])
def test_agent_gets_file_checks_without_raw_gcode(visitor: Visitors, maker: Maker, adapter: Plates,
                                                monkeypatch: pytest.MonkeyPatch, walls: int | None, expected: str) -> None:
    import test_slice_batch

    config = b"; CONFIG_BLOCK_START\n; layer_height = 0.2\n; sparse_infill_density = 15%\n; enable_support = 0\n"
    if walls:
        config += f"; wall_loops = {walls}\n".encode()
    monkeypatch.setattr(test_slice_batch, "CODE", config + b"; private note\n; CONFIG_BLOCK_END\n" + test_slice_batch.CODE)
    monkeypatch.setattr(adapter, "here", lambda: {"name": "Test", "version": "1", "capabilities": {
        "schema": 1, "options": ["layer_height", "wall_loops", "sparse_infill_density"]}})
    plan = call(visitor, "plan_slice", design=request_for(maker, 2)["design"], supports=False)
    ticket = call(visitor, "slice", plan=plan["plan"], all_plates=True)
    until(lambda: not maker.slicing.jobs.busy)
    done = call(visitor, "slice_status", **ticket)
    assert done["state"] == "done" and len(done["plates"]) == 2
    assert "private note" not in str(done) and "job" not in str(done)
    for plate in done["plates"]:
        report = plate["readback"]
        assert report["status"] == expected
        assert report["issues"] == (["wall_loops"] if walls == 3 else [] if walls else ["settings_missing"])
        assert report["settings"].get("wall_loops") == walls
        assert bool(plate["warnings"]) == (expected != "match")


def test_failed_batch_is_safe_for_chat(visitor: Visitors, maker: Maker, adapter: Plates) -> None:
    adapter.error_at = 2
    plan = call(visitor, "plan_slice", design=request_for(maker, 2)["design"])
    ticket = call(visitor, "slice", plan=plan["plan"], all_plates=True)
    until(lambda: not maker.slicing.jobs.busy)
    failed = call(visitor, "slice_status", **ticket)
    assert failed["state"] == "failed" and failed["error"]["plate"] == 2
    assert "diagnostic" not in str(failed) and "review" not in failed


def test_older_server_or_lost_owner_never_opens_plain_window(visitor: Visitors, maker: Maker, adapter: Plates,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    design = request_for(maker, 2)["design"]
    link = Link(None, maker.settings.folder)
    monkeypatch.setattr(link, "_start", lambda: pytest.fail("Should not start"))
    monkeypatch.setattr(link, "_ask", lambda *_: pytest.fail("Should not forward"))
    monkeypatch.setattr(mcp_server, "_about", lambda *_: {"version": "old"})
    with pytest.raises(MakerError) as error:
        link.call("plan_slice", {"design": design})
    assert error.value.code == "update_required"
    with pytest.raises(MakerError) as error:
        link.call("open_window", {"design": design, "review": "gone.review"})
    assert error.value.code == "unknown_slice"


@pytest.mark.skipif(os.environ.get("OPEN_MAKER_TEST_SLICERS") != "yes", reason="Requires installed slicer with A1 profiles")
@pytest.mark.parametrize("slicer", ["OrcaSlicer", "Bambu Studio"])
def test_stdio_native_preview(slicer: str, server: Server, maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    maker.post("/api/printer", {"name": A1})
    design = a_block(maker, 30, 30, 5).id
    agent = client(server)
    monkeypatch.setattr(mcp_server.webbrowser, "open", lambda *_: True)
    try:
        plan = json.loads(agent.use("plan_slice", design=design, expected_printer=A1, slicer=slicer))
        assert plan["state"] == "ready", plan
        ticket = json.loads(agent.use("slice", plan=plan["plan"], plate=1))
        until(lambda: not maker.slicing.jobs.busy, seconds=120)
        result = json.loads(agent.use("slice_status", **ticket))
        assert result["state"] == "done", result
        with ThreadPoolExecutor(1) as pool:
            request = pool.submit(agent.use, "open_window", design=design, review=result["review"])
            review = receive(ask, design, True)
            assert json.loads(request.result()) == {"state": "opened"}
        row = review["files"][0]
        assert ask("/api/printing/download?job=" + row["job"]) == (200, maker.slicing.read(row["job"]))
        assert result["plates"][0]["layers"] == row["layers"]
    finally:
        agent.leave()
