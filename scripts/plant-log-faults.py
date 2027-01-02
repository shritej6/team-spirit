#!/usr/bin/env python3
"""Takes each safety check out of the log's code, one at a time, and asks that the tests see it.

usage: plant-log-faults.py VIRTAX_CHECKOUT [NAME...]
The checkout has the patches of virtax/change applied. Each fault is put in, the tests of
the change are run, and the file is put back. A fault that no test sees, or that does not
compile, ends this with 1.
"""
import pathlib
import re
import subprocess
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Fault:
    name: str
    file: str
    old: str
    new: str


FAULTS = (
    Fault("one-safe-machine-decides", "settle",
          "change.members.iter().all(|member| {\n        let copy",
          "change.members.iter().any(|member| {\n        let copy"),
    Fault("one-machine-at-a-time", "settle",
          "for member in &change.members {\n        swap(",
          "for member in change.members.iter().take(1) {\n        swap("),
    Fault("let-go-not-asked", "safe",
          "if known.open.is_some() || known.held.is_some() || not_let_go(state, disk).is_some() {",
          "if false {"),
    Fault("memory-not-asked", "safe", "memory_safe(state, machine, placed.from.as_deref())?;", ""),
    Fault("run-before-safe", "settle",
          " && !before && safe(state, &member.machine).is_ok() {", " && !before {"),
    Fault("left-behind-in-closing", "settle", ".filter(|_| closing)", ".filter(|_| false)"),
    Fault("left-behind-at-commit", "commit",
          "if let Some(address) = missing(state, change) {",
          "if let Some(address) = missing(state, change).filter(|_| false) {"),
    Fault("failed-hold-stays-off", "settle", "if stopped && machine.ended.is_none() && !before {", "if false {"),
    Fault("lost-copy-goes-on", "settle", "if undecided {", "if undecided && false {"),
    Fault("lost-server-blocks-end", "end", "(given_up && rest_is_lost(state, &end.id, &members))", "false"),
    Fault("machine-forgotten-at-end", "end",
          "if its(state, &end.id, &member.machine).is_some_and(runs) {", "if true {"),
    Fault("open-before-safe", "begin", "change.set_state(ChangeState::Holding);", ""),
    Fault("no-reason-kept", "abort", '"" => NO_REASON,', '"" => "",'),
    Fault("reason-lost-at-end", "end", "change.ended = true;",
          "change.ended = true;\n        change.why = String::new();"),
    Fault("reason-on-a-commit", "settle", "change.set_state(ChangeState::Committed);",
          'change.set_state(ChangeState::Committed);\n        change.why = String::from("x");'),
    Fault("membership-not-asked", "commit",
          "change.state() != ChangeState::Aborted && change.membership != commit.membership", "false"),
    Fault("number-of-a-network", "begin", "let taken = taken_scopes(state);",
          "let taken = BTreeSet::<u32>::new();"),
    Fault("locked-to-the-end", "settle", "if its(state, id, machine).is_some_and(runs) {", "if false {"),
    Fault("machine-of-another-change", "settle",
          ".filter(|machine| machine.change.as_deref() == Some(id))", ""),
    Fault("abort-after-the-decision", "abort",
          "ChangeState::Holding | ChangeState::Open | ChangeState::Closing => {",
          "ChangeState::Holding | ChangeState::Open | ChangeState::Closing | ChangeState::Committed => {"),
    Fault("held-before-safe", "copy", "if let Err(why) = safe(state, &copy.machine) {",
          "if let Err(why) = safe(state, &copy.machine).or(Ok::<(), super::Unsafe>(())) {"),
    Fault("no-room-kept", "room", "(rests(machine) && copy.is_none_or(rests))", "false"),
    Fault("room-counted-twice", "room", "(rests(machine) && copy.is_none_or(rests))", "true"),
    Fault("full-pool-not-asked", "begin", "super::room::in_the_pool(state, id, machine)?;", ""),
)


def tests(checkout: pathlib.Path) -> tuple[str, list[str]]:
    """What the tests came to: passed, seen (with the tests that failed) or broken."""
    ran = subprocess.run(
        ["cargo", "test", "--locked", "-p", "virtax-cluster", "--lib", "apply::change::"],
        cwd=checkout, capture_output=True, text=True, timeout=1800, check=False)
    if ran.returncode == 0:
        count = re.search(r"test result: ok\. (\d+) passed", ran.stdout)
        if not count or count.group(1) == "0":
            return "broken", ["no test ran"]
        return "passed", [count.group(1)]
    failed = sorted(set(re.findall(r"^test (\S+) \.\.\. FAILED", ran.stdout, re.M)))
    return ("seen", failed) if failed else ("broken", ran.stderr.splitlines()[-15:])


def plant(checkout: pathlib.Path, fault: Fault) -> bool:
    path = checkout / f"cluster/src/apply/change/{fault.file}.rs"
    right = path.read_text()
    if right.count(fault.old) != 1:
        print(f"{fault.name}: its place is not there once in {path.name}")
        return False
    path.write_text(right.replace(fault.old, fault.new))
    try:
        came_to, lines = tests(checkout)
    finally:
        path.write_text(right)
    names = ", ".join(line.rsplit("::", 1)[-1] for line in lines)
    print(f"{fault.name}: {came_to}: {names}", flush=True)
    return came_to == "seen"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    checkout = pathlib.Path(sys.argv[1]).resolve()
    chosen = [fault for fault in FAULTS if not sys.argv[2:] or fault.name in sys.argv[2:]]
    came_to, lines = tests(checkout)
    if came_to != "passed":
        print(f"without a fault the tests are {came_to}:", *lines, sep="\n")
        return 1
    print(f"without a fault: {lines[0]} tests passed")
    seen = [plant(checkout, fault) for fault in chosen]
    print(f"{sum(seen)} of {len(seen)} planted faults were seen")
    return 0 if all(seen) else 1


if __name__ == "__main__":
    sys.exit(main())
