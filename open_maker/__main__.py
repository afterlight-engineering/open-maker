"""``open-maker``: start Open Maker and open its page."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import tempfile
import threading
import urllib.request
import webbrowser
from pathlib import Path

from . import __version__, hosted
from .engine.errors import MakerError
from .printers import printer
from .server import API, Maker, Server
from .settings import usual_folder
from .updates import hold, not_its_fault

PORT = 8765


def main() -> int:
    held = hold()
    try:
        return _main()
    except (SystemExit, KeyboardInterrupt):
        not_its_fault()
        raise
    finally:
        if held:
            held.close()


def _main() -> int:
    parser = argparse.ArgumentParser(prog="open-maker", description="AI 3D design on your own computer.")
    parser.add_argument("--port", type=int, default=None, help=f"the port of its address; 0 takes any free one (usually {PORT})")
    parser.add_argument("--no-browser", action="store_true", help="don't open the page")
    parser.add_argument("--designs", type=Path, default=None, help="the folder for your designs (usually the one you chose on the page, or Open Maker in your home folder)")
    parser.add_argument("--settings", type=Path, default=usual_folder(), help="the folder for Open Maker's settings")
    parser.add_argument("--ready-json", action="store_true", help="say where it is as one line of JSON, for a program that starts it")
    parser.add_argument("--stop-with-parent", action="store_true", help="for an app that starts it: read a secret from the first line of standard input, answer only requests that carry it in X-Afterlight-App, and end when standard input closes")
    parser.add_argument("--try", dest="only_try", action="store_true", help="draw something small, say whether it worked, and end")
    parser.add_argument("--version", action="version", version=__version__)
    from . import connect, mcp_server  # for the agents that somebody sits in: Codex, Cursor and others

    connect.arguments(parser)
    given = parser.parse_args()

    if given.only_try:
        return _try()
    if given.do:
        return connect.main(given)
    try:
        maker = Maker(given.designs.expanduser().resolve() if given.designs else None, given.settings.expanduser().resolve())
    except MakerError as exc:  # another one is moving the designs
        raise SystemExit(str(exc)) from None
    secret = sys.stdin.buffer.readline().decode("ascii", "ignore").strip() if given.stop_with_parent else ""
    if given.stop_with_parent and len(secret) < 16:
        raise SystemExit("With --stop-with-parent the first line of standard input has to be a secret of 16 letters or more.")
    server = _listen(given.port, maker, secret)
    if given.no_browser and given.port:
        server.expects_its_page()
    if not hosted.on():
        mcp_server.let_in(server)
        maker.updates.runs()
        maker.updates.tidy_soon()
        # The profiles of a slicer can take a while the first time, and the page needs the chosen printer. So they are read while it opens.
        threading.Thread(target=printer.about, args=(maker.settings,), name="maker-profiles", daemon=True).start()
    for ends in (signal.SIGTERM, signal.SIGBREAK if sys.platform == "win32" else signal.SIGHUP):  # the second one comes when the Terminal's window is closed
        signal.signal(ends, lambda *_: threading.Thread(target=server.shutdown).start())
    if given.stop_with_parent:
        threading.Thread(target=_end_with_parent, args=(server,), daemon=True).start()
    if given.ready_json:
        print(json.dumps({"ready": True, "url": server.way_in(), "version": __version__, "api": API}), flush=True)
    else:
        print(f"\n  Open Maker {__version__} is running at {server.way_in()}\n  Your designs: {maker.designs.folder}\n  Stop it with Ctrl+C.\n", flush=True)
    if not given.no_browser:
        threading.Timer(0.3, webbrowser.open, [server.way_in(once=True)]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    if server.again and given.stop_with_parent:
        print(json.dumps({"again": True}), flush=True)  # the app starts the new version, with a secret of its own
    elif server.again:
        _again(server)
    return 0


def _end_with_parent(server: Server) -> None:
    while os.read(0, 4096):  # not through `sys.stdin`: Python can't end while a thread waits in there
        pass
    server.shutdown()


TRIAL = """from build123d import *

PARAMS = {"side": {"value": 20, "min": 10, "max": 40, "step": 1, "label": "Side"}}


def build(p):
    return fillet(Box(p["side"], p["side"], 8).edges(), 1)
"""


def _try() -> int:
    """Does this version draw and show its page on this computer? The installer asks, before it uses one.

    It works in a folder of its own, away from your designs and settings.
    """

    with tempfile.TemporaryDirectory(prefix="open-maker-") as held:
        server = Server(0, Maker(Path(held).resolve() / "designs", Path(held).resolve() / "settings"))
        server.maker.ours.soon = lambda: None  # whether our own server answers is not what is tried here
        threading.Thread(target=server.serve_forever, daemon=True).start()
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy: it is this computer
        try:
            for path in ("", "api/health"):
                direct.open(urllib.request.Request(server.address + path, headers={"Cookie": server.cookie}), timeout=30).close()
            server.maker.designs.add(server.maker.designs.new("Trial"), server.maker.engine.draw(TRIAL), "Trial")
        except (MakerError, OSError) as exc:
            print(f"{exc} {getattr(exc, 'traceback', None) or ''}", file=sys.stderr)
            return 1
        finally:
            server.shutdown()
            server.server_close()
            server.maker.folder.close()  # Windows deletes no file that somebody holds
    print("It works.")
    return 0


def _again(server: Server) -> None:
    """Start once more at the same address, now with the version that was just installed."""

    where = ["--no-browser", "--port", str(server.server_port), *(["--designs", str(server.maker.designs.folder)] if server.maker.given else []), "--settings", str(server.maker.settings.folder)]
    command = f"{server.maker.updates.home}/open-maker"
    os.execv(command, [command, *where])  # noqa: S606 - the installer's own command


def _listen(port: int | None, maker: Maker, secret: str) -> Server:
    """At its usual port, or at any free one when that is taken and nobody asked for it."""

    try:
        return Server(PORT if port is None else port, maker, secret)
    except OSError:
        if port is not None:
            raise SystemExit(f"Port {port} is taken. Try another one, or --port 0 for any free one.") from None
        return Server(0, maker, secret)


if __name__ == "__main__":
    raise SystemExit(main())
