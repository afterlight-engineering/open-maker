"""Make a release that is only for trying, signed with a key that is thrown away at once:

    uv run python tools/trial_release.py made

The app for Linux carries a signed release, and only one person has our key. So GitHub makes its app for a pull request from this one
(`.github/workflows/linux-installer.yml`). It holds the code as it is committed, with its own number. An Open Maker from it takes updates
from nobody: it trusts only the key that is gone. It is never published.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

import release


def make(out: Path, root: Path = release.ROOT) -> None:
    version = re.search(r'__version__ = "([^"]+)"', (root / release.NUMBER).read_text(encoding="utf-8"))
    if version is None:
        raise SystemExit(f"{release.NUMBER} names no version.")
    with tempfile.TemporaryDirectory() as folder:
        key, code = Path(folder, "key"), Path(folder, "code")
        subprocess.run(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "trial", "-f", str(key)], check=True)
        kind, letters, *_ = key.with_name("key.pub").read_text(encoding="utf-8").split()
        release.run("git", "clone", "--quiet", str(root), str(code), folder=root)
        installer = code / "install.sh"
        text, found = release.SIGNED_BY.subn(f"  signed_by='open-maker {kind} {letters}'", installer.read_text(encoding="utf-8"))
        if found != 1:
            raise SystemExit("install.sh doesn't say in one place whose signature counts.")
        installer.write_text(text, encoding="utf-8", newline="\n")
        release.run("git", "-c", "user.name=Trial", "-c", "user.email=trial@localhost", "commit", "--quiet", "--all", "--message", "Only for trying", folder=code)
        release.pack(code, version[1], ["Only for trying"], key, out.resolve())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    make(Path(sys.argv[1]))
