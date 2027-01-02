"""Did every future begin in the same running machine, and what became of each?

Reads what scripts/test-same-state.sh left in FOLDER: RUN.worlds, RUN.plan,
RUN.db and RUN.checked, and the same of `fresh`, another machine from the same
disk. Prints one JSON object with no id of a point or machine: a hash instead.
Exit code 0: every check passed.
usage: summary.py FOLDER RUN PARALLEL [LINK]
"""
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from alive import BEFORE

KINDS = {("failed", "passed"): "fixed", ("failed", "failed"): "still failed",
         ("passed", "failed"): "new failure", ("passed", "passed"): "passed in both"}
PROVES = [
    "The older and the fixed upgrade were tried on copies of one running machine, saved once: each "
    "future found the same random marker in memory, the same processes and the same open connections.",
    "What one future wrote, in memory or on the disk, no other future found.",
    "For each step that both versions have, the two futures began as equal machines and differ only in "
    "which version they tried. How each ended is listed.",
]
NOT = [
    "It is one saved moment of one small nginx with these customers, not every moment or server.",
    "Shares count futures. They are not how likely a kill or a failure is in real life.",
    "A step is found by its name and not by its number. What an upgrade did before that step can "
    "differ between the versions: that is the change under test.",
    "No request was under way at the save. The customers had worked before and were waiting.",
    "The marker and the sockets are reported by our own program in the machine. The one save is from "
    "the engine's ledger. Neither is a proof against somebody who changes both.",
    "The quantum device that asks which future it is, is simulated.",
]


def read(folder, run):
    """The futures of a run by number, each with its plan, state, words and facts."""
    plan = json.loads((folder / f"{run}.plan").read_text())
    rows = [json.loads(line) for line in (folder / f"{run}.worlds").read_text().splitlines()]
    found = {}
    for row in rows:
        if row["parent"] is not None:
            number = int(row["answer"])
            words, _, facts = row["note"].partition("\n")
            found[number] = {**plan[number], "future": number, "parent": row["parent"], "state": row["state"],
                             "words": words, "facts": json.loads(facts) if facts else None}
    if sorted(found) != list(range(len(plan))):
        raise SystemExit(f"{run}: {len(found)} records for {len(plan)} futures")
    return [found[number] for number in range(len(plan))]


def saves(ledger):
    """How often the engine saved a machine, and what it was called, as hashes."""
    # Without a file -wal nobody writes to the ledger, so it can be read as it stands.
    at_rest = not Path(f"{ledger}-wal").exists()
    db = sqlite3.connect(f"{ledger.resolve().as_uri()}?mode=ro{'&immutable=1' if at_rest else ''}", uri=True)
    try:
        points = [point for (found,) in db.execute("SELECT points FROM splits") for point in json.loads(found)]
        (machines,) = db.execute("SELECT count(*) FROM machines").fetchone()
    finally:
        db.close()
    return {"saved_points": [hashlib.sha256(point.encode()).hexdigest()[:16] for point in points],
            "machines_run": machines}


def same(values):
    """Whether all values are equal."""
    return len({json.dumps(value, sort_keys=True) for value in values}) == 1


def common_checks(run, saved, parallel):
    """Whether the futures began as one and then went apart. {name: (good, what was asked)}"""
    facts = [one["facts"] for one in run]
    found, left = [one["found"] for one in facts], [one["left"] for one in facts]
    apart = all(
        one["writes_in_memory"] == [BEFORE] and one["write_on_disk"] == BEFORE
        and end["writes_in_memory"] == [BEFORE, mine] and end["write_on_disk"] == mine
        for one, end, mine in ((a, b, f"future {n} wrote this") for n, (a, b) in enumerate(zip(found, left))))
    return {
        "saved_once": (len(saved["saved_points"]) == 1 and {one["parent"] for one in run} == {"root"},
                       f"{len(saved['saved_points'])} saved point for {len(run)} futures"),
        "same_marker": (same([one["marker"] for one in found + left]),
                        f"{len({one['marker'] for one in found})} marker in {len(run)} futures"),
        "same_running_state": (same(found) and not any(one["changed_since_the_save"] for one in facts),
                               f"{len({json.dumps(one) for one in found})} starting state in {len(run)} futures: "
                               "requests answered, processes and both ends of each connection"),
        "writes_stay_apart": (apart and len(run) > parallel,
                              "each future found only what was written before the save, and at its end only its "
                              f"own besides. At most {parallel} ran at once, so at least {max(0, len(run) - parallel)} "
                              "began after another had written"),
    }


def control_checks(run, fresh):
    """Whether the unchanged machine is right, and whether the marker means anything."""
    controls = [one for one in run if one["version"] == "none"]
    facts, other = [one["facts"] for one in controls], fresh[0]["facts"]["found"]
    right = all(one["state"] == "passed" and one["facts"]["left"]["connections_the_same"]
                == one["facts"]["found"]["connections"] > 0 and one["facts"]["left"]["nginx_the_same"]
                == len(one["facts"]["found"]["nginx"]) for one in controls)
    mine = facts[0]["found"]
    return {
        "control_right": (right and len(controls) == 2, f"{len(controls)} futures without an upgrade: one in the "
                          "machine that was saved, one in a copy. Every connection and process is still the same one"),
        "marker_in_no_file": (all(not one["files_with_marker"] and one["files_with_own_write"] for one in facts),
                              "a search of the disk finds what a future wrote there, and does not find the marker"),
        "another_machine_differs": (fresh[0]["state"] == "passed" and mine["marker"] != other["marker"]
                                    and mine["kernel"] != other["kernel"],
                                    "a machine started anew from the same disk has another marker, and its kernel another number"),
    }


def matched(run):
    """Each step that both versions have, and how the two futures ended."""
    sides = {version: {one["step"]: one for one in run if one["version"] == version} for version in ("before", "now")}
    rows = []
    for step, old in sides["before"].items():
        new = sides["now"].get(step)
        if new:
            rows.append({"step": step, "became": KINDS.get((old["state"], new["state"]), "unknown"),
                         **{side: {"future": one["future"], "state": one["state"], "words": one["words"]}
                            for side, one in (("before", old), ("now", new))}})
    alone = {side: Counter(one["state"] for step, one in sides[side].items() if step not in sides[other])
             for side, other in (("before", "now"), ("now", "before"))}
    return {"counts": Counter(row["became"] for row in rows), "only_in_one_version": alone, "rows": rows}


def checker(folder, run):
    """What the independent checker said of the totals."""
    text = (folder / f"{run}.checked").read_text()
    said = json.loads(text) if text else {"ok": False}
    return {name: said.get(name) for name in ("ok", "worlds", "F", "P", "U")}


def summarize(folder, name, parallel, link=None):
    """The whole result. Without a verdict in every future, most checks are not done, and
    the result is not `ok`. What it proves is then left out."""
    run, fresh, saved = read(folder, name), read(folder, "fresh"), saves(folder / f"{name}.db")
    agreed = {one: checker(folder, one) for one in (name, "fresh")}
    silent = [one["future"] for one in run + fresh if one["facts"] is None or one["state"] not in ("passed", "failed")]
    checks = {"every_future_has_a_verdict": (not silent, f"{len(silent)} futures have no verdict"),
              "checker_agrees": (all(one["ok"] is True and one["U"] == "0" for one in agreed.values()),
                                 "the independent checker calculated the totals again")}
    if not silent:
        checks |= common_checks(run, saved, parallel) | control_checks(run, fresh)
    versions = {version: Counter(one["state"] for one in run if one["version"] == version)
                for version in ("none", "before", "now")}
    good = not silent and all(good for good, _ in checks.values())
    return {"format": "same-state 1", "run": link, "where": "nested: a GitHub runner, copies of one Virtax machine",
            "ok": good,
            "checks": {check: {"state": "passed" if good else "failed", "asked": asked}
                       for check, (good, asked) in checks.items()},
            "saved": saved, "at_once": parallel,
            "found_in_every_future": None if silent else run[0]["facts"]["found"],
            "found_in_another_machine": None if silent else fresh[0]["facts"]["found"],
            "versions": {version: {"futures": sum(states.values()), **states} for version, states in versions.items()},
            "matched_steps": matched(run), "checker": agreed[name], "proves": PROVES if good else [], "does_not_prove": NOT}


if __name__ == "__main__":
    SAID = summarize(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), *sys.argv[4:5])
    print(json.dumps(SAID, indent=1))
    sys.exit(0 if SAID["ok"] else 1)
