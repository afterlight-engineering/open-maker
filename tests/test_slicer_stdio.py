"""A local MCP peer tests the slicer transport without starting a slicer."""

from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from open_maker.ai import programs
from open_maker.engine.errors import MakerError
from open_maker.printing import stdio
from open_maker.printing.plugs import Declaration, Installed

PEER = """
import json, os, sys, time
from pathlib import Path

def answer(number, result):
    print(json.dumps({"jsonrpc": "2.0", "id": number, "result": result}), flush=True)

hello = json.loads(input())
assert hello["method"] == "initialize" and hello["params"]["capabilities"] == {}
answer(True, {"protocolVersion": "wrong"})
answer(hello["id"], {"protocolVersion": sys.argv[1] or hello["params"]["protocolVersion"]})
ready = json.loads(input())
assert ready["method"] == "notifications/initialized" and "id" not in ready
for line in sys.stdin:
    request = json.loads(line)
    assert request["method"] == "tools/call"
    tool = request["params"]["name"]
    with Path("calls").open("a") as file:
        print(tool, file=file)
    if tool == "ping":
        for method in ("ping", "other"):
            print(json.dumps({"jsonrpc": "2.0", "id": "peer", "method": method}), flush=True)
            reply = json.loads(input())
            assert reply["id"] == "peer"
            assert reply["result"] == {} if method == "ping" else reply["error"]["code"] == -32601
    if tool == "hang":
        time.sleep(30)
    if tool == "crash":
        sys.exit(1)
    if tool == "large":
        answer(request["id"], {"text": "x" * 2048})
    if tool == "invalid":
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "error": {}, "result": {}}), flush=True)
        continue
    if tool == "refuse":
        answer(request["id"], {"isError": True, "text": "private"})
        continue
    print(json.dumps({"jsonrpc": "2.0", "method": "notifications/progress"}))
    answer(request["id"] - 1, {"text": "stale"})
    answer(request["id"], {"structuredContent": request["params"]["arguments"],
                           "slot": os.environ["SLOT"], "path": bool(os.environ["PATH"]),
                           "leaked": "PRIVATE_TEST" in os.environ})
"""


def installed(folder: Path, *, allowed: bool = True, version: str = "") -> Installed:
    program = {"command": sys.executable, "args": ["-c", PEER, version], "env": {"SLOT": "3"}}
    return Installed(Declaration("slicer", "local", {}), folder, program, allowed)


def test_permission_precedes_program_lookup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(programs, "find", lambda name: pytest.fail("Looked for a program without permission"))
    with pytest.raises(MakerError) as error:
        stdio.Client(installed(tmp_path, allowed=False))
    assert error.value.status == 403


def test_plugin_launchers_use_their_own_settings(tmp_path: Path) -> None:
    work = tmp_path / "work"
    uvx = programs.for_a_plugin({"command": "uvx", "args": ["a==1.0"], "env": {"SLOT": "3"}}, work)
    assert uvx["env"] == {"UV_NO_CONFIG": "1", "SLOT": "3"}
    npm = {"command": "npx", "args": ["-y", "a@1.0"], "env": {}}
    programs.for_a_plugin(npm, work)
    manifest = work / "package.json"
    assert manifest.read_text() == "{}\n"
    manifest.write_text('{"name":"existing"}')
    programs.for_a_plugin(npm, work)
    assert manifest.read_text() == '{"name":"existing"}'


def test_initialize_and_call_only_accept_their_own_reply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIVATE_TEST", "never-inherit")
    with closing(stdio.Client(installed(tmp_path))) as client:
        for slot in ("A", "B"):
            result = client.call("test_slice", {"plate": slot})
            assert result == {"structuredContent": {"plate": slot}, "slot": "3", "path": True, "leaked": False}
        with pytest.raises(MakerError) as refused:
            client.call("refuse", {})
        assert refused.value.code == "printing_plugin_refused" and "private" not in str(refused.value)
    assert client.process.poll() is not None


def test_a_result_with_an_error_cannot_be_used(tmp_path: Path) -> None:
    with closing(stdio.Client(installed(tmp_path))) as client, pytest.raises(MakerError) as error:
        client.call("invalid", {})
    assert error.value.code == "printing_plugin_answer"


def test_an_unknown_protocol_is_refused(tmp_path: Path) -> None:
    with closing(stdio.Client(installed(tmp_path, version="unknown"))) as client, pytest.raises(MakerError) as error:
        client.call("never", {})
    assert not (tmp_path / "calls").exists()
    assert error.value.code == "printing_plugin_answer"


@pytest.mark.parametrize("fault", ["hang", "crash", "large"])
def test_a_lost_plugin_is_stopped_and_never_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    monkeypatch.setattr(stdio, "MAX_LINE", 1024)
    with closing(stdio.Client(installed(tmp_path), timeout=1)) as client:
        before = time.monotonic()
        with pytest.raises(stdio.Unseen):
            client.call(fault, {})
        assert time.monotonic() - before < 5
        with pytest.raises(stdio.Unseen):
            client.call("again", {})
    assert (tmp_path / "calls").read_text().splitlines() == [fault]
    assert client.process.poll() is not None


def test_close_interrupts_a_pending_call(tmp_path: Path) -> None:
    with ThreadPoolExecutor(max_workers=1) as worker, closing(stdio.Client(installed(tmp_path))) as client:
        call = worker.submit(client.call, "hang", {})
        until = time.monotonic() + 5
        while not (tmp_path / "calls").exists() and time.monotonic() < until:
            time.sleep(0.01)
        assert (tmp_path / "calls").exists()
        before = time.monotonic()
        client.close()
        with pytest.raises(stdio.Unseen):
            call.result(timeout=2)
        assert time.monotonic() - before < 5
        assert client.process.poll() is not None


def test_peer_requests_do_not_mask_the_tool_reply(tmp_path: Path) -> None:
    with closing(stdio.Client(installed(tmp_path), timeout=2)) as client:
        assert client.call("ping", {"ok": True})["structuredContent"] == {"ok": True}
