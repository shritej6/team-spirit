# Quantum-ready cloud

**Copy a running server, break every copy in a different way, and change the real one only when all copies pass.**

Team Spirit's entry for the Virtax Holiday Hackathon 2026. Runs on [Virtax](https://github.com/boxd-sh/virtax) 0.1.29, which copies whole virtual machines while they run.

**[Open the recorded runs in your browser](https://shritej6.github.io/team-spirit/)**. Nothing to install.

![Mission Control: one running machine in the middle, 95 copies of it around it, 33 of them failed](docs/images/upgrade-before.png)

## What it does
A web server (nginx) runs, and customers are connected. It needs encryption that is built to resist quantum computers. Nobody may be cut off. What happens if the change stops halfway?

1. **Copy.** Virtax saves the whole machine at one instant: memory, processes, open connections and disk.
2. **Break.** Each copy stops the change at another step. One copy completes it.
3. **Judge.** A second program, which shares no code with the first, calculates the result again.
4. **Change the real server**, only if every copy passed.

We call each copy with its own outcome a **future**.

## What we found
| Test | Result |
|---|---|
| **The change is killed at each of its steps** | In 33 of 95 futures it went wrong, and customers were cut off or the change could not be completed. The fault was in our own code. After the fix: 0 of 53. [Details](results/README.md#the-upgrade-killed-at-each-of-its-steps) |
| **A kill and a power cut from the same instant** | 1,103 machines. The fixed change passed both at every step. A fault that we planted passed all 12 kills and failed 4 of 12 power cuts, so a test that only kills programs does not see it. [Details](docs/POWER.md) |
| **Saved in the middle of a step** | At all 52 steps of the fixed change and all 94 of the older one, each copy held the same half-done state. [Details](docs/INSTANT.md) |
| **Copies of the live server, in 13 states** | The live server was changed only after its copies passed. No customer was cut off without a planted fault. The test found two faults in our own tool, and both are fixed. [Details](docs/LIVE.md) |
| **Ubuntu's own package update, stopped halfway** | 174 instants. No case where a kill and a power cut ended differently. [Details](docs/PACKAGES.md) |
| **A group of machines that send each other messages** | 126 saves of a group. No message was lost, doubled or out of order. [Details](docs/GROUPS.md) |
| **A server loses its power during 1,000 futures** | The other server completed them, with the same verdicts, in three power cuts. [Details](results/README.md) |

33 of 95 counts steps. It is not the chance of a failure in real use: the steps last only a few milliseconds.

## What is real, and what is simulated
- **Real:** the Virtax machines, Linux, nginx, the encryption, the driver and the copies.
- **Simulated:** the quantum device in our machines, and all customers. No run on this page uses a quantum computer.
- **Recorded:** one separate experiment ran on a quantum computer of IBM. We replay its records ([details](ibm/README.md)).
- **Nested:** almost all runs used GitHub's free runners, where machines run inside another virtual machine. So the times are slower than on a real server.

## How it uses Virtax
- **A new device in Virtax's machine monitor** ([patch](virtax/patches/0001-give-machines-a-quantum-device.patch), Rust) with its own [Linux driver](driver/qpu.c) (C). A program asks the device an open question, such as "at which step am I killed?", and waits.
- **The machine is saved while that question is open.** Each copy gets another answer and continues. The program does not see the split.
- **Faster copies.** A [second patch](virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch) loads the memory that a copy will write before it needs it. This took 19 to 34% off the time in our two large tests, on six computers with three types of processor ([numbers](results/README.md#why-were-copies-slow-and-what-did-we-change)).
- **Memory and disk from one instant** make the kill and the power cut comparable.
- **Two servers with one shared disk** ran 1,000 copies of one saved machine in 32 seconds.

## When copies do not help
We ran the same work with copies and with plain restarts. Plain restarts often win:

| Server | Futures | Copies | Plain restarts |
|---|---|---|---|
| nginx with 20 connections | 53 | 23 s | **15 s** |
| nginx with the sessions of 4,000 earlier customers in memory | 53 | **30 s** | 119 s |

- Copies win when the server needs about half a second or more to prepare, and there are many futures ([measurement](docs/BUSY.md)). For a small nginx it also depends on the processor.
- Plain restarts also find the 33 of 95 and the 0 of 53. In 12 of the 13 live states, a fresh start gives the same answer as a copy.
- Copies are necessary to test the server that runs now, with its own memory and connections, and to open a failed future and look inside.

## Try it
You need Python 3.11 and a browser.
```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run demo      # opens the recorded runs: press Replay, or click a red dot
./run verify    # calculates every total again, about a minute
./run doctor    # says what works on your computer, and what is missing
```
`verify` also runs 450 futures of the payment example again on your computer. It does not repeat the web server: that needs Linux.

To make new runs, you need an x86-64 Linux server with KVM. Follow [the steps of the engine](engine/README.md#try-it).

## More examples on the same engine
| Example | Result |
|---|---|
| [A known fault in NVIDIA cudaq-qec](https://github.com/NVIDIA/cudaq-qec/issues/1010), which others reported | If each error has a chance of 1 in 100,000, the second shot is wrong in 0.003994% to 0.004078% of cases. This comes from 1,000 futures |
| 50,000 recorded shots of Google's chip | The failure rate is exactly 397/25,000, the same as from Google's published answers |
| A payment whose messages get lost | A customer is charged twice or told something false in 3.26% of cases without a fix, and in 0 with the full fix. The chances of a lost message are assumed |
| Links of a Valkey cluster break during an election | 74 of 211 cases do not recover. An election must behave like that: it is no fault |

[Every number, its raw data and the run that made it](results/README.md).

## The parts
| Part | What it does |
|---|---|
| [Engine](engine/README.md) | Splits a running machine at an open question, and runs each way that it can go on |
| [Shield](shield/README.md) | Gives a running nginx quantum-safe key exchange without a restart |
| [Checker](checker/README.md) | Calculates every result again. Shares no code with the engine |
| [Evidence](evidence/README.md) and [release check](release/README.md) | Put a run in one folder that anyone can check, and answer PASS, BLOCK or REVIEW |
| [Mission Control](docs/SCREEN.md) | Shows all of it in the browser, live or recorded |

## How we test our own work
- Each pull request starts real Virtax machines in GitHub Actions.
- We plant 175 wrong changes in our own code. The tests notice all of them.
- We also drew wrong changes at random. The tests noticed about 88% of them, and 67.5% before we improved them.
- We write down what does not work: see [Status](docs/STATUS.md).

## What is new
All code here was written for the hackathon. The first commit is from 31 December 2026.

We did not invent the idea of copying a running machine to explore what can happen. What we add is the split inside an open device request, a result with exact limits, in which everything that was not run counts as unknown, and a second program that checks it.

Made by others, and used here: [Virtax](https://github.com/boxd-sh/virtax), and [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) with liboqs, which holds the quantum-safe algorithm.

### Related work
| Work | What it does | What is different here |
|---|---|---|
| [S²E](https://s2e.systems/) | Explores many paths of a software stack in a virtual machine | We split at the answer of a device, and each path has a probability |
| [QisMC](https://arxiv.org/abs/2608.24320) | Checks a model of a Qiskit program | We run the real program with its Linux. We prove no general properties |
| [Ramsauer and Mauerer](https://arxiv.org/abs/2507.19212) | A quantum computer as a device of the operating system | Our device can be copied while a request is open |
| [Plug](https://github.com/yuzuru99/virtax-plug), in this hackathon | Copies a machine in the middle of a disk request | Ours is for quantum results, and adds up probabilities |
| [blackout](https://github.com/swiftbotlabs/blackout) and [badluck](https://github.com/skillmerc/badluck), in this hackathon | Combinations of power cuts of a cluster. Many schedules of one test | Other causes of failure |
| [Hotfix](https://github.com/Oluwatimothy/hotfix) and [Retcon](https://github.com/amdonatusprince/retcon), in this hackathon | Change a running kernel. Change a leaked secret | The shield changes the key exchange of a running server |

We copied no code from any of them. We read their descriptions and not all of their code, so we can have missed something.

## Documents
[Architecture](docs/ARCHITECTURE.md) | [Interfaces](docs/INTERFACES.md) | [Decisions](docs/DECISIONS.md) | [Test your own program](docs/OWN_PROGRAM.md) | [Many saved points](docs/POINTS.md) | [Status](docs/STATUS.md) | [All tests and examples](demo/README.md) | [Scripts](scripts/README.md) | [Contributing](CONTRIBUTING.md)

## Team
Team Spirit: [shritej6](https://github.com/shritej6) and [karriv1508](https://github.com/karriv1508).

## Licence
Our own code is Apache-2.0. The Linux driver and the changes to Virtax have other licences: see [Licensing](docs/LICENSING.md).
