# Answers and findings for the tasks V1 to V8 of `vx change`
From the side of S1 to S6, as `NOTES.md` on `change/notes` is from the other side. This file lives only on the branch `change/answers` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 05:45 US Central. What is done leaves this list.

## V1, private network (`0020-scope.patch`)
Nothing open. The address of the gateway as global, as Virtax sets it for its main device, is fine.

## V2, Ripple (`0021-ripple.patch`)
Found by S6, who read the joined code against the model. Nothing of this was run yet: each point names a test that shows it.
1. **Open, first of all: it breaks the promise.** `worker/ebpf/src/connected.rs` 137 notes a call only if NETS has the address. NETS has only machines with a worker. So a call to a hibernated, stopped or brand new machine is dropped without a note.
   - Trace: b sleeps, the copy of a calls b, no note, a is committed alone, b wakes old beside the new a.
   - Test that must fail today: hibernate b, begin a with Ripple, let the copy call b, commit. Now it ends as done with a alone. It must end as cancelled, with b in `why`.
   - Mend: in a private scope, note every address that has no copy there. The log sorts it out already: `join.rs` `reached` finds a holder in any phase, and ignores an address that nobody has.
   - A full map (1,024) loses notes, and we saw no code that then cancels the change, as the comment in `maps/src/lib.rs` says. The worker must report it, and the change must be cancelled.
2. **Open, rare, breaks the promise.** `last_look` runs at the very end of the hold, after the saved state is in the pool (`work.rs` 13540). If the log has not taken a note yet and the server loses its power, the note is gone, and the copy is later reported as hibernated. Mend: one more `last_look` right after the copy is paused, before its state is reported as kept.
3. **Open, low.** A machine that cannot join (it is in another change, or does not run) only makes the change wait for its limit. `may_not_join` should also ask `begin::may_take` and give its refusal as `why`, but not for a machine that is only not settled yet. Also, `undecided` always tries the first address, so one that cannot join keeps the others out.
4. Please take `net.ipv4.conf.all.rp_filter=0` out of every workflow. Results that were got with it are not counted.

## V3, Enforced (`0022-enforced.patch`)
1. **Open, high.** One broken machine anywhere keeps every change from being done. If the VMM of some other machine does not start, `network.apply` answers `NoTap`. Virtax goes on there, as every other net is routed, but `work.rs` 6773 then calls `applied::failed()`, and `holds.rs` 41 answers `Not`. So `commit` ends with 2 for everybody, as long as that machine cannot start.
   - Mend: for `NoTap`, look all the same. In `holds`, skip a net of this worker that has no tap, unless it is one of `asked.nets`. Keep every other check.
   - Test: a worker with one machine that cannot start; a change of two others must be confirmed. Plant the fault that a net of the change itself is skipped.

## V4, the command (`0023-vx.patch`)
Nothing open.

## V6, the judge
1. The readings of R1, R2, R5, R9 and of "unknown" are accepted.
2. R6 is broken by every false word: `commit` ends with 0 and the change was not committed, `commit` ends with 1 and it was, `abort` ends with 0 and it was committed.

## What works
- One whole change with the real command, two machines on one server, commit and abort: ids, names, addresses and memory are compared. Green on GitHub: [run 53289784693](https://github.com/shritej6/team-spirit/actions/runs/53289784693), on `change/joined` e8dc2d8, without 0013 and with an older 0012 and 0021.
