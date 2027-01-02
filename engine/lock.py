"""Lets only one engine work on a ledger. Two engines would start the same worlds
twice, and each would remove machines that the other still needs.
"""

from __future__ import annotations

import fcntl
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .records import Unusable

WAITING = 2.0  # seconds, so that an engine that was just killed can go away


@contextmanager
def alone(ledger: Path) -> Iterator[None]:
    """Holds `ledger` for this process, or raises `Unusable`. The system keeps the lock, and
    drops it when the process ends, also when it is killed. So a file that was left
    beside the ledger locks nothing: it only gives the lock a name."""
    path = ledger.with_name(ledger.name + ".lock")
    until = time.monotonic() + WAITING
    while (held := _taken(path)) is None:
        if time.monotonic() > until:
            raise Unusable(f"another engine is at work on {ledger}: wait until it ends, or stop it")
        time.sleep(0.05)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)  # while it is locked: later it could be the lock of another
        os.close(held)


def _taken(path: Path) -> int | None:
    """The open, locked file. `None` when another engine holds it or has just removed it."""
    held = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # The file can be removed between `open` and `flock`. A lock on a removed file keeps
        # nobody out, so the file that is locked must be the one at `path`.
        if os.path.samestat(os.fstat(held), os.stat(path)):
            return held
    except (BlockingIOError, FileNotFoundError):
        pass  # the caller tries again
    os.close(held)
    return None
