"""What the apps for Mac, Windows and Linux carry of other people, and the texts of their licences.

    uv run python tools/in_the_apps.py --fetch          brings the texts that third_party/parts.toml names, each from its maker
    uv run python tools/in_the_apps.py <app or folder>  looks through an app that was made

The second one complains about every library that stands neither in that list nor in THIRD_PARTY.md, and about every text that the app
lacks. So nothing gets into an app that nobody knows of. It reads only names, also of what lies packed in the app.
"""

from __future__ import annotations

import fnmatch
import re
import sys
import tarfile
import tomllib
import urllib.request
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path, PurePosixPath
from typing import Any

from build_rays import TARGETS

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "third_party"
LIBRARY = re.compile(r"\.(dylib|dll|exe|node)$|\.so(\.\d+)*$")
# A part that is compiled into a package lies in that package's own folder, and the package stands in THIRD_PARTY.md.
OF_A_PACKAGE = re.compile(r"(?:^|/)(?:site-packages|lib-dynload|archive-v0/[^/]+)/(?!.*(?:\.libs|\.dylibs)/)(?!.*\.(?:dylib|dll|exe)$)")
PACKAGE = re.compile(r"(?:^|/)([A-Za-z0-9_.]+)-[^/-]+\.dist-info/METADATA$")


def parts() -> list[dict[str, Any]]:
    return tomllib.loads((TEXTS / "parts.toml").read_text(encoding="utf-8"))["part"]


def bare(name: str) -> str:
    """``libpng16.16.dylib``, ``libpng16-<checksum>.dll`` and ``libpng16-<short checksum>.so.16.58.0`` are all ``png16``."""

    name = re.sub(r"-[0-9a-f]{32}(?=\.)", "", PurePosixPath(name).name.lower())
    name = re.sub(r"(-[0-9a-f]{8})+(?=\.)", "", name)
    name = LIBRARY.sub("", name)
    name = re.sub(r"^lib(?=.)", "", name)
    return re.sub(r"(\.\d+)+$", "", name) or name


def unknown(names: Iterable[str]) -> list[str]:
    """Those of these files that are a library which nobody has written down. macOS packs a file's attributes beside it, as `._` and its name."""

    known = [pattern for part in parts() for pattern in part.get("files", [])] + ["3mf", "pdfium"]  # these two stand under their packages
    libraries = {name for name in names if LIBRARY.search(name) and not OF_A_PACKAGE.search(name) and "/._" not in f"/{name}"}
    # Compiled from our own open_maker/parts/trace.c when the release is packed.
    libraries = {name for name in libraries if not name.endswith(tuple(f"/open_maker/parts/trace-{target}.so" for target in TARGETS))}
    return sorted(name for name in libraries if not any(fnmatch.fnmatch(bare(name), pattern) for pattern in known))


def packages(names: Iterable[str]) -> set[str]:
    return {re.sub(r"[-_.]+", "-", found[1]).lower() for name in names if (found := PACKAGE.search(name))}


def listed() -> set[str]:
    """The packages in THIRD_PARTY.md or in our list, and Open Maker itself."""

    text = (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")
    return {re.sub(r"[-_.]+", "-", name).lower() for name in re.findall(r"^\| \[([^]]+)\]\(https://pypi\.org/", text, re.MULTILINE)} | {name for part in parts() for name in part.get("packages", [])} | {"open-maker"}


def inside(folder: Path) -> Iterator[str]:
    """The names of all files of an app, and of those that are packed in it."""

    for path in sorted(folder.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        name = path.relative_to(folder).as_posix()
        yield name
        if name.endswith((".tgz", ".tar.gz")):
            with tarfile.open(path) as packed:
                yield from (f"{name}/{one.name}" for one in packed if one.isfile())
        elif name.endswith("libraries.zip"):
            with zipfile.ZipFile(path) as packed:
                yield from (f"{name}/{one}" for one in packed.namelist())


def missing(folder: Path) -> list[str]:
    """Everything that isn't as it should be in this app, in sentences."""

    names = list(inside(folder))
    if len(names) < 100:
        return [f"There is no app in {folder}."]
    texts = {text for part in parts() for text in part.get("texts", {})}
    lies = {PurePosixPath(name).name for name in names if "/third_party/" in f"/{name}"}
    return [
        *(f"{name} is a library that stands in no list. Whose is it? Write it into third_party/parts.toml." for name in unknown(names)),
        *(f"The package {name} doesn't stand in THIRD_PARTY.md." for name in sorted(packages(names) - listed())),
        *(f"The text third_party/{text} isn't in the app." for text in sorted(texts - lies)),
    ]


def table() -> str:
    rows = []
    for part in parts():
        texts = " ".join(f"[{number}](third_party/{text})" for number, text in enumerate(part.get("texts", {}), 1))
        where = part["of"] + (f", only on {part['on']}" if "on" in part else "")
        rows.append(f"| [{part['name']}]({part['source']}) | {part.get('version', '')} | {where} | {part['licence']} | {texts} |")
    return "| | Version | Part of | Licence | Text |\n| --- | --- | --- | --- | --- |\n" + "\n".join(rows)


def fetch() -> None:
    for part in parts():
        for name, address in part.get("texts", {}).items():
            with urllib.request.urlopen(address, timeout=60) as answer:
                text = answer.read().decode("utf-8", "replace").replace("\r\n", "\n")
            if len(text) < 400:
                raise SystemExit(f"{address} holds no licence.")
            (TEXTS / name).write_text(text, encoding="utf-8", newline="\n")
            print(f"{len(text):6} letters  {name}")


def main() -> None:
    if sys.argv[1:] == ["--fetch"]:
        return fetch()
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if wrong := missing(Path(sys.argv[1])):
        raise SystemExit("\n".join(wrong))
    print("Everything in this app stands in our lists, and the texts of its licences lie in it.")


if __name__ == "__main__":
    main()
