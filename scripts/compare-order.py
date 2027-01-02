#!/usr/bin/env python3
"""Would another order of work close the range F to F + U sooner?

usage: compare-order.py RESULTS_DIRECTORY [CASE]      prints and keeps order.json

Plays recorded futures again in a simulation, each with its recorded chance and
result, and changes only which of them starts next. The clock is simulated, so
the same files always give the same numbers. Where the lengths come from:

valkey    measured: how long each of 211 elections took on a GitHub runner
pay-*     measured: each future of the shop run once on this computer as plain
          processes (demo/played). Kept in order-played.jsonl, and run only if
          it is not there
the rest  not recorded, so all futures count as equally long

Every order gets the same chances. Only `true time` knows each length before it
runs, which no engine can: it shows the most that knowing lengths could bring.
"""

from __future__ import annotations

import heapq
import json
import random
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# WIDTHS: how small the unknown part U gets. SEEDS: 20 orders by lot. HAPPENS and NONE: answers.
WIDTHS = ("1/2", "1/4", "1/10", "1/20", "1/50", "1/100", "1/1000", "1/10000", "1/50000")
SEEDS = range(20)
NONE, HAPPENS = "none", "0"
# The chance of each error in demo/pay, which must be those of its own models.
CHANCES = {"request_lost": Fraction(1, 100), "killed": Fraction(1, 1000), "answer_lost": Fraction(1, 100)}
MODELS = {model[0]: model for model in CHANCES}
VALKEY_COPIES = (105, 16)  # seconds (median of six runs) and copies at once: results/README.md
PAY_COPIES = {"before": "pay-before-0101-030625", "usual": "pay-usual-0101-030749"}


@dataclass(frozen=True)
class Future:
    """A world that can start from a saved machine."""

    name: str
    chance: float  # of everything that can follow from it
    kind: object  # futures of one kind are expected to take equally long
    parts: tuple[str, ...] = ()  # the single errors in it, when there are several


@dataclass(frozen=True)
class Ran:
    """What running it brings: others that split off on the way, and a result."""

    seconds: float
    chance: Fraction  # of the one history that it followed to its end
    failed: bool
    others: tuple[tuple[float, Future], ...] = ()  # each after so many seconds


@dataclass
class Case:
    name: str
    first: list[Future]
    run: Callable[[Future], Ran]
    futures: int
    slots: int
    lengths: str  # where they come from
    extra: float = 0.0  # seconds that each start costs besides
    lots: bool = True  # also in orders drawn by lot


@dataclass
class Seen:
    """What an engine knows of lengths: those of futures that have ended."""

    sums: dict[object, list[float]] = field(default_factory=dict)
    alone: dict[str, float] = field(default_factory=dict)

    def add(self, one: Future, seconds: float) -> None:
        self.sums.setdefault(one.kind, []).append(seconds)
        self.alone[one.name] = seconds

    def of_parts(self, one: Future) -> float:
        """As long as the slowest of its errors took alone, if they have run."""
        known = [self.alone[part] for part in one.parts if part in self.alone]
        return max(known) if known else self.expected(one.kind)

    def expected(self, kind: object) -> float:
        known = self.sums.get(kind) or [s for some in self.sums.values() for s in some]
        return statistics.fmean(known) if known else 1.0


Order = Callable[[Future, int, Case, Seen], tuple]
ORDERS: dict[str, Order] = {
    "chance (now)": lambda one, n, case, seen: (-one.chance, one.name),
    "chance / expected time": lambda one, n, case, seen: (-one.chance / seen.expected(one.kind), one.name),
    "chance / time of its errors": lambda one, n, case, seen: (-one.chance / seen.of_parts(one), one.name),
    "chance / true time": lambda one, n, case, seen: (
        -one.chance / (case.run(one).seconds + case.extra), one.name),
    "as listed": lambda one, n, case, seen: (n,),
}
LEARNING = ("chance / expected time", "chance / time of its errors")  # their keys change on the way


def by_lot(seed: int) -> Order:
    """An order by chance. The same seed and name always give the same place."""
    return lambda one, n, case, seen: (random.Random(f"{seed} {one.name}").random(),)


class Waiting:
    """The futures that could start now, in the order asked for."""

    def __init__(self, case: Case, order: Order, learns: bool) -> None:
        self.case, self.order, self.learns, self.seen = case, order, learns, Seen()
        self.heap: list[tuple[tuple, int, Future]] = []
        self.count = 0
        for one in case.first:
            self.add(one)

    def add(self, one: Future) -> None:
        self.count += 1
        heapq.heappush(self.heap, (self.order(one, self.count, self.case, self.seen), self.count, one))

    def learn(self, one: Future, seconds: float) -> None:
        """Notes a length. An order that uses lengths then sorts all that wait again."""
        self.seen.add(one, seconds)
        if self.learns:
            self.heap = [(self.order(each, n, self.case, self.seen), n, each) for _, n, each in self.heap]
            heapq.heapify(self.heap)

    def take(self) -> Future:
        return heapq.heappop(self.heap)[2]


def simulate(case: Case, order: Order, learns: bool = False) -> list[tuple[float, Fraction, bool]]:
    """When each future ended, its chance and whether it failed."""
    waiting, ended = Waiting(case, order, learns), []
    events: list[tuple[float, int, Future, Ran | None]] = []  # an end, or with no `Ran` one that splits off
    now, free, begun, count = 0.0, case.slots, 0, 0
    while True:
        while free and waiting.heap and begun < case.futures:
            one = waiting.take()
            ran = case.run(one)
            free, begun = free - 1, begun + 1
            for after, what, came in (*((after, other, None) for after, other in ran.others),
                                      (ran.seconds, one, ran)):
                heapq.heappush(events, (now + case.extra + after, count := count + 1, what, came))
        if not events:
            return ended
        now, _, one, ran = heapq.heappop(events)
        if ran is None:
            waiting.add(one)
            continue
        free += 1
        waiting.learn(one, case.extra + ran.seconds)
        ended.append((now, ran.chance, ran.failed))


def measure(ended: list[tuple[float, Fraction, bool]], until: float) -> dict[str, object]:
    """Times at which the range was narrow enough, and how it closed on the way."""
    unknown, failed, before, area = Fraction(1), Fraction(0), 0.0, 0.0
    first, reached = None, dict.fromkeys(WIDTHS)
    for now, chance, bad in ended:
        area += float(unknown) * (now - before)
        before, unknown = now, unknown - chance
        if bad:
            failed += chance
            first = now if first is None else first
        for width in WIDTHS:
            if reached[width] is None and unknown <= Fraction(width):
                reached[width] = round(now, 3)
    area += float(unknown) * (until - before)
    quarters = [round(1 - float(sum(c for now, c, _ in ended if now <= until * part / 4)), 6)
                for part in range(1, 5)]
    return {"seconds_to_unknown_at_most": reached, "seconds_to_first_failure": first and round(first, 3),
            "mean_unknown": round(area / until, 6), "unknown_after_each_quarter": quarters,
            "seconds": round(before, 3), "failed": str(failed), "unknown": str(unknown)}


def compare(case: Case) -> dict[str, object]:
    """Runs the case in every order and by lot. All are measured up to the same last moment."""
    runs = {name: simulate(case, order, name in LEARNING) for name, order in ORDERS.items()}
    lots = [simulate(case, by_lot(seed)) for seed in SEEDS] if case.lots else []
    until = max(ended[-1][0] for ended in (*runs.values(), *lots))
    orders = {name: measure(ended, until) for name, ended in runs.items()}
    drawn = [measure(ended, until) for ended in lots]
    if drawn:
        orders["by lot, median of 20"] = medians(drawn)
    results = {(Fraction(one["failed"]), Fraction(one["unknown"]))
               for one in (*map(orders.get, runs), *drawn)}
    return {"case": case.name, "lengths": case.lengths, "futures": case.futures, "at_once": case.slots,
            "seconds_for_each_start": round(case.extra, 3), "same_result_in_every_order": len(results) == 1,
            # Orders that ran other futures have other ranges, which must still agree.
            "ranges_overlap": max(low for low, _ in results) <= min(low + left for low, left in results),
            "orders": orders}


def medians(drawn: list[dict]) -> dict[str, object]:
    """Joins the results of the orders by lot into one: the median of each number."""
    return {
        "seconds_to_unknown_at_most": {width: middle([one["seconds_to_unknown_at_most"][width] for one in drawn])
                                       for width in WIDTHS},
        **{key: middle([one[key] for one in drawn])
           for key in ("seconds_to_first_failure", "mean_unknown", "seconds")}}


def middle(values: list[float | None]) -> float | None:
    """The median; none when an order of the twenty never got there."""
    return None if None in values else round(statistics.median(values), 6)


# Where the futures come from


def flat(name: str, rows: list[tuple[str, Fraction, float, bool]], slots: int, lengths: str,
         extra: float = 0.0) -> Case:
    """Futures that all split off at one question."""
    ran = {answer: Ran(seconds, chance, failed) for answer, chance, seconds, failed in rows}
    first = [Future(answer, float(chance), 0 if answer == NONE else answer.count(",") + 1, tuple(answer.split(",")))
             for answer, chance, *_ in rows]
    return Case(name, first, lambda one: ran[one.name], len(rows), slots, lengths, extra)


def valkey(results: Path) -> Iterator[Case]:
    """The Valkey elections, with and without what a start of a copy costs besides."""
    times = {}
    for line in (results / "valkey-211-restarts.jsonl").read_text().splitlines():
        one = json.loads(line)
        times[",".join(one["links"]) or NONE] = one["seconds"] - one["warm_seconds"]
    worlds = [json.loads(line) for line in (results / "valkey-211-copies.jsonl").read_text().splitlines()]
    rows = [(one["answer"], Fraction(one["p"]), times[one["answer"]], one["state"] == "failed")
            for one in worlds if one["state"] in ("passed", "failed")]
    seconds, slots = VALKEY_COPIES
    # What one copy took, less the election itself: that is the cost of a start.
    extra = seconds * slots / len(rows) - statistics.fmean(row[2] for row in rows)
    for slots in (4, 16):
        yield flat(f"valkey, {slots} at once", rows, slots, "measured")
        yield flat(f"valkey, {slots} at once, with the cost of a start", rows, slots, "measured", extra)


def recorded(results: Path) -> Iterator[Case]:
    """The runs whose futures all split off at one question."""
    for folder in sorted((results / "app").iterdir()):
        about = json.loads((folder / "about.json").read_text())
        ledger = f"{(folder / 'run.db').as_uri()}?mode=ro&immutable=1"
        with closing(sqlite3.connect(ledger, uri=True)) as db:
            if db.execute("SELECT count(*) FROM splits").fetchone()[0] != 1:
                continue
            rows = [(answer, Fraction(weight), 1.0, state == "failed") for answer, weight, state in db.execute(
                "SELECT answer, weight, state FROM worlds WHERE state IN ('passed', 'failed') ORDER BY rowid")]
        yield flat(about["program"], rows, about["parallel"], "not recorded: each counts as 1 second")


class Shop:
    """The payment's futures. Each is one run of the real shop, without Virtax."""

    def __init__(self, how: str, kept: Path) -> None:
        self.how, self.kept = how, kept
        self.known: dict[str, dict] = {}
        for line in kept.read_text().splitlines() if kept.exists() else ():
            one = json.loads(line)
            if one["how"] == how:
                self.known[one["world"]] = one | {"asked": [
                    [MODELS[letter], at / 1000] for letter, at in zip(one["asked"], one["at_ms"], strict=True)]}

    def run(self, one: Future) -> Ran:
        given = one.name.split(".") if one.name else []
        found = self.known.get(one.name) or self.play(one.name, given)
        began = found["asked"][len(given) - 1][1] if given else 0.0
        chance, others, path = Fraction(1), [], list(given)
        for number, (model, at) in enumerate(found["asked"]):
            happens = CHANCES[model]
            if number < len(given):
                chance *= happens if given[number] == HAPPENS else 1 - happens
                continue
            name = ".".join((*path, HAPPENS))
            others.append((at - began, Future(name, float(chance * happens), len(path) + 1)))
            chance *= 1 - happens
            path.append(NONE)
        return Ran(found["ended"] - began, chance, found["failed"], tuple(others))

    def play(self, name: str, given: list[str]) -> dict[str, object]:
        """Runs the shop with these answers, and the likeliest ones after them."""
        with tempfile.TemporaryDirectory() as folder:
            began = time.monotonic()
            shop = subprocess.Popen(
                [sys.executable, "-B", ROOT / "demo/pay/pay.py", self.how, folder], text=True,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env={"PYTHONPATH": str(ROOT / "demo/played"), "PATH": "/usr/bin:/bin"})
            asked: list[list] = []
            while True:
                request = json.loads(shop.stdout.readline())
                now = round(time.monotonic() - began, 4)
                if request["cmd"] == "VERDICT":
                    break
                asked.append([request["model"], now])
                happens = len(asked) <= len(given) and given[len(asked) - 1] == HAPPENS
                shop.stdin.write(json.dumps({"errors": [0] if happens else []}) + "\n")
                shop.stdin.flush()
            shop.communicate()
        found = {"how": self.how, "world": name, "asked": asked, "ended": now,
                 "failed": request["result"] == "fail"}
        self.known[name] = found
        with self.kept.open("a") as kept:
            kept.write(json.dumps(found | {"asked": "".join(model[0] for model, _ in asked),
                                           "at_ms": [round(1000 * at, 1) for _, at in asked]}) + "\n")
        return found


def pay(results: Path) -> Iterator[Case]:
    for how, folder in PAY_COPIES.items():
        about = json.loads((results / "app" / folder / "about.json").read_text())
        shop = Shop(how, results / "order-played.jsonl")
        case = Case(f"pay-{how}", [Future("", 1.0, 0)], shop.run, about["worlds"], about["parallel"],
                    "measured, as plain processes on one computer", lots=False)
        yield case
        # As for valkey: what one copy took on a server, less the same future here.
        took = (about["ended"] - about["began"]) * about["parallel"] / about["worlds"]
        alone = shop.run(case.first[0]).seconds
        yield Case(f"{case.name}, with the cost of a start", case.first, case.run, case.futures, case.slots,
                   case.lengths, took - alone, lots=False)


def show(found: dict[str, object]) -> None:
    """Prints one case as a table: a line for each order, and a column for each width."""
    print(f"\n{found['case']}: {found['futures']} futures, {found['at_once']} at once. Lengths: {found['lengths']}."
          f" Same result in every order: {'yes' if found['same_result_in_every_order'] else 'no, other futures ran'}."
          f" The ranges agree: {'yes' if found['ranges_overlap'] else 'NO'}")
    print(f"{'seconds until at most this is unknown':>38} " + " ".join(f"{width:>8}" for width in WIDTHS)
          + "  1st failure  mean unknown")
    for name, one in found["orders"].items():
        cells = [*one["seconds_to_unknown_at_most"].values(), one["seconds_to_first_failure"]]
        print(f"{name:>38} " + " ".join(f"{'-' if cell is None else format(cell, '.2f'):>8}" for cell in cells)
              + f"  {one['mean_unknown']:>14.6f}")


def main() -> int:
    """Compares every case, or those whose name starts with CASE. Returns the exit code."""
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    results = Path(sys.argv[1]).resolve()
    wanted = sys.argv[2] if len(sys.argv) == 3 else ""
    found = []
    for cases in (valkey, pay, recorded):
        for case in cases(results):
            if case.name.startswith(wanted):
                found.append(compare(case))
                show(found[-1])
    if not wanted:
        (results / "order.json").write_text(json.dumps(found, indent=1) + "\n")
    return 0 if found else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as error:
        sys.exit(f"cannot compare: {error}")
