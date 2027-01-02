"""Judges the files of move.py. Prints one JSON object. Exit code 1 when a promise was broken.

usage: summary.py FILE.jsonl...
What must hold: the machine was on the other server before each step. The half-done upgrade
looked the same after the move. No customer was lost and no page was wrong. Each old customer
answered after each move, unless nginx was held by the upgrade itself. The upgrade ended,
in the same processes, and new customers then got the quantum-safe key exchange.
"""
import json
import sys
from pathlib import Path

NEW = "X25519MLKEM768"


def middle(numbers):
    """The median: half of them are not larger."""
    return sorted(numbers)[len(numbers) // 2] if numbers else None


def wrong_at(step, way):
    """What went wrong at one step, in words."""
    moved, during = step["moved"], step["during"]
    if way == "move" and not (moved and moved["from"] != moved["to"]):
        yield "the machine was not moved"
    if step["seen"]["changed"]:
        yield f"the half-done upgrade changed: {', '.join(step['seen']['changed'])}"
    if not step["nginx_held"] and during["answered_since"] != during["kept"]:
        yield f"{during['answered_since']} of {during['kept']} old customers answered"
    for when in ("before", "during"):
        if step[when]["wrong_pages"]:
            yield f"{step[when]['wrong_pages']} wrong pages"


def wrong_at_end(begin, end):
    """What went wrong with the whole upgrade, in words."""
    later = end["later"]
    if end["code"]:
        yield f"the upgrade ended with {end['code']}"
    if not (end["main_process"] and end["same_processes"] and end["same_start"]):
        yield "nginx or the machine was started again"
    if set(begin["customers"]["groups"]) & {NEW} or set(later["groups"]) != {NEW}:
        yield f"key exchange before {begin['customers']['groups']}, after {later['groups']}"
    if later["answered_since"] != later["kept"]:
        yield f"{later['answered_since']} of {later['kept']} old customers are left"
    if later["lost"]:
        yield f"{len(later['lost'])} customers lost, first: {later['lost'][0]}"
    if end["customers"]["wrong_pages"] or later["wrong_pages"]:
        yield "wrong pages after the upgrade"


def judge(rows):
    """One run: its lines, the first and the last of which say how it began and ended."""
    begin, steps = rows[0], [row for row in rows if row["what"] == "step"]
    wrong = [f"step {row['number']}, {row['step']}: {words}" for row in steps for words in wrong_at(row, begin["way"])]
    if rows[-1]["what"] != "end":
        return {"how": begin["how"], "way": begin["way"], "passed": False, "wrong": [*wrong, "the run has no end"]}
    end, free = rows[-1], [row for row in steps if not row["nginx_held"]]
    wrong += wrong_at_end(begin, end)
    windows = [begin["customers"], end["customers"], end["later"], *(row[when] for row in steps for when in ("before", "during"))]
    return {
        "how": begin["how"], "way": begin["way"], "passed": not wrong, "wrong": wrong,
        "steps_of_the_upgrade": len(end["steps"]), "stops": len(steps), "stops_with_nginx_held": len(steps) - len(free),
        "moves": sum(bool(row["moved"]) for row in steps),
        "called_off_and_tried_again": sum(len(row["moved"]["called_off"]) for row in steps if row["moved"]),
        "seconds_of_a_move": [middle([row["moved"]["seconds"] for row in steps if row["moved"]]),
                              max((row["moved"]["seconds"] for row in steps if row["moved"]), default=None)],
        "old_customers": end["later"]["kept"], "old_customers_left": end["later"]["alive"],
        "answers_to_old_customers": sum(one["answers"] for one in windows), "new_customers": sum(one["new"] for one in windows),
        # Only where nginx was not held: there the wait comes from the move alone.
        "longest_wait_in_a_move_s": [middle([row["during"]["longest_s"] for row in free]),
                                     max((row["during"]["longest_s"] for row in free), default=None)]}


def main(*files):
    runs = {Path(file).stem: judge([json.loads(line) for line in Path(file).read_text().splitlines()]) for file in files}
    print(json.dumps(runs, indent=1))
    return 0 if runs and all(run["passed"] for run in runs.values()) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
