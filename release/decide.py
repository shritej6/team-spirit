"""PASS, BLOCK or REVIEW, from an evidence package and a policy.

Whatever is not clearly PASS or BLOCK is REVIEW. A failure only blocks when the
package is sound: a damaged one shows nothing about the software.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from checker.ledger import fraction
from evidence import package
from evidence.checks import ALL, Report, check

PASS, BLOCK, REVIEW = "PASS", "BLOCK", "REVIEW"
EXIT = {PASS: 0, BLOCK: 1, REVIEW: 2}
ALWAYS = ("manifest", "files", "records", "totals", "private")
FIELDS = {"program", "most_failed", "least_futures", "checks", "code"}


@dataclass(frozen=True)
class Policy:
    """What a release needs. It comes from the repository, never from the package."""

    program: str
    most_failed: Fraction
    least_futures: int
    checks: tuple[str, ...]
    code: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    decision: str
    reasons: list[str]
    report: Report | None = None

    def shown(self) -> dict[str, object]:
        """The JSON object of the agreed format."""
        shown = {"decision": self.decision, "reasons": self.reasons, "id": None, "program": None,
                 "futures": None, "failure_rate_between": None, "checks": {}}
        if self.report is None:
            return shown
        shown |= {"id": self.report.id, "checks": self.report.checks}
        if self.report.manifest:
            shown["program"] = self.report.manifest["run"]["program"]
        if self.report.result:
            low, high = bounds(self.report)
            shown |= {"futures": futures(self.report), "failure_rate_between": [str(low), str(high)]}
        return shown


def read_policy(path: Path) -> Policy:
    given = package.parse(path.read_bytes(), str(path))
    package.need(isinstance(given, dict) and set(given) == FIELDS,
                 f"a policy needs exactly these fields: {', '.join(sorted(FIELDS))}")
    program, least, code = given["program"], given["least_futures"], given["code"]
    package.need(isinstance(program, str) and program, "program must be a name")
    package.need(type(least) is int and least > 0, "least_futures must be a whole number above 0")
    package.need(isinstance(given["checks"], list) and all(one in ALL for one in given["checks"]),
                 f"checks can be: {', '.join(ALL)}")
    package.need(isinstance(code, list) and code and all(isinstance(one, str) and one for one in code),
                 "code must name what is released, at least one path")
    return Policy(program, fraction(given["most_failed"]), least, tuple(given["checks"]), tuple(code))


def bounds(report: Report) -> tuple[Fraction, Fraction]:
    return report.result.failed, report.result.failed + report.result.unknown


def futures(report: Report) -> dict[str, int]:
    """How many futures ended each way. One that was split has gone on as others."""
    split = {world.parent for world in report.worlds.values()}
    states = Counter(world.state for world in report.worlds.values() if world.name not in split)
    return {"failed": states["failed"], "passed": states["passed"],
            "unknown": states.total() - states["failed"] - states["passed"]}


def doubts(report: Report, policy: Policy, code: dict[str, str]) -> list[str]:
    """Why this package says nothing about what is to be released."""
    found = [f"{name}: {one['why']}" for name, one in report.checks.items() if one["state"] == "failed"]
    found += [f"{name} was not checked: {report.checks[name]['why']}" for name in ALWAYS
              if report.checks[name]["state"] == "not done"]
    if found:
        return found
    program, tested = report.manifest["run"]["program"], report.manifest["code"] or {}
    if program != policy.program:
        found.append(f"this is a run of {program!r}, and the policy is for {policy.program!r}")
    if not tested:
        found.append("the run did not note which code it tested")
    else:
        found += [f"{path} is not the one that was tested" for path in policy.code if tested.get(path) != code[path]]
    return found


def gaps(report: Report, policy: Policy, expected: str | None) -> list[str]:
    """What is missing for a PASS, when nothing speaks against the software."""
    low, high = bounds(report)
    ended = futures(report)
    found = [f"{name} is needed, and was not done: {report.checks[name]['why']}" for name in policy.checks
             if report.checks[name]["state"] != "passed"]
    if not expected:
        found.append("no id was given, so a changed package would not be seen")
    if not report.manifest["run"]["ended_well"]:
        found.append("the run did not end well")
    if high > policy.most_failed:
        found.append(f"up to {float(high):.4%} may fail, because {float(high - low):.4%} is not known")
    if ended["failed"] + ended["passed"] < policy.least_futures:
        found.append(f"{ended['failed'] + ended['passed']} futures have a result, {policy.least_futures} are needed")
    return found


def decide(folder: Path, policy: Policy, expected: str | None, code: dict[str, str]) -> Decision:
    """`code` is Git's id of each path of the policy in the commit to be released."""
    report = check(folder, expected)
    if found := doubts(report, policy, code):
        return Decision(REVIEW, found, report)
    low, _ = bounds(report)
    ended = futures(report)
    if low > policy.most_failed:
        count = ended["failed"] + ended["passed"]
        return Decision(BLOCK, [f"{ended['failed']} of {count} futures failed, a share of {low}. "
                                f"The policy allows {policy.most_failed}"], report)
    if found := gaps(report, policy, expected):
        return Decision(REVIEW, found, report)
    return Decision(PASS, [f"all {ended['passed']} futures passed" if not ended["failed"] else
                           f"{ended['failed']} futures failed, which the policy allows"], report)
