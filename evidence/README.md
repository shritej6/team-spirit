# Evidence package

An evidence package is one folder with the records of one run. With it, a person who does not trust us can check the result. This needs Python 3.11 and nothing else: no Virtax and no server. A **future** is one world of the run: one copy of the machine, with its own random answers. The [format](../docs/INTERFACES.md#6-evidence-package) is in INTERFACES.

```bash
python3 -m evidence check results/evidence/upgrade-now          # does every check again
python3 -m evidence check FOLDER --id ID                        # also: is it the package we published?
python3 -m evidence check FOLDER -- PROGRAM ARGS                # also runs every future again, without Virtax
python3 -m evidence pack results/app/RUN FOLDER --where "two servers" \
  --kind live --limit "Two servers, one kind of machine"        # makes one from a run of the app
python3 -m evidence pack OUT/NAME FOLDER --where "..." --program upgrade --title "..." \
  --commit COMMIT --code shield/agent --kind live --limit "..." # from a run of scripts/explore.sh
python3 -m evidence pack PACKAGE FOLDER --commit COMMIT --kind live --limit "..."   # packs an older package anew
python3 -m unittest discover -t . -s evidence/tests
```

Add `--parallel N` to run N futures at one time, when PROGRAM allows it. [pack-upgrade.sh](../scripts/pack-upgrade.sh) packs the killed upgrade anew with every future run again.

## Where a run comes from
Format 2 says which machines ran (`--kind`), at which commit, with which Virtax (`--virtax`), on what (`--cpus`, `--memory-gib`, `--nested`), how many at a time (`--at-once`), and what the run does not show (`--limit`). `--kind` and `--limit` must be given. What you leave out is written as "not noted", so leave out what you do not know. Nobody checks these words: they are the maker's.

## What is checked
| Check | Finds | Not done when |
|---|---|---|
| `manifest` | A field that is not in the format, another id, or a claim that our own checks do not confirm | |
| `files` | A file that is missing, added or changed by one letter. Only `.DS_Store`, which a Mac makes on its own, is left out, and the answer says so | |
| `records` | A double record, or one without its parent | |
| `totals` | A missing record, or a verdict changed without changing the total too | |
| `chances` | A future with another chance than the run's model gives it | The run kept no model, or asked several questions |
| `steps` | A step of the upgrade at which it was never killed, or a result that its own note contradicts, such as "passed" with customers cut off | It is another kind of run |
| `private` | What looks like a key, an address, an id of a machine, or memory | |
| `repeated` | A future that ends otherwise when it runs again without Virtax. One that does so only sometimes `varies` | No PROGRAM was given, or it could not run |

A check that was not done says so and why. It is never shown as passed. The calculations are those of the [independent checker](../checker/README.md), which shares no code with the engine.

## What the levels mean
The checks together give one word, the **level**. It is the level that *you* reached, not the one that the maker claims.

| Level, lowest first | What it tells you |
|---|---|
| `structure` | The package is whole, and its records fit together. Nobody confirmed the totals |
| `arithmetic` | The failure rate also follows from the records: it was calculated again. The software did not run again |
| `application replayed` | Every future with a result also ran again as an ordinary program, and ended the same. This needs PROGRAM |
| `machine reproduced` | The same in new Virtax machines. No check gives this yet, so a package that claims it is refused |

Two words are no level. `inconsistent`: something is missing, was changed, or contradicts itself. `not supported`: this version does not know the format.

## What it cannot show
- **Somebody who writes the whole package anew is found only by the id.** Take the id from a place that they cannot change: the log of the run, or [our list](../results/evidence/README.md) in an older commit.
- That the run happened. The package says what was recorded. `repeated` is the only check that runs the software.
- A note is held against its result for the killed upgrade only. For the other missions, the notes are not read.
- `private` knows what secrets usually look like. It can miss one. The stronger protection is that only records, models and steps are taken, never the ledger or the logs.
