"""Reads the records of a run and calculates F, P and U again.

F is the total chance of the worlds that failed, P of those that passed, and U of all
the rest, which is unknown. A world's own chance is the product of the chances along
its path from the root. All sums use exact fractions, so nothing is rounded.
"""
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

FIELDS = {"world", "parent", "answer", "p", "state", "note"}
STATES = {"planned", "running", "passed", "failed", "unstable"}
# The limit on digits stops a record that would take very long to calculate with.
FRACTION = re.compile(r"[0-9]{1,4000}(/[0-9]{1,4000})?")
NAME_PART = re.compile(r"[^\s.:]+")


class Refused(ValueError):
    """The input cannot be trusted. Holds every reason that was found."""

    def __init__(self, problems):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class World:
    """One record. `p` is the chance of `answer` after `parent`, not the chance of the whole path."""

    name: str
    parent: str | None
    answer: str | None
    p: Fraction
    state: str


@dataclass(frozen=True)
class Totals:
    failed: Fraction
    passed: Fraction
    unknown: Fraction
    unlisted: Fraction  # the part of `unknown` that has no record at all


def fraction(text):
    """Turns '1/2' into a Fraction. Refuses decimals and signs: they can hide rounding or a negative chance."""
    if not isinstance(text, str) or not FRACTION.fullmatch(text):
        raise ValueError(f"{str(text)[:40]!r} is not an exact fraction in text")
    try:
        return Fraction(text)
    except ZeroDivisionError:
        raise ValueError(f"{text[:40]!r} divides by zero") from None


def no_repeated_keys(pairs):
    """Refuses a JSON object with a name that comes twice. Python would keep only the last value."""
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("a field appears twice")
    return record


def _check_name(record):
    """Refuses a name that is not its parent's name plus its answer, such as root:0.1 from root:0 and 1."""
    name, parent, answer = record["world"], record["parent"], record["answer"]
    if parent is None and answer is None:
        if not isinstance(name, str) or not NAME_PART.fullmatch(name):
            raise ValueError("a root name is one word without '.' or ':'")
        return
    if not all(isinstance(v, str) for v in (name, parent, answer)):
        raise ValueError("world, parent and answer must be text")
    if not NAME_PART.fullmatch(answer):
        raise ValueError(f"answer {answer!r} is empty or holds a space, '.' or ':'")
    if name != parent + ("." if ":" in parent else ":") + answer:
        raise ValueError(f"world {name!r} is not parent {parent!r} plus answer {answer!r}")
    root, _, path = name.partition(":")
    if not all(NAME_PART.fullmatch(part) for part in (root, *path.split("."))):
        raise ValueError(f"world {name!r} is not a root and a list of answers")


def parse_line(line):
    """One line of the export as a World. Raises ValueError when it is not in the agreed format."""
    record = json.loads(line, object_pairs_hook=no_repeated_keys)
    if not isinstance(record, dict) or set(record) != FIELDS:
        raise ValueError(f"a record needs exactly these fields: {', '.join(sorted(FIELDS))}")
    _check_name(record)
    p = fraction(record["p"])
    if not 0 < p <= 1:
        raise ValueError("p must be more than 0 and at most 1")
    if record["parent"] is None and p != 1:
        raise ValueError("the root must have p = 1")
    if not isinstance(record["state"], str) or record["state"] not in STATES:
        raise ValueError(f"unknown state {record['state']!r}")
    if not isinstance(record["note"], str):
        raise ValueError("note must be text")
    return World(record["world"], record["parent"], record["answer"], p, record["state"])


def read(lines):
    """Return {name: World}, or raise Refused with every bad line."""
    worlds, problems = {}, []
    for number, line in enumerate(lines, 1):
        try:
            world = parse_line(line)
            if world.name in worlds:
                raise ValueError(f"world {world.name!r} appears twice")
            worlds[world.name] = world
        except (ValueError, RecursionError) as error:
            problems.append(f"line {number}: {error}")
    if not worlds and not problems:
        problems.append("the export is empty")
    if problems:
        raise Refused(problems)
    return worlds


def _children(worlds):
    """The worlds that follow each parent, by the parent's name."""
    children = defaultdict(list)
    for world in worlds.values():
        if world.parent is not None:
            children[world.parent].append(world)
    return children


def _tree_problems(worlds, children):
    """Finds what one record alone cannot show: two roots, lost parents, and chances above 1."""
    roots = {name.partition(":")[0] for name in worlds}
    if len(roots) != 1:
        yield f"one export must have one root, found {sorted(roots)}"
    for parent, group in children.items():
        if parent not in worlds and ":" in parent:
            yield f"{parent!r} has children but no record"
        # The record of the root is optional. A world that was split has no verdict of its own.
        elif parent in worlds and worlds[parent].state != "running":
            yield f"{parent!r} is {worlds[parent].state!r} but was split into other worlds"
        total = sum(world.p for world in group)
        if total > 1:
            yield f"the answers after {parent!r} add up to {float(total):.6g}, more than 1"


def path(worlds, name):
    """The worlds from the first answer to `name`, in order. The root has no answer, so it is left out."""
    steps = []
    while name in worlds and worlds[name].parent is not None:
        steps.append(worlds[name])
        name = worlds[name].parent
    return steps[::-1]


def totals(worlds):
    """Walks the whole tree and sums each state by itself. Raises Refused unless F + P + U is 1."""
    children = _children(worlds)
    problems = list(_tree_problems(worlds, children))
    if problems:
        raise Refused(problems)
    root = next(iter(worlds)).partition(":")[0]
    sums = dict.fromkeys((*STATES, "unlisted"), Fraction(0))
    todo = [(root, Fraction(1))]
    while todo:
        name, mass = todo.pop()
        if name not in children:
            sums[worlds[name].state] += mass
            continue
        todo += [(child.name, mass * child.p) for child in children[name]]
        # Answers that have no record are missing from the sum, so they count as unknown.
        sums["unlisted"] += mass * (1 - sum(child.p for child in children[name]))
    unknown = sums["planned"] + sums["running"] + sums["unstable"] + sums["unlisted"]
    if sums["failed"] + sums["passed"] + unknown != 1:
        raise Refused(["F + P + U is not 1"])
    return Totals(sums["failed"], sums["passed"], unknown, sums["unlisted"])


def claim_problems(result, claim):
    """Compares our totals with the three totals that the engine reported. Returns each difference."""
    ours = (result.failed, result.passed, result.unknown)
    return [f"the engine reports {letter} = {theirs}, the records give {mine}"
            for letter, mine, theirs in zip("FPU", ours, claim) if mine != theirs]
