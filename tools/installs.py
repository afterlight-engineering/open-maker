"""Write the list of programs that Open Maker can install: for each system the address of its maker's file, and of a slicer also its size and
its checksum.

    uv run python tools/installs.py           compares the list with the newest releases, and ends with 1 when it is another one
    uv run python tools/installs.py --write   writes the new one. Look at it, try it, and send it in a pull request
    uv run python tools/installs.py --try     installs all of it for real, slices something, and removes the slicers again. Only for a computer of GitHub's:
                                              the AIs stay, because their own installers put them there

GitHub says the checksum of each file, and for Node.js its makers do. A release has to be a week old, as for every package of ours.
"""

from __future__ import annotations

import datetime
import json
import re
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from open_maker import github
from open_maker.__main__ import TRIAL
from open_maker.ai.known import agents
from open_maker.engine.errors import MakerError
from open_maker.jobs import Job
from open_maker.server import Maker

LIST = Path(__file__).resolve().parents[1] / "open_maker" / "installs" / "catalog.json"
A_WEEK = datetime.timedelta(days=7)
PRINTER = "Bambu Lab A1"  # both slicers know it
PROGRAMS: list[dict[str, Any]] = [
    {
        "id": "orcaslicer", "name": "OrcaSlicer", "kind": "slicer", "page": "https://www.orcaslicer.com", "repo": "OrcaSlicer/OrcaSlicer",
        "glibc": "2.38",  # without it the file for Linux doesn't start, so it is not offered there
        "files": {
            "windows-x64": ("zip", r"OrcaSlicer_Windows_V[\d.]+_x64_portable\.zip"),
            "mac-x64": ("dmg", r"OrcaSlicer_Mac_universal_V[\d.]+\.dmg"),
            "mac-arm64": ("dmg", r"OrcaSlicer_Mac_universal_V[\d.]+\.dmg"),
            "linux-x64": ("appimage", r"OrcaSlicer_Linux_AppImage_Ubuntu2404_V[\d.]+\.AppImage"),
        },
    },
    {
        "id": "bambu-studio", "name": "Bambu Studio", "kind": "slicer", "page": "https://bambulab.com/en/download/studio", "repo": "bambulab/BambuStudio",
        "glibc": "2.38", "older": ("appimage", r"BambuStudio_ubu(?:ntu)?22(?:\.04)?[-_]v[\d.]+(?:-\d+)?\.AppImage"),  # that one misses libtiff.so.5 on a newer Linux
        "files": {
            "windows-x64": ("zip", r"Bambu_Studio_(?:win-)?v[\d.]+(?:-\d+)?\.zip"),
            "mac-x64": ("dmg", r"Bambu_Studio_(?:mac-)?v[\d.]+(?:-\d+)?\.dmg"),
            "mac-arm64": ("dmg", r"Bambu_Studio_(?:mac-)?v[\d.]+(?:-\d+)?\.dmg"),
            "linux-x64": ("appimage", r"BambuStudio_ubu(?:ntu)?24(?:\.04)?[-_]v[\d.]+(?:-\d+)?\.AppImage"),
        },
    },
    {
        "id": "uv", "name": "uv", "kind": "runtime", "page": "https://docs.astral.sh/uv", "repo": "astral-sh/uv",
        "files": {
            "windows-x64": ("zip", r"uv-x86_64-pc-windows-msvc\.zip"),
            "mac-x64": ("tar", r"uv-x86_64-apple-darwin\.tar\.gz"),
            "mac-arm64": ("tar", r"uv-aarch64-apple-darwin\.tar\.gz"),
            "linux-x64": ("tar", r"uv-x86_64-unknown-linux-gnu\.tar\.gz"),
        },
    },
]  # fmt: skip
NODE = "https://nodejs.org/dist"
NODE_FILES = {"windows-x64": ("zip", "win-x64.zip"), "mac-x64": ("tar", "darwin-x64.tar.gz"), "mac-arm64": ("tar", "darwin-arm64.tar.gz"), "linux-x64": ("tar", "linux-x64.tar.gz")}
# Their makers' own installers, which always bring the newest version. OpenCode and Copilot CLI have none for Windows.
AIS: dict[str, dict[str, str]] = {
    "claude-code": {"unix": "https://claude.ai/install.sh", "windows": "https://claude.ai/install.ps1"},
    "codex": {"unix": "https://chatgpt.com/codex/install.sh", "windows": "https://chatgpt.com/codex/install.ps1"},
    "cursor": {"unix": "https://cursor.com/install", "windows": "https://cursor.com/install?win32=true"},
    "opencode": {"unix": "https://opencode.ai/install"},
    "copilot": {"unix": "https://gh.io/copilot-install"},
}
ASKS_NOTHING = {"codex": {"CODEX_NON_INTERACTIVE": "1"}}


def an_ai(name: str, its: dict[str, str]) -> dict[str, Any]:
    known = agents()[name]
    more = {"env": ASKS_NOTHING[name]} if name in ASKS_NOTHING else {}
    files = {system: {"url": its["unix"], **more} for system in ("mac-x64", "mac-arm64", "linux-x64")}
    if "windows" in its:
        files["windows-x64"] = {"url": its["windows"], **more}
    return {"id": name, "name": known.name, "kind": "ai", "page": known.get, "files": files}


def newest(one: dict[str, Any], today: datetime.datetime) -> dict[str, Any]:
    """Its newest release that is no trial and old enough, and that has a file for each system."""

    for release in json.loads(github.fetch(f"https://api.github.com/repos/{one['repo']}/releases?per_page=20")):
        made = [release["published_at"], *(asset["updated_at"] for asset in release["assets"])]
        if release["prerelease"] or release["draft"] or not release["assets"] or today - max(map(datetime.datetime.fromisoformat, made)) < A_WEEK:
            continue
        files = {}
        for system, (how, name) in {**one["files"], **({"older": one["older"]} if "older" in one else {})}.items():
            found = [asset for asset in release["assets"] if re.fullmatch(name, asset["name"])]
            if len(found) != 1 or not re.fullmatch(r"sha256:[0-9a-f]{64}", found[0]["digest"] or ""):
                break
            files[system] = {"how": how, "url": found[0]["browser_download_url"], "size": found[0]["size"], "sha256": found[0]["digest"].removeprefix("sha256:")}
        else:
            if "glibc" in one:
                files["linux-x64"] |= {"glibc": one["glibc"], **({"older": files.pop("older")} if "older" in files else {})}
            return {**{key: one[key] for key in ("id", "name", "kind", "page")}, "version": release["tag_name"].removeprefix("v"), "files": files}
    raise SystemExit(f"{one['name']} has no release that can be taken. Look at https://github.com/{one['repo']}/releases")


def node(today: datetime.datetime) -> dict[str, Any]:
    """The newest version with long-term support. Its makers say the checksums, in a file beside it."""

    for release in json.loads(github.fetch(f"{NODE}/index.json")):
        if not release["lts"] or today - datetime.datetime.fromisoformat(f"{release['date']}T00:00:00+00:00") < A_WEEK:
            continue
        version, files = release["version"], {}
        sums = {name: its for its, name in map(str.split, github.fetch(f"{NODE}/{version}/SHASUMS256.txt").decode().splitlines())}
        for system, (how, name) in NODE_FILES.items():
            url = f"{NODE}/{version}/node-{version}-{name}"
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as answer:
                files[system] = {"how": how, "url": url, "size": int(answer.headers["Content-Length"]), "sha256": sums[f"node-{version}-{name}"]}
        return {"id": "node", "name": "Node.js", "kind": "runtime", "page": "https://nodejs.org", "version": version.removeprefix("v"), "files": files}
    raise SystemExit("Node.js has no version that can be taken. Look at https://nodejs.org")


def slices(maker: Maker, slicer: str) -> str:
    """A small block, through all of Open Maker: it is drawn in the locked box, and the slicer makes G-code of it."""

    design = maker.designs.new("Trial")
    maker.designs.add(design, maker.engine.draw(TRIAL), "Trial")
    maker.slicers.installed()
    maker.post("/api/printer", {"name": PRINTER})
    asked = {"design": design.id, "number": 1, "slicer": slicer, "printer": PRINTER, "material": "PLA"}
    asked["filament_profile"] = next(one["name"] for one in maker.post("/api/printing/filaments", asked)["filaments"] if one["material"] == "PLA")
    done = maker.post("/api/printing/slice", asked)
    return f"{done['layers']} layers, {done['grams']} g"


def try_all() -> None:
    """As a person would: one after the other, and each has to be there and say its version."""

    with tempfile.TemporaryDirectory() as folder:
        maker = Maker(Path(folder) / "designs", Path(folder) / "settings")
        installs, failed = maker.installs, []

        def over(name: str) -> dict[str, Any]:
            last = ""
            while True:
                now = next(one for one in installs.all() if one["id"] == name)
                state = (now["job"] or {}).get("state", "")
                if state != last:
                    print(f"  {state or 'done'}", flush=True)
                    last = state
                if state in ("", "failed"):
                    return now
                time.sleep(0.2)

        try:
            for one in installs.all():
                print(one["name"], flush=True)
                if one["here"] and one["kind"] != "runtime":
                    print("  is here already")
                    continue
                if one["here"]:  # GitHub's computers bring Node.js, and a person who has it gets none from us. Here it is tried all the same
                    try:
                        installs._install(*installs._wanted(one["id"]), Job("install", {}))
                    except MakerError as exc:
                        failed.append(f"{one['name']}: {exc}")
                        continue
                else:
                    installs.start(one["id"])
                now = over(one["id"])
                if now["job"] or not now["here"]:
                    failed.append(f"{one['name']}: {(now['job'] or {}).get('says', 'it is not here')}")
                elif now["ours"]:
                    if one["kind"] == "slicer":
                        try:
                            print(f"  sliced: {slices(maker, one['name'])}", flush=True)
                        except MakerError as exc:
                            failed.append(f"{one['name']} doesn't slice: {exc}")
                    installs.remove(one["id"])
                    if over(one["id"])["ours"]:
                        failed.append(f"{one['name']} could not be removed")
        finally:
            maker.slicing.close()
            maker.engine.close()
            maker.folder.close()
    if failed:
        raise SystemExit("\n".join(failed))


def main() -> None:
    if "--try" in sys.argv[1:]:
        return try_all()
    now = datetime.datetime.now(datetime.UTC)
    text = json.dumps([*(newest(one, now) for one in PROGRAMS), *(an_ai(name, its) for name, its in AIS.items()), node(now)], indent=2) + "\n"
    if "--write" in sys.argv[1:]:
        LIST.write_text(text, encoding="utf-8", newline="\n")
    elif LIST.read_text(encoding="utf-8") != text:
        raise SystemExit("There are newer ones. `uv run python tools/installs.py --write` takes them.")
    print("The list has the newest ones.")


if __name__ == "__main__":
    main()
