"""usage: python3 -m app.published

Compares a recorded run with what was published: the checksum of each of its files, and
how the same futures ended when they ran again on plain Linux. Without this, a run that
somebody rewrote with care would still agree with itself.

As a command it writes results/app.sha256, the list of checksums. Use it only after you
add a recorded run. A change of both a run and this list shows only in Git's history."""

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
# A recorded run: the file of its futures, each run again by the checker on plain Linux, and
# the version that its lines have in OFTEN. OFTEN holds one future that ran 2,400 times more.
AGAIN = {"upgrade-before-0101-030518": ("results/upgrade-repeated-before.jsonl", "before"),
         "upgrade-now-0101-020849": ("results/upgrade-repeated-now.jsonl", "now")}
OFTEN = "results/measures-again.jsonl.gz"
COPIES = 3  # of each bit in the vote mission. Copies 3n, 3n+1 and 3n+2 belong to bit n


def files(run: Path) -> list[Path]:
    """The files of a run, without those that a Mac leaves in a folder."""
    return sorted(path for path in run.rglob("*") if path.is_file() and path.name != ".DS_Store" and not path.name.startswith("._"))


def _id(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def listed() -> dict[str, str]:
    """The checksum of each published file, by its name: RUN/FILE, or FILE for those of beside()."""
    return {name: number for number, name in (line.split("  ", 1) for line in LIST.read_text().splitlines())}


def changed(run: Path) -> list[str]:
    """What is different in a run from what was published, one text for each file. Empty: nothing."""
    wanted = {name: number for name, number in listed().items() if name.startswith(f"{run.name}/")}
    if not wanted:
        return [f"{run.name} is not in {LIST.name}"]
    found = {f"{run.name}/{path.relative_to(run)}": _id(path) for path in files(run)}
    return [f"{name} {'is missing' if name not in found else 'was not published' if name not in wanted else 'was changed'}"
            for name in sorted(wanted.keys() | found.keys()) if wanted.get(name) != found.get(name)]


def beside() -> list[Path]:
    """The files outside the runs that the page or a check uses."""
    return [RELEASED, *(ROOT / file for file, _ in AGAIN.values()), ROOT / OFTEN]


def beside_changed() -> list[str]:
    """Which of those files are not the ones that were published."""
    wanted = listed()
    return [path.name for path in beside() if not path.is_file() or wanted.get(path.name) != _id(path)]


@lru_cache
def again(run: str) -> dict[str, dict[str, int]]:
    """How often each future of a recorded run passed and failed when it ran again, by its
    answer. Empty for a run that did not run again."""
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
    """What is wrong with the verdicts of a run, in words. For the vote, the flipped copies give
    the verdict. For an upgrade, more than half of the runs on plain Linux must have ended so."""
    known, found = again(run), []
    if run.startswith("vote-"):
        return [f"{world['name']} is recorded as {world['state']}, and these flips give the other verdict"
                for world in worlds if world["state"] in ("passed", "failed") and (world["state"] == "failed") != _outvoted(world["answer"])]
    if run.startswith("upgrade-") and not known:
        return ["it has no second run on plain Linux to be held against"]
    for world in worlds:
        count = known.get(world["answer"] or "")
        if known and not count and world["state"] in ("passed", "failed"):
            found.append(f"{world['name']} has no second run on plain Linux to be held against")
        if count and world["state"] in count and 2 * count[world["state"]] <= sum(count.values()):
            found.append(f"{world['name']} is recorded as {world['state']}, and it did so in {count[world['state']]} of {sum(count.values())} runs")
    return found


def _outvoted(flipped: str) -> bool:
    """Whether two copies of one bit are among those that flipped."""
    bits = [] if flipped == "none" else [int(copy) // COPIES for copy in flipped.split(",")]
    return len(set(bits)) < len(bits)


if __name__ == "__main__":
    lines = [f"{_id(path)}  {path.relative_to(RECORDED)}" for run in sorted(RECORDED.iterdir()) if run.is_dir() for path in files(run)]
    lines += [f"{_id(path)}  {path.name}" for path in beside()]
    LIST.write_text("\n".join(lines) + "\n")
    print(f"{len(lines)} files in {LIST.relative_to(ROOT)}")
