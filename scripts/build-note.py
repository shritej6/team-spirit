#!/usr/bin/env python3
"""Writes build.json beside the programs that build-change.sh made.

usage: build-note.py FOLDER CARGO_MESSAGES VIRTAX_COMMIT OUR_COMMIT [PATCH...]
Run it in the checkout of Virtax that was built.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

# What Virtax counts in the id of its shared log: SOURCES and NAMED in cluster/build_id.rs.
SOURCES = ("cluster/src", "cluster/proto", "cluster/protocol/src", "machine/src", "machine/proto")
NAMED = (
    "cluster/build.rs", "cluster/build_id.rs", "cluster/protocol/build.rs", "machine/build.rs",
    "cluster/Cargo.toml", "cluster/protocol/Cargo.toml", "machine/Cargo.toml",
)  # fmt: skip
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


def counted_again(checkout: Path) -> str:
    """The same id, counted here from the sources.

    The program that counts it for cargo has its folder built in. In a copy of a build folder it
    goes on counting the first folder, and then two different builds have one id."""
    listed = subprocess.run(
        ["git", "-C", checkout, "ls-files", "-z", "--", *SOURCES], check=True, capture_output=True, text=True
    ).stdout.split("\0")
    names = {name for name in listed if name.endswith((".rs", ".proto"))} | set(NAMED)
    total = hashlib.sha256()
    for name in sorted(names, key=lambda name: Path(name).parts):
        for part in (name.encode(), (checkout / name).read_bytes()):
            total.update(len(part).to_bytes(8, "little") + part)
    return total.hexdigest()[:16]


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
        "planted": any(patch.parent.name == "planted" for patch in patches),
        "profile": "no-lto",
        "programs": {name: sha256(folder / name) for name in PROGRAMS},
    }


def main() -> None:
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1])
    said, real = cluster_build(Path(sys.argv[2])), counted_again(Path.cwd())
    if said != real:
        raise SystemExit(f"refused: the build says {said}, but its sources are {real}: cargo clean -p virtax-cluster")
    written = note(folder, Path(sys.argv[2]), sys.argv[3], sys.argv[4], [Path(p) for p in sys.argv[5:]])
    text = json.dumps(written, indent=2) + "\n"
    (folder / "build.json").write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
