"""Every future of one saved machine: which upgrade it tries, and the step at
which that upgrade is killed. The machine and the host both work it out from the
steps in the machine, so they agree on what each number means.

usage: futures.py BEFORE_STEPS NOW_STEPS all|first|fresh PLAN MODELS

Each future has the same share. A share counts futures: it is not how likely
something is in real life. `none` is the control: nothing is upgraded. Future 0
goes on in the machine that was saved, so there is a second control in a copy.
"""
import json
import sys
from collections import Counter
from pathlib import Path

CONTROL = {"version": "none", "kill_at": None, "step": None}
# A step of both upgrades that cut customers off before the fix. Tried first.
FIRST = "let run worker 1"


def named(steps):
    """The second "write X" is not the first one."""
    seen, names = Counter(), []
    for step in steps:
        seen[step] += 1
        names.append(f"{step}, time {seen[step]}" if seen[step] > 1 else step)
    return names


def of_version(version, steps):
    """Killed at no step (0), and at each one."""
    return [{"version": version, "kill_at": number, "step": name}
            for number, name in enumerate(["not killed", *named(steps)])]


def futures(before, now, which):
    """The futures in the order of their numbers, from 0."""
    if which == "fresh":
        return [CONTROL]
    tried = of_version("before", before) + of_version("now", now)
    if which == "first":
        tried = [one for one in tried if one["step"] == FIRST]
        if len(tried) != 2:
            raise SystemExit(f"{FIRST!r} is not a step of both upgrades")
    elif which != "all":
        raise SystemExit(f"{which!r} is not all, first or fresh")
    return [CONTROL, CONTROL, *tried]


def models(plan):
    """The engine's table: one question, and as many answers as futures."""
    return {"future": {"one_of": [f"1/{len(plan)}"] * len(plan)}}


def read(before, now, which):
    """The futures, from the two files of steps that the machine wrote."""
    return futures(*(json.loads(Path(file).read_text()) for file in (before, now)), which)


if __name__ == "__main__":
    PLAN = read(*sys.argv[1:4])
    Path(sys.argv[4]).write_text(json.dumps(PLAN, indent=0) + "\n")
    Path(sys.argv[5]).write_text(json.dumps(models(PLAN)) + "\n")
