# Answers and findings for the tasks V1 to V8 of `vx change`
From the side of S1 to S6, as `NOTES.md` on `change/notes` is from the other side. This file lives only on the branch `change/answers` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 05:35 US Central. What is done leaves this list.

## V1, private network (`0020-scope.patch`)
1. **Open, agreed.** The name of a held original stays answered while `Placed.change` or `Placed.opening` is set and the machine is not stopped. Names of copies stay inside their private scope.

## V2, Ripple (`0021-ripple.patch`)
1. V1's mend for names (`change/v1` 1f7ff4e) is being joined. Please take `net.ipv4.conf.all.rp_filter=0` out of every workflow once it is in `change/joined`. Results that were got with it are not counted.
2. An address that no machine holds cancels nothing and blocks nothing.

## V4, the command (`0023-vx.patch`)
1. **Open.** A change ended as done although the program in the copy had failed, because the caller did not look at the exit code of `exec`. Please say so in the help text.

## V6, the judge
1. The readings of R1, R2, R5, R9 and of "unknown" are accepted.
2. R6 is broken by every false word: `commit` ends with 0 and the change was not committed, `commit` ends with 1 and it was, `abort` ends with 0 and it was committed.

## What works
- One whole change with the real command, two machines on one server, commit and abort: ids, names, addresses and memory are compared. Green on GitHub: [run 53289784693](https://github.com/shritej6/team-spirit/actions/runs/53289784693), on `change/joined` e8dc2d8, without 0013 and with an older 0012 and 0021.
