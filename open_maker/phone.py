"""See a design on a phone, standing in the room at its real size, in the phone's own AR.

Open Maker itself listens on 127.0.0.1 alone. This is a second, small server, and it runs only while somebody wants it. It
listens on this computer's address in the local network, so that a phone on the same Wi-Fi reaches it. It knows one version of
one design and nothing else, made into a file when it starts: a page with one button, and the design as USDZ for Quick Look on
an iPhone or iPad. It reads no folder and takes nothing in. Its addresses begin with a random word, so nobody on the
network finds it by trying. It ends when somebody presses Stop, when Open Maker ends, and after half an hour.

Android isn't there yet: its AR, in Chrome or in Google's Scene Viewer, opens only from a page on https with a certificate the
phone trusts, and this computer has none. So an Android phone hears that, and no more.
"""

from __future__ import annotations

import hmac
import html
import io
import ipaddress
import secrets
import socket
import struct
import sys
import threading
import zipfile
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast
from urllib.parse import quote

import numpy as np
import segno

from .engine.errors import MakerError
from .engine.stl import Triangle
from .filaments.filament import Filament

MINUTES = 30
PLAIN = "#7fb8ad"  # what the page shows a design in that has no filament
OUTSIDE = "192.0.2.1"  # an address that is never used. Asking the way there gives the address of this computer in its network
Placed = tuple[np.ndarray, np.ndarray, str]  # the corners in metres, y up, the normal of each corner, and the colour
_PAGE = {
    "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}
_CUBE = "data:image/svg+xml," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="1.6" stroke-linejoin="round">'
    '<path d="M12 3 4 7.5v9L12 21l8-4.5v-9Z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/></svg>'
)


class Phone:
    """At most one design on the phone at a time. A new one takes the place of the one before."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._server: _Server | None = None
        self._timer: threading.Timer | None = None

    def show(self, title: str, number: int, parts: list[tuple[str, list[Triangle]]], filament: Filament | None, dressed: Mapping[str, Filament]) -> dict[str, Any]:
        """``parts`` by their names, as in ``parts.turn.standing``. Each has its own filament, or that of the design."""

        here = _address()
        placed = _placed([(triangles, (dressed.get(name) or filament or {"hexes": [PLAIN]})["hexes"][0]) for name, triangles in parts if triangles])
        files = {"design.usdz": ("model/vnd.usdz+zip", usdz(placed))}
        every = np.concatenate([corners for corners, _, _ in placed])
        wide, high, deep = (every.max(axis=0) - every.min(axis=0)) * 1000
        try:
            server = _Server(here, title, f"Version {number} · {wide:.0f} × {deep:.0f} × {high:.0f} mm", files)
        except OSError as exc:
            raise MakerError(409, "no_network", "Open Maker could not open a door for your phone. Check that this computer is on Wi-Fi, and try again.") from exc
        threading.Thread(target=server.serve_forever, name="maker-phone", daemon=True).start()
        timer = threading.Timer(MINUTES * 60, self.stop, (server,))
        timer.daemon = True
        timer.start()
        with self._lock:
            before, self._server, self._timer = (self._server, self._timer), server, timer
        _close(*before)
        return {"address": server.address, "code": segno.make(server.address, error="m").svg_data_uri(border=4, dark="#000", light="#fff", omitsize=True), "number": number, "minutes": MINUTES}

    def stop(self, only: _Server | None = None) -> None:
        """``only``: the timer of a design that may have been replaced already."""

        with self._lock:
            if only is not None and self._server is not only:
                return
            server, timer, self._server, self._timer = self._server, self._timer, None, None
        _close(server, timer)


def _close(server: _Server | None, timer: threading.Timer | None) -> None:
    if timer:
        timer.cancel()
    if server:
        server.shutdown()
        server.server_close()


def _address() -> str:
    """This computer's address in its Wi-Fi or local network. Nothing is sent to find it."""

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((OUTSIDE, 9))
            here = ipaddress.ip_address(probe.getsockname()[0])
    except (OSError, ValueError):
        here = None
    if here is None or not here.is_private or here.is_loopback or here.is_unspecified:
        raise MakerError(409, "no_network", "This computer isn't on a Wi-Fi or local network. Connect it to the same Wi-Fi as your phone, and try again.")
    return str(here)


def _placed(pieces: list[tuple[list[Triangle], str]]) -> list[Placed]:
    """In metres and with y up, as a USDZ wants it, standing on the floor with its middle at 0, 0. Each triangle has
    corners of its own with its normal, so that the edges stay sharp as on the page."""

    every = np.concatenate([np.asarray(triangles, dtype=np.float64).reshape(-1, 3) for triangles, _ in pieces])
    low, high = every.min(axis=0), every.max(axis=0)
    middle = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
    placed = []
    for triangles, colour in pieces:
        corners = (np.asarray(triangles, dtype=np.float64).reshape(-1, 3, 3) - middle) / 1000
        corners = corners[..., [0, 2, 1]] * [1, 1, -1]  # z up becomes y up, and the front stays in front
        normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
        placed.append((corners.reshape(-1, 3).astype("<f4"), np.repeat(normals, 3, axis=0).astype("<f4"), colour))
    return placed


def _linear(colour: str) -> list[float]:
    """A USDZ wants the colour as light, not as the screen shows it."""

    channels = [int(colour[at : at + 2], 16) / 255 for at in (1, 3, 5)]
    return [round(one / 12.92 if one <= 0.04045 else ((one + 0.055) / 1.055) ** 2.4, 5) for one in channels]


def usdz(placed: list[Placed]) -> bytes:
    """For an iPhone or iPad. A USDZ is a zip that isn't packed, with the scene in it as text."""

    def points(values: np.ndarray, digits: int) -> str:
        return ", ".join(f"({x:.{digits}f}, {y:.{digits}f}, {z:.{digits}f})" for x, y, z in values.tolist())

    shapes, colours = [], []
    for at, (corners, normals, colour) in enumerate(placed):
        red, green, blue = _linear(colour)
        shapes.append(
            f'\n    def Mesh "Piece{at}" (\n        prepend apiSchemas = ["MaterialBindingAPI"]\n    )\n    {{\n'
            f"        float3[] extent = [{points(np.array([corners.min(axis=0), corners.max(axis=0)]), 6)}]\n"
            f"        int[] faceVertexCounts = [{', '.join(['3'] * (len(corners) // 3))}]\n"
            f"        int[] faceVertexIndices = [{', '.join(map(str, range(len(corners))))}]\n"
            f"        rel material:binding = </Design/Colour{at}>\n"
            f'        normal3f[] normals = [{points(normals, 4)}] (\n            interpolation = "vertex"\n        )\n'
            f"        point3f[] points = [{points(corners, 6)}]\n"
            f'        uniform token subdivisionScheme = "none"\n    }}\n'
        )
        colours.append(
            f'\n    def Material "Colour{at}"\n    {{\n        token outputs:surface.connect = </Design/Colour{at}/Surface.outputs:surface>\n\n'
            f'        def Shader "Surface"\n        {{\n            uniform token info:id = "UsdPreviewSurface"\n'
            f"            color3f inputs:diffuseColor = ({red}, {green}, {blue})\n            float inputs:metallic = 0\n            float inputs:roughness = 0.45\n"
            f"            token outputs:surface\n        }}\n    }}\n"
        )
    scene = f'#usda 1.0\n(\n    defaultPrim = "Design"\n    metersPerUnit = 1\n    upAxis = "Y"\n)\n\ndef Xform "Design" (\n    kind = "component"\n)\n{{{"".join(shapes)}{"".join(colours)}}}\n'
    packed, name = io.BytesIO(), "design.usda"
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_STORED) as archive:
        file = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
        padding = -(30 + len(name) + 4) % 64  # the phone reads the scene where it lies, so it has to begin at a multiple of 64 bytes
        file.extra = struct.pack("<HH", 0x1986, padding) + bytes(padding)
        archive.writestr(file, scene.encode())
    return packed.getvalue()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    @property
    def own(self) -> _Server:
        return cast("_Server", self.server)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:  # noqa: N802
        self._answer(with_body=True)

    def do_HEAD(self) -> None:  # noqa: N802
        self._answer(with_body=False)

    def _answer(self, with_body: bool) -> None:
        word, _, name = self.path.split("?", 1)[0].lstrip("/").partition("/")
        found = None
        if hmac.compare_digest(word.encode(), self.own.word.encode()):
            found = ("text/html; charset=utf-8", self._page(), _PAGE) if name == "" else (*self.own.files[name], {}) if name in self.own.files else None
        kind, content, more = found or ("text/plain; charset=utf-8", b"There is nothing here. In Open Maker, show the design on your phone again, and scan the new code.", {})
        self.send_response(200 if found else 404)
        for header, value in {"Content-Type": kind, "Content-Length": str(len(content)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", **more}.items():
            self.send_header(header, value)
        self.end_headers()
        if with_body:
            self.wfile.write(content)

    def _page(self) -> bytes:
        """One button, which opens the USDZ in Quick Look on an iPhone or iPad, at its real size and no other."""

        at, title = f"/{self.own.word}/", html.escape(self.own.title)
        if "Android" in (self.headers.get("User-Agent") or ""):
            button = "<p><b>AR works on iPhone and iPad for now.</b> Scan the code with one of those to see it in your room.</p>"
        else:
            button = f'<a class="button" rel="ar" href="{at}design.usdz#allowsContentScaling=0"><img src="{_CUBE}" alt=""> See it in your room</a>'
        return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · Open Maker</title>
<style>
body {{ box-sizing: border-box; display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 100vh; min-height: 100dvh; margin: 0; padding: 32px 24px; text-align: center; font: 17px/1.45 system-ui, sans-serif; color: #2b2a27; background: #f6f3ec; }}
h1 {{ margin: 0 0 4px; font-size: 26px; line-height: 1.2; overflow-wrap: anywhere; }}
p {{ margin: 0 0 24px; color: #5d5a52; }}
.button {{ display: inline-flex; align-items: center; gap: 10px; padding: 14px 22px; border-radius: 999px; background: #2b2a27; color: #fff; font-weight: 600; text-decoration: none; }}
.button img {{ width: 24px; height: 24px; }}
small {{ display: block; max-width: 22em; margin-top: 24px; color: #5d5a52; font-size: 14px; }}
</style></head>
<body><h1>{title}</h1><p>{html.escape(self.own.size)}</p>{button}
<small>Point your phone at the floor or a table, and it stands there at its real size. This page works while Open Maker shows its code on your computer.</small>
</body></html>""".encode()


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, here: str, title: str, size: str, files: dict[str, tuple[str, bytes]]) -> None:
        self.word, self.title, self.size, self.files = secrets.token_urlsafe(18), title, size, files
        super().__init__((here, 0), _Handler)

    @property
    def address(self) -> str:
        return f"http://{self.server_address[0]}:{self.server_port}/{self.word}/"

    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exception(), ConnectionError):  # Quick Look ends its connection early, every time
            super().handle_error(request, client_address)
