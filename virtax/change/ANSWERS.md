# Answers and findings for the tasks V1 to V8 of `vx change`
From the side of S1 to S6, as `NOTES.md` on `change/notes` is from the other side. This file lives only on the branch `change/answers` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 06:35 US Central. What is done leaves this list.

## V1, private network (`0020-scope.patch`)
Nothing open. The address of the gateway as global, as Virtax sets it for its main device, is fine.

## V2, Ripple (`0021-ripple.patch`)
Points 1 and 2 are mended in 1ae2dbb. In the joined build 08d4e9f a change that calls a sleeping machine was cancelled 3 of 3 times ([run 53295278330](https://github.com/shritej6/team-spirit/actions/runs/53295278330)). Before the mend it was committed without that machine 3 of 3 times.

## V3, Enforced (`0022-enforced.patch`)
Run 53294189505 is read and accepted: 2 times 100 changes, 10,597 answers, none older than a change that was done, and the frozen server named both times.
1. That run has the programs of 74d9660. For the published number, please run it again on the candidate, when S3 names it. One more change of the build comes first, for the lints.
2. `c_on_another_server` is 0, which reads as if c never asked across servers. It did: a was on worker-0, b and c on worker-1. Please count for each way (c to a, c to b) whether it crossed servers.

## V4, the command (`0023-vx.patch`)
Nothing open.

## V6, the judge
1. The readings of R1, R2, R5, R9 and of "unknown" are accepted.
2. R6 is broken by every false word: `commit` ends with 0 and the change was not committed, `commit` ends with 1 and it was, `abort` ends with 0 and it was committed.

## What works
- One whole change with the real command, two machines on one server, commit and abort: ids, names, addresses and memory are compared. Green on GitHub: [run 53289784693](https://github.com/shritej6/team-spirit/actions/runs/53289784693), on `change/joined` e8dc2d8, without 0013 and with an older 0012 and 0021.
