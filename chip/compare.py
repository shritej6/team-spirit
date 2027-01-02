"""Decodes whole recordings with NVIDIA's server and compares with Google.

usage: python3 -m chip.compare [--limit MB] FOLDER...

Each FOLDER is one of Google's public recordings. The comparison is with the answers
that Google published for its own decoder. No Virtax and no quantum computer is used.

Prints one JSON object. Exit code 0: every answer is the published one. 1: some
differ, see `differ`. 2: could not run, or the server needs more memory than
the limit.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
from pathlib import Path

from . import dataset
from .server import Client, Server, ServerError, program


def answers(client: Client, recorded: list[dataset.Shot]) -> list[int]:
    """One answer for each shot. The same detectors are asked only once."""
    known: dict[str, int] = {}
    for shot in recorded:
        if shot.detectors not in known:
            known[shot.detectors] = client.decode(shot.detectors)
    return [known[shot.detectors] for shot in recorded]


def compare(folder: Path, work: Path, limit: int) -> dict[str, object]:
    """Decodes one recording and counts the wrong answers, ours and the published ones.

    Raises ServerError when the server does not answer or needs more than `limit` bytes."""
    recorded, theirs = dataset.shots(folder), dataset.published(folder)
    if len(theirs) != len(recorded):
        raise ServerError(f"{len(theirs)} published answers for {len(recorded)} shots")
    dataset.prepare(folder, work, "shots")
    with Server(program(), work / "config.yaml", work / "log") as server:
        client = Client(server.port)
        ours = answers(client, recorded)
        client.close()
        memory = server.peak_memory()
    if memory > limit:
        raise ServerError(f"stopped: the server needs {memory / 1e6:.0f} MB of memory")
    differ = [n for n, pair in enumerate(zip(ours, theirs)) if pair[0] != pair[1]]
    flips = [shot.flipped for shot in recorded]
    return {
        "recording": folder.name, "shots": len(recorded),
        "different_shots": len(set(recorded)),
        "wrong_nvidia_server": sum(a != b for a, b in zip(ours, flips)),
        "wrong_published": sum(a != b for a, b in zip(theirs, flips)),
        "differ": len(differ), "first_that_differ": differ[:10],
        "start_seconds": round(server.start_seconds, 3),
        "peak_memory_mb": round(memory / 1e6, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--limit", type=float, default=1000, help="MB of memory (default 1000)")
    args = parser.parse_args()
    results = []
    for folder in args.folders:
        with tempfile.TemporaryDirectory() as work:
            try:
                results.append(compare(folder, Path(work), int(args.limit * 1e6)))
            except (ServerError, OSError, ValueError) as error:
                print(f"{folder.name}: {error}", file=sys.stderr)
                return 2
    print(json.dumps({
        "data": "https://doi.org/10.5281/zenodo.6804040", "decoder": "cudaq-qec 0.9.1, pymatching",
        "machine": platform.machine(), "gpu": False, "virtax": False, "recordings": results,
    }, indent=2))
    return int(any(result["differ"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
