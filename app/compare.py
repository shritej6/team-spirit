"""usage: python3 -m app.compare BEFORE AFTER   (folders of two recorded runs)

Compares the same futures of two versions of a program: which failures the fix
took away, and which it brought. Prints JSON. Exit code 0: no failure is new and
none is left. 1: some are. 2: the two runs cannot be compared.

A future is the same when the same things happened in it, in the same order. One
in which the work is killed is the same when it was killed before the same step,
by what the step does and not by its number: a fix may take steps out."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from .programs import PROGRAMS
from .record import ENDED, read

# What became of a future, by its state before and after. None: it is not there.
KINDS = {("failed", "passed"): "fixed", ("failed", "failed"): "still", ("passed", "failed"): "new",
         ("passed", "passed"): "same", ("failed", None): "gone", ("passed", None): "left",
         (None, "failed"): "new", (None, "passed"): "added"}


class NotComparable(Exception):
    """The two runs do not ask the same thing."""


def futures(run: Path) -> dict[str, dict[str, object]]:
    """Every planned future of a run that was to end, by what happens in it."""
    worlds = read(run / "run.db", {})["worlds"]
    steps = run / "steps.json"
    if steps.exists():
        names = ["not killed", *_numbered(json.loads(steps.read_text()))]
        found = {names[int(world["answer"])]: world for world in worlds if world["parent"] is not None}
        missing = set(names) - set(found)
        if missing:
            raise NotComparable(f"{run.name} has no record for: {sorted(missing)[0]}")
        return found
    by_name = {world["name"]: world for world in worlds}
    return {_story(world, by_name): world for world in worlds
            if world["state"] not in ("split", "planned")}


def _numbered(steps: list[str]) -> list[str]:
    """The second "write X" is not the first one."""
    seen: Counter[str] = Counter()
    names = []
    for step in steps:
        seen[step] += 1
        names.append(f"{step}, time {seen[step]}" if seen[step] > 1 else step)
    return names


def _story(world: dict, by_name: dict[str, dict]) -> str:
    """Every question on the way with its answer."""
    path = []
    while world["parent"] is not None:
        parent = by_name[world["parent"]]
        asked = json.loads(parent["asked"] or "{}")
        path.append(f"{asked.get('model', asked.get('kind'))}: {world['answer']}")
        world = parent
    return ", ".join(reversed(path))


def compare(before: Path, after: Path) -> dict[str, object]:
    sides = [json.loads((run / "about.json").read_text()) for run in (before, after)]
    programs = [PROGRAMS.get(side["program"]) for side in sides]
    if None in programs or programs[0].folder != programs[1].folder:
        raise NotComparable("these are runs of different missions")
    if any(side.get("failed_to_run") is not False for side in sides):
        raise NotComparable("one of the runs did not finish, or the checker did not agree")
    old, new = futures(before), futures(after)
    rows = []
    for story in [*old, *(story for story in new if story not in old)]:
        one, two = old.get(story), new.get(story)
        if one and two and not programs[0].steps and one["chance"] != two["chance"]:
            raise NotComparable(f"the same future has another chance: {story}")
        states = tuple(world and world["state"] for world in (one, two))
        known = all(state is None or state in ENDED for state in states)
        rows.append({"story": story, "kind": KINDS[states] if known else "unknown",
                     "before": one and _end(one), "after": two and _end(two),
                     "chance": (one or two)["chance"]})
    return {"before": _side(before, sides[0], old), "after": _side(after, sides[1], new), "steps": programs[0].steps,
            "counts": dict(Counter(row["kind"] for row in rows)), "rows": rows,
            "why_gone": programs[1].fewer}


def _end(world: dict) -> dict[str, object]:
    return {"state": world["state"], "note": world["note"], "world": world["name"]}


def _side(run: Path, about: dict, found: dict[str, dict]) -> dict[str, object]:
    states = Counter(world["state"] for world in found.values())
    return {"name": run.name, "title": about["title"], "futures": len(found), "failed": states["failed"],
            "unknown": sum(number for state, number in states.items() if state not in ENDED)}


def main(before: str, after: str) -> int:
    try:
        found = compare(Path(before), Path(after))
    except (NotComparable, OSError, KeyError, ValueError) as error:
        print(f"cannot compare: {error}", file=sys.stderr)
        return 2
    print(json.dumps(found, indent=2))
    counts = found["counts"]
    return int(any(counts.get(kind) for kind in ("new", "still", "unknown")))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
