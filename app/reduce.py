"""usage: python3 -m app.reduce RUN FUTURE [--text] [--most N]

The smallest set of events of a failed future that still makes the program fail. RUN is
the folder of a run, or the name of a recorded one. An event is one thing that went
wrong, such as "order 1, try 2, the answer was lost". The program runs again on this
computer without Virtax, with fewer of the events, first none, then one, and so on.
Each set is run twice. The quantum device that says what goes wrong is simulated.

Only for the payment and for demo/own, whose futures can be repeated here. Any failure
counts, also one with another note than the future had. An event keeps its place: when
the rest no longer leads to "order 1, try 2", it cannot happen, and that is said.

Prints JSON, or plain text with --text. Exit code 0: the answer is complete, each result
came again the same, and the machines of the run say the same. 1: one of these is not so.
2: it could not be done."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from demo.own import laptop

from .cluster import ROOT
from .lineage import folder, trace
from .programs import PAY

Event = tuple[int, int, str]  # the order or job, which try of it, and what went wrong
TIMES, MOST = 2, 200


class NotReduced(Exception):
    """This future cannot be made smaller here, and why."""


@dataclass(frozen=True)
class Mission:
    """How the program goes through its questions. After something went wrong it tries
    the same order again, and after the last try, or when all went well, the next one."""

    words: tuple[str, ...]  # how it is started
    questions: tuple[str, ...]  # asked at each try, in this order, until one goes wrong
    orders: int
    tries: int
    say: str
    events: dict[str, str]


def _pay(how: str) -> Mission:
    return Mission(("demo/pay/pay.py", how), ("request_lost", "killed", "answer_lost"), 3, 3, "Order {}, try {}", PAY)


def _own(how: str) -> Mission:
    return Mission(("demo/own/jobs.py", how), ("killed", "ack_lost"), 2, 2, "Job {}, delivery {}", {
        "killed": "The worker was killed after the work", "ack_lost": "The acknowledgement was lost"})


MISSIONS = {"pay-before": _pay("before"), "pay-usual": _pay("usual"), "pay-now": _pay("now"),
            "own-before": _own("before"), "own-now": _own("now")}


class Walk:
    """Knows at each question which order and try it is about."""

    def __init__(self, mission: Mission):
        self.mission, self.order, self.number, self.at = mission, 1, 1, 0
        self.happened: list[Event] = []

    def ask(self, model: str) -> Event:
        expected = self.mission.questions[self.at] if self.order <= self.mission.orders else "nothing more"
        if model != expected:
            raise NotReduced(f"the program asked for {model} where {expected} was expected, so its events cannot be told apart")
        return self.order, self.number, model

    def tell(self, event: Event, happens: bool) -> None:
        if happens:
            self.happened.append(event)
        elif self.at + 1 < len(self.mission.questions):
            self.at += 1
            return
        self.at = 0
        if happens and self.number < self.mission.tries:
            self.number += 1
        else:
            self.order, self.number = self.order + 1, 1


def play_here(mission: Mission, answer: Callable[[str], list[int]]) -> laptop.Ending:
    """The real program, as normal processes."""
    with tempfile.TemporaryDirectory() as work:
        last = [work] if mission.words[0] == "demo/pay/pay.py" else []
        command = [sys.executable, "-B", str(ROOT / mission.words[0]), *mission.words[1:], *last]
        return laptop.play(Started(command, {**os.environ, "PYTHONPATH": str(ROOT / "demo/played")}), answer)


@dataclass(frozen=True)
class Started:
    command: list[str]
    env: dict[str, str]


def attempt(mission: Mission, events: list[Event], play: Callable) -> dict[str, object]:
    """Runs the program with just these events, TIMES times."""
    results, reached = [], []
    for _ in range(TIMES):
        walk = Walk(mission)

        def answer(model: str) -> list[int]:
            event = walk.ask(model)
            walk.tell(event, event in events)
            return [0] if event in events else []

        ending = play(mission, answer)
        results.append({"state": ending.state or "unknown", "note": ending.note})
        reached.append(walk.happened)
    same = all(one == results[0] for one in results) and all(one == reached[0] for one in reached)
    return {"events": events, "result": results[0]["state"] if same else "not the same", "results": results,
            "same_again": same, "not_reached": [event for event in events if event not in reached[0]]}


def _events(mission: Mission, entries: dict[str, dict], entry: dict) -> list[Event]:
    """What went wrong in a recorded future."""
    path, walk = [], Walk(mission)
    while entry["parent"] is not None:
        path.append(entry)
        entry = entries[entry["parent"]]
    for one in reversed(path):
        if one["answer"] not in ("none", "0"):
            raise NotReduced(f"the answer {one['answer']} is not one of this program")
        walk.tell(walk.ask(one["question"].get("model")), one["answer"] == "0")
    return walk.happened


def _recorded(run: Path) -> tuple[Mission, dict[str, dict]]:
    """The mission of a run and its entries, when the run can be trusted."""
    found = trace(run)
    mission = MISSIONS.get(found["program"])
    if mission is None:
        raise NotReduced(f"{found['program']} cannot be repeated here: only the payment and demo/own can")
    if not found["checker_agreed"]:
        raise NotReduced("the run did not end well, or the checker did not agree with it")
    if not found["sums"]["ok"]:
        raise NotReduced(f"the chances of the run do not add up: {found['sums']['problems'][0]}")
    return mission, {entry["id"]: entry for entry in found["entries"]}


def _search(mission: Mission, events: list[Event], first: dict, play: Callable, most: int) -> tuple[list[dict], str]:
    """Every smaller set, the smallest first, until some of one size fail. Gives the
    tries, and why the answer is not complete, or nothing."""
    tries = [first]
    for size in range(len(events)):
        for some in itertools.combinations(events, size):
            if len(tries) >= most:
                return tries, f"the limit of {most} sets was reached"
            tries.append(attempt(mission, list(some), play))
        if any(one["result"] == "failed" for one in tries[1:]):
            break
    unsure = sum(one["result"] not in ("passed", "failed") for one in tries)
    return tries, f"{unsure} sets gave no verdict, or not the same one again" if unsure else ""


def _machines(mission: Mission, entries: dict[str, dict], tries: list[dict]) -> dict[str, object]:
    """What the machines of the run said of the same events."""
    said = {frozenset(_events(mission, entries, entry)): entry for entry in entries.values()
            if entry["kind"] == "execution" and entry["verdict"]}
    compared, different = 0, []
    for one in tries:
        entry = said.get(frozenset(one["events"]) - frozenset(one["not_reached"]))
        if entry is None:
            continue
        compared += 1
        if (entry["verdict"], entry["note"]) != (one["result"], one["results"][0]["note"]):
            different.append({"events": one["events"], "here": one["result"], "machine": entry["verdict"], "future": entry["id"],
                              "note": entry["note"]})
    return {"compared": compared, "not_in_the_run": len(tries) - compared, "holds_all": compared == len(tries), "different": different}


def reduce(run: Path, future: str, play: Callable = play_here, most: int = MOST) -> dict[str, object]:
    """The smallest failing sets of events of one failed future, and how they were found."""
    mission, entries = _recorded(run)
    entry = entries.get(future)
    if entry is None or entry.get("verdict") != "failed":
        raise NotReduced(f"{run.name} has no failed future {future}")
    events = _events(mission, entries, entry)
    first = attempt(mission, events, play)
    if any(one != {"state": "failed", "note": entry["note"]} for one in first["results"]):
        raise NotReduced(f"the future did not fail again here as it did in its machine: {first['results']}")
    tries, why = _search(mission, events, first, play, most)
    failed = [one["events"] for one in tries if one["result"] == "failed"]
    least = min(map(len, failed))
    return {"run": run.name, "program": next(name for name, one in MISSIONS.items() if one is mission), "future": future,
            "note": entry["note"], "events": events, "smallest": [one for one in failed if len(one) == least],
            "complete": not why, "why": why or "no smaller subset fails: all were tried",
            "all_the_same": all(one["same_again"] for one in tries), "tries": tries,
            "machines": _machines(mission, entries, tries)}


def exit_code(found: dict) -> int:
    return 0 if found["complete"] and found["all_the_same"] and not found["machines"]["different"] else 1


def text(found: dict) -> str:
    """The same for a person."""
    mission = MISSIONS[found["program"]]

    def said(events: list[Event]) -> str:
        return "; ".join(f"{mission.say.format(order, number)}: {mission.events[what]}" for order, number, what in events) or "nothing goes wrong"

    machines = found["machines"]
    lines = [f"Future {found['future']} of {found['run']} failed: {found['note']}", "", f"What went wrong in it ({len(found['events'])})",
             *(f"  {said([event])}" for event in found["events"]), "", "The smallest that still fails" + (", any one of these alone" if len(found["smallest"]) > 1 else ""),
             *(f"  {said(one)}" for one in found["smallest"]),
             "  No smaller set of its events fails: all were tried." if found["complete"] else f"  This may not be the smallest: {found['why']}.",
             "", f"Every try, {TIMES} times each, on this computer without Virtax"]
    for one in found["tries"]:
        again = "the same each time" if one["same_again"] else "NOT the same each time"
        places = ", ".join(mission.say.format(order, number).lower() for order, number, _ in one["not_reached"])
        gone = f" (it never comes to {places})" if places else ""
        lines.append(f"  {one['result']}, {again}: {said(one['events'])}{gone}. {one['results'][0]['note']}".rstrip())
    lines += ["", f"The machines of the run held {machines['compared']} of these {len(found['tries'])}, and "
              f"{len(machines['different'])} of them said something else than here."]
    return "\n".join([*lines, *(f"  {one['future']}: {one['machine']} there, {one['here']} here" for one in machines["different"])])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m app.reduce", description=__doc__.split("\n\n")[1])
    parser.add_argument("run")
    parser.add_argument("future")
    parser.add_argument("--text", action="store_true")
    parser.add_argument("--most", type=int, default=MOST, help=f"how many sets to try (default {MOST})")
    options = parser.parse_args(argv)
    try:
        found = reduce(folder(options.run), options.future, most=options.most)
    except (NotReduced, laptop.Refused, OSError, sqlite3.Error, KeyError, ValueError) as error:
        print(f"not reduced: {error}", file=sys.stderr)
        return 2
    print(text(found) if options.text else json.dumps(found, indent=2))
    return exit_code(found)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
