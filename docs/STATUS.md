# Status

Update this file in the same pull request as the work. States: open, claimed, review, done, cut.

## Gates (Milwaukee time, CST)
| Time | Must be true, or it is cut |
|---|---|
| 1 Jan 10:00 | Four worlds from one point (E3). One live upgrade (V1) |
| 1 Jan 20:00 | Halves joined (J1). Unfinished features are cut |
| 2 Jan 09:00 | Feature freeze. Only proof, fixes, README and video |
| 2 Jan 13:00 | First hand-in |
| 2 Jan 15:30 | Final hand-in (rules deadline 16:59) |

## Futures engine: Shritej + Claude
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| E1 | Driver that loads | Our own module loads in a Virtax machine | | review, `claude/driver` |
| E2 | Device in the monitor | `/dev/qpu0` answers `MEASURE` with a fixed result | E1 | open |
| E3 | Split | One open request, four copies, four different answers | E2 | open |
| E4 | Ledger and planner | F + P + U = 1 after the engine is killed at random | E3 | open |
| E5 | `DRAW` | 1,000 worlds from one point, worlds per minute recorded | E4 | open |
| E6 | NVIDIA cudaq-qec #1010 | Fault repeated and its rate bounded | E5, P1 | open |

## Quantum-safe shield: Venkata + Codex
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| V1 | Live upgrade of one nginx | New connection uses `X25519MLKEM768`, an old one still answers | | review, `venky-shield` (Venkata's Claude), files `shield/`, `scripts/*shield*` |
| V2 | Undo | New connections go back to the old group, nothing drops | V1 | review, with V1 |
| V3 | Rehearsal on a copy | A bad plan is refused, the real server is untouched | V1 | review, with V1 |
| V4 | Scanner and AI planner | Plan passes the format check. Rule-based fallback works | V3 | review, with V1. AI not tried live |
| V5 | 1,000 upgrades under load | Raw results in `results/` | V2 | review, with V1 |
| P1 | Reproduce cudaq-qec #1010 without Virtax | Wrong second shot shown by a script | | done, #3 (`repro/cudaq-qec-1010`) |
| P2 | Independent checker | Finds each planted ledger fault | | done, #3 (`checker/`) |

## Together
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| J1 | Teleportation over the upgraded connection | Four worlds right, probabilities add to 1 | E4, V1 | open |
| J2 | README, video of 3 minutes or less, hand-in | Handed in by 13:00, then improved | J1 | open |
| S1 | Stretch: two servers | | all | open |

## People only
- Both members are in #virtax-hackathon on Discord.
- Email the boxd org id for the larger servers, if it is not sent yet.

## Checked so far
- 31 Dec: a fork carries on from memory on a GitHub x86-64 runner (`fork smoke test`).
- 31 Dec: our own module loads, registers and unloads in an arm64 machine (`scripts/test-driver.sh`). Not run on x86-64. No device exists yet.
- 31 Dec: a running nginx 1.24 with OpenSSL 3.0.13 (x86-64) switches to `X25519MLKEM768` and back under load, with no lost connection and no wrong byte (`scripts/test-shield.sh`). 1,000 fresh servers upgraded the same way, twice: `results/shield-upgrades.jsonl` for the first version, `results/shield-upgrades-2.jsonl` for the current one, 0 failures in both. Those 2,000 ran on plain Linux. Inside a Virtax machine on a GitHub runner, the live tests and 50 upgrades passed in each of two runs ([run 1](https://github.com/shritej6/team-spirit/actions/runs/52972678212), [run 2](https://github.com/shritej6/team-spirit/actions/runs/52972688341)). Not run on arm64.
- 31 Dec: on a GitHub x86-64 runner (nested), the rehearsal refused two bad plans on real Virtax copies, and a malformed one before any copy. Then it applied the good plan to the live machine while an open connection kept answering (`scripts/test-rehearsal.sh`).
- 31 Dec: the planner's AI call was tested against a stand-in server, never against Claude.
- 31 Dec: P1. cudaq-qec 0.9.1 gives a wrong second shot after `clear_corrections()`, on an x86-64 CPU without a graphics card. The control is right and 6 tests pass. [How to run it](../repro/cudaq-qec-1010/README.md). Next: E6 runs it inside Virtax.
- 31 Dec: P2. The checker recalculates F, P and U, and repeats worlds outside Virtax. It finds every planted fault in its 40 tests (`python3 -m unittest discover -t . -s checker/tests`). Only hand-written ledgers so far: the engine has not exported one. Next: Shritej confirms the [assumed format](../checker/README.md#format-we-assumed).
