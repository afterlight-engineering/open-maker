"""Asks Claude directly, with an API key of your own. Anthropic bills your account for it, token by token.

It may search the web with Anthropic's own tool (:mod:`looking_up`). The search runs on their side, and what it brings back comes in the
same answer. It opens no page, and no website hears of this computer. Not every account and every server lets that tool through. Then the
message goes on without it, and the AI knows that it can't search.
"""

from __future__ import annotations

import contextlib
import os
import queue
import re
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
from . import advice_account, advice_changed, always, instructions, looking_up
from .claude_code import _content
from .models import How, from_anthropic

MODEL = "claude-opus-5-6"  # when nobody chose
THINKING = "medium"  # when nobody chose
MAX_TOKENS = 64_000  # of one answer, thinking and a whole program included
MAX_STEPS = 24
AGAIN_AFTER = (1.0, 5.0)  # seconds, when Anthropic was busy
MAX_MESSAGES = 80  # then the conversation begins anew with a summary of where the design stands
# Their first one: it only searches. The later ones also run programs on their side, which nobody here needs. Whoever stands before Anthropic lets through exactly this.
# Anthropic counts to five over all the answers to one message, as long as nothing but the results of our tools goes back in between. So it is the same number each time:
# a smaller one would count what was searched twice. See https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool#max-uses
MOST = 5
SEARCHES = {"type": "web_search_20250305", "name": "web_search", "max_uses": MOST}
ABOUT_THE_TOOL = re.compile(r"web.?search|\btools?\b", re.IGNORECASE)
OLD_SEARCHES = "web_search_tool_result"  # what an earlier one brought back, as it stands in the conversation
NOT_THE_WEB = (401, 402, 429)  # the key, the money and a limit. Whatever else is refused may be the web


class ApiKey:
    id = "api-key"

    def __init__(self, settings: Settings, plugins: Plugins) -> None:
        self.settings, self.plugins = settings, plugins
        # What was said, by design, for as long as Open Maker runs. It is only ever added to: Claude signs its thinking
        # together with everything before it, and refuses a conversation that was changed.
        self._talks: OrderedDict[str, tuple[str, list[dict[str, Any]]]] = OrderedDict()
        self._lock = threading.Lock()
        self._refused: set[tuple[str, str]] = set()  # the keys and models with which nobody let it search, for as long as Open Maker runs
        self._searching: set[_Web] = set()  # the messages that may use the web right now

    @property
    def looks_up(self) -> bool:
        return (self.key() or "", (self.settings.get("ai_models") or {}).get(self.id) or MODEL) not in self._refused

    def end_searches(self) -> None:
        """Somebody has switched the web off. Once it is on again, all of them are tried anew."""

        self._refused.clear()
        for web in list(self._searching):
            web.switch_off()

    def own(self) -> str:
        """The one that was typed in the settings."""

        return "" if hosted.on() and not hosted.own_key() else str(self.settings.get("api_key") or "")

    def key(self) -> str | None:
        """The one that was typed in the settings counts before one that the Terminal knows."""

        return (self.own() or os.environ.get("ANTHROPIC_API_KEY") or "").strip() or None

    @property
    def included(self) -> bool:
        """It is ours that answers, and not a key of theirs (hosted.py, and `ours_ai.py` on somebody's own computer)."""

        return hosted.on() and not self.own()

    def client(self, **how: Any) -> Any:
        import anthropic

        return anthropic.Anthropic(api_key=self.key() or "", max_retries=0, **how)

    def models(self) -> list[dict[str, Any]]:
        """Which ones this key may use. Anthropic is asked, and it costs nothing."""

        import anthropic

        if not self.key():
            return []
        try:
            found = from_anthropic(self.client(timeout=15).models.list(), MODEL)
            if not (hosted.on() or self.included) or not found:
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
        if turn.advice_account is not None and turn.advice_account != advice_account(key):
            raise advice_changed()
        if not key.isascii() or not key.isprintable() or " " in key:
            raise MakerError(409, "key_refused", "There is something in this key that no key has, such as a space or “…”. Copy it once more, and only the key.")
        client = self.client()  # see _heard
        knows = "" if turn.system_prompt else turn.designs.knows()
        told, own = turn.system_prompt or instructions(self.plugins, knows), always(knows)  # one for the whole turn, even if a plugin is installed meanwhile
        model, thinking = how.model or MODEL, how.thinking or THINKING
        cant = looking_up.why_not(turn, self.settings, able=self.looks_up and (key, model) not in self._refused) or looking_up.ask_first(turn, knows)
        if turn.stopped:
            return
        try:
            self._as_far_as_it_may(partial(self._loop, client, told, own, turn, model, thinking), turn, (key, model), cant)
        except (anthropic.APIError, httpx2.TransportError) as exc:
            if turn.stopped:
                return  # then it is no fault that nothing comes any more
            if isinstance(exc, anthropic.APIStatusError):
                raise _why(exc, key, self.included) from exc
            if isinstance(exc, anthropic.APIConnectionError):
                raise MakerError(502, "offline", "The AI could not be reached. Send it again in a minute." if hosted.on() else f"{'Open Maker' if self.included else 'Anthropic'} could not be reached. Are you online?") from exc
            # The library passes the others on as they are, once an answer has begun.
            raise MakerError(502, "broke_off", f"The connection to {'the AI' if self.included else 'Anthropic'} broke off in the middle of the answer. Send it again.") from exc

    def _name(self) -> str:
        """Ours may be one of several."""

        return "The AI" if hosted.on() or self.included else "Claude"

    def _as_far_as_it_may(self, go: Callable[[str], None], turn: Turn, who: tuple[str, str], cant: str, anew: bool = False) -> None:
        """With the web, and once more without it when somebody refuses that. ``anew``: what earlier searches brought was refused, and is left out."""

        import anthropic

        try:
            return go(cant)
        except anthropic.APIStatusError as exc:
            status, says = exc.status_code, str(exc)
            refused = (400 <= status < 500 and status not in NOT_THE_WEB and "credit balance" not in says) or status == 501
            if cant or not refused or turn.stopped or turn.said or turn.made or any(line["status"] != "now" for line in turn.lines):
                raise
        if OLD_SEARCHES in says and not anew:
            return self._as_far_as_it_may(go, turn, who, cant, anew=True)  # the conversation is forgotten already, so this one begins without them
        go(looking_up.CANT)
        if status in (403, 404, 405, 501) or ABOUT_THE_TOOL.search(says):  # and not because of something else that a new conversation has mended
            self._refused.add(who)

    def _loop(self, client: Any, told: str, own: str, turn: Turn, model: str, thinking: str, cant: str) -> None:
        """``cant``: why it can't search the web."""

        web = None if cant else _Web(turn)
        if web is None:
            return self._steps(client, told, own, turn, model, thinking, cant, None)
        self._searching.add(web)
        try:
            self._steps(client, told, own, turn, model, thinking, cant, web)
        finally:
            self._searching.discard(web)
            web.over()

    def _steps(self, client: Any, told: str, own: str, turn: Turn, model: str, thinking: str, cant: str, web: _Web | None) -> None:
        with self._lock:
            before, messages = self._talks.pop(turn.design.id, ("", [])) if turn.tools else ("", [])
        # Another model can't go on with this one's thinking, and without the tool nobody takes back what a search has brought.
        told_to = f"{model}\n{'it searches' if web else ''}\n{told}"
        if before != told_to or len(messages) > MAX_MESSAGES:
            messages = []
        messages.append({"role": "user", "content": _content(turn, whole=not messages, web=looking_up.told(cant, opens=False))})
        tools: list[dict[str, Any]] = [{"name": tool["name"], "description": tool["description"], "input_schema": tool["input_schema"]} for tool in turn.tools]
        if web:
            tools.append(SEARCHES)
        for _step in range(MAX_STEPS):
            if web and not looking_up.is_on(self.settings):
                raise MakerError(409, "web_off", looking_up.SWITCHED_OFF)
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
            answer, begun, searched = None, False, web.searched if web else 0
            for piece in _heard(ask, turn, web, included=self.included):
                if isinstance(piece, hosted.Who):
                    turn.answers(*piece)
                elif isinstance(piece, str):
                    turn.text(piece if begun or not turn.said else "\n\n" + piece)
                    begun = True
                elif hasattr(piece, "stop_reason"):
                    answer = piece
                elif web:
                    web.hears(piece)
                    begun = False  # what it says about it is a new paragraph
            if turn.stopped or answer is None:
                return  # half a conversation is not gone on with: the next message tells it everything anew
            if answer.stop_reason == "refusal":
                raise MakerError(422, "declined", f"{self._name()} declined to answer this. Try saying it another way.")
            if answer.stop_reason == "max_tokens":
                raise MakerError(502, "cut_off", f"{self._name()}'s answer reached its longest length before it was finished, so nothing of it was used. Ask for less at once.")
            if not tools:
                return  # a one-off answer, outside the design conversation
            messages.append({"role": "assistant", "content": [_as_it_came(block) for block in answer.content]})
            if web:
                web.cites(answer.content)
            if answer.stop_reason == "pause_turn":
                continue  # their searches took long. It goes on where it was, as soon as it gets back what it has said
            calls = [block for block in answer.content if block.type == "tool_use"]
            if calls:
                messages.append({"role": "user", "content": [_result(block.id, turn.use(block.name, block.input)) for block in calls]})
                if web and MOST <= web.searched != searched:  # it needn't try a sixth time, and somebody who counts otherwise might let it through
                    messages[-1]["content"][-1]["content"].append({"type": "text", "text": looking_up.ENOUGH})
            if not calls or turn.questions:
                if web and web.waits:
                    return  # a search that has not run yet can only be followed by results, and not by what the person says next
                with self._lock:
                    self._talks[turn.design.id] = (told_to, messages)
                    while len(self._talks) > 8:
                        self._talks.popitem(last=False)
                return
        raise MakerError(502, "too_many_steps", "It took too many steps and was stopped. Send a message to go on.")


class _Web:
    """What is looked up for one message, as the person sees it, and the end of it when somebody switches the web off meanwhile."""

    def __init__(self, turn: Turn) -> None:
        self.turn, self.off, self.searched = turn, False, 0
        self.waits: dict[str, str] = {}  # the searches that have no result yet, by their number: it can come with the next answer
        self._found: dict[str, list[str]] = {}  # the pages that each of them brought back, by its line in the chat
        self._cited: list[str] = []
        self._on_off: list[Callable[[], None]] = []
        self._lock = threading.Lock()

    def hears(self, block: Any) -> None:
        if block.type == "server_tool_use":
            says = looking_up.search(str(block.input.get("query") if isinstance(block.input, dict) else ""))
            self.waits[block.id] = says
            self.searched += 1
            self.turn.line(says, "done", self._links(says))
            return
        says = self.waits.pop(block.tool_use_id, "")
        if says:
            back = [one.url for one in block.content if isinstance(one.url, str)] if isinstance(block.content, list) else []
            self._found[says] = [*self._found.get(says, []), *back]
            self.turn.line(says, "done" if self._found[says] else "failed", self._links(says))

    def cites(self, content: list[Any]) -> None:
        """The pages that its words came from stand beside the search that brought them. Anthropic asks for that, and all of them can be pressed."""

        cited = [one.url for block in content if block.type == "text" for one in block.citations or [] if one.type == "web_search_result_location"]
        if not cited:
            return
        self._cited = list(dict.fromkeys([*self._cited, *cited]))
        for says, back in self._found.items():
            if set(back) & set(cited):
                self.turn.line(says, "done", self._links(says))
        if earlier := [one for one in self._cited if looking_up.is_plain(one) and not any(one in back for back in self._found.values())]:
            self.turn.line("From an earlier web search", "done", earlier)

    def _links(self, says: str) -> list[str]:
        """Those that it has cited. Before that, and when it cites none, the first that came back."""

        back = self._found.get(says, [])
        return [one for one in self._cited if one in back and looking_up.is_plain(one)] or looking_up.links(back)

    def over(self) -> None:
        for says in self.waits.values():
            if not self._found.get(says):
                self.turn.line(says, "failed", [])

    def on_off(self, do: Callable[[], None]) -> None:
        """At once, when it is off already."""

        with self._lock:
            if not self.off:
                self._on_off.append(do)
                return
        do()

    def switch_off(self) -> None:
        with self._lock:
            self.off, now = True, list(self._on_off)
        for do in now:
            do()


def _as_it_came(block: Any) -> dict[str, Any]:
    """Anthropic takes a search and what it brought back only letter by letter, and a page without a title has to say so."""

    if block.type in ("server_tool_use", "web_search_tool_result") or getattr(block, "citations", None):
        return block.model_dump(mode="json", exclude_unset=True, exclude={"parsed_output"}, warnings=False)
    return block.model_dump(exclude_none=True)


def beginning(told: str, own: str, *, shared: bool) -> Any:
    """What the AI is told before anybody speaks. Where many people use the same key (``shared``), what is the same for all of them is marked, so that it's kept once
    for all. What this person always wants (``own``) comes behind it."""

    if not shared:
        return told
    return [{"type": "text", "text": told.removesuffix(own), "cache_control": {"type": "ephemeral"}}, *([{"type": "text", "text": own}] if own else [])]


def _heard(ask: Callable[[], Any], turn: Turn, web: _Web | None = None, *, included: bool = False) -> Iterator[Any]:
    """What Anthropic says to one question, piece by piece, each search and what it brought back, and at the end the whole message. Nothing
    more once the person has pressed Stop.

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
                    if web:
                        web.on_off(partial(_hang_up, stream))
                    if included and (by := hosted.who(stream.response.headers)):
                        came.put(by)
                    for piece in stream:
                        if turn.stopped:
                            return
                        if piece.type == "text":
                            came.put(piece.text)
                        elif piece.type == "content_block_stop" and piece.content_block.type in ("server_tool_use", "web_search_tool_result"):
                            came.put(piece.content_block)
                    came.put(stream.get_final_message())
            except Exception as exc:  # noqa: BLE001 - raised again where it belongs
                came.put(exc)

        turn.on_stop(partial(came.put, None))
        if web:
            web.on_off(partial(came.put, MakerError(409, "web_off", looking_up.SWITCHED_OFF)))
        threading.Thread(target=listen, name="maker-listens", daemon=True).start()
        while not isinstance(found := came.get(), Exception):
            if turn.stopped:
                return
            yield found
            if hasattr(found, "stop_reason"):
                return
        if turn.stopped:
            return
        away = isinstance(found, anthropic.APIConnectionError) and not isinstance(found, anthropic.APITimeoutError)
        busy = isinstance(found, anthropic.APIStatusError) and ((found.status_code >= 500 and found.status_code != 501) or (found.status_code == 429 and _soon(found)))
        if pause is None or not (away or busy):
            raise found
        turn.sleep(pause)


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
    if (hosted.on() or included) and kind == "invalid_request_error" and said and "credit balance is too low" not in said:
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
    return MakerError(502, "api_failed", "Open Maker can't answer right now. Send it again in a minute.")


def _result(call: str, answer: Any) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "text", "text": answer.text}]
    if answer.picture:
        content.append({"type": "image", "source": {"type": "base64", "media_type": answer.picture.media_type, "data": answer.picture.data}})
    return {"type": "tool_result", "tool_use_id": call, "content": content, "is_error": answer.failed}
