"""SDCP v3 on a local network. The address always comes from a discovery datagram."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import socket
import threading
import time
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address, IPv4Network
from typing import Any

from wsproto import ConnectionType, WSConnection
from wsproto.events import AcceptConnection, CloseConnection, Ping, RejectConnection, Request, TextMessage
from wsproto.utilities import ProtocolError

from ..engine.errors import MakerError
from ..words import understood

PORT = 3030
CHUNK = 1024 * 1024
LAN = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


@dataclass(frozen=True)
class Device:
    address: str
    board: str
    brand: str
    model: str
    name: str


def _device(packet: bytes, peer: str) -> Device | None:
    try:
        if not any(IPv4Address(peer) in network for network in LAN):
            return None
        reply = understood(packet)
        data = reply["Data"]
        attr = data.get("Attributes", data)
        board, brand, model = attr["MainboardID"], reply["Id"], attr["MachineName"]
        if not all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", s) for s in (board, brand)):
            return None
        version = attr.get("ProtocolVersion")
        if attr.get("MainboardIP", peer) != peer or not isinstance(version, str) or not version.upper().startswith("V3."):
            return None
        if not isinstance(model, str) or not re.fullmatch(r"(?:Elegoo )?Saturn 4 Ultra(?: (?:12|16)K)?", model, re.I):
            return None
        name = attr.get("Name")
        return Device(peer, board, brand, model, name if isinstance(name, str) and name.isprintable() and 0 < len(name) <= 80 else model)
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def discover() -> list[Device]:
    found: dict[str, Device] = {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            udp.sendto(b"M99999", ("255.255.255.255", 3000))
            until = time.monotonic() + 2
            for _ in range(256):
                left = until - time.monotonic()
                if left <= 0 or len(found) >= 32:
                    break
                udp.settimeout(left)
                try:
                    packet, (peer, _) = udp.recvfrom(65535)
                except TimeoutError:
                    break
                if len(packet) <= 16384 and (device := _device(packet, peer)):
                    found[device.board] = device
    except OSError:
        raise MakerError(503, "discovery_failed", "Check the local network and allow Open Maker to find printers.") from None
    return list(found.values())


def _remaining(until: float) -> float:
    left = until - time.monotonic()
    if left <= 0:
        raise TimeoutError
    return left


def command(device: Device, cmd: int, args: dict[str, Any] | None = None, *, until: float | None = None) -> dict[str, Any]:
    """One connection, one command. A status or attributes push is distinct from an acknowledgement."""
    deadline = min(time.monotonic() + 10, until) if until is not None else time.monotonic() + 10
    request = secrets.token_hex(8)
    body = {"Cmd": cmd, "Data": args or {}, "RequestID": request, "MainboardID": device.board, "From": 0,
            "TimeStamp": int(time.time())}
    message = json.dumps({"Id": device.brand, "Data": body, "Topic": f"sdcp/request/{device.board}"})
    ws = WSConnection(ConnectionType.CLIENT)
    try:
        with socket.create_connection((device.address, PORT), timeout=_remaining(deadline)) as sock:
            sock.sendall(ws.send(Request(host=f"{device.address}:{PORT}", target="/websocket")))
            fragments: list[str] = []
            remaining = 256 * 1024
            while remaining > 0:
                sock.settimeout(_remaining(deadline))
                chunk = sock.recv(min(16384, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                ws.receive_data(chunk)
                for event in ws.events():
                    if isinstance(event, AcceptConnection):
                        sock.sendall(ws.send(TextMessage(data=message)))
                    elif isinstance(event, Ping):
                        sock.sendall(ws.send(event.response()))
                    elif isinstance(event, (CloseConnection, RejectConnection)):
                        raise ValueError
                    elif isinstance(event, TextMessage):
                        fragments.append(event.data)
                        if not event.message_finished:
                            continue
                        packet = understood("".join(fragments))
                        fragments.clear()
                        if not isinstance(packet, dict):
                            raise ValueError
                        if packet.get("MainboardID", device.board) != device.board:
                            continue
                        topic = packet.get("Topic")
                        key = {0: "Status", 1: "Attributes"}.get(cmd)
                        if key and topic == f"sdcp/{key.lower()}/{device.board}":
                            value = packet.get(key)
                            if isinstance(value, dict) and value.get("MainboardID", device.board) == device.board:
                                return value
                        if topic != f"sdcp/response/{device.board}":
                            continue
                        data = packet.get("Data")
                        if (not isinstance(data, dict) or data.get("RequestID") != request
                                or type(data.get("Cmd")) is not int or data["Cmd"] != cmd
                                or data.get("MainboardID", device.board) != device.board):
                            continue
                        result = data.get("Data")
                        if not isinstance(result, dict) or type(result.get("Ack")) is not int:
                            raise ValueError
                        if result["Ack"] != 0:
                            raise MakerError(409, "saturn_refused", f"The Saturn refused the command (code {result['Ack']}). Check its screen.")
                        if not key:
                            return result
    except MakerError:
        raise
    except (OSError, ProtocolError, ValueError):
        pass
    raise MakerError(503, "printer_unseen", "Check the Saturn and its network connection before trying again.")


def upload(device: Device, content: bytes, cancelled: threading.Event) -> str:
    """A single transfer ID and whole-file checksum for every 1 MiB part. Never retry a POST."""
    transfer = secrets.token_hex(16)
    name = f"maker-{transfer}.goo"
    fields = {"S-File-MD5": hashlib.md5(content, usedforsecurity=False).hexdigest(), "Check": "1",
              "Uuid": transfer, "TotalSize": str(len(content))}
    for offset in range(0, len(content), CHUNK):
        if cancelled.is_set():
            raise MakerError(409, "old_print", "This plate changed during the upload.")
        boundary = secrets.token_hex(24)
        fields["Offset"] = str(offset)
        prefix = f'--{boundary}\r\nContent-Disposition: form-data; name='
        header = "".join(f'{prefix}"{key}"\r\n\r\n{value}\r\n' for key, value in fields.items())
        header += f'{prefix}"File"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
        body = header.encode() + content[offset:offset + CHUNK] + f"\r\n--{boundary}--\r\n".encode()
        client = HTTPConnection(device.address, PORT, timeout=10)
        try:
            client.request("POST", "/uploadFile/upload", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
            reply = client.getresponse()
            raw = reply.read(16385)
            if reply.status != 200 or len(raw) > 16384:
                raise ValueError
            answer = understood(raw)
            if not isinstance(answer, dict) or answer.get("success") is not True or answer.get("code") != "000000":
                raise ValueError
        except (OSError, HTTPException, ValueError, OverflowError):
            raise MakerError(503, "saturn_upload", "The Saturn did not confirm the upload. Check the printer before sending again.") from None
        finally:
            client.close()
    return name
