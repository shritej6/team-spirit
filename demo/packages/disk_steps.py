"""The steps of a package update: each system call that changes the disk, or that
waits until the disk has a change. The tracer is that of demo/upgrade/steps.py,
so the package tools are not changed for this. Runs in the machine, on x86-64 Linux.

Not steps: to remove a name that is not there; what goes to memory (/run, /dev, /proc,
/sys); and the logs, where apt and dpkg write at the same time and the order is chance.
A row of writes to one file is one step.
"""
import os
import re
import signal
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "upgrade"))
import steps  # noqa: E402

# The numbers of the system calls are those of x86-64.
CREATE, TRUNCATE = 0o100, 0o1000          # O_CREAT and O_TRUNC: the flags that change the disk
# Calls that take a folder before the path. NO_FOLDER (AT_FDCWD) is the folder of the process.
AT, NO_FOLDER = {257, 258, 260, 263, 264, 265, 268, 280, 316}, 0xFFFFFF9C
OPENS = {2: 1, 257: 2}                    # which argument holds the flags
PATHS = {76: "cut", 82: "rename", 83: "make folder", 84: "remove folder", 85: "open", 86: "link",
         87: "remove", 90: "set rights of", 92: "set owner of", 94: "set owner of", 235: "set time of",
         258: "make folder", 260: "set owner of", 263: "remove", 264: "rename", 265: "link",
         268: "set rights of", 280: "set time of", 316: "rename"}
LINKS = {88: 1, 266: 2}                   # symlink: the new name is a later argument
FILES = {1: "write", 18: "write", 20: "write", 40: "write", 326: "write", 285: "extend", 77: "cut",
         74: "sync", 75: "sync", 277: "begin to sync", 91: "set rights of", 93: "set owner of"}
TARGET = {326: 2}                         # which argument is the file
ALL = {162: "sync everything", 306: "sync everything"}
REMOVES, AS_FOLDER = {84, 87, 263}, 0x200  # AT_REMOVEDIR: call 263 is to remove a folder
NOT_THE_DISK = ("/run/", "/var/run/", "/dev/", "/proc/", "/sys/", "/var/log/")
BY_CHANCE = re.compile(r"[.#-](?=[A-Za-z0-9_]*[A-Z0-9])[A-Za-z0-9_]{6,10}$"
                       r"|(?<=\.bin|ates)\.[a-z]{6}$")  # of apt's own files also names in small letters only


class Killed(Exception):
    """The update was killed while it was held."""


def plain(path):
    """The path without the letters that a program draws for a temporary name, so that the
    same step has the same name in each run."""
    path = os.path.normpath(path).replace("//", "/")
    if path.startswith("/tmp/"):
        return "/tmp/?"
    head, tail = os.path.split(path)
    return path if tail.endswith((".dpkg-new", ".dpkg-tmp", ".dpkg-old")) else f"{head}/{BY_CHANCE.sub('.?', tail)}"


class DiskSteps:
    """Names each step, and calls `held` at the one that is asked for. `point` is
    [name, which time it comes]. It takes the place of steps.Namer."""

    def __init__(self, point=None, held=None):
        self.point, self.held, self.seen, self.row = point, held, Counter(), None

    def _path(self, pid, folder, address):
        """The whole path of a call. One that does not begin with / starts at `folder`, or at
        the folder in which the process works."""
        text = steps._text(pid, address)
        if text.startswith("/"):
            return text
        here = "cwd" if folder is None or folder & 0xFFFFFFFF == NO_FOLDER else f"fd/{folder & 0xFFFFFFFF}"
        return os.path.join(os.readlink(f"/proc/{pid}/{here}"), text)

    def _can_go(self, pid, number, folder, args):
        """Whether a call to remove this name can work. dpkg removes names that are not there,
        to be sure. That changes nothing. A folder and a file each need their own call."""
        path = self._path(pid, folder, args[1 if number in AT else 0])
        as_folder = number == 84 or number == 263 and args[2] & AS_FOLDER
        return os.path.lexists(path) and bool(as_folder) == (os.path.isdir(path) and not os.path.islink(path))

    def _call(self, pid, number, args):
        """(what, path) of a call, or None when it is no step."""
        if number in ALL:
            return ALL[number], ""
        if number in FILES:
            try:
                path = os.readlink(f"/proc/{pid}/fd/{args[TARGET.get(number, 0)]}")
            except FileNotFoundError:     # not open: the call will fail
                return None
            return (FILES[number], path.removesuffix(" (deleted)")) if path.startswith("/") else None
        folder = args[0] if number in AT else None
        if number in REMOVES and not self._can_go(pid, number, folder, args):
            return None
        if number in OPENS:
            if not args[OPENS[number]] & (CREATE | TRUNCATE):
                return None
            return "open", self._path(pid, folder, args[1 if number in AT else 0])
        if number in LINKS:
            return "link", self._path(pid, args[1] if number == 266 else None, args[LINKS[number]])
        if number in PATHS and (number != 280 or args[1]):
            return PATHS[number], self._path(pid, folder, args[1 if number in AT else 0])
        return None

    def step(self, pid, number, args):
        """The name of the step that this call is, or None. The call has not run yet: `held`
        waits just before it."""
        found = self._call(pid, number, args)
        if not found or (found[1] + "/").startswith(NOT_THE_DISK):
            return None
        name = f"{found[0]} {plain(found[1])}" if found[1] else found[0]
        if name == self.row and found[0] == "write":
            return None
        self.row = name
        self.seen[name] += 1
        if self.point == [name, self.seen[name]]:
            self.held()
        return name


def follow(command, point=None, held=None, **options):
    """Runs `command`, held at `point` by `held`. Returns its steps and its exit code."""
    steps.Namer = lambda _names: DiskSteps(point, held)
    return steps.run(command, {}, **options)


def kill_followed():
    """Kills every process that we follow, as it stands, collects them, and raises Killed."""
    mine = f"TracerPid:\t{os.getpid()}\n"
    for status in Path("/proc").glob("[0-9]*/status"):
        try:
            if mine in status.read_text():
                os.kill(int(status.parent.name), signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError):
            pass
    while True:
        try:
            os.waitpid(-1, 0x40000000)
        except ChildProcessError:
            raise Killed from None
