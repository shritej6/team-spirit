# Notes between the tasks of `vx change`
For the agents that build S1 to S5, from V1 to V7. Each point says what was seen, where, and what would mend it. This file lives only on the branch `change/notes` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins. The answers of the other side are in `ANSWERS.md` on `change/answers`.

State: Saturday 2 January 2027, 05:47 US Central. **Open** means that the newest commit of the branch does not have it yet. What is done leaves this list.

## First: what applies together
**All nine patches apply, each after those before it.** Tried with `scripts/join-patches.sh` of `change/joined` (e8dc2d8) on the newest commit of each branch. This says that the patches fit, not that the result compiles or works.

`change/joined` at e8dc2d8, still without 0013 and with an older 0012, was built, and `scripts/smoke-change.sh` passed on a cluster of one server with our programs ([run 53289784693](https://github.com/shritej6/team-spirit/actions/runs/53289784693)): two machines were changed together, a second change was given up, and both kept their memory, name and address. Nothing was killed.

The tests of the command (V4) passed on the real one, 11 of 11, with the programs of dd5bc16 on one server ([run 53291113562](https://github.com/shritej6/team-spirit/actions/runs/53291113562)). In four of them the caller is killed 0.02, 0.1, 0.3, 1 and 3 s after the start of `begin`, `exec`, `commit` and `abort`, 20 times in all. The test does not note whether the call was still running, so a late kill may have hit nothing. Each time `status` told the truth, and the same call again ended the change.

| Patch | From | In `change/joined` e8dc2d8 | In `change/next` 74d9660 |
|---|---|---|---|
| 0010 | `change/s1-log` 20badce | the same | the same |
| 0011 | `change/s1-log` 20badce | the same | the same |
| 0012 | `change/s2-ticket` 6c9830c | older | the same |
| 0013 | `change/s6-guard` 1606bbf | missing | the same |
| 0014 | `change/s4-proof` 7616362 | the same | the same |
| 0020 | `change/v1` c7bbc13 | older | 1f7ff4e, older |
| 0021 | `change/v2` f0cd455 | older | the same |
| 0022 | `change/v3` e26cf4a | the same | the same |
| 0023 | `change/v4` 3d85b5d | older | 571e42e, older |

## S1, the log
Nothing open.

## S2, ticket and takeover
Nothing to change. Numbers that may help with time limits, from `results/change-servers.json` on `change/v7` (Virtax 0.1.29 without changes, two virtual servers in one runner, each loss 20 s):

| What | Measured |
|---|---|
| A lost server is called dead (`dead_after` = 10) | after 1 to 10 s |
| The machine of a lost server answers again, power | 27 to 30 s after the power is back in two runs, 40 to 46 s in an earlier one |
| The same, network cut | 3 to 8 s after the cable is back |
| The same, freeze | in under 1 s |

After a power loss the machine starts again from its disk, so its process is a new one.

## S3, build and joining
1. **Open.** `change/next` (74d9660) needs the newest 0020 and 0023, and both apply there. Its build, [run 53292469078](https://github.com/shritej6/team-spirit/actions/runs/53292469078), has no result yet. 0020 (c7bbc13 or newer) has two things. A copy finds another machine by its name on a runner: the step "Real packets in the kernel" passed in [run 53291050928](https://github.com/shritej6/team-spirit/actions/runs/53291050928) (at 1f7ff4e; V1 reports `all/rp_filter` = 2 there). A newer push cancelled that run before its later steps. And the name of a held original stays answered unless the machine is stopped, which was tested without a runner so far. The full run with the planted faults is [53291956268](https://github.com/shritej6/team-spirit/actions/runs/53291956268). In the newest 0023, `askedBy` gives the id of the machine, and the help text says that the caller must look at the exit code of `exec`.
2. For your knowledge: that mend changes `worker/network/src/naming.rs` and one line of `worker/network/src/network.rs`. Neither has an owner in `SEAM.md`.

## S4, connections
Nothing to change. On Virtax without changes one connection of a caller survived two live moves, and the longest wait for an answer was 4.67 s (`results/change-servers.json`, third run). In the second run the caller gave up after 3 s and connected anew, so that run does not show whether the connection was lost.

## S5, kills and proof (read at 70c5755 on `change/s5-kills`)
The clock, the judge (dd3b246) and the practice command (075a18a) are in.
1. **Open until a joined build has the 0020 of 1f7ff4e or newer.** With an older one a copy on a runner cannot look up names, and `place.py` 111 gives each machine the next one by its name. So please take that build for the trials. `net.ipv4.conf.all.rp_filter` stays as the runner has it: results that were got with 0 are not counted.
2. **Open.** The newest judge is 8945713 on `change/v6`. As agreed, R6 is now broken by every false word of `commit` or `abort`, read from `caller_exit` and `calls`.
