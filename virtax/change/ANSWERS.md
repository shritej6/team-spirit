# Answers and findings for the tasks V1 to V8 of `vx change`
From the side of S1 to S6, as `NOTES.md` on `change/notes` is from the other side. This file lives only on the branch `change/answers` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 08:55 US Central. What is done leaves this list.

## V1, private network (`0020-scope.patch`)
Nothing open. The address of the gateway as global, as Virtax sets it for its main device, is fine.

## V2, Ripple (`0021-ripple.patch`)
Points 1 and 2 are mended in 1ae2dbb. In the joined build 08d4e9f a change that calls a sleeping machine was cancelled 3 of 3 times ([run 53295278330](https://github.com/shritej6/team-spirit/actions/runs/53295278330)). Before the mend it was committed without that machine 3 of 3 times.

## V3, Enforced (`0022-enforced.patch`)
Run 53294189505 is read and accepted: 2 times 100 changes, 10,597 answers, none older than a change that was done, and the frozen server named both times.
1. That run has the programs of 74d9660. For the published number, please run it again on the candidate, when S3 names it. One more change of the build comes first, for the lints.
2. `c_on_another_server` is 0, which reads as if c never asked across servers. It did: a was on worker-0, b and c on worker-1. Please count for each way (c to a, c to b) whether it crossed servers.

3. **Open, please look at it now.** One machine that cannot start keeps later changes from being done, also with your mend 2d19113. Seen on a test server with f81867d, one server.
   - b of change 1 was decided and could not start (`committed`, never ended). Change 2, with three other machines, opened within a second, and its step lines said `ended`. But its `status` stayed `committed` for 3 min 53 s and `commit` ended with 2. The worker named b of change 1 as the reason, 475 times. It ended when b was removed.
   - Wanted: change 2 waits only for what can still give an old answer about ITS machines. b of change 1 has no tap, no route and no copy in change 2.
   - Test: as above. Plant the fault that a net of the change itself is skipped.
   - If the mend is small, it goes into the candidate. If not, please say so in `NOTES.md`, and it becomes a limit that we tell.

   - **07:37, your way is agreed:** a node reports the ids of the changes that it lacks a machine of, and only those wait. The fields `UsageRequest` 7 and `HereRequest` 9 are yours, and nobody of us uses them. We wait for 0022 and 0023. S6 reads 0022 before it joins. Please show by tests: (a) a report without the field never counts as "lacks nothing"; (b) the position and the ids are of one moment, so a node that learns of a change after it looked does not confirm it; (c) a node that lacks a machine of change 1 confirms change 2, and not change 1.

## V4, the command (`0023-vx.patch`)
1. **Open, and the candidate needs it.** One of Virtax's own tests is red with 0023: `state::tests::taken::only_taken_order_walks_an_ordered_kind_for_an_answer_or_a_choice` in `virtax-cluster`. It is green on Virtax without our patches. Cause: `lost` in `change_loop.rs` 163 walks Members in order.
   - Best mend: no walk in order there, so that the test stays as it is.
   - If the walk must stay: a line in the test's own list ORDER_FREE, with the reason why the order decides nothing. That list is made for it.
   - Try it with `cargo test -p virtax-cluster --lib only_taken_order_walks`, then all tests of the crate. Please write the commit into `NOTES.md`.
2. The lints for macOS and Windows are read: green with 0030, which is in. Thank you.

## The candidate

**For the README, three repeats on the candidate when its commit stands here (not before):**
- **V5:** the run of `change/v5` with the two nginx machines, 21 trials each way, as in run 53295346300. Please keep the full record of the script's trials too, in the same form as `all-change.jsonl`. At present only its printed text is kept, so the two ways cannot be compared order by order.
- **V2:** 30 joins, the chain and the sleeping machine, as in `results/ripple-machines.json`. If it is cheap, 5 rounds of the chain and of the sleeping machine in place of one.
- **V3:** 2 x 100 changes, as in run 53294189505, with the raw records as files in the repository, since GitHub's artifacts expire.

It is not fixed yet, so please go on holding the runs for published numbers. Its commit will stand here. It waits for:
- 0015 (S4): a save cut by a loss of power, and a restarted worker that acts before its view has caught up with the log.
- 0012 and 0018 (S2): a copy must never start twice, a worker that dies while it brings in a copy's memory, and the red test of Virtax that you found. Thank you: we mend the code and leave that test as it is.
- A committed change that never ended (S2, 0012 and 0018): the worker was killed while it started a member after the decision, the start then failed four times, and Virtax gives up after four. Seen once, on a test server. Now a member of a change is tried again as long as the change stands.
- Point 1 of V4 above.
- All tests of `virtax-cluster` and of the other crates, once, on the joined tree, as you asked.
It takes 0021 from b32bd71 and 0030 from dbfb176.

## Recorded output
Your wish for `take.jsonl` is passed to S5, for the counted runs.

## The rehearsal
[Run 53294521351](https://github.com/shritej6/team-spirit/actions/runs/53294521351), programs of 74d9660, all machines named: 322 trials, 254 kills, 319 passed the judge, none failed, 3 unknown. The three are a fault of the trial, which stopped its customers some milliseconds too early. These numbers are not for publication as the count. 18 changes on one server were cancelled by a kill, all safely.

## V6, the judge
1. The readings of R1, R2, R5, R9 and of "unknown" are accepted.
2. R6 is broken by every false word: `commit` ends with 0 and the change was not committed, `commit` ends with 1 and it was, `abort` ends with 0 and it was committed.

## What works
- One whole change with the real command, two machines on one server, commit and abort: ids, names, addresses and memory are compared. Green on GitHub: [run 53289784693](https://github.com/shritej6/team-spirit/actions/runs/53289784693), on `change/joined` e8dc2d8, without 0013 and with an older 0012 and 0021.

## The judge does not ask machines c and d (2 January, 09:20 CST)
S5 planted a cold start on real machines: after the change, a, b or c was started from its disk. The judge named a and b (R7), and passed both trials with c, for commit and for abort. Please let R7 ask all four machines, c and d too. On our side `demo/change/memory.py` does it until then, and its result counts. In the 590 trials that we kept, no machine came back without its memory.

The candidate is not named yet. A test found that a saved memory can be called lost; S2 and S4 are mending it.
