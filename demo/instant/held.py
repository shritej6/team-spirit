"""The stepper of demo/upgrade/steps.py, with a question at each step: while the
program is held just before it, `at` is called and says if it is killed there.
This is the place where instant.py lets the whole machine be saved.
"""
import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "upgrade"))
import steps  # noqa: E402


def run(command, names, at, **options):
    """The steps of `command`, in order, and its exit code. `at(number, step,
    processes)` is called at each step, counted from 1, with the processes that
    were started. When it gives True, all of them are killed there."""
    child, namer, done = steps._start(command, **options), steps.Namer(names), []
    alive = {child.pid}
    while alive:
        pid, status = os.waitpid(-1, 0x40000000)          # __WALL: any kind of child
        if not os.WIFSTOPPED(status):
            alive.discard(pid)
            if pid == child.pid:
                child.returncode = os.waitstatus_to_exitcode(status)
            continue
        alive.add(pid)
        entered = os.WSTOPSIG(status) == signal.SIGTRAP | 0x80 and steps._entered(pid)
        step = entered and namer.step(pid, *entered)
        if step:
            done.append(step)
            if at(len(done), step, alive):
                for one in alive:
                    os.kill(one, signal.SIGKILL)
                at = _never
                continue                  # a killed process is not resumed
        steps._resume(pid, status)
    return done, child.returncode


def _never(_number, _step, _processes):
    """The answer after the kill: what is still running is not asked about."""
    return False
