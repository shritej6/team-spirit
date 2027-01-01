"""The answer, and its JSON. It needs nothing else of ours, so that even a broken
checker leads to a REVIEW."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from evidence.checks import Report

PASS, BLOCK, REVIEW = "PASS", "BLOCK", "REVIEW"
EXIT = {PASS: 0, BLOCK: 1, REVIEW: 2}
MEANS = {
    PASS: "In the futures that were tried, no more failed than the policy allows. "
          "This does not mean that the software is safe in production.",
    BLOCK: "In the futures that were tried, more failed than the policy allows.",
    REVIEW: "The evidence does not settle it, so a person must look. This is not a yes."}
EMPTY = {"id": None, "program": None, "futures": None, "failure_rate_between": None, "checks": {},
         "level": None, "level_said": None, "checks_passed": [], "checks_failed": [], "checks_missing": []}


@dataclass(frozen=True)
class Decision:
    decision: str
    reasons: list[str]
    report: Report | None = None
    policy: str | None = None       # SHA-256 of its file
    commit: str | None = None       # the one to be released

    def shown(self) -> dict[str, object]:
        """The JSON object of the agreed format."""
        shown = {"decision": self.decision, "reasons": self.reasons, "means": MEANS[self.decision],
                 "policy": self.policy, "commit": self.commit} | EMPTY
        if self.report is None:
            return shown
        checks = self.report.checks
        shown |= {"id": self.report.id, "checks": checks, "level": self.report.level,
                  "level_said": self.report.level_said,
                  "checks_passed": _with(checks, "passed"), "checks_failed": _with(checks, "failed", "varies"),
                  "checks_missing": _with(checks, "not done")}
        if self.report.manifest:
            shown["program"] = self.report.manifest["run"]["program"]
        if self.report.result:
            low, high = bounds(self.report)
            shown |= {"futures": futures(self.report), "failure_rate_between": [str(low), str(high)]}
        return shown


def _with(checks: dict[str, dict[str, str]], *states: str) -> list[str]:
    return [name for name, one in checks.items() if one["state"] in states]


def bounds(report: Report) -> tuple[Fraction, Fraction]:
    return report.result.failed, report.result.failed + report.result.unknown


def futures(report: Report) -> dict[str, int]:
    """How many futures ended each way. One that was split has gone on as others."""
    split = {world.parent for world in report.worlds.values()}
    states = Counter(world.state for world in report.worlds.values() if world.name not in split)
    return {"failed": states["failed"], "passed": states["passed"],
            "unknown": states.total() - states["failed"] - states["passed"]}
