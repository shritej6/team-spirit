#!/usr/bin/env python3
"""Counts the lines that our patches add to Virtax, code and tests apart.

usage: count-patches.py VIRTAX_REPOSITORY FOLDER_OF_PATCHES... (the folders go on in this order)
Each folder is counted on top of the ones before it, in two ways:
  sum      the added lines of each patch, added up. A line that a later patch writes anew counts twice.
  finished the lines that are new in Virtax once all patches of the folder are on it.
An added line is any line: also a comment and an empty one. A file is a test when its name ends
in tests.rs or rig.rs (help for tests, never in a program), or when a folder above it is named
tests or NAME_tests. A test inside a file of code counts as code.
Changes nothing in the repository: the patches go on an index in a temporary folder.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PINNED = "9b72aa87b587c453deee2bed14985a1e7dbb6124"  # Virtax v0.1.29


def is_test(name: str) -> bool:
    *folders, file = name.split("/")
    return file.endswith(("tests.rs", "rig.rs")) or any(
        one == "tests" or one.endswith("_tests") for one in folders
    )


def count(numstat: str) -> dict[str, int]:
    """Adds up what `git ... --numstat` says. A file that is no text has - for its lines."""
    found = {"code": 0, "tests": 0, "removed": 0}
    for line in numstat.splitlines():
        added, removed, name = line.split("\t")
        if added == "-":
            raise SystemExit(f"{name} is not text, so it has no lines to count")
        found["tests" if is_test(name) else "code"] += int(added)
        found["removed"] += int(removed)
    return found


def folders(virtax: Path, names: list[Path]) -> list[dict]:
    counted = []
    with tempfile.TemporaryDirectory() as temporary:
        environment = os.environ | {"GIT_INDEX_FILE": f"{temporary}/index"}

        def git(*arguments: str | Path) -> str:
            return subprocess.run(
                ["git", "-C", virtax, *arguments], env=environment, check=True, capture_output=True, text=True
            ).stdout

        git("read-tree", PINNED)
        before = git("write-tree").strip()
        for folder in names:
            patches = sorted(folder.resolve().glob("*.patch"))
            if not patches:
                raise SystemExit(f"there is no patch in {folder}")
            added = ""
            for patch in patches:
                added += git("apply", "--numstat", patch)
                git("apply", "--cached", patch)
            after = git("write-tree").strip()
            finished = git("diff", "--no-renames", "--numstat", before, after)
            counted.append(
                {"folder": str(folder), "patches": len(patches), "sum": count(added), "finished": count(finished)}
            )
            before = after
    return counted


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    print(json.dumps(folders(Path(sys.argv[1]), [Path(one) for one in sys.argv[2:]]), indent=2))
