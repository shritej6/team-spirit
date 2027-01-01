"""One engine for each ledger."""

from __future__ import annotations

import fcntl
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .records import Unusable

WAITING = 2.0  # for an engine that was just killed to be gone


@contextmanager
def alone(ledger: Path) -> Iterator[None]:
    """Holds `ledger` for this process. Whoever is killed holds it no more: the
    lock is the system's, and the file beside the ledger only its name."""
    path = ledger.with_name(ledger.name + ".lock")
    until = time.monotonic() + WAITING
    while (held := _taken(path)) is None:
        if time.monotonic() > until:
            raise Unusable(f"another engine is at work on {ledger}: wait until it ends, or stop it")
        time.sleep(0.05)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)  # before others can have it
        os.close(held)


def _taken(path: Path) -> int | None:
    """The locked file, or none when another holds it or has just removed it."""
    held = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.samestat(os.fstat(held), os.stat(path)):
            return held
    except (BlockingIOError, FileNotFoundError):
        pass  # the caller tries again
    os.close(held)
    return None
