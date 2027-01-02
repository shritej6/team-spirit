<div align="center">

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/header-phone-dark.webp"><source media="(max-width: 600px)" srcset="docs/images/readme/header-phone-light.webp"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/header-dark.webp"><img src="docs/images/readme/header-light.webp" alt="Quantum-Ready Cloud. The world cannot go offline to secure its future." width="100%"></picture>

<a href="docs/images/readme/hero-4k.webp"><img src="docs/images/readme/hero.webp" alt="One machine, ninety-five futures. A silver server stands in a dark hall. From one golden point above it, 95 machines spread in an arch. 33 of them, in three groups of eleven, are red: they failed." width="90%"></a>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-one-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-one-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-one-dark.svg"><img src="docs/images/readme/line-one-light.svg" alt="One running machine. One unanswered request. Ninety-five possible futures." width="100%"></picture>

<a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-demo-dark.svg"><img src="docs/images/readme/button-demo-light.svg" alt="Watch Demo" width="242"></picture></a>
<a href="#what-we-built"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-engineering-dark.svg"><img src="docs/images/readme/button-engineering-light.svg" alt="Explore Engineering" width="242"></picture></a>
<a href="#verify"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-verify-dark.svg"><img src="docs/images/readme/button-verify-light.svg" alt="Verify Results" width="242"></picture></a>

<a href="results/README.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-results-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-results-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-results-dark.svg"><img src="docs/images/readme/band-results-light.svg" alt="3,000 uninterrupted upgrades passed. 33 of 95 futures failed before the fix. 0 of 53 futures failed after the fix. 1,000 test futures ran on two servers in 32 seconds." width="100%"></picture></a>

</div>

<a name="what-it-does"></a>

**We rehearse a critical change on copies of the running server, before the real one is touched.** Virtax can save a running machine at one instant, with its memory, its processes and its open connections. We extended its machine monitor, so that a machine can also be saved while a request to our device has no answer. Each copy then gets a different answer. From one such moment we found 33 failures, all from one flaw in our own upgrade, that 3,000 uninterrupted upgrades had not shown.

<table>
<tr><td width="24%" valign="top"><b>We worked at four layers</b></td><td><a href="https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L893">Machine monitor</a> (Rust) | <a href="driver/qpu.c">Linux kernel driver</a> (C) | <a href="engine/README.md">Engine</a> (Python) | <a href="shield/README.md">Running nginx</a> (C)</td></tr>
<tr><td width="24%" valign="top"><b>Why Virtax</b></td><td>A copy keeps what a running server holds only in memory. Virtax saved our half-done upgrade at all 52 steps. CRIU, which saves processes on ordinary Linux, <a href="#experiments">saved nginx at 28</a>. <a href="#copies-or-restarts">Plain restarts</a> also find the 33 failures, and are faster for a small server. With the sessions of 4,000 earlier customers, copies took 30 seconds and restarts 119.</td></tr>
<tr><td width="24%" valign="top"><b>Who it is for</b></td><td>Teams that must change a server while people are connected to it. If a restart disturbs nobody, a restart is simpler.</td></tr>
<tr><td width="24%" valign="top"><b>Check it yourself</b></td><td><code>./run verify</code> checks eight recorded runs again, with both nginx results, in about a minute.</td></tr>
</table>

*Quantum-ready* means prepared for the day when quantum computers can break today's key exchange. The servers and the encryption here are real; the quantum device `/dev/qpu0` is simulated. The 1,000 futures ran a small test program. Made for the [Virtax Holiday Hackathon 2026](https://virtax.dev/hackathon/).

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-judges-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-judges-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-judges-dark.svg"><img src="docs/images/readme/sub-judges-light.svg" alt="For Judges" align="top"></picture>

<table>
<tr><td width="24%" valign="top"><b>What the rules ask</b></td><td><a href="#what-it-does">What it does</a> | <a href="#run-it">How to run it</a> | <a href="#what-is-new">What is new</a></td></tr>
<tr><td width="24%" valign="top"><b>How it is judged</b></td><td><a href="#contributions">What it does with Virtax</a> | <a href="#experiments">How hard the problem is</a> | <a href="#quality">How well it is built</a></td></tr>
<tr><td width="24%" valign="top"><b>With one minute</b></td><td><a href="https://shritej6.github.io/team-spirit/">Open the demonstration</a> and follow its tour. It needs only a browser.</td></tr>
<tr><td width="24%" valign="top"><b>With five minutes</b></td><td>Read <a href="#the-request">how a request survives a snapshot</a>, and run <code>./run verify</code>.</td></tr>
</table>

<br>

<a name="problem"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-i-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-i-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-i-dark.svg"><img src="docs/images/readme/title-i-light.svg" alt="Chapter I. The Cost of Standing Still. Security demands change. The connected world demands continuity."></picture>

Encrypted data that is recorded today can be decrypted later, once quantum computers are strong enough. [CISA, the NSA and NIST](https://www.nccoe.nist.gov/sites/default/files/2023-08/quantum-readiness-fact-sheet.pdf) warned of this in 2023. In October 2026, NIST set the dates after which its standards deprecate, and then disallow, the RSA and elliptic-curve methods behind most secure connections.

<p align="center"><a href="https://csrc.nist.gov/pubs/ir/8547/final"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-scale-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-scale-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-scale-dark.svg"><img src="docs/images/readme/band-scale-light.svg" alt="29.2% of websites run nginx. RSA and elliptic curves are deprecated after 2030 and disallowed after 2035." width="100%"></picture></a><br><sub>Sources: <a href="https://csrc.nist.gov/pubs/ir/8547/final">NIST IR 8547</a>, and <a href="https://w3techs.com/technologies/details/ws-nginx">W3Techs</a> on 2 January 2027, of websites whose web server is known.</sub></p>

So running servers need a new key exchange, while visitors are connected. If the change is interrupted halfway, the result can be a server that looks healthy and is not:

<p align="center"><a href="docs/images/readme/looked-alive-4k.webp"><img src="docs/images/readme/looked-alive.webp" alt="The server that looked alive. Above, a web page still answers its visitors. Below, inside the same server, nginx's main process is dead while its two workers continue." width="90%"></a><br><sub>In 11 recorded futures, <a href="results/upgrade-repeated-before.jsonl">the page still answered</a> although nginx's main (master) process was dead.</sub></p>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-question-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-question-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-question-dark.svg"><img src="docs/images/readme/line-question-light.svg" alt="How do we secure tomorrow without disrupting today?" width="100%"></picture>

<br>

<a name="futures"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-ii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-ii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-ii-dark.svg"><img src="docs/images/readme/title-ii-light.svg" alt="Chapter II. The Future Is No Longer Singular. One running machine. One preserved moment. Ninety-five possible futures."></picture>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-moment-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-moment-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-moment-dark.svg"><img src="docs/images/readme/sub-moment-light.svg" alt="The Moment Virtax Made Possible" align="top"></picture>

An nginx server is running. Twenty connections are open. A program in the machine has asked `/dev/qpu0` at which step to kill the upgrade that comes next. The answer has not arrived.

At that instant, Virtax saves the machine: memory, processes, connections, disk, and the open request.

The saved machine goes on, and its upgrade is not killed. Ninety-four isolated copies start from the same moment, and each is told a different step. One moment has become 95 futures. Each one reports whether nginx and its connections survived, and whether the upgrade can still be finished.

<p align="center"><a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/images/readme/film-still.webp"><img src="docs/images/readme/film.webp" alt="Animation. One running server is saved at a golden point. 95 futures unfold from that point, and 33 of them fail. The view returns to the saved moment." width="90%"></picture></a><br><sub>Each line leads to one recorded future. Select the film to explore the run.</sub></p>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-preserved-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-preserved-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-preserved-dark.svg"><img src="docs/images/readme/line-preserved-light.svg" alt="Virtax preserved the moment. Our engine explored what could happen next." width="100%"></picture>

<br>

<a name="what-we-built"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iii-dark.svg"><img src="docs/images/readme/title-iii-light.svg" alt="Chapter III. Engineering the Possible. From the Linux kernel to independently verified futures."></picture>

Deep in Virtax's machine monitor, one open request became the point from which a whole experiment could branch.

<p align="center"><a href="docs/images/readme/pipeline-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/pipeline-phone.webp"><img src="docs/images/readme/pipeline.webp" alt="One request in eight stages: program, Linux driver, device in the machine monitor, saved machine, copies on two servers, ledger, independent checker, release decision. We built the driver, the device, the ledger, the checker and the release decision." width="90%"></picture></a><br><sub>One request, from a program to a decision. Gold marks what we built.</sub></p>

<a name="contributions"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-inside-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-inside-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-inside-dark.svg"><img src="docs/images/readme/sub-inside-light.svg" alt="Inside Virtax: What We Extended" align="top"></picture>

<table>
<tr><th align="left" width="27%">Virtax provides</th><th align="left" width="36%">We added</th><th align="left" width="37%">What it showed</th></tr>
<tr><td valign="top">A machine monitor with a clear interface for devices</td><td valign="top"><b>A new virtual device,</b> in Rust. <a href="virtax/patches/0001-give-machines-a-quantum-device.patch">Patch 1</a></td><td valign="top">One question of a program can have many answers</td></tr>
<tr><td valign="top">Each device saves its state, and its place in its queue</td><td valign="top"><b>A request that stays open</b> through the save. <a href="#the-request">How</a> | <a href="https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L379">Test</a></td><td valign="top">Every copy asks again and gets an answer of its own</td></tr>
<tr><td valign="top">Machines that run a full Linux</td><td valign="top"><b>A kernel driver,</b> in C. <a href="driver/qpu.c">Source</a></td><td valign="top">Programs use <code>/dev/qpu0</code> like a file</td></tr>
<tr><td valign="top">Copies that share the memory of the saved machine</td><td valign="top"><b>Pages prepared</b> before a copy runs. <a href="virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch">Patch 2</a></td><td valign="top">19 to 34% less time for 53 and 95 futures, almost none for 6. <a href="results/README.md#why-were-copies-slow-and-what-did-we-change">Benchmark</a></td></tr>
<tr><td valign="top">Copies of a saved machine</td><td valign="top"><b>An engine</b> that chooses each answer, and writes it to a ledger first. <a href="engine/README.md">Source</a></td><td valign="top">95 futures of one machine. In a separate small test, the engine was killed six times at random and lost no future. <a href="docs/VALIDATION.md#the-engine-killed-at-random">Record</a></td></tr>
<tr><td valign="top">Memory and disk of one instant, saved together</td><td valign="top"><b>Two endings for one instant:</b> a kill and a power cut. <a href="demo/power">Source</a></td><td valign="top">Both passed at 159 instants. <a href="docs/POWER.md">Record</a></td></tr>
<tr><td valign="top">Placement of machines on several servers</td><td valign="top"><b>A run that goes on</b> when the second server is lost. <a href="engine/conductor.py">Source</a> | <a href="scripts/test-lost-server.sh">Test</a></td><td valign="top">1,000 futures with the same verdicts. <a href="results/README.md#two-servers-and-one-that-loses-its-power">Record</a></td></tr>
<tr><td valign="top">A live move of a running machine to another server</td><td valign="top"><b>A test that moves a half-done change,</b> at each of its steps. <a href="demo/move/move.py">Source</a></td><td valign="top">52 of 52 moves in each of two runs, and no customer lost. <a href="results/move.json">Record</a></td></tr>
<tr><td valign="top">A save of a machine that is in use</td><td valign="top"><b>A rehearsal</b> on closed-off copies, before the live change. <a href="scripts/test-live.sh">Source</a></td><td valign="top">13 states of a live server. Copies and a fresh start still differ in one. <a href="docs/LIVE.md">Record</a></td></tr>
</table>

A [small third patch](virtax/patches/0003-log-a-refusal-once.patch) changes only the log. Virtax, Linux, nginx and OpenSSL are not ours. The post-quantum algorithm comes from [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) with liboqs.

<a name="the-request"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-survived-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-survived-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-survived-dark.svg"><img src="docs/images/readme/sub-survived-light.svg" alt="The Request That Survived the Snapshot" align="top"></picture>

A machine is saved after our device took a request, and before it answered. Before a save, Virtax stops each device and asks for its place in its queue. If our device named the place after the open request, no copy would ever answer it, and the program would wait forever. So it names the place **before** it:

```rust
End::Open => {
    // As if never taken: whoever goes on from here asks again.
    queue.set_next_avail(queue.next_avail().wrapping_sub(1));
    return Ok(());
}
```

Every restored machine finds the request in its queue again, and its device asks the engine under the machine's own name. That is how each gets an answer of its own. Virtax can also restart a queue after its last answered request, and does so to repair a disk. What we added is the whole path: an open question, a new name for each copy, and a ledger of answers. It is right because of four conditions:

- **One at a time.** The device takes requests in order and finishes one before the next. So one step back is exactly the open request.
- **Stopped first.** The thread of the device has ended before its place is read. Nothing can move in between.
- **Nothing half written.** An open request has no entry in the queue of answers, and the driver leaves its memory alone until there is one. The device changes its own state only after the answer.
- **No second answer.** The engine writes each answer to its ledger before it sends it. A request that is repeated with the same number gets the same answer.

[The code](https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L1146-L1150) | [Its test](https://github.com/shritej6/team-spirit/blob/main/virtax/patches/0001-give-machines-a-quantum-device.patch?plain=1#L379), which gives one saved request two answers | [The driver](driver/qpu.c) | [The ledger](engine/ledger.py)

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-cheaper-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-cheaper-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-cheaper-dark.svg"><img src="docs/images/readme/sub-cheaper-light.svg" alt="Making Every Future Less Expensive" align="top"></picture>

Our copies were slow. When a copy writes to a page that it has already read, the page must be taken out of its memory map and replaced. This happened about 2,050 times in each future, and in a fresh machine one to three times.

<table>
<tr><td width="24%" valign="top"><b>Load the pages early, to read</b></td><td>Slower: 1.84 seconds for an upgrade and its checks, where a copy had taken 1.08. This was one nested runner, and a second one agreed.</td></tr>
<tr><td width="24%" valign="top"><b>Give the copy its own pages early</b></td><td>Faster: 0.64 seconds. <a href="virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch">Patch 2</a> does this. The first copy to finish leaves a list of the pages that it wrote. For 60 seconds, later copies get them before they run. Only machines with our device do this.</td></tr>
<tr><td width="24%" valign="top"><b>What it brought</b></td><td>19 to 34% less time for 53 and for 95 futures, with 4 copies at once, on six runners with three types of processor. Six futures gained almost nothing. On servers that are not nested, the gain may be smaller. An <a href="https://github.com/boxd-sh/virtax/issues/2412">open issue of Virtax</a>, by another user, reports the same kind of cost for a machine with 8 processors; we did not test that size. <a href="results/README.md#why-were-copies-slow-and-what-did-we-change">Method and all numbers</a></td></tr>
<tr><td width="24%" valign="top"><b>Is every byte right?</b></td><td>The list holds places, never contents, so a wrong list costs time and changes no byte. Twelve copies each checked 64 MB, and all were right.</td></tr>
</table>

<a name="what-is-new"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-new-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-new-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-new-dark.svg"><img src="docs/images/readme/sub-new-light.svg" alt="What Is New" align="top"></picture>

**Everything in this repository was written for the hackathon.** The first commit is from 31 December 2026. New here: a device whose open question can have many answers, each with an exact probability if wanted; a result that counts what did not run as unknown, and never as a pass; a second program that checks the first; and a live change of encryption, killed at each of its steps.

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

<details>
<summary><b>Two more pieces of the code: the Linux driver, and the routine inside nginx</b></summary>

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

**C, in the shield.** OpenSSL 3.0 reads its list of key exchanges only when nginx loads its configuration. Our library exchanges that list in the running nginx, and refuses unless exactly one place in memory matches. One call sends nginx into our routine. Before it, nginx runs as it did. After it, nginx finishes and returns by itself.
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

The corrected tool gives nginx one short routine, which makes all the calls and returns by itself. Each of the three processes now needs 9 steps where it needed 23. That leaves 52 steps, and 53 futures. None failed.

All 148 futures, 95 and 53, ran three more times on plain Linux, with the same verdicts. One doubt remains: step 30 of the original passed in 25 of 2,400 extra tries, probably because a crashed process can look alive while Linux reports the crash. [Details](docs/INSTANT.md)

The number 33 of 95 counts tested futures. It is not the chance of a failure in real use, where these steps last milliseconds.

<a name="experiments"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-harder-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-harder-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-harder-dark.svg"><img src="docs/images/readme/sub-harder-light.svg" alt="Seven Experiments, Each Harder" align="top"></picture>

<table>
<tr><td width="24%" valign="top"><b>I. Can a half-done change be saved?</b></td><td>Virtax saved the machine before each of the 52 steps of the corrected upgrade. <br>CRIU, which saves processes on ordinary Linux, saved nginx at 28. At the other 24 our upgrade held nginx as a debugger does, a limit that CRIU's documents state. <a href="docs/INSTANT.md">Record</a></td></tr>
<tr><td width="24%" valign="top"><b>II. What if it is killed at any step?</b></td><td>We killed the original upgrade before each of its 94 steps. <br>33 of 95 futures failed. After the correction, 0 of 53. <a href="results/README.md#the-upgrade-killed-at-each-of-its-steps">Record</a></td></tr>
<tr><td width="24%" valign="top"><b>III. What if the repair is killed too?</b></td><td>After each kill we ran the upgrade again, and killed that one at each of its steps. <br>1,677 pairs. Every time, a third try finished, and no customer was cut off. Plain restarts repeated 338 of the pairs with the same verdicts, and faster. <a href="docs/INSTANT.md#3-does-killing-the-repair-break-anything">Record</a></td></tr>
<tr><td width="24%" valign="top"><b>IV. What if the power fails instead?</b></td><td>A kill and a power cut, both from one saved instant. <br>The corrected upgrade passed both at 159 instants. <a href="#one-instant">See below</a></td></tr>
<tr><td width="24%" valign="top"><b>V. What if the server that runs the test is lost?</b></td><td>We restarted one of two servers without warning, in the middle of 1,000 futures of a small test program. <br>62.5 seconds instead of 32.3, and the same verdicts. Virtax placed the copies, and our ledger knew which 11 to start again. The server with the engine and the shared disk must stay. <a href="results/README.md#two-servers-and-one-that-loses-its-power">Record</a></td></tr>
<tr><td width="24%" valign="top"><b>VI. What if several machines are talking?</b></td><td>We saved groups of three machines 126 times, with 843 messages under way in our engine. <br>Each message arrived once and in order, in every copy. The machines are saved one by one, so this is not one atomic snapshot. <a href="docs/GROUPS.md">Method and limits</a></td></tr>
<tr><td width="24%" valign="top"><b>VII. Can a half-done change move to another server?</b></td><td>We moved the whole machine, running, to the other server before each of the 52 steps of the corrected upgrade. <br>In two runs, 52 of 52 moves landed at the first try, and all 12 old customers kept their first connection. In a typical move the machine stood still for 29 milliseconds in the first run and 65 in the second. The live move is Virtax's own. We added the proof that a half-done change survives it at every step, on two virtual servers in one runner. <a href="demo/move/README.md">Method and limits</a></td></tr>
</table>

<a name="one-instant"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-instant-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-instant-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-instant-dark.svg"><img src="docs/images/readme/sub-instant-light.svg" alt="Two Failures, One Instant" align="top"></picture>

Virtax saves memory and disk of the same instant together. So one saved state can end in two ways:

<table>
<tr><th width="24%"></th><th align="left" width="38%">The upgrade is killed</th><th align="left">The power fails</th></tr>
<tr><td><b>The copy starts with</b></td><td>Memory and disk</td><td>The disk alone. What was only in memory is lost</td></tr>
<tr><td><b>Corrected upgrade</b></td><td>Passed all 159</td><td>Passed all 159. nginx starts again with the old encryption, and can be upgraded again</td></tr>
<tr><td><b>A fault that we planted:</b> nginx's settings are written in place</td><td>Passed all 12. nginx still has its settings in memory</td><td><b>Failed 4 of 12.</b> nginx does not start again</td></tr>
</table>

The 159 are 53 points, each saved after about 0, 8 and 50 seconds. Each save has one state of the disk, not every order of writes. A test that only kills programs would have missed the planted fault. The 1,103 machines also showed a mistake in our `undo`, which we corrected. [Every machine, and the limits](docs/POWER.md)

Our engine also reproduced a fault in a widely used open-source tool that we did not write: in 48 of 61 copies of one Virtax machine (nested), the tool reported success although its work was damaged. We have reported it privately to its makers, so we don't name it or give details yet.

<br>

<a name="quantum"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-v-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-v-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-v-dark.svg"><img src="docs/images/readme/title-v-light.svg" alt="Chapter V. The Convergence of Two Computing Worlds. 12,288 physical measurements. 26 distinct circuit outcomes. One execution engine."></picture>

A quantum measurement can have more than one outcome, and our engine was built to follow each one. In the nginx test, we chose the answers. Here, they are results recorded on a real quantum computer.

<table>
<tr><td width="24%" valign="top"><b>Real</b></td><td><b>Hybrid key exchange.</b> New connections agree on keys with X25519 and ML-KEM-768 together, if the client supports it. <a href="shield/README.md">Shield</a></td></tr>
<tr><td width="24%" valign="top"><b>Real, used once</b></td><td><b>IBM's <code>ibm_fez</code>,</b> a quantum computer with 156 qubits. On 1 January 2027 it ran three small circuits, 4,096 times each. Bell missed the expected result 112 times, GHZ 107 times and repetition once. <a href="results/ibm-physical/original.json">Original record</a> | <a href="ibm/collect.py">Collection code</a></td></tr>
<tr><td width="24%" valign="top"><b>Simulated</b></td><td><b>The device <code>/dev/qpu0</code></b> inside our machines. In this replay, it tells each copy which recorded result to read. <a href="virtax/patches/0001-give-machines-a-quantum-device.patch">Patch</a></td></tr>
<tr><td width="24%" valign="top"><b>Classical</b></td><td><b>The copies and the replay.</b> Virtax copies whole machines, and they judge the recorded results. No quantum state is copied. <a href="ibm/README.md">How it was done</a></td></tr>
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

Plain restarts also find all 33 failures. They must prepare the server again for every future, while copies need it prepared only once. So restarts win when a server is ready quickly, and copies win when it has much to remember.

<p align="center"><a href="docs/BUSY.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/chart-busy-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/chart-busy-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/chart-busy-dark.svg"><img src="docs/images/readme/chart-busy-light.svg" alt="Time for 53 futures in eight states of the server. Restarts win with 20 and 100 open connections. Two states are ties. Copies win with 400 and 1,600 connections, and with 1,000 and 4,000 earlier customers, where they take 30.0 seconds and restarts 118.5." width="100%"></picture></a><br><sub>Shorter is faster. Bars are medians of three runs; thin lines go from the fastest to the slowest. The third and fourth states are ties.</sub></p>

About two thirds of the preparation is work of our own test customers, and faster customers would favour restarts. In this test, copies also used more memory. [Measurement and limits](docs/BUSY.md)

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-safety-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-safety-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-safety-dark.svg"><img src="docs/images/readme/sub-safety-light.svg" alt="Safety by Design" align="top"></picture>

[`rehearse.py`](shield/rehearse.py) tries a plan on one copy of the live server. [Our live test](docs/LIVE.md) also kills the upgrade at every step.

- **Isolated.** The copies have no way out to the real network.
- **Unknown means no.** In the live test, one failed or unknown future stops the change, and so does a checker that disagrees.
- **Checked again.** If the live server changed after the copy, nothing is applied.
- **Reversible.** New connections are tested after the change. If a test fails, the shield switches back.

During the save, each outside customer waited once, for 105 to 195 milliseconds. This is a prototype for nginx 1.24 with OpenSSL 3.0 on x86-64, and not ready for production. [Known limits](docs/STATUS.md#known-limits)

<br>

<a name="verify"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vii-dark.svg"><img src="docs/images/readme/title-vii-light.svg" alt="Chapter VII. Do Not Trust Us. Verify. Every recorded outcome can be independently checked."></picture>

<p align="center"><a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/images/readme/demo-still.webp"><img src="docs/images/readme/demo.webp" alt="Screen recording of Mission Control. One running server becomes 95 futures, shown as dots. 33 turn red, in three groups of eleven steps, and the release decision is BLOCK." width="90%"></picture></a><br><sub>A screen recording of Mission Control, our demo page. It replays a recorded run, not at its real speed. The page calls futures copies.</sub></p>

<a name="run-it"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-levels-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-levels-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-levels-dark.svg"><img src="docs/images/readme/sub-levels-light.svg" alt="Three Levels of Verification" align="top"></picture>

<table>
<tr><td width="24%" valign="top"><b>1. Explore</b><br><sub>In the browser</sub></td><td><a href="https://shritej6.github.io/team-spirit/"><b>Open the demonstration</b></a> and follow its short tour. Then click a red dot, or open <b>Before and after</b>. These are recorded runs.</td></tr>
<tr><td width="24%" valign="top"><b>2. Verify</b><br><sub>About a minute</sub></td><td><p>Run the three lines under this table, with Git and Python 3.11 or newer, on Linux or a Mac. The last line must say:</p><p><code>All agree. Complete: all 8 recorded runs were checked.</code></p><p>This adds up the <a href="results/app">raw records</a> again, compares published checksums, and reruns 450 payment futures. Then it changes one failed future to passed on purpose, and the checker must find it. It does not repeat the nginx upgrade or start a Virtax machine.</p></td></tr>
<tr><td width="24%" valign="top"><b>3. Reproduce</b><br><sub>On GitHub, no server needed</sub></td><td><p><a href="https://github.com/shritej6/team-spirit/fork">Fork this repository</a>. In your fork, open <b>Actions</b>, allow workflows, choose <b>split</b>, and press <b>Run workflow</b>. It needs no key.</p><p>The job <b>upgrade</b> starts real Virtax machines and kills the upgrade at every step. Expect <code>"failed":"33/95"</code> before the correction, and then:</p><p><code>PASS: 52 steps, and nobody is cut off when the upgrade is killed at any of them</code></p><p><a href="https://github.com/shritej6/team-spirit/actions/runs/53070070526">One of our runs</a>. The other jobs are further tests, and some take longer.</p></td></tr>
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

<a name="quality"></a>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-evidence-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-evidence-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-evidence-dark.svg"><img src="docs/images/readme/sub-evidence-light.svg" alt="Built to Be Checked" align="top"></picture>

<a href="docs/VALIDATION.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-quality-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-quality-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-quality-dark.svg"><img src="docs/images/readme/band-quality-light.svg" alt="1,258 lines added to Virtax. More than 1,000 automatic tests. 177 of 177 planted mistakes caught. 0 of 1,677 double kills failed." width="100%"></picture></a>

<table>
<tr><td width="24%" valign="top"><b>Code inside Virtax</b></td><td>The 1,258 lines come with 996 lines of tests. With our patches, 312 tests of Virtax's machine monitor pass and none fails; 109 are skipped by default. Our 18 that need KVM run separately, and pass. <a href="virtax/patches/">Patches</a> | <a href="https://github.com/shritej6/team-spirit/actions/runs/53254584172">A recorded run</a></td></tr>
<tr><td width="24%" valign="top"><b>Do our tests notice mistakes?</b></td><td>They noticed all 177 that we planted, and about 88% of wrong changes drawn at random. <a href="docs/VALIDATION.md#how-much-our-tests-notice">Method</a></td></tr>
<tr><td width="24%" valign="top"><b>A second opinion</b></td><td>A checker that shares no code with the engine adds up the records again, and repeats the nginx futures without Virtax. Both use one test for pass and fail, so a mistake in it would escape them. <a href="checker/README.md">Checker</a></td></tr>
<tr><td width="24%" valign="top"><b>Every change</b></td><td>Each pull request starts real Virtax machines on GitHub. At the release check, missing evidence never counts as a pass. <a href=".github/workflows/split.yml">Workflow</a> | <a href="release/README.md">Release check</a> | <a href="docs/VALIDATION.md">Every fault that we found</a></td></tr>
</table>

<details>
<summary><b>Test conditions and limits, in one place</b></summary>

<table>
<tr><td width="24%" valign="top"><b>Virtax</b></td><td>0.1.29, commit <code>9b72aa87</code>, with <a href="virtax/patches/">our three patches</a></td></tr>
<tr><td width="24%" valign="top"><b>Software in the test</b></td><td>nginx 1.24.0 and OpenSSL 3.0.13 from Ubuntu 24.04, on x86-64</td></tr>
<tr><td width="24%" valign="top"><b>Main test and most others</b></td><td>Runners of GitHub Actions with 4 processors. They are virtual machines themselves, so our machines were nested.</td></tr>
<tr><td width="24%" valign="top"><b>Tests on two servers</b></td><td>Two boxd servers with 8 processors each, which share one disk. <a href="scripts/install-two-servers.sh">Setup</a></td></tr>
<tr><td width="24%" valign="top"><b>Customers</b></td><td>Simulated by our own programs. The nginx futures had 20 open connections, and the speed test up to 1,600.</td></tr>
<tr><td width="24%" valign="top"><b>Who ran it</b></td><td>We did. The records, and the public logs of the GitHub runs, are linked from <a href="results/README.md">the results</a>.</td></tr>
<tr><td width="24%" valign="top"><b>Not shown</b></td><td>Times on servers that are not nested. Other web servers, other versions of nginx, and real customers.</td></tr>
<tr><td width="24%" valign="top"><b>Can still go wrong</b></td><td>If the server with the engine and the shared disk is lost, the run stops. In <code>rehearse.py</code>, about 0.2 seconds remain between the last look at the live server and the change. <a href="docs/STATUS.md#known-limits">All known limits</a></td></tr>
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

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-resources-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-resources-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-resources-dark.svg"><img src="docs/images/readme/sub-resources-light.svg" alt="Resources" align="top"></picture>

<b>Understand it</b><br><a href="docs/ARCHITECTURE.md">Architecture</a> | <a href="docs/INTERFACES.md">Interfaces</a> | <a href="docs/DECISIONS.md">Decisions</a> | <a href="docs/SCREEN.md">Mission Control</a>

<b>Use it</b><br><a href="engine/README.md">Engine</a> | <a href="shield/README.md">Shield</a> | <a href="docs/OWN_PROGRAM.md">Test your own program</a> | <a href="demo/README.md">Examples</a> | <a href="scripts/README.md">Scripts</a>

<b>Check it</b><br><a href="results/README.md">Results</a> | <a href="docs/VALIDATION.md">Validation</a> | <a href="checker/README.md">Checker</a> | <a href="evidence/README.md">Evidence</a> | <a href="release/README.md">Release check</a> | <a href="docs/STATUS.md#known-limits">Known limits</a>

<b>Project</b><br><a href="CONTRIBUTING.md">Contributing</a> | <a href="SECURITY.md">Security</a> | <a href="CHANGELOG.md">Changelog</a> | <a href="docs/LICENSING.md">Licences</a>

<br>

<a name="end"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-viii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-viii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-viii-dark.svg"><img src="docs/images/readme/title-viii-light.svg" alt="Chapter VIII. Tomorrow, Rehearsed. We built a way to rehearse tomorrow while today keeps running."></picture>

A running server is more than its files. It holds open connections, unfinished work, and decisions that exist only in memory. Virtax let us preserve that living state, and see what could happen next.

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-closing-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-closing-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-closing-dark.svg"><img src="docs/images/readme/line-closing-light.svg" alt="The world cannot go offline to secure its future. With Virtax, we can rehearse that future before it arrives." width="100%"></picture>

<p align="center"><sub>Team Spirit: <a href="https://github.com/shritej6">shritej6</a> and <a href="https://github.com/karriv1508">karriv1508</a><br>Our code is Apache-2.0. The driver and the changes to Virtax have <a href="docs/LICENSING.md">other licences</a>.</sub></p>
