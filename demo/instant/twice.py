"""A planted fault that only a pair of kills can show: a repair that is not safe
to kill. The first run never touches nginx. A run that finds the note of a
killed one stops a worker process while it repairs, and lets it go on after.
Killed in between, it leaves that worker stopped, and its customers get no answer.
usage: twice.py apply --pid PID
"""
import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(path) for path in (HERE.parent / "shield", HERE.parents[1] / "shield")]
from nginx import Server  # noqa: E402

NOTE = Path("/var/lib/upgrade-twice")
repairs = NOTE.exists() and NOTE.read_text() == "begun"
NOTE.write_text("begun")
if repairs:
    worker = Server(int(sys.argv[3])).processes()[1]
    os.kill(worker, signal.SIGSTOP)
    NOTE.write_text("repaired")
    os.kill(worker, signal.SIGCONT)
NOTE.write_text("done")
