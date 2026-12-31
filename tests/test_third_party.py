"""What we pass on of other people: nothing gets into an app that stands in no list, and the texts of the licences go along."""

from __future__ import annotations

import sys
import tarfile
import tomllib
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import in_the_apps  # noqa: E402

import third_party  # noqa: E402

ONLY_FOR_WORKING_ON_IT = {"basedpyright", "iniconfig", "nodejs-wheel-binaries", "pytest", "ruff", "zizmor"}  # no app has them


def test_each_text_is_there_and_belongs_to_somebody() -> None:
    named = {text for part in in_the_apps.parts() for text in part.get("texts", {})}
    assert {path.name for path in in_the_apps.TEXTS.glob("*.txt")} == named
    assert all(len((in_the_apps.TEXTS / name).read_text(encoding="utf-8")) > 400 for name in named)


def test_the_list_that_people_read_is_the_newest() -> None:
    assert in_the_apps.table() in (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")  # uv run python tools/third_party.py


def test_nanocct_lists_the_same_notice_on_every_system(tmp_path: Path) -> None:
    licences: set[str] = set()
    for extra in ("", " AND bzip2-1.0.6", " AND LicenseRef-Microsoft-VC-Runtime"):
        (tmp_path / "METADATA").write_text(f"License-Expression: Apache-2.0{extra}\n", encoding="utf-8")
        licences.add(third_party.licence_of("nanocct", metadata.Distribution.at(tmp_path).metadata))
    assert len(licences) == 1
    assert "third_party/nanocct-notice.txt" in licences.pop()


def test_nothing_on_this_computer_is_unknown() -> None:
    """A newer library may bring others inside it. Here that shows in the pull request, on every system that has an app, and not only in a finished app."""

    names = [f"site-packages/{file.as_posix()}" for one in metadata.distributions() if one.name.lower() not in ONLY_FOR_WORKING_ON_IT for file in one.files or [] if "Scripts" not in file.parts]  # these only start a package
    python = Path(sys.base_prefix)
    names += [path.relative_to(python).as_posix() for path in python.rglob("*") if path.is_file()]
    assert len(names) > 1000
    assert in_the_apps.unknown(names) == []
    assert in_the_apps.packages(names) <= in_the_apps.listed()


@pytest.mark.parametrize(
    ("name", "known"),
    [
        ("nanocct/.dylibs/libTKBRep.8.0.2.dylib", True),
        ("site-packages/nanocct/.dylibs/libFreeImage.dylib", True),
        ("site-packages/nanocct/.dylibs/libunknown.dylib", False),
        ("site-packages/nanocct/.dylibs/libraw.dylib", False),
        ("site-packages/nanocct.libs/libbz2-a1e77c99.so.1.0.6", True),
        ("shared.tgz/cache/archive-v0/x/nanocct.libs/libbz2-a1e77c99.so.1.0.6", True),
        ("site-packages/nanocct.libs/libbz2other-a1e77c99.so.1.0.6", False),
        ("site-packages/PIL/.dylibs/libz.1.3.1.zlib-ng.dylib", True),
        ("Lib/site-packages/cadquery_ocp_novtk.libs/FreeImage-cdc93a325d5d072e5fb5e9d45cff8d2e.dll", True),
        ("cache/archive-v0/x/cadquery_ocp_novtk.libs/libfreeimage-3-bcaddc28.18.0.so", True),
        ("site-packages/scipy.libs/libquadmath-96973f99-934c22de.so.0.0.0", True),
        ("libvulkan.so.1", True),
        ("python/DLLs/libcrypto-3-x64.dll", True),
        ("site-packages/numpy/_core/_multiarray_umath.cp314-win_amd64.pyd", True),  # of the package itself
        ("site-packages/scipy/linalg/_flapack.cpython-314-darwin.so", True),
        ("shared.tgz/cache/OCP/.dylibs/._libpng16.16.dylib", True),  # not a library
        ("site-packages/cadquery_ocp_novtk.libs/somebodys-0123456789abcdef0123456789abcdef.dll", False),
        ("OCP/.dylibs/libvtk.9.dylib", False),
        ("cadquery_ocp_novtk.libs/libsomebodys-0123abcd.so.1", False),
        ("resources/helper.exe", False),
    ],
)
def test_a_library_is_known_by_its_name_on_every_system(name: str, known: bool) -> None:
    assert (in_the_apps.unknown([name]) == []) is known


def test_an_app_with_something_that_nobody_knows_is_not_passed_on(tmp_path: Path) -> None:
    app = tmp_path / "app"
    (app / "third_party").mkdir(parents=True)
    for number in range(100):
        (app / f"{number}.py").touch()
    for path in in_the_apps.TEXTS.glob("*.txt"):
        (app / "third_party" / path.name).touch()
    assert in_the_apps.missing(app) == []

    (app / "third_party" / "occt-lgpl-2.1.txt").unlink()
    strange = tmp_path / "strange-1.0.dist-info"
    strange.mkdir()
    (strange / "METADATA").touch()
    (tmp_path / "libstrange.dylib").touch()
    with tarfile.open(app / "shared.tgz", "w:gz") as packed:
        packed.add(strange, "cache/strange-1.0.dist-info")
        packed.add(tmp_path / "libstrange.dylib", "cache/lib/libstrange.dylib")
    library, package, text = in_the_apps.missing(app)
    assert "libstrange.dylib is a library that stands in no list" in library
    assert "strange doesn't stand in THIRD_PARTY.md" in package and "occt-lgpl-2.1.txt isn't in the app" in text
    assert in_the_apps.missing(tmp_path / "nothing") != []


def test_the_apps_bring_the_texts_and_are_looked_through() -> None:
    for script in ("bring.mjs", "bring-windows.mjs"):
        assert "third_party" in (ROOT / "desktop" / "scripts" / script).read_text(encoding="utf-8")
    for place in ("tools/release.py", ".github/workflows/windows-installer.yml", ".github/workflows/linux-installer.yml"):
        assert "tools/in_the_apps.py" in (ROOT / place).read_text(encoding="utf-8")


def test_the_versions_in_the_list_are_those_that_we_use() -> None:
    versions = {part["name"].split(",")[0]: part.get("version") for part in in_the_apps.parts()}
    locked = {one["name"]: one.get("version") for one in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]}
    assert versions["nanocct"] == locked["nanocct"]
    assert versions["Open CASCADE Technology"] == ".".join(locked["nanocct"].split(".")[:3])
    assert not {"cadquery-ocp-novtk", "cadquery-ocp-proxy"} & locked.keys()
    assert versions["Electron"] in (ROOT / "desktop" / "package.json").read_text(encoding="utf-8")
    assert f"UV_VERSION={versions['uv']}" in (ROOT / "start").read_text(encoding="utf-8")
