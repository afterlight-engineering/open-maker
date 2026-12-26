"""The locked box on Linux. The kernel itself holds the walls, and nobody needs to be an administrator or to install anything:

* **Landlock** says which files the program may open. Everything that isn't listed is refused, also for you, who own them
* **seccomp** says what it may ask the kernel for at all: no network, no other program, no signal to another one, no change of who
  may read a file

The program locks itself in before the first line of a design is read. So this file has two sides. Open Maker imports it, to say what is
allowed (`command`). And it is what is started, by the same Python that then runs the job:

    python -I -B box_linux.py '{"read": [...], "write": "..."}' run_design.py ...

As the job runs in the same process, nothing has to be started any more once the walls stand. This side imports nothing of Open Maker.

A user namespace, as `bwrap` makes one, would be another way. Newer Ubuntus allow it only to a few programs, so this doesn't use one.
"""

from __future__ import annotations

import ctypes
import json
import os
import platform
import struct
import sys
from pathlib import Path

# include/uapi/linux/landlock.h
_CREATE_RULESET, _ADD_RULE, _RESTRICT_SELF = 444, 445, 446
_EXECUTE, _WRITE_FILE, _READ_FILE, _READ_DIR, _REMOVE_DIR, _REMOVE_FILE, _MAKE_CHAR, _MAKE_DIR, _MAKE_REG, _MAKE_SOCK, _MAKE_FIFO, _MAKE_BLOCK, _MAKE_SYM, _REFER, _TRUNCATE, _IOCTL_DEV = (1 << bit for bit in range(16))
_KNOWN_SINCE = ((1, (1 << 13) - 1), (2, _REFER), (3, _TRUNCATE), (5, _IOCTL_DEV))  # which version of Landlock knows which of them
_READS, _FOR_A_FILE = _READ_FILE | _READ_DIR, _EXECUTE | _WRITE_FILE | _READ_FILE | _TRUNCATE | _IOCTL_DEV
# In its own folder. No link is made there: Open Maker reads what lies in it afterwards, and a link could lead anywhere.
_WRITES = _READS | _WRITE_FILE | _REMOVE_DIR | _REMOVE_FILE | _MAKE_DIR | _MAKE_REG | _TRUNCATE
_BIND_TCP, _CONNECT_TCP, _ABSTRACT_SOCKETS, _SIGNALS = 1, 2, 1, 2

# Python and the libraries come from Open Maker. This is what they need of the system. Not /proc: there one program can read what
# another one of yours was started with.
SYSTEM = ("/usr/lib", "/usr/lib32", "/usr/lib64", "/lib", "/lib32", "/lib64", "/usr/share/fonts", "/usr/local/share/fonts", "/usr/share/fontconfig", "/usr/share/locale", "/usr/share/zoneinfo", "/etc/fonts", "/sys/devices/system/cpu")
SINGLE = ("/etc/ld.so.cache", "/etc/localtime", "/dev/random", "/dev/urandom", "/dev/zero", "/proc/cpuinfo", "/proc/meminfo")
NOTHING = "/dev/null"

# arch/x86/entry/syscalls/syscall_64.tbl
_ARCH, _X32 = 0xC000003E, 0x40000000
_OPEN, _OPENAT, _CLONE, _KILL, _TGKILL, _FCNTL, _IOCTL, _PRLIMIT64 = 2, 257, 56, 62, 234, 72, 16, 302
_AFFINITY = 203  # sched_setaffinity
_CLONE3, _OPENAT2 = 435, 437
REFUSED = {
    # the network, and every other way to talk to another program. Landlock knows nothing of sockets that lie in a folder
    "socket": 41, "connect": 42, "accept": 43, "sendto": 44, "sendmsg": 46, "bind": 49, "listen": 50, "socketpair": 53, "accept4": 288, "sendmmsg": 307,
    "shmget": 29, "shmat": 30, "shmctl": 31, "semget": 64, "semop": 65, "semctl": 66, "semtimedop": 220, "msgget": 68, "msgsnd": 69, "msgrcv": 70, "msgctl": 71, "mq_open": 240, "mq_unlink": 241,
    # other programs: to start one, to look into one, to stop or slow one down
    "fork": 57, "vfork": 58, "execve": 59, "execveat": 322, "ptrace": 101, "process_vm_readv": 310, "process_vm_writev": 311, "kcmp": 312, "tkill": 200, "rt_sigqueueinfo": 129, "rt_tgsigqueueinfo": 297,
    "setpgid": 109, "setsid": 112, "setpriority": 141, "sched_setparam": 142, "sched_setscheduler": 144, "sched_setattr": 314, "ioprio_set": 251, "migrate_pages": 256, "move_pages": 279, "get_robust_list": 274,
    # what Landlock doesn't look at: who may do what with a file, its dates, what is noted beside it, its length, links to it, and what happens to it
    "chmod": 90, "fchmod": 91, "fchmodat": 268, "chown": 92, "fchown": 93, "lchown": 94, "fchownat": 260, "utime": 132, "utimes": 235, "futimesat": 261, "utimensat": 280, "truncate": 76,
    "setxattr": 188, "lsetxattr": 189, "fsetxattr": 190, "getxattr": 191, "lgetxattr": 192, "listxattr": 194, "llistxattr": 195, "removexattr": 197, "lremovexattr": 198, "fremovexattr": 199,
    "link": 86, "linkat": 265, "symlink": 88, "symlinkat": 266, "mknod": 133, "mknodat": 259, "name_to_handle_at": 303, "open_by_handle_at": 304,
    "inotify_init": 253, "inotify_init1": 294, "inotify_add_watch": 254, "fanotify_init": 300, "fanotify_mark": 301,
    # keys that the system keeps for you
    "add_key": 248, "request_key": 249, "keyctl": 250,
    # parts of the kernel where holes were found again and again, and what only an administrator needs
    "bpf": 321, "perf_event_open": 298, "userfaultfd": 323, "io_setup": 206, "io_submit": 209, "remap_file_pages": 216, "modify_ldt": 154, "lookup_dcookie": 212, "uselib": 134, "personality": 135, "vmsplice": 278,
    "unshare": 272, "setns": 308, "mount": 165, "umount2": 166, "pivot_root": 155, "chroot": 161, "swapon": 167, "swapoff": 168, "reboot": 169, "sethostname": 170, "setdomainname": 171, "syslog": 103,
    "iopl": 172, "ioperm": 173, "create_module": 174, "init_module": 175, "delete_module": 176, "finit_module": 313, "kexec_load": 246, "kexec_file_load": 320, "quotactl": 179, "nfsservctl": 180, "acct": 163,
    "_sysctl": 156, "settimeofday": 164, "clock_settime": 227, "clock_adjtime": 305, "adjtimex": 159, "vhangup": 153, "ustat": 136, "sysfs": 139,
}  # fmt: skip
LAST_OLD, FIRST_NEW = 334, 424  # there is nothing between them
# Of the newer ones only these, which work on what the program has already. Any other one, also one that doesn't exist yet, "is not there".
NEWER = {"close_range": 436, "faccessat2": 439, "epoll_pwait2": 441, "futex_waitv": 449, "futex_wake": 454, "futex_wait": 455, "futex_requeue": 456, "mseal": 462}

_ALLOW, _KILL_IT, _ERRNO = 0x7FFF0000, 0x80000000, 0x00050000
_EPERM, _ENOSYS = 1, 38
_HOW, _EMPTIES = 0o3, 0o1000  # O_ACCMODE, where 0 is for reading, and O_TRUNC
_LOAD, _AND, _RETURN = 0x20, 0x54, 0x06  # BPF_LD|W|ABS, BPF_ALU|AND|K, BPF_RET|K
_IS, _AT_LEAST, _MORE_THAN = 0x15, 0x35, 0x25  # BPF_JMP|K with JEQ, JGE and JGT


def filter_for(pid: int) -> list[tuple[int, int, int, int]]:
    """What the kernel asks at each call, as instructions (code, jump if so, jump if not, value). `pid`: the program itself."""

    no, unknown = _ERRNO | _EPERM, _ERRNO | _ENOSYS

    def argument(number: int, high: bool = False) -> tuple[int, int, int, int]:
        return (_LOAD, 0, 0, 16 + 8 * number + 4 * high)  # struct seccomp_data, on a computer that writes the small half first

    def when(call: int, *does: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
        return [(_IS, 0, len(does), call), *does]

    def only_itself(call: int, *others: int) -> list[tuple[int, int, int, int]]:
        allowed = (pid, *others)
        asked = [(_IS, len(allowed) - at, 0, one) for at, one in enumerate(allowed)]
        return when(call, argument(0), *asked, (_RETURN, 0, 0, no), (_RETURN, 0, 0, _ALLOW))

    def not_with(call: int, number: int, *values: int) -> list[tuple[int, int, int, int]]:
        asked = [(_IS, len(values) - at, 0, one) for at, one in enumerate(values)]
        return when(call, argument(number), *asked, (_RETURN, 0, 0, _ALLOW), (_RETURN, 0, 0, no))

    # To empty a file while it is opened for reading: the first two versions of Landlock take that for reading. And there is a fourth way
    # to open a file, neither for reading nor for writing nor for both. Landlock lets it pass, and with it a file can be emptied, too.
    def emptying(call: int, number: int) -> list[tuple[int, int, int, int]]:
        neither = (argument(number), (_AND, 0, 0, _HOW), (_IS, 3, 0, _HOW))
        return when(call, *neither, argument(number), (_AND, 0, 0, _HOW | _EMPTIES), (_IS, 0, 1, _EMPTIES), (_RETURN, 0, 0, no), (_RETURN, 0, 0, _ALLOW))

    return [
        (_LOAD, 0, 0, 4),
        (_IS, 1, 0, _ARCH),  # a program can call as if this were another processor, where the numbers mean something else
        (_RETURN, 0, 0, _KILL_IT),
        (_LOAD, 0, 0, 0),
        (_AT_LEAST, 0, 1, _X32),
        (_RETURN, 0, 0, _KILL_IT),
        *(step for call in REFUSED.values() for step in when(call, (_RETURN, 0, 0, no))),
        # A new thread, which the drawing library needs. A new program is the same call without this one flag.
        *when(_CLONE, argument(0), (_AND, 0, 0, 0x10000), (_IS, 0, 1, 0x10000), (_RETURN, 0, 0, _ALLOW), (_RETURN, 0, 0, no)),
        *when(_CLONE3, (_RETURN, 0, 0, unknown)),  # its flags can't be seen from here. Then the older one is used
        *when(_OPENAT2, (_RETURN, 0, 0, unknown)),
        *emptying(_OPEN, 1),
        *emptying(_OPENAT, 2),
        *only_itself(_KILL),
        *only_itself(_TGKILL),
        *only_itself(_PRLIMIT64, 0),
        *only_itself(_AFFINITY, 0),  # else it could tie the person's other programs to one core
        *not_with(_FCNTL, 1, 8, 10, 15),  # F_SETOWN, F_SETSIG, F_SETOWN_EX: a signal to somebody else in a roundabout way
        *not_with(_IOCTL, 1, 0x5412, 0x541C, 0x8901, 0x8902),  # TIOCSTI and TIOCLINUX type into a terminal, and the other two are like F_SETOWN
        *(step for call in NEWER.values() for step in when(call, (_RETURN, 0, 0, _ALLOW))),
        (_MORE_THAN, 0, 1, LAST_OLD),
        (_RETURN, 0, 0, unknown),
        (_RETURN, 0, 0, _ALLOW),
    ]


def why_not() -> str | None:
    """Why there is no box here, before one is tried."""

    if platform.machine() not in ("x86_64", "AMD64"):
        return f"on Linux it draws only on ordinary (x86-64) processors for now, and this one is {platform.machine() or 'another one'}."
    if version() < 1:
        return "this Linux has no Landlock, which locks the box that a drawing runs in. It is there since Linux 5.13, and on Ubuntu since 22.04."
    return None


def version() -> int:
    """Of Landlock. 0 where there is none, or where it is switched off."""

    return max(0, _call(_CREATE_RULESET, None, 0, 1))


def command(python: list[str], readable: list[str], root: Path, job: list[str]) -> list[str]:
    """What is started for a job in a box. `readable`: what it may read besides the system and its own folder."""

    return [*python, str(Path(__file__).resolve()), json.dumps({"read": readable, "write": str(root)}), *job]


def _call(number: int, *given: object) -> int:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return int(libc.syscall(ctypes.c_long(number), *given))


def _good(answer: int, what: str) -> int:
    if answer < 0:
        code = ctypes.get_errno()
        raise OSError(code, f"{what}: {os.strerror(code)}")
    return answer


def rights(version_: int) -> int:
    """All that this version of Landlock can refuse."""

    known = 0
    for since, more in _KNOWN_SINCE:
        known |= more if version_ >= since else 0
    return known


def ruleset(version_: int) -> bytes:
    """struct landlock_ruleset_attr, as long as this version knows it. What is named here is refused, unless a rule allows it."""

    parts = [rights(version_)]
    if version_ >= 4:
        parts.append(_BIND_TCP | _CONNECT_TCP)
    if version_ >= 6:
        parts.append(_ABSTRACT_SOCKETS | _SIGNALS)
    return struct.pack(f"<{len(parts)}Q", *parts)


def lock(read: list[str], write: str) -> None:
    """From here on, and for good."""

    known = version()
    if known < 1:
        raise OSError("There is no Landlock")
    libc = ctypes.CDLL(None, use_errno=True)
    asked = ruleset(known)
    rules = _good(_call(_CREATE_RULESET, ctypes.c_char_p(asked), ctypes.c_size_t(len(asked)), 0), "No list of rules")
    allowed = [(path, _READS) for path in (*SYSTEM, *SINGLE, *read)] + [(NOTHING, _READ_FILE | _WRITE_FILE), (write, _WRITES)]
    for path, may in allowed:
        try:
            at = os.open(path, os.O_PATH | os.O_CLOEXEC)  # type: ignore[attr-defined]
        except FileNotFoundError:
            if path == write:
                raise
            continue
        if not os.path.isdir(path):
            may &= _FOR_A_FILE
        rule = struct.pack("<Qi", may & rights(known), at)
        _good(_call(_ADD_RULE, rules, 1, ctypes.c_char_p(rule), 0), f"No rule for {path}")
        os.close(at)
    _good(libc.prctl(38, 1, 0, 0, 0), "New rights can't be ruled out")  # PR_SET_NO_NEW_PRIVS
    _good(_call(_RESTRICT_SELF, rules, 0), "The rules don't hold")
    os.close(rules)

    steps = filter_for(os.getpid())
    packed = ctypes.create_string_buffer(b"".join(struct.pack("<HBBI", *step) for step in steps))

    class Program(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ushort), ("steps", ctypes.c_void_p)]

    program = Program(len(steps), ctypes.cast(packed, ctypes.c_void_p))
    _good(libc.prctl(22, 2, ctypes.byref(program), 0, 0), "The filter doesn't hold")  # PR_SET_SECCOMP, SECCOMP_MODE_FILTER


def main() -> None:
    given = json.loads(sys.argv[1])
    job = sys.argv[2:]
    # Before anything of the job is read. A thread that was there already would stay outside of the walls.
    if len(os.listdir("/proc/self/task")) != 1:
        raise SystemExit("There is more than one thread already")
    lock(given["read"], given["write"])
    sys.argv[:] = job
    import runpy

    runpy.run_path(job[0], run_name="__main__")


if __name__ == "__main__":
    main()
