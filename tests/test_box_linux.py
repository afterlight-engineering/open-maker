"""The walls of the box on Linux, as far as they can be looked at anywhere: the filter is run here as the kernel runs it.

Whether they hold is tried on a Linux itself, in test_box.py.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

from open_maker.engine import box_linux as walls

ME, ELSE, X86 = 4321, 1, 0xC000003E
FINE, KILLED = "fine", "killed"


def asked(call: int, *arguments: int, processor: int = X86) -> str:
    """What the kernel answers to a call of the program with this number, step by step as in kernel/bpf."""

    about = struct.pack("<iIQ6Q", call if call < 1 << 31 else call - (1 << 32), processor, 0, *[one & (1 << 64) - 1 for one in (*arguments, *[0] * 6)[:6]])
    steps, at, held = walls.filter_for(ME), 0, 0
    for _ in range(len(steps)):
        code, yes, no, value = steps[at]
        at += 1
        if code == 0x20:
            held = struct.unpack_from("<I", about, value)[0]
        elif code == 0x54:
            held &= value
        elif code in (0x15, 0x25, 0x35):
            at += yes if {0x15: held == value, 0x25: held > value, 0x35: held >= value}[code] else no
        elif code == 0x06:
            return FINE if value == 0x7FFF0000 else KILLED if value == 0x80000000 else {1: "EPERM", 38: "ENOSYS"}[value & 0xFFFF] if value >> 16 == 5 else hex(value)
        else:
            raise AssertionError(f"The kernel knows no such step: {code:#x}")
    raise AssertionError("It has no end")


# The numbers of what a drawing does all the time, from arch/x86/entry/syscalls/syscall_64.tbl
DAILY = {"read": 0, "write": 1, "close": 3, "stat": 4, "fstat": 5, "lseek": 8, "mmap": 9, "mprotect": 10, "munmap": 11, "brk": 12, "rt_sigaction": 13, "rt_sigprocmask": 14, "pread64": 17, "access": 21, "madvise": 28,
         "getpid": 39, "exit": 60, "uname": 63, "fsync": 74, "ftruncate": 77, "getcwd": 79, "rename": 82, "mkdir": 83, "unlink": 87, "readlink": 89, "getrlimit": 97, "getuid": 102, "prctl": 157, "arch_prctl": 158,
         "gettid": 186, "futex": 202, "sched_getaffinity": 204, "getdents64": 217, "set_tid_address": 218, "clock_gettime": 228, "exit_group": 231, "newfstatat": 262, "renameat": 264, "set_robust_list": 273,
         "getrandom": 318, "statx": 332, "rseq": 334}  # fmt: skip


def test_what_a_drawing_needs_is_allowed() -> None:
    assert {name: asked(number) for name, number in DAILY.items()} == dict.fromkeys(DAILY, FINE)
    assert {name: asked(number) for name, number in walls.NEWER.items()} == dict.fromkeys(walls.NEWER, FINE)
    assert not set(DAILY.values()) & set(walls.REFUSED.values())
    assert len(set(walls.REFUSED.values())) == len(walls.REFUSED)  # no number stands there twice, as after a slip


def test_everything_on_the_list_is_refused() -> None:
    assert {name: asked(number) for name, number in walls.REFUSED.items()} == dict.fromkeys(walls.REFUSED, "EPERM")


def test_what_is_newer_than_this_file_is_not_there() -> None:
    for number in (335, 400, 423, 424, 425, 426, 427, 434, 435, 437, 438, 442, 452, 457, 461, 463, 500, 5000):  # among them io_uring, pidfd_send_signal and fchmodat2
        assert asked(number) == "ENOSYS", number


def test_another_processor_and_its_numbers_end_the_program() -> None:
    for processor in (0x40000003, 0xC00000B7, 0):  # a 32-bit program, and one for ARM
        assert asked(0, processor=processor) == KILLED
    for number in (0x40000000, 0x40000000 + 41, 0xFFFFFFFF):
        assert asked(number) == KILLED


def test_a_thread_is_fine_and_a_new_program_is_not() -> None:
    thread = 0x3D0F00  # CLONE_VM, FS, FILES, SIGHAND, THREAD, SYSVSEM, SETTLS and the two for its number, as glibc asks for one
    assert asked(56, thread) == FINE
    for program in (0x11, 0x1200011, 0x4111, 0, thread & ~0x10000):  # fork, as glibc does it, vfork, and nearly a thread
        assert asked(56, program) == "EPERM"


def test_a_file_is_not_emptied_by_opening_it_for_reading() -> None:
    reading, writing, both, empties, makes = 0, 1, 2, 0o1000, 0o100
    for call, before in ((2, (0,)), (257, (0xFFFFFF9C, 0))):
        for flags in (reading, reading | 0o2000000, writing, both, writing | makes | empties, both | empties):  # what may be written is up to Landlock
            assert asked(call, *before, flags) == FINE, (call, oct(flags))
        neither = 3  # Linux knows this way, too. The first versions of Landlock ask nothing about it
        for flags in (reading | empties, reading | empties | 0o2000000, reading | empties | makes, neither, neither | empties, neither | makes, neither | empties | 0o2000000):
            assert asked(call, *before, flags) == "EPERM", (call, oct(flags))


def test_signals_and_limits_only_for_itself() -> None:
    for call in (62, 234):
        assert asked(call, ME, 0, 6) == FINE
        for other in (ELSE, 0, -1, -ME, ME + 1):  # 0 and what is below it mean several at once
            assert asked(call, other, 9) == "EPERM", (call, other)
    for call in (302, 203):
        assert asked(call, 0) == FINE == asked(call, ME)
        assert asked(call, ELSE) == "EPERM"
    for how in (8, 10, 15):
        assert asked(72, 3, how) == "EPERM"
    assert asked(72, 3, 1) == FINE == asked(72, 3, 1030)
    for what in (0x5412, 0x541C, 0x8901, 0x8902):
        assert asked(16, 0, what) == "EPERM"
    assert asked(16, 0, 0x5401) == FINE


def test_the_rules_of_each_version_of_landlock() -> None:
    assert [walls.rights(one) for one in (1, 2, 3, 4, 5, 6)] == [0x1FFF, 0x3FFF, 0x7FFF, 0x7FFF, 0xFFFF, 0xFFFF]
    assert walls.ruleset(1) == struct.pack("<Q", 0x1FFF) and walls.ruleset(4) == struct.pack("<QQ", 0x7FFF, 3) and walls.ruleset(7) == struct.pack("<QQQ", 0xFFFF, 3, 3)
    links_and_devices = walls._MAKE_SYM | walls._MAKE_SOCK | walls._MAKE_FIFO | walls._MAKE_CHAR | walls._MAKE_BLOCK | walls._REFER | walls._EXECUTE | walls._IOCTL_DEV
    assert not walls._WRITES & links_and_devices and not walls._READS & (walls._WRITE_FILE | links_and_devices)
    for path in (*walls.SYSTEM, *walls.SINGLE):  # nothing in which somebody keeps something of their own
        assert path.startswith(("/usr/", "/lib", "/etc/fonts", "/etc/ld.so.cache", "/etc/localtime", "/sys/devices/system/cpu", "/dev/random", "/dev/urandom", "/dev/zero", "/proc/cpuinfo", "/proc/meminfo")), path


class Kernel:
    """In place of the C library: it notes what is asked of it, and says yes."""

    def __init__(self, landlock: int) -> None:
        self.landlock, self.heard = landlock, []

    def call(self, number: int, *given: object) -> int:
        if number == walls._CREATE_RULESET and given[0] is None:
            return self.landlock
        self.heard.append({444: "list", 445: "rule", 446: "landlock"}[number])
        if number == walls._ADD_RULE:
            self.rules[self.opened[-1]] = struct.unpack("<Qi", given[2].value.ljust(12, b"\0") if len(given[2].value) < 12 else given[2].value)[0]
        return 7

    def prctl(self, what: int, *given: object) -> int:
        self.heard.append({38: "no new rights", 22: "seccomp"}[what])
        if what == 22:
            self.length = given[1]._obj.length
        return 0


@pytest.mark.parametrize("landlock", [1, 4, 6])
def test_it_locks_itself_in_step_by_step(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, landlock: int) -> None:
    kernel = Kernel(landlock)
    kernel.rules, kernel.opened = {}, []
    monkeypatch.setattr(walls, "_call", kernel.call)
    monkeypatch.setattr(walls.ctypes, "CDLL", lambda *_, **__: kernel)
    for name in ("O_PATH", "O_CLOEXEC"):
        monkeypatch.setattr(walls.os, name, 0, raising=False)
    file, folder, library = tmp_path / "cpuinfo", tmp_path / "box", tmp_path / "library"
    file.touch()
    folder.mkdir()
    library.mkdir()
    monkeypatch.setattr(walls, "SYSTEM", (str(tmp_path / "not-on-this-one"),))
    monkeypatch.setattr(walls, "SINGLE", (str(file),))
    monkeypatch.setattr(walls, "NOTHING", str(file))

    def opened(path: str, _how: int) -> int:
        if not Path(path).exists():
            raise FileNotFoundError(path)
        kernel.opened.append(path)
        return 5

    monkeypatch.setattr(walls.os, "open", opened)
    monkeypatch.setattr(walls.os, "close", lambda _file: None)
    walls.lock([str(library)], str(folder))
    assert kernel.heard == ["list", *["rule"] * 4, "no new rights", "landlock", "seccomp"]
    assert kernel.rules[str(library)] == walls._READS and kernel.rules[str(folder)] == walls._WRITES & walls.rights(landlock)
    assert kernel.rules[str(file)] == walls._READ_FILE | walls._WRITE_FILE and kernel.length == len(walls.filter_for(ME)) < 4096
    with pytest.raises(FileNotFoundError):
        walls.lock([], str(tmp_path / "gone"))


def test_what_is_started_says_what_is_allowed() -> None:
    python, here, given, *job = walls.command(["python", "-I"][:1], ["/a"], Path("/box"), ["run.py", "x"])
    assert python == "python" and Path(here).name == "box_linux.py" and json.loads(given) == {"read": ["/a"], "write": str(Path("/box"))} and job == ["run.py", "x"]


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="there it may well have it")
def test_elsewhere_nothing_of_it_is_started() -> None:
    from open_maker.engine import box

    assert not box.LINUX and "Linux" not in (box.why_not() or "")
