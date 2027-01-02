"""How far a package was checked, in one word. docs/INTERFACES.md, section 6.

structure: the package is whole, and its records fit together.
arithmetic: also, the totals are right when they are calculated again.
application replayed: also, every future with a result ended the same without Virtax.
machine reproduced: the same in new Virtax machines.
inconsistent: something is missing, was changed, or contradicts itself.
not supported: a format that this version does not know.
"""
from __future__ import annotations

STRUCTURE, ARITHMETIC = "structure", "arithmetic"
REPLAYED, REPRODUCED = "application replayed", "machine reproduced"
INCONSISTENT, NOT_SUPPORTED = "inconsistent", "not supported"
# Lowest first. No check gives the last one yet, so a package that claims it is refused.
LADDER = (STRUCTURE, ARITHMETIC, REPLAYED, REPRODUCED)
# Without these four, the package shows nothing at all.
WHOLE = ("manifest", "files", "records", "private")


def reached(checks: dict[str, dict[str, str]]) -> str:
    """The highest level whose checks passed. One failed check is enough for `inconsistent`."""
    states = {name: check["state"] for name, check in checks.items()}
    if any(states.get(name) != "passed" for name in WHOLE) or "failed" in states.values():
        return INCONSISTENT
    if states.get("totals") != "passed":
        return STRUCTURE
    if states.get("repeated") == "passed":
        return REPLAYED
    return ARITHMETIC


def claimed(said: dict[str, dict[str, str]]) -> str:
    """The level that fits the checks a manifest lists.

    A manifest does not list `manifest` and `files`: whoever reads the package does those two."""
    return reached(said | {"manifest": {"state": "passed"}, "files": {"state": "passed"}})
