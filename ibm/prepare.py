"""usage: python3 -m ibm.prepare DATA FOLDER

Checks the data set in DATA and writes a folder for each circuit, with what the
engine, the machine and the checker need: the table of chances, the different
outcomes, and every shot. Prints the source and the names of the circuits.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import record
from .world import TABLE


def prepare(data: Path, out: Path) -> tuple[str, list[str]]:
    """Writes the folders. Returns the source and the names of the circuits.

    Raises DataError when the data set is not sound."""
    original, normal = record.load(data)
    for circuit, derived in zip(original["circuits"], normal["circuits"], strict=True):
        folder = out / circuit["name"]
        folder.mkdir(parents=True)
        outcomes = derived["outcomes"]
        model = {TABLE: {"one_of": [outcome["share"] for outcome in outcomes]}}
        (folder / "models.json").write_text(json.dumps(model) + "\n")
        (folder / "outcomes.txt").write_text("".join(f"{o['outcome']}\n" for o in outcomes))
        (folder / "records.txt").write_text("".join(f"{line}\n" for line in record.lines(circuit)))
        (folder / "circuit.txt").write_text(circuit["name"] + "\n")
    return original["source"], [circuit["name"] for circuit in original["circuits"]]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        source, names = prepare(Path(sys.argv[1]), Path(sys.argv[2]))
        print(source, *names)
    except record.DataError as problem:
        sys.exit(f"refused: {problem}")
