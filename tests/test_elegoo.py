"""A loopback SDCP v3 peer. Messages follow the protocol, pending a capture from our printer."""

from __future__ import annotations

import hashlib
import json
import socket
import threading
from collections.abc import Iterator
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from conftest import Ask
from test_printers import SATURN, a_block
from test_resin import GOO, OTHER
from wsproto import ConnectionType, WSConnection
from wsproto.events import AcceptConnection, Request, TextMessage

from open_maker.engine.errors import MakerError
from open_maker.printing import elegoo, resin_checks, sdcp
from open_maker.printing.slicers import resin
from open_maker.server import Maker

ROOT = "/api/printing"
BOARD = "000000000001d354"
DEVICE = sdcp.Device("127.0.0.1", BOARD, "elegoo", "Saturn 4 Ultra", "Workshop")
CONTENT = GOO[:-8] + bytes(sdcp.CHUNK) + GOO[-8:]


class Peer(ThreadingHTTPServer):
    task = "first"
    step = 0
    filename = ""
    reject = False
    wrong_file = False
    upload_ok = True
    commands: list[int]
    chunks: list[dict[str, Any]]


class Handler(BaseHTTPRequestHandler):
    server: Peer

    def do_POST(self) -> None:
        assert self.path == "/uploadFile/upload"
        header = f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode()
        message = BytesParser().parsebytes(header + self.rfile.read(int(self.headers["Content-Length"])))
        fields = {part.get_param("name", header="Content-Disposition"): part.get_payload(decode=True)
                  for part in message.walk() if not part.is_multipart()}
        fields["name"] = next(part.get_filename() for part in message.walk() if part.get_filename())
        self.server.chunks.append(fields)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"success": self.server.upload_ok, "code": "000000"}).encode())

    def do_GET(self) -> None:
        assert self.path == "/websocket"
        peer = self.server
        ws = WSConnection(ConnectionType.SERVER)
        ws.initiate_upgrade_connection([(k.encode(), v.encode()) for k, v in self.headers.items()], self.path.encode())
        assert isinstance(next(ws.events()), Request)
        self.wfile.write(ws.send(AcceptConnection()))
        self.connection.settimeout(3)
        text = ""
        while chunk := self.rfile.read1(8192):
            ws.receive_data(chunk)
            for event in ws.events():
                if not isinstance(event, TextMessage):
                    continue
                text += event.data
                if not event.message_finished:
                    continue
                packet = json.loads(text)
                assert packet["Topic"] == f"sdcp/request/{BOARD}"
                data = packet["Data"]
                assert data["MainboardID"] == BOARD
                cmd = data["Cmd"]
                peer.commands.append(cmd)
                if cmd == 1:
                    result = {"Topic": f"sdcp/attributes/{BOARD}", "Attributes": {"ResolutionX": 11520, "ResolutionY": 5120}}
                elif cmd == 0:
                    info = {"Status": peer.step, "TaskId": peer.task, "CurrentLayer": 20, "TotalLayer": 80, "CurrentTicks": 1500,
                            "TotalTicks": 16500, "Filename": "wrong.goo" if peer.wrong_file and peer.step else peer.filename}
                    result = {"Topic": f"sdcp/status/{BOARD}", "Status": {
                        "CurrentStatus": [0 if peer.step in (0, 8, 9) else 1], "PrintInfo": info}}
                else:
                    if cmd == 128:
                        assert data["Data"] == {"Filename": "/local/" + peer.chunks[-1]["name"], "StartLayer": 0}
                        peer.filename = data["Data"]["Filename"]
                    if not peer.reject:
                        peer.step = {128: 3, 129: 6, 130: 8, 131: 3}[cmd]
                    result = {"Topic": f"sdcp/response/{BOARD}", "Data": {**data, "Data": {"Ack": int(peer.reject)}}}
                    other = {"Topic": result["Topic"], "Data": {**data, "RequestID": "another", "Data": {"Ack": 0}}}
                    self.wfile.write(ws.send(TextMessage(data=json.dumps(other))))
                self.wfile.write(ws.send(TextMessage(data=json.dumps(result))))
                return


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> Iterator[Peer]:
    with Peer(("127.0.0.1", 0), Handler) as server:
        server.commands, server.chunks = [], []
        monkeypatch.setattr(sdcp, "PORT", server.server_port)
        monkeypatch.setattr(sdcp, "discover", lambda: [DEVICE])
        monkeypatch.setattr(resin, "slice_plate", lambda *_: (CONTENT, 80, resin_checks.measured("Issues: 0", 80)))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture
def prepared(ask: Ask, maker: Maker, peer: Peer) -> dict[str, Any]:
    design = a_block(maker, 20, 20, 1)
    found = ask(ROOT + "/discover", {})[1]["data"]["printers"]
    assert ask(ROOT + "/open", {"saturn": "127.0.0.1"})[0] == 404
    panel = ask(ROOT + "/open", {"saturn": found[0]["id"]})[1]["data"]["panel"]
    assert panel["printer"] == SATURN and panel["confirmations"] == list(elegoo.CHECKS)
    assert panel["state"]["state"] == "ready" and panel["can"] == ["pause", "stop"]
    request = {"panel": panel["id"], "design": design.id, "number": 1, "slicer": resin.NAME}
    assert ask("/api/printer", {"name": OTHER})[0] == 200
    assert ask(ROOT + "/slice", request)[0] == 422
    assert ask("/api/printer", {"name": SATURN})[0] == 200
    status, response = ask(ROOT + "/slice", request)
    assert status == 200, response
    job = response["data"]["job"]
    assert job["layers"] == 80 and "file" not in job and not job["sent"]
    return {"panel": panel["id"], "job": job["id"]}


def test_saturn_through_the_desktop_routes(ask: Ask, prepared: dict[str, Any], peer: Peer) -> None:
    assert ask(ROOT + "/send", prepared)[1]["data"]["job"]["sent"]
    assert ask(ROOT + "/send", prepared)[0] == 200
    a, b = peer.chunks
    assert a["File"] + b["File"] == CONTENT
    assert (a["Offset"], b["Offset"]) == (b"0", str(sdcp.CHUNK).encode())
    assert a["Uuid"] == b["Uuid"] and a["name"] == b["name"]
    assert a["S-File-MD5"] == b["S-File-MD5"] == hashlib.md5(CONTENT, usedforsecurity=False).hexdigest().encode()
    assert b["Check"] == b"1" and int(b["TotalSize"]) == len(CONTENT)
    flags = dict.fromkeys(elegoo.CHECKS, True)
    for flag in flags:
        assert ask(ROOT + "/confirm", {**prepared, **flags, flag: 1})[0] == 422
    assert ask(ROOT + "/start", prepared)[0] == 403
    word = ask(ROOT + "/confirm", {**prepared, **flags})[1]["data"]["word"]
    start = {**prepared, "word": word}
    state = ask(ROOT + "/start", start)[1]["data"]["state"]
    assert state["state"] == "printing" and state["layer"] == 20 and state["layers"] == 80
    assert state["done"] == 0.25 and state["seconds_left"] == 15
    assert ask(ROOT + "/start", start)[0] == 403
    assert ask(ROOT + "/pause", prepared)[0] == 200
    assert ask(ROOT)[1]["data"]["panel"]["state"]["state"] == "paused"
    assert ask(ROOT + "/go-on", prepared)[0] == 200
    assert ask(ROOT + "/stop", prepared)[0] == 422
    assert ask(ROOT + "/stop", {**prepared, "confirmed": True})[0] == 200
    assert peer.commands.count(130) == 1
    peer.step = 9
    assert ask(ROOT)[1]["data"]["panel"]["after"] == list(elegoo.AFTER)
    assert ask(ROOT + "/confirm", {**prepared, **flags})[0] == 409
    assert peer.commands.count(128) == 1


@pytest.mark.parametrize("failure", ["upload", "refused", "wrong_file", "changed"])
def test_a_failed_or_stale_print_is_never_repeated(failure: str, ask: Ask, prepared: dict[str, Any], peer: Peer) -> None:
    peer.upload_ok = failure != "upload"
    status, _ = ask(ROOT + "/send", prepared)
    given = {**prepared, **dict.fromkeys(elegoo.CHECKS, True)}
    if not peer.upload_ok:
        assert status == 503 and len(peer.chunks) == 1
        assert ask(ROOT + "/confirm", given)[0] == 409
        assert 128 not in peer.commands
        return
    assert status == 200
    word = ask(ROOT + "/confirm", given)[1]["data"]["word"]
    if failure == "changed":
        assert ask("/api/printer", {"name": OTHER})[0] == 200
    peer.reject, peer.wrong_file = failure == "refused", failure == "wrong_file"
    for _ in range(2):
        assert ask(ROOT + "/start", {**prepared, "word": word})[0] in (403, 409)
    assert peer.commands.count(128) == (0 if failure == "changed" else 1)


def test_discovery_uses_the_local_reply_address_and_only_sdcp3_saturn(monkeypatch: pytest.MonkeyPatch) -> None:
    address = "192.168.1.3"
    attributes = {"MachineName": DEVICE.model, "Name": DEVICE.name, "MainboardID": BOARD, "MainboardIP": address, "ProtocolVersion": "V3.0.0"}

    def answer(**changes: str) -> bytes:
        return json.dumps({"Id": DEVICE.brand, "Data": {**attributes, **changes}}).encode()

    replies = iter([b"broken", answer(MainboardID="../x"), answer(MachineName="Other"), answer(ProtocolVersion="V1.0"),
                    answer(MainboardIP="127.0.0.1"), answer(), answer()])

    class UDP:
        def __enter__(self) -> UDP:
            return self

        def __exit__(self, *_: Any) -> None:
            pass

        def setsockopt(self, *_: Any) -> None:
            pass

        def settimeout(self, value: float) -> None:
            assert 0 < value <= 2

        def sendto(self, message: bytes, target: tuple[str, int]) -> None:
            assert (message, target) == (b"M99999", ("255.255.255.255", 3000))

        def recvfrom(self, _: int) -> tuple[bytes, tuple[str, int]]:
            if packet := next(replies, None):
                return packet, (address, 3000)
            raise TimeoutError

    monkeypatch.setattr(socket, "socket", lambda *_: UDP())
    assert [d.address for d in sdcp.discover()] == [address]
    for remote in ["127.0.0.1", "169.254.169.254", "8.8.8.8"]:
        assert sdcp._device(answer(MainboardIP=remote), remote) is None


def test_hosted_and_foreign_requests_never_discover(ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sdcp, "discover", lambda: pytest.fail("network access"))
    assert ask(ROOT + "/discover", {}, Origin="https://elsewhere.example")[0] == 403
    monkeypatch.setenv("OPEN_MAKER_HOSTED", "1")
    assert ask(ROOT + "/discover", {})[0] == 404


def test_lost_connection_never_reports_ready(monkeypatch: pytest.MonkeyPatch, peer: Peer) -> None:
    saturn = elegoo.Saturn(DEVICE)
    monkeypatch.setattr(socket, "create_connection", lambda *_args, **_kw: (_ for _ in ()).throw(TimeoutError()))
    assert saturn.state()["state"] == "unseen"
    with pytest.raises(MakerError):
        saturn.pause()


def test_close_during_send_discards_the_upload(ask: Ask, maker: Maker, prepared: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    begun, finish = threading.Event(), threading.Event()
    replies = []

    def wait(device: sdcp.Device, data: bytes, cancelled: threading.Event) -> str:
        begun.set()
        assert finish.wait(10) and cancelled.is_set()
        return "old.goo"

    monkeypatch.setattr(sdcp, "upload", wait)
    worker = threading.Thread(target=lambda: replies.append(ask(ROOT + "/send", prepared)))
    worker.start()
    try:
        assert begun.wait(5)
        assert not maker.updates._idle()
        assert ask(ROOT + "/send", prepared)[0] == 409
        assert ask(ROOT + "/close", prepared)[0] == 200
        assert maker.print_busy
    finally:
        finish.set()
        worker.join(10)
    assert replies[0][0] == 409
    assert not maker.print_busy
    assert ask(ROOT)[1]["data"]["panel"] is None


def test_model_checked_against_both_forms_of_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    attr: dict[str, Any] = {"Resolution": "15120x6230"}
    monkeypatch.setattr(sdcp, "command", lambda *_: attr)
    assert elegoo.Saturn(DEVICE).model == OTHER
    attr.update(ResolutionX=11520, ResolutionY=5120)
    with pytest.raises(MakerError, match="resolution"):
        elegoo.Saturn(DEVICE)
    attr.clear()
    with pytest.raises(MakerError, match="resolution"):
        elegoo.Saturn(DEVICE)


def test_a_deadline_or_malformed_status_never_permits_a_start(monkeypatch: pytest.MonkeyPatch, peer: Peer) -> None:
    saturn = elegoo.Saturn(DEVICE)
    saturn._uploaded = "test.goo"
    for status in ({"CurrentStatus": [2], "PrintInfo": {"Status": 0}},
                   {"CurrentStatus": [0], "PrintInfo": {"Status": False}},
                   {"CurrentStatus": 1, "PrintInfo": {"Status": 42}},
                   {"CurrentStatus": [1], "PrintInfo": {"Status": 3, "CurrentLayer": 3, "TotalLayer": 2}}, {}):
        monkeypatch.setattr(sdcp, "command", lambda *_, status=status: status)
        assert saturn.state()["state"] == "unseen"
        with pytest.raises(MakerError, match="current state"):
            saturn.start("test.goo", "one")
    assert 128 not in peer.commands


def test_expires_discovery_and_rejects_network_addresses(monkeypatch: pytest.MonkeyPatch) -> None:
    discovery = elegoo.Discovery()
    monkeypatch.setattr(sdcp, "discover", lambda: [DEVICE])
    token = discovery.search()[0]["id"]
    discovery._until = 0
    for value in (token, DEVICE.address, {}, None):
        with pytest.raises(MakerError):
            discovery.select(value)


def test_confirmation_requires_an_idle_and_unchanged_saturn(ask: Ask, prepared: dict[str, Any], peer: Peer) -> None:
    assert ask(ROOT + "/send", prepared)[0] == 200
    given = {**prepared, **dict.fromkeys(elegoo.CHECKS, True)}
    peer.step = 3
    assert ask(ROOT + "/confirm", given)[0] == 409
    peer.step = 0
    word = ask(ROOT + "/confirm", given)[1]["data"]["word"]
    peer.step, peer.filename = 9, "another.goo"
    assert ask(ROOT + "/start", {**prepared, "word": word})[0] == 409
    assert 128 not in peer.commands


def test_a_refused_start_can_be_sent_and_confirmed_again(ask: Ask, prepared: dict[str, Any], peer: Peer) -> None:
    given = {**prepared, **dict.fromkeys(elegoo.CHECKS, True)}
    for refused in (True, False):
        peer.reject = refused
        assert ask(ROOT + "/send", prepared)[0] == 200
        word = ask(ROOT + "/confirm", given)[1]["data"]["word"]
        assert ask(ROOT + "/start", {**given, "word": word})[0] == (409 if refused else 200)
    assert peer.commands.count(128) == 2


def test_controls_and_aftercare_belong_to_the_verified_task(ask: Ask, prepared: dict[str, Any], peer: Peer) -> None:
    assert ask(ROOT + "/send", prepared)[0] == 200
    word = ask(ROOT + "/confirm", {**prepared, **dict.fromkeys(elegoo.CHECKS, True)})[1]["data"]["word"]
    assert ask(ROOT + "/start", {**prepared, "word": word})[0] == 200
    peer.task = "another"
    assert ask(ROOT + "/pause", prepared)[0] == 409
    peer.step = 6
    assert ask(ROOT + "/go-on", prepared)[0] == 409
    assert ask(ROOT + "/stop", {**prepared, "confirmed": True})[0] == 409
    peer.step = 9
    assert ask(ROOT)[1]["data"]["panel"]["after"] == []
    assert not {129, 130, 131}.intersection(peer.commands)
