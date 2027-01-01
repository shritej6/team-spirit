"""How far a package was checked, in one word. docs/INTERFACES.md, section 6."""
from __future__ import annotations

STRUCTURE, ARITHMETIC = "structure", "arithmetic"
REPLAYED, REPRODUCED = "application replayed", "machine reproduced"
INCONSISTENT, NOT_SUPPORTED = "inconsistent", "not supported"
# Lowest first. No check gives the last one yet, so nobody can claim it.
LADDER = (STRUCTURE, ARITHMETIC, REPLAYED, REPRODUCED)
WHOLE = ("manifest", "files", "records", "private")


def reached(checks: dict[str, dict[str, str]]) -> str:
    """The highest level whose checks, and all those below it, passed."""
    states = {name: check["state"] for name, check in checks.items()}
    if any(states.get(name) != "passed" for name in WHOLE) or "failed" in states.values():
        return INCONSISTENT
    if states.get("totals") != "passed":
        return STRUCTURE
    if states.get("repeated") == "passed":
        return REPLAYED
    return ARITHMETIC


def claimed(said: dict[str, dict[str, str]]) -> str:
    """The level that fits the checks a manifest lists. Who reads it did the first two."""
    return reached(said | {"manifest": {"state": "passed"}, "files": {"state": "passed"}})
