"""Open Maker on a server, one whole Open Maker for each person. There is no computer of theirs around it then: no folder to look into,
no Terminal, no update to install, and the AI is there from the start. What stands in the environment decides, and without the first
line none of the others counts:

    OPEN_MAKER_HOSTED=1
    ANTHROPIC_API_KEY, ANTHROPIC_BASE_URL   the AI that is included. This key is never shown, never kept and never told to the page
    OPEN_MAKER_OWN_KEY=1                    a person may use a key of their own instead
    OPEN_MAKER_LOOKS_UP=1                   the AI may search the web. Only once whoever stands before it lets Anthropic's own search through and counts it
    OPEN_MAKER_ACCOUNT_OUT=/you             where the word "Account" in the window leads
    OPEN_MAKER_TYPED=/typed                 where the window asks once for what somebody typed before they signed in. It's sent by itself
    OPEN_MAKER_BELOW=/design                the browser sees the page below this address, and whatever stands in front takes it away again
    OPEN_MAKER_COMMIT=0123abc…              the commit that runs, all 40 characters. "Source code of this version" leads there, as section 13 of the licence asks

Whoever stands in front answers the one for what was typed, to a POST, with ``{"data": {"words": "..."}}`` or ``null``, and never twice with the
same words. The page hears of all this in ``/api/health`` (:func:`about`), and of the last one in ``index.html`` (:func:`page`).

Whoever stands before the AI answers ``GET /v1/left`` with ``{"share": 0.6}``: how much of the free use is left. They may offer several models in ``/v1/models``, the
first one is what everybody starts with, each with its ``maker``, ``about`` (a few words in the list) ``good_for`` (a sentence for whoever has chosen it),
``takes`` (so many credits does a design usually take) and ``pot`` (the kind of models it belongs to, as below).
``/v1/left`` may also say it in whole credits: in ``pots`` for each kind of models (``name``, how many are ``left`` and ``of`` how many), in ``over`` for
which models nothing is left, and in ``away`` which ones nobody can use now, each with when it is back or nothing. When nobody can begin any more today, ``full`` says so in a sentence, because that isn't because of this person. Each answer says who gave it
in ``Open-Maker-By``, an id, and ``Open-Maker-Name``. When that isn't the chosen one, ``Open-Maker-Line`` says why, in one sentence that the person reads once in
this design. ``Open-Maker-Kind`` may say what kind of thing it is.

Each question says in ``Open-Maker-Turn`` which message it belongs to, so that whoever counts can let a message come to its end, and in ``Open-Maker-By`` and
``Open-Maker-Kind`` what the last answer in this design has said, so that a change can go to the same one. After a message ``/v1/left`` is asked with its name in
``Open-Maker-Over``, with the same two and with the chosen model in ``Open-Maker-Model``. The answer may say how many ``credits`` the message took, which stands
under it, and in a ``line`` who goes on from here.
Only one message goes on at a time: a second one, for another design, waits for it.

They may also give the page itself (``open_maker/page``), before this one here is awake. Then they write into the first line of ``index.html`` what the page
can't ask yet: ``data-hosted``, ``data-below``, ``data-version`` (any name for this version), ``data-typed`` (the words, as long as they wait),
``data-account`` (as OPEN_MAKER_ACCOUNT_OUT), ``data-page`` (where the page is, such as ``/build``, if each design has an address below it), and
``data-keeps``, an address to which the page posts the look and the theme that somebody chooses, and ``data-kept`` with the last of them. A question that
comes too early they answer with 503 and the code "waking", "full" (with ``place``), "rests" or "failed" (``web/src/lib/awake.ts``), and with
``X-Door-Version`` on ``/api/health`` a page that has grown old loads itself again.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple

from .engine.errors import MakerError

SECONDS = 3.0  # so long may it take to hear what is left
# What needs a computer of one's own. The page has no button for it, and nobody else may ask for it either.
GONE = {
    "/api/folder", "/api/folder/ask", "/api/folder/plan", "/api/folder/use", "/api/folders/show", "/api/roots/ask", "/api/roots/add", "/api/files/folder",
    "/api/update", "/api/updates", "/api/updates/look", "/api/ours", "/api/plugins/install", "/api/plugins/remove", "/api/plugins/allow", "/api/outside",
    "/api/printers/cover", "/api/printer/slicers", "/api/printing", "/api/printing/open", "/api/printing/slice", "/api/printing/status", "/api/printing/plates",
    "/api/printing/filaments", "/api/printing/advice", "/api/printing/download", "/api/printing/review", "/api/check/supports",
    "/api/printing/state", "/api/printing/send", "/api/printing/confirm", "/api/printing/start", "/api/printing/pause", "/api/printing/go-on",
    "/api/printing/stop", "/api/printing/light", "/api/printing/close", "/api/printing/leave",
    "/api/sign-in", "/api/sign-out", "/api/me",
    "/api/installs", "/api/installs/start", "/api/installs/stop", "/api/installs/remove", "/api/installs/sign-in",
    "/api/phone",  # it would open a door into the network of the server
}  # fmt: skip
# What is said in the place of a sentence that speaks of a disk, a drive or the Terminal, by the code of the error.
INSTEAD = {
    "went_wrong": "Something went wrong in Open Maker. Try it again.",
    "not_known": "Your session has expired. Reload the page, and sign in again if that doesn't help.",
    "folder_gone": "Your designs can't be reached right now. Try it again in a moment.",
    "not_saved": "This could not be saved. Your space may be full: remove some deleted designs for good, and try it again.",
    "not_copied": "This could not be duplicated. Your space may be full: remove some deleted designs for good, and try it again.",
    "not_changed": "This could not be changed. Try it again in a moment.",
    "not_fetched": "This isn't here right now. Try it again in a moment.",
    "not_loaded": "The drawing library could not be loaded. Try it again.",
    "holds_another": "This folder has to stay as it is.",
}


def on() -> bool:
    return os.environ.get("OPEN_MAKER_HOSTED") == "1"


def own_key() -> bool:
    return on() and os.environ.get("OPEN_MAKER_OWN_KEY") == "1"


def looks_up() -> bool:
    """Whether an AI can look anything up on the web here at all. Where it can't, the page has no switch for it either (ai/looking_up.py)."""

    return not on() or os.environ.get("OPEN_MAKER_LOOKS_UP") == "1"


def below() -> str:
    """What stands before every address that a browser gets: "/design", or nothing."""

    address = os.environ.get("OPEN_MAKER_BELOW", "").strip("/") if on() else ""
    return f"/{address}" if address else ""


def source(usual: str) -> str:
    """Where the source code of what runs lies. On a server that is a commit, because it runs between two versions, and the branch `web` holds each of them."""

    if not on():
        return usual
    commit = os.environ.get("OPEN_MAKER_COMMIT", "")
    return f"{usual.rpartition('/')[0]}/{commit if re.fullmatch('[0-9a-f]{40}', commit) else 'web'}"


def about(left: dict[str, Any] | None) -> dict[str, Any]:
    """What the page has to know. Nothing at all on somebody's own computer."""

    if not on():
        return {}
    out, typed = os.environ.get("OPEN_MAKER_ACCOUNT_OUT"), os.environ.get("OPEN_MAKER_TYPED")
    return {"hosted": True, "own_key": own_key(), **({"account": {"out": out}} if out else {}), **({"typed": typed} if typed else {}), **({"left": left} if left else {})}


def page(html: bytes) -> bytes:
    """``index.html`` for a browser that sees it below another address: what it loads, where its links lead, and the one word from which
    the page knows it (`web/src/lib/below.ts`)."""

    if not on():
        return html
    text = html.decode("utf-8").replace("Your designs are safe in their folder.", "Your designs are safe.")
    text = re.sub(r'\b(src|href)="/(?!/)', rf'\1="{below()}/', text)
    return text.replace("<html ", f'<html data-below="{below()}" ', 1).encode("utf-8")


def stranger(html: bytes) -> bytes:
    """For a browser that nobody let in. On a computer of one's own the word for it stands in the Terminal."""

    return re.sub(rb"<p>.*</p>", f"<p>{INSTEAD['not_known']}</p>".encode(), html, flags=re.DOTALL) if on() else html


def may_ask(path: str) -> None:
    if on() and path in GONE:
        raise MakerError(404, "not_here", "This is only in the free app, on a computer of your own.")


def says(exc: MakerError) -> str:
    return INSTEAD.get(exc.code, str(exc)) if on() else str(exc)


class Who(NamedTuple):
    """Which model answers, its name, and why it isn't the chosen one, in a sentence. Mostly there is nothing to say about that."""

    by: str
    name: str
    line: str
    kind: str


def who(headers: Mapping[str, str]) -> Who | None:
    by, name, line, kind = (" ".join((headers.get(f"Open-Maker-{one}") or "").split())[:200] for one in ("By", "Name", "Line", "Kind"))
    return Who(by, name, line.replace("'", "’"), kind) if by else None  # a header can't have the apostrophe that we write with


def _is_share(value: Any) -> bool:
    return type(value) in (int, float) and 0 <= value <= 1


def _is_whole(value: Any) -> bool:
    return type(value) is int and value >= 0


class Left:
    """How much of the free use is left, from 0 to 1. ``None`` when nobody has said it. Where there are several kinds of models, also what is left of each."""

    share: float | None = None
    more: dict[str, Any] | None = None
    full = ""  # why nobody can begin now, however much is left for them

    def about(self) -> dict[str, Any] | None:
        return None if self.share is None else {"share": self.share, **(self.more or {}), **({"full": self.full} if self.full else {})}

    def __init__(self, client: Callable[..., Any]) -> None:
        self._client = client

    def ask(self, after: Mapping[str, str] | None = None) -> tuple[str, int]:
        """Refresh this account's balance. After a message, also report what it cost."""

        import anthropic

        try:
            said = self._client(timeout=SECONDS).get("/v1/left", cast_to=dict[str, Any], options={"headers": after} if after else {})
            pots, over = said.get("pots"), said.get("over")
            self.share = float(said["share"]) if _is_share(said["share"]) else None
            plain = isinstance(pots, list) and isinstance(over, list) and all(isinstance(one, str) for one in over) and all(isinstance(one, dict) and isinstance(one.get("name"), str) and _is_whole(one.get("left")) and _is_whole(one.get("of")) for one in pots)
            self.full = " ".join(full.split())[:200] if isinstance(full := said.get("full"), str) else ""
            self.more = {"pots": [{"name": one["name"][:40], "left": one["left"], "of": one["of"]} for one in pots], "over": over} if plain and pots else None
            paid = said.get("paid")
            if self.more and isinstance(paid, list) and all(isinstance(model, str) for model in paid):
                self.more["paid"] = [model for model in paid if model in over]
            away = said.get("away")
            if self.more and isinstance(away, dict) and away:
                self.more["away"] = {str(one)[:80]: " ".join(back.split())[:60] for one, back in list(away.items())[:40] if isinstance(back, str)}
            line, credits_ = said.get("line"), said.get("credits")
            return " ".join(line.split())[:200] if after and isinstance(line, str) else "", int(credits_ or 0) if after and _is_whole(credits_) else 0
        except (anthropic.AnthropicError, AttributeError, KeyError, TypeError, ValueError):
            self.share, self.more, self.full = None, None, ""
            return "", 0
