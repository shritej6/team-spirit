#!/usr/bin/env python3
"""Breaks one rule of the change at a time in a checkout of Virtax with our patches, and checks
that the test with two workers, one of which dies, sees it. A fault that does not compile counts
for nothing, and neither does a test that is red without any fault.
usage: lost-worker-faults.py VIRTAX_CHECKOUT"""
import re
import subprocess
import sys
from pathlib import Path

WORK = "worker/bin/src/work/change.rs"
SAFE = "cluster/src/apply/change/safe.rs"

# name, test that must fail, [(file, rule, its broken form)]
FAULTS = [
    ("machines run without a ticket", "a_slow_worker_whose_machines_were_taken_never_lets_them_run",
     [(WORK, "            Next::Ask\n", "            Next::Resume\n"),
      (WORK, "self.next_of(now) == Next::Resume {", "self.next_of(now) != Next::GiveUp {")]),
    ("every machine is called safe", "a_worker_lost_in_the_hold_gives_the_change_up",
     [(SAFE, "pub fn safe(state: &State, machine: &str) -> Result<(), Unsafe> {",
       "pub fn safe(state: &State, machine: &str) -> Result<(), Unsafe> {\n"
       "    if !machine.is_empty() {\n        return Ok(());\n    }")]),
    ("a save that died with its server counts as saved", "a_worker_lost_in_the_hold_gives_the_change_up",
     [("worker/bin/src/work.rs", "let gone = self.lost_before_saved(state, &own)?;",
       "let gone = self.lost_before_saved(state, &own)? && own.is_empty();")]),
]


def test(checkout: Path, word: str) -> str:
    """passed, failed, or what went wrong before any test ran"""
    done = subprocess.run(
        ["cargo", "test", "--locked", "-p", "virtax-worker", "--", word],
        cwd=checkout, capture_output=True, text=True, timeout=1800)
    results = re.findall(r"test result: \w+\. (\d+) passed; (\d+) failed", done.stdout)
    if not any(int(passed) + int(failed) for passed, failed in results):
        return "no test ran:\n" + done.stderr[-3000:]
    return "failed" if any(int(failed) for _, failed in results) else "passed"


def plant(checkout: Path, changes: list[tuple[str, str, str]]) -> dict[Path, str]:
    """Writes the broken rules. Returns the files as they were."""
    before: dict[Path, str] = {}
    for name, rule, broken in changes:
        path = checkout / name
        text = path.read_text()
        if text.count(rule) != 1:
            raise SystemExit(f"{name} has this {text.count(rule)} times, not once:\n{rule}")
        before.setdefault(path, text)
        path.write_text(text.replace(rule, broken))
    return before


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    checkout, missed = Path(sys.argv[1]).expanduser(), 0
    for name, word, changes in FAULTS:
        sound = test(checkout, word)
        before = plant(checkout, changes)
        try:
            broken = test(checkout, word)
        finally:
            for path, text in before.items():
                path.write_text(text)
        found = sound == "passed" and broken == "failed"
        missed += not found
        print(f"{'FOUND ' if found else 'MISSED'} {name} ({word})", flush=True)
        if not found:
            print(f"  without the fault: {sound}\n  with it: {broken}", flush=True)
    print(f"{len(FAULTS) - missed} of {len(FAULTS)} planted faults found")
    sys.exit(missed != 0)


if __name__ == "__main__":
    main()
