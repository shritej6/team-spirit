"""Runs a command, prints what it prints, and writes each line with its time to a file.

With it one real kill can be shown later with its true times. It changes nothing in the
command: the output and the exit code stay. A kept file has no machine id, no other id of the
cluster and no address, so they are numbered here: the same one gets the same short name.

usage: take.py FILE COMMAND [WORD...]
FILE: {"t": 0, "command": [...]}, then {"t": seconds since the start, "line": text} for each line
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ID = re.compile(r"\b([a-z]{3})_[0-9a-f]{8,}(?:\.[0-9a-f]+)?")
ADDRESS = re.compile(r"\b\d+(?:\.\d+){3}\b")


class Names:
    """Short names for ids and addresses, in the order in which they come."""

    def __init__(self):
        self.known = {}

    def _name(self, found, kind):
        return self.known.setdefault(found, f"{kind}-{sum(name.startswith(kind + '-') for name in self.known.values()) + 1}")

    def plain(self, line):
        line = ID.sub(lambda found: self._name(found[0], found[1]), line)
        return ADDRESS.sub(lambda found: self._name(found[0], "address"), line)


def take(path, command):
    """Returns the exit code of the command."""
    path, names, began = Path(path), Names(), time.monotonic()
    path.parent.mkdir(parents=True, exist_ok=True)
    with (open(path, "w", encoding="utf-8") as file,
          subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                           bufsize=1) as program):
        file.write(json.dumps({"t": 0, "command": command}) + "\n")
        for line in program.stdout:
            at = round(time.monotonic() - began, 3)
            print(line, end="", flush=True)
            file.write(json.dumps({"t": at, "line": names.plain(line.rstrip("\n"))}) + "\n")
            file.flush()
    return program.returncode


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__[__doc__.index("usage:"):])
    sys.exit(take(sys.argv[1], sys.argv[2:]))
