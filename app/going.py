"""The one run that goes on in a folder, also after the app that started it was ended."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import BinaryIO

try:
    import fcntl
except ImportError:  # Windows, where the app only shows runs
    fcntl = None


class Going:
    """A file that the processes of a run hold locked until the last of them ends. It has the
    run's name. The system lets go of it however they end, so nothing is left to clear."""

    def __init__(self, folder: Path) -> None:
        self._path = folder / ".going-on"
        self._looking = threading.Lock()  # a look takes the lock too, for a moment

    def begin(self, name: str) -> BinaryIO | None:
        """The locked file, to be given to the run's first process. None: a run goes on."""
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
        """The run that goes on now."""
        if fcntl is None or not self._path.exists():
            return None
        with self._looking, self._path.open("rb") as file:
            return None if _take(file) else self.last()

    def last(self) -> str | None:
        """The run that began last, whether it goes on or not."""
        return self._path.read_text() if self._path.exists() else None


def _take(file: BinaryIO) -> bool:
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True
