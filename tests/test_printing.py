"""Printing is exercised on every OS without a slicer, a printer or a model provider."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, get_args

import pytest

from open_maker.engine.errors import MakerError
from open_maker.printing.pretend import FAULTS, PretendPrinter
from open_maker.printing.sockets import ErrorKind, Printer, Slice, Slicer
from open_maker.printing.start import Starts
from open_maker.turn import TOOLS

if TYPE_CHECKING:
    from pathlib import Path

    from open_maker.printers.printer import Printer as PrinterChoice
    from open_maker.printing.sockets import SlicerHere, Use


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class ATestSlicer:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def here(self) -> SlicerHere:
        return {"name": "Test slicer", "version": "1"}

    def settings(self, printer: PrinterChoice, material: str, use: Use) -> str:
        return f"{printer['name']}/{material}/{use}"

    def slice(self, files: list[Path], settings: str, supports: bool, brim: bool) -> Slice:
        output = self.folder / "cube.3mf"
        output.write_text(f"Simulated slice of {files[0].name} using {settings}", encoding="utf-8")
        return {"file": output, "seconds": 8, "layers": 8, "grams": 1.2, "supports_seconds": 0, "warnings": []}


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def pretend(clock: Clock) -> PretendPrinter:
    return PretendPrinter(clock)


@pytest.fixture
def sent(tmp_path: Path, pretend: PretendPrinter) -> str:
    file = tmp_path / "cube.3mf"
    file.write_bytes(b"Test slice for the pretend printer")
    return pretend.send(file)


def test_slice_send_and_finish_a_print(tmp_path: Path, clock: Clock, pretend: PretendPrinter) -> None:
    slicer: Slicer = ATestSlicer(tmp_path)
    printer: Printer = pretend
    design = tmp_path / "cube.stl"
    design.write_bytes(b"Test model")
    chosen = {"name": "A1", "kind": "filament", "size": [256, 256, 256]}
    settings = slicer.settings(chosen, "PLA", "every_day")
    assert slicer.here() == {"name": "Test slicer", "version": "1"}
    slice_ = slicer.slice([design], settings, supports=False, brim=False)
    assert slice_["file"].read_text(encoding="utf-8") == "Simulated slice of cube.stl using A1/PLA/every_day"
    name = printer.send(slice_["file"])
    starts = Starts(printer, clock)

    assert printer.state()["state"] == "ready"
    starts.start(name, starts.confirm(name))
    assert printer.state()["state"] == "heating"
    assert printer.state()["layer"] == 0 and printer.state()["seconds_left"] == 10
    clock.now = 2
    assert printer.state()["state"] == "printing"
    clock.now = 6
    assert printer.state()["done"] == 0.5 and printer.state()["layer"] == 4
    clock.now = 9.99
    assert printer.state()["state"] == "printing"
    clock.now = 10
    assert printer.state()["state"] == "done"
    assert printer.state()["layer"] == slice_["layers"] and printer.state()["seconds_left"] == 0


def test_pausing_freezes_progress_and_resuming_keeps_it(clock: Clock, pretend: PretendPrinter, sent: str) -> None:
    starts = Starts(pretend, clock)
    starts.start(sent, starts.confirm(sent))
    clock.now = 4
    pretend.pause()
    paused = pretend.state()
    assert paused["state"] == "paused" and paused["done"] == 0.25
    clock.now = 100
    assert pretend.state() == paused
    pretend.go_on()
    assert pretend.state()["state"] == "printing" and pretend.state()["done"] == 0.25
    clock.now = 106
    assert pretend.state()["state"] == "done"


@pytest.mark.parametrize("at", [0, 5])
def test_stopping_prevents_the_print_from_finishing_later(at: int, clock: Clock, pretend: PretendPrinter, sent: str) -> None:
    starts = Starts(pretend, clock)
    starts.start(sent, starts.confirm(sent))
    clock.now = at
    if at:
        pretend.pause()
    pretend.stop()
    clock.now = 60
    assert pretend.state()["state"] == "ready" and pretend.state()["done"] == 0


def test_the_simulator_reports_its_capabilities_and_loaded_filament(pretend: PretendPrinter) -> None:
    assert pretend.can() == {"pause", "stop", "light"}
    assert pretend.loaded() == [{"slot": 1, "material": "PLA", "colour": "#e8e4d8"}]
    assert pretend.picture() is None
    pretend.light(True)
    assert pretend.lit
    pretend.light(False)
    assert not pretend.lit


@pytest.mark.parametrize("kind", get_args(ErrorKind))
def test_each_of_the_ten_faults_is_reported(kind: ErrorKind, clock: Clock, pretend: PretendPrinter, sent: str) -> None:
    assert set(FAULTS) == set(get_args(ErrorKind)) and len(FAULTS) == 10
    starts = Starts(pretend, clock)
    starts.start(sent, starts.confirm(sent))
    clock.now = 6
    pretend.fail(kind)
    state = pretend.state()
    assert state["error"] == {"kind": kind, "code": f"pretend_{kind}", "says": FAULTS[kind]}
    if kind == "no_answer":
        assert state["state"] == "unseen" and state["done"] is None and state["seconds_left"] is None
    else:
        assert state["state"] == "failed" and state["done"] == 0.5
    clock.now = 30
    assert pretend.state() == state


def test_start_requires_the_word_for_this_file_and_uses_it_once(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    word = starts.confirm(sent)
    for name, given in ((sent, None), (sent, "wrong"), (sent, "✓"), ("something-else.3mf", word)):
        with pytest.raises(MakerError, match="Confirm this print"):
            starts.start(name, given)
        assert pretend.state()["state"] == "ready"
    starts.start(sent, word)
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start(sent, word)
    assert pretend.state()["state"] == "heating"


def test_a_new_confirmation_replaces_the_old_one_and_expires_at_two_minutes(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    old = starts.confirm(sent)
    current = starts.confirm(sent)
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start(sent, old)
    clock.now = 120
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start(sent, current)
    fresh = starts.confirm(sent)
    clock.now = 239.99
    starts.start(sent, fresh)
    assert pretend.state()["state"] == "heating"


def test_the_word_cannot_be_used_on_a_different_printer(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    first = Starts(pretend, clock)
    second = Starts(PretendPrinter(clock), clock)
    word = first.confirm(sent)
    with pytest.raises(MakerError, match="Confirm this print"):
        second.start(sent, word)
    first.start(sent, word)


def test_a_failed_start_uses_up_the_word(pretend: PretendPrinter, clock: Clock, tmp_path: Path) -> None:
    starts = Starts(pretend, clock)
    word = starts.confirm("missing.3mf")
    with pytest.raises(MakerError, match="Send the file"):
        starts.start("missing.3mf", word)
    file = tmp_path / "missing.3mf"
    file.touch()
    pretend.send(file)
    with pytest.raises(MakerError, match="Confirm this print"):
        starts.start("missing.3mf", word)
    assert pretend.state()["state"] == "ready"


def test_two_requests_with_the_same_word_only_start_once(pretend: PretendPrinter, clock: Clock, sent: str) -> None:
    starts = Starts(pretend, clock)
    word = starts.confirm(sent)

    def attempt() -> str:
        try:
            starts.start(sent, word)
        except MakerError as exc:
            return exc.code
        return "started"

    with ThreadPoolExecutor(max_workers=2) as workers:
        answers = list(workers.map(lambda _: attempt(), range(2)))
    assert sorted(answers) == ["confirm_print", "started"]


def test_the_ai_has_no_print_start_or_heat_tool() -> None:
    assert not {"print", "printer", "start_print", "heat_printer"}.intersection(one["name"] for one in TOOLS)
