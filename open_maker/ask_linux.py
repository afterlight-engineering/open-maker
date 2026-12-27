"""The window to choose a folder on Linux, as ``osascript`` is on a Mac and ``ask_windows.py`` on Windows. It is told the same:

    python -m open_maker.ask_linux "Which folder?" /home/maya ["Add this folder" ["A sentence that stands in it."]]

Linux has no window of its own for it. The desktops bring a small program: GNOME, and with it Ubuntu, brings ``zenity``, and KDE brings
``kdialog``. This becomes that program, so whoever ends this one closes its window as well. It writes the folder and ends with 0, with 1
when the person closes the window, and with something else when there could be no window.
"""

from __future__ import annotations

import os
import shutil
import sys

WHERE = "/usr/bin:/usr/local/bin:/bin"
NOTHING_THERE = 3


def command(what: str, begin: str, button: str = "", sentence: str = "", *, desktop: str = "", there: str = WHERE) -> list[str] | None:
    """What asks for it here, or nothing. ``button`` can't be said to either of them."""

    title = f"{what.rstrip('.?!')}. {sentence}" if sentence else what
    ways = {
        "zenity": ["--file-selection", "--directory", f"--title={title}", f"--filename={begin.rstrip('/')}/"],
        "kdialog": ["--title", title, "--getexistingdirectory", begin],
    }
    for name in sorted(ways, key=lambda one: (one == "kdialog") != ("KDE" in desktop.upper().split(":"))):
        if program := shutil.which(name, path=there):
            return [program, *ways[name]]
    return None


def main() -> int:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        print("There is no screen", file=sys.stderr)
        return NOTHING_THERE
    asks = command(*sys.argv[1:5], desktop=os.environ.get("XDG_CURRENT_DESKTOP", ""))
    if asks is None:
        print("There is neither zenity nor kdialog", file=sys.stderr)
        return NOTHING_THERE
    os.execv(asks[0], asks)  # noqa: S606 - a program of the system, by its whole path


if __name__ == "__main__":
    raise SystemExit(main())
