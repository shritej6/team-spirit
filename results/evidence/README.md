# Evidence packages

Made from [this run](https://github.com/shritej6/team-spirit/actions/runs/53070070526) with `python3 -m evidence pack`. [What is in them, and what they cannot show](../../evidence/README.md).

| Package | Result | Id |
|---|---|---|
| [upgrade-now](upgrade-now) | 0 of 53 futures failed | `adc51b6b1f8fa5c2f3b0d9b0622c1858b4131329799a285a6f5c0fda81f168ff` |
| [upgrade-before](upgrade-before) | 33 of 95 futures failed | `f6e16c34278d06f54d1ceeef96b872c68ec27431d4f7da95dc6563f9d0a97489` |

```bash
python3 -m evidence check results/evidence/upgrade-now --id adc51b6b1f8fa5c2f3b0d9b0622c1858b4131329799a285a6f5c0fda81f168ff
```
These two packages were made before the checker could repeat the upgrade, so that check says "not done" in them. It has been repeated since, without Virtax: [every future ended the same](https://github.com/shritej6/team-spirit/actions/runs/53120179613), three times each ([raw lines](../README.md#the-upgrade-killed-at-each-of-its-steps)). To do it again: `sudo scripts/repeat-upgrade.sh DIRECTORY`.
