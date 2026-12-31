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
| E1 | Driver that loads | Our own module loads in a Virtax machine | | done |
| E2 | Device in the monitor | `/dev/qpu0` answers `MEASURE` with a fixed result | E1 | review, `claude/device` |
| E3 | Split | One open request, four copies, four different answers | E2 | review, `claude/device` |
| E4 | Ledger and planner | F + P + U = 1 after the engine is killed at random | E3 | claimed, `claude/device` |
| E5 | `DRAW` | 1,000 worlds from one point, worlds per minute recorded | E4 | claimed, `claude/device` |
| E6 | NVIDIA cudaq-qec #1010 | Fault repeated and its rate bounded | E5, P1 | open |

## Quantum-safe shield: Venkata + Codex
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| V1 | Live upgrade of one nginx | New connection uses `X25519MLKEM768`, an old one still answers | | open |
| V2 | Undo | New connections go back to the old group, nothing drops | V1 | open |
| V3 | Rehearsal on a copy | A bad plan is refused, the real server is untouched | V1 | open |
| V4 | Scanner and AI planner | Plan passes the format check. Rule-based fallback works | V3 | open |
| V5 | 1,000 upgrades under load | Raw results in `results/` | V2 | open |
| P1 | Reproduce cudaq-qec #1010 without Virtax | Wrong second shot shown by a script | | open |
| P2 | Independent checker | Finds each planted ledger fault | | open |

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
- 31 Dec: E2 and E3 on a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52970386570)). Teleportation in a real machine, copied with its measurement still open: 4 worlds, failure rate 0. With one correction left out: 6 worlds, failure rate exactly 1/4, as worked out by hand (`scripts/test-split.sh`).
- 31 Dec: the format that the checker (P2) assumes is right, and [INTERFACES.md](INTERFACES.md) now says so. The checker agrees with six exports of the engine, from simulated machines.
