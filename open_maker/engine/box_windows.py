"""The walls of the locked box on Windows. What stands inside, and everything that is the same on a Mac, is in :mod:`box`.

Windows itself holds the walls, the ones it also builds around apps from its store and around the pages of a browser:

* an AppContainer of its own for every box, "less privileged", so that it is also refused what every app from the store may
  read. It gets no right to a network, not even to this computer
* a token that no longer says who you are (:func:`_without_you`), so that what is open to you alone stays closed: your files,
  your part of the registry, your screen
* two rights: one that only Open Maker knows, for reading Python, the drawing library and the runner (:func:`open_library`),
  and one for the settings of the whole computer, because Python doesn't start without it
* the folder of its one job, which only this one container may use
* a job that holds one process and no second one, with a limit for its memory and its computing time, and that ends with
  Open Maker, however that ends
* a screen of its own (:class:`_Screen`), with nothing on it

What this does not promise is in SECURITY.md.

A folder on Windows says itself who may read it. So Open Maker writes two lines into the permissions of the folders that hold
Python and the drawing library: "whoever has this right may read", and "so may the users of this computer", if they can't
already, because the token has no other name left. Nothing else there is changed, and no other folder is.

    python -m open_maker.engine.box_windows           which folders have these lines
    python -m open_maker.engine.box_windows --undo    takes them out again
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import io
import os
import re
import secrets
import stat
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from itertools import islice
from pathlib import Path

if sys.platform != "win32":  # so that a Mac or a Linux can still look at this file, in a test
    raise ImportError("This is for Windows only.")

import msvcrt

OLDEST = 17763  # the first Windows with all of these walls: Windows 10, version 1809
LOOK_SECONDS = 0.1
MAX_WRITTEN = 512 * 1024**2  # for one drawing. Windows has no limit for the size of a file, so it is measured
NEARLY = 64 * 1024**2  # memory is refused at its limit, so whoever comes this close has met it

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_profiles = ctypes.WinDLL("userenv", use_last_error=True)
_security = ctypes.WinDLL("advapi32", use_last_error=True)


NAME = "AfterlightEngineering.OpenMaker.Box"


class NoWalls(OSError):
    """Windows did not do what the box needs. Then nothing is drawn."""


# Names that Windows gives to who somebody is


def _sid(*numbers: int) -> bytes:
    return struct.pack(f"<BB6s{len(numbers)}I", 1, len(numbers), (15).to_bytes(6, "big"), *numbers)


def _container(name: str) -> bytes:
    """The number of an AppContainer, made from its name the way Windows makes it (``DeriveAppContainerSidFromAppContainerName``)."""

    return _sid(2, *struct.unpack("<7I", hashlib.sha256(name.lower().encode("utf-16-le")).digest()[:28]))


def _written(sid: bytes) -> str:
    return "-".join(("S-1", str(int.from_bytes(sid[2:8], "big")), *(str(number) for number in struct.unpack(f"<{sid[1]}I", sid[8:]))))


def _right(name: str) -> bytes:
    """A right by its name, made the way Windows makes it (``DeriveCapabilitySidsFromName``)."""

    return _sid(3, 1024, *struct.unpack("<8I", hashlib.sha256(name.upper().encode("utf-16-le")).digest()))


READS_THE_LIBRARY = _right("afterlightEngineering.openMaker.readsTheDrawingLibrary")
READS_SYSTEM_SETTINGS = _right("registryRead")  # Python doesn't start without it. Your own settings stay closed, and the first try looks at that


EVERY_USER = struct.pack("<BB6s2I", 1, 2, (5).to_bytes(6, "big"), 32, 545)  # "Users": every account on this computer


# Who may use a folder


class _Trustee(ctypes.Structure):
    _fields_ = [("multiple", ctypes.c_void_p), ("operation", ctypes.c_int), ("form", ctypes.c_int), ("type", ctypes.c_int), ("name", ctypes.c_void_p)]


class _Access(ctypes.Structure):
    _fields_ = [("mask", wintypes.DWORD), ("mode", ctypes.c_int), ("inherited", wintypes.DWORD), ("trustee", _Trustee)]


_FILE, _DACL, _INHERITED = 1, 4, 3
_GRANT, _REVOKE = 1, 4
_READ, _CHANGE = 0x1200A9, 0x1301BF  # "read and execute" and "modify", as the window for permissions calls them

_security.GetNamedSecurityInfoW.argtypes = (wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, *[ctypes.c_void_p] * 5)
_security.SetNamedSecurityInfoW.argtypes = (wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, *[ctypes.c_void_p] * 4)
_security.SetEntriesInAclW.argtypes = (wintypes.ULONG, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_security.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)
_kernel.LocalFree.argtypes = (ctypes.c_void_p,)


def _good(status: int, what: str) -> None:
    if status:
        raise NoWalls(f"{what}: {ctypes.FormatError(status).strip()}")


@contextlib.contextmanager
def _permissions(path: Path):  # noqa: ANN202
    acl, whole = ctypes.c_void_p(), ctypes.c_void_p()
    _good(_security.GetNamedSecurityInfoW(str(path), _FILE, _DACL, None, None, ctypes.byref(acl), None, ctypes.byref(whole)), f"The permissions of {path} can't be read")
    try:
        yield acl, whole
    finally:
        _kernel.LocalFree(whole)


def _all_lines(path: Path) -> str:
    """Its permissions, the way Windows writes them down."""

    with _permissions(path) as (_acl, whole):
        text = ctypes.c_void_p()
        if not _security.ConvertSecurityDescriptorToStringSecurityDescriptorW(whole, 1, _DACL, ctypes.byref(text), None):
            raise NoWalls(f"The permissions of {path} can't be read")
        try:
            return ctypes.wstring_at(text.value)
        finally:
            _kernel.LocalFree(text)


def _allows(path: Path, who: bytes) -> bool:
    """Whether its permissions have a line for them."""

    lines = _all_lines(path)
    return f";{_written(who)})" in lines or (who == EVERY_USER and ";;;BU)" in lines)


def _as_we_write_it(path: Path) -> bool:
    """Whether the line for the users of this computer is the one from here. One that allows more was there before, or somebody
    else wrote it. Lines from the folder above have an ``ID`` and don't count."""

    own = [line for line in re.findall(r"\(\w+;(\w*);(\w*);;;BU\)", _all_lines(path)) if "ID" not in line[0]]
    return own == [("OICI" if path.is_dir() else "", f"{_READ:#x}")]


def _change(path: Path, who: bytes, mask: int, mode: int = _GRANT) -> None:
    """Add one line for them, or take theirs out. Every other line stays. It counts for everything inside, too."""

    with _permissions(path) as (acl, _whole):
        name, new = ctypes.create_string_buffer(who, len(who)), ctypes.c_void_p()
        line = _Access(mask, mode, _INHERITED, _Trustee(None, 0, 0, 0, ctypes.cast(name, ctypes.c_void_p)))
        _good(_security.SetEntriesInAclW(1, ctypes.byref(line), acl, ctypes.byref(new)), f"The permissions of {path} can't be changed")
        try:
            _good(_security.SetNamedSecurityInfoW(str(path), _FILE, _DACL, None, None, new, None), f"The permissions of {path} can't be changed")
        finally:
            _kernel.LocalFree(new)


def library() -> set[Path]:
    """Python and the drawing library, and the one file that runs a design's program: only the folders that hold them."""

    folders = {Path(sys.base_prefix), Path(__file__).resolve().parents[1] / "box"}
    folders.update(Path(entry) for entry in sys.path if entry.endswith("site-packages"))
    folders = {folder.resolve() for folder in folders if folder.is_dir()}
    return {one for one in folders if not any(other in one.parents for other in folders)}


def _settings_of_python() -> Path | None:
    """Python reads this one file to find its library."""

    file = Path(sys.prefix) / "pyvenv.cfg"
    return file.resolve() if file.is_file() else None


def _others_than_ours(folder: Path) -> str | None:
    """Why this folder is left alone, if it is. A Python that somebody put into a large folder must not open all of that."""

    systems = [os.environ.get(name) for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData")]
    if any(folder == Path(one).resolve() or Path(one).resolve() in folder.parents for one in systems if one):
        return "belongs to the system"
    home = Path.home().resolve()
    if folder == home or folder in home.parents or folder in {home / name for name in ("Desktop", "Documents", "Downloads", "AppData", "AppData/Local", "AppData/Roaming")}:
        return "holds much more than Python"
    return None


def _some_of(folder: Path) -> list[Path]:
    """The folder, what lies directly in it, and a few files from each of those: where a line would be missing first."""

    looked = [folder]
    for one in folder.iterdir():
        looked.append(one)
        if one.is_dir() and not one.is_symlink() and not one.is_junction():
            looked.extend(islice((inside for inside in one.iterdir() if inside.is_file()), 3))
    return looked


_looked_at: set[Path] = set()
_opening = threading.Lock()


def open_library() -> None:
    """Let the box read Python and the drawing library, if it can't yet. The first time takes some seconds."""

    with _opening:
        if not _looked_at:
            _open_library()
            _looked_at.update(library())


def look_again() -> None:
    """The library could not be loaded. A file that came later may lack its line, so the next box writes them all anew."""

    with _opening:
        for path in _looked_at:
            for who in (READS_THE_LIBRARY, EVERY_USER):
                _change(path, who, _READ)
        _looked_at.clear()


def _open_library() -> None:
    for path in (*sorted(library()), _settings_of_python()):
        if path is None:
            continue
        reason = _others_than_ours(path if path.is_dir() else path.parent)
        if reason:
            raise NoWalls(f"The folder {path} {reason}, so Open Maker doesn't change who may read it. Start Open Maker with start.cmd, which brings a Python of its own.")
        looked = _some_of(path) if path.is_dir() else [path]
        for who in (READS_THE_LIBRARY, EVERY_USER):
            if not all(_allows(one, who) for one in looked):
                _change(path, who, _READ)


# Without you


class _SidAndMore(ctypes.Structure):
    _fields_ = [("sid", ctypes.c_void_p), ("more", wintypes.DWORD)]


_security.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p)
_security.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
_security.SetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
_security.CreateRestrictedToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)
_security.GetLengthSid.argtypes = (ctypes.c_void_p,)
_kernel.GetCurrentProcess.restype = wintypes.HANDLE
_ADMINISTRATORS = struct.pack("<BB6s2I", 1, 2, (5).to_bytes(6, "big"), 32, 544)
_THE_SYSTEM = struct.pack("<BB6sI", 1, 1, (5).to_bytes(6, "big"), 18)


def _asked(done: int, what: str) -> None:
    if not done:
        raise NoWalls(f"{what}: {ctypes.FormatError(ctypes.get_last_error()).strip()}")


def _from_token(token: wintypes.HANDLE, what: int, skip: int) -> bytes:
    """One name out of a token: yours (1), or the one of this logon (28)."""

    size = wintypes.DWORD()
    _security.GetTokenInformation(token, what, None, 0, ctypes.byref(size))
    room = ctypes.create_string_buffer(size.value)
    _asked(_security.GetTokenInformation(token, what, room, size, ctypes.byref(size)), "Windows did not say who is logged on")
    where = ctypes.c_void_p.from_buffer(room, skip).value
    return ctypes.string_at(where, _security.GetLengthSid(where))


@contextlib.contextmanager
def _without_you():  # noqa: ANN202
    """A token for the program that says "some user of this computer", and no longer "you", nor "whoever is logged on now".

    What is open to you alone stays closed then, whatever else a container may read: above all your part of the registry,
    where many programs keep their settings and people keep keys, and your screen, your keyboard and your windows.
    """

    mine, theirs = wintypes.HANDLE(), wintypes.HANDLE()
    _asked(_security.OpenProcessToken(_kernel.GetCurrentProcess(), 0x8B, ctypes.byref(mine)), "Windows did not give a token")
    try:
        off = [ctypes.create_string_buffer(sid, len(sid)) for sid in (_from_token(mine, 1, 0), _from_token(mine, 28, 8), _ADMINISTRATORS)]
        refused = (_SidAndMore * len(off))(*(_SidAndMore(ctypes.cast(sid, ctypes.c_void_p), 0) for sid in off))
        _asked(_security.CreateRestrictedToken(mine, 0x1, len(off), refused, 0, None, 0, None, ctypes.byref(theirs)), "Windows did not make a token")
    finally:
        _kernel.CloseHandle(mine)
    try:
        # What the program makes for itself has to be open to what is left of its name.
        lines = b"".join(struct.pack("<BBHI", 0, 0, 8 + len(sid), 0x10000000) + sid for sid in (EVERY_USER, _THE_SYSTEM))
        acl = ctypes.create_string_buffer(struct.pack("<BBHHH", 2, 0, 8 + len(lines), 2, 0) + lines, 8 + len(lines))
        _asked(_security.SetTokenInformation(theirs, 6, ctypes.byref(ctypes.c_void_p(ctypes.addressof(acl))), 8 + len(lines)), "Windows did not change the token")
        yield theirs
    finally:
        _kernel.CloseHandle(theirs)


# A screen that nobody sees

_windows = ctypes.WinDLL("user32", use_last_error=True)
_windows.CreateWindowStationW.restype = _windows.GetProcessWindowStation.restype = _windows.CreateDesktopW.restype = wintypes.HANDLE
_windows.CreateWindowStationW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
_windows.CreateDesktopW.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
_windows.GetUserObjectInformationW.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
for _one in (_windows.SetProcessWindowStation, _windows.CloseWindowStation, _windows.CloseDesktop):
    _one.argtypes = (wintypes.HANDLE,)
_security.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)
_security.GetSecurityInfo.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, *[ctypes.c_void_p] * 5)
_security.SetSecurityInfo.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, *[ctypes.c_void_p] * 4)
_switching = threading.Lock()
_WINDOW = 7
_BE_THERE = 0x20023  # in a window station: its name, the names in it, and the words that programs agree on. Neither its screen nor its clipboard


class _Open(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("who", ctypes.c_void_p), ("inherit", wintypes.BOOL)]


class _Screen:
    """The drawing library belongs to the kind of programs that Windows gives a screen. This one gets a screen of its own,
    apart from yours: there is no window on it, and no key arrives there.

    Windows has one place for hidden screens in each logon, and other programs may have theirs there, too. The box may be in
    that place, which is forgotten when you log off. Each screen is closed to the others, and this one is open to its container only.
    """

    def __init__(self, container: bytes) -> None:
        self._station = self._desktop = None
        whole = ctypes.c_void_p()
        lines = "D:P(A;;GA;;;OW)(A;;GA;;;SY)" + "".join(f"(A;;GRGWGX;;;{_written(sid)})" for sid in (EVERY_USER, container))
        _asked(_security.ConvertStringSecurityDescriptorToSecurityDescriptorW(lines, 1, ctypes.byref(whole), None), "Windows did not make a screen")
        only = _Open(ctypes.sizeof(_Open), whole, False)
        with _switching:
            before = _windows.GetProcessWindowStation()
            try:
                self._station = _windows.CreateWindowStationW(None, 0, 0x6037F, None)
                _asked(bool(self._station), "Windows did not make a screen")
                for who in (EVERY_USER, READS_THE_LIBRARY):
                    self._let_in(who)
                _asked(_windows.SetProcessWindowStation(self._station), "Windows did not make a screen")
                its = f"maker-{secrets.token_hex(8)}"
                self._desktop = _windows.CreateDesktopW(its, None, None, 0, 0x100001FF, ctypes.byref(only))
                _asked(bool(self._desktop), "Windows did not make a screen")
            except BaseException:
                _windows.SetProcessWindowStation(before)
                self.close()
                raise
            finally:
                _windows.SetProcessWindowStation(before)
                _kernel.LocalFree(whole)
        name = ctypes.create_unicode_buffer(256)
        _asked(_windows.GetUserObjectInformationW(self._station, 2, name, ctypes.sizeof(name), None), "Windows did not make a screen")
        self.name = f"{name.value}\\{its}"

    def _let_in(self, who: bytes) -> None:
        acl, whole, new = (ctypes.c_void_p() for _ in range(3))
        _good(_security.GetSecurityInfo(self._station, _WINDOW, _DACL, None, None, ctypes.byref(acl), None, ctypes.byref(whole)), "Windows did not make a screen")
        name = ctypes.create_string_buffer(who, len(who))
        line = _Access(_BE_THERE, _GRANT, 0, _Trustee(None, 0, 0, 0, ctypes.cast(name, ctypes.c_void_p)))
        try:
            _good(_security.SetEntriesInAclW(1, ctypes.byref(line), acl, ctypes.byref(new)), "Windows did not make a screen")
            _good(_security.SetSecurityInfo(self._station, _WINDOW, _DACL, None, None, new, None), "Windows did not make a screen")
        finally:
            _kernel.LocalFree(whole)
            _kernel.LocalFree(new)

    def close(self) -> None:
        if self._desktop:
            _windows.CloseDesktop(self._desktop)
        if self._station:
            _windows.CloseWindowStation(self._station)
        self._station = self._desktop = None


# What the box needs from here


def python() -> list[str]:
    """Python itself. The one in ``.venv`` only starts this one, and nothing in the box may start another program."""

    return [str(Path(sys.base_prefix).resolve() / "python.exe"), "-I", "-B"]


MOST_LEFT = 64 * 1024**2  # more than any drawing leaves


def read(path: Path, most: int) -> bytes:
    """A file that a program in the box left. It could have put a link there or in the place of its folder, which would lead
    to a file of yours, because it is read here and not in the box. So it has to lie where it says, and be a file of its own."""

    handle = _kernel.CreateFileW(str(path), 0x80000000, 7, None, 3, 0x200000, None)  # itself, and not what it leads to
    if handle in (None, wintypes.HANDLE(-1).value):
        raise FileNotFoundError(str(path))
    with open(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), "rb") as file:
        there, seen = ctypes.create_unicode_buffer(32768), os.fstat(file.fileno())
        _kernel.GetFinalPathNameByHandleW(handle, there, len(there), 0)
        link = seen.st_file_attributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY)
        if link or not stat.S_ISREG(seen.st_mode) or seen.st_nlink != 1 or there.value.removeprefix("\\\\?\\").lower() != str(path).lower():
            raise PermissionError(f"{path.name} is not a file of its own")
        if seen.st_size > MOST_LEFT:  # a file can be made that long without anything being written into it
            raise PermissionError(f"{path.name} is too large")
        return file.read(most)


_kernel.CreateFileW.restype = wintypes.HANDLE
_kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
_kernel.GetFinalPathNameByHandleW.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)

# Tried from inside, before the first drawing. Outside of the box each of these works.
PROBE = """
import ctypes, os, socket, subprocess, sys, winreg
from pathlib import Path

home, port, beside = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])


def settings():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment"):
        pass


def screen():
    if not ctypes.WinDLL("user32").OpenInputDesktop(0, False, 1):
        raise OSError


def got_through(what):
    try:
        what()
    except (OSError, RuntimeError):
        return False
    return True


holes = [name for name, what in {
    "read your home folder": lambda: os.listdir(home),
    "read a file beside its folder": lambda: (beside / "yours").read_text(),
    "read your settings": settings,
    "write outside its folder": lambda: (beside / "hole").write_text(""),
    "use the network": lambda: socket.create_connection(("127.0.0.1", port), 2).close(),
    "start a program": lambda: subprocess.run([os.environ["SYSTEMROOT"] + "/System32/whoami.exe"], capture_output=True, check=False),
    "see your screen": screen,
}.items() if got_through(what)]
print("shut" if not holes else "it could " + ", ".join(holes))
"""


# Starting it


class _Startup(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
        *((name, wintypes.DWORD) for name in ("x", "y", "wide", "high", "columns", "rows", "fill", "flags")),
        ("show", wintypes.WORD), ("more", wintypes.WORD), ("more_bytes", ctypes.c_void_p),
        ("input", wintypes.HANDLE), ("output", wintypes.HANDLE), ("error", wintypes.HANDLE), ("attributes", ctypes.c_void_p),
    ]  # fmt: skip


class _Started(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


class _Rights(ctypes.Structure):
    _fields_ = [("container", ctypes.c_void_p), ("rights", ctypes.c_void_p), ("count", wintypes.DWORD), ("reserved", wintypes.DWORD)]


class _Limits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD), ("least", ctypes.c_size_t), ("most", ctypes.c_size_t),
        ("processes", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD),
        *((name, ctypes.c_uint64) for name in ("reads", "writes", "others", "read", "written", "other")),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t), ("most_by_process", ctypes.c_size_t), ("most_by_job", ctypes.c_size_t),
    ]  # fmt: skip


class _Counted(ctypes.Structure):
    _fields_ = [
        *((name, ctypes.c_int64) for name in ("user", "kernel", "this_user", "this_kernel")), *((name, wintypes.DWORD) for name in ("faults", "ever", "now", "ended")),
        *((name, ctypes.c_uint64) for name in ("reads", "writes", "others", "read", "written", "other")),
    ]  # fmt: skip


_kernel.CreateJobObjectW.restype = wintypes.HANDLE
_kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
_kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
_kernel.QueryInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
_kernel.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
_kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
_kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
_kernel.InitializeProcThreadAttributeList.argtypes = (ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
_kernel.UpdateProcThreadAttribute.argtypes = (ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p)
_kernel.DeleteProcThreadAttributeList.argtypes = (ctypes.c_void_p,)
_security.CreateProcessAsUserW.argtypes = (wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p)

_HANDLES, _MITIGATIONS, _RIGHTS, _JOBS, _CHILDREN, _ALL_APPS = 0x20002, 0x20007, 0x20009, 0x2000D, 0x2000E, 0x2000F
# Each is "always on": addresses that can't be guessed, no plug-ins of other programs, no fonts from elsewhere, and no libraries
# from the network or from what a program in a box has written. Two more would be good, and the drawing library doesn't load
# with them: no way to the part of the kernel that draws windows (28), and no code made while it runs (36).
_ALWAYS = sum(1 << bit for bit in (8, 12, 16, 20, 32, 48, 52, 56))
_ENDS_WITH_US, _ONE_PROCESS, _MEMORY, _TIME, _NO_CRASH_WINDOW = 0x2000, 0x8, 0x100, 0x2, 0x400
_NO_USE_OF_THE_SCREEN = 0xFF  # clipboard, desktops, settings of the screen, windows of others, ending the session


_profiles.CreateAppContainerProfile.argtypes = (*[wintypes.LPCWSTR] * 3, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
_profiles.DeleteAppContainerProfile.argtypes = (wintypes.LPCWSTR,)
_security.FreeSid.argtypes = (ctypes.c_void_p,)


@contextlib.contextmanager
def _known_to_windows(name: str):  # noqa: ANN202
    """Windows starts a program only in a container that it has written down. It is forgotten as soon as the program runs."""

    sid = ctypes.c_void_p()
    failed = _profiles.CreateAppContainerProfile(name, "Open Maker", "The locked box for one drawing", None, 0, ctypes.byref(sid))
    if failed:
        raise NoWalls(f"Windows did not make a container: {ctypes.FormatError(failed).strip()}")
    _security.FreeSid(sid)
    try:
        yield
    finally:
        _profiles.DeleteAppContainerProfile(name)


class Locked:
    """One program in a box of its own. It looks like the ``Popen`` of a Mac: ``pid``, ``stdin``, ``poll``, ``wait``.

    ``said``: a file for what it prints. Otherwise nobody hears it.
    """

    def __init__(self, command: list[str], root: Path, memory: int, seconds: float, said: io.BufferedRandom | None = None) -> None:
        if sys.getwindowsversion().build < OLDEST:
            raise NoWalls("This Windows is too old for the locked box. It takes Windows 10, version 1809, or a newer one.")
        open_library()
        self.returncode: int | None = None
        self.peak_bytes = 0
        self.pid, self._memory, self._job, self._process, self._screen, self.stdin = 0, memory, None, None, None, None
        self._written, self._over, self._held = 0, "", threading.RLock()  # whoever asks Windows, or gives its handles back
        self._name = f"{NAME}.{secrets.token_hex(12)}"  # nobody else has it, and it is never used again
        container = _container(self._name)
        _change(root, container, _CHANGE)
        self._job = _kernel.CreateJobObjectW(None, None)
        _asked(bool(self._job), "Windows did not make a job")
        limits = _Limits(process_time=int(seconds * 10_000_000), flags=_ENDS_WITH_US | _ONE_PROCESS | _MEMORY | _TIME | _NO_CRASH_WINDOW, processes=1, process_memory=memory)
        try:
            _asked(_kernel.SetInformationJobObject(self._job, 9, ctypes.byref(limits), ctypes.sizeof(limits)), "Windows did not take the limits")
            _asked(_kernel.SetInformationJobObject(self._job, 4, ctypes.byref(wintypes.DWORD(_NO_USE_OF_THE_SCREEN)), 4), "Windows did not take the limits")
            _change(root, EVERY_USER, _CHANGE)
            self._screen = _Screen(container)
            with _known_to_windows(self._name), _without_you() as token:
                self._start(token, command, root, container, said)
        except BaseException:
            _kernel.CloseHandle(self._job)
            if self._screen:
                self._screen.close()
            raise
        self._watching = threading.Thread(target=self._watch, name="maker-walls", daemon=True)
        self._watching.start()

    def _start(self, token: wintypes.HANDLE, command: list[str], root: Path, container: bytes, said: io.BufferedRandom | None) -> None:
        theirs, ours = os.pipe()
        with open(theirs, "rb") as its_input, open(os.devnull, "r+b", buffering=0) as nowhere:
            self.stdin = open(ours, "wb")  # noqa: SIM115 - whoever has the box closes it
            held = [msvcrt.get_osfhandle(file.fileno()) for file in (its_input, nowhere, *([said] if said else []))]
            for handle in held:
                os.set_handle_inheritable(handle, True)
            name, *rights = (ctypes.create_string_buffer(sid, len(sid)) for sid in (container, READS_THE_LIBRARY, READS_SYSTEM_SETTINGS))
            its_rights = (_SidAndMore * len(rights))(*(_SidAndMore(ctypes.cast(right, ctypes.c_void_p), 4) for right in rights))
            attributes = {
                _HANDLES: (wintypes.HANDLE * len(held))(*held),
                _RIGHTS: _Rights(ctypes.cast(name, ctypes.c_void_p), ctypes.cast(its_rights, ctypes.c_void_p), len(rights), 0),
                _JOBS: (wintypes.HANDLE * 1)(self._job),
                _ALL_APPS: wintypes.DWORD(1),
                _CHILDREN: wintypes.DWORD(1),
                _MITIGATIONS: ctypes.c_uint64(_ALWAYS),
            }
            size = ctypes.c_size_t()
            _kernel.InitializeProcThreadAttributeList(None, len(attributes), 0, ctypes.byref(size))
            listed = ctypes.create_string_buffer(size.value)
            _asked(_kernel.InitializeProcThreadAttributeList(listed, len(attributes), 0, ctypes.byref(size)), "Windows did not lock the box")
            try:
                for kind, value in attributes.items():
                    _asked(_kernel.UpdateProcThreadAttribute(listed, 0, kind, ctypes.byref(value), ctypes.sizeof(value), None, None), "Windows did not lock the box")
                startup = _Startup(cb=ctypes.sizeof(_Startup), desktop=self._screen.name, flags=0x100, input=held[0], output=held[-1], error=held[1], attributes=ctypes.addressof(listed))
                started, words = _Started(), ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
                given = "".join(f"{name}={value}\0" for name, value in sorted(_environment(root).items(), key=lambda one: one[0].upper())) + "\0"
                flags = 0x80000 | 0x400 | 0x8  # with the attributes above, names in Unicode, no terminal
                _asked(_security.CreateProcessAsUserW(token, command[0], words, None, None, True, flags, ctypes.create_unicode_buffer(given, len(given)), str(root), ctypes.byref(startup), ctypes.byref(started)), "Windows did not start the locked box")
            except BaseException:
                self.stdin.close()
                raise
            finally:
                _kernel.DeleteProcThreadAttributeList(listed)
                if said:
                    os.set_handle_inheritable(held[-1], False)
        _kernel.CloseHandle(started.thread)
        self._process, self.pid = started.process, started.pid

    # How it goes

    def poll(self) -> int | None:
        with self._held:
            if self.returncode is None and _kernel.WaitForSingleObject(self._process, 0) == 0:
                code = wintypes.DWORD()
                _kernel.GetExitCodeProcess(self._process, ctypes.byref(code))
                self.returncode = code.value
            return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        until = None if timeout is None else time.monotonic() + timeout
        while self.poll() is None:
            if until is not None and time.monotonic() > until:
                raise subprocess.TimeoutExpired("the locked box", timeout or 0)
            time.sleep(0.004)
        return self.returncode or 0

    def _counted(self) -> tuple[_Limits, _Counted]:
        limits, counted = _Limits(), _Counted()
        _kernel.QueryInformationJobObject(self._job, 9, ctypes.byref(limits), ctypes.sizeof(limits), None)
        _kernel.QueryInformationJobObject(self._job, 8, ctypes.byref(counted), ctypes.sizeof(counted), None)
        return limits, counted

    def too_much(self) -> str:
        """What it took too much of: ``memory``, ``computing``, ``disk``, or nothing."""

        with self._held:
            if not self._over and self._job:
                limits, counted = self._counted()
                self.peak_bytes = limits.most_by_process
                if limits.most_by_process > self._memory - NEARLY:
                    self._over = "memory"
                elif counted.written - self._written > MAX_WRITTEN:
                    self._over = "disk"
                elif counted.ended:  # by the job itself, when its time was used up
                    self._over = "computing"
            return self._over

    def once_more(self) -> None:
        """Another drawing in the same box. What it wrote until now doesn't count for this one."""

        with self._held:
            if self._job:
                self._written = self._counted()[1].written

    def _watch(self) -> None:
        """Also while nobody waits for a drawing: a program may go on by itself in a box that is kept open."""

        while self.poll() is None:
            if self.too_much():
                self.kill()
            time.sleep(LOOK_SECONDS)

    def kill(self) -> None:
        with self._held:
            if self._job:
                _kernel.TerminateJobObject(self._job, 1)

    def close(self) -> None:
        """At once, and then nothing of it is left: neither the process nor what Windows held for it."""

        self.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.wait(10)
        self._watching.join(10)
        with self._held:
            self.too_much()  # as long as it can still be asked
            for handle in (self._job, self._process):
                if handle:
                    _kernel.CloseHandle(handle)
            self._job, self._process = None, None
            self._screen.close()
            self.returncode = 1 if self.returncode is None else self.returncode


def _environment(root: Path) -> dict[str, str]:
    """Nothing of yours is passed on: no key, no name. Windows itself needs the first ones, and Python the last one, to find its library."""

    system = os.environ.get("SYSTEMROOT", r"C:\Windows")
    # The library for sums would set a gigabyte aside for its threads, which counts here, and no drawing needs them.
    given = {"OPENBLAS_NUM_THREADS": "1", "SystemRoot": system, "windir": system, "SystemDrive": system[:2], "PATH": f"{system}\\System32"}
    # At import, threejs-materials asks platformdirs for a cache. Without its override it asks the Windows shell for a user profile the box cannot access.
    given["WIN_PD_OVERRIDE_LOCAL_APPDATA"] = str(root)
    return {**given, **{name: str(root) for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR", "APPDATA", "LOCALAPPDATA", "XDG_CACHE_HOME")}, "__PYVENV_LAUNCHER__": sys.executable}


# Taking it back


def lines() -> dict[Path, bool]:
    """Each folder that the box may have to read, and whether Open Maker's own line stands in its permissions."""

    return {path: _allows(path, READS_THE_LIBRARY) for path in (*sorted(library()), _settings_of_python()) if path}


def undo() -> None:
    """The permissions as they were, and nothing left of a container whose start was cut off."""

    with _opening:
        for path, there in lines().items():
            if there:
                _change(path, READS_THE_LIBRARY, 0, _REVOKE)
                if _as_we_write_it(path):
                    _change(path, EVERY_USER, 0, _REVOKE)
        _looked_at.clear()
    for left in Path(os.environ.get("LOCALAPPDATA") or "", "Packages").glob(f"{NAME}.*"):
        _profiles.DeleteAppContainerProfile(left.name)


def main(words: list[str]) -> int:
    if words not in ([], ["--undo"]):
        print("python -m open_maker.engine.box_windows [--undo]", file=sys.stderr)
        return 2
    if words:
        undo()
    for path, there in lines().items():
        print(f"{'the box may read it' if there else 'as it was':<22}{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
