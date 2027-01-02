"""May the upgrade go to the live machine? Fixed rules on what the copies found.
What is unknown is never passed. live.py asks them on the host."""
import json
from collections import Counter

# The parts of a look (guest.py) that must be equal in the live machine and in a copy.
STATIC = ("kernel", "processes", "disk", "old_files", "shield_files", "key_exchange")


def read(lines):
    """The futures of a kill test by number, from the engine's records."""
    found = {}
    for line in lines:
        row = json.loads(line)
        if row["parent"] is not None:
            words, _, facts = (row["note"] or "").partition("\n")
            found[int(row["answer"])] = {"state": row["state"], "words": words,
                                         "facts": json.loads(facts) if facts else None}
    return found


def same_server(one, other):
    """Whether two looks are of the same server in the same state."""
    return all(one[name] == other[name] for name in STATIC)


def kind(words):
    """Why a future failed, in one or two words."""
    if "cut off" in words.replace("nobody cut off", "") or "had to connect again" in words:
        return "customers cut off"
    if "cannot be run again" in words or "the upgrade ended with" in words:
        return "upgrade refused"
    return "main process dead" if "main process is dead" in words else "other"


def kill_test(found, counted, checker, live):
    """What the copies say together. `why_not` is empty only when all is well. `live` is the
    look at the live machine just before its save. In the word of the checker, U is the
    share of futures without a verdict."""
    planned = range(len(counted["steps"]) + 1)
    states = Counter(one["state"] for one in found.values())
    failed = [{"future": number, "why": kind(found[number]["words"]), "words": found[number]["words"]}
              for number in sorted(found) if found[number]["state"] == "failed"]
    told = [one["facts"] for one in found.values() if one["facts"]]
    rules = [
        (sorted(found) == list(planned) and len(told) == len(planned)
         and states["passed"] + states["failed"] == len(planned),
         f"not every future has a verdict: {dict(states)} of {len(planned)}"),
        (not failed, f"{len(failed)} of {len(planned)} copies failed, the first is {failed[0]['words']!r}"
         if failed else ""),
        (counted["code"] == 0, f"the upgrade does not finish on a copy: {'; '.join(counted['reply'])}"),
        (all(facts["closed"] for facts in told), "a copy could reach the machine outside"),
        (all(same_server(facts["look"], live) for facts in told), "a copy is not as the live machine was"),
        (checker.get("ok") is True and checker.get("U") == "0", "the independent checker does not agree"),
    ]
    return {"steps": len(counted["steps"]), "futures": len(planned), "passed": states["passed"],
            "failed": failed, "reasons": Counter(one["why"] for one in failed),
            "why_not": [why for good, why in rules if not good]}


def unchanged(before, now):
    """Why an upgrade that was tried on copies may not be right any more."""
    changed = [name for name in STATIC if before[name] != now[name]]
    return [f"the live machine is not as it was when it was copied: {', '.join(changed)}"] if changed else []


def customers(served, outside):
    """What was wrong for customers of the live machine, from the first to the last."""
    wrong = []
    for where, answers in [("old connections", served["old"]), ("new customers", served["new"]),
                           *((f"customers outside, {name}", seen["answers"])
                             for name, seen in outside["seen"].items())]:
        wrong += [f"{where}: {count} times {answer}" for answer, count in answers.items() if answer != "good"]
        if not answers.get("good"):
            wrong.append(f"{where}: no answer was seen")
    return wrong + served.get("downloads_wrong", [])
