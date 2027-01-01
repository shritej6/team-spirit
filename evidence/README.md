# Evidence package

One folder for each run. It lets a person who does not trust us check the result with Python 3.11 alone: no Virtax, no server, nothing to install. The [format](../docs/INTERFACES.md#6-evidence-package) is agreed.

```bash
python3 -m evidence check results/evidence/upgrade-now          # does every check again
python3 -m evidence check FOLDER --id ID                        # also: is it the package we published?
python3 -m evidence check FOLDER -- PROGRAM ARGS                # also runs every future again, without Virtax
python3 -m evidence pack results/app/RUN FOLDER --where "two servers"   # makes one from a run of the app
python3 -m evidence pack OUT/NAME FOLDER --where "..." --program upgrade --title "..." \
  --commit COMMIT --code shield/agent                           # from a run of scripts/explore.sh
python3 -m unittest discover -t . -s evidence/tests
```

## What is checked
| Check | Finds | Not done when |
|---|---|---|
| `manifest` | A field that is not in the format, another id, or a claim that our own checks do not confirm | |
| `files` | A file that is missing, added or changed by one letter | |
| `records` | A double record, or one without its parent | |
| `totals` | A missing record, or a verdict changed without changing the total too | |
| `chances` | A future with another chance than the run's model gives it | The run kept no model, or asked several questions |
| `steps` | A step of the upgrade at which it was never killed | It is another kind of run |
| `private` | What looks like a key, an address, an id of a machine, or memory | |
| `repeated` | A future that ends otherwise when it runs again without Virtax | No PROGRAM was given |

A check that was not done says so and why. It is never shown as passed.

## What it cannot show
- **Somebody who writes the whole package anew is found only by the id.** Take the id from a place that they cannot change: the log of the run, or [our list](../results/evidence/README.md) in an older commit.
- That the run happened. The package says what was recorded. `repeated` is the only check that runs the software.
- `private` knows what secrets usually look like. It is a net, not a proof. The stronger protection is that only records, models and steps are taken, never the ledger or the logs.
