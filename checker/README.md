# Independent checker

The futures engine copies a running machine at each random answer. Each copy is a **world**: one possible future of the software. At the end the engine says "this software fails between F and F + U of the time". This program checks that without trusting the engine. It needs only Python 3.11 or newer.

**F** is the total chance of the worlds that failed, **P** of those that passed, and **U** of all the rest, which is unknown. Together they are exactly 1.

**It shares no code with the engine.** With shared code, one fault could make both wrong in the same way, and they would agree on a wrong result. So the checker has its own reader of records, its own sums and its own quantum simulator. Another member of the team is responsible for it. Only the [format](../docs/INTERFACES.md) is common.

```bash
python3 -m checker EXPORT                          # calculate F, P and U again
python3 -m checker --claim 1/2 1/2 0 EXPORT        # also compare with the engine's own totals
python3 -m checker --models models.json EXPORT -- PROGRAM ARGS   # also repeat every verdict
python3 -m checker --models models.json --records shots=shots.txt EXPORT    # also count recorded data again
python3 -m checker --group EXPORT -- PROGRAM ARGS -- PROGRAM ARGS   # repeat a group of machines
python3 -m unittest discover -t . -s checker/tests
```
Exit code 0: agrees. 1: something disagrees. 2: nothing disagrees, but not all could be checked. Problems are listed on stderr, and then no failure rate is printed.

## For a program that reads the answer
When there is a problem, stdout stays empty. With `--json` it says what is wrong:
```json
{"ok": false, "repeated": 149, "differs": ["root:7"], "varies": [],
 "problems": [{"kind": "differs", "text": "the ledger says passed, the repeated run failed", "world": "root:7"}]}
```
`repeated` counts the worlds that ended as recorded. `differs` names those that gave a verdict, and another one than recorded, each time. `varies` names those that gave the recorded verdict only in some of their runs: they never count as `repeated`. `world` is `null` when the problem is about the whole export.

| `kind` | Means | Exit code |
|---|---|---|
| `differs` | The world ended with the other verdict | 1 |
| `varies` | The world ended now with one verdict, now with the other | 1 |
| `asks` | The software asks for more, fewer or other answers than recorded, or with other chances | 1 |
| `records`, `totals`, `table` | The records contradict themselves, the engine's totals or the recorded data | 1 |
| `stopped`, `time`, `output` | The software gave no verdict, took too long, or sent no requests in JSON | 2 |
| `model` | The software asks for an error model that was not given | 2 |
| `input` | A file cannot be read, the software cannot be started, or no world has a verdict to repeat | 2 |

## What it checks
1. **The records.** Exact fractions only, no duplicate or missing parents, names that match their answers, no verdict on a world that was split, and answers that never add up to more than 1.
2. **The totals.** It walks the tree with exact fractions. Answers without a record count as unknown.
3. **The worlds, when given PROGRAM.** It runs the software again, twice for each verdict, and plays the quantum device itself. It gives the recorded answers, works out each probability with its own exact simulator, and compares both the probability and the verdict. `--only-failed` skips passed worlds, `--repeat 3` runs each three times, and `--parallel 4` repeats four worlds at one time.
4. **The recorded data, with `--records TABLE=FILE`.** FILE has one recorded shot on each line, in the original order. The checker numbers the different lines as they first appear, counts them, and compares every chance with the table that the engine used.

## How each chance is calculated again
| Question | The chance of the recorded answer |
|---|---|
| `MEASURE` | The checker applies the same gates in its own simulator ([qsim.py](qsim.py)), which uses whole numbers and does not round. The size of the part of the state that gives this answer, divided by the whole, is the chance |
| `DRAW` from an error model | The errors are independent. The checker multiplies the chance of each error that happened, and 1 minus the chance of each that did not |
| `DRAW` from a table | The chance that the table gives this outcome. With `--records`, the checker also counts how often the shot was recorded and divides by all shots |

The chance of a world is the product of the chances along its path. F is the sum for all failed worlds.

## Groups of machines
A group is several machines that are copied together. It has the same records as one machine, so steps 1 and 2 do not change. To repeat its worlds, give one PROGRAM for each machine, with `--` between them. The first is machine 0. The checker carries their messages, as the engine does.

- A machine uses the group's quantum register when it asks for it, and its own otherwise. It may only touch the qubits it holds.
- The first verdict of any machine ends the world, once every recorded answer is used.
- A record does not say **which machine asked**. When several wait with a question, or with different verdicts, at the same moment, the checker tries one order after the other, up to 64, and agrees when one of them gives the recorded chances and verdict. So it proves that the world can happen as recorded, not that the machines asked in that order.
- "The same moment" is `--settle`, a quarter of a second. Before the checker reports a problem it tries again with eight times as long. A machine that is slower than that to ask first can still give a false alarm.
- Messages from several machines to one arrive in the order in which they are sent here. Other orders are not tried.

## What it cannot find
- **From the records alone:** a missing record, a changed verdict or a probability that is too small. A missing record or a small probability only makes "unknown" larger. Use `--claim` and PROGRAM to find these.
- **Inside Virtax:** step 3 runs the software as a normal process. It does not repeat the machine, the driver or the splitting.
- **Rounding below 1/1,000,000,000** in a measurement is allowed. Some true values, such as (2 + √2)/4 after `H T H`, are not fractions, so the engine must round them. F and P are then exact sums of rounded numbers. `DRAW` must match exactly.

## Format
[INTERFACES.md](../docs/INTERFACES.md#3-world-record) has the agreed format. The checker reads it like this:

| Question | Answer |
|---|---|
| Name of a world | `root:0` is the first answer after the root, and its parent is `root`. Later answers follow a dot |
| Record for the root itself | Optional. `parent` and `answer` are `null`, `p` is `"1"` |
| State of a world that was split | `running` |
| Measurement that can give only one result | Not random, so it has no record. The checker answers it alone |
| Answers that were never planned | May be left out. They count as unknown |
| Roots in one export | One |
| Error model | JSON: `{"name": ["1/1000", "1/500"]}`, one chance for each error, all independent |
| `DRAW` answer from an error model | Sorted error numbers from 0, such as `3,7`, or `none` |
| Table | JSON: `{"name": {"one_of": ["3/4", "1/4"]}}`. Exactly one outcome happens. No chance is 0, and they add up to exactly 1 |
| `DRAW` answer from a table | The number of the outcome, from 0. Never `none` |

## Software that can be repeated
PROGRAM sends one JSON request per line on stdout and reads one reply per line on stdin. The commands are those of `/dev/qpu0`:

| Request | Reply | Notes |
|---|---|---|
| `{"cmd": "RESET", "qubits": 3}` | `{"ok": true}` | |
| `{"cmd": "GATE", "gate": "CX", "qubits": [0, 1]}` | `{"ok": true}` | The control comes first |
| `{"cmd": "MEASURE", "qubit": 0}` | `{"value": 1}` | |
| `{"cmd": "DRAW", "model": "name"}` | `{"errors": [3, 7]}` or `{"outcome": 7}` | The first for an error model, the second for a table |
| `{"cmd": "RESET", "qubits": 3, "shared": true}` | `{"ok": true}` | The group's register. With 0 qubits: as another machine set it up |
| `{"cmd": "GIVE", "qubit": 2, "to": 1}` | `{"ok": true}` | Machine 1 now holds this shared qubit |
| `{"cmd": "SEND", "to": 1, "text": "01"}` | `{"ok": true}` | |
| `{"cmd": "RECEIVE"}` | `{"text": "01"}` | Waits for a message |
| `{"cmd": "VERDICT", "result": "fail", "note": ""}` | None | The run ends |

A line may have up to 1,048,576 letters. At the end of each run the checker stops PROGRAM and the processes that it started. It cannot find one that began a session of its own (`setsid`, as a daemon does): PROGRAM must end that one itself. Run a program that you do not trust in a container.

A bad request gets `{"error": "EINVAL"}`. [teleport.py](tests/teleport.py) is a complete example, and [pair.py](tests/pair.py) one for groups. Software written for `/dev/qpu0` needs a small adapter: [two_shots.py](../demo/nvidia/two_shots.py) speaks both ways.

## Files
| File | Does |
|---|---|
| `__main__.py` | The command line, and the answer in words or JSON |
| `ledger.py` | Reads the records and calculates F, P and U |
| `replay.py` | Plays the simulated device `/dev/qpu0`, and compares each chance |
| `qsim.py` | The exact simulator of quantum gates |
| `run.py` | Starts PROGRAM, serves it, and tries the orders of a group |
| `upgrade.py` | One future of the killed upgrade, as a PROGRAM |
| `whole.py` | The judge of `vx change`. It uses none of the files above |

## The upgrade that is killed
[upgrade.py](upgrade.py) lets the checker run the futures of the killed upgrade again, on a plain x86-64 Linux computer without Virtax. Each run gets a fresh nginx, with its own files, processes and network, and nothing is left behind.

```bash
sudo scripts/repeat-upgrade.sh repeated       # both versions of the shield, 148 futures, three times each
sudo python3 -m checker --models M RECORDS -- python3 -B checker/upgrade.py now STEPS      # one version, already built
```
- It compares **verdicts**. How many connections are cut off depends on which worker process holds them, so 4 of 20 and 16 of 20 both occur for the same future. The raw lines keep every note.
- The upgrade must take exactly the recorded steps. Otherwise that future gets no verdict, and the checker says that it could not be checked.
- It runs the same mission and shield as the recorded run, because those are what is tested. So it finds an effect of Virtax or of the engine, but not a fault in how the mission judges.
- "Agrees" means the same in every run that was made, not that it can never vary.
- It needs root, and nginx and OpenSSL of Ubuntu 24.04. A Mac cannot run it.

## Where it runs
`./run verify` needs no server: the checker calculates every recorded run again that is in `results/app`, and repeats the 450 payment futures. `scripts/explore.sh` has it calculate every engine run on real machines again. `scripts/test-nvidia.sh` can also have it repeat each failed world, and `scripts/test-chip.sh` has it repeat every world.

## The judge of `vx change`
`vx change` changes several machines, all of them or none. [whole.py](whole.py) reads the records of its trials and looks for nine broken rules, such as an answered request that is missing, or a "done" that is not true. The top of the file lists the rules and what the records must have.

```bash
python3 -m checker.whole FOLDER                    # every trial, as JSON
python3 -m checker.whole FOLDER --trial r3-017     # one trial
```
- Exit code 0: every trial passed. 1: a rule is broken. 2: no rule is broken, but something is unknown, or there is no trial.
- **Unknown is never a pass.** A missing file, field or last read makes the trial unknown, and so does a trial that left files but no line in `trials.jsonl`, or a gap in the numbers.
- Each trial says before it begins what it promises. `memory`: the fault comes at a moment for which we promise that memory and connections are kept, and all rules are judged. `no mix`: the moment is random, and lost memory and connections are counted but not judged. The two are reported apart.
- The memory of all four machines is judged, also that of c and d. `memory_of` in the report names the machines that were heard: only `ab` when a trial without a machine c has no `others-NAME.jsonl.gz`.
- It believes the records. An answer that the client did not write down cannot be missed, unless the add is found in a member at the end.
