# Working agreement for coding agents

Each member works with their own Claude Code, and both work on this repository at the same time. Both follow this file.

## Goal
Entry for the Virtax Holiday Hackathon. Final hand-in target: 2 January 2027, 15:30 CST (rules deadline 16:59 CST).
The project is the quantum-ready cloud: a futures engine and a quantum-safe shield. Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/INTERFACES.md](docs/INTERFACES.md) before you write code. No new ideas: a change of scope needs both people. Private research stays outside this repository.

## Before any work
1. `git fetch`, then read `docs/STATUS.md`.
2. Claim one task there with the name of your member (Shritej or Venkata), branch and files.
3. Do not edit files that the other agent has claimed.

## Two agents, one repository
- Each agent uses its own branch (`claude/<topic>` for Shritej, `venky-<topic>` for Venkata) in its own git worktree, never the same checkout.
- Never force push, and never rewrite the other agent's commits.
- Changes reach `main` through a pull request. The other half reviews it and a person merges, with one exception: Shritej allowed Claude (31 December) to merge its own pull requests without a review when every check passes and the work did what it planned. A failure or a change to `docs/INTERFACES.md` still needs a person.
- Finish by updating `docs/STATUS.md`: what is done, how it was checked, what is next.
- The local cluster is shared. Prefix every machine, disk, point and network with your name, and remove only your own.

## Where to run
| Place | Use for | Forks |
|---|---|---|
| Local cluster on the Mac (`scripts/local-cluster.sh`) | Normal machines, images, SDK code, captures | **Never.** A start from a point crashes the VM |
| GitHub runner (`fork smoke test` workflow) | Every fork test, public proof | Yes |
| boxd machine, region `fra` (`scripts/install-single-node.sh`) | Long runs, and two servers (`scripts/install-two-servers.sh`) | Yes |

## Engineering rules
- Run `scripts/check.sh` before each pull request.
- Do not change `docs/INTERFACES.md` alone: the other half depends on it.
- Say that the quantum device is simulated. Never claim quantum speed, or to be the first.
- Virtax is pinned to 0.1.29 for the cluster, `vx` and SDK. Nobody upgrades it alone.
- Report only numbers that a script in this repository produced. Keep the raw results. Mark them "nested".
- A failed test is reported as failed.
- Every feature has a test, and every safety check has a planted fault that must trip it.
- Functions up to 40 lines, files up to 500 lines.

## Never commit
`.local-cluster/`, `.virtax-state/`, API keys, org ids, or private planning notes.
