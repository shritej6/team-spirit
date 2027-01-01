"""usage: python3 -m app.lineage RUN   (the folder of a run, or the name of a recorded one)

Where each execution of a run comes from: its parent, the question and answer that
made it, the exact chance, the saved point that it was started from, and what is
recorded of it. Prints JSON. Exit code 0: the chances add up. 1: they do not. 2: the
run cannot be read.

Three kinds of entry, because not every row of a ledger is an execution:
  execution   a machine ran this future to its end, or was lost in it
  question    a machine came here and asked, and its future was split in the answers
  never run   planned, and no machine was ever started for it

Ids of machines and saved points stay out: a point is shown by a hash of its id.
What an older ledger does not hold is null, which means not known."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from fractions import Fraction
from pathlib import Path

from . import record
from .cluster import ROOT

RECORDED = ROOT / "results/app"
# What the page does not need, so app.record does not give it.
MORE = {"worlds": ("name", "p", "weight", "runs"), "splits": ("world", "points", "whole")}


def folder(run: str) -> Path:
    """A run by its folder, or by its name when it is a recorded one."""
    found = next((path for path in (Path(run), RECORDED / run) if (path / "about.json").is_file()), None)
    if found is None:
        raise FileNotFoundError(f"there is no run {run}")
    return found


def hashed(point: str) -> str:
    return hashlib.sha256(point.encode()).hexdigest()[:16]


def _more(ledger: Path) -> dict[str, dict[str, dict[str, object]]]:
    """Exact chances and what the engine noted, by the name of the world."""
    found = {}
    with closing(record._open(ledger)) as db:
        db.row_factory = sqlite3.Row
        for table, wanted in MORE.items():
            there = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            names = ", ".join(name if name in there else f"NULL AS {name}" for name in wanted)
            found[table] = {row[0]: dict(row) for row in db.execute(f"SELECT {names} FROM {table}")}
    return found


def _kind(world: dict) -> str:
    if world["state"] == "split":
        return "question"
    return "never run" if world["state"] == "planned" and not world["tries"] else "execution"


def _asked(world: dict) -> dict[str, object] | None:
    return json.loads(world["asked"]) if world["asked"] else None


def _points(more: dict, name: str) -> list[str] | None:
    points = more["splits"].get(name, {}).get("points")
    return None if points is None else [hashed(point) for point in json.loads(points)]


def _began(world: dict, worlds: dict[str, dict], more: dict) -> dict[str, object] | None:
    """Whether its machine is a copy, and of which saved future. The machine that
    asked a question goes on with one of the answers, so it was not copied there."""
    at = world
    while at["parent"] is not None:
        parent = worlds[at["parent"]]
        asker = (_asked(parent) or {}).get("machine")
        if asker is None:
            return None
        if asker != world["machine"]:
            return {"how": "copy", "from": parent["name"], "points": _points(more, parent["name"])}
        at = parent
    return {"how": "went on", "from": None, "points": None}


def _evidence(world: dict, looked: dict, steps: bool) -> list[str]:
    """What is recorded of an execution, besides its place in the run."""
    there = {"verdict": world["state"] in record.ENDED, "note": bool(world["note"]),
             "list of steps": steps, "server": world["server"] is not None, "looked into": world["name"] in looked}
    return [name for name, known in there.items() if known]


def _entry(world: dict, worlds: dict[str, dict], more: dict, depth: int) -> dict[str, object]:
    exact, parent = more["worlds"][world["name"]], worlds.get(world["parent"])
    asked = _asked(parent) if parent else None
    return {"id": world["name"], "kind": _kind(world), "parent": world["parent"], "depth": depth,
            "question": asked and {key: value for key, value in asked.items() if key != "machine"},
            "answer": world["answer"] if parent else None,
            "chance": {"answer": exact["p"], "path": exact["weight"], "about": world["chance"]},
            "state": world["state"]}


def _execution(world: dict, worlds: dict[str, dict], more: dict, looked: dict, steps: bool) -> dict[str, object]:
    verdicts = more["worlds"][world["name"]]["runs"]
    return {"began_as": _began(world, worlds, more), "server": world["server"], "tries": world["tries"],
            "verdict": world["state"] if world["state"] in record.ENDED else None, "note": world["note"],
            "verdicts": verdicts, "repeated": None if verdicts is None else verdicts > 1,
            "evidence": _evidence(world, looked, steps)}


def _question(name: str, children: list[dict], more: dict) -> tuple[dict[str, object], list[str]]:
    """A split future, the chance of the answers that are not listed, and what is wrong."""
    exact, whole = more["worlds"], more["splits"].get(name, {}).get("whole")
    weight = Fraction(exact[name]["weight"])
    wrong = [f"{child['name']}: its chance is not that of {name} times that of its answer" for child in children
             if Fraction(exact[child["name"]]["weight"]) != weight * Fraction(exact[child["name"]]["p"])]
    remaining = weight * (1 - sum(Fraction(exact[child["name"]]["p"]) for child in children))
    if remaining < 0:
        wrong.append(f"{name}: its answers add to more than it")
    if whole and remaining > 0:
        wrong.append(f"{name}: all answers are said to be listed, and they add to less than it")
    return {"points": _points(more, name), "answers": len(children), "remaining": str(remaining),
            "all_answers_listed": None if whole is None else bool(whole)}, wrong


def _sums(entries: list[dict], wrong: list[str]) -> dict[str, object]:
    """Where the whole chance, 1, went."""
    parts: dict[str, Fraction] = defaultdict(Fraction)
    for entry in entries:
        if entry["kind"] == "question":
            parts["not_listed"] += Fraction(entry["remaining"])
        else:
            part = "never_run" if entry["kind"] == "never run" else entry["verdict"] or "no_verdict"
            parts[part] += Fraction(entry["chance"]["path"])
    if sum(parts.values()) != 1 and not wrong:
        wrong = ["the chances of the run do not add to 1"]
    names = ("passed", "failed", "no_verdict", "never_run", "not_listed")
    return {"ok": not wrong, "problems": wrong, **{name: str(parts[name]) for name in names}}


def trace(run: Path) -> dict[str, object]:
    """Every entry of a run, a parent before its children, and the check of its sums."""
    def told(name: str) -> dict:
        return json.loads((run / name).read_text()) if (run / name).exists() else {}

    # Read first: in a run that goes on, a world can be added in between.
    more = _more(run / "run.db")
    found = record.read(run / "run.db", told("places.json"))["worlds"]
    worlds = {world["name"]: world for world in found if world["name"] in more["worlds"]}
    about, looked, steps = told("about.json"), told("inside.json"), (run / "steps.json").exists()
    children, depths = defaultdict(list), {}
    for name, world in worlds.items():
        children[world["parent"]].append(world)
        depths[name] = 0 if world["parent"] is None else depths[world["parent"]] + 1
    entries, problems = [], []
    for name, world in worlds.items():
        entry = _entry(world, worlds, more, depths[name])
        if entry["kind"] == "question":
            added, wrong = _question(name, children[name], more)
            problems += wrong
            entry |= added
        elif entry["kind"] == "execution":
            entry |= _execution(world, worlds, more, looked, steps)
        entries.append(entry)
    return {"run": run.name, "program": about.get("program"), "title": about.get("title"),
            "checker_agreed": about.get("failed_to_run") is False,
            "counts": dict(Counter(entry["kind"] for entry in entries)),
            "sums": _sums(entries, problems), "entries": entries}


def main(run: str) -> int:
    try:
        found = trace(folder(run))
    except (OSError, sqlite3.Error, KeyError, ValueError) as error:
        print(f"cannot read the run: {error}", file=sys.stderr)
        return 2
    print(json.dumps(found, indent=2))
    return 0 if found["sums"]["ok"] else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
