"""The place for the one secret that never lies in a file: the pass for Open Maker (:mod:`signing_in`).

On a Mac it's the keychain, on Windows the credential store, on Linux the Secret Service. They belong to the person logged in to this computer. No
backup of files holds them in plain words. They are no wall against a program that this person starts themselves: it has their rights, and may read them, too.
Where the store is missing or doesn't work, the pass is kept in memory alone, and one signs in again the next time. It never goes to a file instead.
"""

from __future__ import annotations

import contextlib
import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Protocol

from .settings import Settings, usual_folder

SERVICE = "Open Maker"
SECONDS = 20
AGAIN = 30.0  # seconds
PLAIN = re.compile(r"[A-Za-z0-9_-]{20,200}\Z")  # what a pass looks like. Nothing else is stored, so nothing in it can be an order for `security`


class Place(Protocol):
    def read(self) -> str: ...
    def write(self, secret: str) -> bool: ...
    def forget(self) -> None: ...


class Nowhere:
    """This computer has no such place."""

    def read(self) -> str:
        return ""

    def write(self, secret: str) -> bool:
        return False

    def forget(self) -> None: ...


class _Tool:
    """The secret goes through standard input. Other programs can read command arguments."""

    program: str

    def __init__(self, account: str) -> None:
        self._account = account

    def _run(self, *order: str, told: str | None = None) -> subprocess.CompletedProcess[str] | None:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            return subprocess.run([self.program, *order], input=told, stdin=subprocess.DEVNULL if told is None else None, capture_output=True, text=True, timeout=SECONDS, check=False)
        return None


class Keychain(_Tool):
    program = "/usr/bin/security"

    def read(self) -> str:
        done = self._run("find-generic-password", "-s", SERVICE, "-a", self._account, "-w")
        return done.stdout.strip() if done and done.returncode == 0 else ""

    def write(self, secret: str) -> bool:
        self._run("-i", told=f'add-generic-password -U -s "{SERVICE}" -a "{self._account}" -w {secret}\n')
        return self.read() == secret  # it says 0 also when an order in there went wrong

    def forget(self) -> None:
        self._run("delete-generic-password", "-s", SERVICE, "-a", self._account)


class SecretService(_Tool):
    """The desktop keyring on Linux, when present. A locked or missing keyring leaves the pass in memory."""

    program = "/usr/bin/secret-tool"

    def _ask(self, *order: str, secret: str | None = None) -> subprocess.CompletedProcess[str] | None:
        return self._run(*order, "service", SERVICE, "account", self._account, told=secret)

    def read(self) -> str:
        done = self._ask("lookup")
        return done.stdout.strip() if done and done.returncode == 0 else ""

    def write(self, secret: str) -> bool:
        done = self._ask("store", "--label=" + SERVICE, secret=secret)
        return bool(done and done.returncode == 0 and self.read() == secret)

    def forget(self) -> None:
        self._ask("clear")


class CredentialStore:
    """Windows' own. https://learn.microsoft.com/windows/win32/api/wincred/"""

    GENERIC, THIS_COMPUTER = 1, 2

    def __init__(self, account: str) -> None:
        self._name = f"{SERVICE}/{account}"

    def _windows(self) -> tuple[Any, Any, Any]:
        import ctypes
        from ctypes import wintypes

        class Credential(ctypes.Structure):
            _fields_ = [
                ("flags", wintypes.DWORD), ("type", wintypes.DWORD), ("name", wintypes.LPWSTR), ("comment", wintypes.LPWSTR), ("written", wintypes.FILETIME),
                ("size", wintypes.DWORD), ("blob", ctypes.POINTER(ctypes.c_char)), ("lasts", wintypes.DWORD), ("attributes", wintypes.DWORD),
                ("more", ctypes.c_void_p), ("alias", wintypes.LPWSTR), ("user", wintypes.LPWSTR),
            ]  # fmt: skip

        if sys.platform != "win32":
            raise OSError
        store = ctypes.WinDLL("advapi32", use_last_error=True)
        store.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Credential))]
        store.CredWriteW.argtypes = [ctypes.POINTER(Credential), wintypes.DWORD]
        store.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        store.CredFree.argtypes, store.CredFree.restype = [ctypes.c_void_p], None
        return ctypes, store, Credential

    def read(self) -> str:
        ctypes, store, Credential = self._windows()  # noqa: N806
        found = ctypes.POINTER(Credential)()
        if not store.CredReadW(self._name, self.GENERIC, 0, ctypes.byref(found)):
            return ""
        try:
            return ctypes.string_at(found.contents.blob, found.contents.size).decode("ascii", "ignore")
        finally:
            store.CredFree(found)

    def write(self, secret: str) -> bool:
        ctypes, store, Credential = self._windows()  # noqa: N806
        held = ctypes.create_string_buffer(secret.encode("ascii"), len(secret))
        one = Credential(type=self.GENERIC, name=self._name, size=len(secret), blob=ctypes.cast(held, ctypes.POINTER(ctypes.c_char)), lasts=self.THIS_COMPUTER, user=SERVICE)
        return bool(store.CredWriteW(ctypes.byref(one), 0)) and self.read() == secret

    def forget(self) -> None:
        self._windows()[1].CredDeleteW(self._name, self.GENERIC, 0)


def place(folder: Path) -> Place:
    """``folder``: that of the settings. An Open Maker with others, such as one that is only tried, has a pass of its own, too."""

    account = "pass" if folder == usual_folder() else f"pass {hashlib.sha256(str(folder).encode()).hexdigest()[:12]}"
    if sys.platform == "darwin":
        return Keychain(account)
    if sys.platform == "win32":
        return CredentialStore(account)
    if sys.platform == "linux":
        return SecretService(account)
    return Nowhere()


class Safe:
    """The pass, read once and kept while Open Maker runs. The settings say only that somebody has signed in here (`signed_in`). Without that nobody asks the keychain."""

    def __init__(self, settings: Settings) -> None:
        self._settings, self._place = settings, place(settings.folder)
        self._held, self._not_before = "", 0.0
        self.lasts = True  # it's still there the next time

    def read(self) -> str:
        if not self._held and self._settings.get("signed_in") and time.monotonic() >= self._not_before:
            found = self._place.read()
            self._held = found if PLAIN.match(found) else ""
            self._not_before = time.monotonic() + AGAIN  # a keychain that is locked is asked again, but not with every question of the page
        return self._held

    def write(self, secret: str) -> None:
        self.lasts = bool(PLAIN.match(secret)) and self._place.write(secret)
        self._settings.set(signed_in=self.lasts or None)
        self._held = secret

    def forget(self, only: str = "") -> bool:
        """``only``: that one was refused. Somebody may have signed in anew meanwhile, here or in another Open Maker with these settings. Then the newer one stays, and
        the answer is ``False``."""

        if only and self._settings.get("signed_in") and self.lasts:
            now = self._place.read()
            if PLAIN.match(now) and now != only:
                self._held = now
                return False
        elif only and self._held not in ("", only):
            return False
        self._held, self.lasts = "", True
        self._settings.set(signed_in=None)  # first, so that it isn't read again even if it can't be taken away
        self._place.forget()
        return True

    def again(self) -> None:
        """Another Open Maker with these settings may have signed in or out."""

        self._settings.again()
        if self.lasts:
            self._held, self._not_before = "", 0.0
