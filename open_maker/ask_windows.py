"""Windows' own window to choose a folder: a program of its own, as ``osascript`` is on a Mac.

    python -m open_maker.ask_windows "Which folder?" "C:\\Users\\maya" ["Add this folder" ["A sentence that stands in it."]]

It writes the folder and ends with 0. When the person closes the window it writes nothing and ends with 1, and with 2 when there
could be no window. ``folder.py`` starts it, so nothing that goes wrong in here takes Open Maker along.
"""

from __future__ import annotations

import ctypes
import sys
import uuid
from typing import Any

FOLDERS = 0x20 | 0x40 | 0x800 | 0x8  # only folders, only real ones, only those that are there, and this program stays where it is
CLOSED = 0x800704C7 - 2**32  # "The operation was canceled by the user"
IN_FRONT, NO_BUTTON, POPUP = 0x8, 0x80, 0x80000000
DIALOG, ITS_KIND, ITEM = "dc1c5a9c-e88a-4dde-a5a1-60f82a20aef7", "d57c7288-d4ad-4768-be02-9d969532d960", "43826d1e-e718-42ee-bc55-a1e261c37bfe"
MORE_IN_IT = "e6fdd21a-163f-4975-9c8c-a69f1ba37034"
# The place of each function in the tables of IFileOpenDialog, IFileDialogCustomize and IShellItem (shobjidl_core.h).
AS_ANOTHER, SHOW, SET_OPTIONS, SET_FOLDER, SET_TITLE, SET_BUTTON, GET_RESULT, ADD_TEXT, GET_NAME = 0, 3, 9, 12, 17, 18, 20, 11, 5
A_PATH = 0x80058000


def _call(thing: ctypes.c_void_p, which: int, *given: Any) -> int:
    table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *(type(one) for one in given))(table[which])(thing, *given)


def _id(said: str) -> ctypes.Array:
    return ctypes.create_string_buffer(uuid.UUID(said).bytes_le, 16)


def called(item: ctypes.c_void_p) -> str:
    """Where a thing of the Explorer lies."""

    name = ctypes.c_wchar_p()
    if _call(item, GET_NAME, ctypes.c_ulong(A_PATH), ctypes.pointer(name)) < 0 or not name.value:
        raise OSError("Windows does not say where it lies")
    return name.value


def ask(what: str, begin: str, button: str = "", sentence: str = "") -> str | None:
    ole, shell, user = ctypes.OleDLL("ole32"), ctypes.OleDLL("shell32"), ctypes.WinDLL("user32")
    user.CreateWindowExW.restype = ctypes.c_void_p
    user.CreateWindowExW.argtypes = (ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong, *(ctypes.c_int,) * 4, *(ctypes.c_void_p,) * 4)
    user.SetForegroundWindow.argtypes = (ctypes.c_void_p,)
    user.SetProcessDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
    user.SetProcessDpiAwarenessContext(-4)  # sharp letters on every screen
    ole.CoInitializeEx(None, 2)
    dialog, item = ctypes.c_void_p(), ctypes.c_void_p()
    ole.CoCreateInstance(_id(DIALOG), None, 1, _id(ITS_KIND), ctypes.byref(dialog))
    _call(dialog, SET_OPTIONS, ctypes.c_ulong(FOLDERS))
    _call(dialog, SET_TITLE, ctypes.c_wchar_p(what))
    if button:
        _call(dialog, SET_BUTTON, ctypes.c_wchar_p(button))
    more = ctypes.c_void_p()
    if sentence and _call(dialog, AS_ANOTHER, ctypes.cast(_id(MORE_IN_IT), ctypes.c_void_p), ctypes.pointer(more)) >= 0:
        _call(more, ADD_TEXT, ctypes.c_ulong(1), ctypes.c_wchar_p(sentence))
    try:
        shell.SHCreateItemFromParsingName(ctypes.c_wchar_p(begin), None, _id(ITEM), ctypes.byref(item))
        _call(dialog, SET_FOLDER, item)
    except OSError:
        pass  # then it opens where Windows likes
    # The person is in the browser, and a window of another program would open behind it. This one is never seen, and stands in
    # front of all others together with the dialog that belongs to it.
    middle = user.GetSystemMetrics(0) // 2, user.GetSystemMetrics(1) // 2
    owner = ctypes.c_void_p(user.CreateWindowExW(IN_FRONT | NO_BUTTON, "Static", what, POPUP, *middle, 0, 0, None, None, None, None))
    user.SetForegroundWindow(owner)
    answer = _call(dialog, SHOW, owner)
    if answer == CLOSED:
        return None
    chosen = ctypes.c_void_p()
    if answer < 0 or _call(dialog, GET_RESULT, ctypes.pointer(chosen)) < 0:
        raise OSError(f"The window ended with {answer & 0xFFFFFFFF:#x}")
    return called(chosen)


if __name__ == "__main__":
    try:
        found = ask(*sys.argv[1:5])
    except (OSError, TypeError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    if found is None:
        sys.exit(1)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(found)
