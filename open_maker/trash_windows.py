"""Into the Recycle Bin of Windows: a program of its own, as ``/usr/bin/trash`` is on a Mac.

    python -m open_maker.trash_windows "C:\\Users\\maya\\Open Maker\\cable-clip-3f9a1c"

It writes where each one lies now, and ends with 0 when all of them are in the bin. A drive without a bin, a USB stick for example,
is the reason that this is so long: Windows would delete there for good and say nothing. So it is asked before each one whether it
goes into the bin, and if it doesn't, it stays where it is.
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Any

from .ask_windows import ITEM, _call, _id, called

OPERATION, ITS_KIND = "3ad05575-8857-4850-9277-11b85bdb8e09", "947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8"
# The place of each function in the table of IFileOperation (shobjidl_core.h), and in that of who listens to it.
ADVISE, SET_FLAGS, DELETE, PERFORM = 3, 5, 18, 21
BEFORE_DELETING, AFTER_DELETING = 11, 12
QUIET = 0x4 | 0x10 | 0x200 | 0x400  # no window, no question
INTO_THE_BIN = 0x40 | 0x80000
TO_BE_RECYCLED = 0x80  # what Windows says of one that goes into the bin
STOP = 0x80004004 - 2**32

_LONG, _WORD, _THING, _TEXT = ctypes.c_long, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_wchar_p
# What Windows hands to each of the functions of IFileOperationProgressSink, behind the object itself.
_HEARS: list[tuple[Any, ...]] = [
    (_THING, _THING), (), (),  # who are you, one more, one less
    (), (_LONG,),
    (_WORD, _THING, _TEXT), (_WORD, _THING, _TEXT, _LONG, _THING),
    (_WORD, _THING, _THING, _TEXT), (_WORD, _THING, _THING, _TEXT, _LONG, _THING),
    (_WORD, _THING, _THING, _TEXT), (_WORD, _THING, _THING, _TEXT, _LONG, _THING),
    (_WORD, _THING), (_WORD, _THING, _LONG, _THING),
    (_WORD, _THING, _TEXT), (_WORD, _THING, _TEXT, _TEXT, _WORD, _LONG, _THING),
    (ctypes.c_uint, ctypes.c_uint), (), (), (),
]  # fmt: skip


class _Listens:
    """Hears of each one before it goes, and where it went."""

    def __init__(self) -> None:
        self.went: list[str] = []
        does = {0: self._it_is_me, 1: lambda _me: 1, 2: lambda _me: 1, BEFORE_DELETING: self._before, AFTER_DELETING: self._after}
        self._functions = [ctypes.WINFUNCTYPE(_LONG, _THING, *hears)(does.get(at, lambda *_: 0)) for at, hears in enumerate(_HEARS)]
        self._table = (_THING * len(_HEARS))(*(ctypes.cast(one, _THING) for one in self._functions))
        self._object = _THING(ctypes.addressof(self._table))
        self.itself = _THING(ctypes.addressof(self._object))

    def _it_is_me(self, me: int, _kind: int, answer: int) -> int:
        ctypes.cast(answer, ctypes.POINTER(_THING))[0] = me
        return 0

    def _before(self, _me: int, flags: int, _item: int) -> int:
        return 0 if flags & TO_BE_RECYCLED else STOP

    def _after(self, _me: int, _flags: int, _item: int, _how: int, now: int | None) -> int:
        if now:
            self.went.append(called(_THING(now)))
        return 0


def throw(paths: list[str], flags: int = QUIET | INTO_THE_BIN) -> list[str]:
    """Where they lie now."""

    ole, shell = ctypes.OleDLL("ole32"), ctypes.OleDLL("shell32")
    ole.CoInitializeEx(None, 2)
    operation, listens = _THING(), _Listens()
    ole.CoCreateInstance(_id(OPERATION), None, 0x17, _id(ITS_KIND), ctypes.byref(operation))
    _call(operation, SET_FLAGS, _WORD(flags))
    if _call(operation, ADVISE, listens.itself, ctypes.pointer(_WORD())) < 0:
        raise OSError("Nobody could look at what goes where")
    for path in paths:
        item = _THING()
        shell.SHCreateItemFromParsingName(_TEXT(path), None, _id(ITEM), ctypes.byref(item))
        _call(operation, DELETE, item, _THING())
    _call(operation, PERFORM)
    return listens.went


if __name__ == "__main__":
    given = [os.path.abspath(one) for one in sys.argv[1:]]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(*throw(given), sep="\n")
    sys.exit(any(os.path.lexists(one) for one in given))
