<div align="center">

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/header-phone-dark.webp"><source media="(max-width: 600px)" srcset="docs/images/readme/header-phone-light.webp"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/header-dark.webp"><img src="docs/images/readme/header-light.webp" alt="Quantum-Ready Cloud. The world cannot go offline to secure its future." width="100%"></picture>

<a href="docs/images/readme/hero-4k.webp"><img src="docs/images/readme/hero.webp" alt="One machine, ninety-five futures. A silver server stands in a dark hall. From one golden point above it, 95 machines spread in an arch. 33 of them, in three groups of eleven, are red: they failed." width="90%"></a>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-promise-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-promise-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-promise-dark.svg"><img src="docs/images/readme/line-promise-light.svg" alt="Rehearse a critical change on copies of the running server, before the real one is touched." width="100%"></picture>

<a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-demo-dark.svg"><img src="docs/images/readme/button-demo-light.svg" alt="Watch Demo" width="242"></picture></a>
<a href="#what-we-built"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-engineering-dark.svg"><img src="docs/images/readme/button-engineering-light.svg" alt="Explore Engineering" width="242"></picture></a>
<a href="#verify"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-verify-dark.svg"><img src="docs/images/readme/button-verify-light.svg" alt="Verify Results" width="242"></picture></a>

<a href="results/README.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-results-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-results-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-results-dark.svg"><img src="docs/images/readme/band-results-light.svg" alt="3,000 uninterrupted upgrades passed. 33 of 95 futures failed before the fix. 0 of 53 futures failed after the fix. 1,000 test futures ran on two servers in 32 seconds." width="100%"></picture></a>

</div>

<a name="what-it-does"></a>

<table>
<tr>
<td width="24%" valign="top"><b>The problem</b></td>
<td>An upgrade can succeed thousands of times and still break a server when it is interrupted.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Why Virtax</b></td>
<td>Virtax saves a whole running machine, with its memory and open connections, and starts copies from that exact moment. We call each way in which the machine can go on a <b>future</b>. <a href="#copies-or-restarts">Plain restarts</a> find the same 33 failures, and are faster for a small server. With the sessions of 4,000 earlier customers, copies took 30 seconds and restarts 119.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>What we built</b></td>
<td>A device inside Virtax's machine monitor, its Linux driver, and an engine that gives every copy a different answer. In our main test, the answer is the step at which an upgrade is killed.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>What we found</b></td>
<td>A flaw in our own upgrade to post-quantum key exchange, which 3,000 successful runs had not shown.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Who it is for</b></td>
<td>Teams that must change a server while people are connected to it. If a restart disturbs nobody, a restart is simpler.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Check it yourself</b></td>
<td><code>./run verify</code> checks eight recorded runs again, with both nginx results, in about a minute.</td>
</tr>
</table>

*Quantum-ready* means prepared for the day when quantum computers can break today's key exchange. The servers and the encryption here are real; the quantum device `/dev/qpu0` is simulated. The 1,000 futures ran a small test program. Made for the [Virtax Holiday Hackathon 2026](https://virtax.dev/hackathon/).

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-judges-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-judges-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-judges-dark.svg"><img src="docs/images/readme/sub-judges-light.svg" alt="For Judges" align="top"></picture>

<table>
<tr>
<td width="24%" valign="top"><b>What the rules ask</b></td>
<td><a href="#what-it-does">What it does</a> | <a href="#run-it">How to run it</a> | <a href="#what-is-new">What is new</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>How it is judged</b></td>
<td><a href="#contributions">What it does with Virtax</a> | <a href="#hard-problems">How hard the problem is</a> | <a href="#quality">How well it is built</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>With one minute</b></td>
<td><a href="https://shritej6.github.io/team-spirit/">Open the demonstration</a> and follow its tour. It needs only a browser.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>With five minutes</b></td>
<td>Run <code>./run verify</code>, and read <a href="#failure-windows">the three failure windows</a>.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Reading the code</b></td>
<td><a href="https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L893">The device</a>, and how a question stays open while the machine is saved. <a href="engine/ledger.py">The ledger</a>, which is written before any answer is given. <a href="shield/agent/inject.c">The routine inside nginx</a>. <a href="checker/upgrade.py">The check without Virtax</a>.</td>
</tr>
</table>

<br>

<a name="problem"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-i-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-i-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-i-dark.svg"><img src="docs/images/readme/title-i-light.svg" alt="Chapter I. The Cost of Standing Still. Security demands change. The connected world demands continuity."></picture>

Encrypted data that is recorded today can be decrypted later, once quantum computers are strong enough. [CISA, the NSA and NIST](https://www.nccoe.nist.gov/sites/default/files/2023-08/quantum-readiness-fact-sheet.pdf) warned of this in 2023. In October 2026, NIST set the dates after which its standards deprecate, and then disallow, the RSA and elliptic-curve methods behind most secure connections.

<p align="center"><a href="https://csrc.nist.gov/pubs/ir/8547/final"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-scale-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-scale-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-scale-dark.svg"><img src="docs/images/readme/band-scale-light.svg" alt="29.2% of websites run nginx. RSA and elliptic curves are deprecated after 2030 and disallowed after 2035." width="100%"></picture></a><br><sub>Sources: <a href="https://csrc.nist.gov/pubs/ir/8547/final">NIST IR 8547</a>, and <a href="https://w3techs.com/technologies/details/ws-nginx">W3Techs</a> on 2 January 2027, of websites whose web server is known.</sub></p>

So running servers need a new key exchange, while visitors are connected. A test that lets the change finish shows nothing of what happens when it is interrupted halfway. The result can be a server that looks healthy and is not:

<p align="center"><a href="docs/images/readme/looked-alive-4k.webp"><img src="docs/images/readme/looked-alive.webp" alt="The server that looked alive. Above, a web page still answers its visitors. Below, inside the same server, nginx's main process is dead while its two workers continue." width="90%"></a><br><sub>In 11 recorded futures, <a href="results/upgrade-repeated-before.jsonl">the page still answered</a> although nginx's main (master) process was dead.</sub></p>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-question-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-question-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-question-dark.svg"><img src="docs/images/readme/line-question-light.svg" alt="How do we secure tomorrow without disrupting today?" width="100%"></picture>

<br>

<a name="futures"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-ii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-ii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-ii-dark.svg"><img src="docs/images/readme/title-ii-light.svg" alt="Chapter II. The Future Is No Longer Singular. One running machine. One preserved moment. Ninety-five possible futures."></picture>

Virtax captures a running virtual machine while a device request remains pending. Each restored copy receives a different answer, so we can examine many execution paths from one initial state.

1. **Ask.** A test program in the machine asks `/dev/qpu0` at which step to kill the nginx upgrade.
2. **Save.** Before any answer, Virtax saves the machine: memory, processes, 20 open connections, disk and the open request.
3. **Copy.** Virtax starts 94 isolated copies from that moment, and each copy sends the request again.
4. **Answer.** Each copy is told a different one of the 94 steps. The saved machine goes on without a kill. That makes 95 futures.
5. **Record.** Each future reports whether nginx and its connections survived, and whether the upgrade can still be finished.

<p align="center"><a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/images/readme/film-still.webp"><img src="docs/images/readme/film.webp" alt="Animation. One running server is saved at a golden point. 95 futures unfold from that point, and 33 of them fail. The view returns to the saved moment." width="90%"></picture></a><br><sub>Each line leads to one recorded future. Select the film to explore the run.</sub></p>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-stands-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-stands-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-stands-dark.svg"><img src="docs/images/readme/sub-stands-light.svg" alt="What Virtax Makes Possible" align="top"></picture>

<p align="center"><a href="docs/ARCHITECTURE.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/foundation-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/foundation-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/foundation-dark.svg"><img src="docs/images/readme/foundation-light.svg" alt="What we built, and the ability of Virtax that carries it. 95 futures: it starts copies from memory. An open question: it lets a device save its state. A rehearsal: it saves a running machine. Two servers: it places copies on servers." width="100%"></picture></a><br><sub>Gold: what we built. Silver: the ability of Virtax that carries it.</sub></p>

Virtax could save the machine before each of the 52 steps of our corrected upgrade. CRIU, which saves processes on ordinary Linux, could save nginx at 28. At the other 24 our upgrade was holding nginx as a debugger does, a limit that CRIU's documents state. [The comparison](docs/INSTANT.md)

<br>

<a name="what-we-built"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iii-dark.svg"><img src="docs/images/readme/title-iii-light.svg" alt="Chapter III. Engineering the Possible. From the Linux kernel to independently verified futures."></picture>

<p align="center"><a href="docs/images/readme/pipeline-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/pipeline-phone.webp"><img src="docs/images/readme/pipeline.webp" alt="One request in eight stages: program, Linux driver, device in the machine monitor, saved machine, copies on two servers, ledger, independent checker, release decision. We built the driver, the device, the ledger, the checker and the release decision." width="90%"></picture></a><br><sub>One request, from a program to a decision. Gold marks what we built.</sub></p>

<a name="contributions"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-contributions-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-contributions-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-contributions-dark.svg"><img src="docs/images/readme/sub-contributions-light.svg" alt="Our Contributions to Virtax" align="top"></picture>

Virtax already saves running machines, starts copies and places them on servers. We wrote two main patches for its machine monitor, version 0.1.29, and a [small third one](virtax/patches/0003-log-a-refusal-once.patch) for its log. The rest is built around them.

<table>
<tr>
<td width="20%" valign="top" rowspan="2"><b>Inside Virtax</b><br><sub>Rust</sub></td>
<td><b>A device whose question has more than one answer.</b> A machine can be saved while the question is open.<br><a href="virtax/patches/0001-give-machines-a-quantum-device.patch">Patch 1</a> | <a href="docs/VALIDATION.md#a-machine-copied-with-its-question-open">Test</a></td>
</tr>
<tr>
<td><b>Less work in later copies.</b> They get the memory pages that they will write before they run. On six runners, 53 and 95 futures took 19 to 34% less time; 6 futures gained almost nothing.<br><a href="virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch">Patch 2</a> | <a href="results/README.md#why-were-copies-slow-and-what-did-we-change">Benchmark</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="1"><b>Linux kernel</b><br><sub>C</sub></td>
<td><b>A driver.</b> Programs use <code>/dev/qpu0</code> like any other file.<br><a href="driver/qpu.c">Source</a> | <a href="docs/VALIDATION.md#a-machine-that-is-copied-while-it-runs">Test</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="4"><b>Engine</b><br><sub>Python</sub></td>
<td><b>A ledger written before any answer is given.</b> Killed six times at random, the engine lost no future.<br><a href="engine/README.md">Source</a> | <a href="docs/VALIDATION.md#the-engine-killed-at-random">Kill test</a></td>
</tr>
<tr>
<td><b>One run across two servers.</b> When one server was restarted without warning, 1,000 futures took 62.5 seconds instead of 32.3, with the same verdicts. The server with the engine and the shared disk must stay.<br><a href="scripts/install-two-servers.sh">Setup</a> | <a href="results/README.md#two-servers-and-one-that-loses-its-power">Loss of a server</a></td>
</tr>
<tr>
<td><b>A kill and a power cut, from one instant.</b> One copy keeps its memory, another has only the disk. The corrected upgrade passed both at all 159 instants.<br><a href="docs/POWER.md">1,103 machines</a></td>
</tr>
<tr>
<td><b>Several machines, saved with messages under way.</b> None of 843 messages, sent through our engine, was lost or doubled.<br><a href="docs/GROUPS.md">Method and limits</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="1"><b>Decision</b><br><sub>Python</sub></td>
<td><b>A separate checker and a release gate.</b> Missing evidence never counts as a pass.<br><a href="checker/README.md">Checker</a> | <a href="release/README.md">Gate</a> | <a href="results/evidence/README.md">Evidence</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="1"><b>Web server</b><br><sub>C, Python</sub></td>
<td><b>The shield.</b> It gives a running nginx a post-quantum key exchange for new connections, without a restart. Certificates stay as they are, so authentication is not yet post-quantum.<br><a href="shield/README.md">Source</a> | <a href="results/README.md#1000-live-upgrades">1,000 upgrades with each of five versions</a></td>
</tr>
</table>

Virtax, Linux, nginx and OpenSSL are not ours. The post-quantum algorithm comes from [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) with liboqs.

<a name="what-is-new"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-new-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-new-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-new-dark.svg"><img src="docs/images/readme/sub-new-light.svg" alt="What Is New" align="top"></picture>

**Everything in this repository was written for the hackathon.** The first commit is from 31 December 2026.

- **A device whose open question can have many answers.** The machine is copied with the question, and each answer can have an exact probability.
- **A result that says what is not known.** A future that did not run, or gave no verdict, counts as unknown and never as a pass.
- **A second program that checks the first.** It shares no code with the engine.
- **A live change of encryption, killed at each of its steps** in copies of one running server.

We did not invent copying a running machine to explore what can happen. In this hackathon, [Plug](https://github.com/yuzuru99/virtax-plug) also copies a machine during an open device request.

<details>
<summary><b>Related work, and what is different here</b></summary>

| Related work | What is different here |
|---|---|
| [S²E](https://s2e.systems/)<br>Explores many paths of a software stack in a virtual machine | We split at the answer of a device, and each path has a probability |
| [QisMC](https://arxiv.org/abs/2608.24320)<br>Checks a model of a Qiskit program | We run the real program with its Linux. We prove no general properties |
| [Ramsauer and Mauerer](https://arxiv.org/abs/2507.19212)<br>A quantum computer as a device of the operating system | Our device is simulated too. We copy the whole machine while a request is open |
| [Plug](https://github.com/yuzuru99/virtax-plug), in this hackathon<br>Copies a machine in the middle of a request to a disk or another device | Our answers have probabilities, and we add up the results with their limits |
| [blackout](https://github.com/swiftbotlabs/blackout) and [badluck](https://github.com/skillmerc/badluck), in this hackathon<br>Combinations of power cuts of a cluster. Many schedules of one test | Other causes of failure |
| [Hotfix](https://github.com/Oluwatimothy/hotfix) and [Retcon](https://github.com/amdonatusprince/retcon), in this hackathon<br>Change a running kernel. Change a leaked secret | Hotfix also rehearses on a copy. We change the key exchange of a running server, and kill the change at each of its steps |

We copied no code from any of them. We read their descriptions and not all of their code, so we can have missed something.
</details>

<a name="hard-problems"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-hard-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-hard-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-hard-dark.svg"><img src="docs/images/readme/sub-hard-light.svg" alt="Four Hard Problems" align="top"></picture>

<table>
<tr>
<td width="24%" valign="top"><b>Copy a machine in the middle of a question</b></td>
<td>An open request must be neither lost nor answered twice. At a save, our device steps back by one place in its queue, as if it had never taken the request. Every copy finds it there and asks again.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Change the key exchange of a live process</b></td>
<td>OpenSSL 3.0 reads its list of methods only when nginx loads its configuration. Our library, loaded into the running nginx, exchanges that list. It first looks for the list in an OpenSSL context of its own, and refuses unless exactly one place matches.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Survive a kill at any step</b></td>
<td>We killed the upgrade at each step, and then the second try at each of its steps: 1,677 pairs. Every time, a third try finished, and no customer was cut off.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Know that the result is right</b></td>
<td>A checker that shares no code with the engine adds up the records again, and repeats the nginx futures without Virtax. Both use one test for pass and fail, so a mistake in it would escape them.</td>
</tr>
</table>

<a name="quality"></a>

<p align="center"><a href="docs/VALIDATION.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-quality-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-quality-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-quality-dark.svg"><img src="docs/images/readme/band-quality-light.svg" alt="1,258 lines added to Virtax. More than 1,000 automatic tests. 177 of 177 planted mistakes caught. 0 of 1,677 double kills failed." width="100%"></picture></a><br><sub>And 996 lines of tests in Virtax. Of wrong changes drawn at random, our tests noticed about 88%.</sub></p>

<details>
<summary><b>The code that makes it possible: three short pieces</b></summary>

**Rust, in the machine monitor.** The machine is being saved, and the request has no answer yet. The device steps back by one place, so every copy finds the request again.
```rust
End::Open => {
    // As if never taken: whoever goes on from here asks again.
    queue.set_next_avail(queue.next_avail().wrapping_sub(1));
    return Ok(());
}
```
[Complete patch](https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L1146-L1150)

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

**C, in the shield.** One call sends nginx into our routine. Before it, nginx runs as it did. After it, nginx finishes and returns by itself.
```c
r.rip = libc->room; r.rbx = at; r.rsp = at; r.orig_rax = -1; r.eflags = 0x202;
if (ptrace(PTRACE_SETREGS, pid, 0, &r)) return "could not set its registers";
ptrace(PTRACE_CONT, pid, 0, 0);
```
[Complete tool](https://github.com/shritej6/team-spirit/blob/main/shield/agent/inject.c?plain=1#L289-L291)
</details>

<br>

<a name="discovery"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iv-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iv-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iv-dark.svg"><img src="docs/images/readme/title-iv-light.svg" alt="Chapter IV. What Success Failed to Reveal. Three thousand successful upgrades. One hidden flaw. Thirty-three failures."></picture>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-flaw-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-flaw-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-flaw-dark.svg"><img src="docs/images/readme/line-flaw-light.svg" alt="The flaw was in our own upgrade." width="100%"></picture>

Three versions of our upgrade had each passed 1,000 uninterrupted runs on plain Linux. We then killed the upgrade before each of its 94 steps, each time in a separate copy of one running machine. A step is one action of the upgrade, such as writing a file or setting the registers of a process.

<p align="center"><a href="docs/images/readme/anatomy-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/anatomy-phone.webp"><img src="docs/images/readme/anatomy.webp" alt="The anatomy of a failure. 95 futures in order. Steps 30 to 40, 54 to 64 and 78 to 88 failed. Below, the corrected upgrade: 53 futures, none failed." width="90%"></picture></a><br><sub>Every solid bar is one recorded future, <a href="results/upgrade-killed-before.jsonl">before</a> and <a href="results/upgrade-killed-now.jsonl">after</a>. Outlines and dots mark steps that no longer exist.</sub></p>

<a name="failure-windows"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-windows-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-windows-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-windows-dark.svg"><img src="docs/images/readme/sub-windows-light.svg" alt="Three Failure Windows" align="top"></picture>

<table>
<tr><th align="left" width="24%">Killed before step</th><th align="left">What happened</th></tr>
<tr><td><b>30 to 40</b></td><td>The main process died. Its workers still served pages, so a check that only asks for a page sees nothing wrong.</td></tr>
<tr><td><b>54 to 64</b></td><td>The first worker crashed, and its customers were cut off.</td></tr>
<tr><td><b>78 to 88</b></td><td>The second worker crashed, and its customers were cut off.</td></tr>
</table>

One design mistake caused all 33. The original tool used <code>ptrace</code>, the debugger interface of Linux, to make each nginx process run three calls. If the tool was killed in between, the process returned to address 0 and crashed.

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-correction-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-correction-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-correction-dark.svg"><img src="docs/images/readme/sub-correction-light.svg" alt="The Correction" align="top"></picture>

The corrected tool gives nginx one short routine, which makes all the calls and returns by itself. Each of the three processes now needs 9 steps where it needed 23. That leaves 52 steps, and 53 futures with the one that is not killed. None failed.

All 148 futures, 95 and 53, ran three more times on plain Linux, with the same verdicts. One doubt remains: of 2,400 extra tries of the original step 30, 25 passed. These are probably false passes, because a crashed process can look alive while Linux reports the crash. We corrected that check, but never caught one in the act. [Details](docs/INSTANT.md)

The number 33 of 95 counts tested futures. It is not the chance of a failure in real use, where these steps last milliseconds.

<br>

<a name="quantum"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-v-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-v-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-v-dark.svg"><img src="docs/images/readme/title-v-light.svg" alt="Chapter V. The Convergence of Two Computing Worlds. 12,288 physical measurements. 26 distinct circuit outcomes. One execution engine."></picture>

A quantum measurement can have more than one outcome, and our engine was built to follow each one. In the nginx test, we chose the answers. Here, they are results recorded on a real quantum computer.

<table>
<tr>
<td width="24%" valign="top"><b>Real</b></td>
<td><b>Hybrid key exchange.</b> New connections agree on keys with X25519 and ML-KEM-768 together, if the client supports it. <a href="shield/README.md">Shield</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Real, used once</b></td>
<td><b>IBM's <code>ibm_fez</code>,</b> a quantum computer with 156 qubits. On 1 January 2027 it ran three small circuits, 4,096 times each. Bell missed the expected result 112 times, GHZ 107 times and repetition once. <a href="results/ibm-physical/original.json">Original record</a> | <a href="ibm/collect.py">Collection code</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Simulated</b></td>
<td><b>The device <code>/dev/qpu0</code></b> inside our machines. In this replay, it tells each copy which recorded result to read. <a href="virtax/patches/0001-give-machines-a-quantum-device.patch">Patch</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Classical</b></td>
<td><b>The copies and the replay.</b> Virtax copies whole machines, and they judge the recorded results. No quantum state is copied. <a href="ibm/README.md">How it was done</a></td>
</tr>
</table>

<p align="center"><a href="docs/images/readme/chip-map-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/chip-map-phone.webp"><img src="docs/images/readme/chip-map.webp" alt="Where the measurements were made. The 156 qubits of ibm_fez and their 176 connections. Gold marks the qubits that ran our three circuits." width="90%"></picture></a><br><sub>Drawn from <a href="ibm/circuits.py">our circuits</a> and the qubit numbers in <a href="results/ibm-physical/original.json">IBM's record</a>. The layout is <a href="https://github.com/Qiskit/qiskit-ibm-runtime">published by IBM</a>, with <a href="https://www.flickr.com/photos/ibm_research_zurich/54020604001/">a photo of this family</a>.</sub></p>

<details>
<summary><b>The three circuits, and what a miss means</b></summary>

<p align="center"><a href="docs/images/readme/circuits-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/circuits-phone.webp"><img src="docs/images/readme/circuits.webp" alt="The architecture of quantum possibility. Three logical circuits: Bell, GHZ and repetition. Of 4,096 recorded shots each, 112, 107 and 1 missed the expected result." width="90%"></picture></a><br><sub>The circuits as we wrote them. IBM's software translated them into the gates of its chip.</sub></p>

- **Bell** prepares two qubits that should read the same. A miss: they differ.
- **GHZ** is the same test with three qubits. A miss: they are not all equal.
- **Repetition** stores a 1 in three qubits and lets the majority decide. A miss: the majority is wrong.
</details>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-replay-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-replay-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-replay-dark.svg"><img src="docs/images/readme/sub-replay-light.svg" alt="How the Replay Works" align="top"></picture>

The 12,288 measurements hold only 26 different outcomes. Each is judged once, in its own Virtax machine, and counts as often as IBM measured it. Added up, they give exactly the recorded rates, as they must if the engine loses nothing.

This tests our engine with real measured data. It shows no quantum advantage: a laptop could read the same records. The quantum computer was not cloned, and it neither found nor repaired the nginx flaw. Each qubit was read in only one basis, so the results do not prove entanglement.

<br>

<a name="rehearsal"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vi-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vi-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vi-dark.svg"><img src="docs/images/readme/title-vi-light.svg" alt="Chapter VI. Rehearsing Tomorrow, Protecting Today. Rehearse the change before it reaches the running server."></picture>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-why-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-why-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-why-dark.svg"><img src="docs/images/readme/sub-why-light.svg" alt="Why Virtax?" align="top"></picture>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/quote-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/quote-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/quote-dark.svg"><img src="docs/images/readme/quote-light.svg" alt="A fresh machine reproduces the configuration. Virtax reproduces the moment." width="100%"></picture>

A running server also lives in its memory, its loaded libraries and its open connections. We compared copies with a fresh start in 13 states of a live server. Two states differed at first, one of them through a limit of our own tool, which we removed. One difference remains: a server whose configuration was only half changed.

<a href="docs/LIVE.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-moment-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-moment-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-moment-dark.svg"><img src="docs/images/readme/band-moment-light.svg" alt="Fresh start from the same disk: did not start. Copies of the running server: 53 of 53 passed." width="100%"></picture></a>

The live server was then upgraded, and no customer was cut off. `nginx -t` also finds such a configuration, but cannot say whether the upgrade works. In no state did the copies find a lost connection that a fresh start had missed. [All 13 states](docs/LIVE.md)

<details>
<summary><b>The state that was our own fault</b></summary>

In our first test, after an update of the library libc on the disk, the fresh server passed and the copies refused the upgrade. The cause was a limit of our own tool, which we then removed. In the other 11 states, both ways agreed from the start.

<p align="center"><a href="docs/images/readme/same-disk-4k.webp"><img src="docs/images/readme/same-disk.webp" alt="Same disk, different realities. A freshly restarted server passes 53 of 53 futures. A copy of the running server, which still holds the older library in memory, refuses the upgrade in all 27." width="90%"></a></p>
</details>

<a name="copies-or-restarts"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-restarts-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-restarts-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-restarts-dark.svg"><img src="docs/images/readme/sub-restarts-light.svg" alt="Copies or Restarts?" align="top"></picture>

Plain restarts also find all 33 failures. They must prepare the server again for every future, while copies need it prepared only once. So restarts win when a server is ready quickly, and copies win when it has much to remember. With the sessions of 4,000 earlier customers in its memory, 53 futures took **30.0 seconds with copies and 118.5 with restarts**.

<p align="center"><a href="docs/BUSY.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/chart-busy-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/chart-busy-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/chart-busy-dark.svg"><img src="docs/images/readme/chart-busy-light.svg" alt="Time for 53 futures in eight states of the server. Restarts win with 20 and 100 open connections. Two states are ties. Copies win with 400 and 1,600 connections, and with 1,000 and 4,000 earlier customers, where they take 30.0 seconds and restarts 118.5." width="100%"></picture></a><br><sub>Shorter is faster. Bars are medians of three runs; thin lines go from the fastest to the slowest. The third and fourth states are ties.</sub></p>

About two thirds of the preparation is work of our own test customers, and faster customers would favour restarts. In this test, copies also used more memory. [Measurement and limits](docs/BUSY.md)

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-safety-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-safety-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-safety-dark.svg"><img src="docs/images/readme/sub-safety-light.svg" alt="Safety by Design" align="top"></picture>

[`rehearse.py`](shield/rehearse.py) tries a plan on one copy of the live server. [Our live test](docs/LIVE.md) also kills the upgrade at every step.

- **Isolated.** The copies have no way out to the real network.
- **Unknown means no.** In the live test, one failed or unknown future stops the change, and so does a checker that disagrees.
- **Checked again.** If the live server changed after the copy, nothing is applied. In `rehearse.py`, about 0.2 seconds remain between this last look and the change.
- **Reversible.** New connections are tested after the change. If a test fails, the shield switches back.

During the save, each outside customer waited once, for 105 to 195 milliseconds. This is a prototype for nginx 1.24 with OpenSSL 3.0 on x86-64, and not ready for production. Almost all our Virtax runs were nested in the virtual machines of GitHub. [Known limits](docs/STATUS.md#known-limits)

<br>

<a name="verify"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vii-dark.svg"><img src="docs/images/readme/title-vii-light.svg" alt="Chapter VII. Do Not Trust Us. Verify. Every recorded outcome can be independently checked."></picture>

<p align="center"><a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/images/readme/demo-still.webp"><img src="docs/images/readme/demo.webp" alt="Screen recording of Mission Control. One running server becomes 95 futures, shown as dots. 33 turn red, in three groups of eleven steps, and the release decision is BLOCK." width="90%"></picture></a><br><sub>A screen recording of Mission Control, our demo page. It replays a recorded run, not at its real speed. The page calls futures copies.</sub></p>

<a name="run-it"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-levels-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-levels-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-levels-dark.svg"><img src="docs/images/readme/sub-levels-light.svg" alt="Three Levels of Verification" align="top"></picture>

<table>
<tr>
<td width="24%" valign="top"><b>1. Explore</b><br><sub>In the browser</sub></td>
<td><a href="https://shritej6.github.io/team-spirit/"><b>Open the demonstration</b></a> and follow its short tour. Then click a red dot, or open <b>Before and after</b>. These are recorded runs.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>2. Verify</b><br><sub>About a minute</sub></td>
<td><p>Run the three lines under this table, with Git and Python 3.11 or newer, on Linux or a Mac. The last line must say:</p><p><code>All agree. Complete: all 8 recorded runs were checked.</code></p><p>This adds up the <a href="results/app">raw records</a> again, compares published checksums, and reruns 450 payment futures. Then it changes one failed future to passed on purpose, and the checker must find it. It does not repeat the nginx upgrade or start a Virtax machine.</p></td>
</tr>
<tr>
<td width="24%" valign="top"><b>3. Reproduce</b><br><sub>On GitHub, no server needed</sub></td>
<td><p><a href="https://github.com/shritej6/team-spirit/fork">Fork this repository</a>. In your fork, open <b>Actions</b>, allow workflows, choose <b>split</b>, and press <b>Run workflow</b>. It needs no key.</p><p>The job <b>upgrade</b> starts real Virtax machines and kills the upgrade at every step. Expect <code>"failed":"33/95"</code> before the correction, and then:</p><p><code>PASS: 52 steps, and nobody is cut off when the upgrade is killed at any of them</code></p><p><a href="https://github.com/shritej6/team-spirit/actions/runs/53070070526">One of our runs</a>. The other jobs are further tests, and some take longer.</p></td>
</tr>
</table>

```sh
git clone https://github.com/shritej6/team-spirit
cd team-spirit
./run verify
```

<details>
<summary><b>Run it on your own server</b></summary>

Use a fresh x86-64 server with Ubuntu, KVM, 16 GB of memory and Linux 6.17 or newer, which Virtax needs. The scripts install packages and Virtax, and add firewall rules.

```sh
PATH="$(scripts/install-build-tools.sh ~/zig):$PATH"
scripts/fetch-virtax.sh ~/virtax
scripts/build-vmm.sh ~/virtax
scripts/build-driver.sh "$(scripts/prepare-kernel.sh ~/virtax ~/kernel)" ~/driver
scripts/install-single-node.sh
sudo scripts/install-vmm.sh ~/virtax/target/release/virtax-vmm
export VIRTAX_API=$(cat ~/virtax-one/address) VIRTAX_API_KEY=$(cat ~/virtax-one/.virtax-state/api-key)
scripts/test-split.sh ~/driver/qpu.ko
```

The last line runs a small program in every possible future. To start runs from the demo page, use `./run live ~/driver/qpu.ko`. `./run doctor` says what is missing.

For the killed upgrade, build the shield and its older version on Ubuntu 24.04 [as in this workflow](.github/workflows/build-shield.yml). Then run `scripts/test-upgrade.sh ~/driver/qpu.ko upgrade`.
</details>

<details>
<summary><b>Test conditions and limits, in one place</b></summary>

<table>
<tr>
<td width="24%" valign="top"><b>Virtax</b></td>
<td>0.1.29, commit <code>9b72aa87</code>, with <a href="virtax/patches/">our three patches</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Software in the test</b></td>
<td>nginx 1.24.0 and OpenSSL 3.0.13 from Ubuntu 24.04, on x86-64</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Main test and most others</b></td>
<td>Runners of GitHub Actions with 4 processors. They are virtual machines themselves, so our machines were nested.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Tests on two servers</b></td>
<td>Two boxd servers with 8 processors each, which share one disk. <a href="scripts/install-two-servers.sh">Setup</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Customers</b></td>
<td>Simulated by our own programs. The nginx futures had 20 open connections, and the speed test up to 1,600.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Who ran it</b></td>
<td>We did. The records, and the public logs of the GitHub runs, are linked from <a href="results/README.md">the results</a>.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Not shown</b></td>
<td>Times on servers that are not nested. Other web servers, other versions of nginx, and real customers.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Can still go wrong</b></td>
<td>If the server with the engine and the shared disk is lost, the run stops. In <code>rehearse.py</code>, about 0.2 seconds remain between the last look at the live server and the change. <a href="docs/STATUS.md#known-limits">All known limits</a></td>
</tr>
</table>
</details>

<details>
<summary><b>More experiments on the same engine</b></summary>

| Example | Result |
|---|---|
| [A known fault in NVIDIA cudaq-qec](https://github.com/NVIDIA/cudaq-qec/issues/1010), which others reported | If each error has a chance of 1 in 100,000, the second shot is wrong in 0.003994% to 0.004078% of cases. This comes from 1,000 futures |
| 50,000 recorded shots of Google's chip | The failure rate is exactly 397/25,000, the same as from Google's published answers |
| A payment whose messages get lost | A customer is charged twice or told something false in 3.26% of cases without a fix. With the full fix, none of 150 futures failed, which limits the rate to 0.0014%. The chances of a lost message are assumed |
| Links of a Valkey cluster break during an election | 74 of 211 cases do not recover. An election must behave like that: it is no fault |

[Every number, its raw data and the run that made it](results/README.md).
</details>

<details>
<summary><b>How we test our own work</b></summary>

- Each pull request starts real Virtax machines in GitHub Actions.
- With our patches in place, 312 tests of Virtax's machine monitor pass, our own among them, and none fails. Another 109 are skipped by default. [A recorded run](https://github.com/shritej6/team-spirit/actions/runs/53254584172)
- We plant 177 wrong changes in our own code. The tests notice all of them.
- Almost all runs are nested: our machines ran inside the virtual machine of a GitHub runner. So the times are slower than on a real server.
- [What was tested](docs/VALIDATION.md), with every fault that we found.
</details>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-resources-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-resources-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-resources-dark.svg"><img src="docs/images/readme/sub-resources-light.svg" alt="Resources" align="top"></picture>

<b>Understand it</b><br><a href="docs/ARCHITECTURE.md">Architecture</a> | <a href="docs/INTERFACES.md">Interfaces</a> | <a href="docs/DECISIONS.md">Decisions</a> | <a href="docs/SCREEN.md">Mission Control</a>

<b>Use it</b><br><a href="engine/README.md">Engine</a> | <a href="shield/README.md">Shield</a> | <a href="docs/OWN_PROGRAM.md">Test your own program</a> | <a href="demo/README.md">Examples</a> | <a href="scripts/README.md">Scripts</a>

<b>Check it</b><br><a href="results/README.md">Results</a> | <a href="docs/VALIDATION.md">Validation</a> | <a href="checker/README.md">Checker</a> | <a href="evidence/README.md">Evidence</a> | <a href="release/README.md">Release check</a> | <a href="docs/STATUS.md#known-limits">Known limits</a>

<b>Project</b><br><a href="CONTRIBUTING.md">Contributing</a> | <a href="SECURITY.md">Security</a> | <a href="CHANGELOG.md">Changelog</a> | <a href="docs/LICENSING.md">Licences</a>

<br>

<a name="end"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-viii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-viii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-viii-dark.svg"><img src="docs/images/readme/title-viii-light.svg" alt="Chapter VIII. Tomorrow, Rehearsed. We built a way to rehearse tomorrow while today keeps running."></picture>

The server in Chapter I went on answering its visitors after its main process had died. We met that failure in a copy, corrected the upgrade, and killed it again at every step.

The world cannot go offline to secure its future. It can rehearse the change first.

<p align="center"><sub>Team Spirit: <a href="https://github.com/shritej6">shritej6</a> and <a href="https://github.com/karriv1508">karriv1508</a><br>Our code is Apache-2.0. The driver and the changes to Virtax have <a href="docs/LICENSING.md">other licences</a>.</sub></p>
