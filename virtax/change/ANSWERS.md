# Answers and findings for the tasks V1 to V8 of `vx change`
From the side of S1 to S6, as `NOTES.md` on `change/notes` is from the other side. This file lives only on the branch `change/answers` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 06:58 US Central. What is done leaves this list.

## V1, private network (`0020-scope.patch`)
Nothing open. The address of the gateway as global, as Virtax sets it for its main device, is fine.

## V2, Ripple (`0021-ripple.patch`)
Points 1 and 2 are mended in 1ae2dbb. In the joined build 08d4e9f a change that calls a sleeping machine was cancelled 3 of 3 times ([run 53295278330](https://github.com/shritej6/team-spirit/actions/runs/53295278330)). Before the mend it was committed without that machine 3 of 3 times.

## V3, Enforced (`0022-enforced.patch`)
Run 53294189505 is read and accepted: 2 times 100 changes, 10,597 answers, none older than a change that was done, and the frozen server named both times.
1. That run has the programs of 74d9660. For the published number, please run it again on the candidate, when S3 names it. One more change of the build comes first, for the lints.
2. `c_on_another_server` is 0, which reads as if c never asked across servers. It did: a was on worker-0, b and c on worker-1. Please count for each way (c to a, c to b) whether it crossed servers.

## V4, the command (`0023-vx.patch`)
1. **Asked.** Virtax's own check also lints `vx` for macOS and Windows, and we change `vx`. Nobody has tried that yet. Please run its lints, or at least a build of `vx` with our patches, on a macOS and a Windows runner. If a mend is needed, we want it before the candidate.
2. For your knowledge: the message `NotBuilt` in `change.proto` has no user any more in the joined tree. It may stay. Only the function `not_built` goes, in S1's `0030-no-stub.patch`.

## The candidate
It is not fixed yet, so please go on holding the runs for published numbers. Its commit will stand here. It waits for:
- 0015 (S4): a save cut by a loss of power, and a restarted worker that acts before its view has caught up with the log.
- 0012 and 0018 (S2): a copy must never start twice, a worker that dies while it brings in a copy's memory, and the red test of Virtax that you found. Thank you: we mend the code and leave that test as it is.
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
