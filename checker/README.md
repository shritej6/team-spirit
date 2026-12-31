# Independent checker

The futures engine says "this software fails between F and F + U of the time". This program checks that without trusting the engine. It shares no code with it, and needs only Python 3.11 or newer.

```bash
python3 -m checker EXPORT                          # recalculate F, P and U
python3 -m checker --claim 1/2 1/2 0 EXPORT        # also compare with the engine's own totals
python3 -m checker --models models.json EXPORT -- PROGRAM ARGS   # also repeat every verdict
python3 -m unittest discover -t . -s checker/tests
```
Exit code 0: agrees. 1: problems, listed on stderr, and no failure rate is printed. 2: could not check.

## What it checks
1. **The records.** Exact fractions only, no duplicate or missing parents, names that match their answers, no verdict on a world that was split, and answers that never add up to more than 1.
2. **The totals.** It walks the tree with exact fractions. Answers without a record count as unknown.
3. **The worlds, when given PROGRAM.** It runs the software again, twice for each verdict, and plays the quantum device itself. It gives the recorded answers, works out each probability with its own exact simulator, and compares both the probability and the verdict. `--only-failed` skips passed worlds.

## What it cannot find
- **From the records alone:** a missing record, a changed verdict or a probability that is too small. A missing record or a small probability only makes "unknown" larger. Use `--claim` and PROGRAM to find these.
- **Inside Virtax:** step 3 runs the software as a normal process. It does not repeat the machine, the driver or the splitting.
- **Rounding below 1/1,000,000,000** in a measurement is allowed. Some true values, such as (2 + √2)/4 after `H T H`, are not fractions, so the engine must round them. F and P are then exact sums of rounded numbers. `DRAW` must match exactly.

## Format we assumed
[INTERFACES.md](../docs/INTERFACES.md) leaves these open. Shritej should confirm or correct each one.

| Question | Assumed |
|---|---|
| Name of a world | `root:0` is the first answer after the root, and its parent is `root`. Later answers follow a dot |
| Record for the root itself | Optional. `parent` and `answer` are `null`, `p` is `"1"` |
| State of a world that was split | `running` |
| Answers that were never planned | May be left out. They count as unknown |
| Roots in one export | One |
| `DRAW` answer | Sorted error numbers from 0, such as `3,7`, or `none` |
| Error model | JSON: `{"name": ["1/1000", "1/500"]}`, one chance for each error, all independent |

## Software that can be repeated
PROGRAM sends one JSON request per line on stdout and reads one reply per line on stdin. The commands are those of `/dev/qpu0`:

```
{"cmd": "RESET", "qubits": 3}                      -> {"ok": true}
{"cmd": "GATE", "gate": "CX", "qubits": [0, 1]}    -> {"ok": true}     control first
{"cmd": "MEASURE", "qubit": 0}                     -> {"value": 1}
{"cmd": "DRAW", "model": "name"}                   -> {"errors": [3, 7]}
{"cmd": "VERDICT", "result": "fail", "note": ""}   -> no reply, the run ends
```
A bad request gets `{"error": "EINVAL"}`. [teleport.py](tests/teleport.py) is a complete example. Software written for `/dev/qpu0` needs a small adapter, which does not exist yet.
