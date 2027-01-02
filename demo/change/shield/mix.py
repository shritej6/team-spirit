"""Reads from the customers' files alone whether the two machines of the site were changed
together. Never asks a machine or `vx`. The rules for every change are in checker/whole.py.

usage: mix.py ANSWERS VISITS [FROM TO]      two marks, and only what lies between them
For the last second before TO it says how the change ended, as the new customers saw it:
  none     both machines give the old key exchange
  all      both give the quantum-safe one
  mix      one gives the old one and the other the new one
  unknown  a machine did not answer enough, or changed its mind meanwhile
"""
import gzip
import json
import sys

OLD, NEW = "X25519", "X25519MLKEM768"
LAST_NS, ENOUGH = 1_000_000_000, 3        # the time that counts as the end, and visits that each machine needs in it


class Unclear(Exception):
    """The log does not hold what the question needs."""


def read(*paths):
    """The lines of both files, also packed ones. Raises Unclear when one cannot be read."""
    lines = []
    for path in map(str, paths):
        try:
            with (gzip.open if path.endswith(".gz") else open)(path, "rt") as file:
                lines += [json.loads(line) for line in file]
        except (ValueError, EOFError) as error:
            raise Unclear(f"{path}: a line cannot be read: {error}") from None
    return lines


def moment(lines, name):
    """When the test made this mark. It must be there exactly once."""
    found = [line["t0"] for line in lines if line["op"] == "mark" and line["name"] == name]
    if len(found) != 1:
        raise Unclear(f"the mark {name!r} is there {len(found)} times")
    return found[0]


def visits(lines):
    """[(begun, ended, machine, key exchange)] of each new customer that was served on a connection of its own."""
    return [(line["t0"], line["t1"], line["m"], line["group"]) for line in lines
            if line["op"] == "visit" and line["ok"] and line["who"] == "new"]


def ending(seen, until):
    """How the change ended, from the visits that lie in the last second before `until`."""
    last = {"a": [], "b": []}
    for begun, ended, place, group in seen:
        if place in last and begun >= until - LAST_NS and ended <= until:
            last[place].append(group)
    if min(map(len, last.values())) < ENOUGH:
        return "unknown"
    groups = [set(found) for found in last.values()]
    if any(len(found) > 1 or not found <= {OLD, NEW} for found in groups):
        return "unknown"
    return "mix" if groups[0] != groups[1] else "all" if groups[0] == {NEW} else "none"


def old_after_new(seen):
    """How many visits got the old key exchange although they began after another had ended
    with the new one, on any machine. None can be there when all change at one moment."""
    first = min((ended for _, ended, _, group in seen if group == NEW), default=None)
    return 0 if first is None else sum(begun > first and group == OLD for begun, _, _, group in seen)


def facts(lines, begin=None, end=None):
    """What the customers saw between two marks, or in the whole log."""
    since = moment(lines, begin) if begin else min(line["t0"] for line in lines)
    until = moment(lines, end) if end else max(line["t1"] for line in lines)
    within = [line for line in lines if line["op"] != "mark" and line["t0"] >= since and line["t1"] <= until]
    seen, orders = visits(within), [line for line in within if line["op"] == "add" and line["ok"]]
    # A request that a mark cuts in two counts as failed there too, so that none is overlooked.
    failed = [line for line in lines if line["op"] != "mark" and not line["ok"] and line["t1"] >= since and line["t0"] <= until]
    return {"ended": ending(seen, until), "old_after_new": old_after_new(seen),
            "orders": len(orders), "orders_in_a_mix": sum(line["va"] != line["vb"] for line in orders),
            "visits": len(seen), "failed": len(failed), "why": sorted({line["err"] for line in failed})[:5],
            "kept": len({line["c"] for line in orders}),
            "longest_ms": round(max((line["t1"] - line["t0"] for line in within), default=0) / 1e6, 1)}


def main():
    if len(sys.argv) not in (3, 5):
        sys.exit(__doc__)
    try:
        print(json.dumps(facts(read(*sys.argv[1:3]), *sys.argv[3:]), indent=1))
    except (Unclear, OSError, KeyError, ValueError) as error:
        sys.exit(f"unknown: {type(error).__name__} {error}")


if __name__ == "__main__":
    main()
