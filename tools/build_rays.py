# /// script
# requires-python = ">=3.12"
# dependencies = ["ziglang==0.15.2"]
# ///
"""Build the same four small libraries on every release host. No compiler is needed to install the app."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TARGETS = ("aarch64-macos", "x86_64-macos", "x86_64-linux", "x86_64-windows-gnu")


def build(folder: Path) -> None:
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        shutil.copyfile(Path(__file__).resolve().parents[1] / "open_maker/parts/trace.c", work / "trace.c")
        for target in TARGETS:
            library = f"trace-{target}.so"
            subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", target, "-O3", "-ffp-contract=off", "-nostdlib", "-shared", "-s", "-fno-ident", "-o", library, "trace.c"], cwd=work, check=True)
            shutil.copyfile(work / library, folder / library)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
