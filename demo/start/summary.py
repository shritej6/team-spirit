"""From how slow a start do copies beat restarts? Reads the lines of
scripts/test-start.sh, of several runs. Prints the medians, and the start at which
both need the same, by a straight line between two measured starts. usage: summary.py FILE..."""

import json
import statistics
import sys


def crossing(points):
    """The start in seconds from which copies need less, between two that were
    measured. `points` has (start, cost of copies, cost of restarts) for each. None: they never do, or they always do."""
    points = sorted(points)
    for (x0, copies0, restarts0), (x1, copies1, restarts1) in zip(points, points[1:]):
        gap0, gap1 = copies0 - restarts0, copies1 - restarts1
        if gap0 > 0 >= gap1:
            return round(x0 + (x1 - x0) * gap0 / (gap0 - gap1), 2)
    return None


def summarize(lines):
    """The medians of each wanted start, and where copies begin to win."""
    levels = {}
    for line in lines:
        # The rounds differ from server to server, for the same wanted start.
        levels.setdefault(float(line["wanted"]), []).append(line)
    middle = lambda rows, *path: round(statistics.median(get(row, path) for row in rows), 2)  # noqa: E731
    found = []
    for wanted, rows in sorted(levels.items()):
        found.append({"wanted": wanted, "start_seconds": middle(rows, "start_seconds"), "runs": len(rows),
                      **{way: {what: middle(rows, way, what) for what in ("seconds", "processor_seconds")}
                         for way in ("copies", "restarts")},
                      "fastest_and_slowest": {way: [min(r[way]["seconds"] for r in rows), max(r[way]["seconds"] for r in rows)]
                                              for way in ("copies", "restarts")}})
    return {"futures": sorted({line["futures"] for line in lines}), "levels": found,
            "copies_win_from_a_start_of": {what: crossing([(one["start_seconds"], one["copies"][what], one["restarts"][what])
                                                          for one in found]) for what in ("seconds", "processor_seconds")}}


def get(row, path):
    """The value at a path of names in a line, such as "copies", "seconds"."""
    for name in path:
        row = row[name]
    return row


if __name__ == "__main__":
    rows = [json.loads(line) for path in sys.argv[1:] for line in open(path, encoding="utf-8") if line.strip()]
    if not rows:
        sys.exit(__doc__)
    print(json.dumps(summarize(rows), indent=2))
