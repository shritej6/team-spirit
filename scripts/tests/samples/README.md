# Samples of wrong changes

These files answer one question: how many wrong changes in our code do our tests notice, when nobody chose the changes? [sample_changes.py](../sample_changes.py) drew them at random and made each one in a copy of the repository. Then it ran the tests that had run one of the changed lines. Every test here uses simulated machines.

| File | Drawn | Noticed | Missed | Never run |
|---|---|---|---|---|
| `20270101.jsonl` | 160, before new tests were added | 108 (67.5%) | 16 | 36 |
| `20270103.jsonl` | 160, after that | 141 (88.1%) | 16 | 3 |
| `20270104.jsonl` | 160, after that | 140 (87.5%) | 17 | 3 |
| `20270102-stopped.log` | The printed lines of a draw that was stopped after 97 changes | Not counted | | |

The name of a file is the seed of its draw. "Noticed" has two changes in each file after which a test did not end in time.

A missed change is not always a gap in the tests: some changes alter no behaviour. We did not sort these out, so they count as not noticed.

## Fields
Each line of a `.jsonl` file is one change, as JSON.

| Field | Meaning |
|---|---|
| `seed` | The seed of the draw |
| `file` | The changed file |
| `line`, `last` | First and last line of the changed code |
| `kind` | The kind of change, see below |
| `start` | The byte in the file where the changed code begins |
| `from`, `to` | The code before and after the change |
| `end` | What came of it, see below |
| `by` | The test that noticed it, or `null` |
| `near` | How many tests run one of the changed lines |

Lines and bytes are those of the code at the time of the draw. Commit `ea315b1` has the code of the first sample, and `2fb44a4` that of the last two.

| `kind` | The change |
|---|---|
| `left out` | A statement is replaced by `pass` |
| `negated` | A condition is turned into its opposite |
| `turned` | A comparison is turned into its opposite, such as `<` into `>=` |
| `off by one` | `<` becomes `<=`, `>=` becomes `>`, or the other way round |
| `and/or` | `and` becomes `or`, or the other way round |
| `number` | A number is one higher |
| `returned` | Another fixed value is returned: `None`, or the opposite of `True` or `False` |

| `end` | Meaning |
|---|---|
| `noticed` | A test failed, twice in a row |
| `no end` | A test did not end in its time. This counts as noticed |
| `missed` | Tests ran the changed lines, and all passed |
| `never run` | No test runs the changed lines |

## The log
The first line says how many tests there were, and which of them failed without any change. Those were left out. Each further line has the outcome, the place and the kind of one change.

## Make a sample
```sh
python3 scripts/tests/sample_changes.py list 20270104 160            # only prints the draw
python3 scripts/tests/sample_changes.py run 20270104 160 out.jsonl   # takes an hour or more
```
The same seed gives the same draw only from the same code.
