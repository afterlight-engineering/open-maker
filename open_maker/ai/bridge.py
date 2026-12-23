"""The small program between an agent and Open Maker. The agent starts it, and it passes the agent's tool calls on.

It speaks the Model Context Protocol on its input and output, and hands every message to the Open Maker that is running on
this computer. It holds nothing and decides nothing. The address and the word that opens it come from Open Maker, for one
message only.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    address, word = os.environ["OPEN_MAKER_TOOLS"], os.environ["OPEN_MAKER_WORD"]
    if not address.startswith("http://127.0.0.1:"):
        return 1
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy: it is this computer
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        request = urllib.request.Request(address, data=line, headers={"Content-Type": "application/json", "X-Maker-Word": word}, method="POST")
        try:
            with direct.open(request, timeout=900) as answer:
                said = answer.read()
        except (urllib.error.URLError, OSError):
            try:
                number = json.loads(line).get("id")
            except (ValueError, AttributeError):
                number = None
            if number is None:
                continue
            said = json.dumps({"jsonrpc": "2.0", "id": number, "error": {"code": -32000, "message": "Open Maker is not listening any more."}}).encode()
        if said.strip():
            sys.stdout.buffer.write(said.strip() + b"\n")
            sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
