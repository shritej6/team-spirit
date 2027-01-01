"""usage: python3 -m app.published

What a recorded run is held against: the checksum of each of its files, and what
became of the same futures when they ran again elsewhere. Without this a run only
has to agree with itself, and one that was rewritten with care does.

Writes results/app.sha256 for the recorded runs. Only for a run that is new: who
changes a run and this list too is seen in Git's history, and not here."""

from __future__ import annotations

import gzip
import hashlib
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .cluster import ROOT

LIST = ROOT / "results/app.sha256"
RECORDED, RELEASED = ROOT / "results/app", ROOT / "app/released.json"
# A recorded run: the same futures run again by the checker on plain Linux, and the
# lines that tell of it among those of the one future that ran 2,400 times more.
AGAIN = {"upgrade-before-0101-030518": ("results/upgrade-repeated-before.jsonl", "before"),
         "upgrade-now-0101-020849": ("results/upgrade-repeated-now.jsonl", "now")}
OFTEN = "results/measures-again.jsonl.gz"


def files(run: Path) -> list[Path]:
    return sorted(path for path in run.rglob("*") if path.is_file() and path.name != ".DS_Store")


def _id(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def listed() -> dict[str, str]:
    """The checksum of each file by name, as RUN/FILE."""
    return {name: number for number, name in (line.split("  ", 1) for line in LIST.read_text().splitlines())}


def changed(run: Path) -> list[str]:
    """What is different in a run from what was published, in words."""
    wanted = {name: number for name, number in listed().items() if name.startswith(f"{run.name}/")}
    if not wanted:
        return [f"{run.name} is not in {LIST.name}"]
    found = {f"{run.name}/{path.relative_to(run)}": _id(path) for path in files(run)}
    return [f"{name} {'is missing' if name not in found else 'was not published' if name not in wanted else 'was changed'}"
            for name in sorted(wanted.keys() | found.keys()) if wanted.get(name) != found.get(name)]


def released_changed() -> bool:
    return listed().get(RELEASED.name) != _id(RELEASED)


@lru_cache
def again(run: str) -> dict[str, dict[str, int]]:
    """How often each future of a recorded run passed and failed when it ran again, by its answer."""
    if run not in AGAIN:
        return {}
    file, version = AGAIN[run]
    counts: dict[str, Counter[str]] = {}
    for line in map(json.loads, (ROOT / file).read_text().splitlines()):
        counts.setdefault(line["answer"], Counter())[line["state"]] += 1
    for line in map(json.loads, gzip.decompress((ROOT / OFTEN).read_bytes()).decode().splitlines()):
        if line["how"] == version:
            counts.setdefault(str(line["number"]), Counter())["passed" if line["passed"] else "failed"] += 1
    return {answer: {state: count[state] for state in ("passed", "failed")} for answer, count in counts.items()}


def otherwise(run: str, worlds: list[dict]) -> list[str]:
    """The futures of a run that mostly ended otherwise when they ran again."""
    found = []
    for world in worlds:
        count = again(run).get(world["answer"] or "")
        if count and world["state"] in count and 2 * count[world["state"]] <= sum(count.values()):
            found.append(f"{world['name']} is recorded as {world['state']}, and it did so in {count[world['state']]} of {sum(count.values())} runs")
    return found


if __name__ == "__main__":
    lines = [f"{_id(path)}  {path.relative_to(RECORDED)}" for run in sorted(RECORDED.iterdir()) if run.is_dir() for path in files(run)]
    LIST.write_text("\n".join([*lines, f"{_id(RELEASED)}  {RELEASED.name}"]) + "\n")
    print(f"{len(lines) + 1} files in {LIST.relative_to(ROOT)}")
