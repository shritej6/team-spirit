"""Runs a program and can kill it, with everything it started, at any step.

A step is a system call that changes something outside the program: a file, a
new process, or another process that it holds with ptrace. A row of checks
over the network counts as one step. The program is not changed for this: Linux
stops it at each system call for us, by ptrace. Only for x86-64 Linux, as root,
because the numbers below are those of its system calls.
"""
import ctypes
import os
import signal
import struct
import subprocess
import time
from pathlib import Path

LIBC = ctypes.CDLL(None, use_errno=True)
# Requests of ptrace(2), as linux/ptrace.h numbers them.
CONT, NEXT_CALL, SEIZE, LISTEN, SYSCALL_INFO = 7, 24, 0x4206, 0x4208, 0x420E
# Mark system calls, follow new processes (fork, vfork, clone), and end all if we end.
OPTIONS = 0x1 | 0x2 | 0x4 | 0x8 | 0x100000
ENTRY, EVENT_STOP = 1, 128
STOPS = (signal.SIGSTOP, signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU)

# System calls by number, and the word that each gets in the name of a step.
WRITES = {1: "write", 18: "write", 40: "write", 326: "write", 285: "extend", 77: "cut"}
TARGET = {40: 0, 326: 2}                  # which argument is the file written to
PATHS = {82: "rename", 83: "make folder", 84: "remove folder", 87: "remove", 90: "set rights of"}
PATHS_AT = {258: "make folder", 263: "remove", 268: "set rights of", 452: "set rights of"}
OPEN, MMAP, MUNMAP, CONNECT, WAIT, KILL, PTRACE = 257, 9, 11, 42, 61, 62, 101
STARTS = {56, 57, 58, 435}
# What the program does to nginx with ptrace, by request.
HOLDS = {SEIZE: "take hold of", 0x4207: "stop", CONT: "let run",
         5: "write the stack of", 4: "write the code of", 13: "set the registers of",
         0x420B: "set the signals of", 17: "let go of"}


class TraceError(Exception):
    """The program could not be followed."""


def _ptrace(request, pid, address=0, data=0):
    """One call of ptrace(2). TraceError if Linux refuses it."""
    result = LIBC.ptrace(ctypes.c_long(request), ctypes.c_long(pid),
                         ctypes.c_void_p(address), ctypes.c_void_p(data))
    if result < 0:
        raise TraceError(f"ptrace {request:#x}: {os.strerror(ctypes.get_errno())}")
    return result


def _entered(pid):
    """(number, arguments) when `pid` is about to make a system call."""
    info = ctypes.create_string_buffer(88)
    _ptrace(SYSCALL_INFO, pid, len(info), ctypes.addressof(info))
    if info.raw[0] != ENTRY:
        return None
    number, *arguments = struct.unpack("<7Q", info.raw[24:80])
    return number, arguments


def _text(pid, address):
    """The text at this address in the memory of `pid`, up to its end."""
    with open(f"/proc/{pid}/mem", "rb", 0) as memory:
        memory.seek(address)
        text = b""
        while b"\0" not in text:          # a path can go on in the next page
            part = memory.read(4096 - (address + len(text)) % 4096)
            if not part:
                raise TraceError("a path does not end")
            text += part
    return text.split(b"\0")[0].decode()


def _ours(path):
    """Whether a path is a file. Devices, pipes and sockets are not counted."""
    return path.startswith("/") and not path.startswith("/dev/")


class Namer:
    """Turns system calls into steps. `names` maps process numbers to words, so
    that two runs give equal steps."""

    def __init__(self, names):
        self.names = names
        self.last = {}                    # each process's last step
        self.row = None                   # the step before this one

    def _plain(self, path):
        """The path without process numbers, which change from run to run."""
        for pid, name in self.names.items():
            path = path.replace(f"/proc/{pid}/", f"/proc/{name}/").replace(f"/{pid}-", f"/{name}-")
        head, dash, started = path.partition("/master-")
        return head + dash + "/" + started.partition("/")[2] if dash else path

    def _hold(self, pid, request, target):
        """The name of a request of ptrace, or None when it is no new step."""
        who = self.names.get(target, "a process")
        name = f"{HOLDS[request]} {who}" if request in HOLDS else None
        # A signal came while the process ran our call, and is passed on to it:
        # the same step goes on. When one comes is chance.
        if request == CONT and self.last.get(pid) == f"{who} runs our call":
            return None
        # Repeated until the process is at the right place: how often is chance.
        return None if name == self.last.get(pid) == f"stop {who}" else name

    def _call(self, pid, number, args):
        """The name of a system call, or None when it changes nothing outside."""
        if number == OPEN and args[2] & 3 and _ours(path := _text(pid, args[1])):
            return f"open {self._plain(path)}"
        if number in PATHS:
            return f"{PATHS[number]} {self._plain(_text(pid, args[0]))}"
        if number in PATHS_AT:
            return f"{PATHS_AT[number]} {self._plain(_text(pid, args[1]))}"
        if number in WRITES:
            path = os.readlink(f"/proc/{pid}/fd/{args[TARGET.get(number, 0)]}")
            return f"{WRITES[number]} {self._plain(path)}" if _ours(path) else None
        if number == MMAP and args[3] & 1 and args[2] & 2:
            return "map the switch"
        if number == MUNMAP and self.last.get(pid) == "map the switch":
            return "the switch is set"
        if number == PTRACE:
            return self._hold(pid, args[0], args[1])
        if number == KILL:
            return f"signal {args[1]} to {self.names.get(args[0], 'a process')}"
        if number == WAIT and (self.last.get(pid) or "").startswith("let run "):
            return self.last[pid].removeprefix("let run ") + " runs our call"
        if number == CONNECT:
            return "check connections"
        return "start a program" if number in STARTS else None

    def step(self, pid, number, args):
        """The name of the step, or None if this call is none or belongs to the last one."""
        name = self._call(pid, number, args)
        if name is None or name == self.row == "check connections":
            return None
        self.last[pid] = self.row = name
        return name


def _start(command, **options):
    """Starts `command`, held by us before its first instruction."""
    child = subprocess.Popen(["sh", "-c", 'kill -STOP $$; exec "$@"', "sh", *command], **options)
    os.waitpid(child.pid, os.WUNTRACED)
    _ptrace(SEIZE, child.pid, 0, OPTIONS)
    os.kill(child.pid, signal.SIGCONT)
    return child


def _resume(pid, status):
    """Lets a stopped process go on to its next system call."""
    sig, event = os.WSTOPSIG(status), status >> 16
    try:
        if event == EVENT_STOP and sig in STOPS:
            _ptrace(LISTEN, pid)
        else:
            _ptrace(NEXT_CALL, pid, 0, 0 if event or sig == signal.SIGTRAP | 0x80 else sig)
    except TraceError:
        if Path(f"/proc/{pid}").exists() and ctypes.get_errno() != 3:    # 3: it just died
            raise


def run(command, names, kill_at=None, late=0, **options):
    """The steps of `command`, in order, and its exit code. With `kill_at`, it
    and all that it started are killed just before the step of that number,
    counted from 1. `late` holds it there for so many seconds first, while the
    rest of the machine goes on."""
    child, namer, steps = _start(command, **options), Namer(names), []
    alive = {child.pid}
    while alive:
        pid, status = os.waitpid(-1, 0x40000000)          # __WALL: any kind of child
        if not os.WIFSTOPPED(status):
            alive.discard(pid)
            if pid == child.pid:
                child.returncode = os.waitstatus_to_exitcode(status)
            continue
        alive.add(pid)
        entered = os.WSTOPSIG(status) == signal.SIGTRAP | 0x80 and _entered(pid)
        step = entered and namer.step(pid, *entered)
        if step:
            steps.append(step)
            if len(steps) == kill_at:
                time.sleep(late)
                for one in alive:
                    os.kill(one, signal.SIGKILL)
                kill_at = None
                continue                  # a killed process is not resumed
        _resume(pid, status)
    return steps, child.returncode
