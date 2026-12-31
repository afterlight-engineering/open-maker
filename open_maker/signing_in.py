"""Signing in to Open Maker. Email verification happens here, with a random ticket held only by this program.
The alternative uses the browser and PKCE (RFC 8252). Neither method gives the local app a website session.

1. Open Maker thinks up a word, and opens our website with a fingerprint of it.
2. The person signs in there and presses "Open the app".
3. The website sends their browser back to this computer with a code. It's good for two minutes and once, and only for whoever knows the word.
4. Open Maker swaps both for a pass. It can ask our AI and nothing else, and lies in the keychain (:mod:`safe`).

The page never sees the browser verifier, the email ticket or the resulting pass.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .github import Reaching
from .safe import PLAIN, Safe
from .words import understood

DOOR = "https://open-maker.app"
AI = f"{DOOR}/-/app/ai"  # where the pass is good
CLIENT, BACK = "open-maker-app", "/signed-in"
MINUTES = 10  # so long may somebody take in the browser
SECONDS = 5  # so long may our website take
DEVICE = {"darwin": "Mac", "win32": "Windows"}.get(sys.platform, "Linux")  # and never the name of the computer, which often says whose it is


@dataclass(frozen=True)
class Waits:
    state: str
    word: str
    back: str
    until: float


@dataclass(frozen=True)
class Email:
    address: str
    ticket: str
    until: float


class NoWayBack(urllib.request.HTTPRedirectHandler):
    """A secret goes to the one address that stands here, and to no other that somebody names."""

    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None


class SigningIn:
    def __init__(self, safe: Safe, gives_back: Callable[[str], None]) -> None:
        self.safe, self._gives_back = safe, gives_back
        self._lock = threading.Lock()
        self._waits: Waits | Email | None = None
        self._swaps: Waits | Email | None = None  # the one whose browser is back, until everything is done for it. Whoever cancels or begins anew takes it away
        self.trouble = ""

    def about(self) -> dict[str, Any]:
        there = bool(self.safe.read())  # before the lock: a keychain may take its time
        with self._lock:
            if self._waits and time.monotonic() >= self._waits.until:
                self._waits, self.trouble = None, "That took a while, so it was stopped. Please try again."
            waits = self._waits is not None or self._swaps is not None
            return {"signed_in": there and not waits, "waits": waits, "trouble": self.trouble, "lasts": self.safe.lasts}

    def begins(self, port: int, *, google: bool = False) -> str:
        """The address for the browser. An earlier one that nobody ended counts no longer."""

        word, state, back = secrets.token_urlsafe(32), secrets.token_urlsafe(32), f"http://127.0.0.1:{port}{BACK}"
        with self._lock:
            self._waits, self._swaps, self.trouble = Waits(state, word, back, time.monotonic() + MINUTES * 60), None, ""
        print_of = base64.urlsafe_b64encode(hashlib.sha256(word.encode()).digest()).rstrip(b"=").decode()
        asked = {"response_type": "code", "client_id": CLIENT, "redirect_uri": back, "code_challenge": print_of, "code_challenge_method": "S256", "state": state}
        if google:
            asked["provider"] = "google"
        return f"{DOOR}/-/app/sign-in?{urllib.parse.urlencode(asked)}"

    def stops(self) -> None:
        with self._lock:
            self._waits, self._swaps, self.trouble = None, None, ""

    def _goes_on(self, waits: Waits | Email) -> bool:
        with self._lock:
            return self._swaps is waits

    def comes(self, asked: str, then: Callable[[], None]) -> bool:
        """A browser came back. ``then`` is done before the window hears that it worked. Everything in ``asked`` may be made up by somebody else, so only the one that belongs to our question counts, and only once."""

        try:
            given = {name: values[0] for name, values in urllib.parse.parse_qs(asked[:2000], max_num_fields=6).items() if len(values) == 1}
        except ValueError:
            return False
        with self._lock:
            waits = self._waits
            if not isinstance(waits, Waits) or time.monotonic() > waits.until or not hmac.compare_digest(given.get("state", "").encode(), waits.state.encode()):
                return False
            self._waits, self._swaps = None, waits
        return self._complete(waits, then, given)

    def email(self, address: str, code: str | None, then: Callable[[], None]) -> None:
        """A fresh ticket for every email. A mistyped code can be retried with the same ticket."""
        with self._lock:
            if code is None:
                waits = Email(address, secrets.token_urlsafe(32), time.monotonic() + MINUTES * 60)
            elif isinstance(self._waits, Email) and self._waits.address == address and self._waits.until > time.monotonic():
                waits = self._waits
            else:
                self.trouble = "Request a new code, then try again."
                return
            self._waits, self._swaps, self.trouble = None, waits, ""
        self._complete(waits, then, {} if code is None else {"code": code})

    def _complete(self, waits: Waits | Email, then: Callable[[], None], given: dict[str, str]) -> bool:
        new, good, trouble = "", False, ""
        try:
            if isinstance(waits, Email):
                form = {"address": waits.address, "ticket": waits.ticket, "device": DEVICE, **given}
                answer = _post("email", form)
                if answer.get("step") == "list":
                    trouble = "You’re on the waiting list. We’ll email you when you can sign in."
                elif "code" in given:
                    new = _token(answer)
                elif answer.get("step") != "code":
                    raise ValueError
            elif "code" in given:
                new = _swaps(given["code"], waits)
            elif given.get("error") != "access_denied":
                trouble = "This didn’t work. Please try again."
            if new and self._goes_on(waits):
                self.safe.write(new)
                if good := self._goes_on(waits):
                    then()
        except urllib.error.HTTPError as error:
            trouble = "This didn’t work. Please try again."
            if isinstance(waits, Email):
                trouble = {403: "That code is incorrect or expired. Try again or request a new code.", 422: "Enter a valid email address.", 429: "Too many attempts. Try again in 15 minutes."}.get(error.code, "Email sign-in is unavailable. Try again or use your browser.")
            error.close()
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):  # what exactly is said nowhere, because it could hold one of the three secrets
            good, trouble = False, "Open Maker could not be reached. Are you online? Then please try again."
        except Exception:
            good, trouble = False, "This didn’t work. Please try again."
            raise
        finally:
            if new and not good:  # nobody wants it any more, so it isn't left lying about
                self.safe.forget(only=new)
                self._gives_back(new)
            with self._lock:
                if self._swaps is waits:
                    self._swaps, self.trouble = None, trouble
                    if isinstance(waits, Email) and not good and ("code" in given or not trouble):
                        self._waits = waits
        return good


def at_the_door(one: str, path: str, method: str = "GET") -> Any:
    """What our website itself says about a pass, and not the AI behind it. Raises what `urllib` raises, and `ValueError` when it's nothing to read."""

    request = urllib.request.Request(f"{DOOR}{path}", headers={"User-Agent": "open-maker", "Accept": "application/json", "x-api-key": one}, method=method)
    with urllib.request.build_opener(Reaching, NoWayBack).open(request, timeout=SECONDS) as answer:
        return understood(answer.read(100_000) or b"null")


def _swaps(code: str, waits: Waits) -> str:
    form = {"grant_type": "authorization_code", "client_id": CLIENT, "code": code, "code_verifier": waits.word, "redirect_uri": waits.back, "device": DEVICE}
    return _token(_post("pass", form))


def _post(endpoint: str, form: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(f"{DOOR}/-/app/{endpoint}", urllib.parse.urlencode(form).encode(), {"User-Agent": "open-maker", "Accept": "application/json"})
    with urllib.request.build_opener(Reaching, NoWayBack).open(request, timeout=20) as answer:
        result = understood(answer.read(20_000))
    if not isinstance(result, dict):
        raise ValueError
    return result


def _token(result: dict[str, Any]) -> str:
    given = result["access_token"]
    if not isinstance(given, str) or not PLAIN.fullmatch(given):
        raise ValueError
    return given
