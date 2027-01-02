"""Which trials a push starts, from wave.json: a workflow that is not on main cannot be given
inputs by hand, so the inputs are a file. Prints the matrix for .github/workflows/change.yml.

wave.json: {"seed": 1, "runners": [{"what": "stock"|"one"|"two", "count": N, "minutes": M,
"kinds": "caller,worker"}]}. Each runner gets a seed and a prefix of its own. So no trial has
the name of another, and each can be run again alone.
"""
import json
import sys
from pathlib import Path

MOST_RUNNERS, MOST_MINUTES = 12, 50


def matrix(wave):
    """One entry for each runner."""
    rows = []
    for group in wave["runners"]:
        if group["what"] not in ("stock", "one", "two") or not 0 < group["minutes"] <= MOST_MINUTES:
            raise SystemExit(f"wave.json: {group} is not as agreed")
        for _ in range(group["count"]):
            number = len(rows) + 1
            rows.append({"what": group["what"], "minutes": group["minutes"], "kinds": group.get("kinds", ""),
                         "seed": wave["seed"] * 1000 + number, "prefix": f"{group['what']}{number}"})
    if not 0 < len(rows) <= MOST_RUNNERS:
        raise SystemExit(f"wave.json: {len(rows)} runners, and 1 to {MOST_RUNNERS} are allowed")
    return rows


if __name__ == "__main__":
    print(json.dumps(matrix(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
