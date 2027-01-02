"""Knows which run goes on in a folder, also when the app that started it has ended.

Only one run at a time goes on in a folder. The lock of a file says whether there is one."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import BinaryIO

try:
    import fcntl
except ImportError:  # Windows, where the app only shows runs
    fcntl = None


class Going:
    """A file that holds the name of the run. The processes of the run inherit it open and locked.
    The system ends the lock when the last of them ends, however it ends."""

    def __init__(self, folder: Path) -> None:
        self._path = folder / ".going-on"
        self._looking = threading.Lock()  # to look is to take the lock for a moment, so two may not look at once

    def begin(self, name: str) -> BinaryIO | None:
        """The locked file, for the first process of the new run. None: another run goes on."""
        with self._looking:
            file = self._path.open("ab")
            if not _take(file):
                file.close()
                return None
            file.truncate(0)
            file.write(name.encode())
            file.flush()
            return file

    def name(self) -> str | None:
        """The run that goes on now, or None."""
        if fcntl is None or not self._path.exists():
            return None
        with self._looking, self._path.open("rb") as file:
            return None if _take(file) else self.last()

    def last(self) -> str | None:
        """The run that began last, whether it goes on or not."""
        return self._path.read_text() if self._path.exists() else None


def _take(file: BinaryIO) -> bool:
    """Takes the lock if it is free, and never waits for it."""
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True
