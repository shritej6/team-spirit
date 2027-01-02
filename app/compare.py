"""usage: python3 -m app.compare BEFORE AFTER   (folders of two recorded runs)

Compares the same futures of two versions of a program: which failures the fix
took away, and which it brought. Prints JSON. Exit code 0: no failure is new and
none is left. 1: some are, or a future has no result. 2: the runs cannot be compared.

A future is the same when the same things happened in it, in the same order. One
in which the work is killed is the same when it was killed before the same step,
by what the step does and not by its number: a fix may take steps out.

Each future must have one record in each run, and each record its place. Nothing
is counted when a record is there twice, or says something that cannot be."""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from .programs import PROGRAMS
from .record import ENDED, read

# What became of a future, by its state before and after. None: that version has no such
# future. "left" passed before, and its step is gone.
KINDS = {("failed", "passed"): "fixed", ("failed", "failed"): "still", ("passed", "failed"): "new",
         ("passed", "passed"): "same", ("failed", None): "gone", ("passed", None): "left",
         (None, "failed"): "new", (None, "passed"): "added"}
NUMBER = r"(0|[1-9][0-9]*)"
ANSWER = re.compile(f"none|{NUMBER}(,{NUMBER})*")  # which errors happened, or which one result


class NotComparable(Exception):
    """The two runs do not ask the same thing, or a record is wrong. The text says which."""


def futures(run: Path) -> dict[str, dict[str, object]]:
    """The futures of a run by their story: what happened in each, in words. A future that was
    planned and never ran is left out, except where each step needs its record."""
    worlds = _worlds(run)
    found: dict[str, dict[str, object]] = {}
    steps = _steps(run)
    for world in worlds.values():
        if steps and world["parent"] is not None:
            story = _step(run, world, worlds, steps)
        elif steps or world["state"] in ("split", "planned"):
            continue
        else:
            story = _story(run, world, worlds)
        if story in found:
            raise NotComparable(f"{run.name} has two records for: {story}")
        found[story] = world
    missing = [step for step in steps or () if step not in found]
    if missing:
        raise NotComparable(f"{run.name} has no record for: {missing[0]}")
    return found


def _worlds(run: Path) -> dict[str, dict]:
    """The records of a run by name. Refuses two records for one place in the tree of futures."""
    records = read(run / "run.db", {})["worlds"]
    places: dict[tuple[str | None, str], str] = {}
    for world in records:
        place = (world["parent"], world["answer"])
        if place in places:
            what = "two records" if places[place] == world["state"] else "two verdicts"
            raise NotComparable(f"{run.name} has {what} for {world['name']}")
        places[place] = world["state"]
    by_name = {world["name"]: world for world in records}
    if len(by_name) != len(records) or sum(world["parent"] is None for world in records) != 1:
        raise NotComparable(f"{run.name} has two records with one name, or not one beginning")
    for world in records:
        if world["parent"] is not None:
            _check_place(run, world, by_name)
    return by_name


def _check_place(run: Path, world: dict, by_name: dict[str, dict]) -> None:
    """Refuses a wrong parent. A name is the parent's name and the answer, such as root:0.2,
    so the name shows the right parent, and no future can come after itself."""
    name, parent, answer = world["name"], world["parent"], world["answer"]
    if parent not in by_name or name != f"{parent}{'.' if ':' in parent else ':'}{answer}":
        raise NotComparable(f"{run.name} has a wrong parent for {name}: {parent}")
    if by_name[parent]["state"] != "split":
        raise NotComparable(f"{run.name} has a future after {parent}, which did not split")
    if not ANSWER.fullmatch(answer):
        raise NotComparable(f"{run.name} has an answer that cannot be, in {name}")


def _steps(run: Path) -> list[str] | None:
    """The step that each answer kills the work before. Answer 0 is "not killed". None: this
    mission is not killed step by step."""
    file = run / "steps.json"
    if not file.exists():
        return None
    try:
        steps = json.loads(file.read_text())
    except ValueError as error:
        raise NotComparable(f"{run.name} has a steps.json that cannot be read: {error}") from error
    if not isinstance(steps, list) or not all(isinstance(step, str) for step in steps):
        raise NotComparable(f"{run.name} has a steps.json that is not a list of steps")
    names = ["not killed", *_numbered(steps)]
    twice = [name for name, number in Counter(names).items() if number > 1]
    if twice:
        raise NotComparable(f"{run.name} has two steps with one name: {twice[0]}")
    return names


def _step(run: Path, world: dict, by_name: dict[str, dict], steps: list[str]) -> str:
    """The step before which this future was killed. Its note, if it names a step, must agree."""
    if by_name[world["parent"]]["parent"] is not None:
        raise NotComparable(f"{run.name} has a wrong parent for {world['name']}: each step follows the beginning")
    if not re.fullmatch(NUMBER, world["answer"]) or int(world["answer"]) >= len(steps):
        raise NotComparable(f"{run.name} has no step {world['answer']}, only 0 to {len(steps) - 1}")
    step = steps[int(world["answer"])]
    said = re.match(r"killed before step (\d+), (.+?): |not killed: ", world["note"])
    if said and (said[1] or "0", said[2] or steps[0]) != (world["answer"], re.sub(r", time \d+$", "", step)):
        raise NotComparable(f"the note of {world['name']} in {run.name} is of another step: {world['note'][:60]}")
    return step


def _numbered(steps: list[str]) -> list[str]:
    """Gives a step that comes again a number, so that the second "write X" is not the first."""
    seen: Counter[str] = Counter()
    names = []
    for step in steps:
        seen[step] += 1
        names.append(f"{step}, time {seen[step]}" if seen[step] > 1 else step)
    return names


def _story(run: Path, world: dict, by_name: dict[str, dict]) -> str:
    """Each question on the way to this future with its answer, as one text."""
    path = []
    while world["parent"] is not None:
        parent = by_name[world["parent"]]
        path.append(f"{_question(run, parent)}: {world['answer']}")
        world = parent
    return ", ".join(reversed(path))


def _question(run: Path, world: dict) -> str:
    """What was asked where the futures split: the name of a model, or the kind."""
    asked = json.loads(world["asked"] or "{}")
    question = asked.get("model", asked.get("kind"))
    if not question:
        raise NotComparable(f"{run.name} does not say what was asked in {world['name']}")
    return question


def _questions(run: Path) -> set[str]:
    """All that a run asks about."""
    return {_question(run, world) for world in _worlds(run).values() if world["state"] == "split"}


def compare(before: Path, after: Path) -> dict[str, object]:
    """Both runs side by side: counts by kind, and one row for each future. NotComparable when the
    two do not ask the same. A future without a verdict is "unknown", never good."""
    sides = [json.loads((run / "about.json").read_text()) for run in (before, after)]
    programs = [PROGRAMS.get(side["program"]) for side in sides]
    if None in programs or programs[0].folder != programs[1].folder:
        raise NotComparable("these are runs of different missions")
    if any(side.get("failed_to_run") is not False for side in sides):
        raise NotComparable("one of the runs did not finish, or the checker did not agree")
    if programs[0].steps and not all((run / "steps.json").exists() for run in (before, after)):
        raise NotComparable("one of the runs does not say what its steps are")
    if (before / "run.db").read_bytes() == (after / "run.db").read_bytes():
        raise NotComparable("both runs have the same ledger")
    old, new = futures(before), futures(after)
    other = _questions(before) ^ _questions(after)
    if other:
        raise NotComparable(f"only one of the runs asks about: {', '.join(sorted(other))}")
    rows = []
    for story in [*old, *(story for story in new if story not in old)]:
        one, two = old.get(story), new.get(story)
        # Each step gets the same share, so a fix that takes steps out changes every chance.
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
    """The totals of one run."""
    states = Counter(world["state"] for world in found.values())
    return {"name": run.name, "title": about["title"], "futures": len(found), "failed": states["failed"],
            "unknown": sum(number for state, number in states.items() if state not in ENDED)}


def main(before: str, after: str) -> int:
    """Prints the comparison, and gives the exit code."""
    try:
        found = compare(Path(before), Path(after))
    except (NotComparable, OSError, KeyError, TypeError, ValueError, sqlite3.Error) as error:
        print(f"cannot compare: {error}", file=sys.stderr)
        return 2
    print(json.dumps(found, indent=2))
    counts = found["counts"]
    return int(any(counts.get(kind) for kind in ("new", "still", "unknown")))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
