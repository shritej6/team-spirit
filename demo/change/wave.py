"""Which trials a push starts, from wave.json: a workflow that is not on main cannot be given
inputs by hand, so the inputs are a file. Prints the matrix for .github/workflows/change.yml.

wave.json: {"seed": 1, "build": BUILD, "runners": [{"what": "stock"|"one"|"two", "count": N, "minutes": M,
"kinds": "caller,worker", "how": "named"|"ripple"|"asleep"}]}. `how` says who finds machine c
(trial.py explains it), and real trials must have it: named ones do not prove Ripple.
`build` is the one build that real trials may run on: any other is refused.
"moment": "early" kills before the decision alone, "late" after it (trial.py --moment).
"none" kills nothing and gives the price of a change, and then
stock has a `how` too: both sides must upgrade the same machines. "trials": N stops after so many.
"reset": false leaves the long pauses of systemd after many kills (trial.py --no-reset). Each
runner gets a seed and a prefix of its own. So no trial has the name of another, and each can be
run again alone.
"""
import json
import sys
from pathlib import Path

MOST_RUNNERS, MOST_MINUTES = 12, 50
MOMENTS = ("any", "early", "late", "none")
HOW = {"named": "--all-named", "ripple": "", "asleep": "--asleep"}


def matrix(wave):
    """One entry for each runner."""
    rows, build = [], wave.get("build", "")
    if not build and any(group["what"] != "stock" for group in wave["runners"]):
        raise SystemExit("wave.json: real trials must name the build that they run on")
    for group in wave["runners"]:
        if group["what"] not in ("stock", "one", "two") or not 0 < group["minutes"] <= MOST_MINUTES:
            raise SystemExit(f"wave.json: {group} is not as agreed")
        price = group.get("moment") == "none"
        if (group["what"] == "stock" and not price) != (group.get("how") is None) or group.get("how") not in (None, *HOW):
            raise SystemExit(f"wave.json: {group} must say how machine c is found, and stock must not")
        if group.get("moment", "any") not in MOMENTS or ("moment" in group and group.get("how") not in ("named", "ripple")):
            raise SystemExit(f"wave.json: {group} asks for a moment that there is not")
        for _ in range(group["count"]):
            number = len(rows) + 1
            rows.append({"what": group["what"], "minutes": group["minutes"], "kinds": group.get("kinds", ""),
                         "how": " ".join(filter(None, [HOW.get(group.get("how")), "" if group.get("reset", True) else "--no-reset",
                                                  f"--moment {group['moment']}" if "moment" in group else "",
                                                  f"--trials {group['trials']}" if "trials" in group else ""])),
                         "build": build if group["what"] != "stock" else "",
                         "seed": wave["seed"] * 1000 + number, "prefix": f"{'price' if price else ''}{group['what']}{number}"})
    if not 0 < len(rows) <= MOST_RUNNERS:
        raise SystemExit(f"wave.json: {len(rows)} runners, and 1 to {MOST_RUNNERS} are allowed")
    return rows


if __name__ == "__main__":
    print(json.dumps(matrix(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
