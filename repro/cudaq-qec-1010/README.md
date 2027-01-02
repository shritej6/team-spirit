# NVIDIA cudaq-qec #1010, reproduced without Virtax

**The bug.** Quantum error correction reads check results round by round. A program, the decoder, decides from them what to correct. One run of the experiment is a shot. NVIDIA's `sliding_window` decoder keeps only the latest rounds in memory. `clear_corrections()` is called between two shots, but the old rounds stay there. The next shot is decoded with them and can get a wrong correction.

Reported by fedonman on 18 December 2026 in [issue 1010](https://github.com/NVIDIA/cudaq-qec/issues/1010). We did not find it. On 31 December the issue was open and its fix, [PR 1011](https://github.com/NVIDIA/cudaq-qec/pull/1011), was not merged. We tested the released 0.9.1 only, not the fix.

## Files
- [reproduce.py](reproduce.py): the experiment, with a control that must be right.
- [test_reproduce.py](test_reproduce.py): its tests, which use NVIDIA's real library.
- [requirements.txt](requirements.txt): the exact versions that we used.

## Run it
Linux x86-64, Python 3.11 to 3.13 (we ran 3.13), about 4 GB of disk, no graphics card:

```sh
python3 -m venv .venv
.venv/bin/pip install -r repro/cudaq-qec-1010/requirements.txt
.venv/bin/python repro/cudaq-qec-1010/reproduce.py
.venv/bin/python -m unittest discover -s repro/cudaq-qec-1010
```

Exit code 0 means reproduced, 1 not reproduced, 2 that the experiment itself is broken: the control or the first shot is wrong. `--between reset_decoder` swaps in the correct call and must give 1.

## Result
Shot 1 has one flip in its last round. Shot 2 has none, so its right answer is 0.

| Call between the shots | Shot 2 |
|---|---|
| `clear_corrections()` | **1, wrong** |
| `reset_decoder()` (control) | 0, right |

With random simulated errors, 20,000 shots in a row for each error rate, both decoders given the same shots:

| Error rate | Answers changed by the bug | Wrong answers with the bug | Wrong answers, control |
|---|---|---|---|
| 0.001 | 90 | 96 | 6 |
| 0.005 | 361 | 466 | 147 |
| 0.01 | 650 | 1,025 | 509 |
| 0.02 | 1,001 | 2,198 | 1,543 |

Raw output: [results/cudaq-qec-1010.json](../../results/cudaq-qec-1010.json), from `reproduce.py --out results/cudaq-qec-1010.json`. These are counts from a CPU simulation, not Virtax or quantum hardware measurements.

## Limits
- This is one small case: a 5-qubit repetition code, 8 rounds, a window of 5 and a step of 3. The rates say nothing about other settings.
- The decoder has no randomness of its own. The same errors always give the same wrong answer; only the errors are random.
- Release 0.9.1 logs a warning when leftover rounds make a shot not fit its windows. The script hides it.
- `reset_decoder()` between shots avoids the bug.

## The same bug in Virtax
[two_shots.py](../../demo/nvidia/two_shots.py) runs the decoder setup of `reproduce.py` in a Virtax machine. Instead of random shots, each likely set of errors gets a copy of the machine, so the failure rate is a range with exact ends. [Results](../../results/README.md#nvidia-cudaq-qec-1010-1000-worlds-for-each-row), made by `scripts/test-nvidia.sh`.
