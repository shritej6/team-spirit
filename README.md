<div align="center">

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/header-phone-dark.webp"><source media="(max-width: 600px)" srcset="docs/images/readme/header-phone-light.webp"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/header-dark.webp"><img src="docs/images/readme/header-light.webp" alt="Quantum-Ready Cloud. The world cannot go offline to secure its future." width="100%"></picture>

<a href="docs/images/readme/hero-4k.webp"><img src="docs/images/readme/hero.webp" alt="One machine, ninety-five futures. A silver server stands in a dark hall. From one golden point above it, 95 machines spread in an arch. 33 of them, in three groups of eleven, are red: they failed." width="100%"></a>

**Copy a running server. Break each copy in a different way. Change the real one only when every copy passes.**

[Open the demonstration](https://shritej6.github.io/team-spirit/) | [What we built](#what-we-built) | [Evidence](results/README.md) | [Verify it yourself](#verify)

</div>

Team Spirit's entry for the [Virtax Holiday Hackathon 2026](https://virtax.dev/hackathon/). It extends [Virtax](https://github.com/boxd-sh/virtax), which copies whole virtual machines while they run.

<a name="problem"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-i-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-i-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-i-dark.svg"><img src="docs/images/readme/title-i-light.svg" alt="Chapter I. The Cost of Standing Still"></picture>

As quantum computing advances, cloud infrastructure must prepare for a new era of encryption. Yet every upgrade to a running server carries a risk. Connections can break, processes can fail, and a seemingly healthy service can conceal a critical fault.

In our experiments, 3,000 uninterrupted upgrades missed a failure that emerged when the upgrade was interrupted.

<a href="docs/images/readme/looked-alive-4k.webp"><img src="docs/images/readme/looked-alive.webp" alt="The server that looked alive. Above, a web page still answers its visitors. Below, inside the same server, nginx's main process is dead while its two workers continue." width="100%"></a>

*The server that looked alive. In 11 recorded futures, the page still answered although nginx's main process was dead.*

The question is simple. **How do we secure tomorrow without disrupting today?**

<a name="futures"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-ii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-ii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-ii-dark.svg"><img src="docs/images/readme/title-ii-light.svg" alt="Chapter II. The Future Is No Longer Singular"></picture>

What if a running machine could experience tomorrow before tomorrow arrives?

Virtax allows us to preserve an exact moment in a server's execution: its memory, processes, open connections and an unanswered device request. From that single moment, we explore 95 distinct execution scenarios, each starting from the same state and facing a different outcome.

<a href="https://shritej6.github.io/team-spirit/film.html"><img src="docs/images/readme/film.webp" alt="Animation. One running server is saved at a golden point. 95 futures unfold from that point, and 33 of them fail. The view returns to the saved moment." width="100%"></a>

*Each path is one recorded scenario. Click for the film in 4K.*

Every future becomes an experiment. Every failure becomes evidence. Failed machines can be kept, entered and examined.

We can explore the consequences of a critical change before applying it to the original server.

<a name="what-we-built"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iii-dark.svg"><img src="docs/images/readme/title-iii-light.svg" alt="Chapter III. Engineering the Possible"></picture>

At the heart of Virtax, we built a new way for running machines to explore uncertain outcomes: from the machine monitor to the Linux kernel, from a single unanswered request to independently verified futures.

<a href="docs/images/readme/pipeline-4k.webp"><img src="docs/images/readme/pipeline.webp" alt="One request in eight stages: program, our Linux driver, our device in Virtax's machine monitor, the saved machine, copies on two servers, the ledger, an independent checker, and the release decision. Our own parts are gold." width="100%"></a>

*One request, from a program to a decision. Gold marks what we built.*

| What we built | What it does |
|---|---|
| [A device in Virtax's machine monitor](virtax/patches/0001-give-machines-a-quantum-device.patch), Rust | Holds a request open, so that the machine can be saved and copied while it waits |
| [A Linux driver](driver/qpu.c), C | Gives programs the file `/dev/qpu0`. The quantum device behind it is simulated |
| [Faster copies](virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch), Rust | Loads the memory that a copy will write before it is needed |
| [The futures engine](engine/README.md), Python | Gives each copy another answer, and survives its own crash without losing a future |

**Three separate measurements**
- **19 to 34% less time** with our memory patch, in two large tests on three types of processor. [Numbers](results/README.md#why-were-copies-slow-and-what-did-we-change)
- **1,000 futures in 32 seconds** from one saved machine, on two servers. [Numbers](results/README.md#two-servers-and-one-that-loses-its-power)
- **No verdict changed** when one of the two servers was lost in the middle of a run. [Numbers](results/README.md#two-servers-and-one-that-loses-its-power)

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

The flaw was in our own upgrade implementation.

Three thousand uninterrupted upgrades had given us confidence. Stopping the upgrade at every step revealed what those tests had missed. Our Virtax engine then confirmed it on copies of one running machine.

<a href="docs/images/readme/anatomy-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/anatomy-phone.webp"><img src="docs/images/readme/anatomy.webp" alt="The anatomy of a failure. 95 scenarios in order. Steps 30 to 40, 54 to 64 and 78 to 88 failed. Below, the corrected upgrade: 53 scenarios, none failed." width="100%"></picture></a>

*Every cell is one recorded scenario: [before](results/upgrade-killed-before.jsonl) and [after](results/upgrade-killed-now.jsonl). This counts steps. It is not the chance of a failure in real use.*

| | Scenarios | Failed |
|---|---|---|
| Original upgrade | 95 | **33**: 22 cut customers off, 11 lost nginx's main process |
| Corrected upgrade | 53 | **0** |

We investigated the failure, redesigned the upgrade and tested it again. Across all 53 scenarios of the corrected implementation, zero failed. A separate program then repeated all 148 scenarios three times without Virtax, with the same verdicts. [Details](results/README.md#the-upgrade-killed-at-each-of-its-steps)

<a name="quantum"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-v-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-v-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-v-dark.svg"><img src="docs/images/readme/title-v-light.svg" alt="Chapter V. The Convergence of Two Computing Worlds"></picture>

From the quantum processors of IBM to the running machines of Virtax, we bring physical quantum measurements into a classical infrastructure built to explore, reproduce and verify their outcomes.

<a href="docs/images/readme/circuits-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/circuits-phone.webp"><img src="docs/images/readme/circuits.webp" alt="The architecture of quantum possibility. Three logical circuits: Bell, GHZ and repetition. Of 4,096 recorded shots each, 112, 107 and 1 missed the expected result." width="100%"></picture></a>

<a href="docs/images/readme/chip-map-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/chip-map-phone.webp"><img src="docs/images/readme/chip-map.webp" alt="Where the measurements were made. The 156 qubits of ibm_fez and their 176 connections. Gold marks the qubits that ran our three circuits." width="100%"></picture></a>

*Drawn from [our circuits](ibm/circuits.py) and [the recorded measurements](results/ibm-comparison.json). The chip map uses [IBM's published layout](https://github.com/Qiskit/qiskit-ibm-runtime). [IBM's own photo of this processor family](https://www.flickr.com/photos/ibm_research_zurich/54020604001/).*

| Real | Recorded | Simulated |
|---|---|---|
| The Virtax machines, Linux, nginx, the encryption, our driver and the copies | 12,288 measurements of IBM's `ibm_fez`, replayed through classical machines. A replay adds no new measurement | The quantum device in our machines, and all customers |

The IBM experiment is separate. It did not find or repair the nginx flaw, and it is no proof of entanglement. [How it was done](ibm/README.md)

<a name="rehearsal"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vi-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vi-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vi-dark.svg"><img src="docs/images/readme/title-vi-light.svg" alt="Chapter VI. Rehearsing Tomorrow, Protecting Today"></picture>

**Every critical change deserves a rehearsal before it reaches the world that depends on it.**

A server is more than the files stored on its disk. Its identity also lives in its memory, active processes, loaded libraries and open connections. Virtax allows us to preserve that running state and investigate what happens next.

<a href="docs/images/readme/same-disk-4k.webp"><img src="docs/images/readme/same-disk.webp" alt="Same disk, different realities. A freshly restarted server passes 53 of 53 scenarios. A copy of the running server, which still holds the older library in memory, refuses the upgrade in all 27." width="100%"></a>

*Same disk. Different realities.*

In our experiments across 13 server states, two produced different conclusions when tested using a fresh server versus preserved copies of the running machine. In one case, fresh-server testing passed all 53 scenarios. Copies of the running server refused all 27 because nginx still used an older library in memory. That refusal was safe. It came from a limit of our own tool, which we have since removed. [Details](docs/LIVE.md)

Virtax gives us the ability to rehearse a change on the machine as it actually exists, at the moment that matters.

**Where copies help, and where they do not.** Conventional Linux restart-based tests reproduced all 33 failures and were often faster for small, lightweight workloads. However, restarting a server discards its active memory, loaded libraries and existing connections.

| Server, 53 futures | Copies | Plain restarts |
|---|---|---|
| nginx with 20 connections | 23 s | **15 s** |
| nginx with the sessions of 4,000 earlier customers in memory | **30 s** | 119 s |

Our experiments establish where Virtax provides measurable benefits, where conventional testing remains sufficient and why preserving live execution state can be essential to a reliable upgrade. [Measurement](docs/BUSY.md)

<a name="verify"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vii-dark.svg"><img src="docs/images/readme/title-vii-light.svg" alt="Chapter VII. Do Not Trust Us. Verify."></picture>

Every result is open to inspection. The evidence is yours to explore.

<a href="https://shritej6.github.io/team-spirit/"><img src="docs/images/readme/demo.webp" alt="Mission Control, our page in the browser, with the 95 recorded futures of the original upgrade" width="100%"></a>

*[Open the demonstration](https://shritej6.github.io/team-spirit/). Press **Replay**, click a red dot, then open **Before and after**. Nothing to install.*

```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run demo      # opens the recorded runs in your browser
./run verify    # calculates every total again, about a minute
./run doctor    # says what works on your computer, and what is missing
```

You need Python 3.11. To repeat the scenarios of the web server you also need Linux, and for new Virtax runs an x86-64 server with KVM. [All steps](engine/README.md#try-it)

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
<summary><b>How we test our own work, and the known limits</b></summary>

- Each pull request starts real Virtax machines in GitHub Actions.
- We plant 177 wrong changes in our own code. The tests notice all of them. Of wrong changes drawn at random, they noticed about 88%.
- Almost all runs are nested: our machines ran inside the virtual machine of a GitHub runner. So the times are slower than on a real server.
- The [known limits](docs/STATUS.md#known-limits) and [what was tested](docs/VALIDATION.md) have their own pages.
</details>

<details>
<summary><b>What is new here, and related work</b></summary>

All code here was written for the hackathon. The first commit is from 31 December 2026.

We did not invent the idea of copying a running machine to explore what can happen. What we add is the split inside an open device request, a result with exact limits, in which everything that was not run counts as unknown, and a second program that checks it.

Made by others, and used here: [Virtax](https://github.com/boxd-sh/virtax), and [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) with liboqs, which holds the quantum-safe algorithm.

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
