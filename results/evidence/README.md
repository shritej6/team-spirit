# Evidence packages

Made with `python3 -m evidence pack`. [What is in them, and what they cannot show](../../evidence/README.md).

| Package | Result | Run | Id |
|---|---|---|---|
| [upgrade-now](upgrade-now): the shield of today | 0 of 53 futures failed | [1 January, 07:13 CST](https://github.com/shritej6/team-spirit/actions/runs/53143440636) | `e769c5f88207a577c4349772fcf4b4530648b78c12f1388f9a87c48af3fca406` |
| [upgrade-now-1](upgrade-now-1): the first shield with the fix | 0 of 53 futures failed | [31 December](https://github.com/shritej6/team-spirit/actions/runs/53070070526) | `adc51b6b1f8fa5c2f3b0d9b0622c1858b4131329799a285a6f5c0fda81f168ff` |
| [upgrade-before](upgrade-before): the shield before the fix | 33 of 95 futures failed | [the same](https://github.com/shritej6/team-spirit/actions/runs/53070070526) | `f6e16c34278d06f54d1ceeef96b872c68ec27431d4f7da95dc6563f9d0a97489` |

```bash
python3 -m evidence check results/evidence/upgrade-now --id e769c5f88207a577c4349772fcf4b4530648b78c12f1388f9a87c48af3fca406
```
**Why there are two with the fix:** a package names the code that it tested. The shield changed on 1 January: it can now upgrade a server whose libc was updated on the disk ([more](../../docs/LIVE.md#after-the-fix)). So the release check asked for a new test, and got it. The older package was called `upgrade-now` until then. It still gives `PASS` for a release from before the change, and `REVIEW` for one of today.

**Run again without Virtax:** in `upgrade-now`, every future ran twice more on a plain runner and ended the same. The two older packages were made before the checker could do that, so they say "not done". It was done for them later: [every future ended the same](https://github.com/shritej6/team-spirit/actions/runs/53120179613), three times each ([raw lines](../README.md#the-upgrade-killed-at-each-of-its-steps)). To do it again for `upgrade-now` and `upgrade-before`: `sudo scripts/repeat-upgrade.sh DIRECTORY`.
