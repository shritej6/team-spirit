#!/usr/bin/env python3
"""Lets cargo see which source files really changed since the build in a cache.

Cargo compares times, not contents. A fresh checkout has only new times, so cargo would build
all of Virtax's own code again. `save` notes the checksum and the time of each file after
a build. `restore` gives a file its old time again only when its content is the same one.
All others keep their new time, and cargo builds them.

usage: keep-times.py save|restore CHECKOUT
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

NOTE = Path("target/times.json")


def sources(checkout: Path) -> dict[str, str]:
    """The checksum of each file that Git knows, by its path."""
    listed = subprocess.run(
        ["git", "-C", checkout, "ls-files", "-z"], check=True, capture_output=True, text=True
    ).stdout
    found = {}
    for name in listed.split("\0"):
        path = checkout / name
        if name and path.is_file() and not path.is_symlink():
            found[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def folders(files: dict[str, str]) -> dict[str, str]:
    """One checksum for each folder, over the names and contents of all that is in it.

    A build script may watch a folder, and then a file that went away must be seen too."""
    inside: dict[str, list[str]] = {}
    for name in sorted(files):
        for parent in Path(name).parents:
            inside.setdefault(str(parent), []).append(f"{name} {files[name]}")
    return {name: hashlib.sha256("\n".join(lines).encode()).hexdigest() for name, lines in inside.items()}


def everything(checkout: Path) -> dict[str, str]:
    files = sources(checkout)
    return files | folders(files)


def save(checkout: Path) -> None:
    note = {name: [checksum, (checkout / name).stat().st_mtime_ns] for name, checksum in everything(checkout).items()}
    (checkout / NOTE).write_text(json.dumps(note))


def restore(checkout: Path) -> None:
    if not (checkout / NOTE).exists():
        print("no build is kept: all is built", file=sys.stderr)
        return
    note, same, now = json.loads((checkout / NOTE).read_text()), 0, everything(checkout)
    for name, checksum in now.items():
        kept, time = note.get(name, (None, 0))
        if kept == checksum:
            os.utime(checkout / name, ns=(time, time))
            same += 1
    print(f"{same} of {len(now)} files and folders are as in the kept build", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("save", "restore"):
        raise SystemExit(__doc__)
    {"save": save, "restore": restore}[sys.argv[1]](Path(sys.argv[2]))
