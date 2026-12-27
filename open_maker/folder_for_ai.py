"""A folder that somebody lets their AI look into: which one, what is in it, and one file out of it.

The person chooses it in the computer's own window, so no page and no AI can name one. After that:

* only what lies inside it is found. Every link is followed to its end first, and refused when that is somewhere else
* nothing is ever written, moved or started
* what is hidden, and what looks like a key or a password, is neither listed nor read, also when it is asked for by name
* a folder that holds everything, such as your home folder, can't be chosen

Windows knows more ways around such rules than a Mac, so there it is stricter: no link is followed at all, not even to look where
it leads, because one can lead to another computer, which would then be told who you are.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from collections import deque
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from .engine.errors import MakerError
from .system import LINUX, OWN_WINDOW, SYSTEM_NAME, WINDOWS

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _final = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
    _final.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
else:
    import fcntl

MAX_LISTED, MAX_DEPTH, MAX_LOOKED_AT = 300, 6, 20_000
CHOOSE_SECONDS = 280
OSASCRIPT = "/usr/bin/osascript"  # tests put a stand-in here, and for OWN_WINDOW: no test ever opens a window
TITLE, BUTTON = "Add a folder", "Add this folder"
SENTENCE = "Your AI may read what is in this folder, for this design only. It can’t change anything there."
# macOS shows a panel's message now under its title and now in place of it. So both say what the window is for, and the
# sentence for the person stands in the window itself, below the list of folders.
WINDOW = """
ObjC.import("AppKit");
function run([title, sentence, button, begin]) {
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
  const panel = $.NSOpenPanel.openPanel;
  panel.canChooseFiles = false;
  panel.canChooseDirectories = true;
  panel.allowsMultipleSelection = false;
  panel.title = title;
  panel.message = `${title} for your AI`;
  panel.prompt = button;
  panel.directoryURL = $.NSURL.fileURLWithPath(begin);
  const words = $.NSTextField.wrappingLabelWithString(sentence);
  words.frame = $.NSMakeRect(20, 8, 520, 36);
  const foot = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, 560, 52));
  foot.addSubview(words);
  panel.accessoryView = foot;
  panel.accessoryViewDisclosed = true;
  app.activateIgnoringOtherApps(true);
  const pressed = Number(panel.runModal);
  panel.orderOut(null);
  return JSON.stringify(pressed === 1 ? { chosen: ObjC.unwrap(panel.URL.path) } : pressed === 0 ? { chosen: null } : {});
}
"""

# Of the system, or of everything at once. The first ones also with all that is in them.
_SYSTEMS = ("/System", "/Library", "/Applications", "/usr", "/bin", "/sbin", "/dev", "/etc", "/opt", "/cores", "/private/etc", "/private/var/db", "/private/var/root")
_SYSTEMS_OF_LINUX = ("/usr", "/bin", "/sbin", "/dev", "/etc", "/opt", "/boot", "/lib", "/lib32", "/lib64", "/proc", "/root", "/snap", "/sys", "/var")  # and /run, but for the disks that lie in it
_ALL_OF_IT = ("/", "/Users", "/home", "/private", "/private/var", "/private/tmp", "/tmp", "/Volumes", "/media", "/mnt", "/run", "/run/media", "/srv")  # noqa: S108 - to refuse them
# Folders of the cloud lie in the Library, although they are ordinary ones. Only what is inside them can be chosen.
_CLOUDS = (("Library", "Mobile Documents", "com~apple~CloudDocs"), ("Library", "CloudStorage"))

# Not worth a look: what programs put there for themselves.
_MACHINES = {"node_modules", "bower_components", "__pycache__", "venv", "site-packages", "deriveddata", "pods"}
_PACKETS = (".app", ".bundle", ".framework", ".photoslibrary", ".musiclibrary", ".tvlibrary", ".sparsebundle", ".xcodeproj", ".agilekeychain", ".opvault", ".keychain")
_KEYS = (".pem", ".key", ".p8", ".p12", ".pfx", ".ppk", ".jks", ".keystore", ".kdb", ".kdbx", ".keychain", ".keychain-db", ".gpg", ".pgp", ".asc", ".ovpn", ".1pif", ".1pux", ".env", ".mobileprovision")
_SHAPES = (".stl", ".3mf", ".obj", ".step", ".stp")  # “secret-box.stl” is a box
_SECRET = re.compile(
    r"^id_(rsa|dsa|ecdsa|ed25519)|^(authorized_keys|known_hosts|netrc|htpasswd)\b|^wallet\.(dat|json)$|credential|passw(or)?d|passwort|passphrase|secret"
    r"|(api|private|access|ssh|recovery)[-_ .]?keys?\b|(access|auth|bearer|refresh)[-_ .]?tokens?\b|(recovery|backup)[-_ .]?codes?\b|seed[-_ .]?phrase|service[-_ .]?account"
)
# Windows: what is hidden or belongs to the system, what leads elsewhere, and names that mean something else than a file.
_HIDDEN, _LEADS_ELSEWHERE = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM, 0x20000000
_ODD = re.compile(r'[<>:"|?*\x00-\x1f]|[. ]$|^(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])\s*(\.|$)', re.IGNORECASE)


def _not_let_in(what: str, there: str = "") -> MakerError:
    return MakerError(403, "not_allowed", f"{SYSTEM_NAME} doesn’t let Open Maker {what}.{there if SYSTEM_NAME == 'macOS' else ''}")


class Found(NamedTuple):
    path: str  # from the folder on, with slashes
    bytes: int


def choose(begin: Path, running: Callable[[subprocess.Popen[str]], None] = lambda _: None) -> Path | None:
    """The computer's own window for it, which opens at ``begin``. ``None`` when somebody closed it without choosing.

    Whatever else becomes of the window is said in a sentence, and it never stays behind on the screen.
    """

    if sys.platform != "darwin" and not (WINDOWS or LINUX):
        raise MakerError(501, "no_window", "A folder can only be added on a Mac, on Windows and on Linux for now.")
    failed = MakerError(502, "no_window", "The window for choosing a folder could not be shown, or it ended by itself. Nothing was added. You can try it again.")
    try:
        command = [*OWN_WINDOW, f"{TITLE} for your AI", str(begin), BUTTON, SENTENCE] if WINDOWS or LINUX else [OSASCRIPT, "-l", "JavaScript", "-e", WINDOW, TITLE, SENTENCE, BUTTON, str(begin)]
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", **hidden)
    except OSError as exc:
        raise failed from exc
    running(process)
    try:
        said, _ = process.communicate(timeout=CHOOSE_SECONDS)
        if WINDOWS or LINUX:  # ask_windows.py and ask_linux.py: 0 and the folder, or 1 when it was closed
            if process.returncode not in (0, 1) or (process.returncode == 0) != bool(said.strip()):
                raise failed
            return Path(said.removesuffix("\n")) if said else None
        chosen = json.loads(said)["chosen"]
        return Path(chosen) if chosen else None
    except subprocess.TimeoutExpired as exc:
        raise MakerError(504, "window_closed", "The window stood open for a long time, so Open Maker closed it. Nothing was added.") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise failed from exc
    finally:
        end(process)


def end(process: subprocess.Popen[str]) -> None:
    """Close the window. Asked first, so that macOS takes all of it off the screen."""

    for ends in (process.terminate, process.kill):
        if process.poll() is not None:
            return
        ends()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(2)


def allowed(folder: Path, *ours: Path) -> Path:
    """The folder with every link in its path resolved, or a ``MakerError`` that says why it can't be this one."""

    try:
        folder = folder.resolve(strict=True)
        home = Path.home().resolve()
        if not folder.is_dir():
            raise OSError
        os.scandir(folder).close()
    except PermissionError as exc:
        raise _not_let_in("into this folder", " You can change that in the System Settings, under Privacy & Security, Files and Folders.") from exc
    except OSError as exc:
        raise MakerError(404, "no_folder", "This folder is not there any more.") from exc
    everything = "This folder holds too much. Choose the one that has what belongs to this design."
    if _is_one(folder, _ALL_OF_IT) or _holds(folder, home) or any(_holds(folder, one.resolve()) or _holds(one.resolve(), folder) for one in ours):
        raise MakerError(422, "too_much", everything)
    if WINDOWS:
        return _allowed_on_windows(folder, home, everything)
    if LINUX and (any(_holds(Path(one), folder) for one in _SYSTEMS_OF_LINUX) or (_holds(Path("/run"), folder) and not _holds(Path("/run/media"), folder)) or _a_disk(folder)):
        raise MakerError(422, "not_this_one", "This folder belongs to the system, or is a whole disk. Choose one of your own in it.")
    if not LINUX and any(_holds(Path(one), folder) for one in _SYSTEMS):
        raise MakerError(422, "not_this_one", "This folder belongs to the system. Choose one of your own.")
    inside = PurePosixPath(folder.relative_to(home)) if _holds(home, folder) else PurePosixPath(folder)
    in_a_cloud = len(inside.parts) > 3 and any(inside.parts[: len(cloud)] == cloud for cloud in _CLOUDS)
    if (_holds(home / "Library", folder) and not in_a_cloud) or any(part.startswith(".") for part in inside.parts):
        raise MakerError(422, "not_this_one", "Settings and keys lie in there. Choose an ordinary folder.")
    return folder


def _a_disk(folder: Path) -> bool:
    """All of a disk that was plugged in, or the folder where those of one person lie."""

    return os.path.ismount(folder) or folder.parent in (Path("/media"), Path("/run/media"))


def _allowed_on_windows(folder: Path, home: Path, everything: str) -> Path:
    named = {name: Path(there).resolve() for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "OneDrive", "OneDriveConsumer", "OneDriveCommercial") if (there := os.environ.get(name))}
    if folder == Path(folder.anchor) or any(folder == there for name, there in named.items() if name.startswith("OneDrive")):  # a whole disk, or all of a cloud
        raise MakerError(422, "too_much", everything)
    if any(_holds(there, folder) for name, there in named.items() if not name.startswith("OneDrive")):
        raise MakerError(422, "not_this_one", "This folder belongs to the system. Choose one of your own.")
    top = home if _holds(home, folder) else Path(folder.anchor)
    on_the_way = [one for one in (folder, *folder.parents) if one != top and _holds(top, one)]
    if _holds(home / "AppData", folder) or any(one.name.startswith(".") or os.lstat(one).st_file_attributes & _HIDDEN for one in on_the_way):
        raise MakerError(422, "not_this_one", "Settings and keys lie in there. Choose an ordinary folder.")
    return folder


def _holds(outer: Path, inner: Path) -> bool:
    """Whether they are the same or one is in the other. A Mac doesn't tell large letters from small ones, nor two ways to write an ä."""

    out, into = ([unicodedata.normalize("NFC", part).casefold() for part in one.parts] for one in (outer, inner))
    return into[: len(out)] == out


def _is_one(folder: Path, of: tuple[str, ...]) -> bool:
    return str(folder).casefold() in {one.casefold() for one in of}


def private(path: PurePosixPath) -> bool:
    """Whether it is left alone, by its name or by the name of a folder on the way to it."""

    *folders, name = [part.casefold() for part in path.parts] or [""]
    if any(part.startswith(".") for part in (*folders, name)) or any(part in _MACHINES or part.endswith(_PACKETS) for part in folders):
        return True
    return name.endswith(_KEYS) or (not name.endswith(_SHAPES) and any(_SECRET.search(part) for part in (*folders, name)))


def files(root: Path) -> tuple[list[Found], bool]:
    """What can be read in it, the nearest first, and whether there is more than that."""

    found: list[Found] = []
    waiting, looked = deque([(root, PurePosixPath())]), 0
    more = False
    while waiting:
        folder, at = waiting.popleft()
        try:
            entries = sorted(os.scandir(folder), key=lambda one: one.name.casefold())
        except OSError as exc:
            if folder == root:
                raise MakerError(404, "no_folder", "The folder is not there any more. Ask the person to add it again.") from exc
            continue
        for one in entries:
            looked += 1
            if len(found) >= MAX_LISTED or looked > MAX_LOOKED_AT:
                return found, True
            path = at / one.name
            with contextlib.suppress(OSError):
                if one.is_symlink() or one.is_junction():  # what it leads to is found where it lies, if it lies in here
                    continue
                if WINDOWS and one.stat(follow_symlinks=False).st_file_attributes & _HIDDEN:
                    continue
                if one.is_dir(follow_symlinks=False):
                    if len(path.parts) >= MAX_DEPTH:
                        more = True
                    elif not private(path / "x"):
                        waiting.append((Path(one.path), path))
                elif one.is_file(follow_symlinks=False) and not private(path):
                    found.append(Found(path.as_posix(), one.stat(follow_symlinks=False).st_size))
    return found, more


def copy_out(root: Path, wanted: str, to: Path, most_bytes: int) -> str:
    """A copy of one file in ``root``, for whatever reads it next, and its path in there. Raises when it lies elsewhere."""

    not_there = MakerError(404, "no_file", "There is no such file here. `list_files` says which there are.")
    leads_out = MakerError(403, "leads_out", "This leads out of the folder that the person chose, so it can’t be read.")
    asked = PurePosixPath(wanted.replace("\\", "/") if WINDOWS else wanted)
    if not wanted or "\0" in wanted or asked.is_absolute() or ".." in asked.parts or private(asked):
        raise not_there
    if WINDOWS:
        _is_plain(root, asked, not_there, leads_out)
    try:
        real = (root / asked).resolve(strict=True)
        inside = PurePosixPath(real.relative_to(root))
        if private(inside) or len(inside.parts) > MAX_DEPTH:  # where a link leads to counts as well
            raise not_there
        file = os.open(real, os.O_RDONLY | (os.O_BINARY | os.O_NOINHERIT if WINDOWS else os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC))
    except ValueError as exc:
        raise leads_out from exc
    except PermissionError as exc:
        raise _not_let_in("read this file") from exc
    except (OSError, RuntimeError) as exc:  # gone, or links that lead in a circle
        raise not_there from exc
    try:
        about = os.fstat(file)
        # Asked once more of what is open now: somebody could have put a link there in between.
        where = _where(file)
        if not stat.S_ISREG(about.st_mode) or not _holds(root, where) or private(PurePosixPath(*where.parts[len(root.parts) :])):
            raise not_there
        if about.st_size > most_bytes:
            raise MakerError(413, "too_large", f"This file is larger than {most_bytes // 1_000_000} MB, so it isn’t read.")
        with to.open("wb") as copy:
            left = most_bytes
            while left > 0 and (piece := os.read(file, min(left, 1 << 20))):
                copy.write(piece)
                left -= len(piece)
    except OSError as exc:
        raise MakerError(500, "not_read", "This file could not be read.") from exc
    finally:
        os.close(file)
    return inside.as_posix()


def _is_plain(root: Path, asked: PurePosixPath, not_there: MakerError, leads_out: MakerError) -> None:
    """Whether Windows takes each part of it for a file or a folder of this name and nothing else. Nothing is followed for that."""

    at = root
    for part in asked.parts:
        if _ODD.search(part):  # “a.txt:b” is a second content of a.txt, “nul” is no file, and “a.pem.” is a.pem
            raise not_there
        at /= part
        try:
            about = os.lstat(at)
        except OSError as exc:
            raise not_there from exc
        if about.st_reparse_tag & _LEADS_ELSEWHERE:
            raise leads_out
        if about.st_file_attributes & _HIDDEN:
            raise not_there


def _where(file: int) -> Path:
    if WINDOWS:
        there = ctypes.create_unicode_buffer(32768)
        if not 0 < _final(msvcrt.get_osfhandle(file), there, len(there), 0) < len(there):
            raise OSError("Windows does not say where it lies")
        return Path(re.sub(r"^\\\\\?\\(UNC\\)?", lambda found: "\\\\" if found[1] else "", there.value))
    if hasattr(fcntl, "F_GETPATH"):
        return Path(os.fsdecode(fcntl.fcntl(file, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0")))
    return Path(os.readlink(f"/proc/self/fd/{file}"))
