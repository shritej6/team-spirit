# Quantum-ready cloud

**Team Spirit's entry for the Virtax Holiday Hackathon 2026.**

> See every future of a live system before it happens, and know how likely each failure is.

We take a running machine at the moment when something uncertain happens: a message may get lost, a program may be killed, a qubit may be measured as 0 or 1. We copy the whole machine once for each way it can go, let every copy run on, and add up the exact chances of those that fail.

**It is built on Virtax and cannot run without it.** Virtax saves a machine while it runs, and starts copies that carry on from memory. We added a device to its machine monitor, so that a machine can be saved while a question is still open.

![Mission Control: one running machine in the middle, 95 copies of it around it, 33 of them failed](docs/images/upgrade-before.png)

**It found a real fault in our own work.** Our shield moves a running web server to quantum-safe encryption while customers stay connected. It had passed 3,000 live upgrades without one failure. Then we killed it at each of its 94 steps, in 95 copies of one machine: **33 futures failed.** In 22 of them customers were cut off, and in 11 the server could not be upgraded any more. We fixed it, and now **0 of 53 fail.** The same counts came out on GitHub's runners and on two servers, and our release check says BLOCK for the older version and PASS for the fixed one.

## Try it in a minute
**[Open the recorded runs in your browser](https://shritej6.github.io/team-spirit/)**, with nothing to download. Or on your own computer:

Needs Python 3.11 and a browser. `demo` also works with 3.9, which Macs have. No server, no installing.
```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run demo      # opens real recorded runs: press Replay, or click a red dot
./run verify    # checks them here, about a minute
./run doctor    # says what works on your computer, and what is missing
```
`verify` calculates every total again with a checker that shares no code with the engine. Then it runs 450 of the payment futures again on your computer, and each must end as it did in its Virtax machine. It does not repeat the machines, the driver or the splitting: those need Virtax.

**To make a new run yourself** you need an x86-64 Linux server with KVM. Follow [the steps of the engine](engine/README.md#try-it): they build the driver and the monitor, start a cluster of one server, and split a first machine. Then `./run live ~/driver/qpu.ko` opens [the page](docs/SCREEN.md) that starts new runs. The upgrade needs the shield too, as that guide says.

## What it does with Virtax
- **A new device in the machine monitor.** A [patch](virtax/patches/0001-give-machines-a-quantum-device.patch) in Rust gives each machine `/dev/qpu0`, and we wrote its [Linux driver](driver/qpu.c). A program asks it for an uncertain result, and waits.
- **Machines are captured with that question still open.** The saved machine holds the unanswered request in the device's queue. Each copy asks again and gets another answer, and the software never sees the split.
- **More than 1,000 copies in a minute**, from one point: 1,000 futures take 32 seconds on two servers with one shared disk. Virtax places every copy by itself.
- **A server may lose its power in the middle.** Its unfinished futures start again on the other one. All 1,000 ended with the same verdict, in each of three power cuts.
- **Failed machines are kept.** You open a terminal in one and look at what went wrong, while it still runs.
- **The upgrade is rehearsed on a copy** of the live machine before the live one is touched.

**The quantum device is simulated.** The machines, Linux, the driver, the splitting and the software under test are real.

## What it found
| We asked | Answer |
|---|---|
| Upgrade killed at any step: is a customer cut off? | Before the fix in 33 of 95 futures, now in 0 of 53 |
| Messages get lost: is a customer charged twice, or told something false? | Chance of 3.26% without a fix, 1 in 41,000 with the usual one, 0 with the full one. Worked out by hand: the same. The fault chances are assumed |
| [NVIDIA cudaq-qec #1010](https://github.com/NVIDIA/cudaq-qec/issues/1010): how often is the second shot wrong, if each error has a chance of 1/100,000? | Between 0.003994% and 0.004078%, from 1,000 futures. Random shots would need about 898 million (calculated) |
| One recording of Google's chip, 50,000 shots, through NVIDIA's decoding server, each different shot in a machine of its own | The failure rate is exactly 397/25,000, the same as from Google's published answers |
| Links of a Valkey cluster break during an election | 74 of 211 cases do not heal. That is how an election must behave, and no fault |

[Every number, its raw data and the run that made it](results/README.md).

![The same futures before the fix on the left, and after it on the right](docs/images/before-and-after.png)

## When it does not help
We measured this too. The same program, as copies and as plain restarts: **copies win from a start of about 0.2 seconds.** With a start of 3 seconds they took 19 seconds and restarts 243. With a start of 0.1 seconds restarts won, 8 seconds against 16. And where errors are frequent, random tests do as well.

## The parts
| Part | What it does |
|---|---|
| [Futures engine](engine/README.md) | Splits a running machine at an uncertain result, and calculates how often its software fails |
| [Quantum-safe shield](shield/README.md) | Moves a running nginx with OpenSSL 3.0 to quantum-safe key exchange without a restart |
| [Independent checker](checker/README.md) | Calculates every result again and repeats futures without Virtax. Shares no code with the engine, and the other member wrote it |
| [Evidence](evidence/README.md) and [release check](release/README.md) | One folder for each run that anyone can check, and from it PASS, BLOCK or REVIEW |
| [Mission Control](docs/SCREEN.md) | Shows all of it, live or recorded |

They also work in one machine: the shield upgrades a running nginx, and a quantum program sends its two measured bits through it. All 4 possible futures end right. With one correction left out on purpose, exactly 1/4 fails (`scripts/test-join.sh`).

All parts work on x86-64. [Status](docs/STATUS.md) says what was checked, and where. If the server that holds the shared disk and the engine is lost, the run stops.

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
- [Script of the video](docs/VIDEO.md)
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
