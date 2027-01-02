"""Where does the time of a future's work go? Joins what exits.bt counted on the host
with the futures of one measurement. The measurement must run one future at a time,
or the counts of several futures mix.

usage: split.py TRACE CLOCK LINES WAY RUN
CLOCK is what the clock of the trace (monotonic) lacks to the time of day, in
seconds. LINES is lines.jsonl of scripts/test-nginx-start.sh. Prints one line.
"""
import json
import statistics
import sys
from pathlib import Path

SLICE = 0.01                              # as in exits.bt
# Why a machine was left. Intel and AMD give other numbers to the same reasons.
REASONS = {"48": "memory", "1024": "memory", "12": "asleep", "120": "asleep",
           "1": "interrupt", "96": "interrupt", "49": "device", "30": "device", "123": "device",
           "32": "timer", "52": "timer", "124": "timer", "10": "cpuid", "114": "cpuid"}


def maps(text):
    """The tables of the trace by name. bpftrace prints each as {"KIND,SLICE": value}."""
    found = {}
    for line in text.splitlines():
        told = json.loads(line)
        if told["type"] == "map":
            for name, rows in told["data"].items():
                found[name.lstrip("@")] = rows
    return found


def within(rows, began, ended):
    """What was counted from `began` to `ended`, by kind."""
    total = {}
    for key, value in rows.items():
        kind, _, at = key.rpartition(",")
        if began <= int(at) * SLICE < ended:
            total[kind] = total.get(kind, 0) + value
    return total


def window(line):
    """When the killed upgrade and its checks ran. Their length is the machine's own
    word. They end at the verdict of a copy, and at the end of a fresh one's program."""
    times = line["times"]
    end = line["began"] + line["seconds"] - times["clean up"]
    return end - times["run"] - times["check"], end


def of_future(found, line, clock):
    """The counts and milliseconds of one future, by reason. `clock` is added to the
    clock of the trace to get the time of day."""
    began, ended = (at - clock for at in window(line))
    exits, spent = (within(found[name], began, ended) for name in ("exits", "exit_ns"))
    parts = {"work ms": 1000 * (ended - began)}
    for reason, count in exits.items():
        name = REASONS.get(reason, "other")
        parts[f"{name} exits"] = parts.get(f"{name} exits", 0) + count
        parts[f"{name} ms"] = parts.get(f"{name} ms", 0) + spent[reason] / 1e6
    parts["in the machine ms"] = parts["work ms"] - sum(spent.values()) / 1e6
    for kind, count in within(found["pages"], began, ended).items():
        parts[f"pages, {kind}"] = count
    for kind, ns in within(found["page_ns"], began, ended).items():
        parts[f"pages ms, {kind}"] = ns / 1e6
    return parts


def middle(each):
    """The median of each part over all futures. A part that a future lacks counts as 0."""
    names = sorted({name for parts in each for name in parts})
    return {name: round(statistics.median(parts.get(name, 0) for parts in each), 2) for name in names}


def main(trace, clock, lines, way, run):
    """One line for the futures of this way and run. The saved machine, which goes on as
    a future itself, is left out: it is no copy."""
    found = maps(Path(trace).read_text())
    futures = [line for line in map(json.loads, Path(lines).read_text().splitlines())
               if line["kind"] == "future" and line["way"] == way and line["run"] == run
               and ("start the copy" in line["times"] or way == "fresh")]
    if not futures:
        sys.exit(f"no futures of {way} in run {run}")
    each = [of_future(found, line, float(clock)) for line in futures]
    return {"kind": "split", "way": way, "run": run, "futures": len(each), **middle(each)}


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    print(json.dumps(main(*sys.argv[1:])))
