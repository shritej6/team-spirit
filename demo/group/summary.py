"""What did each copy of the group do to the messages between its machines?

Reads what scripts/test-group.sh left in FOLDER: RUN.worlds, RUN.db, RUN.calls.
Writes RUN.copies (one line for each time the group was saved) and RUN.logs (one
line for each world with a verdict, with both logs), and prints the totals.
Ids of machines and points are shown as hashes.
Exit code 0: nothing was lost, doubled, reordered or impossible, every world has
a verdict, and all copies of one save began equal. With `faulty`: faults were found.
usage: summary.py FOLDER RUN clean|faulty [LINK]
"""

import hashlib
import json
import sqlite3
import sys
from itertools import combinations
from pathlib import Path

from group import KINDS, unpack


def short(identity):
    """The same id always gives the same short hash, so that lines can be compared."""
    return hashlib.sha256(identity.encode()).hexdigest()[:12]


def read(folder, run):
    """(the saves of the ledger, the children of each world, oldest first)"""
    db = sqlite3.connect(folder / f"{run}.db")
    try:
        saves = db.execute("SELECT world, points, asker, shared FROM splits ORDER BY rowid").fetchall()
        children = {}
        for name, parent in db.execute("SELECT name, parent FROM worlds ORDER BY rowid"):
            children.setdefault(parent, []).append(name)
    finally:
        db.close()
    return [(world, json.loads(points), asker, json.loads(shared)) for world, points, asker, shared in saves], children


def logs_of(worlds):
    """Of each world with a verdict: its counts and, where they fit, its four logs."""
    found = []
    for world in worlds:
        if world["state"] in ("passed", "failed"):
            counts, _, packed = world["note"].partition("\n")
            found.append({"world": world["world"], "state": world["state"], **json.loads(counts),
                          "logs": unpack(packed) if packed else None})
    return found


def common(one, other):
    """How many entries two logs share from their start."""
    return next((at for at, pair in enumerate(zip(one, other)) if pair[0] != pair[1]), min(len(one), len(other)))


def began_equal(copies, waiting):
    """Whether copies of one save share the same past: none if fewer than three
    can be compared. What they share ends at the save, for every pair at the same
    entry of each log, and the messages under way arrived once in each."""
    if len(copies) < 3:
        return None
    shared = {tuple(map(common, one, other)) for one, other in combinations(copies, 2)}
    arrived = all([got for got in copy[log] if got in texts] == texts
                  for copy in copies for log, texts in ((1, waiting[0]), (3, waiting[1])))
    return len(shared) == 1 and arrived


def times(points, calls):
    """When each machine was saved, in milliseconds after the first save began."""
    made = {call["made"]: call for call in calls if call["call"] == "capture" and call["made"]}
    known = [made.get(point) for point in points]
    if None in known:
        return {"machines": None, "order": None, "saves_ms": None, "apart_ms": None}
    first = min(call["began"] for call in known)
    spans = [[round(1000 * (call[end] - first)) for end in ("began", "ended")] for call in known]
    return {"machines": [short(call["of"]) for call in known],
            "order": sorted(range(len(spans)), key=lambda number: spans[number]),
            "saves_ms": spans, "apart_ms": max(end for _, end in spans)}


def describe(save, children, ended, calls):
    """One save of the group: when each machine was saved, how many messages were under
    way, how many copies came of it, and whether they began equal."""
    world, points, asker, shared = save
    waiting = [[[int(number) for number in text.split()[1:]] for text in texts if text.startswith("message ")]
               for texts in shared["messages"][:2]]
    under = {child: next((one["logs"] for one in ended
                          if (one["world"] + ".").startswith(child + ".") and one["logs"]), None)
             for child in children[world][1:]}  # the first is the machines themselves, not copies
    return {"saved_world": world, "asked_by": asker, "points": [short(point) for point in points],
            **times(points, calls), "under_way": [len(texts) for texts in waiting],
            "copies": len(under), "began_equal": began_equal([logs for logs in under.values() if logs], waiting)}


def totals(run, worlds, ended, copies, calls, link):
    """The counts of a whole run. A world that was saved went on as its children, so it
    counts neither as one with a verdict nor as one without."""
    apart = sorted(copy["apart_ms"] for copy in copies if copy["apart_ms"] is not None)
    equal = [copy["began_equal"] for copy in copies]
    return {"run": run, "link": link, "where": "nested: a GitHub runner", "group_saves": len(copies),
            "copies_of_the_group": sum(copy["copies"] for copy in copies),
            "worlds_with_a_verdict": len(ended),
            "worlds_without": len(worlds) - len(ended) - len(copies),
            "messages": sum(one["sent"] for one in ended),
            **{kind: sum(one[kind] for one in ended) for kind in KINDS},
            "worlds_with_a_fault": sum(any(one[kind] for kind in KINDS) for one in ended),
            "under_way_at_the_saves": sum(sum(copy["under_way"]) for copy in copies),
            "saves_with_none_under_way": sum(not sum(copy["under_way"]) for copy in copies),
            "apart_ms": {"median": apart[len(apart) // 2], "most": apart[-1]} if apart else None,
            "began_equal": {"yes": equal.count(True), "no": equal.count(False), "not compared": equal.count(None)},
            "planted_failures": sum(call["planted"] for call in calls)}


def main(folder, run, expected, link=None):
    """Writes both files and prints the totals. Returns the exit code."""
    folder = Path(folder)
    worlds = [json.loads(line) for line in (folder / f"{run}.worlds").read_text().splitlines()]
    calls = [json.loads(line) for line in (folder / f"{run}.calls").read_text().splitlines()]
    saves, children = read(folder, run)
    ended = logs_of(worlds)
    copies = [describe(save, children, ended, calls) for save in saves]
    for name, lines in (("copies", copies), ("logs", ended)):
        (folder / f"{run}.{name}").write_text("".join(json.dumps({"run": run, **line}) + "\n" for line in lines))
    found = totals(run, worlds, ended, copies, calls, link)
    print(json.dumps(found))
    clean = (bool(ended) and not found["worlds_with_a_fault"] and not found["worlds_without"]
             and not found["began_equal"]["no"])
    return 0 if clean == (expected == "clean") and (clean or found["worlds_with_a_fault"]) else 1


if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[3] not in ("clean", "faulty"):
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
