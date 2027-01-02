#!/usr/bin/env python3
"""Refuses a server that runs any other Virtax program than those of one build.

Looks at the programs that run, not at the files on disk: a service that was not started
again still runs the old one. The console has no part in our change and is not looked at.
Exit code 1 when a program is of another build, or one that must run does not.

usage: running-programs.py FOLDER [--must NAME,NAME...] [--proc FOLDER]
       running-programs.py FOLDER --folder-only    looks only if the folder is one build
Needs root, to read which program a process runs.
"""

import argparse
import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

PROGRAMS = ("virtax-control", "virtax-worker", "virtax-ingress", "virtax-vmm")
DELETED = " (deleted)"  # what Linux adds when the file of a running program was replaced


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def running(proc: Path) -> Iterator[tuple[int, str, str]]:
    """Each Virtax process: its number, its program, the checksum of what it runs."""
    for process in proc.iterdir():
        if not process.name.isdigit():
            continue
        try:
            # A file that was kept aside, as virtax-worker.stock, is that program too.
            name = (process / "exe").readlink().name.removesuffix(DELETED).removesuffix(".stock")
            if name in PROGRAMS:
                yield int(process.name), name, sha256(process / "exe")
        except (FileNotFoundError, ProcessLookupError):
            continue  # it ended while we looked, or is a thread of the kernel


def damaged(folder: Path, build: dict) -> list[str]:
    """What is wrong with the folder itself: a file that is not of its own build."""
    return [
        f"{name} in the folder is not the one of its build.json"
        for name, wanted in build["programs"].items()
        if sha256(folder / name) != wanted
    ]


def wrong(build: dict, must: list[str], found: list[tuple[int, str, str]]) -> list[str]:
    faults = [
        f"process {number} runs another {name} than this build: {checksum[:12]}"
        for number, name, checksum in found
        if checksum != build["programs"][name]
    ]
    there = {name for _, name, _ in found}
    return faults + [f"{name} does not run" for name in must if name not in there]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--must", default="", help="programs that must run, with commas")
    parser.add_argument("--proc", type=Path, default=Path("/proc"))
    parser.add_argument("--folder-only", action="store_true")
    given = parser.parse_args()
    build = json.loads((given.folder / "build.json").read_text())
    faults = damaged(given.folder, build)
    found = [] if given.folder_only else sorted(running(given.proc))
    faults += wrong(build, [name for name in given.must.split(",") if name], found)
    if faults:
        raise SystemExit("refused, this is not one build:\n  " + "\n  ".join(faults))
    for number, name, checksum in found:
        print(f"process {number} runs our {name} {checksum[:12]}")


if __name__ == "__main__":
    main()
