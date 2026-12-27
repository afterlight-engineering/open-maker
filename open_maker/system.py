"""What a Mac and Windows do each in their own way, and the box has nothing to do with: a lock on a file, whether a program
still runs, how to end one together with what it started, and where a program of the system lies."""

from __future__ import annotations

import contextlib
import os
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

WINDOWS, LINUX = sys.platform == "win32", sys.platform.startswith("linux")

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    class _Where(ctypes.Structure):
        _fields_ = [("internal", ctypes.c_size_t), ("high", ctypes.c_size_t), ("offset", wintypes.DWORD), ("offset_high", wintypes.DWORD), ("event", wintypes.HANDLE)]

    _kernel.LockFileEx.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
    _kernel.UnlockFileEx.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
    _kernel.OpenProcess.restype = wintypes.HANDLE
    _kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    _kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel.CloseHandle.argtypes = (wintypes.HANDLE,)

    class _Entry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
            ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260),
        ]  # fmt: skip

    _kernel.Process32FirstW.argtypes = _kernel.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
else:
    import fcntl


def path_now() -> list[str]:
    """The folders on the PATH as Windows keeps it. A program only knows the one from when it was started, so what was installed since is
    not on it. On a Mac nobody keeps one for all."""

    found: list[str] = []
    if sys.platform == "win32":  # written out, so that the check of the kinds of values understands it
        import winreg

        for whose, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), (winreg.HKEY_CURRENT_USER, "Environment")):
            with contextlib.suppress(OSError), winreg.OpenKey(whose, key) as kept:  # not everybody has one of their own
                found += winreg.ExpandEnvironmentStrings(str(winreg.QueryValueEx(kept, "Path")[0])).split(os.pathsep)
    return [folder for folder in found if folder]


def lock(file: int, *, alone: bool, wait: bool = False) -> bool:
    """Hold this file, ``alone`` or together with others who hold it that way. It is let go when the file is closed."""

    if WINDOWS:
        handle, place = msvcrt.get_osfhandle(file), _Where(offset_high=0x40000000)  # far behind anything that is in it
        _kernel.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(place))  # what this one held before; it would stand in its own way
        return bool(_kernel.LockFileEx(handle, 2 * alone + (not wait), 0, 1, 0, ctypes.byref(place)))
    try:
        fcntl.flock(file, (fcntl.LOCK_EX if alone else fcntl.LOCK_SH) | (0 if wait else fcntl.LOCK_NB))
    except OSError:
        return False
    return True


def patiently(change: Callable[[], Any], seconds: float = 2.0) -> Any:
    """Put a file or a folder in its place, or read one that is just being replaced. Windows refuses both while anybody else has it
    open, if only for a moment: another part of Open Maker, or a program that looks for viruses. So there it is tried again for a
    while. A Mac does it at once."""

    until = time.monotonic() + seconds
    while True:
        try:
            return change()
        except PermissionError:
            if not WINDOWS or time.monotonic() > until:
                raise
        time.sleep(0.01)


def put(path: Path, content: bytes, mode: int = 0o666) -> None:
    """The one way in which Open Maker keeps something of a person: all of it or nothing. It lies on the disk before it gets its name. Else a
    power cut could leave the new name on an empty file, and the old content would be gone, too."""

    beside = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with open(beside, "xb", opener=lambda name, how: os.open(name, how, mode)) as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        patiently(lambda: os.replace(beside, path))
    except OSError:
        beside.unlink(missing_ok=True)
        raise


def words_in(path: Path) -> str:
    """The text in a file that Open Maker writes anew now and then."""

    return patiently(lambda: path.read_text(encoding="utf-8"))


def runs(pid: int) -> None:
    """Raises ``ProcessLookupError`` when no program has this number. Python's own way for it would end that program on Windows."""

    if not WINDOWS:
        os.kill(pid, 0)
        return
    handle = _kernel.OpenProcess(0x100000, False, pid)
    if not handle:
        if ctypes.get_last_error() == 5:
            raise PermissionError(pid)
        raise ProcessLookupError(pid)
    try:
        if _kernel.WaitForSingleObject(handle, 0) == 0:
            raise ProcessLookupError(pid)
    finally:
        _kernel.CloseHandle(handle)


def parents() -> dict[int, int]:
    """Which program was started by which: the number of each, and of the one that started it."""

    if WINDOWS:
        found, entry = {}, _Entry(size=ctypes.sizeof(_Entry))
        shot = _kernel.CreateToolhelp32Snapshot(2, 0)
        more = _kernel.Process32FirstW(shot, ctypes.byref(entry))
        while more:
            found[entry.pid] = entry.parent
            more = _kernel.Process32NextW(shot, ctypes.byref(entry))
        _kernel.CloseHandle(shot)
        return found
    try:
        listed = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return {int(pid): int(parent) for pid, parent in (line.split() for line in listed.splitlines() if len(line.split()) == 2)}


def take_away(folder: Path, *, or_leave_it: bool = False) -> None:
    """All of a folder. On Windows a file that may only be read can't be deleted, and what came from a zip or from another computer often is one."""

    def again(does: Callable[..., Any], path: str, why: BaseException) -> None:
        if WINDOWS and isinstance(why, PermissionError) and not os.path.islink(path) and not os.path.isjunction(path):
            with contextlib.suppress(OSError):
                os.chmod(path, stat.S_IWRITE)
                return does(path)
        if not or_leave_it:
            raise why

    shutil.rmtree(folder, onexc=again)


def end(process: subprocess.Popen, seconds: float = 3) -> None:
    """Ask it to end, then make it. Together with what it started itself. On Windows there is no asking."""

    if WINDOWS:
        if process.poll() is None:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                subprocess.run([of_windows("taskkill.exe"), "/T", "/F", "/PID", str(process.pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False, creationflags=subprocess.CREATE_NO_WINDOW)
            with contextlib.suppress(OSError):
                process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(seconds)
        return
    for sign in (signal.SIGTERM, signal.SIGKILL):
        if process.poll() is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, sign)
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(seconds)


def end_tree(pid: int, *, strongly: bool, ended: bool) -> None:
    """The same for a program that something else waits for. ``ended``: it is gone itself, but what it started may still be there. Its group can
    be ended then, too. Windows only finds what belongs to a program while that one is there."""

    if not WINDOWS:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL if strongly else signal.SIGTERM)
    elif not ended:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run([of_windows("taskkill.exe"), "/T", "/F", "/PID", str(pid)], stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False, creationflags=subprocess.CREATE_NO_WINDOW)


def of_windows(*names: str) -> str:
    """A program of Windows itself, by its whole path: never one of the same name that lies somewhere else."""

    return str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", *names))


FILES = "the Explorer" if WINDOWS else "the program for your files" if LINUX else "Finder"  # what shows a person their files
SYSTEM_NAME = "Windows" if WINDOWS else "Linux" if LINUX else "macOS"
_A_PART_OF_US = (sys.executable, "-I", "-X", "utf8", "-m")
# What asks for a folder, and what throws something away: a program of its own, so nothing that goes wrong in there takes Open Maker along.
# On a Mac both are programs of macOS (folder.py).
OWN_WINDOW = (*_A_PART_OF_US, "open_maker.ask_linux" if LINUX else "open_maker.ask_windows")
OWN_TRASH = (*_A_PART_OF_US, "open_maker.trash_linux" if LINUX else "open_maker.trash_windows")
NO_WINDOW = "Install zenity, which shows it, or start Open Maker with --designs and the folder." if LINUX else "Start Open Maker with --designs and the folder."


def may_not_look(where: str) -> str:
    """What to say when the system keeps Open Maker out of a folder."""

    if WINDOWS or LINUX:
        return f"{SYSTEM_NAME} did not let Open Maker look into {where}. Choose another folder."
    return f"macOS did not let Open Maker look into {where}. Allow it in the System Settings, under Privacy & Security, Files & Folders, or choose another folder."


def ssh_keygen() -> str:
    """It looks at our signatures. A Mac and Windows bring it along, and so does Ubuntu (openssh-client)."""

    return of_windows("OpenSSH", "ssh-keygen.exe") if WINDOWS else "/usr/bin/ssh-keygen"
