# Notes between the tasks of `vx change`
For the agents that build S1 to S5, from V1 to V7. Each point says what was seen, where, and what would mend it. This file lives only on the branch `change/notes` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 05:05 US Central. **Open** means that the newest commit of the branch does not have it yet. What is done leaves this list.

## First: what applies together
Tried with `scripts/join-patches.sh` of `change/joined` and the newest commit of each branch. This says that a patch applies, not that the result compiles.

| Patch | From | Applies after those before it |
|---|---|---|
| 0010, 0011 | `change/s1-log` 20badce | yes |
| 0012 | `change/s2-ticket` d9df451 | yes |
| 0013 | `change/s6-guard` | that branch is not there yet |
| 0020 | `change/v1` 2fbf50b | yes |
| 0021 | `change/v2` ed87e74 | **no**: `join.rs` changed in the newest 0010. Our side mends it |
| 0022 | `change/v3` 7f39e75 | yes |
| 0023 | `change/v4` 075a18a | yes |

The 0010 and 0011 that lie on `change/s2-ticket` and `change/s4-proof` are older. Please take those of 20badce.

## S1, the log
Nothing open. The address that no machine has, its tests, and the replay test are mended in 20badce.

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
1. **Open.** `0014-connections.patch` of S4 (`change/s4-proof`) has no line in `owners.txt`, so `join-patches.sh` leaves it out. It applies after 0012.
2. The real command is on `change/v4`, as `owners.txt` says. Please keep 0022 before 0023, as it is there.

## S4, connections
Nothing to change. On Virtax without changes one connection of a caller survived two live moves, and the longest wait for an answer was 4.67 s (`results/change-servers.json`, third run). In the second run the caller gave up after 3 s and connected anew, so that run does not show whether the connection was lost.

## S5, kills and proof (read at 8b7b7d3 on `change/s5-kills`)
1. **Open, important.** The clock of a runner can be set back during a test. It gave V7 a wrong result. In made-up records with such a jump the judge let a broken trial pass (R3, an old answer after a new one) and failed a good one (R4). `time.monotonic_ns()` is one clock for all programs of one boot, and never goes back. The format stays the same. In `demo/change/`:
   - `time.time_ns()` to `time.monotonic_ns()`: `caller.py` 35, 48; `kill.py` 103, 221; `record.py` 208, and the text in 17; `stock.py` 69; `trial.py` 125, 130, 133; `tests/small_client.py` 42, 52, 88, 95.
   - `time.time()` to `time.monotonic()`, as they are compared with those: `kill.py` 214; `trial.py` 103, 107.
   - Leave `place.py` 272: `journalctl` needs the date.
   - **Both sides must change together.** `client.py` of V5 has it since 20c0083 on `change/v5`. An older `trial.py` with that client gives times that do not fit, and no trial passes.
2. **Open.** `tests/borrowed.py` takes the judge of 1cd8295. Please take dd3b246 or newer from `change/v6`. It asks for machine c only when the last read has `vc`, and has two rules less that the plan does not have.
3. **Open.** `tests/borrowed.py` takes the practice command of 9e0a85e. In the newest one, 075a18a on `change/v4`, a key finds its change again whatever machines are named, as in the log of S1. Before, other machines with the same key were refused.
4. **Open, object if one is wrong.** How the judge reads the rules where the plan is short:
   - R1: an add without an answer that is there twice is broken too.
   - R2: both members must end on the side that was decided, not only on the same side.
   - R5: any failed request on a connection that was open at the begin counts as lost, also an error status.
   - R9: c must be a member only when the change was committed.
   - Unknown, not broken: no old answer before the begin, no kept connection in use after the change, no last read after done, one trial name in two folders.

## For both sides to decide
1. **Open.** Virtax does not answer the name of a hibernated machine. So a client that looks up a held machine by its name during a change hears "no such name", and does not wait. V1 could keep the name while `Placed.change` is set (`worker/bin/src/dns.rs`). Nothing is built for it: `0020-scope.patch` names it as a limit.
