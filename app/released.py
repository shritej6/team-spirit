"""usage: python3 -m app.released

Decides for the page whether a version may be released: PASS, BLOCK or REVIEW (a person
must look). Each run gets the decision of `python3 -m release` on its own evidence. A run
that did not note which code it tested is REVIEW, whatever its futures did. The same test
also ran on GitHub. That decision is kept apart, as the one of another run.

Writes app/released.json for the recorded runs. A test makes every decision again, so a
shield that changed cannot keep its old PASS."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from .cluster import ROOT
from .programs import PROGRAMS

FILE = Path(__file__).resolve().parent / "released.json"
RECORDED = ROOT / "results/app"
POLICIES = {"upgrade": "release/upgrade.json"}  # the rules of a release, by a mission's folder
# A build of the shield notes here the commit and, by path, Git's ids of the code that it
# was made from. By a mission's argument.
MADE_FROM = {"now": "shield/build/made-from.json", "before": "shield/build-before/made-from.json"}
# For a mission: the evidence package of the run on GitHub, the id that the package must
# have, and the commit of the code that it tested.
PACKAGES = {
    "upgrade-before": ("results/evidence/upgrade-before", "f6e16c34278d06f54d1ceeef96b872c68ec27431d4f7da95dc6563f9d0a97489",
                       "40eee0fea57fef7587be5977616a89be2e02f76f"),
    "upgrade-now": ("results/evidence/upgrade-now", "e769c5f88207a577c4349772fcf4b4530648b78c12f1388f9a87c48af3fca406", "HEAD"),
}


def policy_of(mission: str) -> str | None:
    """The file with the release rules of a mission. None: nothing is released by it."""
    return POLICIES.get(PROGRAMS[mission].folder) if mission in PROGRAMS else None


def tested(mission: str, root: Path = ROOT) -> dict[str, object] | None:
    """The commit that a run of this mission tests, and Git's ids of its code. None when the
    build does not say it. scripts/note-build.sh writes that note."""
    note = MADE_FROM.get(PROGRAMS[mission].argument) if policy_of(mission) else None
    return json.loads((root / note).read_text()) if note and (root / note).is_file() else None


def _level(checks: dict[str, dict[str, str]]) -> str:
    """How far this evidence was checked, in words. The best check that passed gives the level,
    and one check that failed makes it "inconsistent"."""
    if any(check["state"] == "failed" for check in checks.values()):
        return "inconsistent"
    for name, level in (("repeated", "application replayed"), ("totals", "arithmetic"), ("records", "structure")):
        if checks.get(name, {}).get("state") == "passed":
            return level
    return "unchecked"


def _told(made, policy: str, commit: str, run: str | None, source: str) -> dict[str, object]:
    """One decision as the page gets it, with all that it is based on."""
    shown, file = made.shown(), ROOT / policy
    named = {state: [name for name, check in shown["checks"].items() if check["state"] == state]
             for state in ("passed", "failed", "not done")}
    manifest = made.report.manifest if made.report else None
    return {"decision": made.decision, "reasons": made.reasons, "run": run, "source": source,
            "link": manifest["run"]["link"] if manifest else None, "evidence": shown["id"], "commit": commit,
            "code": manifest["code"] if manifest else None, "policy": policy,
            "policy_id": hashlib.sha256(file.read_bytes()).hexdigest(), "level": _level(shown["checks"]),
            "futures": shown["futures"], "done": named["passed"], "failed": named["failed"], "not_done": named["not done"]}


def _decide(package: Path, number: str, mission: str, commit: str, run: str | None, source: str) -> dict[str, object]:
    """Runs the release check on a package. An error gives REVIEW."""
    # Imported only here: to show the page needs neither Git nor the code that decides.
    from evidence.pack import code_ids
    from release.decide import REVIEW, Decision, decide, read_policy

    path = policy_of(mission)
    try:
        policy = read_policy(ROOT / path)
        made = decide(package, policy, number, code_ids(commit, list(policy.code)))
    except Exception as error:  # nothing that goes wrong may look like a PASS or a BLOCK
        made = Decision(REVIEW, [f"could not decide: {error or type(error).__name__}"])
    return _told(made, path, commit, run, source)


def reference(mission: str) -> dict[str, object]:
    """The decision about the run of the same test on GitHub, from its package."""
    package, number, commit = PACKAGES[mission]
    return _decide(ROOT / package, number, mission, commit, None, package)


def own(run: Path) -> dict[str, object] | None:
    """The decision about this run, from its own evidence. None: its mission releases nothing."""
    from evidence.pack import pack, read as left_by

    about = json.loads((run / "about.json").read_text())
    if policy_of(about["program"]) is None:
        return None
    code = about.get("tested") or {"commit": "HEAD", "code": None}
    words = {"program": PROGRAMS[about["program"]].folder, "where": "a run of Mission Control", "link": None}
    with tempfile.TemporaryDirectory() as folder:
        package = Path(folder) / "package"
        try:
            number, _ = pack(left_by(run), package, words, code["code"])
        except Exception:  # without a package there is nothing to check, and that is REVIEW
            number = ""
        return _decide(package, number, about["program"], code["commit"], run.name, "this run")


def recorded() -> dict[str, dict[str, object]]:
    """Every decision for app/released.json, made now."""
    found = {path.parent.name: own(path.parent) for path in sorted(RECORDED.glob("*/about.json"))}
    return {"runs": {name: made for name, made in found.items() if made},
            "references": {mission: reference(mission) for mission in PACKAGES}}


def read() -> dict[str, dict[str, dict[str, object]]]:
    """The decisions that app/released.json holds."""
    return json.loads(FILE.read_text())


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit("usage: python3 -m app.released, which decides about every recorded run again")
    FILE.write_text(json.dumps(recorded(), indent=1) + "\n")
    print({kind: {name: one["decision"] for name, one in made.items()} for kind, made in read().items()})
