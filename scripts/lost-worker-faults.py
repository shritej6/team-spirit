#!/usr/bin/env python3
"""Breaks one rule of the change at a time in a checkout of Virtax with our patches, and checks
that the test with two workers, one of which dies, sees it. A fault that does not compile counts
for nothing, and neither does a test that is red without any fault.
usage: lost-worker-faults.py VIRTAX_CHECKOUT [PART/PARTS]

With 2/4 it does the second of four equal parts, so that several machines can share the work."""
import re
import subprocess
import sys
from pathlib import Path

WORK = "worker/bin/src/work/change.rs"
RUN = "worker/bin/src/work.rs"
GATE = "        if self.parts.cluster.follows_now() {\n            let now = self.parts.cluster.state();\n"
TOLD = "unwritten.contains(layer) && !self.told_whole(layer)"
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
     [(RUN, "if self.lost_before_saved(&now, &own, &unwritten)? {",
       "if self.lost_before_saved(&now, &own, &unwritten)? && own.is_empty() {")]),
    ("a state that died with its server is waited for", "a_worker_lost_before_the_state_is_kept",
     [(RUN, "if !memory && !self.lacks_state(name, point, unwritten) {", "if !memory {")]),
    ("a late view may say that memory is lost", "a_worker_that_sees_the_log_late_throws",
     [(RUN, GATE, GATE.replace("self.parts.cluster.follows_now()", "true"))]),
    ("a second point is taken from a late view", "a_worker_that_sees_the_log_late_takes_no_second_point",
     [(RUN, GATE, GATE.replace("self.parts.cluster.follows_now()", "true"))]),
    ("a point cut in the middle is not finished", "a_point_cut_in_the_middle_is_finished",
     [(RUN, "                self.save(&taken);\n                taken\n", "                taken\n")]),
    ("memory is lost before the storage server is heard", "a_storage_server_that_is_heard_late",
     [(RUN, TOLD, "layer == layer")]),
    ("memory called whole counts as lost until the log has the word", "a_layer_called_whole_is_not_lost",
     [(RUN, TOLD, "unwritten.contains(layer)")]),
    ("a vmm that goes is an ordinary stop", "a_vmm_that_goes_after_it_was_found",
     [(RUN, "if self.went_hibernating(id, wanted) {", "if self.went_hibernating(id, wanted) && false {")]),
    ("a hibernation is called off without a vmm", "a_hibernation_whose_vmm_is_gone_is_not_called_off",
     [(RUN, "        if !self.has_a_vmm() {", "        if !self.has_a_vmm() && false {")]),
    ("a held machine goes on a word that is not agreed", "a_machine_is_held_until_its_memory_is_agreed",
     [(RUN, "self.whole(&layers) && kept(heard) && self.agreed_there(id)", "self.whole(&layers) && kept(heard)")]),
    ("a machine without a vmm goes on a word that is not agreed", "a_machine_without_a_vmm_is_kept_until",
     [(RUN, "let agreed = self.parts.cluster.agreed();\n        any_is_there(",
       "let agreed = self.parts.cluster.state();\n        any_is_there(")]),
    ("a lost memory is said with the word of a machine that runs on", "a_vmm_that_goes_with_its_memory",
     [(RUN, "            Some(_) => crate::state::Doing::Run,", "            Some(_) => crate::state::Doing::Hibernation,")]),
    ("a wait counts as a failed try", "a_view_that_comes_very_late",
     [(RUN, "before the save was whole.\n        let Some(now) = self.cluster_of_now(id).await else {\n            return Ok(Left::Waits);",
       "before the save was whole.\n        let Some(now) = self.cluster_of_now(id).await else {\n            bail!(\"it waits\");")]),
    ("memory that the host still has counts as lost", "a_worker_whose_program_alone_dies",
     [(RUN, "if !is_whole(now, layer) && !self.parts.memory.knows(layer)? {", "if !is_whole(now, layer) {")]),
    ("a machine without its memory is called hibernated", "a_worker_lost_in_the_hold_gives_the_change_up",
     [(RUN, "point.kept_in_pool && whole(point))", "point.kept_in_pool && (true || whole(point)))")]),
    ("a worker speaks of a machine that runs elsewhere", "a_worker_that_is_back_stops_no_machine_that_runs_elsewhere",
     [(RUN, "return here.then_some(now);", "return (here || true).then_some(now);")]),
    ("hibernated is said while the save goes on", "a_save_that_died_with_its_storage_server_is_ordered_again",
     [(RUN, "point.kept_in_pool && whole(point))", "point.kept_in_pool && (true || whole(point)))")]),
    ("a dead save is not ordered again", "a_save_that_died_with_its_storage_server_is_ordered_again",
     [(RUN, "        self.save_what_is_here(&now, &own)?;\n", "")]),
]


def test(checkout: Path, word: str) -> str:
    """passed, failed, or what went wrong before any test ran"""
    done = subprocess.run(
        ["cargo", "test", "--locked", "-p", "virtax-worker", "--bin", "virtax-worker", "--", word],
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
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    checkout, missed = Path(sys.argv[1]).expanduser(), 0
    part, parts = map(int, (sys.argv[2] if len(sys.argv) == 3 else "1/1").split("/"))
    faults = FAULTS[part - 1::parts]
    sound = {word: test(checkout, word) for _, word, _ in faults}
    for name, word, changes in faults:
        before = plant(checkout, changes)
        try:
            broken = test(checkout, word)
        finally:
            for path, text in before.items():
                path.write_text(text)
        found = sound[word] == "passed" and broken == "failed"
        missed += not found
        print(f"{'FOUND ' if found else 'MISSED'} {name} ({word})", flush=True)
        if not found:
            print(f"  without the fault: {sound[word]}\n  with it: {broken}", flush=True)
    print(f"{len(faults) - missed} of {len(faults)} planted faults found")
    sys.exit(missed != 0)


if __name__ == "__main__":
    main()
