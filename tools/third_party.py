"""Write THIRD_PARTY.md, and the licence texts of what is built into the page.

    uv run python tools/third_party.py

It reads what is installed, so run it after `uv sync` and `npm ci`, and again whenever a library changes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tomllib
from importlib import metadata
from pathlib import Path

import in_the_apps

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "web" / "public" / "licences.txt"
KNOWN = {  # looked up by hand, where a package does not say it in a way that can be read
    "agent-client-protocol": "Apache-2.0",
    "ocpsvg": "Apache-2.0",
    "pillow": "MIT-CMU; holds libjpeg-turbo, libwebp, zlib and others, each with a licence of its own",
    "webgl-constants": "MIT",
    # The Linux wheel also bundles the system libraries listed in the nanocct notice.
    "nanocct": "Apache-2.0 AND LGPL-2.1-only WITH OCCT-exception-1.0 AND Unicode-3.0 AND dtoa AND LicenseRef-FlexLexer AND MIT AND LicenseRef-Khronos-khrplatform AND Bitstream-Vera AND FTL AND FreeImage AND Zlib AND libpng-2.0 AND libpng-1.6.35 AND LicenseRef-IJG-libjpeg-10 AND libtiff AND BSD-2-Clause AND BSD-3-Clause; on Linux also HPND-sell-variant AND LicenseRef-libpng-1.6.34 AND bzip2-1.0.6 AND LicenseRef-libuuid",
    "numpy": "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0; holds OpenBLAS (BSD-3-Clause) and libgfortran (GPL-3.0 with the runtime exception), and on Windows a runtime file by Microsoft",
    "scipy": "BSD-3-Clause; holds libgfortran and libgcc (GPL-3.0 with the runtime exception) and libquadmath (LGPL-2.1)",
}
ONLY_ELSEWHERE = {  # by hand, too: this list is written and compared on Macs, which don't fetch them
    "colorama": "BSD-3-Clause. Only on Windows",
    "pypdfium2": "BSD-3-Clause or Apache-2.0; holds PDFium (BSD-3-Clause and Apache-2.0) and what that is made of. Only on Windows and Linux",
}


def python_packages() -> list[tuple[str, str, str, str]]:
    found = []
    for package in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]:
        name = package["name"]
        if name in ONLY_ELSEWHERE:
            found.append((name, package["version"], ONLY_ELSEWHERE[name], f"https://pypi.org/project/{name}/"))
            continue
        try:
            about = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            continue  # for another system, or for the tests
        if name == "open-maker" or name in DEV:
            continue
        found.append((name, package["version"], licence_of(name, about), f"https://pypi.org/project/{name}/"))
    return found


DEV = {"pytest", "ruff", "basedpyright", "nodejs-wheel-binaries", "zizmor", "iniconfig", "pluggy", "packaging"}


def licence_of(name: str, about: metadata.PackageMetadata) -> str:
    if name in KNOWN:
        return KNOWN[name]
    if about.get("License-Expression"):
        return about["License-Expression"]
    classifiers = [line.rsplit(" :: ", 1)[-1] for line in about.get_all("Classifier") or [] if line.startswith("License ::")]
    said = " ".join((about.get("License") or "").split())
    return "; ".join(classifiers) or (said if 0 < len(said) < 60 else "see its page")


def page_packages() -> list[tuple[str, str, str, str, str]]:
    """What stands in the page's program, with the text of its licence."""

    listed = subprocess.run([shutil.which("npm") or "npm", "ls", "--omit=dev", "--all", "--parseable"], cwd=ROOT / "web", capture_output=True, text=True, check=False).stdout
    found = {}
    for line in listed.splitlines()[1:]:
        folder = Path(line)
        about = json.loads((folder / "package.json").read_text(encoding="utf-8"))
        if about["name"].startswith("@types/"):
            continue  # only for writing the program, never in it
        text = next((path.read_text(encoding="utf-8", errors="replace") for path in sorted(folder.iterdir()) if re.match(r"(licen[cs]e|copying|ofl)", path.name, re.I) and path.is_file()), "")
        by_hand = ROOT / "tools" / "licences" / f"{about['name'].replace('/', '-')}.txt"  # from its repository, when its package leaves it out
        if not text and by_hand.is_file():
            text = by_hand.read_text(encoding="utf-8")
        found[about["name"], about["version"]] = (about["name"], about["version"], str(about.get("license") or KNOWN.get(about["name"], "see its page")), f"https://www.npmjs.com/package/{about['name']}", text.strip())
    return [found[key] for key in sorted(found)]


def table(rows: list[tuple[str, str, str, str]]) -> str:
    return "| | Version | Licence |\n| --- | --- | --- |\n" + "\n".join(f"| [{name}]({link}) | {version} | {licence} |" for name, version, licence, link in rows)


def plugins() -> str:
    """Those whose pages lie in this repository."""

    listed = json.loads((ROOT / "open_maker" / "marketplace" / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))["plugins"]
    rows = [
        f"| [{one['name']}]({one['homepage']}/tree/{one['source']['sha']}) | {one['author']['name']} | {one['license']} |"
        for one in listed
        if one.get("metadata", {}).get("on_from_the_start")
    ]
    return "| | By | Licence |\n| --- | --- | --- |\n" + "\n".join(rows)


def main() -> None:
    page = page_packages()
    TEXTS.parent.mkdir(exist_ok=True)
    TEXTS.write_text("What is built into this page, and the licences of its makers.\n\n" + "\n\n".join(f"{'=' * 80}\n{name} {version} ({licence})\n{link}\n\n{text or 'Its package holds no licence text. Its licence is the one named above.'}" for name, version, licence, link, text in page) + "\n", encoding="utf-8")
    (ROOT / "THIRD_PARTY.md").write_text(
        "# What Open Maker builds on\n\nThank you to everybody who made these. This list is written by `tools/third_party.py`.\n\n"
        "## Fetched when it is installed\n\nThey are not part of this repository. Whoever installs Open Maker in the Terminal fetches them with `uv` from their makers, in exactly these versions. The apps for Mac, Windows and Linux bring them along, with the texts of their licences.\n\n"
        "The drawing itself is done by [Open CASCADE Technology](https://github.com/Open-Cascade-SAS/OCCT) (LGPL-2.1 with the Open CASCADE exception). It comes inside the package nanocct, in the Terminal from PyPI, and in the apps already packed. "
        "Open Maker doesn't change it. It is a file of its own, so you may replace it with a version of yours.\n\n"
        f"{table(python_packages())}\n\nBesides these: [Python](https://www.python.org) (PSF License) and [uv](https://github.com/astral-sh/uv) (MIT or Apache-2.0).\n\n"
        "## How they go together with our licence\n\nOpen Maker is under the [AGPL-3.0](LICENSE). Nearly all of these libraries may be used with it as they are. For two things there is a permission in [PERMISSIONS.md](PERMISSIONS.md):\n\n"
        "- **Microsoft's own files** on Windows, such as `msvcp140.dll` and `vcomp140.dll`, which nanocct, numpy, Python and Electron bring. They aren't open source.\n"
        "- **FreeImage,** which we take under its own licence. Its makers also offer it under the GPL-3.0, which goes together with the AGPL-3.0.\n\n"
        "## Inside the packages and the apps\n\nThese lie inside the packages above, or come with the apps. Their own packages often leave out the texts of the licences, so we keep them in [`third_party`](third_party), and both apps bring them along. "
        "The names lead to the source code, where we know it of exactly this version. If one of these addresses stops working, write to hello@afterlight.engineering, and we send you the source code of the parts under the LGPL.\n\n"
        f"{in_the_apps.table()}\n\n"
        "## In the page\n\nThese libraries make the page, or come with those that do. Only a part of them ends up in it. The full texts are in [`licences.txt`](web/public/licences.txt), which Open Maker serves at `/licences.txt`.\n\n"
        f"{table([row[:4] for row in page])}\n\n"
        "## Colours of filaments\n\nThe colours, materials and temperatures in [`filaments.json`](open_maker/filaments/filaments.json) come from [SpoolmanDB](https://github.com/Donkie/SpoolmanDB) by Donkie and everybody who added to it ([MIT](open_maker/filaments/LICENCE-SpoolmanDB.txt)). "
        "They were compared with the [Open Filament Database](https://openfilamentdatabase.org) by SimplyPrint and everybody who added to it (MIT), from which nothing was taken, and with the makers' own pages: [how far they agree](docs/filaments.md). "
        "The names of makers and colours belong to those makers, who have nothing to do with Open Maker.\n\n"
        "## Printers\n\nThe names and sizes in [`printers.json`](open_maker/printers/printers.json) were put together for Open Maker from the makers' own pages: [where each is from](docs/printers.md). No file of a slicer is in it. "
        "The names of makers and printers belong to those makers, who have nothing to do with Open Maker.\n\n"
        "## Plugins\n\nThese are on from the start, so their pages come with Open Maker, in [`marketplace/theirs`](open_maker/marketplace/theirs). They are unchanged, and the text of each licence lies beside them.\n\n"
        f"{plugins()}\n\nAll others on the list are fetched only when you install them, and each keeps its own licence.\n",
        encoding="utf-8",
    )
    print(f"{len(page)} in the page, {len(python_packages())} fetched")


if __name__ == "__main__":
    main()
