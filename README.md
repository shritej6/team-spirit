# Quantum-ready cloud

**Team Spirit's entry for the Virtax Holiday Hackathon 2026.**

> Try a risky change on exact copies of a running server, before you make it on the real one.

**No quantum computer is used here.** "Quantum-ready" means encryption that is built to resist one. The device that our machines ask for uncertain results is **simulated**. The machines, Linux, nginx, the driver and the copies are real.

## One server, one risky change
A web server is running, and customers are connected. It needs a new, quantum-safe encryption, and nobody may be cut off. What if the change is killed halfway?

1. **Copy it while it runs.** Virtax saves the whole running machine: memory, processes and open connections. Each of the 94 steps of the change gets a machine of its own, and in one more the change is left alone.
2. **Kill the change at another step in each copy.** In **33 of 95** it went wrong. In 22 of them customers were cut off, and in 11 the main process of nginx died, so the change could never be finished.
3. **Open a copy that failed.** It still runs, so you can look inside it with a terminal.
4. **Fix it, and do it all again.** Now **0 of 53** fail. The fixed change has fewer steps.
5. **Rehearse on a copy of the live server, then change the live one.** The copy has no way out to the network. A plan that would lock out older customers was refused, and the live server stayed as it was. The good plan passed on the copy, and only then was it used on the live server. A connection that had been open all along kept answering.

![Mission Control: one running machine in the middle, 95 copies of it around it, 33 of them failed](docs/images/upgrade-before.png)

**The fault was real, and it was in our own code.** 3,000 normal upgrades, 1,000 with each of three versions, had not found it. Our release check says BLOCK for the older version and PASS for the fixed one.

**33 of 95 counts steps. It is not the chance of a failure in real life:** the steps last only a few milliseconds, and nobody knows how often an upgrade is killed.

Steps 1 to 4 and step 5 are two separate tests, both on real Virtax machines. In the first, the 20 customers are programs in the same machine, so each copy holds both ends of every connection. In the second, the live server is a test nginx with one connection held open. No real customers were involved. [Results of the first](results/README.md#the-upgrade-killed-at-each-of-its-steps), and [of the second](results/README.md#the-rehearsal-on-a-copy-of-the-live-server).

![The same futures before the fix on the left, and after it on the right](docs/images/before-and-after.png)

## Why copy a running machine?
- **You rehearse on the server that you have.** A test server that was just started is a different one: it does not have the live server's memory, processes and open connections. Our rehearsal copies the live machine with all of that, and it is the part that cannot be done by starting again.
- **Every copy begins at the same instant.** Only the step at which the change is killed differs, so that is what made the difference.
- **A failure stays there to look at.** The first three machines that fail are kept running.
- **Nothing has to start again.** This saves time only when the start is slow or there are many cases: see [when it does not help](#when-it-does-not-help).

**What does not need Virtax:** the counts of the killed upgrade. We also got 33 of 95 and 0 of 53 with a fresh nginx for each step, on plain Linux. That confirms the result. The rehearsal on a live machine, the failed machines that stay open, and the splitting below do need it.

## Try it in a minute
**[Open the recorded runs in your browser](https://shritej6.github.io/team-spirit/)**, with nothing to download. Or on your own computer:

Needs Python 3.11 and a browser. `demo` also works with 3.9, which Macs have. No server, no installing.
```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run demo      # opens real recorded runs: press Replay, or click a red dot
./run verify    # checks them here, about a minute
./run doctor    # says what works on your computer, and what is missing
```
`verify` calculates every total again with a checker that shares no code with the engine. Then it runs 450 of the payment futures again on your computer, and each must end as it did in its Virtax machine. It does not repeat the web server, the machines, the driver or the splitting: those need Linux or Virtax.

**To make a new run yourself** you need an x86-64 Linux server with KVM. Follow [the steps of the engine](engine/README.md#try-it): they build the driver and the monitor, start a cluster of one server, and split a first machine. Then `./run live ~/driver/qpu.ko` opens [the page](docs/SCREEN.md) that starts new runs. The upgrade needs the shield too, as that guide says.

## What it does with Virtax
- **The upgrade is rehearsed on a sealed copy** of the live machine ([code](shield/virtax.py)): saved while it runs, started from memory on a network of its own, and always removed.
- **A new device in the machine monitor.** A [patch](virtax/patches/0001-give-machines-a-quantum-device.patch) in Rust gives each machine `/dev/qpu0`, and we wrote its [Linux driver](driver/qpu.c). A program asks it an open question, such as "at which step am I killed?", and waits.
- **Machines are saved with that question still open.** The saved machine holds the unanswered request in the device's queue. Each copy asks again and gets another answer, and the software never sees the split.
- **1,000 copies from one saved machine in 32 seconds**, on two servers with one shared disk. Virtax places every copy by itself.
- **A server may lose its power in the middle.** Its unfinished futures start again on the other one. All 1,000 ended with the same verdict, in each of three power cuts.

## More examples of the same engine
The web server is our main story. These show that the engine also runs other software, and there it can add up exact chances.

| We asked | Answer |
|---|---|
| [NVIDIA cudaq-qec #1010](https://github.com/NVIDIA/cudaq-qec/issues/1010), a bug that others reported: how often is the second shot wrong, if each error has a chance of 1/100,000? | Between 0.003994% and 0.004078%, from 1,000 futures. Random shots would need about 898 million (calculated). The report shows that the fault exists. We add how often it strikes, also where random tests would hardly ever meet it |
| One recording of Google's chip, 50,000 shots, through NVIDIA's decoding server, each different shot in a machine of its own | The failure rate is exactly 397/25,000, the same as from Google's published answers |
| A payment whose messages get lost: is a customer charged twice, or told something false? | Chance of 3.26% without a fix, 1 in 41,000 with the usual one, 0 with the full one. Worked out by hand: the same. We put the faults in, and their chances are assumed. This small shop starts fast, so it does not need Virtax: `./run verify` repeats it without |
| Links of a Valkey cluster break during an election | 74 of 211 cases do not heal. That is how an election must behave, and no fault. Copies were about 1.3 times faster than the best setting of restarts, with about 60% of the processor time: a small gain |

[Every number, its raw data and the run that made it](results/README.md).

## When it does not help
Copies cost time too. We ran the same program both ways, as copies and as plain restarts, on GitHub runners with 4 CPUs:

| Futures | The program is ready after | Copies | Restarts |
|---|---|---|---|
| 200 | 0.1 s | 16 s | **8 s** |
| 200 | 0.3 s | **16 s** | 24 s |
| 200 | 3 s | **19 s** | 243 s |
| 20 | 0.3 s | 5.5 to 8.4 s | **2.2 to 2.7 s** |

**With 200 futures, copies win from a start of about 0.2 seconds. With only 20, and a start of 0.3 seconds, they lose.** We did not measure how many futures it takes in between. And where errors are frequent, random tests do as well.

## The parts
| Part | What it does |
|---|---|
| [Quantum-safe shield](shield/README.md) | Moves a running nginx with OpenSSL 3.0 to quantum-safe key exchange without a restart, after a rehearsal on a copy |
| [Futures engine](engine/README.md) | Splits a running machine at an uncertain result, and runs every way it can go on |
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
