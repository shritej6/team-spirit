"""Reads an engine's ledger for the app. It never writes to one."""

from __future__ import annotations

import sqlite3
from fractions import Fraction
from pathlib import Path

ENDED = ("passed", "failed")


def _open(path: Path) -> sqlite3.Connection:
    # A ledger at rest has no side files, and a reader may not make them.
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
    """Every world of a run and its totals. `places` says which server each
    machine is or was on, and `kept` which machines still run."""
    db = _open(path)
    try:
        rows = db.execute("SELECT name, parent, answer, p, chance, weight, state, note"
                          " FROM worlds ORDER BY rowid").fetchall()
        ran = db.execute("SELECT machine, world FROM machines ORDER BY rowid").fetchall()
        asked = dict(db.execute("SELECT world, question FROM splits"))
    finally:
        db.close()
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
    """A fraction as it is when a person can read it, and rounded when not."""
    return fraction if len(fraction) <= 12 else f"{float(Fraction(fraction)):.3g}"
