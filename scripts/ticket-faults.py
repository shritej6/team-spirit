#!/usr/bin/env python3
"""Breaks one rule of the ticket at a time in a checkout of Virtax with our patches, and checks
that a test sees it. A fault that does not compile counts for nothing, and neither does a test
that is red without any fault.
usage: ticket-faults.py VIRTAX_CHECKOUT log|worker|control"""
import re
import subprocess
import sys
from pathlib import Path

OPEN = "cluster/src/apply/change/open.rs"
TAKE = "cluster/src/apply/change/takeover.rs"
STEPS = "cluster/src/apply/change/steps.rs"
WORK = "worker/bin/src/work/change.rs"
KEPT = "worker/bin/src/hibernated.rs"
WATCH = "control/bin/src/change_watch.rs"

# name, test that must fail, [(file, rule, its broken form)]
LOG = [
    ("the ticket is given again to any token", "the_same_token_is_answered_again",
     [(OPEN, "*by == open.on && opening.token.as_deref() == Some(open.token.as_str())", "*by == open.on")]),
    ("the ticket does not look at the turn", "a_ticket_asked_before_the_takeover_is_refused",
     [(OPEN, "if open.turn != turn {", "if open.turn > turn {")]),
    ("a phase counts before the ticket", "no_word_of_a_phase_counts_before_the_ticket",
     [(OPEN, "Some(given) if !given || to == Phase::Hibernated", "Some(_) if to == Phase::Hibernated")]),
    ("a machine told to stop waits for ever", "a_machine_told_to_stop_before_its_ticket",
     [(OPEN, "Some(false) if to == Phase::Stopped && wanted_stopped(state, &machine) => {}", "Some(false) if to == Phase::Stopped && !wanted_stopped(state, &machine) => {}")]),
    ("the saved state is kept after the first run", "the_first_phase_after_the_ticket_uses",
     [(OPEN, "        machine.opening = None;\n        machine.from = None;", "        machine.opening = None;")]),
    ("a takeover after the ticket", "a_machine_with_its_ticket_is_not_taken_over",
     [(TAKE, "if let Some(by) = &opening.by {", "if let Some(by) = opening.by.as_ref().filter(|_| false) {")]),
    ("a takeover of a machine that was not released", "a_machine_that_was_not_released_is_not_taken_over",
     [(OPEN, "_ => Err(not_yours(machine, \"it waits for no ticket of this change\")),",
       "_ => Ok((placed, Box::leak(Box::default()))),")]),
    ("a takeover of a state that is not in the pool", "a_machine_whose_saved_state_is_not_in_the_pool",
     [(TAKE, "is_some_and(|saved| saved.kept)", "is_some()")]),
    ("a takeover drops a live layer with data", "a_live_layer_that_holds_data_is_never_dropped",
     [(TAKE, "if places != state", "if places < state")]),
    ("a takeover opens the machine", "a_takeover_writes_no_reason_and_opens_nothing",
     [(TAKE, "member.takeovers += 1;", "member.takeovers += 1;\n                member.opened = Some(to.clone());")]),
    ("a change given up never tells its end", "a_change_given_up_tells_its_end_too",
     [(STEPS, "change.ended && out_of", "at == ChangeState::Done && out_of")]),
    ("a step has another text", "each_step_has_its_exact_line",
     [(STEPS, "change step={step} id={id}", "change step={step} change={id}")]),
]
WORKER = [
    ("a copy's run is judged by the view that its pass began with", "a_copy_whose_run_is_agreed_and_unseen",
     [("worker/bin/src/work/change/ran.rs", "if !self.has_run(id, now)? {", "if !self.has_run(id, wanted)? {")]),
    ("a copy's run is judged before this worker follows the cluster", "a_copy_whose_run_is_agreed_and_unseen",
     [("worker/bin/src/work/change/ran.rs", "if !self.follows_by_now(id).await {", "if self.stopping.is_cancelled() {")]),
    ("that a copy runs is not kept before it runs", "a_copy_whose_run_was_never_told",
     [("worker/bin/src/work.rs", "self.keep_ran(id, wanted)?;\n            let vmm_start_at", "let vmm_start_at")]),
    ("a machine let run is left after some failures", "a_machine_let_run_is_tried_again_however_often",
     [("worker/bin/src/work.rs", "self.tries >= TRIES && wanted.change.is_none();", "self.tries >= TRIES;")]),
    ("only a machine that waits for its ticket is tried again", "a_copy_whose_disks_are_not_let_go",
     [("worker/bin/src/work.rs", "self.tries >= TRIES && wanted.change.is_none();", "self.tries >= TRIES && !change::waits(wanted);")]),
    ("a start cut after the decision is not mended", "a_start_cut_after_the_decision",
     [("worker/bin/src/work.rs", "self.give_up_regions_unrecorded(id, &mut removed).await?;", "")]),
    ("a region that a cut start left is not looked for", "a_start_cut_before_its_record_gives_up",
     [("worker/bin/src/work.rs", "            its && !named.contains(&listed.name)\n", "            its && !named.contains(&listed.name) && listed.memory.is_none()\n")]),
    ("a region in no memory is not looked for", "a_start_cut_before_its_region_is_mapped",
     [("worker/bin/src/work.rs", "None => made_for(&listed.own) == Some(id.0.as_str()),", "None => false,")]),
    ("a region of another machine is given up", "a_start_cut_before_its_record_gives_up",
     [("worker/bin/src/work.rs", "Some(of) => *of == memory,", "Some(_) => true,")]),
    ("resume before the ticket", "a_ticket_that_this_worker_has_not_seen_lets_nothing_run",
     [(WORK, "            Next::Ask\n", "            Next::Resume\n"),
      (WORK, "        bail!(\"the change it is part of has not given", "        return Ok(());\n        #[allow(unreachable_code)]\n        bail!(\"the change it is part of has not given")]),
    ("another vmm's ticket is taken for one's own", "only_the_vmm_that_the_ticket_names_is_let_run",
     [(WORK, "ticket.by == *node && ticket.token == vmm.token", "ticket.by == *node")]),
    ("a vmm of an earlier turn asks", "a_vmm_of_an_earlier_turn_is_given_up_without_asking",
     [(WORK, "vmm.turn == Some(opening.turn)", "vmm.turn.is_some()")]),
    ("the saved state is taken again after a ticket", "a_vmm_lost_after_its_ticket_is_followed_by",
     [("worker/bin/src/real.rs", "        .is_some_and(|opening| opening.by.is_some());", "        .is_some_and(|_| false);")]),
    ("opened is told before the resume", "opened_is_told_only_after_the_vmm_ran",
     [(WORK, "self.shared.changes.write(Step::Ticket, now, id);",
       "self.shared.changes.write(Step::Ticket, now, id);\n        self.shared.changes.write(Step::Opened, now, id);")]),
    ("a copy that ran is started again", "a_copy_whose_run_is_agreed_and_unseen",
     [("worker/bin/src/work/change/ran.rs", "if !self.has_run(id, now)? {", "if !self.has_run(id, now)? || up(now.phase) {")]),
    ("a worker that does not follow goes on", "a_worker_that_does_not_follow",
     [(WORK, "            if !self.parts.cluster.follows_now() {\n                // What", "            if false {\n                // What"),
      (WORK, "if here && self.parts.cluster.follows_now() && self.next_of", "if here && self.next_of")]),
    ("connections of another card are put back", "after_a_change_the_public_flows_go_on",
     [(KEPT, "Some(outside.card_of) == card", "card.is_some()")]),
    ("the public connections are not put back", "after_a_change_the_public_flows_go_on",
     [(KEPT, "    let here = with_connections(&without_connections(state), &connections, at)?;",
       "    connections.public.clear();\n    let here = with_connections(&without_connections(state), &connections, at)?;")]),
]
CONTROL = [
    ("silence from before this leader led counts", "silence_counts_from_when_this_leader_began",
     [(WATCH, ".unwrap_or(since).max(since);", ".unwrap_or(since);")]),
    ("a worker that only was slow to settle loses its machines", "a_worker_that_gives_any_answer_keeps",
     [(WATCH, "(heard == Heard::Silent).then_some(worker)", "(heard != Heard::Said(false)).then_some(worker)")]),
    ("a machine that is told to stop is taken", "a_machine_that_is_wanted_stopped_is_not_taken",
     [(WATCH, "ticket == Some(false) && machine.wanted() == Phase::Running", "ticket == Some(false)")]),
    ("a machine with its ticket is taken", "a_machine_with_its_ticket_is_left_alone",
     [(WATCH, "ticket == Some(false) && machine", "ticket.is_some() && machine")]),
]
PARTS = {
    "log": ("virtax-cluster", ["--lib"], LOG),
    "worker": ("virtax-worker", [], WORKER),
    "control": ("virtax-control", [], CONTROL),
}


def test(checkout: Path, package: str, where: list[str], word: str) -> str:
    """passed, failed, or what went wrong before any test ran"""
    done = subprocess.run(
        ["cargo", "test", "--locked", "-p", package, *where, "--", word],
        cwd=checkout, capture_output=True, text=True, timeout=1800)
    results = re.findall(r"test result: (\w+)\. (\d+) passed; (\d+) failed", done.stdout)
    ran = sum(int(passed) + int(failed) for _, passed, failed in results)
    if ran == 0:
        return "no test ran:\n" + done.stderr[-3000:]
    return "failed" if any(int(failed) for _, _, failed in results) else "passed"


def plant(checkout: Path, changes: list[tuple[str, str, str]]) -> dict[Path, str]:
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
    if len(sys.argv) != 3 or sys.argv[2] not in PARTS:
        raise SystemExit(__doc__)
    checkout = Path(sys.argv[1]).expanduser()
    package, where, faults = PARTS[sys.argv[2]]
    missed = 0
    sound_of = {word: test(checkout, package, where, word) for _, word, _ in faults}
    for name, word, changes in faults:
        sound = sound_of[word]
        before = plant(checkout, changes)
        try:
            broken = test(checkout, package, where, word)
        finally:
            for path, text in before.items():
                path.write_text(text)
        found = sound == "passed" and broken == "failed"
        missed += not found
        print(f"{'FOUND ' if found else 'MISSED'} {name} ({word})", flush=True)
        if not found:
            print(f"  without the fault: {sound}\n  with it: {broken}", flush=True)
    print(f"{len(faults) - missed} of {len(faults)} planted faults found")
    sys.exit(missed != 0)


main()
