"""A job queue: a small program of your own, put under test. usage: jobs.py before|now

How it starts    The queue hands two jobs, one after the other, to a worker. Each job
                 takes 5 items off a shelf. The worker is a process of its own, and the
                 shelf is a database on the disk. A job that is not acknowledged is
                 handed out once more, and after that it is left for a person to look at.
What is uncertain, asked of the quantum device (simulated), at each delivery:
  killed         the worker is killed after the work, before it acknowledges
  ack_lost       its acknowledgement never reaches the queue
Their chances    are in models.json: 1/100 and 1/50. Assumed, not measured.
What is right    Each job took its items off the shelf exactly once.
A failure        A job was done twice, or never.
To repeat it     python3 demo/own/laptop.py demo/own before --future root:0.none.none.none.none

before: the worker does every job that it is handed.
now: it writes the job's number down together with the work, and does no job twice.
"""

import contextlib
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from qpu import Qpu

JOBS, DELIVERIES, ITEMS = 2, 2, 5


def work(shelf, job, how):
    """The items leave the shelf and the job is written down together, or not at all."""
    with shelf:
        new = shelf.execute("INSERT OR IGNORE INTO done VALUES (?)", (job,)).rowcount
        if new or how == "before":
            shelf.execute("INSERT INTO taken VALUES (?, ?)", (job, ITEMS))


def worker(database, job, how, queue):
    """One delivery. `queue` is the pipe on which the queue waits for "done"."""
    device = Qpu()
    with contextlib.closing(sqlite3.connect(database)) as shelf:
        work(shelf, job, how)
    if device.draw("killed"):
        os.kill(os.getpid(), signal.SIGKILL)
    if not device.draw("ack_lost"):
        os.write(queue, b"done")


def deliver(database, job, how):
    """Whether the worker acknowledged the job."""
    here, there = os.pipe()
    command = [sys.executable, "-B", __file__, "worker", database, str(job), how, str(there)]
    with subprocess.Popen(command, pass_fds=[there]), open(here, "rb") as answers:
        os.close(there)
        return answers.read() == b"done"


def problems(database):
    """What is wrong with the shelf, in words."""
    with contextlib.closing(sqlite3.connect(database)) as shelf:
        taken = dict(shelf.execute("SELECT job, sum(items) FROM taken GROUP BY job"))
    times = {job: taken.get(job, 0) // ITEMS for job in range(1, JOBS + 1)}
    return [f"job {job} was done {count} times" for job, count in times.items() if count != 1]


def main(how):
    """Runs the queue once, and gives the verdict."""
    device = Qpu()
    with tempfile.TemporaryDirectory(prefix="jobs-") as folder:
        database = str(Path(folder) / "shelf.db")
        with contextlib.closing(sqlite3.connect(database)) as shelf:
            shelf.executescript("CREATE TABLE done (job INTEGER PRIMARY KEY); CREATE TABLE taken (job INTEGER, items INTEGER)")
        for job in range(1, JOBS + 1):
            acknowledged = any(deliver(database, job, how) for _ in range(DELIVERIES))
            print(f"job {job}: {'acknowledged' if acknowledged else 'left for a person to look at'}", file=sys.stderr)
        wrong = problems(database)
    device.verdict(not wrong, "; ".join(wrong) or "each job was done once")


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        worker(sys.argv[2], int(sys.argv[3]), sys.argv[4], int(sys.argv[5]))
    elif sys.argv[1:] in (["before"], ["now"]):
        main(sys.argv[1])
    else:
        sys.exit(__doc__)
