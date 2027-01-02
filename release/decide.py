"""PASS, BLOCK or REVIEW, from an evidence package and a policy.

It asks three questions in this order:
1. Does the package say anything about this software? If not: REVIEW. A damaged package
   shows nothing, good or bad.
2. Did more futures fail than the policy allows? If so: BLOCK. Half a run is enough for
   this, because more results cannot take a failure away.
3. Is anything missing for a PASS, such as an unknown future or the id? If so: REVIEW.
Only what is left is a PASS.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path

from checker.ledger import fraction
from evidence import package
from evidence.checks import ALL, Report, check

from .answer import BLOCK, PASS, REVIEW, Decision, bounds, futures

# The checks that every release needs, whatever its policy says.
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
    id: str | None = None       # SHA-256 of its file


def read_policy(path: Path) -> Policy:
    """Reads a policy. Raises ValueError when a field is missing, unknown or of the wrong kind."""
    data = path.read_bytes()
    given = package.parse(data, str(path))
    package.need(isinstance(given, dict) and set(given) == FIELDS,
                 f"a policy needs exactly these fields: {', '.join(sorted(FIELDS))}")
    program, least, code = given["program"], given["least_futures"], given["code"]
    package.need(isinstance(program, str) and program, "program must be a name")
    package.need(type(least) is int and least > 0, "least_futures must be a whole number above 0")
    package.need(isinstance(given["checks"], list) and all(one in ALL for one in given["checks"]),
                 f"checks can be: {', '.join(ALL)}")
    package.need(isinstance(code, list) and code and all(isinstance(one, str) and one for one in code),
                 "code must name what is released, at least one path")
    return Policy(program, fraction(given["most_failed"]), least, tuple(given["checks"]), tuple(code),
                  package.sha256(data))


def doubts(report: Report, policy: Policy, code: dict[str, str]) -> list[str]:
    """Why this package says nothing about what is to be released. Empty when it does."""
    found = [f"{name}: {one['why']}" for name, one in report.checks.items() if one["state"] == "failed"]
    found += [f"{name} was not checked: {report.checks[name]['why']}" for name in ALWAYS
              if report.checks[name]["state"] == "not done"]
    if found:
        return found
    program, tested = report.manifest["run"]["program"], report.manifest["code"] or {}
    if program != policy.program:
        found.append(f"this is a run of {program!r}, and the policy is for {policy.program!r}")
    kind = report.manifest.get("origin", {}).get("kind", "live")    # format 1 was only used for real machines
    if kind != "live":
        found.append(f"the futures are {kind}, and did not run live")
    if not tested:
        found.append("the run did not note which code it tested")
    else:
        found += [f"{path} is not the one that was tested" for path in policy.code if tested.get(path) != code[path]]
    return found


def gaps(report: Report, policy: Policy, expected: str | None) -> list[str]:
    """What is missing for a PASS, when not too many futures failed."""
    low, high = bounds(report)
    ended = futures(report)
    found = [f"{name} is needed, and was not done: {report.checks[name]['why']}" for name in policy.checks
             if report.checks[name]["state"] != "passed"]
    if report.checks["repeated"]["state"] == "varies":
        found.append(f"repeated: {report.checks['repeated']['why']}")
    if not expected:
        found.append("no id was given, so a changed package would not be seen")
    if not report.manifest["run"]["ended_well"]:
        found.append("the run did not end well")
    if high > policy.most_failed:
        found.append(f"up to {float(high):.4%} may fail, because {float(high - low):.4%} is not known")
    if ended["failed"] + ended["passed"] < policy.least_futures:
        found.append(f"{ended['failed'] + ended['passed']} futures have a result, {policy.least_futures} are needed")
    return found


def decide(folder: Path, policy: Policy, expected: str | None, code: dict[str, str],
           commit: str | None = None, program: list[str] | None = None) -> Decision:
    """Checks the package and decides.

    `code` is Git's id of each path of the policy in `commit`, which is to be released.
    With `program`, every future must also end the same when it runs again."""
    report = check(folder, expected, program)
    if program:
        policy = replace(policy, checks=(*policy.checks, "repeated"))
    decision, reasons = _judged(report, policy, expected, code)
    return Decision(decision, reasons, report, policy.id, commit)


def _judged(report: Report, policy: Policy, expected: str | None, code: dict[str, str]) -> tuple[str, list[str]]:
    """The decision and its reasons. The header of this file explains the order."""
    if found := doubts(report, policy, code):
        return REVIEW, found
    low, _ = bounds(report)     # only what surely failed can block
    ended = futures(report)
    if low > policy.most_failed:
        count = ended["failed"] + ended["passed"]
        return BLOCK, [f"{ended['failed']} of {count} futures failed, a share of {low}. "
                       f"The policy allows {policy.most_failed}"]
    if found := gaps(report, policy, expected):
        return REVIEW, found
    return PASS, [f"all {ended['passed']} futures passed" if not ended["failed"] else
                  f"{ended['failed']} futures failed, which the policy allows"]
