<div align="center">

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/header-phone-dark.webp"><source media="(max-width: 600px)" srcset="docs/images/readme/header-phone-light.webp"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/header-dark.webp"><img src="docs/images/readme/header-light.webp" alt="Quantum-Ready Cloud. The world cannot go offline to secure its future." width="100%"></picture>

<a href="docs/images/readme/hero-4k.webp"><img src="docs/images/readme/hero.webp" alt="One machine, ninety-five futures. A silver server stands in a dark hall. From one golden point above it, 95 machines spread in an arch. 33 of them, in three groups of eleven, are red: they failed." width="90%"></a>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-promise-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-promise-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-promise-dark.svg"><img src="docs/images/readme/line-promise-light.svg" alt="Rehearse a critical change on copies of the running server, before the real one is touched." width="100%"></picture>

<a href="https://shritej6.github.io/team-spirit/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-demo-dark.svg"><img src="docs/images/readme/button-demo-light.svg" alt="Watch Demo" width="242"></picture></a>
<a href="#what-we-built"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-engineering-dark.svg"><img src="docs/images/readme/button-engineering-light.svg" alt="Explore Engineering" width="242"></picture></a>
<a href="#verify"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/button-verify-dark.svg"><img src="docs/images/readme/button-verify-light.svg" alt="Verify Results" width="242"></picture></a>

<a href="results/README.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-results-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-results-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-results-dark.svg"><img src="docs/images/readme/band-results-light.svg" alt="3,000 upgrades passed without a stop. 33 of 95 failed when interrupted. 0 of 53 failed after our fix. 1,000 futures ran in 32 seconds on two servers." width="100%"></picture></a>

</div>

<table>
<tr>
<td width="24%" valign="top"><b>The problem</b></td>
<td>An upgrade can succeed thousands of times and still break a server when it is interrupted.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Why Virtax</b></td>
<td>Everything here stands on it. It saves a whole running machine, and starts copies from that exact moment. Without it, this project has no futures.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>What we engineered</b></td>
<td>A device inside Virtax's machine monitor, its Linux driver, and an engine that gives every copy a different future.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>What we found</b></td>
<td>A flaw in our own upgrade to post-quantum encryption, which 3,000 successful runs had not shown.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Check it yourself</b></td>
<td><code>./run verify</code> checks eight recorded runs again, with both nginx results, in about a minute.</td>
</tr>
</table>

The machines, the server and the encryption are real. The quantum device `/dev/qpu0` is simulated: it gives each copy a different answer. The 1,000 futures ran a small test program. This is Team Spirit's entry for the [Virtax Holiday Hackathon 2026](https://virtax.dev/hackathon/).

<br>

<a name="problem"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-i-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-i-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-i-dark.svg"><img src="docs/images/readme/title-i-light.svg" alt="Chapter I. The Cost of Standing Still"></picture>

As quantum computing advances, cloud infrastructure must prepare for a new era of encryption. Yet every upgrade to a running server carries a risk. Connections can break, processes can fail, and a seemingly healthy service can conceal a critical fault.

Data that is recorded today can be decrypted later, once quantum computers are strong enough. [CISA, the NSA and NIST](https://www.nccoe.nist.gov/sites/default/files/2023-08/quantum-readiness-fact-sheet.pdf) have warned of this since 2023. In October 2026, NIST set the final dates for the RSA and elliptic-curve methods behind most secure connections. Servers that are running today must change how they agree on keys.

<p align="center"><a href="https://csrc.nist.gov/pubs/ir/8547/final"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-scale-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-scale-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-scale-dark.svg"><img src="docs/images/readme/band-scale-light.svg" alt="29.2% of websites run nginx. RSA and elliptic curves are deprecated after 2030 and disallowed after 2035." width="100%"></picture></a><br><sub>Sources: <a href="https://csrc.nist.gov/pubs/ir/8547/final">NIST IR 8547</a>, and <a href="https://w3techs.com/technologies/details/ws-nginx">W3Techs</a> on 2 January 2027, of websites whose web server is known.</sub></p>

<p align="center"><a href="docs/images/readme/looked-alive-4k.webp"><img src="docs/images/readme/looked-alive.webp" alt="The server that looked alive. Above, a web page still answers its visitors. Below, inside the same server, nginx's main process is dead while its two workers continue." width="90%"></a><br><sub>The server that looked alive. In 11 recorded futures, the page still answered although nginx's main process was dead.</sub></p>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-question-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-question-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-question-dark.svg"><img src="docs/images/readme/line-question-light.svg" alt="How do we secure tomorrow without disrupting today?" width="100%"></picture>

<br>

<a name="futures"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-ii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-ii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-ii-dark.svg"><img src="docs/images/readme/title-ii-light.svg" alt="Chapter II. The Future Is No Longer Singular"></picture>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-moment-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-moment-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-moment-dark.svg"><img src="docs/images/readme/line-moment-light.svg" alt="What if a running machine could experience tomorrow before tomorrow arrives?" width="100%"></picture>

Virtax allows us to preserve an exact moment in a server's execution: its memory, processes, open connections and an unanswered device request. From that single moment, we explore 95 distinct execution scenarios, each starting from the same state and facing a different outcome.

Every future becomes an experiment. Every failure becomes evidence. Failed machines can be kept, entered and examined.

<p align="center"><a href="https://shritej6.github.io/team-spirit/"><img src="docs/images/readme/film.webp" alt="Animation. One running server is saved at a golden point. 95 futures unfold from that point, and 33 of them fail. The view returns to the saved moment." width="90%"></a><br><sub>Each line leads to one recorded scenario. Select the film to explore the recorded run.</sub></p>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-stands-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-stands-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-stands-dark.svg"><img src="docs/images/readme/sub-stands-light.svg" alt="Everything Stands on Virtax" align="top"></picture>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-foundation-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-foundation-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-foundation-dark.svg"><img src="docs/images/readme/line-foundation-light.svg" alt="Without Virtax, this project has no futures." width="100%"></picture>

Virtax is what this project is made of. Each future is a Virtax machine, started from a moment that Virtax saved. We also work inside Virtax: our device is a part of its machine monitor, and uses its own hooks to save and restore.

<p align="center"><a href="docs/ARCHITECTURE.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/foundation-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/foundation-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/foundation-dark.svg"><img src="docs/images/readme/foundation-light.svg" alt="What we built stands on what Virtax can do. 95 futures: it starts copies from memory. An open question: it lets a device save its state. A rehearsal: it saves a running machine. Two servers: it places copies on servers." width="100%"></picture></a><br><sub>Above, what we built. In gold, the ability of Virtax that carries it.</sub></p>

**The hardest moment to save is a half-done change.** Virtax saved the machine at all 52 steps of our upgrade. CRIU, which saves processes on ordinary Linux, could not save nginx at 24 of them, because our upgrade was holding nginx at that moment. Its documents name this limit. [The comparison](docs/INSTANT.md)

<br>

<a name="what-we-built"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iii-dark.svg"><img src="docs/images/readme/title-iii-light.svg" alt="Chapter III. Engineering the Possible"></picture>

At the heart of Virtax, we built a new way for running machines to explore uncertain outcomes: from the machine monitor to the Linux kernel, from a single unanswered request to independently verified futures.

<p align="center"><a href="docs/images/readme/pipeline-4k.webp"><img src="docs/images/readme/pipeline.webp" alt="One request in eight stages: program, our Linux driver, our device in Virtax's machine monitor, the saved machine, copies on two servers, the ledger, an independent checker, and the release decision. Our own parts are gold." width="90%"></a><br><sub>One request, from a program to a decision. Gold marks what we built.</sub></p>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-contributions-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-contributions-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-contributions-dark.svg"><img src="docs/images/readme/sub-contributions-light.svg" alt="Our Contributions to Virtax" align="top"></picture>

Virtax already saves running machines, starts copies from memory and places them on servers. We built on it at every layer, from the machine monitor to the web server:

<table>
<tr>
<td width="20%" valign="top" rowspan="2"><b>Machine monitor</b><br><sub>Rust</sub></td>
<td><b>A device that asks a question with more than one answer.</b> The machine is saved while the question is open, and every copy asks it again. This uses the hooks that Virtax offers to devices.<br><a href="virtax/patches/0001-give-machines-a-quantum-device.patch">Patch 1</a> | <a href="docs/VALIDATION.md#a-machine-copied-with-its-question-open">Test</a></td>
</tr>
<tr>
<td><b>Faster copies.</b> 19 to 34% less time than copies without our patch, in our two large workloads, on six runners with three types of processor.<br><a href="virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch">Patch 2</a> | <a href="results/README.md#why-were-copies-slow-and-what-did-we-change">Benchmark</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="1"><b>Linux kernel</b><br><sub>C</sub></td>
<td><b>A driver.</b> Programs use <code>/dev/qpu0</code> like any other file.<br><a href="driver/qpu.c">Source</a> | <a href="docs/VALIDATION.md#a-machine-that-is-copied-while-it-runs">Test</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="2"><b>Engine</b><br><sub>Python</sub></td>
<td><b>Every copy gets another answer and goes its own way.</b> Killed at random, the engine loses no future.<br><a href="engine/README.md">Source</a> | <a href="docs/VALIDATION.md#the-engine-killed-at-random">Kill test</a></td>
</tr>
<tr>
<td><b>One run across two servers.</b> When one server lost its power, 1,000 futures took 62.5 seconds in place of 32.3, and every verdict stayed the same.<br><a href="scripts/install-two-servers.sh">Setup</a> | <a href="results/README.md#two-servers-and-one-that-loses-its-power">Power cuts</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="1"><b>Decision</b><br><sub>Python</sub></td>
<td><b>An independent checker and a release gate.</b> A second program calculates the result again. Missing evidence never counts as a pass.<br><a href="checker/README.md">Checker</a> | <a href="release/README.md">Gate</a> | <a href="results/evidence/README.md">Evidence</a></td>
</tr>
<tr>
<td width="20%" valign="top" rowspan="1"><b>Web server</b><br><sub>C, Python</sub></td>
<td><b>The shield.</b> It gives a running nginx a post-quantum key exchange, without a restart.<br><a href="shield/README.md">Source</a> | <a href="results/README.md#1000-live-upgrades">1,000 upgrades</a></td>
</tr>
</table>

**Not ours:** Virtax itself, Linux, nginx, OpenSSL, and [oqs-provider](https://github.com/open-quantum-safe/oqs-provider) with liboqs, which supplies the post-quantum algorithm.

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-hard-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-hard-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-hard-dark.svg"><img src="docs/images/readme/sub-hard-light.svg" alt="Four Hard Problems" align="top"></picture>

<table>
<tr>
<td width="24%" valign="top"><b>Copy a machine in the middle of a question</b></td>
<td>An open request must be neither lost nor answered twice. Our device puts it back in its queue before the machine is saved, so every copy asks it again and gets its own answer.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Change the encryption of a live process</b></td>
<td>OpenSSL 3.0 reads its key exchange methods once, before the first customer connects. The shield moves a new table of methods into the running nginx, and refuses unless it finds exactly one place for it.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Survive a stop at any step</b></td>
<td>The upgrade was killed at each of its 52 steps. Then the second try was killed too: 0 of 1,677 pairs failed, and a third try always finished.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Know that the result is right</b></td>
<td>What was not run counts as unknown, never as passed. A checker that shares no code with the engine calculates everything again, and repeats the scenarios without Virtax.</td>
</tr>
</table>

<p align="center"><a href="docs/VALIDATION.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-quality-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-quality-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-quality-dark.svg"><img src="docs/images/readme/band-quality-light.svg" alt="More than 2,000 lines added to Virtax. More than 1,000 automatic tests. 177 of 177 planted mistakes caught. 0 of 1,677 double stops failed." width="100%"></picture></a><br><sub>The lines in Virtax include their tests. Planted mistakes are small wrong changes in our own code. Of changes drawn at random, the tests noticed about 88%.</sub></p>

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

<br>

<a name="discovery"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-iv-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-iv-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-iv-dark.svg"><img src="docs/images/readme/title-iv-light.svg" alt="Chapter IV. What Success Failed to Reveal"></picture>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/line-flaw-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/line-flaw-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/line-flaw-dark.svg"><img src="docs/images/readme/line-flaw-light.svg" alt="The flaw was in our own upgrade." width="100%"></picture>

Three thousand upgrades on plain Linux had succeeded, and none of them had been interrupted. An upgrade that always runs to its end never shows what happens when it stops halfway. So we stopped it at every step, each time in its own copy of one running machine.

**One design mistake caused all 33 failures.** In steps 30 to 40, nginx's main process died. Its workers still served pages, so a check that only asks for a page would have missed it. In steps 54 to 64 and 78 to 88, one worker crashed, and its customers were cut off.

The number 33 of 95 counts the steps that we tested. It is not the chance of a failure in real use: these steps last only milliseconds.

<p align="center"><a href="docs/images/readme/anatomy-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/anatomy-phone.webp"><img src="docs/images/readme/anatomy.webp" alt="The anatomy of a failure. 95 scenarios in order. Steps 30 to 40, 54 to 64 and 78 to 88 failed. Below, the corrected upgrade: 53 scenarios, none failed." width="90%"></picture></a><br><sub>Every bar is one recorded scenario: <a href="results/upgrade-killed-before.jsonl">before</a> and <a href="results/upgrade-killed-now.jsonl">after</a>.</sub></p>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-correction-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-correction-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-correction-dark.svg"><img src="docs/images/readme/sub-correction-light.svg" alt="The Correction" align="top"></picture>

<table>
<tr><th width="16%"></th><th width="42%">Original</th><th width="42%">Corrected</th></tr>
<tr><td><b>How it works</b></td><td>Makes nginx run our calls one by one, and puts nginx back at the end. Stopped before that, nginx crashes</td><td>After one short entry, nginx loads our code by itself. It can be stopped at each step</td></tr>
<tr><td><b>Scenarios</b></td><td>94 steps and 1 run without a stop: <b>95</b></td><td>52 steps and 1 run without a stop: <b>53</b></td></tr>
<tr><td><b>Failed</b></td><td><b>33</b>: 11 lost the main process, 22 cut customers off</td><td><b>0</b></td></tr>
</table>

**Independently checked.** All 148 scenarios ran again three times on plain Linux, without Virtax, with the same verdicts. In 2,400 extra tries of step 30 alone, 25 passed, probably because our check was too quick. [Details](results/README.md#the-upgrade-killed-at-each-of-its-steps)

<br>

<a name="quantum"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-v-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-v-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-v-dark.svg"><img src="docs/images/readme/title-v-light.svg" alt="Chapter V. The Convergence of Two Computing Worlds"></picture>

From the quantum processors of IBM to the running machines of Virtax, we bring physical quantum measurements into a classical infrastructure built to explore, reproduce and verify their outcomes.

<table>
<tr>
<td width="24%" valign="top"><b>Real</b></td>
<td><b>Post-quantum encryption.</b> nginx agrees on keys with X25519 and ML-KEM-768 combined. <a href="shield/README.md">Shield</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Real, recorded once</b></td>
<td><b>Measurements on IBM's <code>ibm_fez</code>.</b> Bell, GHZ and repetition circuits, 4,096 shots each: 12,288 in total. <a href="results/ibm-physical/original.json">Original record</a> | <a href="ibm/collect.py">Collection code</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Simulated</b></td>
<td><b>The device <code>/dev/qpu0</code>.</b> It stands inside our machines, and hands each copy one answer. <a href="virtax/patches/0001-give-machines-a-quantum-device.patch">Patch</a></td>
</tr>
<tr>
<td width="24%" valign="top"><b>Classical computing</b></td>
<td><b>Copies and replay in Virtax.</b> These are real machines that read the recorded outcomes. They do not compute with qubits. <a href="ibm/README.md">How it was done</a></td>
</tr>
</table>

<p align="center"><a href="docs/images/readme/circuits-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/circuits-phone.webp"><img src="docs/images/readme/circuits.webp" alt="The architecture of quantum possibility. Three logical circuits: Bell, GHZ and repetition. Of 4,096 recorded shots each, 112, 107 and 1 missed the expected result." width="90%"></picture></a></p>

<p align="center"><a href="docs/images/readme/chip-map-4k.webp"><picture><source media="(max-width: 600px)" srcset="docs/images/readme/chip-map-phone.webp"><img src="docs/images/readme/chip-map.webp" alt="Where the measurements were made. The 156 qubits of ibm_fez and their 176 connections. Gold marks the qubits that ran our three circuits." width="90%"></picture></a><br><sub>Drawn from <a href="ibm/circuits.py">our circuits</a> and <a href="results/ibm-comparison.json">the recorded measurements</a>. The layout is <a href="https://github.com/Qiskit/qiskit-ibm-runtime">published by IBM</a>, with <a href="https://www.flickr.com/photos/ibm_research_zurich/54020604001/">a photo of this family</a>.</sub></p>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-replay-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-replay-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-replay-dark.svg"><img src="docs/images/readme/sub-replay-light.svg" alt="How the Replay Works" align="top"></picture>

The three circuits gave 26 different outcomes. Each one is read and judged in its own Virtax machine, and counts as often as IBM measured it. The replay gives exactly the recorded error rates, and adds no new measurement.

**The quantum computer itself was not cloned.** The IBM experiment is separate: it did not find or repair the nginx flaw, and it is no proof of entanglement.

<br>

<a name="rehearsal"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vi-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vi-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vi-dark.svg"><img src="docs/images/readme/title-vi-light.svg" alt="Chapter VI. Rehearsing Tomorrow, Protecting Today"></picture>

**Every critical change deserves a rehearsal before it reaches the world that depends on it.**

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-why-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-why-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-why-dark.svg"><img src="docs/images/readme/sub-why-light.svg" alt="Why Virtax?" align="top"></picture>

<picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/quote-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/quote-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/quote-dark.svg"><img src="docs/images/readme/quote-light.svg" alt="A fresh machine reproduces the configuration. Virtax reproduces the moment." width="100%"></picture>

A running server also lives in its memory, processes, loaded libraries and open connections. We tested 13 states of a live server, each on copies and on a fresh start from the same disk. **In one state, a change of the configuration was not finished:**

<a href="docs/LIVE.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-moment-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-moment-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-moment-dark.svg"><img src="docs/images/readme/band-moment-light.svg" alt="Fresh start from the same disk: did not start. Copies of the running server: 53 of 53 passed." width="100%"></picture></a>

The live server was then upgraded, with its customers connected. `nginx -t` also finds such a configuration, but not whether the upgrade works. [All 13 states](docs/LIVE.md)

<details>
<summary><b>The other state that differed, and why it was our own fault</b></summary>

In our first test, after an update of the library libc on the disk, the fresh server passed and the copies refused the upgrade. The cause was a limit of our own tool, which we then removed. In the other 11 states, both ways agreed.

<p align="center"><a href="docs/images/readme/same-disk-4k.webp"><img src="docs/images/readme/same-disk.webp" alt="Same disk, different realities. A freshly restarted server passes 53 of 53 scenarios. A copy of the running server, which still holds the older library in memory, refuses the upgrade in all 27." width="90%"></a></p>
</details>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-restarts-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-restarts-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-restarts-dark.svg"><img src="docs/images/readme/sub-restarts-light.svg" alt="Where Restarts Are Enough" align="top"></picture>

Plain restarts also find all 33 failures, and for a small server they are often faster. Copies can win when there are many futures and a server takes long to prepare.

<p align="center"><a href="docs/BUSY.md"><picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/band-speed-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/band-speed-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/band-speed-dark.svg"><img src="docs/images/readme/band-speed-light.svg" alt="20 connections: copies 22.9 seconds, restarts 15.3 seconds. 400 connections: copies 29.5 seconds, restarts 37.8 seconds." width="100%"></picture></a><br><sub>Time for 53 futures of nginx, medians of three runners. Gold is the faster way.</sub></p>

Preparing the server with 400 connections takes about one second. Most of this is work of our own test customers, and faster ones would help the restarts. [Measurement and limits](docs/BUSY.md)

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-safety-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-safety-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-safety-dark.svg"><img src="docs/images/readme/sub-safety-light.svg" alt="Safety by Design" align="top"></picture>

[`rehearse.py`](shield/rehearse.py) tries a plan on one copy of the live server. [Our live test](docs/LIVE.md) also stops the upgrade at every step.

<table>
<tr>
<td width="24%" valign="top"><b>Isolated</b></td>
<td>The copies have no way out to the real network, so they never meet a real customer.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Counted again</b></td>
<td>In the live test, a checker that shares no code with the engine calculates the result again.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Unknown means no</b></td>
<td>In the live test, one failed or unknown scenario stops the change.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Looked at again</b></td>
<td>If the live server changed after it was copied, nothing is applied. In <code>rehearse.py</code>, about 0.2 seconds remain between this last look and the change.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>Reversible</b></td>
<td>New connections are tested after the change. If a test fails, the shield switches back.</td>
</tr>
</table>

This is a hackathon prototype for one kind of nginx, not a product for production. [Known limits](docs/STATUS.md#known-limits)

<br>

<a name="verify"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-vii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-vii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-vii-dark.svg"><img src="docs/images/readme/title-vii-light.svg" alt="Chapter VII. Do Not Trust Us. Verify."></picture>

Every result is open to inspection. The evidence is yours to explore.

<p align="center"><a href="https://shritej6.github.io/team-spirit/"><img src="docs/images/readme/demo.webp" alt="Mission Control, our page in the browser, with the 95 recorded futures of the original upgrade" width="90%"></a></p>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-levels-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-levels-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-levels-dark.svg"><img src="docs/images/readme/sub-levels-light.svg" alt="Three Levels of Verification" align="top"></picture>

<table>
<tr>
<td width="24%" valign="top"><b>1. Look</b></td>
<td><a href="https://shritej6.github.io/team-spirit/"><b>Open the demonstration</b></a>, press <b>Replay</b>, click a red dot, then open <b>Before and after</b>. These are recorded runs. There is nothing to install.</td>
</tr>
<tr>
<td width="24%" valign="top"><b>2. Check</b></td>
<td><p>Run the two lines below. You need Git, Python 3.11 or newer, and Linux or a Mac. After about a minute, the last line must say:</p><p><code>All agree. Complete: all 8 recorded runs were checked.</code></p><p>This calculates the totals of these runs again from their <a href="results/app">raw records</a>, compares the files with their published checksums, and runs 450 payment futures again. <b>It does not repeat the nginx upgrade or start any Virtax machine.</b></p></td>
</tr>
<tr>
<td width="24%" valign="top"><b>3. Repeat</b></td>
<td><p>You need x86-64 Linux with KVM and 16 GB of memory. <a href="engine/README.md#try-it">Build and install our version of Virtax</a>, build the shield and its older version <a href=".github/workflows/build-shield.yml">as in this workflow</a>, and run <a href="scripts/test-upgrade.sh">the killed upgrade</a>. <code>./run doctor</code> says what is missing.</p><p>Expected: 33 of 95 failed before the correction, and 0 of 53 after it. <a href=".github/workflows/split.yml">GitHub runs this test too</a>: <a href="https://github.com/shritej6/team-spirit/actions/runs/53070070526">a recorded run</a>.</p></td>
</tr>
</table>

```sh
git clone https://github.com/shritej6/team-spirit && cd team-spirit
./run verify
```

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

| Related work | What is different here |
|---|---|
| [S²E](https://s2e.systems/)<br>Explores many paths of a software stack in a virtual machine | We split at the answer of a device, and each path has a probability |
| [QisMC](https://arxiv.org/abs/2608.24320)<br>Checks a model of a Qiskit program | We run the real program with its Linux. We prove no general properties |
| [Ramsauer and Mauerer](https://arxiv.org/abs/2507.19212)<br>A quantum computer as a device of the operating system | Our device can be copied while a request is open |
| [Plug](https://github.com/yuzuru99/virtax-plug), in this hackathon<br>Copies a machine in the middle of a disk request | Ours is for quantum results, and adds up probabilities |
| [blackout](https://github.com/swiftbotlabs/blackout) and [badluck](https://github.com/skillmerc/badluck), in this hackathon<br>Combinations of power cuts of a cluster. Many schedules of one test | Other causes of failure |
| [Hotfix](https://github.com/Oluwatimothy/hotfix) and [Retcon](https://github.com/amdonatusprince/retcon), in this hackathon<br>Change a running kernel. Change a leaked secret | The shield changes the key exchange of a running server |

We copied no code from any of them. We read their descriptions and not all of their code, so we can have missed something.
</details>

### <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/sub-resources-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/sub-resources-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/sub-resources-dark.svg"><img src="docs/images/readme/sub-resources-light.svg" alt="Resources" align="top"></picture>

<b>Understand it</b><br><a href="docs/ARCHITECTURE.md">Architecture</a> | <a href="docs/INTERFACES.md">Interfaces</a> | <a href="docs/DECISIONS.md">Decisions</a> | <a href="docs/SCREEN.md">Mission Control</a>

<b>Use it</b><br><a href="engine/README.md">Engine</a> | <a href="shield/README.md">Shield</a> | <a href="docs/OWN_PROGRAM.md">Test your own program</a> | <a href="demo/README.md">Examples</a> | <a href="scripts/README.md">Scripts</a>

<b>Check it</b><br><a href="results/README.md">Results</a> | <a href="docs/VALIDATION.md">Validation</a> | <a href="checker/README.md">Checker</a> | <a href="evidence/README.md">Evidence</a> | <a href="release/README.md">Release check</a> | <a href="docs/STATUS.md#known-limits">Known limits</a>

<b>Project</b><br><a href="CONTRIBUTING.md">Contributing</a> | <a href="SECURITY.md">Security</a> | <a href="CHANGELOG.md">Changelog</a> | <a href="docs/LICENSING.md">Licences</a>

<br>

<a name="end"></a>

## <picture><source media="(prefers-color-scheme: dark) and (max-width: 600px)" srcset="docs/images/readme/title-viii-phone-dark.svg"><source media="(max-width: 600px)" srcset="docs/images/readme/title-viii-phone-light.svg"><source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/title-viii-dark.svg"><img src="docs/images/readme/title-viii-light.svg" alt="Chapter VIII. Tomorrow, Rehearsed"></picture>

<div align="center">

The world cannot go offline to secure its future.

**Built on Virtax. Proven through evidence. By Team Spirit.**

</div>

<p align="center"><sub><a href="https://github.com/shritej6">shritej6</a> and <a href="https://github.com/karriv1508">karriv1508</a><br>Our code is Apache-2.0. The driver and the changes to Virtax have <a href="docs/LICENSING.md">other licences</a>.</sub></p>
