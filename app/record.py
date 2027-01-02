"""Reads the ledger of a run for the app, and never writes to it.

The ledger is the SQLite file in which the engine keeps every world (future) of a run."""

from __future__ import annotations

import sqlite3
from fractions import Fraction
from pathlib import Path

ENDED = ("passed", "failed")  # the states with a verdict. Any other state is unknown


def _open(path: Path) -> sqlite3.Connection:
    # SQLite makes files beside a ledger that it reads. A ledger without them is at rest, and
    # "immutable" keeps it so. One with them is in use, and is read as it is now.
    at_rest = not path.with_name(path.name + "-wal").exists()
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro{'&immutable=1' if at_rest else ''}",
                           uri=True, timeout=2)


def started(path: Path) -> int:
    """How many machines this run has started so far."""
    db = _open(path)
    try:
        return db.execute("SELECT count(*) FROM machines").fetchone()[0]
    finally:
        db.close()


def read(path: Path, places: dict[str, str], kept: set[str] = frozenset()) -> dict[str, object]:
    """Every world of a run, and the totals as exact fractions and as numbers. `places` says
    which server each machine is or was on, and `kept` which failed machines still run."""
    db = _open(path)
    try:
        rows = db.execute("SELECT name, parent, answer, p, chance, weight, state, note"
                          " FROM worlds ORDER BY rowid").fetchall()
        ran = db.execute("SELECT machine, world FROM machines ORDER BY rowid").fetchall()
        asked = dict(db.execute("SELECT world, question FROM splits"))
    finally:
        db.close()
    # A world that was started again has several machines, in order. The last one counts.
    machines = {world: machine.partition("#")[0] for machine, world in ran}
    tries: dict[str, int] = {}
    for _, world in ran:
        tries[world] = tries.get(world, 0) + 1
    order = {world: number for number, (_, world) in enumerate(ran)}
    sums = {state: Fraction(0) for state in ENDED}
    worlds, counts = [], {}
    for name, parent, answer, p, chance, weight, state, note in rows:
        counts[state] = counts.get(state, 0) + 1
        if state in sums:
            sums[state] += Fraction(weight)
        machine = machines.get(name)
        worlds.append({"name": name, "parent": parent, "answer": answer, "p": _short(p),
                       "chance": chance, "state": state, "note": note, "machine": machine,
                       "tries": tries.get(name, 0), "order": order.get(name),
                       "server": places.get(machine or ""),
                       "kept": state == "failed" and machine in kept, "asked": asked.get(name)})
    unknown = 1 - sums["failed"] - sums["passed"]
    return {"worlds": worlds, "counts": counts, "failed": float(sums["failed"]),
            "passed": float(sums["passed"]), "unknown": float(unknown),
            "exact": {"failed": _short(str(sums["failed"])), "passed": _short(str(sums["passed"])),
                      "unknown": _short(str(unknown))}}


def _short(fraction: str) -> str:
    """A fraction of up to 12 letters as it is, and a longer one rounded to three digits."""
    return fraction if len(fraction) <= 12 else f"{float(Fraction(fraction)):.3g}"
