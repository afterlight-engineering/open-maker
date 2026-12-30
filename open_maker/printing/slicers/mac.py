"""Verify the publisher of a Mac slicer and limit the files it can change."""

import hashlib
import os
import subprocess
from functools import lru_cache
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


def _stamp(bundle: Path) -> bytes:
    # A directory timestamp alone misses edits inside profiles and frameworks.
    digest = hashlib.sha256()

    def visit(folder: str) -> None:
        with os.scandir(folder) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                # Directory listings on Windows can lag behind the file itself.
                info = os.stat(entry.path, follow_symlinks=False)
                digest.update(repr((entry.path, info.st_dev, info.st_ino, info.st_mode, info.st_size,
                                    info.st_mtime_ns, info.st_ctime_ns)).encode())
                if entry.is_dir(follow_symlinks=False):
                    visit(entry.path)

    visit(str(bundle))
    return digest.digest()


@lru_cache(maxsize=2)
def _verified(name: str, executable: Path, stamp: bytes) -> None:
    verify(name, executable)
    if _stamp(executable.parents[2]) != stamp:
        raise MakerError(409, "slicing_changed", f"{name} changed while being checked. Try again.")


def verify_metadata(name: str, executable: Path) -> None:
    """Reuse only successful checks for reading metadata. Always verify again before execution."""
    if executable.resolve() != executable or executable.parents[2].suffix != ".app":
        return verify(name, executable)
    try:
        _verified(name, executable, _stamp(executable.parents[2]))
    except (OSError, RecursionError):
        verify(name, executable)


def sandbox(executable: Path, work: Path) -> list[str]:
    return ["/usr/bin/sandbox-exec", "-D", f"WORK={work.resolve()}", "-D", f"APP={executable.parents[2]}", "-p", _RULES]
