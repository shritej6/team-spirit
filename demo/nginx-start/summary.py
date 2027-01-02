"""What do copies, plain processes and fresh machines cost for the nginx upgrade?
Reads the lines that scripts/test-nginx-start.sh made on several hosts, and prints
medians and ranges as JSON. A setting is an upgrade, a way and how many run at once.
usage: summary.py FILE..."""
import gzip
import json
import statistics
import sys

from record import differences

BARE = "-bare"                            # measured before Virtax was on the host


def spread(values):
    values = list(values)
    return {"median": round(statistics.median(values), 3), "least": min(values), "most": max(values)}


def key(line):
    """The setting of a line: runs without Virtax on the host are a way of their own."""
    bare = line["run"].endswith(BARE)
    return line["how"], line["way"] + (", no Virtax on the host" if bare else ""), line["at_once"]


def grouped(lines):
    groups = {}
    for line in lines:
        groups.setdefault(key(line), []).append(line)
    return groups


def parts(futures):
    """The middle future's seconds in each part."""
    found = {}
    for line in futures:
        for part, seconds in line["times"].items():
            found.setdefault(part, []).append(seconds)
    return {part: round(statistics.median(seconds), 3) for part, seconds in found.items()}


def added(rows, what):
    """Bytes more than before the work: the most, at its end, and 10 s later."""
    return {when: spread(row["host"][what][when] - row["host"][what]["before"] for row in rows)
            for when in ("peak", "after", "later")}


def stages(rows):
    """For copies: the seconds of the whole until each mark."""
    if "save" not in rows[0]:
        return {}
    edges = (("prepare", "began", "save"), ("save", "save", "saved"),
             ("futures", "saved", "last_verdict"), ("end", "last_verdict", "ended"))
    return {"stages": {name: {"seconds": spread(round(row[end] - row[start], 2) for row in rows),
                              "processor_seconds": spread(row["processor_parts"][name] for row in rows)}
                       for name, start, end in edges}}


def settings(wholes, futures):
    """One row for each setting, with the medians and ranges over its runs."""
    of_futures, found = grouped(futures), []
    for (how, way, at_once), rows in sorted(grouped(wholes).items()):
        each = of_futures.get((how, way, at_once), [])
        found.append({
            "how": how, "way": way, "at_once": at_once, "runs": len(rows), "futures": rows[0]["futures"],
            "seconds": spread(row["seconds"] for row in rows),
            "processor_seconds": spread(row["processor_seconds"] for row in rows),
            **{what: added(rows, what) for what in ("memory", "shared", "disk", "pool")},
            "parts": parts(each), "run_again": sum(line.get("tries", 1) > 1 for line in each),
            "unknown": sum(row["verdicts"]["unknown"] for row in rows), **stages(rows)})
    return found


def best(rows):
    """For each upgrade and way, the setting with the lowest median time."""
    found = {}
    for row in rows:
        ways = found.setdefault(row["how"], {})
        if row["way"] not in ways or row["seconds"]["median"] < ways[row["way"]]["seconds"]["median"]:
            ways[row["way"]] = row
    return found


def ratios(wholes, bests):
    """How many times what the copies need the plain processes need, each at its
    best setting, always on the same host."""
    found = {}
    for how, ways in bests.items():
        if not {"plain", "copies"} <= ways.keys():
            continue
        runs = {way: {row["run"]: row for row in grouped(wholes)[how, way, ways[way]["at_once"]]}
                for way in ("plain", "copies")}
        both = runs["plain"].keys() & runs["copies"].keys()
        found[how] = {what: spread(round(runs["plain"][run][what] / runs["copies"][run][what], 3) for run in both)
                      for what in ("seconds", "processor_seconds")}
    return found


def read(path):
    """The lines of a file, also of one that is packed with gzip."""
    opened = gzip.open if path.endswith(".gz") else open
    with opened(path, "rt", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def main(*paths):
    lines = [line for path in paths for line in read(path)]
    of = lambda kind: [line for line in lines if line["kind"] == kind]  # noqa: E731
    rows = settings(of("whole"), of("future"))
    bests = best(rows)
    return {"hosts": of("host"), "made": of("made"), "idle": of("idle"),
            "futures_that_differ": differences(of("future")), "verdicts_compared": len(of("future")),
            "plain_needs_times_what_copies_need": ratios(of("whole"), bests),
            "best_at_once": {how: {way: row["at_once"] for way, row in ways.items()} for how, ways in bests.items()},
            "settings": rows}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(json.dumps(main(*sys.argv[1:]), indent=1))
