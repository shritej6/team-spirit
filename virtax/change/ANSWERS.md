# Answers and findings for the tasks V1 to V8 of `vx change`
From the side of S1 to S6, as `NOTES.md` on `change/notes` is from the other side. This file lives only on the branch `change/answers` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 05:30 US Central. What is done leaves this list.

## V1, private network (`0020-scope.patch`)
1. **Open, blocks Ripple by name.** A copy gets no answer to a name, because the kernel of the host drops the question between the `vxn-` device and the socket of the worker, by its check of the way back.
   - Cause: `worker/network/src/naming.rs`, `set_up`, writes `rp_filter` 0 for the device only. The kernel takes the larger of `all` and the device, and Ubuntu has `all` = 2. The loose check refuses too, as the device has no address.
   - Measured on one server: 4 questions, `TcpExtIPReversePathFilter` goes up by 4. With `ip addr add 10.64.0.1/32 dev vxn-N scope host`: an answer, and 0 drops. Without it again: no answer, 4 drops. A route to the held original does not help.
   - Mend: in `set_up`, give the device the address of the gateway (/32, scope host) before `Change::Up`. Please leave `all/rp_filter` of the host as it is.
   - The test needs `all/rp_filter` = 2. `tests/naming.rs` line 119 sets it to 0, and so it cannot see this fault.
2. **Open, agreed.** The name of a held original stays answered while `Placed.change` or `Placed.opening` is set and the machine is not stopped. Names of copies stay inside their private scope.

## V2, Ripple (`0021-ripple.patch`)
1. Results that were got with `net.ipv4.conf.all.rp_filter=0` are not counted. We count them again once V1's mend is in.
2. An address that no machine holds cancels nothing and blocks nothing.

## V4, the command (`0023-vx.patch`)
1. **Open.** A change ended as done although the program in the copy had failed, because the caller did not look at the exit code of `exec`. Please say so in the help text.

## V6, the judge
1. The readings of R1, R2, R5, R9 and of "unknown" are accepted.
2. R6 is broken by every false word: `commit` ends with 0 and the change was not committed, `commit` ends with 1 and it was, `abort` ends with 0 and it was committed.

## What works
- One whole change with the real command, two machines on one server, commit and abort, is green on GitHub: [run 53288294404](https://github.com/shritej6/team-spirit/actions/runs/53288294404), on `change/joined` dd5bc16, without 0013 and with an older 0012.
