# Release decision

May this version be released? The answer comes from an [evidence package](../evidence/README.md), a policy and the commit to be released. The [format](../docs/INTERFACES.md#7-release-decision) is in INTERFACES.

```bash
python3 -m release results/evidence/upgrade-now --policy release/upgrade.json --code HEAD \
  --id e769c5f88207a577c4349772fcf4b4530648b78c12f1388f9a87c48af3fca406
```

| Answer | Meaning | Exit code |
|---|---|---|
| `PASS` | The run is complete, it tested the files that the policy names, just as they are in this commit, and it is good enough for the policy | 0 |
| `BLOCK` | The software failed more often than the policy allows | 1 |
| `REVIEW` | A person must look: half a run, something changed or missing, other code, or an error | 2 |

The check asks three questions in this order, and the first that applies gives the answer:

1. **Does the package say anything about this software?** It does not when it is damaged, when the futures did not run on real Virtax machines, or when other code was tested. Then the answer is `REVIEW`.
2. **Did more futures fail than the policy allows?** Then the answer is `BLOCK`. Half a run is enough for this, because more results cannot take a failure away.
3. **Is anything missing for a yes?** Examples are a future without a result, a check that the policy asks for, or the id. Then the answer is `REVIEW`. If nothing is missing, it is `PASS`.

In CI, the exit code is enough: every code but 0 stops the release. [release.yml](../.github/workflows/release.yml) does this for the shield.

The JSON also says what the answer is based on: the policy's own id, the commit, the [check level](../docs/INTERFACES.md#6-evidence-package), and which checks passed, failed and are missing. Add `-- PROGRAM ARGS` to have every future run again without Virtax first; then that must agree too.

- For a `PASS`, what is not known counts as failed. So half a run does not pass.
- A damaged package gives `REVIEW`, not `BLOCK`, because it shows nothing about the software.
- The policy names the code that the upgrade runs: `shield/agent`, `shield/shield.py`, `shield/nginx.py`, `shield/probe.py` and `scripts/build-shield.sh`. When one of these changes, the answer becomes `REVIEW` until the upgrade was tested again and a new package was published.
- No other file does that. The planner and the rehearsal (`shield/plan.py`, `planner.py`, `rehearse.py`, `judge.py`, `virtax.py`) have no part in the upgrade that was tested, so a `PASS` says nothing about them. Nor does it notice a change of the test itself (`demo/upgrade/`, `shield/trial.py`).
- Without `--id` there is no `PASS`: somebody could have written the whole package anew.

`PASS` means that no failure was found at the steps that were tried. It does not mean "safe in production", and it is not a proof that the shield has no fault.

Tests: `python3 -m unittest discover -t . -s release/tests`. They change, double and leave out every single record of the good run, and none of these ever passes. [test_cheat.py](tests/test_cheat.py) tries to get a `PASS` by fraud: forged records, totals, ids, source and levels, cut-off files, a missing checker, and a replay that crashes or lies. It also tries them with an id that the forger chose.

**What still works:** somebody who makes up a whole package without a contradiction, and can also choose the id that we compare with. So take the id from a place that they cannot change.
