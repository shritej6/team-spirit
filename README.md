# Quantum-ready cloud

**Team Spirit's entry for the Virtax Holiday Hackathon 2026.**

> Run software that depends on quantum results, check its possible futures, and protect its connections against quantum attacks, on [Virtax](https://github.com/boxd-sh/virtax).

## Try it in a minute
**[Open the recorded runs in your browser](https://shritej6.github.io/team-spirit/)**, with nothing to download. Or on your own computer:

Needs Python 3.11 and a browser. `demo` also works with 3.9, which Macs have. No server, no installing.
```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run demo      # opens real recorded runs: press Replay, or click a red dot
./run verify    # checks them here, half a minute
./run doctor    # says what works on your computer, and what is missing
```
`verify` calculates every total again with a checker that shares no code with the engine. Then it runs 450 of the payment futures again on your computer, and each must end as it did in its Virtax machine. It does not repeat the machines, the driver or the splitting: those need Virtax.

**Status:** all parts below work on x86-64. [Status](docs/STATUS.md) says what was checked, and where.

| Part | What it does | State |
|---|---|---|
| Futures engine | Splits a whole running computer at a random result and calculates how often its software fails | Works on x86-64: [engine](engine/README.md) |
| Quantum-safe shield | Moves a running server to quantum-safe key exchange without a restart | Works for nginx with OpenSSL 3.0: [shield](shield/README.md) |
| Independent checker | Recalculates the engine's result and repeats its worlds without Virtax | Works: [checker](checker/README.md) |
| Test bench | Installs a pinned Virtax and proves that a fork carries on from memory | Works |

**The quantum device is simulated.** The computer, Linux, the driver, the splitting and the software under test are real.

## Both together
`scripts/test-join.sh` runs one real machine in which each half needs the other. The shield upgrades a running nginx to quantum-safe key exchange. A program then teleports the state of a qubit, and its two measured bits travel through that nginx. The machine is copied while the connections are open. All 4 possible worlds end right. With one correction left out on purpose, exactly 1/4 fails.

[Results](results/README.md) has every number, and says when the method does not help.

## What is new
Everything in this repository was made for the hackathon. The first commit is from 31 December 2026. Before that there was only research: no code.

| Made here | Made by others, and used |
|---|---|
| A quantum device in Virtax's machine monitor (Rust), its Linux driver (C), the engine and its ledger (Python) | [Virtax](https://github.com/boxd-sh/virtax) 0.1.29: machines, points and copies |
| The checker, written by the member who did not write the engine | |
| The shield's agent, planner, rehearsal and undo | [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) and liboqs: the quantum-safe algorithm itself |
| The test that repeats NVIDIA's bug [#1010](https://github.com/NVIDIA/cudaq-qec/issues/1010), and Google's recordings through NVIDIA's server | The bug report, cudaq-qec, and [the recordings](https://doi.org/10.5281/zenodo.6804040) |

**To copy a running machine and explore its futures is not our idea.** What we have not found elsewhere is this combination:
1. **The split is inside an open quantum request.** Linux and the program wait in the middle of a real device call, and every copy gets another physically possible answer.
2. **The result is a range, not a sample.** Each world has an exact probability. Failed, passed and unknown must add up to 1, so what was not run is counted as unknown, never as fine.
3. **A second program judges it.** It calculates every probability again, and repeats worlds without Virtax.
4. **The same machine is upgraded while it runs**, and its quantum results travel over the upgraded connection.

## Related work
| Work | What it does | What differs here |
|---|---|---|
| [S²E](https://s2e.systems/) | Explores many paths of a whole software stack in a virtual machine, by symbolic execution | We split at quantum results, and each path has a probability |
| [QisMC](https://arxiv.org/abs/2608.24320) | Checks every behaviour of a Qiskit program in a model | We run the real program with its Linux. We do not prove general properties |
| [Ramsauer and Mauerer](https://arxiv.org/abs/2507.19212) | A quantum computer as a device of the operating system, with a virtual one in QEMU | Theirs is about architecture and timing. Ours can be copied with a request open |
| [Plug](https://github.com/yuzuru99/virtax-plug), in this hackathon | Copies a machine in the middle of a disk request, for power cuts | The closest to our split. Ours is for quantum results, and adds up probabilities |
| [blackout](https://github.com/swiftbotlabs/blackout) and [badluck](https://github.com/skillmerc/badluck), in this hackathon | Every combination of power cuts of a cluster. Many schedules of one test | Other causes of failure |
| [Hotfix](https://github.com/Oluwatimothy/hotfix) and [Retcon](https://github.com/amdonatusprince/retcon), in this hackathon | Change a running kernel. Change a leaked secret in running machines | The shield changes the key exchange of a running TLS server |

We copied no code from any of them. We read their descriptions, not all of their code, so a difference that we missed is our mistake: please tell us.

## Read next
- [Architecture](docs/ARCHITECTURE.md): how the parts work and fail
- [Interfaces](docs/INTERFACES.md): the contracts between the two halves
- [Decisions](docs/DECISIONS.md): what we chose, and why
- [Status and tasks](docs/STATUS.md): who does what
- [Contributing](CONTRIBUTING.md): branches, reviews and checks

## Run the test bench
```bash
scripts/install-single-node.sh        # on an x86-64 Linux server with KVM
export VIRTAX_API=$(cat ~/virtax-one/address) VIRTAX_API_KEY=$(cat ~/virtax-one/.virtax-state/api-key)
scripts/smoke-fork.sh
```
`scripts/local-cluster.sh` builds a cluster on a Mac with an M3 or newer. It runs normal machines only: on Apple silicon, a start from a point crashes the Linux VM ([details](https://github.com/boxd-sh/virtax/issues/2030)).

## Licence
Our own code is Apache-2.0. The Linux driver and the changes to Virtax have other licences: see [Licensing](docs/LICENSING.md).
