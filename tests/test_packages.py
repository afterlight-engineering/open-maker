"""What we take from others is locked: to one version, to the checksum of its file, and to the place that it comes from."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
EXACT_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
EXACT_PY = re.compile(r"^([A-Za-z0-9_.-]+)==(\d+(?:\.\d+)*)$")
SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _uv_version_in_start() -> str:
    match = re.search(r"^UV_VERSION=(\S+)$", (ROOT / "start").read_text(encoding="utf-8"), re.MULTILINE)
    assert match, "start needs an exact UV_VERSION."
    return match.group(1)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda one: one.stem)
def test_github_runs_only_what_is_locked(workflow: Path) -> None:
    says = workflow.read_text(encoding="utf-8")
    for used in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", says, re.MULTILINE):
        assert used.startswith("./") or re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", used), f"{used} needs the whole number of its commit. Somebody can move a name like v7."
    for line in says.splitlines():
        runs = line.split("#")[0]
        assert not re.search(r"\bnpm (?:i|install|add|update)\b", runs), f"“{runs.strip()}” may bring something newer. Use npm ci."
        assert "npm ci" not in runs or "--ignore-scripts" in runs, f"“{runs.strip()}” needs --ignore-scripts."
        assert "uv sync" not in runs or "--locked" in runs, f"“{runs.strip()}” needs --locked."
        if match := re.search(r"\bnpm audit\b.*--omit=dev\b.*--prefix\s+(\S+)", runs):
            folder = match.group(1)
            pkg = json.loads((ROOT / folder / "package.json").read_text(encoding="utf-8"))
            assert pkg.get("dependencies"), f"“{runs.strip()}” checks nothing because {folder}/package.json has no dependencies."

    # Every setup-uv step checks hashes and uses the same uv version as `start`.
    uv_version = _uv_version_in_start()
    for block in re.split(r"(?m)^\s*- uses:\s*astral-sh/setup-uv@\S+", says)[1:]:
        step = re.split(r"\n\s*- (?:name|uses|run):", block, maxsplit=1)[0]
        assert "require-checksums: true" in step, f"{workflow.name}: setup-uv needs require-checksums: true."
        assert (f'version: "{uv_version}"' in step) or (f'UV: "{uv_version}"' in says and "version: ${{ env.UV }}" in step), (
            f"{workflow.name}: setup-uv version must match UV_VERSION={uv_version} in start."
        )

    # Any curl download in a workflow must force HTTPS and verify a SHA-256 checksum.
    for match in re.finditer(r"^\s*curl\b.*$", says, re.MULTILINE):
        cmd = match.group(0)
        assert "--proto '=https'" in cmd, f"{workflow.name}: curl needs --proto '=https': {cmd.strip()}"
        after = says[match.end() : match.end() + 400]
        assert "sha256sum" in after or "shasum -a 256" in after, f"{workflow.name}: curl download needs a sha256 checksum check."


@pytest.mark.parametrize("folder", ["web", "desktop"])
def test_every_package_of_npm_has_its_checksum_and_comes_from_npm(folder: str) -> None:
    lock = json.loads((ROOT / folder / "package-lock.json").read_text(encoding="utf-8"))
    assert lock.get("lockfileVersion") == 3, folder
    packages = lock["packages"]
    for name, one in packages.items():
        if not name:
            continue
        assert not one.get("link"), f"{folder}: {name} must not be a local symlink."
        assert one["resolved"].startswith("https://registry.npmjs.org/"), name
        assert one["integrity"].startswith("sha512-"), name


@pytest.mark.parametrize("folder", ["web", "desktop"])
def test_npm_manifests_pin_exact_versions_matching_their_lockfile(folder: str) -> None:
    pkg = json.loads((ROOT / folder / "package.json").read_text(encoding="utf-8"))
    lock_packages = json.loads((ROOT / folder / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    root_lock = lock_packages[""]
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        for name, spec in pkg.get(section, {}).items():
            assert EXACT_SEMVER.fullmatch(spec), f"{folder}/package.json: {name} must be pinned to an exact version, not {spec!r}."
            assert root_lock.get(section, {}).get(name) == spec, f"{folder}/package-lock.json root specifier for {name} does not match package.json."
            locked = lock_packages.get(f"node_modules/{name}", {}).get("version")
            assert locked == spec, f"{folder}: {name} is {spec} in package.json but {locked} in package-lock.json."


@pytest.mark.parametrize("folder", ["web", "desktop"])
def test_a_package_of_npm_has_to_be_a_week_old(folder: str) -> None:
    says = dict(line.split("=", 1) for line in (ROOT / folder / ".npmrc").read_text(encoding="utf-8").splitlines() if line and line[0] != "#")
    assert int(says["min-release-age"]) >= 7 and says["save-exact"] == "true"
    assert says["ignore-scripts"] == "true", f"{folder}/.npmrc must disable install scripts."


def test_desktop_release_script_ignores_npm_scripts() -> None:
    script = (ROOT / "desktop" / "release.sh").read_text(encoding="utf-8")
    assert not re.search(r"\bnpm (?:i|install|add|update)\b", script)
    assert "npm ci --ignore-scripts" in script
    assert "node node_modules/electron/install.js" in script


def test_the_app_of_a_release_is_signed_and_notarized_or_it_isnt_released() -> None:
    script = (ROOT / "desktop" / "release.sh").read_text(encoding="utf-8")
    signed = json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))["scripts"]["mac-signed"]
    config = (ROOT / "desktop" / "signed.yml").read_text(encoding="utf-8").splitlines()
    assert "npm run --silent mac-signed" in script and "APPLE_KEYCHAIN_PROFILE=open-maker" in script
    assert "--config signed.yml" in signed and "sign-here" not in signed
    assert "OPEN_MAKER_SIGN=1 npm run bring" in signed  # Apple looks into the package of Python and the libraries, too
    for line in ["extends: electron-builder.yml", "forceCodeSigning: true", "  identity: Wular Ltd (4C47K5GYAK)", "  hardenedRuntime: true", "  notarize: true"]:
        assert line in config
    assert 'grep -q "source=Notarized Developer ID"' in script  # electron-builder only warns when it can't notarize


def test_every_package_of_python_has_its_checksum_and_comes_from_pypi() -> None:
    for one in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]:
        if one["name"] == "open-maker":
            continue
        assert one["source"] == {"registry": "https://pypi.org/simple"}, one["name"]
        files = [*([one["sdist"]] if "sdist" in one else []), *one.get("wheels", [])]
        assert files and all(file["hash"].startswith("sha256:") and file["url"].startswith("https://files.pythonhosted.org/") for file in files), one["name"]


def test_pyproject_pins_exact_versions_matching_uv_lock() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    locked = {one["name"]: one["version"] for one in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"] if "version" in one}

    for section, items, check_lock in [
        ("build-system.requires", pyproject["build-system"]["requires"], False),
        ("tool.uv.build-constraint-dependencies", pyproject["tool"]["uv"]["build-constraint-dependencies"], False),
        ("project.dependencies", pyproject["project"]["dependencies"], True),
        ("dependency-groups.dev", pyproject["dependency-groups"]["dev"], True),
    ]:
        for req in items:
            base = req.split(";", 1)[0].strip()
            match = EXACT_PY.fullmatch(base)
            assert match, f"pyproject.toml ({section}): {req!r} must pin an exact version with ==."
            if check_lock:
                name = match.group(1).lower().replace("_", "-")
                assert locked.get(name) == match.group(2), f"pyproject.toml pins {name}=={match.group(2)}, but uv.lock has {locked.get(name)}."


def test_start_scripts_use_frozen_lock_and_checksummed_uv() -> None:
    start = (ROOT / "start").read_text(encoding="utf-8")
    sums = re.findall(r"uv_sum=([0-9a-f]+)", start)
    assert len(sums) == 3 and all(SHA256.fullmatch(s) for s in sums), "start must pin SHA-256 checksums for all three uv archives."
    assert '"$uv" sync --frozen' in start
    assert "--proto '=https'" in start and "--https-only" in start

    start_cmd = (ROOT / "start.cmd").read_text(encoding="utf-8")
    assert "uv sync --frozen" in start_cmd


def test_zero_dependency_packages_stay_empty() -> None:
    npm_pkg = json.loads((ROOT / "npm" / "package.json").read_text(encoding="utf-8"))
    for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies", "scripts"):
        assert not npm_pkg.get(section), f"npm/package.json must stay dependency-free and script-free, found {section}."

    claude_dir = ROOT / "claude-plugin"
    assert not (claude_dir / "package.json").exists() and not (claude_dir / "package-lock.json").exists()
    server_js = (claude_dir / "server.mjs").read_text(encoding="utf-8")
    imports = re.findall(r"""from\s+["']([^"']+)["']""", server_js)
    assert imports and all(mod.startswith("node:") for mod in imports), f"claude-plugin/server.mjs may only import node: built-ins, found {imports}."


def test_dependabot_waits_a_week_for_every_ecosystem() -> None:
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^\s*- package-ecosystem:\s*", text)[1:]
    found: set[tuple[str, str]] = set()
    for block in blocks:
        eco = re.match(r"(\S+)", block)
        directory = re.search(r"directory:\s*(\S+)", block)
        cooldown = re.search(r"default-days:\s*(\d+)", block)
        assert eco and directory and cooldown, f"dependabot.yml entry missing ecosystem, directory, or cooldown: {block.strip()}"
        assert int(cooldown.group(1)) >= 7, f"dependabot.yml cooldown for {eco.group(1)} ({directory.group(1)}) must be at least 7 days."
        found.add((eco.group(1), directory.group(1)))
    assert found >= {("github-actions", "/"), ("npm", "/web"), ("npm", "/desktop"), ("uv", "/")}


def test_marketplace_plugins_pin_exact_commits() -> None:
    marketplace = json.loads((ROOT / "open_maker" / "marketplace" / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    for plugin in marketplace["plugins"]:
        sha = plugin.get("source", {}).get("sha", "")
        assert SHA40.fullmatch(sha), f"marketplace.json: {plugin['name']} must pin a 40-char commit sha, got {sha!r}."


def test_windows_only_zips_libraries_in_the_lock() -> None:
    # one-file.py removes each directory after packing it. A stale name stops the Windows build.
    script = (ROOT / "desktop/scripts/bring-windows.mjs").read_text(encoding="utf-8")
    names = re.search(r'"one-file\.py"\), libraries, ([^\]]+)\]', script)
    assert names, "Check the list of packages given to one-file.py."
    zipped = {name.lower().replace("_", "-") for name in json.loads(f"[{names[1]}]")}
    locked = {one["name"] for one in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]}
    assert zipped and not zipped - locked, f"Windows expects packages missing from uv.lock: {sorted(zipped - locked)}"
