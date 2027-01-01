# Results

Raw output behind every number we publish. Each file names the run that made it, or the command.

| File | Shows | Made by |
|---|---|---|
| [worlds-1000.json](worlds-1000.json) | 1,000 worlds from one saved machine | `scripts/bench-worlds.sh` |
| [cudaq-qec-1010-virtax.json](cudaq-qec-1010-virtax.json) | NVIDIA cudaq-qec #1010 in real machines, at three error rates | `scripts/test-nvidia.sh` |
| [chip-recordings.json](chip-recordings.json) | 26 recordings of Google's chip through NVIDIA's decoding server, without Virtax | `python3 -m chip.compare` |
| [chip-weights.jsonl](chip-weights.jsonl) | Which answer is likelier where it differs from Google's | `python3 -m chip.explain weights` |
| [chip-old-pymatching.jsonl](chip-old-pymatching.jsonl) | The same shots with the decoder of 2022 | `python3 -m chip.explain old` |
| [cudaq-qec-1010.json](cudaq-qec-1010.json) | The same bug without Virtax, by random shots | `repro/cudaq-qec-1010/reproduce.py` |
| [planner-claude.json](planner-claude.json) | Six upgrade plans from real Claude, each equal to the plan from the fixed rules | `scripts/try-planner.sh` |
| [shield-upgrades-3.jsonl](shield-upgrades-3.jsonl), and [first](shield-upgrades.jsonl) and [second](shield-upgrades-2.jsonl) version | 1,000 live upgrades of nginx each | `shield/tests/thousand.py` |

## 1,000 live upgrades
Each upgrade is a fresh nginx with 20 open connections and new ones arriving all the time. It is switched to the new key exchange and back.

| Version of the shield | Upgrades failed | Connections lost | Answers on open connections, all correct | nginx process paused: median, longest |
|---|---|---|---|---|
| 3, now | 0 of 1,000 | 0 of 20,000 | 1,809,211 | 2.4 ms, 20 ms |
| 2 | 0 of 1,000 | 0 of 20,000 | 3,224,530 | 2.6 ms, 21 ms |
| 1 | 0 of 1,000 | 0 of 20,000 | 2,013,110 | 2.3 ms, 23 ms |

Nested x86-64, plain Linux, not in a Virtax machine. The number of answers depends on how busy the computer was: it is not a speed test. The `code` in a summary is Git's id of the folder that was tested: `git rev-parse COMMIT:shield`. Version 3 is the first commit of [pull request 15](https://github.com/shritej6/team-spirit/pull/15/commits), `a975384`; only one test has changed since. Version 1 names its commit instead, `b0155aa`, which has the same files as `44e1312` here.

## NVIDIA cudaq-qec #1010, 1,000 worlds for each row
| Chance of each error | Second shot wrong, at least | At most | Control | Time | Random shots for a range as narrow, calculated |
|---|---|---|---|---|---|
| 1/1,000 | 0.352% | 1.116% | 0 of 1,000 worlds | 136 s | 1,900 |
| 1/10,000 | 0.0395% | 0.0477% | 0 of 1,000 worlds | 136 s | 985,000 |
| 1/100,000 | 0.003995% | 0.004078% | 0 of 1,000 worlds | 147 s | 898,000,000 |

The time is for the program with the bug, on a GitHub runner with 4 CPUs, without installing. The checker repeated all 29 failed worlds of each row without Virtax and agrees.

## When this method helps, and when not
**Helps: rare failures.** Random tests must wait for a failure to happen. This engine runs the likeliest futures once each, and the smaller the chance of an error, the fewer futures matter. The files give a calculated number of random shots that would make a range as narrow. It comes from the usual 95% formula. We did not run those shots, and special methods for rare events need fewer.

**Helps: software that is slow or hard to start again.** A copy goes on from the middle, with everything loaded.

**Does not help: a small program that starts fast.** The two NVIDIA shots can also be repeated as an ordinary process, which takes about 0.4 seconds each. With four at a time that is faster than copying the machine. We use this case because the bug is real and the answer can be checked in both ways.

**Does not help: errors that are frequent.** With 136 possible errors of chance 1/1000 each, the range is still wide after 1,000 worlds, and about 1,900 random shots do as well.

All quantum answers come from a simulated device.
