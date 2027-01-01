"""usage: python3 -m app.released

Writes what the page says about releasing a version, app/released.json. The
decision is the one of `python3 -m release`, from an evidence package of another
run than the page shows: the same test, on GitHub. A test decides all again, so
a shield that changed cannot keep its old PASS."""

from __future__ import annotations

import json
from pathlib import Path

from .cluster import ROOT

FILE = Path(__file__).resolve().parent / "released.json"
# A mission: its package, the id that the package must have, and its commit.
PACKAGES = {
    "upgrade-before": ("results/evidence/upgrade-before", "f6e16c34278d06f54d1ceeef96b872c68ec27431d4f7da95dc6563f9d0a97489",
                       "40eee0fea57fef7587be5977616a89be2e02f76f"),
    "upgrade-now": ("results/evidence/upgrade-now", "adc51b6b1f8fa5c2f3b0d9b0622c1858b4131329799a285a6f5c0fda81f168ff", "HEAD"),
}


def decided(mission: str) -> dict[str, object]:
    # Only here: the page itself needs neither Git nor the decision's code.
    from evidence.pack import code_ids
    from release.decide import decide, read_policy

    package, number, commit = PACKAGES[mission]
    policy = read_policy(ROOT / "release/upgrade.json")
    made = decide(ROOT / package, policy, number, code_ids(commit, list(policy.code)))
    shown = made.shown()
    return {"decision": made.decision, "futures": shown["futures"], "package": package,
            "link": made.report.manifest["run"]["link"],
            "done": [name for name, check in shown["checks"].items() if check["state"] == "passed"],
            "not_done": [name for name, check in shown["checks"].items() if check["state"] == "not done"]}


def read() -> dict[str, dict[str, object]]:
    return json.loads(FILE.read_text())


if __name__ == "__main__":
    FILE.write_text(json.dumps({mission: decided(mission) for mission in PACKAGES}, indent=1) + "\n")
    print({mission: one["decision"] for mission, one in read().items()})
