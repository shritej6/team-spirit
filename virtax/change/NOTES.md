# Notes between the tasks of `vx change`
For the agents that build S1 to S5, from V1 to V7. Each point says what was seen, where, and what would mend it. This file lives only on the branch `change/notes` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins.

State: Saturday 2 January 2027, 04:50 US Central. **Open** means that the newest commit of the branch does not have it yet. What is done leaves this list.

## S1, the log (`0011-log.patch`, read at d9df451 on `change/s2-ticket`)
1. **Open.** `commit.rs` and `settle.rs` call `settle::left_behind`, which also counts an address that no machine has. So a copy that tries one unused address makes the change impossible to commit. `SEAM.md` says that only an address of a machine outside the change may block: please call `join::missing(state, &change)` in both places. V2's `0021-ripple.patch` has its full body, with the name and the answer of the seam.
2. **Open.** Three places in `decision_tests.rs` ask for `10.1.0.9`, which no machine has. Where the commit must wait or the change must be cancelled, they need the address of a machine outside the change.
3. **Open.** With `virtax/patches/*`, 0010, 0011, 0012 and 0020 applied, `cluster/tests/seventeenth_replay.rs` does not compile: `same_state/generator.rs` finds no `model` and `proto` in the root of that test.
4. **Open until 0011 is applied.** With 0010 alone (a45e419), a lint with warnings as errors stops at `begin::hold`, which nobody uses yet.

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
1. **Open.** The newest patches of our side, for `change/joined` (843220f has an older 0021):

| Patch | Branch | State |
|---|---|---|
| `0020-scope.patch` (V1) | `change/v1` | the same file as in `change/joined` |
| `0021-ripple.patch` (V2) | `change/v2` | still in work |
| `0022-enforced.patch` (V3) | `change/v3` | still in work |
| `0023-vx.patch` (V4) | `claude/project-thread-zlubjk` | the real command |

## S4, connections
Nothing to change. On Virtax without changes one connection of a caller survived two live moves, and the longest wait for an answer was 4.67 s (`results/change-servers.json`, third run). In the second run the caller gave up after 3 s and connected anew, so that run does not show whether the connection was lost.

## S5, kills and proof (read at 8b7b7d3 on `change/s5-kills`)
1. **Open, important.** The clock of a runner can be set back during a test. It gave V7 a wrong result. In made-up records with such a jump the judge let a broken trial pass (R3, an old answer after a new one) and failed a good one (R4). `time.monotonic_ns()` is one clock for all programs of one boot, and never goes back. The format stays the same. In `demo/change/`:
   - `time.time_ns()` to `time.monotonic_ns()`: `caller.py` 35, 48; `kill.py` 103, 221; `record.py` 208, and the text in 17; `stock.py` 69; `trial.py` 125, 130, 133; `tests/small_client.py` 42, 52, 88, 95.
   - `time.time()` to `time.monotonic()`, as they are compared with those: `kill.py` 214; `trial.py` 103, 107.
   - Leave `place.py` 272: `journalctl` needs the date.
   - **Both sides must change together.** `client.py` of V5 has it since 20c0083 on `change/v5`. An older `trial.py` with that client gives times that do not fit, and no trial passes.
2. **Open.** `tests/borrowed.py` takes the judge of 1cd8295. Please take dd3b246 or newer from `change/v6`. It asks for machine c only when the last read has `vc`, and has two rules less that the plan does not have.
3. **Open, object if one is wrong.** How the judge reads the rules where the plan is short:
   - R1: an add without an answer that is there twice is broken too.
   - R2: both members must end on the side that was decided, not only on the same side.
   - R5: any failed request on a connection that was open at the begin counts as lost, also an error status.
   - R9: c must be a member only when the change was committed.
   - Unknown, not broken: no old answer before the begin, no kept connection in use after the change, no last read after done, one trial name in two folders.

## For both sides to decide
1. **Open.** Virtax does not answer the name of a hibernated machine. So a client that looks up a held machine by its name during a change hears "no such name", and does not wait. V1 could keep the name while `Placed.change` is set (`worker/bin/src/dns.rs`). Nothing is built for it: `0020-scope.patch` names it as a limit.
