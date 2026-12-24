"""Which Open Maker runs: the one inside the app for Windows, or a newer one that came as an update.

It lies beside the libraries in the app (scripts/bring-windows.mjs), and `open-maker.pth` there lets Python ask `choose` at each start.
So whatever is started with this Python, by the app, by Open Maker itself or by an agent, finds the same one. The app itself starts

    python.exe -I -m open_maker_where <what Open Maker is told>

which is what the command `open-maker` is on a Mac (install.sh): a new version that did not start gives way to the one before it.

An update can't change this file, only a new app can. So it knows as little as possible of Open Maker:

    %LOCALAPPDATA%\\Open Maker\\program\\
        versions\\0.2.0-…\\    a version, as update_windows.py puts it there. `current` leads to the one in use, `previous` to the one before
        on-trial             "new" until it was started, "begun" until it has run, and empty from then on
        passed-over          the number of one that did not start, or that somebody went back from

Where `current` is missing or older, the one inside the app runs. It is always there.
"""

import contextlib
import os
import re
import sys
from pathlib import Path

INSIDE = Path(__file__).resolve().parents[3] / "app"


def number(folder: Path) -> int:
    """Of a release that we signed. 0 for anything else."""

    try:
        return int(re.search(r"^number ([0-9]{1,15})$", (folder / ".release").read_text(encoding="utf-8"), re.MULTILINE)[1])  # type: ignore[index]
    except (OSError, ValueError, TypeError):
        return 0


def version(folder: Path) -> str:
    found = re.search(r"^version (\S+)$", (folder / ".release").read_text(encoding="utf-8"), re.MULTILINE)
    return found[1] if found else ""


def home() -> Path | None:
    """Where updates lie. Nowhere, when this app was made from the code and not from a release, or when nobody wants one."""

    if not number(INSIDE):
        return None
    given = os.environ.get("OPEN_MAKER_HOME")
    if given is None and os.environ.get("LOCALAPPDATA"):
        given = os.path.join(os.environ["LOCALAPPDATA"], "Open Maker", "program")
    return Path(given) if given else None


def newest() -> Path:
    there = home()
    current = there / "current" if there else None
    # The folder itself and not the way to it: that leads elsewhere after the next update, while this one still runs.
    return current.resolve() if current and number(current) > number(INSIDE) and (current / "open_maker").is_dir() else INSIDE


def choose() -> Path:
    """For Python, at each start."""

    runs = os.environ.get("OPEN_MAKER_RUNS")  # what was started by an Open Maker is of the same version
    chosen = Path(runs) if runs and number(Path(runs)) else newest()
    sys.path[:] = [*(one for one in sys.path if not (Path(one) / "open_maker").is_dir()), str(chosen)]  # and no other one
    if there := home():
        os.environ["OPEN_MAKER_HOME"] = str(there)
    return chosen


def back(there: Path) -> None:
    """To the version before, or to the one inside the app when there is none."""

    current, previous = there / "current", there / "previous"
    (there / "passed-over").write_text(f"{number(current)}\n", encoding="utf-8")  # it isn't offered again
    os.rmdir(current)  # it only leads there: nothing behind it is touched
    if previous.exists():
        os.rename(previous, current)
    (there / "on-trial").write_text("", encoding="utf-8")


def main() -> int:
    there = home()
    os.environ.pop("OPEN_MAKER_RUNS", None)
    if there and newest() != INSIDE:
        with contextlib.suppress(OSError):
            how_far = (there / "on-trial").read_text(encoding="utf-8").strip()
            if how_far == "new":
                (there / "on-trial").write_text("begun\n", encoding="utf-8")
            elif how_far == "begun":
                failed = version(there / "current")
                back(there)
                print(f"Version {failed} did not start on this computer. Your designs are as they were.\nBack at version {version(newest())}.", flush=True)
    os.environ["OPEN_MAKER_RUNS"] = str(choose())
    from open_maker.__main__ import main as runs

    return runs()


if __name__ == "__main__":
    raise SystemExit(main())
