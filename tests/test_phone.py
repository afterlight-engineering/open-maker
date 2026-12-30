"""A design on a phone: the files that its AR opens, and the small server in the local network that hands them out."""

from __future__ import annotations

import io
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
import zipfile
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote

import pytest
from conftest import TRAY, Ask

from open_maker import phone
from open_maker.designs import Design
from open_maker.engine import Drawing
from open_maker.engine.geometry import binary_stl
from open_maker.engine.stl import Triangle
from open_maker.parts.named import Part
from open_maker.server import Maker


def box(x: float, y: float, z: float, at: tuple[float, float, float] = (0, 0, 0)) -> list[Triangle]:
    """Twelve triangles, the outside of a box from ``at`` on, the bottom first."""

    (a, b, c) = at
    p = [(a + i * x, b + j * y, c + k * z) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    faces = [(0, 2, 6, 4), (1, 5, 7, 3), (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6)]
    return [triangle for f in faces for triangle in ((p[f[0]], p[f[1]], p[f[2]]), (p[f[0]], p[f[2]], p[f[3]]))]


def drawn(maker: Maker, *parts: tuple[str, list[Triangle]]) -> Design:
    design = maker.designs.new("A tray")
    triangles = [one for _, faces in parts for one in faces]
    named = tuple(Part(name, faces) for name, faces in parts) if len(parts) > 1 else ()
    maker.designs.add(design, Drawing(TRAY, {}, {}, triangles, binary_stl(triangles), (), named), "x")
    return design


def get(address: str, **headers: str) -> tuple[int, dict[str, str], bytes]:
    try:
        sent = urllib.request.Request(address, headers={name.replace("_", "-"): value for name, value in headers.items()})
        with urllib.request.urlopen(sent, timeout=10) as answer:
            return answer.status, dict(answer.headers), answer.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


@pytest.fixture
def on_wifi(monkeypatch: pytest.MonkeyPatch) -> None:
    """The phone's server listens on this computer alone in the tests."""

    monkeypatch.setattr(phone, "_address", lambda: "127.0.0.1")


# The files


def test_each_part_stands_on_the_floor_at_its_real_size_in_its_colour() -> None:
    (tray, down, white), (lid, _, black) = phone._placed([(box(40, 20, 10), "#ffffff"), (box(10, 10, 5, (15, 5, 10)), "#000000")])
    assert (white, black) == ("#ffffff", "#000000") and len(tray) == 36
    assert tray.min(axis=0) == pytest.approx([-0.02, 0, -0.01]) and tray.max(axis=0) == pytest.approx([0.02, 0.01, 0.01])  # metres, y up
    assert lid.min(axis=0)[1] == pytest.approx(0.01) and lid.max(axis=0)[1] == pytest.approx(0.015)
    assert down[:3].ravel().tolist() == pytest.approx([0, -1, 0] * 3)  # the bottom faces down


def test_the_usdz_is_a_zip_that_is_not_packed_and_begins_at_64_bytes() -> None:
    content = phone.usdz(phone._placed([(box(40, 20, 10), "#c0392b")]))
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        [file] = archive.infolist()
        scene = archive.read(file).decode()
    assert file.filename == "design.usda" and file.compress_type == zipfile.ZIP_STORED
    assert (30 + len(file.filename) + len(file.extra)) % 64 == 0
    assert scene.startswith("#usda 1.0") and "metersPerUnit = 1" in scene and 'upAxis = "Y"' in scene
    assert "float3[] extent = [(-0.020000, 0.000000, -0.010000), (0.020000, 0.010000, 0.010000)]" in scene
    assert scene.split("point3f[] points = [", 1)[1].split("]", 1)[0].count("(") == 36
    assert "color3f inputs:diffuseColor = ({}, {}, {})".format(*phone._linear("#c0392b")) in scene
    assert "float inputs:roughness = 0.45" in scene  # a soft shine, as printed plastic has, so that the room shows in it
    assert phone._linear("#808080") == pytest.approx([0.21586] * 3, abs=1e-5)


# The server in the local network


def test_the_phone_gets_a_page_and_the_file_and_nothing_else(maker: Maker, ask: Ask, on_wifi: None) -> None:
    design = drawn(maker, ("Tray", box(40, 20, 10)), ("Lid", box(40, 20, 2, (0, 0, 10))))
    maker.designs.dress(design, {"Lid": {"id": "", "maker": "", "line": "", "name": "Red", "hexes": ["#c0392b"], "finish": ""}})
    status, said = ask("/api/phone", {"design": design.id, "number": 1})
    assert status == 200
    shown = said["data"]
    address = shown["address"]
    assert address.startswith("http://127.0.0.1:") and shown["code"].startswith("data:image/svg+xml") and "viewBox" in unquote(shown["code"]) and "width=" not in unquote(shown["code"]) and shown["minutes"] == phone.MINUTES

    status, headers, page = get(address)
    assert status == 200 and "default-src 'none'" in headers["Content-Security-Policy"] and headers["Referrer-Policy"] == "no-referrer"
    assert b"justify-content: center" in page and b'rel="ar"' in page and b"design.usdz#allowsContentScaling=0" in page and b"40 \xc3\x97 20 \xc3\x97 12 mm" in page
    status, _, page = get(address, User_Agent="Mozilla/5.0 (Linux; Android 15)")
    assert b"AR works on iPhone and iPad for now." in page and b"<a" not in page  # its AR needs https

    status, headers, usdz = get(address + "design.usdz")
    assert status == 200 and headers["Content-Type"] == "model/vnd.usdz+zip"
    with zipfile.ZipFile(io.BytesIO(usdz)) as archive:
        scene = archive.read("design.usda").decode()
    assert "color3f inputs:diffuseColor = ({}, {}, {})".format(*phone._linear("#c0392b")) in scene and scene.count("def Mesh") == 2

    root = address.rsplit("/", 2)[0]
    for wrong in (root + "/", root + "/design.usdz", address.replace(address.split("/")[3], "x" * 24) + "design.usdz", address + "design.glb", address + "../part.stl", address + "design.stl"):
        assert get(wrong)[0] == 404, wrong
    sent = urllib.request.Request(address, data=b"{}", method="POST")
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(sent, timeout=10)
    assert refused.value.code == 501


def test_stop_and_a_new_design_close_the_door_behind_them(maker: Maker, ask: Ask, on_wifi: None) -> None:
    design = drawn(maker, ("Tray", box(40, 20, 10)))
    first = ask("/api/phone", {"design": design.id, "number": 1})[1]["data"]["address"]
    second = ask("/api/phone", {"design": design.id, "number": 1})[1]["data"]["address"]
    assert first != second and get(second)[0] == 200
    with pytest.raises(urllib.error.URLError):
        get(first)
    old = maker.phone._server
    gone = phone._Server("127.0.0.1", "", "", {})
    maker.phone.stop(gone)  # the timer of one that was replaced already
    gone.server_close()
    assert maker.phone._server is old and get(second)[0] == 200
    assert ask("/api/phone/stop", {})[0] == 200
    with pytest.raises(urllib.error.URLError):
        get(second)


def test_a_phone_that_goes_away_leaves_no_mess(maker: Maker, ask: Ask, on_wifi: None, capfd: pytest.CaptureFixture[str]) -> None:
    """Quick Look ends its connection early, every time. That is no error of ours, and the Terminal stays quiet."""

    design = drawn(maker, ("Tray", box(40, 20, 10)))
    address = ask("/api/phone", {"design": design.id, "number": 1})[1]["data"]["address"]
    port, word = int(address.split(":")[2].split("/")[0]), address.split("/")[3]
    for _ in range(3):
        leaves = socket.create_connection(("127.0.0.1", port))
        leaves.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # an abrupt end
        leaves.sendall(f"GET /{word}/design.usdz".encode())
        leaves.close()
    time.sleep(0.5)
    assert "Traceback" not in capfd.readouterr().err


def test_two_presses_at_once_leave_one_door_open(maker: Maker, on_wifi: None) -> None:
    design = drawn(maker, ("Tray", box(40, 20, 10)))
    version = maker.designs.version(design, 1)
    both: list[str] = []
    asked = [threading.Thread(target=lambda: both.append(maker.post("/api/phone", {"design": design.id, "number": version.number})["address"])) for _ in range(4)]
    for one in asked:
        one.start()
    for one in asked:
        one.join()
    assert sum(get(address)[0] == 200 for address in both if _answers(address)) == 1
    maker.phone.stop()
    assert not any(_answers(address) for address in both)


def _answers(address: str) -> bool:
    try:
        get(address)
    except urllib.error.URLError:
        return False
    return True


def test_without_a_network_it_says_what_to_do(maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch) -> None:
    class Nowhere:
        def __init__(self, *_: Any) -> None:
            pass

        def __enter__(self) -> Nowhere:
            return self

        def __exit__(self, *_: Any) -> None:
            pass

        def connect(self, _: Any) -> None:
            raise OSError("Network is unreachable")

    design = drawn(maker, ("Tray", box(40, 20, 10)))
    monkeypatch.setattr(phone, "socket", SimpleNamespace(socket=Nowhere, AF_INET=0, SOCK_DGRAM=0))
    status, said = ask("/api/phone", {"design": design.id, "number": 1})
    assert status == 409 and said["error"]["message"].startswith("This computer isn't on a Wi-Fi") and maker.phone._server is None
