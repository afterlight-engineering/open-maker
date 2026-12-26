"""Our own designs, as they come from our server: only signed, only whole, once, and then without internet too."""

from __future__ import annotations

import hashlib
import io
import json
import lzma
import subprocess
import threading
import time
import urllib.error
import zipfile
from collections.abc import Callable
from email.message import Message
from pathlib import Path

import pytest
from conftest import TRAY, draws
from test_parts import BOTH, box_and_lid

from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl
from open_maker.engine.native import Native
from open_maker.ours import FROM, KINDS, OurDesigns, fetch, kind_of, read_list
from open_maker.parts import named
from open_maker.settings import Settings
from open_maker.system import ssh_keygen

Get = Callable[[str, int], bytes]


@pytest.fixture(scope="module")
def shape(engine: Native) -> bytes:
    return lzma.compress(engine.draw(TRAY).stl)


class Shelf:
    """Our server, on a folder: a list, its signature and the files."""

    def __init__(self, folder: Path, shape: bytes) -> None:
        self.folder, self.asked = folder, list[str]()
        self.key = folder / "key"
        subprocess.run([ssh_keygen(), "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(self.key)], check=True)
        public = self.key.with_suffix(".pub").read_text(encoding="utf-8").split()
        self.signer = f"open-maker {public[0]} {public[1]}"
        self.files = {kind: f"{kind} of the tray".encode() for kind in KINDS} | {"program": TRAY.encode(), "shape": shape}
        self.sign([{"name": "tray", "title": "Desk tray", "colour": "Orange", "files": self.keep()}])

    def keep(self) -> dict[str, str]:
        named = {kind: hashlib.sha256(content).hexdigest() for kind, content in self.files.items()}
        for kind, content in self.files.items():
            (self.folder / f"{named[kind]}.{KINDS[kind]}").write_bytes(content)
        return named

    def sign(self, designs: list[dict], purpose: str = "open-maker-designs", **more: list[dict]) -> None:
        (self.folder / "list.json").write_text(json.dumps({"format": 1, "designs": designs, **more}), encoding="utf-8")
        (self.folder / "list.json.sig").unlink(missing_ok=True)
        subprocess.run([ssh_keygen(), "-q", "-Y", "sign", "-f", str(self.key), "-n", purpose, str(self.folder / "list.json")], check=True, capture_output=True)

    def get(self, url: str, most: int) -> bytes:
        name = url.removeprefix(f"{FROM}/")
        self.asked.append(name)
        try:
            return (self.folder / name).read_bytes()[:most]
        except OSError as exc:
            raise MakerError(502, "not_fetched", "Not there.") from exc


@pytest.fixture
def shelf(tmp_path: Path, shape: bytes) -> Shelf:
    (tmp_path / "server").mkdir()
    return Shelf(tmp_path / "server", shape)


@pytest.fixture
def ours(tmp_path: Path, shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> OurDesigns:
    monkeypatch.delenv("OPEN_MAKER_DESIGNS", raising=False)
    return OurDesigns(Settings(tmp_path / "settings"), shelf.get, shelf.signer)


@draws
def test_they_are_fetched_once_and_open_without_internet_afterwards(tmp_path: Path, ours: OurDesigns, shelf: Shelf) -> None:
    assert ours.state() == "missing" and ours.all() == []
    ours.look()
    assert ours.state() == "here" and [one["title"] for one in ours.all()] == ["Desk tray"]
    assert ours.picture("tray", "night") == b"night of the tray" and ours.all()[0]["pictures"]["night"].startswith("/api/ours/tray/night?")
    title, drawn = ours.drawn("tray")
    assert title == "Desk tray" and drawn.program == TRAY and len(drawn.triangles) > 10

    def away(_url: str, _most: int) -> bytes:
        raise MakerError(502, "not_fetched", "No internet.")

    later = OurDesigns(Settings(tmp_path / "settings"), away, shelf.signer)
    later.look()
    assert later.state() == "here" and later.drawn("tray")[1].program == TRAY
    asked = len(shelf.asked)
    ours.look()  # another day: the list again, and nothing that is here already
    assert shelf.asked[asked:] == ["list.json", "list.json.sig"]


@draws
def test_the_daily_look_can_be_switched_off_and_the_first_one_not(ours: OurDesigns, shelf: Shelf) -> None:
    def opened() -> int:
        """Somebody opens the page. How often was our website asked?"""

        ours.settings.set(designs_looked_at=0)  # the last time was long ago
        before = len(shelf.asked)
        ours.soon()
        until = time.monotonic() + 20
        while ours.busy and time.monotonic() < until:
            time.sleep(0.01)
        return len(shelf.asked) - before

    ours.switch(False)
    assert opened() > 2 and ours.state() == "here"  # without it the start page would be empty
    assert opened() == 0 and ours.drawn("tray")[0] == "Desk tray"
    ours.switch(True)
    assert opened() == 2


@draws
def test_only_what_we_signed_for_this_purpose_counts(ours: OurDesigns, shelf: Shelf, tmp_path: Path) -> None:
    listed = json.loads((shelf.folder / "list.json").read_text(encoding="utf-8"))["designs"]
    shelf.sign(listed, purpose="open-maker-release")
    ours.look()
    assert ours.state() == "missing"
    shelf.sign(listed)
    (shelf.folder / "list.json").write_text((shelf.folder / "list.json").read_text(encoding="utf-8").replace("Desk tray", "Another"), encoding="utf-8")
    ours.look()
    assert ours.state() == "missing"
    (tmp_path / "stranger").mkdir()
    stranger = Shelf(tmp_path / "stranger", shelf.files["shape"])
    ours._get = stranger.get
    ours.look()
    assert ours.state() == "missing"


@draws
def test_a_file_that_was_changed_on_the_way_is_not_taken(ours: OurDesigns, shelf: Shelf) -> None:
    ours.look()
    program = next(shelf.folder.glob("*.py"))
    del ours._files[program.name]
    program.write_text(TRAY + "\nimport os\n", encoding="utf-8")
    with pytest.raises(MakerError, match="did not arrive whole"):
        ours.drawn("tray")
    assert program.name not in ours._files


@draws
def test_a_design_that_we_take_off_the_list_goes_with_its_files(ours: OurDesigns, shelf: Shelf) -> None:
    ours.look()
    assert len(held(ours)) == 6
    shelf.sign([])
    ours.look()
    assert ours.all() == [] and held(ours) == ["list.json"]


def held(ours: OurDesigns) -> list[str]:
    with zipfile.ZipFile(ours.file) as kept:
        return kept.namelist()


@draws
def test_they_are_kept_in_one_file_that_is_seldom_written(ours: OurDesigns, shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> None:
    """Many small packed files at once look like somebody who encrypts the disk, and a guard program stops us."""

    written = list[Path]()
    monkeypatch.setattr("open_maker.ours.write", lambda path, content: (written.append(path), path.write_bytes(content)))
    ours.look()
    assert written == [ours.file] * 2 and not ours.file.with_suffix("").exists()  # first what the start page shows, and then the rest
    ours.look()
    ours.drawn("tray")
    assert len(written) == 2  # there was nothing new
    again = OurDesigns(ours.settings, get=lambda *_: pytest.fail("it asked for it once more"), signer=shelf.signer)
    assert again.state() == "here" and again.drawn("tray")[0] == "Desk tray" and again.picture("tray", "day") == shelf.files["day"]


@draws
def test_what_came_stays_when_the_rest_is_missing(ours: OurDesigns, shelf: Shelf) -> None:
    night = next(shelf.folder.glob(f"{hashlib.sha256(shelf.files['night']).hexdigest()}*"))
    night.rename(shelf.folder / "away")
    ours.look()
    assert ours.state() == "missing"
    came = held(ours)
    (shelf.folder / "away").rename(night)
    shelf.asked.clear()
    again = OurDesigns(ours.settings, get=shelf.get, signer=shelf.signer)
    again.look()
    assert again.state() == "here" and not set(came) & set(shelf.asked)


@draws
def test_the_folder_of_the_first_version_still_counts_and_a_damaged_file_does_not(ours: OurDesigns, shelf: Shelf) -> None:
    ours.look()
    before = ours.file.with_suffix("")
    with zipfile.ZipFile(ours.file) as kept:
        kept.extractall(before)  # as 0.1.0 had them
    ours.file.unlink()
    (before / "notes.txt").write_text("somebody's own")
    for start in (1, 2, 3):
        updated = OurDesigns(ours.settings, get=lambda *_: pytest.fail("it is all there"), signer=shelf.signer)
        assert updated.state() == "here" and updated.drawn("tray")[0] == "Desk tray" and len(held(updated)) == 6
        assert len(list(before.iterdir())) == (7 if start == 1 else 1)  # gone once the one file was read in their place
    (before / "notes.txt").unlink()
    OurDesigns(ours.settings, get=shelf.get, signer=shelf.signer)
    assert not before.exists()
    for damaged in (b"", b"PK\x03\x04 and then nothing", b"no zip at all"):
        ours.file.write_bytes(damaged)
        anew = OurDesigns(ours.settings, get=shelf.get, signer=shelf.signer)
        assert anew.state() == "missing"
        anew.look()
        assert anew.state() == "here" and len(held(anew)) == 6


@draws
def test_open_maker_can_end_while_our_server_hangs(ours: OurDesigns, shelf: Shelf) -> None:
    """Python waits for every thread that isn't a daemon, before it ends."""

    goes_on, get = threading.Event(), ours._get

    def hangs(url: str, most: int) -> bytes:
        if not url.endswith((".json", ".sig")):
            goes_on.wait(20)
        return get(url, most)

    ours._get = hangs
    looking = threading.Thread(target=ours.look, daemon=True)
    looking.start()
    until = time.monotonic() + 10
    while not (at_work := [thread for thread in threading.enumerate() if thread.name.startswith("maker-designs")]) and time.monotonic() < until:
        time.sleep(0.01)
    assert at_work and all(thread.daemon for thread in at_work)
    goes_on.set()
    looking.join(20)
    assert ours.state() == "here"


@draws
def test_what_came_in_time_stays_when_the_whole_takes_too_long(ours: OurDesigns, shelf: Shelf, monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]
    monkeypatch.setattr("open_maker.ours.AT_ONCE", 1)
    monkeypatch.setattr("open_maker.ours.time.monotonic", lambda: clock[0])
    get = ours._get

    def slow(url: str, most: int) -> bytes:
        clock[0] += 100
        return get(url, most)

    ours._get = slow
    ours.look()
    assert ours.state() == "missing" and len(shelf.asked) == 4  # the list, its signature, and two pictures
    ours.look()
    assert ours.state() == "here" and len(shelf.asked) < 4 + 2 + len(KINDS)  # these two were not asked for again


def test_a_server_that_sends_a_little_now_and_then_is_left(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]

    class Drips(io.BytesIO):
        def read1(self, _most: int = -1) -> bytes:
            clock[0] += 2
            return b"."

    monkeypatch.setattr("open_maker.ours.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("open_maker.ours.urllib.request.urlopen", lambda _request, timeout: Drips())
    with pytest.raises(MakerError, match="too slowly"):
        fetch(f"{FROM}/list.json", 200_000)
    assert clock[0] < 50


def test_a_list_holds_only_plain_names_and_whole_designs() -> None:
    files = dict.fromkeys(KINDS, "0" * 64)
    assert read_list(json.dumps({"format": 1, "designs": [{"name": "a", "files": files}]}).encode())[0]["title"] == "a"
    for wrong in ({"name": "../a", "files": files}, {"name": "a", "files": {**files, "day": "../x"}}, {"name": "a"}, "a"):
        with pytest.raises(ValueError, match="not whole"):
            read_list(json.dumps({"format": 1, "designs": [wrong]}).encode())
    with pytest.raises(ValueError, match="not a list"):
        read_list(b'{"format": 2, "designs": []}')


def test_a_product_line_says_so_in_its_program_and_on_the_list() -> None:
    assert kind_of("PRODUCT_LINE = True\n" + TRAY) == "product line"
    for not_one in (TRAY, "PRODUCT_LINE = False\n" + TRAY, "PRODUCT_LINE = 'yes'\n" + TRAY, "def (:"):
        assert kind_of(not_one) == ""
    files = dict.fromkeys(KINDS, "0" * 64)
    found = read_list(json.dumps({"format": 1, "designs": [{"name": "a", "files": files, "kind": "product line"}, {"name": "b", "files": files, "kind": "a rocket"}, {"name": "c", "files": files}]}).encode())
    assert [one["kind"] for one in found] == ["product line", "", ""]  # what this Open Maker doesn't know is left out


@draws
def test_the_page_learns_which_of_ours_is_a_product_line(ours: OurDesigns, shelf: Shelf) -> None:
    files = shelf.keep()
    shelf.sign([{"name": "tray", "title": "Desk tray", "colour": "Orange", "files": files}, {"name": "lamp", "title": "Lamp", "colour": "Orange", "files": files, "kind": "product line"}])
    ours.look()
    assert [one.get("kind") for one in ours.all()] == [None, "product line"]


def test_nothing_is_fetched_over_an_open_connection() -> None:
    with pytest.raises(MakerError, match="safe connection"):
        fetch("http://afterlight.engineering/open-maker/designs/list.json", 10)


def test_a_connection_that_hangs_is_tried_again_and_an_answer_is_not(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[float] = []

    def once_silent(_request: object, timeout: float) -> io.BytesIO:
        asked.append(timeout)
        if len(asked) == 1:
            raise TimeoutError
        return io.BytesIO(b"here")

    monkeypatch.setattr("open_maker.ours.urllib.request.urlopen", once_silent)
    assert fetch(f"{FROM}/list.json", 10) == b"here" and asked == [3, 6]

    def gone(_request: object, timeout: float) -> io.BytesIO:
        asked.append(timeout)
        raise urllib.error.HTTPError(FROM, 404, "Not found", Message(), None)

    monkeypatch.setattr("open_maker.ours.urllib.request.urlopen", gone)
    with pytest.raises(MakerError, match="404"):
        fetch(f"{FROM}/list.json", 10)
    assert asked == [3, 6, 3]


@draws
def test_a_design_in_several_parts_comes_with_them_and_an_older_open_maker_never_hears_of_it(ours: OurDesigns, shelf: Shelf) -> None:
    parts = box_and_lid()
    tray = json.loads((shelf.folder / "list.json").read_text(encoding="utf-8"))["designs"][0]
    shelf.files |= {"program": BOTH.encode(), "shape": lzma.compress(binary_stl([triangle for part in parts for triangle in part.triangles]))}
    box = {"name": "box", "title": "Box", "colour": "Red", "files": shelf.keep(), "place": 0, "parts": named.kept(parts)}
    shelf.sign([tray], in_parts=[box])
    ours.look()
    assert [one["name"] for one in ours.all()] == ["box", "tray"]  # in our order
    assert [(part.name, part.lies_on, len(part.triangles)) for part in ours.drawn("box")[1].parts] == [("Box", "bottom", 28), ("Lid", "top", 28)]
    assert ours.drawn("tray")[1].parts == ()
    assert [one["name"] for one in json.loads((shelf.folder / "list.json").read_text(encoding="utf-8"))["designs"]] == ["tray"]
    shelf.sign([tray], in_parts=[{**box, "parts": [{**part, "triangles": 5} for part in box["parts"]]}])
    ours.look()
    with pytest.raises(MakerError, match="did not arrive whole"):
        ours.drawn("box")
    with pytest.raises(ValueError, match="make no sense"):
        read_list(json.dumps({"format": 1, "designs": [], "in_parts": [{**box, "parts": [7]}]}).encode())
