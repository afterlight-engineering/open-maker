"""What npm gets with a release: the small file behind `npx open-maker`, out of the archive that we signed.

    python3 tools/to_npm.py v0.1.7 package

`.github/workflows/npm.yml` runs this when a release is published, and nobody presses anything after that. So it takes nothing from the
repository. It takes the release with that tag the way a stranger does, looks at the signature of its list, at the number in there and
at the checksum of the archive, and puts the folder `npm` of that archive into `package`. The key is on the computer of whoever answers
for the releases. Without it, nobody who got into the repository can make anything that comes through here.

It tells the workflow `new=yes`, or `new=no` when npm has this number already. It publishes nothing itself, and needs only Python.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

RELEASES = "https://github.com/afterlight-engineering/open-maker/releases/download"
REGISTRY = "https://registry.npmjs.org/open-maker"
STARTER = Path(__file__).resolve().parents[1] / "npm" / "open-maker.js"
TAG = re.compile(r"v((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))\Z", re.ASCII)
FILES = {"LICENSE", "README.md", "open-maker.js", "package.json"}
MOST = 100_000_000  # letters of one file. The archive has two million
PAUSES = (5, 15, 40)  # seconds. Right after a release, GitHub doesn't always have its files yet


def fetched(address: str) -> bytes:
    for pause in (*PAUSES, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "open-maker"}), timeout=20) as answer:  # noqa: S310 - only the addresses above
                content = answer.read(MOST + 1)
            if len(content) > MOST:
                raise SystemExit(f"{address} is much too large. Nothing goes to npm.")
            return content
        except OSError as exc:  # also what a server refuses
            if pause is None:
                raise SystemExit(f"{address} could not be fetched: {exc}. Nothing goes to npm.") from exc
            time.sleep(pause)
    raise AssertionError


def our_key() -> str:
    return re.search(r'^export const SIGNED_BY = "([^"]+)";$', STARTER.read_text(encoding="utf-8"), re.MULTILINE)[1]  # type: ignore[index]


def signed_list(where: str, signed_by: str) -> list[list[str]]:
    """The lines of the list of this release, once our signature says that it is ours."""

    said = fetched(f"{where}/latest")
    with tempfile.TemporaryDirectory(prefix="open-maker-npm-") as held:
        signers, signature = Path(held) / "signers", Path(held) / "latest.sig"
        signers.write_text(f"{signed_by}\n", encoding="utf-8")
        signature.write_bytes(fetched(f"{where}/latest.sig"))
        asked = [shutil.which("ssh-keygen") or "ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", "open-maker", "-n", "open-maker-release", "-s", str(signature)]
        if subprocess.run(asked, input=said, capture_output=True, check=False).returncode:
            raise SystemExit("The list of this release is not signed by us. Nothing goes to npm.")
    return [line.split(" ") for line in said.decode("utf-8").splitlines()]


def package(tag: str, releases: str, signed_by: str) -> tuple[str, dict[str, bytes]]:
    """The number of this release and the files for npm, exactly as they were signed."""

    if not (named := TAG.match(tag)):
        raise SystemExit("The tag of a release looks like v0.1.7. Nothing goes to npm.")
    version = named[1]
    lines = signed_list(f"{releases}/{tag}", signed_by)
    if [line[1:] for line in lines if line[0] == "version"] != [[version]]:  # somebody put an older list of ours under a new tag
        raise SystemExit(f"What is signed there is another version than {version}. Nothing goes to npm.")
    archive = f"open-maker-{version}.tar.gz"
    content = fetched(f"{releases}/{tag}/{archive}")
    if [line[1:] for line in lines if line[0] == "file" and line[-1] == archive] != [[hashlib.sha256(content).hexdigest(), archive]]:
        raise SystemExit(f"{archive} is not the one that we signed. Nothing goes to npm.")
    folder, files = f"open-maker-{version}/npm/", {}
    with tarfile.open(fileobj=io.BytesIO(content), mode="r:gz") as inside:
        for one in inside:
            if one.isfile() and one.name.startswith(folder):
                files[one.name.removeprefix(folder)] = inside.extractfile(one).read()  # type: ignore[union-attr]
    if set(files) != FILES:
        raise SystemExit(f"The folder for npm holds {', '.join(sorted(files)) or 'nothing'}, and not what it should. Nothing goes to npm.")
    about = json.loads(files["package.json"])
    if (about["name"], about["version"]) != ("open-maker", version):
        raise SystemExit(f"The package says that it is {about['name']} {about['version']}, and not {version}. Nothing goes to npm.")
    return version, files


def is_new(version: str, registry: str) -> bool:
    """Whether npm lacks this number. It never goes back: whoever types `npx open-maker` gets the newest one of us."""

    def parts(number: str) -> list[int]:
        return [int(part) for part in number.split("-")[0].split(".")]

    known = json.loads(fetched(registry))
    if version in known["versions"]:
        return False
    if parts(known["dist-tags"]["latest"]) > parts(version):
        raise SystemExit(f"npm has {known['dist-tags']['latest']} already, and {version} is older. Nothing goes to npm.")
    return True


def main(tag: str, into: Path, releases: str = RELEASES, registry: str = REGISTRY, signed_by: str = "") -> None:
    version, files = package(tag, releases, signed_by or our_key())
    new = is_new(version, registry)
    into.mkdir()
    for name, content in files.items():
        (into / name).write_bytes(content)
    (into / "open-maker.js").chmod(0o755)
    print(f"{version} is signed by us, and new for npm." if new else f"npm has {version} already, so there is nothing to do.")
    if said := os.environ.get("GITHUB_OUTPUT"):
        with open(said, "a", encoding="utf-8") as tells:
            tells.write(f"new={'yes' if new else 'no'}\n")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], Path(sys.argv[2]))
