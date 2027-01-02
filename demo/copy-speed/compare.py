"""Compares three ways to run the nginx futures: copies before our second patch of
the machine monitor, copies after it, and plain restarts. Reads the lines that
scripts/test-nginx-start.sh made on several hosts. Prints medians and ranges for
all hosts together, and the seconds of each host by itself.

usage: compare.py FILE...   RUN in the lines is HOST, or HOST-before, HOST-after
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nginx-start"))
import summary  # noqa: E402

WAYS = {"": "plain", "before": "copies, before", "after": "copies, after"}


def named(line):
    """The line with the monitor in its way, and its host alone as its run."""
    host, _, monitor = line["run"].partition("-")
    if (line["way"] == "plain") != (monitor == ""):
        raise ValueError(f"{line['way']} in run {line['run']}: which monitor was it?")
    return {**line, "run": host, "way": WAYS[monitor]}


def by_host(wholes, bests):
    """For each upgrade and host: every way's seconds, at the setting whose median
    over all hosts is the lowest, and then at four at once for all."""
    found = {}
    for line in wholes:
        for name, at_once in (("best", bests[line["how"]][line["way"]]["at_once"]), ("four at once", 4)):
            if line["at_once"] == at_once:
                host = found.setdefault(line["how"], {}).setdefault(name, {}).setdefault(line["run"], {})
                host[line["way"]] = line["seconds"]
    return found


def gains(wholes):
    """What the patch changes, always within one host and setting: the time after as
    a share of the time before, and the megabytes that the peak of memory grew."""
    seen = {}
    for line in wholes:
        seen.setdefault((line["how"], line["at_once"], line["run"]), {})[line["way"]] = line
    found = {}
    for (how, at_once, _), ways in sorted(seen.items()):
        if {"copies, before", "copies, after"} <= ways.keys():
            before, after = ways["copies, before"], ways["copies, after"]
            added = [(way["host"]["memory"]["peak"] - way["host"]["memory"]["before"]) / 1e6 for way in (before, after)]
            row = found.setdefault(how, {}).setdefault(at_once, {"time": [], "processor": [], "more memory, MB": []})
            row["time"].append(round(after["seconds"] / before["seconds"], 3))
            row["processor"].append(round(after["processor_seconds"] / before["processor_seconds"], 3))
            row["more memory, MB"].append(round(added[1] - added[0]))
    return {how: {at_once: {what: {"median": statistics.median(values), "each": values} for what, values in row.items()}
                  for at_once, row in rows.items()} for how, rows in found.items()}


def main(*paths):
    """The whole comparison, ready for JSON. `verdicts_compared` counts futures, not hosts."""
    lines = [line for path in paths for line in summary.read(path)]
    wholes, futures = ([named(line) for line in lines if line["kind"] == kind] for kind in ("whole", "future"))
    rows = summary.settings(wholes, futures)
    bests = summary.best(rows)
    return {"hosts": [line for line in lines if line["kind"] == "host"],
            "futures_that_differ": summary.differences(futures), "verdicts_compared": len(futures),
            "best_at_once": {how: {way: row["at_once"] for way, row in ways.items()} for how, ways in bests.items()},
            "seconds_by_host": by_host(wholes, bests), "after_against_before": gains(wholes), "settings": rows}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(json.dumps(main(*sys.argv[1:]), indent=1))
