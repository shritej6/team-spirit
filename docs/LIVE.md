# Rehearse a risky change on the server that runs now

**The question:** for a small nginx, a fresh start for each test is as fast as a copy or faster ([measured](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no)). But a fresh nginx is not the server that runs now. Does that ever change the answer?

**The answer:** in 11 of 13 states, no. In two, yes: after an update of libc, and in the middle of a change of the configuration. The first came from a limit of our shield, which is [mended since](#after-the-fix), so one state still differs. No copy found a case where the upgrade would cut off a customer.

## What `scripts/test-live.sh` does
1. **A live nginx** in a Virtax machine. 12 to 28 connections from the same machine and 8 from another one stay open to the end, and are used all the time.
2. **One save**, in the middle of this work. The customers in the other machine measure how long the server stands still. Inside it nobody can: its clock stands still too.
3. **The kill test on copies.** The upgrade is killed before each of its steps, each in its own copy without a network, with the checks of `demo/upgrade`. The live machine goes on.
4. **The live machine is upgraded only if** no copy failed, none is unknown, each copy was closed off and equal to the live machine, the independent checker agrees, and the live machine has not changed since the save. If not, it stays as it is, and the report names the step.
5. **The other way:** nginx starts from the disk of the live machine, as it was at the save. The same kill test runs on copies of that.

## Results
Two runs on GitHub runners (nested), with the same verdicts: [second](https://github.com/shritej6/team-spirit/actions/runs/53133817221), in the table, and [first](https://github.com/shritej6/team-spirit/actions/runs/53132437141). The first is marked as failed: our check did not allow for the connections that a planted reload itself ends. Its measurements are whole, and that check was mended before the second. The states and what we expected were [written down before the first run](https://github.com/shritej6/team-spirit/commit/e0ea3619c85dc7a5084356ab80f39f35a523e876).

| State of the live server | We expected | Copies that passed | Fresh start that passed | The live server |
|---|---|---|---|---|
| just started | no difference | 53 of 53 | 53 of 53 | upgraded |
| OpenSSL updated on the disk, nginx still uses the older file | no difference | 53 of 53 | 53 of 53 | upgraded |
| **libc updated in the same way** | copy refused | **0 of 27** | **53 of 53** | untouched |
| nginx updated in the same way | not known | 53 of 53 | 53 of 53 | upgraded |
| one more site in the configuration, not loaded | no difference | 53 of 53 | 53 of 53 | upgraded |
| **a change of the configuration is not finished** | nginx does not start | **53 of 53** | **nginx does not start** | upgraded |
| a reload, and an old worker stays for a big download | not known | 63 of 63 | 53 of 53 | upgraded, the download was right |
| 50 reloads and 5,000 requests before | no difference | 53 of 53 | 53 of 53 | upgraded |
| older shield killed before step 43 | not known | 26 of 26 | 58 of 58 | upgraded |
| before step 50 | not known | 26 of 26 | 58 of 58 | upgraded |
| before step 60 | not known | 16 of 16 | 58 of 58 | upgraded |
| before step 91 | not known | 6 of 6 | 58 of 58 | upgraded |
| before step 94 | not known | 2 of 2 | 58 of 58 | was upgraded already |

The number of futures is the number of steps and one. It differs because a live server has other processes, or a part of the work is done already.

- **libc:** the shield refuses when nginx uses another libc file than the disk has. All 27 copies said so, and nobody was cut off in them. So the shield would have refused on the live server too, without harm. The copy told us before, and the fresh start told us the wrong thing. A look at the files that nginx uses would also find it, without a copy.
- **Unfinished change:** the live server is fine and can be upgraded. A restart would have stopped it.
- **The pause:** each customer outside waited once, 105 to 195 ms at the save. The longest wait before it was 5 to 10 ms, and 10 to 143 ms while the copies ran on the same 4 CPUs. During the upgrade of the live server it was 5 to 65 ms. No customer was cut off in any state without a planted fault.

## Planted faults
| Planted | What must happen, and did |
|---|---|
| An upgrade that ends a worker process | 3 of 6 copies fail, the live server stays untouched |
| A reload of the live server after all copies passed | not upgraded: it is not the server that was copied. The reload itself also ends open connections, as nginx does |
| A worker of the live server killed after all copies passed | the same, and the lost connections are seen |

Unit tests plant the others: an unknown future, a copy that reaches the outside, a copy of another server, a checker that does not agree.

## A fault of the shield, found on the way
After the update of OpenSSL, `shield.py status` said "nginx does not use a shared OpenSSL 3". It did, and `apply` worked. Linux adds "(deleted)" to the name of the older file, and the shield did not expect that. From the code, `shield/rehearse.py` would have refused there for the same reason: we did not run that. [It is mended](#after-the-fix), and `demo/live/tests/test_shield_fault.py` repeats the case.

## After the fix
Both faults of the shield that are named above are mended: the refusal after an update of libc, and the wrong words of `status` after one of OpenSSL. The results above are from before.

The shield now reads the file that nginx really uses, which the kernel still has after an update. If that file is not the same, byte for byte, in nginx's memory, it still refuses ([how](../shield/README.md#how-it-works)).

[The same test again](https://github.com/shritej6/team-spirit/actions/runs/53143440636), with the same packages and the same 13 states:

| State of the live server | Copies before | Copies now | Fresh start now | The live server now |
|---|---|---|---|---|
| **libc updated on the disk** | **0 of 27** | **53 of 53** | 53 of 53 | upgraded |
| OpenSSL updated on the disk | 53 of 53 | 53 of 53 | 53 of 53 | upgraded, and `status` says 3.0.13 |
| a change of the configuration is not finished | 53 of 53 | 53 of 53 | nginx does not start | upgraded |
| the other ten | all | all | all | as before |

- **One state still differs:** the unfinished change of the configuration. That is how nginx starts, and no fault of the shield.
- So copies and a fresh start now say the same about the upgrade wherever nginx starts. The copies were needed to find the two faults, and would be again for the next one.
- The planted faults were found as before. No customer was cut off in any state without one.
- An earlier run of the new code [stopped in one state](https://github.com/shritej6/team-spirit/actions/runs/53137407316), "before step 60": a worker ended while the shield looked at it, and the shield ended in a Python error. That is mended too. It was there before our change.
- Raw: [live-after.json](../results/live-after.json) and [every future](../results/live-after.jsonl.gz).

## What this does not show
- How common a state is. The two library states are not the normal end of an update: [Ubuntu 24.04 servers restart services after one](https://discourse.ubuntu.com/t/needrestart-changes-in-ubuntu-24-04-service-restarts/44671). They come when a server is kept out of that, or has no such tool, like our small image.
- That a copy finds more damage. In these states it found none that a fresh start missed.
- Other servers: this is one small nginx, one kind of upgrade, and 13 states that we chose.
- Connections from outside exist in a copy only on the side of nginx. The checks there use the customers inside.
- The older shield was broken off only where nginx still served.
