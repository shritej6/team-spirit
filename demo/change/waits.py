"""Splits the longest wait of a customer in each trial: how long until the machines were open
again, and how long after that until the customer had its answer. In that second part the
customer's own TCP waits for its next resend. It measures, and judges nothing.

usage: waits.py FOLDER...      prints JSON: how many kills before the decision cost the change, for each end, for each kind of kill, and each trial
"""
import json
import sys
from pathlib import Path

import record


def opened(text):
    """When both machines that a customer needs were open. None when that was not logged. A worker
    that starts again tells old steps once more, so the first line of each machine is the one."""
    seen = {}
    for line in text.splitlines():
        at, _, step, _, member, *_ = line.split()
        if step == "step=opened":
            seen.setdefault(member, int(at))
    return max(seen["member=a"], seen["member=b"]) if {"member=a", "member=b"} <= set(seen) else None


def ending(row):
    """How the change of a trial ended. A cancelled change keeps the promise, but when nobody
    asked for it, a kill cost the customer the change, and that is told apart."""
    because = row.get("because") or ""
    if row["state"] in ("done", "committed"):
        return "committed"
    if row["state"] != "aborted":
        return "not known"
    if because == "asked":
        return "cancelled as asked"
    if "time limit" in because:
        return "cancelled by the limit" + (", nothing killed" if row["kind"] == "none" else " after a kill")
    return "cancelled for another reason"


def could_be_lost(row, steps):
    """Whether a kill came before the decision of a trial that asks for a commit. How often a
    kill costs the change is a share of these alone: a later one cannot cancel it."""
    decided = [int(line.split()[0]) for line in steps.splitlines() if " step=decided " in line]
    return row["asked"] == "commit" and row["hit_ns"] is not None and not (decided and row["hit_ns"] >= min(decided))


def split(lines, began, at):
    """Seconds of the longest answered wait since the begin: all, until open, after it."""
    waits = [(one["t1"] - one["t0"], one["t0"], one["t1"]) for one in lines if one["ok"] and one["t1"] >= began]
    if not waits:
        return None
    whole, sent, answered = max(waits)
    if at is None:
        return {"all": round(whole / 1e9, 2), "until_open": None, "after_open": None}
    turn = min(max(at, sent), answered)
    return {"all": round(whole / 1e9, 2), "until_open": round((turn - sent) / 1e9, 2), "after_open": round((answered - turn) / 1e9, 2)}


def table(folders):
    """All trials, and the spread of each part for each end and each kind of kill."""
    each, kinds, ends, early = {}, {}, {}, {}
    for folder in map(Path, folders):
        for row in record.read(folder / "trials.jsonl"):
            name = row["trial"]
            if row["began_ns"] is None:
                continue
            steps = (folder / f"steps-{name}.txt").read_text(encoding="utf-8")
            at = opened(steps)
            if could_be_lost(row, steps):
                early.setdefault(row["kind"], []).append(row["state"] == "aborted")
            found = split(record.read(folder / f"answers-{name}.jsonl.gz"), row["began_ns"], at)
            if found:
                each[name] = {"kind": row["kind"], "end": ending(row), **found}
                ends.setdefault(ending(row), []).append(found)
                kinds.setdefault(row["kind"], []).append(found)
    return {"before_the_decision": {kind: {"trials": len(lost), "cancelled": sum(lost)} for kind, lost in early.items()},
            "ends": parts(ends), "kinds": parts(kinds), "each": each}


def parts(groups):
    """For each group of trials, the spread of each part of their longest waits."""
    return {name: {"trials": len(rows), **{part: spread([one[part] for one in rows]) for part in rows[0]}}
            for name, rows in groups.items()}


def spread(values):
    """The smallest, the middle and the largest. `None` values are counted apart."""
    known = sorted(value for value in values if value is not None)
    if not known:
        return {"unknown": len(values)}
    return {"least": known[0], "middle": known[len(known) // 2], "most": known[-1], "unknown": len(values) - len(known)}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__[__doc__.index("usage:"):])
    print(json.dumps(table(sys.argv[1:]), indent=1))
