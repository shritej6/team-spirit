#!/usr/bin/env python3
"""Writes build.json beside the programs that build-change.sh made.

usage: build-note.py FOLDER CARGO_MESSAGES VIRTAX_COMMIT OUR_COMMIT [PATCH...]
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

PROGRAMS = ("virtax-control", "virtax-worker", "virtax-ingress", "virtax-vmm", "vx")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cluster_build(messages: Path) -> str:
    """The id that Virtax gives to the sources of its shared log, as cargo reported it."""
    found = set()
    for line in messages.read_text().splitlines():
        message = json.loads(line)
        if message.get("reason") == "build-script-executed":
            found.update(value for key, value in message["env"] if key == "VIRTAX_CLUSTER_BUILD")
    if len(found) != 1:
        raise SystemExit(f"cargo reported {len(found)} cluster builds, not one: {sorted(found)}")
    return found.pop()


def note(folder: Path, messages: Path, virtax: str, ours: str, patches: list[Path]) -> dict:
    applies = subprocess.run(
        [folder / "virtax-control", "applies"], check=True, capture_output=True, text=True
    ).stdout
    return {
        "virtax": virtax,
        "commit": ours,
        "patches": {patch.name: sha256(patch) for patch in patches},
        "cluster_build": cluster_build(messages),
        "applies": json.loads(applies),
        "planted": False,
        "profile": "no-lto",
        "programs": {name: sha256(folder / name) for name in PROGRAMS},
    }


def main() -> None:
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1])
    written = note(folder, Path(sys.argv[2]), sys.argv[3], sys.argv[4], [Path(p) for p in sys.argv[5:]])
    text = json.dumps(written, indent=2) + "\n"
    (folder / "build.json").write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
