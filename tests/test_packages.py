"""What we take from others is locked: to one version, to the checksum of its file, and to the place that it comes from."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda one: one.stem)
def test_github_runs_only_what_is_locked(workflow: Path) -> None:
    says = workflow.read_text(encoding="utf-8")
    for used in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", says, re.MULTILINE):
        assert used.startswith("./") or re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", used), f"{used} needs the whole number of its commit. Somebody can move a name like v7."
    for line in says.splitlines():
        runs = line.split("#")[0]
        assert not re.search(r"\bnpm (?:i|install|add|update)\b", runs), f"“{runs.strip()}” may bring something newer. Use npm ci."
        assert "uv sync" not in runs or "--locked" in runs, f"“{runs.strip()}” needs --locked."


@pytest.mark.parametrize("folder", ["web", "desktop"])
def test_every_package_of_npm_has_its_checksum_and_comes_from_npm(folder: str) -> None:
    packages = json.loads((ROOT / folder / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    for name, one in packages.items():
        assert not name or (one["resolved"].startswith("https://registry.npmjs.org/") and one["integrity"].startswith("sha512-")), name


@pytest.mark.parametrize("folder", ["web", "desktop"])
def test_a_package_of_npm_has_to_be_a_week_old(folder: str) -> None:
    says = dict(line.split("=", 1) for line in (ROOT / folder / ".npmrc").read_text(encoding="utf-8").splitlines() if line and line[0] != "#")
    assert int(says["min-release-age"]) >= 7 and says["save-exact"] == "true"
    assert folder == "desktop" or says["ignore-scripts"] == "true"


def test_every_package_of_python_has_its_checksum_and_comes_from_pypi() -> None:
    for one in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]:
        if one["name"] == "open-maker":
            continue
        assert one["source"] == {"registry": "https://pypi.org/simple"}, one["name"]
        files = [*([one["sdist"]] if "sdist" in one else []), *one.get("wheels", [])]
        assert files and all(file["hash"].startswith("sha256:") and file["url"].startswith("https://files.pythonhosted.org/") for file in files), one["name"]
