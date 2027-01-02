"""The price of a change that nothing disturbs, for the script on Virtax as it is and for
`vx change`, out of the customers' own records and by one definition for both.

A round begins when the command is started. It is over at the first moment from which on the customers
got answers of the new version alone, from each of the three machines. This is not the moment when
the command says "done". numbers_out.py prints the names:
PRICE_SCRIPT_*, PRICE_CHANGE_*: ROUNDS, MEDIAN, P95 and LONGEST of that time; WAIT, the longest wait of
any customer since the begin, and WAIT_MEDIAN, the median of the longest wait of each round; LOST,
requests without an answer; REPEATED, orders that are in a machine twice; MIXED, answers with two versions.
Disk and memory are not measured.
"""
import math
import statistics
from collections import Counter

NEW = 2


def text(seconds):
    """A time, never shorter than it was."""
    return f"{math.ceil(round(seconds * 1000, 6))} ms" if seconds < 1 else f"{math.ceil(round(seconds * 10, 6)) / 10:.1f} s"


def turned(seen, what):
    """When the customers had the first new answer that no old one came after."""
    first = None
    for at, version in sorted(seen):
        if version != NEW:
            first = None
        elif first is None:
            first = at
    if first is None:
        raise SystemExit(f"{what} never became new, so this round has no length")
    return first


def round_of(answers, others, began):
    """What the customers saw in one round."""
    since = [one for one in answers if one["t1"] is None or one["t1"] >= began]
    good = [one for one in since if one["ok"]]
    ends = [turned([(one["t1"], one[field]) for one in good], name) for name, field in (("a", "va"), ("b", "vb"))]
    ends.append(turned([(one["t1"], one["v"]) for one in others if one["m"] == "c" and one["ok"] and one["t1"] >= began], "c"))
    last = next((one for one in reversed(answers) if one["op"] == "all" and one["ok"]), None)
    repeated = sum(times > 1 for member in "ab" for times in Counter(last[member]).values()) if last else 0
    return {"took": (max(ends) - began) / 1e9, "wait": max((one["t1"] - one["t0"]) / 1e9 for one in good),
            "lost": len(since) - len(good), "repeated": repeated, "mixed": sum(one["va"] != one["vb"] for one in good)}


def names(side, rounds):
    """The published names of one side."""
    took, waits = sorted(one["took"] for one in rounds), sorted(one["wait"] for one in rounds)
    found = {"ROUNDS": len(rounds), "MEDIAN": text(statistics.median(took)), "P95": text(took[math.ceil(0.95 * len(took)) - 1]),
             "LONGEST": text(took[-1]), "WAIT": text(waits[-1]), "WAIT_MEDIAN": text(statistics.median(waits)),
             **{name.upper(): sum(one[name] for one in rounds) for name in ("lost", "repeated", "mixed")}}
    return {f"PRICE_{side}_{name}": value for name, value in found.items()}
