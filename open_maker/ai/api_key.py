"""Asks Claude directly, with an API key of your own. Anthropic bills your account for it, token by token."""

from __future__ import annotations

import contextlib
import os
import queue
import socket
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any

from .. import hosted
from ..engine.errors import MakerError
from ..plugins import Plugins
from ..settings import Settings
from ..turn import Turn
from . import always, instructions
from .claude_code import _content
from .models import How, from_anthropic

MODEL = "claude-opus-5-6"  # when nobody chose
THINKING = "medium"  # when nobody chose
MAX_TOKENS = 64_000  # of one answer, thinking and a whole program included
MAX_STEPS = 24
AGAIN_AFTER = (1.0, 5.0)  # seconds, when Anthropic was busy
MAX_MESSAGES = 80  # then the conversation begins anew with a summary of where the design stands


class ApiKey:
    id = "api-key"

    def __init__(self, settings: Settings, plugins: Plugins) -> None:
        self.settings, self.plugins = settings, plugins
        # What was said, by design, for as long as Open Maker runs. It is only ever added to: Claude signs its thinking
        # together with everything before it, and refuses a conversation that was changed.
        self._talks: OrderedDict[str, tuple[str, list[dict[str, Any]]]] = OrderedDict()
        self._lock = threading.Lock()

    def own(self) -> str:
        """The one that was typed in the settings."""

        return "" if hosted.on() and not hosted.own_key() else str(self.settings.get("api_key") or "")

    def key(self) -> str | None:
        """The one that was typed in the settings counts before one that the Terminal knows."""

        return (self.own() or os.environ.get("ANTHROPIC_API_KEY") or "").strip() or None

    @property
    def included(self) -> bool:
        """It is ours that answers, and not a key of theirs (hosted.py)."""

        return hosted.on() and not self.own()

    def models(self) -> list[dict[str, Any]]:
        """Which ones this key may use. Anthropic is asked, and it costs nothing."""

        import anthropic

        if not self.key():
            return []
        try:
            found = from_anthropic(anthropic.Anthropic(api_key=self.key(), timeout=15, max_retries=0).models.list(), MODEL)
            if not hosted.on() or not found:
                return found
            if self.included or found[0]["id"]:  # there the first one of the list is the usual one
                found = [one for one in found if one["id"]]
                return [{**found[0], "id": ""}, *found]
            return found
        except (anthropic.APIError, AttributeError):
            return []

    def work(self, turn: Turn, how: How) -> None:
        import anthropic
        import httpx2

        key = self.key() or ""
        if not key.isascii() or not key.isprintable() or " " in key:
            raise MakerError(409, "key_refused", "There is something in this key that no key has, such as a space or “…”. Copy it once more, and only the key.")
        client = anthropic.Anthropic(api_key=key, max_retries=0)  # see _heard
        knows = "" if turn.system_prompt else turn.designs.knows()
        told, own = turn.system_prompt or instructions(self.plugins, knows), always(knows)
        try:
            self._loop(client, told, own, turn, how.model or MODEL, how.thinking or THINKING)
        except (anthropic.APIError, httpx2.TransportError) as exc:
            if turn.stopped:
                return  # then it is no fault that nothing comes any more
            if isinstance(exc, anthropic.APIStatusError):
                raise _why(exc, key, self.included) from exc
            if isinstance(exc, anthropic.APIConnectionError):
                raise MakerError(502, "offline", "The AI could not be reached. Send it again in a minute." if hosted.on() else "Anthropic could not be reached. Are you online?") from exc
            # The library passes the others on as they are, once an answer has begun.
            raise MakerError(502, "broke_off", "The connection to Anthropic broke off in the middle of the answer. Send it again.") from exc

    def _loop(self, client: Any, told: str, own: str, turn: Turn, model: str, thinking: str) -> None:
        with self._lock:
            before, messages = self._talks.pop(turn.design.id, ("", [])) if turn.tools else ("", [])
        told_to = f"{model}\n{told}"  # another model can't go on with this one's thinking
        if before != told_to or len(messages) > MAX_MESSAGES:
            messages = []
        messages.append({"role": "user", "content": _content(turn, whole=not messages)})
        tools = [{"name": tool["name"], "description": tool["description"], "input_schema": tool["input_schema"]} for tool in turn.tools]
        for _step in range(MAX_STEPS):
            ask = partial(
                client.messages.stream,
                model=model,
                max_tokens=MAX_TOKENS if tools else 2048,
                thinking={"type": "adaptive"},
                output_config={"effort": thinking},
                system=beginning(told, own, shared=self.included),
                tools=tools,
                messages=messages,
                cache_control={"type": "ephemeral"},
                extra_headers=turn.tells_whoever_counts("Turn") if self.included else None,
            )
            answer, begun = None, False
            for piece in _heard(ask, turn):
                if isinstance(piece, hosted.Who):
                    turn.answers(*piece)
                elif isinstance(piece, str):
                    turn.text(piece if begun or not turn.said else "\n\n" + piece)
                    begun = True
                else:
                    answer = piece
            if turn.stopped or answer is None:
                return  # half a conversation is not gone on with: the next message tells it everything anew
            if answer.stop_reason == "refusal":
                raise MakerError(422, "declined", f"{_name()} declined to answer this. Try saying it another way.")
            if answer.stop_reason == "max_tokens":
                raise MakerError(502, "cut_off", f"{_name()}'s answer reached its longest length before it was finished, so nothing of it was used. Ask for less at once.")
            messages.append({"role": "assistant", "content": [block.model_dump(exclude_none=True) for block in answer.content]})
            calls = [block for block in answer.content if block.type == "tool_use"]
            if calls:
                messages.append({"role": "user", "content": [_result(block.id, turn.use(block.name, block.input)) for block in calls]})
            if not calls or turn.questions:
                if not tools:
                    return
                with self._lock:
                    self._talks[turn.design.id] = (told_to, messages)
                    while len(self._talks) > 8:
                        self._talks.popitem(last=False)
                return
        raise MakerError(502, "too_many_steps", "It took too many steps and was stopped. Send a message to go on.")


def beginning(told: str, own: str, *, shared: bool) -> Any:
    """What the AI is told before anybody speaks. Where many people use the same key (``shared``), what is the same for all of them is marked, so that it's kept once
    for all. What this person always wants (``own``) comes behind it."""

    if not shared:
        return told
    return [{"type": "text", "text": told.removesuffix(own), "cache_control": {"type": "ephemeral"}}, *([{"type": "text", "text": own}] if own else [])]


def _heard(ask: Callable[[], Any], turn: Turn) -> Iterator[Any]:
    """What Anthropic says to one question, piece by piece, and at the end the whole message. Nothing more once the person has pressed Stop.

    Whoever listens to a line stands still until the next piece comes, and on Windows nobody can wake them. So somebody else listens, and
    here one can always leave. When Anthropic is busy or can't be reached it is asked again twice, as its own library would do, but that
    one doesn't hear Stop while it waits.
    """

    import anthropic

    for pause in (*AGAIN_AFTER, None):
        if turn.stopped:
            return
        came: queue.SimpleQueue[Any] = queue.SimpleQueue()

        def listen(came: queue.SimpleQueue[Any] = came) -> None:
            try:
                with ask() as stream:
                    turn.on_stop(partial(_hang_up, stream))
                    if by := hosted.who(stream.response.headers):
                        came.put(by)
                    for piece in stream.text_stream:
                        if turn.stopped:
                            return
                        came.put(piece)
                    came.put(stream.get_final_message())
            except Exception as exc:  # noqa: BLE001 - raised again where it belongs
                came.put(exc)

        turn.on_stop(partial(came.put, None))
        threading.Thread(target=listen, name="maker-listens", daemon=True).start()
        while not isinstance(found := came.get(), Exception):
            if turn.stopped:
                return
            yield found
            if not isinstance(found, str | hosted.Who):
                return
        if turn.stopped:
            return
        away = isinstance(found, anthropic.APIConnectionError) and not isinstance(found, anthropic.APITimeoutError)
        busy = isinstance(found, anthropic.APIStatusError) and (found.status_code >= 500 or (found.status_code == 429 and _soon(found)))
        if pause is None or not (away or busy):
            raise found
        turn.sleep(pause)


def _name() -> str:
    """On a server it may be one of several."""

    return "The AI" if hosted.on() else "Claude"


def _soon(limit: Any) -> bool:
    """Whether Anthropic says that a limit is over in a few seconds."""

    try:
        return float(limit.response.headers["retry-after"]) <= AGAIN_AFTER[-1]
    except (KeyError, ValueError):
        return False


def _hang_up(stream: Any) -> None:
    """So that Anthropic stops writing, and nobody pays for what nobody reads. On a Mac the one who listens hears it at once, on Windows with the next piece."""

    with contextlib.suppress(KeyError, AttributeError, OSError):  # it is over already
        stream.response.extensions["network_stream"].get_extra_info("socket").shutdown(socket.SHUT_RDWR)


def _why(exc: Any, key: str, included: bool = False) -> MakerError:
    """What Anthropic answered, in words that say what to do. An error in the middle of an answer comes with the status 200, so its kind
    counts first. See https://platform.claude.com/docs/en/api/errors."""

    error = exc.body.get("error") if isinstance(exc.body, dict) else None
    error = error if isinstance(error, dict) else {}
    kind, said = error.get("type"), str(error.get("message") or "")
    details = error.get("details")
    if hosted.on() and kind == "invalid_request_error" and said and "credit balance is too low" not in said:
        return MakerError(422, "refused", (said.replace(key, "…") if key else said)[:600])  # whoever stands before Anthropic says it in a finished sentence
    if included:
        return _why_ours(kind, exc.status_code)
    if kind == "authentication_error" or exc.status_code == 401:
        return MakerError(409, "key_refused", "Anthropic did not accept this key. Check it, or make a new one in their Console.")
    if kind == "billing_error" or exc.status_code == 402 or "credit balance is too low" in said:
        return MakerError(409, "key_empty", "Your account at Anthropic has no credit left. Add some in their Console, under Billing, and send it again.")
    if isinstance(details, dict) and details.get("error_code") == "enforced_spend_limit_reached":
        return MakerError(429, "key_limit", "Your account has reached its spending limit at Anthropic for this month. Their Console says when it goes on.")
    if kind == "rate_limit_error" or exc.status_code == 429:
        return MakerError(429, "key_limit", "Your key has reached a limit at Anthropic. Wait a moment and send it again.")
    if kind == "overloaded_error" or exc.status_code == 529:
        return MakerError(502, "api_busy", "Anthropic has too much to do at the moment. Your key is fine. Send it again in a minute.")
    if kind in ("not_found_error", "permission_error"):
        return MakerError(409, "key_not_for_this", "This key may not use the model that you chose. Choose another one in the settings, under Your AI.")
    if kind in ("api_error", "timeout_error") or exc.status_code >= 500:
        return MakerError(502, "api_failed", "Something went wrong at Anthropic. Your key is fine. Send it again in a minute.")
    says = (said.replace(key, "…") if key else said)[:300]
    return MakerError(502, "api_failed", f"Anthropic didn't take this. It says: {says}" if says else f"Anthropic didn't take this, and gave no reason ({exc.status_code}).")


def _why_ours(kind: Any, status: int) -> MakerError:
    """The same about the AI that is included. The person has no key and no account there, so nothing is said about them."""

    if kind == "rate_limit_error" or status == 429:
        return MakerError(429, "api_busy", "That was a lot at once. Wait a moment and send it again.")
    if kind == "overloaded_error" or status == 529:
        return MakerError(502, "api_busy", "The AI has too much to do at the moment. Send it again in a minute.")
    return MakerError(502, "api_failed", "Open Maker's AI can't answer right now. Send it again in a minute.")


def _result(call: str, answer: Any) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "text", "text": answer.text}]
    if answer.picture:
        content.append({"type": "image", "source": {"type": "base64", "media_type": answer.picture.media_type, "data": answer.picture.data}})
    return {"type": "tool_result", "tool_use_id": call, "content": content, "is_error": answer.failed}
