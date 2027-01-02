<div align="center">

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/header-phone-dark.webp"><source media="(max-width: 600px)" srcset="docs/images/readme/header-phone-light.webp"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/header-dark.webp"><img src="docs/images/readme/header-light.webp" alt="Quantum-Ready Cloud. The world cannot go offline to secure its future." width="100%"></picture>

<a href="docs/images/readme/hero-4k.webp"><img src="docs/images/readme/hero.webp" alt="One machine, ninety-five futures. A silver server stands in a dark hall. From one golden point above it, 95 machines spread in an arch. 33 of them, in three groups of eleven, are red: they failed." width="100%"></a>

**Rehearse a critical change on copies of the running server, before the real one is touched.**

[**Watch Demo**](https://shritej6.github.io/team-spirit/) · [**Explore Engineering**](#what-we-built) · [**Verify Results**](#verify)

| Result | What was tested |
|---:|:---|
| **3,000** | [uninterrupted upgrades](results/README.md#1000-live-upgrades) succeeded |
| **33 of 95** | [scenarios failed](results/README.md#the-upgrade-killed-at-each-of-its-steps) when we interrupted our original upgrade |
| **0 of 53** | [scenarios failed](results/README.md#the-upgrade-killed-at-each-of-its-steps) after the correction |
| **1,000** | [futures](results/README.md#two-servers-and-one-that-loses-its-power) of a small test program ran across two servers in 32 seconds |

</div>

- **The problem.** An upgrade can succeed thousands of times and still break a server when it is interrupted.
- **Why Virtax.** It saves a whole running machine and starts copies from that exact moment.
- **What we engineered.** A device inside Virtax's machine monitor, its Linux driver, and an engine that gives every copy a different future.
- **What we found.** A flaw in our own upgrade to post-quantum encryption, which 3,000 successful runs had not shown.
- **Check it yourself.** `./run verify` checks eight recorded runs again, with both nginx results, in about a minute.

The machines, the server and the encryption are real. The quantum device `/dev/qpu0` is simulated: it gives each copy a different answer, here the step at which the upgrade is stopped.

Team Spirit's entry for the [Virtax Holiday Hackathon 2026](https://virtax.dev/hackathon/).

<a name="problem"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-i-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-i-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-i-dark.svg"><img src="docs/images/readme/title-i-light.svg" alt="Chapter I. The Cost of Standing Still"></picture>

As quantum computing advances, cloud infrastructure must prepare for a new era of encryption. Yet every upgrade to a running server carries a risk. Connections can break, processes can fail, and a seemingly healthy service can conceal a critical fault.

<a href="docs/images/readme/looked-alive-4k.webp"><img src="docs/images/readme/looked-alive.webp" alt="The server that looked alive. Above, a web page still answers its visitors. Below, inside the same server, nginx's main process is dead while its two workers continue." width="100%"></a>

*The server that looked alive. In 11 recorded futures, the page still answered although nginx's main process was dead.*

The question is simple. **How do we secure tomorrow without disrupting today?**

<a name="futures"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-ii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-ii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-ii-dark.svg"><img src="docs/images/readme/title-ii-light.svg" alt="Chapter II. The Future Is No Longer Singular"></picture>

What if a running machine could experience tomorrow before tomorrow arrives?

Virtax allows us to preserve an exact moment in a server's execution: its memory, processes, open connections and an unanswered device request. From that single moment, we explore 95 distinct execution scenarios, each starting from the same state and facing a different outcome.

<a href="https://shritej6.github.io/team-spirit/"><img src="docs/images/readme/film.webp" alt="Animation. One running server is saved at a golden point. 95 futures unfold from that point, and 33 of them fail. The view returns to the saved moment." width="100%"></a>

*Each line leads to one recorded scenario. Click to explore the recorded run.*

Every future becomes an experiment. Every failure becomes evidence. Failed machines can be kept, entered and examined.

<a name="what-we-built"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iii-dark.svg"><img src="docs/images/readme/title-iii-light.svg" alt="Chapter III. Engineering the Possible"></picture>

At the heart of Virtax, we built a new way for running machines to explore uncertain outcomes: from the machine monitor to the Linux kernel, from a single unanswered request to independently verified futures.

<a href="docs/images/readme/pipeline-4k.webp"><img src="docs/images/readme/pipeline.webp" alt="One request in eight stages: program, our Linux driver, our device in Virtax's machine monitor, the saved machine, copies on two servers, the ledger, an independent checker, and the release decision. Our own parts are gold." width="100%"></a>

*One request, from a program to a decision. Gold marks what we built.*

### Our Contributions to Virtax

Virtax already saves running machines, starts copies from memory and places them on servers. **During the hackathon we built what is below.**

| We built | What it makes possible |
|---|---|
| **A device in the machine monitor**, Rust | A running machine can ask a question that has more than one answer. [Patch 1](virtax/patches/0001-give-machines-a-quantum-device.patch), [recorded test](docs/VALIDATION.md#a-machine-copied-with-its-question-open) |
| **Save and restore with the request still open** | The machine is saved in the middle of its question, and every copy asks it again. We use the hooks that Virtax offers to devices. [Patch 1](virtax/patches/0001-give-machines-a-quantum-device.patch), [recorded test](docs/VALIDATION.md#a-machine-copied-with-its-question-open) |
| **A Linux driver**, C | Programs use `/dev/qpu0` like any other file. [Source](driver/qpu.c), [recorded test](docs/VALIDATION.md#a-machine-that-is-copied-while-it-runs) |
| **The futures engine**, Python | Each copy gets another answer and goes its own way. Killed at random, the engine loses no future. [Source](engine/README.md), [kill test](docs/VALIDATION.md#the-engine-killed-at-random) |
| **Faster copies**, Rust | 19 to 34% less time than copies without it, in our two large workloads, on six runners with three types of processor. [Patch 2](virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch), [benchmark](results/README.md#why-were-copies-slow-and-what-did-we-change) |
| **One run across two servers** | 1,000 futures of a small test program in 32 seconds. When one server lost its power, the run took 62.5 seconds, and every verdict stayed the same. [Setup](scripts/install-two-servers.sh), [power cuts](results/README.md#two-servers-and-one-that-loses-its-power) |
| **An independent checker and a release gate**, Python | A second program calculates the result again. Missing evidence never counts as a pass. [Checker](checker/README.md), [gate](release/README.md), [packages](results/evidence/README.md) |

We also built the [shield](shield/README.md), which gives a running nginx a post-quantum key exchange without a restart.

**Not ours:** Virtax itself, Linux, nginx, OpenSSL, and [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) with liboqs, which supplies the post-quantum algorithm.

<details>
<summary><b>The code that makes it possible: three short pieces</b></summary>

**Rust, in the machine monitor.** When the machine is stopped to be saved, the request has no answer. It stays open, and each copy asks it again.
```rust
fn ask(&self, question: serde_json::Value) -> End {
    let number = self.engine.answered();
    match self.engine.ask(&self.stop, number, question) {
        None => End::Open,
        Some(Answer::Value(value)) => {
            self.engine.set_answered(number + 1);
            End::Done(value)
        }
```
[Complete patch](https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L1271-L1278)

**C, in the Linux kernel.** The driver hands over the request and waits. The machine can be copied while it does.
```c
error = virtqueue_add_sgs(qpu->vq, both, 1, 1, qpu, GFP_KERNEL);
if (error)
    return error;
qpu->open = true;
virtqueue_kick(qpu->vq);
return qpu_settle(qpu);
```
[Complete driver](https://github.com/shritej6/team-spirit/blob/main/driver/qpu.c?plain=1#L98-L103)

**Python, in the engine.** Each new future starts from the same saved point.
```python
def fork(point: str, name: str, again: bool) -> str:
    machine = self.virtax.fork(point, name, again)
    began.append(machine)  # others of the group do this at the same time
    return machine

try:
    called = names(world.run, len(split.points))
    machines = self._members.each(fork, split.points, called, [world.tries > 1] * len(called))
```
[Complete engine](https://github.com/shritej6/team-spirit/blob/main/engine/conductor.py?plain=1#L407-L414)
</details>

<a name="discovery"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iv-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iv-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iv-dark.svg"><img src="docs/images/readme/title-iv-light.svg" alt="Chapter IV. What Success Failed to Reveal"></picture>

**The flaw was in our own upgrade implementation.**

Three thousand upgrades on plain Linux had succeeded, and none of them had been interrupted. The original upgrade made nginx run our calls one by one, and put nginx back at the end. If it was stopped before that, nginx crashed. An upgrade that always runs to its end never shows this.

So we stopped it at every step, each time in its own copy of one running machine.

<a href="docs/images/readme/anatomy-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/anatomy-phone.webp"><img src="docs/images/readme/anatomy.webp" alt="The anatomy of a failure. 95 scenarios in order. Steps 30 to 40, 54 to 64 and 78 to 88 failed. Below, the corrected upgrade: 53 scenarios, none failed." width="100%"></picture></a>

*Every bar is one recorded scenario: [before](results/upgrade-killed-before.jsonl) and [after](results/upgrade-killed-now.jsonl).*

| Interrupted at | Failed | What happened |
|---|---|---|
| Steps 30 to 40 | 11 | nginx's main process died. Pages still loaded, but the upgrade could not run again |
| Steps 54 to 64 | 11 | Worker 1 crashed, and its customers were cut off |
| Steps 78 to 88 | 11 | Worker 2 crashed, and its customers were cut off |

**33 failures: 11 lost the main process, and 22 lost connections.** They come from one design mistake, not from 33 separate bugs.

**The correction.** nginx now loads our code by itself after one short entry, so the upgrade can be stopped at each of its steps. This also takes fewer steps: 52 in place of 94. With one uninterrupted control, that makes 53 scenarios in place of 95. **None of them failed.**

**The check.** All 148 scenarios were run again three times on plain Linux, without Virtax. Every verdict was the same. In 2,400 extra tries of step 30 alone, 25 passed, probably because our check was too quick. [Details](results/README.md#the-upgrade-killed-at-each-of-its-steps)

> 33 of 95 counts the steps that we tested. It is not the chance of a failure in real use: these steps last only milliseconds.

<a name="quantum"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-v-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-v-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-v-dark.svg"><img src="docs/images/readme/title-v-light.svg" alt="Chapter V. The Convergence of Two Computing Worlds"></picture>

From the quantum processors of IBM to the running machines of Virtax, we bring physical quantum measurements into a classical infrastructure built to explore, reproduce and verify their outcomes.

<a href="docs/images/readme/circuits-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/circuits-phone.webp"><img src="docs/images/readme/circuits.webp" alt="The architecture of quantum possibility. Three logical circuits: Bell, GHZ and repetition. Of 4,096 recorded shots each, 112, 107 and 1 missed the expected result." width="100%"></picture></a>

<a href="docs/images/readme/chip-map-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/chip-map-phone.webp"><img src="docs/images/readme/chip-map.webp" alt="Where the measurements were made. The 156 qubits of ibm_fez and their 176 connections. Gold marks the qubits that ran our three circuits." width="100%"></picture></a>

*Drawn from [our circuits](ibm/circuits.py) and [the recorded measurements](results/ibm-comparison.json). The chip map uses [IBM's published layout](https://github.com/Qiskit/qiskit-ibm-runtime). [IBM's own photo of this processor family](https://www.flickr.com/photos/ibm_research_zurich/54020604001/).*

| Part | What it is |
|---|---|
| Post-quantum encryption | **Real.** nginx agrees on keys with X25519 and ML-KEM-768 combined ([shield](shield/README.md)) |
| Measurements of IBM's `ibm_fez` | **Real, and recorded once.** Bell, GHZ and repetition circuits, 4,096 shots each, 12,288 in total ([original record](results/ibm-physical/original.json), [collection code](ibm/collect.py)) |
| `/dev/qpu0` in our machines | **Simulated.** It hands each copy one answer |
| Copies and replay in Virtax | **Real machines, classical computing** |

**How the replay works.** The three circuits gave 26 different outcomes. Each one is read and judged in its own Virtax machine, and counts as often as IBM measured it. The replay gives exactly the recorded error rates: 112, 107 and 1 of 4,096. It adds no new measurement.

**The quantum computer itself was not cloned.** The IBM experiment is separate: it did not find or repair the nginx flaw, and it is no proof of entanglement. [How it was done](ibm/README.md)

<a name="rehearsal"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vi-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vi-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vi-dark.svg"><img src="docs/images/readme/title-vi-light.svg" alt="Chapter VI. Rehearsing Tomorrow, Protecting Today"></picture>

**Every critical change deserves a rehearsal before it reaches the world that depends on it.**

### Why Virtax?

> **A fresh machine reproduces the configuration. Virtax reproduces the moment.**

A running server also lives in its memory, processes, loaded libraries and open connections. We tested 13 states of a live server, each on copies and on a fresh start from the same disk.

**In one state, a change of the configuration was not finished.** The fresh nginx could not start, so it could not test the upgrade at all. The copies of the running server passed all 53 scenarios, and the live server was then upgraded. (`nginx -t` also finds such a configuration, but not whether the upgrade works.)

<a href="docs/images/readme/same-disk-4k.webp"><img src="docs/images/readme/same-disk.webp" alt="Same disk, different realities. A freshly restarted server passes 53 of 53 scenarios. A copy of the running server, which still holds the older library in memory, refuses the upgrade in all 27." width="100%"></a>

*Same disk. Different realities. In our first test, after an update of the library libc on the disk, the fresh server passed and the copies refused the upgrade. The cause was a limit of our own tool, which we then removed.*

In the other states, both ways agreed. [All 13 states](docs/LIVE.md)

**Where plain restarts are enough.** They also find all 33 failures, and for a small server they are often faster. Copies can win when there are many futures and a server takes long to prepare:

| nginx, 53 futures | Copies | Plain restarts |
|---|---|---|
| 20 open connections | 22.9 s | **15.3 s** |
| 400 open connections | **29.5 s** | 37.8 s |

Most of this preparation is work of our own test customers, and faster ones would help the restarts. [Measurement and limits](docs/BUSY.md)

### Safety by Design

Two programs rehearse a change. [`rehearse.py`](shield/rehearse.py) tries a plan on one copy of the live server. [Our live test](docs/LIVE.md) also stops the upgrade at every step.

- **Isolated.** The copies have no way out to the real network, so they never meet a real customer.
- **Counted again by another program.** In the live test, the checker calculates the result again. It shares no code with the engine.
- **Unknown means no.** In the live test, one failed or unknown scenario stops the change.
- **Checked again.** If the live server changed after it was copied, nothing is applied. In `rehearse.py`, about 0.2 seconds remain between this last look and the change.
- **Reversible.** New connections are tested after the change. If a test fails, the shield switches back.

This is a hackathon prototype for one kind of nginx, not a product for production. [Known limits](docs/STATUS.md#known-limits)

<a name="verify"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vii-dark.svg"><img src="docs/images/readme/title-vii-light.svg" alt="Chapter VII. Do Not Trust Us. Verify."></picture>

Every result is open to inspection. The evidence is yours to explore.

<a href="https://shritej6.github.io/team-spirit/"><img src="docs/images/readme/demo.webp" alt="Mission Control, our page in the browser, with the 95 recorded futures of the original upgrade" width="100%"></a>

### Level 1. Look, in your browser

[**Open the demonstration**](https://shritej6.github.io/team-spirit/), press **Replay**, click a red dot, then open **Before and after**. These are recorded runs, and nothing needs to be installed.

### Level 2. Check, on your computer

You need Git and Python 3.11 or newer, on Linux or a Mac.

```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run verify
```

After about a minute, the last line must say `All agree. Complete: all 8 recorded runs were checked.` This calculates the totals of these runs again from their [raw records](results/app), compares the files with their published checksums, and runs 450 payment futures again. **It does not repeat the nginx upgrade or start any Virtax machine.**

### Level 3. Repeat, on your own server

You need an x86-64 Linux server with KVM and 16 GB of memory. `./run doctor` says what is missing. Then [build and install our version of Virtax](engine/README.md#try-it), build the shield and its older version [as in this workflow](.github/workflows/build-shield.yml), and run [the killed upgrade](scripts/test-upgrade.sh). Expected: 33 of 95 before the correction, and 0 of 53 after it. [GitHub runs this test too](.github/workflows/split.yml), and [here is a recorded run](https://github.com/shritej6/team-spirit/actions/runs/53070070526).

<details>
<summary><b>More experiments on the same engine</b></summary>

| Example | Result |
|---|---|
| [A known fault in NVIDIA cudaq-qec](https://github.com/NVIDIA/cudaq-qec/issues/1010), which others reported | If each error has a chance of 1 in 100,000, the second shot is wrong in 0.003994% to 0.004078% of cases. This comes from 1,000 futures |
| 50,000 recorded shots of Google's chip | The failure rate is exactly 397/25,000, the same as from Google's published answers |
| A payment whose messages get lost | A customer is charged twice or told something false in 3.26% of cases without a fix, and in 0 with the full fix. The chances of a lost message are assumed |
| Links of a Valkey cluster break during an election | 74 of 211 cases do not recover. An election must behave like that: it is no fault |

[Every number, its raw data and the run that made it](results/README.md).
</details>

<details>
<summary><b>How we test our own work</b></summary>

- Each pull request starts real Virtax machines in GitHub Actions.
- We plant 177 wrong changes in our own code. The tests notice all of them. Of wrong changes drawn at random, they noticed about 88%.
- Almost all runs are nested: our machines ran inside the virtual machine of a GitHub runner. So the times are slower than on a real server.
- [What was tested](docs/VALIDATION.md), with every fault that we found.
</details>

<details>
<summary><b>What is new here, and related work</b></summary>

All code here was written for the hackathon. The first commit is from 31 December 2026.

We did not invent the idea of copying a running machine to explore what can happen. What we add is the split inside an open device request, a result with exact limits, in which everything that was not run counts as unknown, and a second program that checks it.

| Work | What it does | What is different here |
|---|---|---|
| [S²E](https://s2e.systems/) | Explores many paths of a software stack in a virtual machine | We split at the answer of a device, and each path has a probability |
| [QisMC](https://arxiv.org/abs/2608.24320) | Checks a model of a Qiskit program | We run the real program with its Linux. We prove no general properties |
| [Ramsauer and Mauerer](https://arxiv.org/abs/2507.19212) | A quantum computer as a device of the operating system | Our device can be copied while a request is open |
| [Plug](https://github.com/yuzuru99/virtax-plug), in this hackathon | Copies a machine in the middle of a disk request | Ours is for quantum results, and adds up probabilities |
| [blackout](https://github.com/swiftbotlabs/blackout) and [badluck](https://github.com/skillmerc/badluck), in this hackathon | Combinations of power cuts of a cluster. Many schedules of one test | Other causes of failure |
| [Hotfix](https://github.com/Oluwatimothy/hotfix) and [Retcon](https://github.com/amdonatusprince/retcon), in this hackathon | Change a running kernel. Change a leaked secret | The shield changes the key exchange of a running server |

We copied no code from any of them. We read their descriptions and not all of their code, so we can have missed something.
</details>

<details>
<summary><b>All documents</b></summary>

[Architecture](docs/ARCHITECTURE.md) | [Interfaces](docs/INTERFACES.md) | [Decisions](docs/DECISIONS.md) | [Shield](shield/README.md) | [Checker](checker/README.md) | [Evidence](evidence/README.md) | [Release check](release/README.md) | [Mission Control](docs/SCREEN.md) | [Test your own program](docs/OWN_PROGRAM.md) | [Examples](demo/README.md) | [Scripts](scripts/README.md) | [Contributing](CONTRIBUTING.md) | [Security](SECURITY.md) | [Changelog](CHANGELOG.md)
</details>

<a name="end"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-viii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-viii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-viii-dark.svg"><img src="docs/images/readme/title-viii-light.svg" alt="Chapter VIII. Tomorrow, Rehearsed"></picture>

The world cannot go offline to secure its future.

**Built on Virtax. Proven through evidence. By Team Spirit.**

[shritej6](https://github.com/shritej6) and [karriv1508](https://github.com/karriv1508) | Our code is Apache-2.0. The driver and the changes to Virtax have [other licences](docs/LICENSING.md)
