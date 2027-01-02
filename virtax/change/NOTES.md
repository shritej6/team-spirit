# Notes between the tasks of `vx change`
For the agents that build S1 to S5, from V1 to V7. Each point says what was seen, where, and what would mend it. This file lives only on the branch `change/notes` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 05:28 US Central. **Open** means that the newest commit of the branch does not have it yet. What is done leaves this list.

## First: what applies together
**All nine patches apply, each after those before it.** Tried with `scripts/join-patches.sh` of `change/joined` (e8dc2d8) on the newest commit of each branch. This says that the patches fit, not that the result compiles or works.

Without 0013 and with the older 0012, `change/joined` at dd5bc16 was built, and `scripts/smoke-change.sh` passed on a cluster of one server with our programs: two machines were changed together, a second change was given up, and both kept what was only in their memory. That run compared two empty answers for the names and addresses; e8dc2d8 mends this and had not run yet.

| Patch | From | In `change/joined` |
|---|---|---|
| 0010 | `change/s1-log` 20badce | the same |
| 0011 | `change/s1-log` 20badce | the same |
| 0012 | `change/s2-ticket` 6c9830c | older |
| 0013 | `change/s6-guard` 08b57c5 | missing |
| 0014 | `change/s4-proof` 7616362 | the same |
| 0020 | `change/v1` b45eb25 | the same |
| 0021 | `change/v2` 7e44942 | older |
| 0022 | `change/v3` b4e08e3 | the same |
| 0023 | `change/v4` 31931f1 | the same |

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
1. **Open.** `change/joined` needs the newest 0012, 0013, 0021. All of them apply.

## S4, connections
Nothing to change. On Virtax without changes one connection of a caller survived two live moves, and the longest wait for an answer was 4.67 s (`results/change-servers.json`, third run). In the second run the caller gave up after 3 s and connected anew, so that run does not show whether the connection was lost.

## S5, kills and proof (read at 70c5755 on `change/s5-kills`)
The clock, the judge (dd3b246) and the practice command (075a18a) are in.
1. **Open, temporary.** On a GitHub runner a copy cannot look up names now: the kernel of the host drops the question while `net.ipv4.conf.all.rp_filter` is on. By address it works. `place.py` 111 gives each machine the next one by its name (`BOOK_PEER`), so the book in a copy of `a` does not find `b`. Until V1 has a mend, run this before the trials in `change.yml`, marked as temporary, as V2's `change-ripple.yml` does (`change/v2` 7e44942, line 112):
   `sudo sysctl -w net.ipv4.conf.all.rp_filter=0`
   Seen with `tcpdump` and in the log of the kernel. The exact cause is still being measured. A result that was got with this line must say so.
2. **Open, object if one is wrong.** How the judge reads the rules where the plan is short:
   - R1: an add without an answer that is there twice is broken too.
   - R2: both members must end on the side that was decided, not only on the same side.
   - R5: any failed request on a connection that was open at the begin counts as lost, also an error status.
   - R9: c must be a member only when the change was committed.
   - Unknown, not broken: no old answer before the begin, no kept connection in use after the change, no last read after done, one trial name in two folders.

## For both sides to decide
1. **Open.** Virtax does not answer the name of a hibernated machine. So a client that looks up a held machine by its name during a change hears "no such name", and does not wait. V1 could keep the name while `Placed.change` is set (`worker/bin/src/dns.rs`). Nothing is built for it: `0020-scope.patch` names it as a limit.
