"""Verify the publisher of a Mac slicer and limit the files it can change."""

import subprocess
from pathlib import Path

from ...engine.errors import MakerError

_PUBLISHERS = {
    "OrcaSlicer": ("com.orcaslicer.OrcaSlicer", "XQK7C38HH5"),
    "Bambu Studio": ("com.bambulab.bambu-studio", "T3UBR9Y3B2"),
}
_RULES = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "WORK")) (literal "/dev/null"))
(deny file-read-data (subpath "/Users"))
(allow file-read* (subpath (param "APP")) (subpath (param "WORK")))
"""


def verify(name: str, executable: Path) -> None:
    bundle = executable.parents[2]
    identifier, team = _PUBLISHERS[name]
    requirement = f'anchor apple generic and identifier "{identifier}" and certificate leaf[subject.OU] = "{team}"'
    error = MakerError(422, "slicer_signature", f"Open Maker couldn't verify {name}. Reinstall the signed app from its publisher.")
    if executable.resolve() != executable or bundle.suffix != ".app":
        raise error
    try:
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "-R=" + requirement, str(bundle)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        raise error from None


def sandbox(executable: Path, work: Path) -> list[str]:
    return ["/usr/bin/sandbox-exec", "-D", f"WORK={work.resolve()}", "-D", f"APP={executable.parents[2]}", "-p", _RULES]
