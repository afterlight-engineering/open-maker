"""Asks an AI over its OpenAI-compatible API: the base URL, the API key, and the model you choose.

Many makers speak this one standard, so this one way reaches many of them — and also programs on your own computer like Ollama or LM Studio, which
often need no key at all. It asks for chat completions and reads the list of models. It doesn't search the web: that tool belongs to Anthropic
(:mod:`.looking_up`), and none of these makers agrees on how their own one looks. Whatever the AI answers comes to the page piece by piece,
and Stop answers right away. The whole story travels with every message, as with an agent (``agent.py``): no conversation is kept.

OpenAI itself is no good place for it. Its models take tools this way only while they don't think, and the newest ones not at all: they want its newer
Responses API (https://developers.openai.com/api/docs/guides/migrate-to-responses). So nobody is sent there who didn't write its base URL.
"""

from __future__ import annotations

import contextlib
import os
import queue
import re
import socket
import threading
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..spot import Picture
from ..turn import Turn
from ..words import understood
from . import instructions
from .looking_up import leads_out
from .models import How, from_openai

AT_OPENAI = "https://api.openai.com/v1"  # where OpenAI itself answers, and where a key of the Terminal belongs that stands there alone
# As every program reads it the same way. So nobody's name and password stand in it, which would count before the key and be shown on the page, and nothing
# behind a question mark, where the rest of the address would be lost.
ADDRESS = re.compile(r"https?://(?:[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?|\[[0-9A-Fa-f:.]+\])(?::([0-9]{1,5}))?(?:/[A-Za-z0-9._~%+=,:-]*)*")
MAX_STEPS = 24
AGAIN_AFTER = (1.0, 5.0)  # seconds, when the AI was busy or nobody reached it
ABOUT_PICTURES = re.compile(r"image|picture|vision|multi.?modal|mmproj", re.IGNORECASE)
# The facts that stand in its answer when a model takes tools only over the newer API: where else to ask, or a word about thinking, of which we said none.
NEWER = re.compile(r"""v1/responses|responses api|["']param["']:\s*["']reasoning_effort["']""", re.IGNORECASE)
UNSEEN = "The AI didn't take the pictures, so it goes on without them"
NOT_SEEN = "(There is a picture here that you can't see. Go by the sizes and by `check`. If the person sent it, tell them that you can't see it.)"
LIST_SECONDS = 15.0  # so long may it take to say which models there are
SILENCE = 300.0  # seconds without a word. A program on this computer may read the question for minutes before it begins
MAX_ANSWER = 4_000_000  # at most so many characters taken from an address: nothing longer is an answer that can be kept here
MAX_CALLS = 100  # tools that it asks for at once


class _Again(Exception):
    """This answer didn't go through now, but might later: the same question goes out once more after a pause."""

    def __init__(self, why: MakerError) -> None:
        super().__init__(str(why))
        self.why = why


class _NoPictures(_Again):
    """Perhaps it was the pictures: the same question goes out once more without them, at once."""


class _Ended(NamedTuple):
    """One whole answer: why it stopped, what it said, and the tools it asked for."""

    finish: str
    text: str
    calls: list[dict[str, Any]]


class _Where(NamedTuple):
    """A base URL and its API key. A message stays with those that it began with, whatever somebody types in the settings meanwhile."""

    base: str
    key: str | None

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def __str__(self) -> str:
        return "OpenAI" if self.at_openai else "The OpenAI-compatible API"

    @property
    def at_openai(self) -> bool:
        """Also where it answers for one part of the world, like eu.api.openai.com."""

        return f".{urlsplit(self.base).hostname}".endswith(".api.openai.com")


class OpenAI:
    id = "openai"
    looks_up = False  # nobody among these makers lets us search the web the way Open Maker asks for it

    def __init__(self, settings: Settings, plugins: Plugins) -> None:
        self.settings, self.plugins = settings, plugins

    def base(self) -> str:
        """Where it answers, or nothing while nobody said so. What was typed in the settings counts before what the Terminal knows."""

        return _address(self.settings.get("openai_base")) or _address(os.environ.get("OPENAI_BASE_URL"))

    def moves(self, to: str) -> None:
        """To another address, or to none. What belongs to the server before doesn't go along: its key above all, and its models."""

        if to and not _address(to):
            raise MakerError(422, "bad_setting", "This is not a base URL that can be saved. It has to begin with http:// or https://, like http://127.0.0.1:11434/v1, without a name, a password or a question mark in it.")
        _not_in_the_open(to := _address(to))
        stays = to and _server(to) == _server(self.base())
        others = {name: {id_: one for id_, one in (self.settings.get(name) or {}).items() if id_ != self.id} for name in ("ai_models", "models")}
        self.settings.set(openai_base=to or None, **({} if stays else {"openai_key": None, **others}))

    def takes(self, key: str) -> None:
        """A key is for the address that the person sees above it. That is kept with it, because what the Terminal knows may be another one tomorrow."""

        if key and not self.base():
            raise MakerError(422, "bad_setting", "An API key is kept for its base URL only. Write that one, too.")
        self.settings.set(openai_key=key or None, **({"openai_base": self.base()} if key else {}))

    def key(self) -> str | None:
        """The kept key, or the one that the Terminal knows. That one is for the address that the Terminal names, and for OpenAI
        when it names none. No other address hears of it, and alone it chooses none."""

        base, named = self.base(), os.environ.get("OPENAI_BASE_URL", "").strip()
        if _address(self.settings.get("openai_base")) and (kept := str(self.settings.get("openai_key") or "").strip()):
            return kept
        if not base or _server(base) != _server(_address(named) if named else AT_OPENAI):
            return None
        return os.environ.get("OPENAI_API_KEY", "").strip() or None

    def ready(self) -> bool:
        """It has an address. Whether that one wants a key it says itself: a program on this computer often needs none."""

        return bool(self.base())

    def models(self, turn: Turn | None = None) -> list[dict[str, Any]]:
        """Which ones this address lists. Asking costs nothing. ``turn``: the message that waits for it, and hears Stop."""

        if not self.ready():
            return []
        try:
            says = self._get(_Where(self.base(), self.key()), "/models", turn)
        except Exception:  # noqa: BLE001 - another maker's address, and whatever it answers
            return []
        rows = says.get("data") if isinstance(says, dict) else []
        return from_openai(rows if isinstance(rows, list) else [])

    def work(self, turn: Turn, how: How) -> None:
        import httpx2

        where = _Where(self.base(), self.key())
        _not_in_the_open(where.base)
        key = where.key or ""
        if not key.isascii() or not key.isprintable() or " " in key:
            raise MakerError(409, "key_refused", "There is something in this API key that no key has, such as a space or “…”. Copy it once more, and only the key.")
        knows = "" if turn.system_prompt else turn.designs.knows()
        told = turn.system_prompt or instructions(self.plugins, knows)
        messages: list[dict[str, Any]] = [{"role": "system", "content": told}, _user(turn)]
        try:
            self._steps(where, turn, how.model or self._usual(turn), messages)
        except httpx2.RequestError as exc:
            if turn.stopped:
                return  # then it is no fault that nothing comes any more
            if isinstance(exc, httpx2.DecodingError):
                raise _not_understood() from exc
            if isinstance(exc, httpx2.ReadTimeout):
                raise MakerError(502, "silent", f"{where} said nothing for {SILENCE / 60:.0f} minutes, so Open Maker stopped waiting. Send it again, or choose a faster model.") from exc
            if turn.said or any(one["status"] != "now" for one in turn.lines):
                raise MakerError(502, "broke_off", f"{where} broke off in the middle of the answer. Send it again.") from exc
            raise MakerError(502, "offline", f"{where} could not be reached. Is the base URL right, with its port, and are you online?") from exc

    # Asking

    def _steps(self, where: _Where, turn: Turn, model: str, messages: list[dict[str, Any]]) -> None:
        """The question, then each tool it asked for, until it has said what it wanted — the same way as with a key at Anthropic (``api_key.py``)."""

        if not model and not turn.stopped:
            raise MakerError(409, "no_model", f"{where} didn't say which models it has. Check the base URL in the settings, under Your AI, and look again.")
        tools = [
            {"type": "function", "function": {"name": tool["name"], "description": tool["description"], "parameters": tool["input_schema"]}} for tool in turn.tools
        ]  # fmt: skip
        for _step in range(MAX_STEPS):
            if turn.stopped:
                return
            try:
                answer = self._answer(where, turn, model, messages, tools)
            except _NoPictures:
                messages = [_in_words(one) for one in messages]
                if all(line["says"] != UNSEEN for line in turn.lines):
                    turn.line(UNSEEN, "done")
                answer = self._answer(where, turn, model, messages, tools)
            if turn.stopped:
                return
            if answer.finish == "length":
                raise MakerError(502, "cut_off", f"{where}'s answer reached its longest length before it was finished, so nothing of it was used. Ask for less at once.")
            if answer.calls and tools:
                messages.append({"role": "assistant", "content": answer.text, "tool_calls": answer.calls})
                shown: list[dict[str, Any]] = []
                for call in answer.calls:
                    back = turn.use(call["function"]["name"], self._given(call["function"]["arguments"]))
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": back.text})
                    if back.picture:
                        shown += _shown(f"(This picture came back from `{call['function']['name']}`, and not from the person.)", back.picture)
                if shown:  # behind all the results: a tool can only answer in words here, and nothing may stand between two of them
                    messages.append({"role": "user", "content": shown})
                if not turn.questions:
                    continue
            return  # it said what it wanted, or asked the person something, and the message is over
        raise MakerError(502, "too_many_steps", "It took too many steps and was stopped. Send a message to go on.")

    def _answer(self, where: _Where, turn: Turn, model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> _Ended:
        """One question; its pieces come to the page as they arrive. Away or busy, it is asked again twice after a pause.

        The answer is heard by somebody else, so that Stop always finds someone to leave.
        """

        import httpx2

        def refused(status: int, said: Any) -> MakerError | _Again:
            if NEWER.search(said.decode("utf-8", "replace") if isinstance(said, bytes) else str(said)):
                return _too_new(where)  # with or without the pictures
            says = _says(said)
            why = _refused(status, says, str(where), where.key or "")
            if not _without_sight(status, says) or not any(_has_pictures(one) for one in messages):
                return why
            return _NoPictures(why.why if isinstance(why, _Again) else why)

        for pause in (*AGAIN_AFTER, None):
            if turn.stopped:
                return _Ended("", "", [])
            came: queue.SimpleQueue[Any] = queue.SimpleQueue()

            def listen(came: queue.SimpleQueue[Any] = came) -> None:
                try:
                    with httpx2.Client(timeout=httpx2.Timeout(10.0, read=SILENCE)) as client, client.stream(
                        "POST", f"{where.base}/chat/completions", json=_ask(model, messages, tools), headers=where.headers, extensions=_connected(turn.on_stop)
                    ) as answer:
                        if answer.status_code != 200:
                            raise refused(answer.status_code, next(answer.iter_bytes(MAX_ANSWER), b""))  # its beginning only: the reason fits before the cap
                        _listen(answer.iter_lines(), turn, came, refused)
                        came.put(_STOP)
                except Exception as exc:  # noqa: BLE001 - raised again where it belongs
                    came.put(exc)

            turn.on_stop(partial(came.put, None))
            threading.Thread(target=listen, name="maker-listens", daemon=True).start()
            answer, streamed, again = _Ended("", "", []), False, None
            while True:
                found = came.get()
                if found is None:
                    return answer  # the person pressed Stop
                if found is _STOP:
                    return answer  # the whole answer is here
                if isinstance(found, str):
                    turn.text(found if streamed or not turn.said else "\n\n" + found)
                    streamed = True
                    continue
                if isinstance(found, BaseException):
                    if turn.stopped:
                        return answer
                    if isinstance(found, _NoPictures) and not streamed:
                        raise found
                    if isinstance(found, _Again) and not streamed:
                        if pause is not None:  # nothing of it reached the page, so the same question can go out again
                            again = found
                            break
                        raise found.why from found
                    raise found.why if isinstance(found, _Again) else found
                answer = _Ended(*found)
            if again is not None:
                turn.sleep(pause)
        raise AssertionError("the last try always ends the loop")

    def _get(self, where: _Where, path: str, turn: Turn | None) -> Any:
        """One question that needs no AI, like the list of models. Read up to its cap at most: no list grows over it either.

        Somebody else asks. A server that sends one letter at a time would hold up the page, and each of its letters comes in time."""

        import httpx2

        came: queue.SimpleQueue[Any] = queue.SimpleQueue()
        lines: list[Callable[[], None]] = []

        def ask() -> None:
            try:
                _not_in_the_open(where.base)
                with httpx2.Client(timeout=LIST_SECONDS) as client, client.stream(
                    "GET", f"{where.base}{path}", headers=where.headers, extensions=_connected(lines.append)
                ) as answer:
                    answer.raise_for_status()
                    came.put(next(answer.iter_bytes(MAX_ANSWER), b""))  # unpacked, and no more of it than that
            except Exception as exc:  # noqa: BLE001 - raised again where it belongs
                came.put(exc)

        if turn:
            turn.on_stop(partial(came.put, b""))
        threading.Thread(target=ask, name="maker-asks", daemon=True).start()
        try:
            found = came.get(timeout=LIST_SECONDS)
        finally:
            for hang_up in lines:
                hang_up()
        if isinstance(found, Exception):
            raise found
        return understood(found.decode("utf-8", "replace"))

    def _usual(self, turn: Turn) -> str:
        """The one that answers when nobody chose: the first its own list has. It is asked for that list when nothing was kept yet,
        and what it answers then is kept right away, so the page can show the choice without waiting for the next look."""

        kept = (self.settings.get("models") or {}).get(self.id) or []
        if usual := next((one["id"] for one in kept if isinstance(one, dict) and one.get("id")), ""):
            return usual
        found = self.models(turn)
        if found:
            self.settings.set(models={**(self.settings.get("models") or {}), self.id: found})
        return next((one["id"] for one in found if one["id"]), "")

    @staticmethod
    def _given(says: str) -> Any:
        """What it gave to a tool. What no address makes sense of goes to the tool as one plain note, and the tool says what is wrong."""

        try:
            return understood(says) if says else {}
        except ValueError:
            return {"note": says}


def _address(says: Any) -> str:
    """As it is asked, or nothing when it is none."""

    says = str(says or "").strip().rstrip("/")
    return says if (found := ADDRESS.fullmatch(says)) and int(found[1] or 0) < 65536 else ""


def _not_in_the_open(address: str) -> None:
    """A name counts by what it stands for here and now: the computer in the next room may have one that looks like any other."""

    if address.startswith("http://") and leads_out(address):
        raise MakerError(422, "bad_setting", "With http:// anybody on the way could read your API key and what you write. So that is only for this computer and your own network. Begin this base URL with https://.")


def _server(address: str) -> tuple[str, str | None, int | None]:
    """Who hears what is sent there. Another port is another program, and may be somebody else's."""

    at = urlsplit(address)
    return at.scheme, at.hostname, at.port or {"http": 80, "https": 443}.get(at.scheme)


_STOP = object()  # the listener's letter that the answer is over


def understands(says: str) -> Any:
    """One piece of the stream. A line that some address wrote badly walks by unused, instead of ending a good answer."""

    try:
        return understood(says)
    except ValueError:
        return None


def _ask(model: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
    """The question as its makers write it. How long an answer may be is left to the address itself: nobody else's limits belong here."""

    return {"model": model, "messages": messages, "stream": True, **({"tools": tools} if tools else {})}


def _user(turn: Turn) -> dict[str, Any]:
    """What the person says, with the place of the design and its pictures, in the shape this API knows."""

    if not turn.tools:
        return {"role": "user", "content": turn.message}
    parts: list[dict[str, Any]] = []
    if context := turn.context(whole=True):
        parts.append({"type": "text", "text": context})
    for says, picture in turn.pictures():
        parts += _shown(says, picture)
    parts.append({"type": "text", "text": turn.message})
    message = {"role": "user", "content": parts}
    return message if _has_pictures(message) else _in_words(message)  # some take nothing but plain words there


def _shown(says: str, picture: Picture) -> list[dict[str, Any]]:
    return [{"type": "text", "text": says}, {"type": "image_url", "image_url": {"url": f"data:{picture.media_type};base64,{picture.data}"}}]


def _has_pictures(message: dict[str, Any]) -> bool:
    return isinstance(message["content"], list) and any("image_url" in part for part in message["content"])


def _in_words(message: dict[str, Any]) -> dict[str, Any]:
    """The same message for a model that can't see."""

    if not isinstance(message["content"], list):
        return message
    return {**message, "content": "\n\n".join(part.get("text", NOT_SEEN) for part in message["content"])}


def _without_sight(status: int, says: str) -> bool:
    """Whether it may take the question without its pictures. Everybody says that in other words, and some only say that the question is wrong. What is
    about the key, the credit or a limit is not meant."""

    return 400 <= status < 500 and status not in (401, 402, 403, 408, 429) or status >= 500 and bool(ABOUT_PICTURES.search(says))


def _listen(lines: Iterator[str], turn: Turn, came: queue.SimpleQueue[Any], refused: Callable[[int, Any], MakerError | _Again]) -> None:
    """The pieces of one answer, until the end. What it says goes to the page at once; what it wants to use is collected."""

    text, calls, finish, took, over = "", {}, "", 0, False  # ``took``: only what is kept counts. Many send their thinking along, and that may be long
    for line in lines:
        if turn.stopped:
            came.put(None)
            return
        if not line.startswith("data:"):
            continue
        says = line[5:].strip()
        if says == "[DONE]":
            over = True
            break
        piece = understands(says)
        if not isinstance(piece, dict):
            continue
        if message := piece.get("error"):  # some addresses say their grief in the middle of a 200
            raise refused(500, message)
        for choice in _rows(piece.get("choices")):
            if not isinstance(choice, dict):
                continue
            if says := choice.get("finish_reason"):
                finish = str(says)
            delta = choice.get("delta")
            if not isinstance(delta, dict):
                continue
            if isinstance(says := delta.get("content"), str) and says:
                text += says
                took += len(says)
                came.put(says)
            for given in _rows(delta.get("tool_calls")):
                if not isinstance(given, dict):
                    continue
                where = given.get("index")
                one = calls.setdefault(int(where) if isinstance(where, int) else len(calls), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                one["id"] = str(given.get("id") or one["id"])
                for name in ("name", "arguments"):
                    if isinstance(part := given.get("function"), dict) and isinstance(part.get(name), str):
                        one["function"][name] += part[name]
                        took += len(part[name])
        if took > MAX_ANSWER or len(calls) > MAX_CALLS:
            raise MakerError(502, "too_much", "That answer grew bigger than Open Maker can keep here. Ask for less at once.")
    if not finish and not over:  # the line just ended. Half a program must not be drawn as if it were whole
        raise MakerError(502, "broke_off", "The connection to the AI broke off in the middle of the answer. Send it again.") if text or calls else _not_understood()
    came.put((finish, text, [one for _, one in sorted(calls.items()) if one["id"] or one["function"]["name"]]))


def _rows(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _not_understood() -> MakerError:
    return MakerError(502, "not_understood", "What came back from this base URL is no answer of an AI. Is it right? Many end with /v1. You find it in the settings, under Your AI.")


def _too_new(where: _Where) -> MakerError:
    """At OpenAI the page says the same below the base URL (``YourAI.tsx``). Elsewhere it may be a model of somebody else."""

    needs = "OpenAI's current models need" if where.at_openai else "This model needs"
    return MakerError(409, "too_new", f"{needs} a newer API that Open Maker doesn't support yet. {'' if where.at_openai else 'Choose another one. '}Use Codex for OpenAI models.")


def _refused(status: int, says: str, name: str, key: str) -> MakerError | _Again:
    """What it answered, in words that say what to do. The key never stands in them."""

    says = (says.replace(key, "…") if key and key in says else says)[:300]
    plain = says.lower()
    if "insufficient_quota" in plain or "credit" in plain or "billing" in plain:
        return MakerError(409, "key_empty", f"{name} says that your account has no credit left. Add some there, and send it again.")
    if status in (401, 403):
        return MakerError(409, "key_refused", f"{name} didn't accept this API key. Check it, or type it in again under Your AI. It says: {says}" if says else f"{name} didn't accept this API key. Check it, or type it in again under Your AI.")
    if status == 404:
        return MakerError(409, "key_not_for_this", f"{name} has no model by this name, or doesn't let this API key use it. Choose another one in the settings, under Your AI.")
    if status == 429:
        return MakerError(429, "key_limit", f"{name} says that this API key has reached a limit. Wait a moment and send it again.")
    if status >= 500:
        return _Again(MakerError(502, "api_busy", f"{name} has too much to do at the moment, or something went wrong there. " + (f"It says: {says}" if says else "Send it again in a minute.")))
    return MakerError(502, "api_failed", f"{name} didn't take this. It says: {says}" if says else f"{name} didn't take this, and gave no reason ({status}).")


def _says(said: Any) -> str:
    """Its reason, out of whatever shape it came in."""

    if isinstance(said, bytes):
        try:
            said = understood(said)
        except ValueError:
            return said.decode("utf-8", "replace").strip()
    if isinstance(said, dict):
        for part in (said.get("error"), said):
            if isinstance(part, dict):
                for name in ("message", "reason", "detail"):
                    if isinstance(part.get(name), str):
                        return part[name]
            elif isinstance(part, str) and part:
                return part
        return ""  # junk of no use to anybody: better no reason than a heap of braces
    return str(said or "")


def _connected(do: Callable[[Callable[[], None]], Any]) -> dict[str, Any]:
    """``do`` gets what hangs up, as soon as there is a line. That is long before the first word: a program on this computer may read the question for minutes."""

    return {"trace": lambda what, told: do(partial(_hang_up, told["return_value"])) if what.endswith((".connect_tcp.complete", ".start_tls.complete")) else None}


def _hang_up(line: Any) -> None:
    """So that the AI stops writing, and nobody waits for or pays for what nobody reads. As with a key at Anthropic (``api_key.py``)."""

    with contextlib.suppress(AttributeError, OSError):  # it is over already
        line.get_extra_info("socket").shutdown(socket.SHUT_RDWR)
