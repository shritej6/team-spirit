# Results

What did we measure, and where is the proof? This folder has the raw output behind every number that we publish. The table below says what each file shows and which command made it. The sections after it give the results in words, with their limits.

The main result: an upgrade of a running nginx was killed at each of its steps, each in its own copy of one machine. It went wrong in 33 of 95 copies before our fix, and in 0 of 53 after it. Copies save time only when the start is slow or there are many cases: for a small nginx they do not.

Some words: a **future**, or world, is one way that a program can go on, and each runs in its own copy of a machine. "Nested" means that our machines ran inside the virtual machine of a GitHub runner. The quantum device is simulated in every test. Two kinds of recorded data come from real quantum computers: Google's recordings and the files `ibm-physical`.

- The upgrade of nginx: [1,000 upgrades](#1000-live-upgrades), [killed at each step](#the-upgrade-killed-at-each-of-its-steps), [rehearsed on a copy](#the-rehearsal-on-a-copy-of-the-live-server), [kill and power cut](#a-kill-and-a-power-cut-from-one-instant), [live server against fresh start](#does-a-copy-of-the-live-server-say-something-else-than-a-fresh-start-in-2-of-13-states)
- What copies cost: [when they are worth it](#when-copies-are-worth-it), [a small nginx](#is-a-copy-cheaper-than-a-new-start-for-nginx-no), [why they were slow](#why-were-copies-slow-and-what-did-we-change), [a busy nginx](#a-busy-nginx-copies-win-once-it-takes-half-a-second-to-prepare), [when the method helps](#when-this-method-helps-and-when-not)
- Other software: [NVIDIA's bug](#nvidia-cudaq-qec-1010-1000-worlds-for-each-row), [a Valkey cluster](#a-valkey-cluster-whose-links-break-211-cases), [a payment](#a-payment-whose-messages-get-lost), [Ubuntu's own update](#ubuntus-own-update-stopped-halfway)
- Several machines or servers: [groups](#machines-that-are-copied-together), [a power cut](#two-servers-and-one-that-loses-its-power), [other losses](#a-server-lost-early-in-the-middle-late-or-for-a-moment)

## The files

| File | Shows | Made by |
|---|---|---|
| [worlds-1000.json](worlds-1000.json) | 1,000 worlds from one saved machine | `scripts/bench-worlds.sh` |
| [cudaq-qec-1010-virtax.json](cudaq-qec-1010-virtax.json) | NVIDIA cudaq-qec #1010 in real machines, at three error rates | `scripts/test-nvidia.sh` |
| [chip-virtax.json](chip-virtax.json) | One recording, each different shot in a machine of its own | `scripts/test-chip.sh` |
| [chip-recordings.json](chip-recordings.json) | 26 recordings of Google's chip through NVIDIA's decoding server, without Virtax | `python3 -m chip.compare` |
| [chip-weights.jsonl](chip-weights.jsonl) | Which answer is likelier where it differs from Google's | `python3 -m chip.explain weights` |
| [chip-old-pymatching.jsonl](chip-old-pymatching.jsonl) | The same shots with the decoder of 2022 | `python3 -m chip.explain old` |
| [valkey-211.json](valkey-211.json), [copies](valkey-211-copies.jsonl), [restarts](valkey-211-restarts.jsonl) | A Valkey cluster whose links break during an election, by copies and by restarts | `split.yml` with `cases=211` |
| [start.json](start.json), [each run](start.jsonl) | From how slow a start copies beat restarts | `split.yml`, started by hand |
| [start-20.jsonl](start-20.jsonl) | The same comparison with only 20 futures, from 12 runs | `split.yml`, on each change |
| [app](app) | Eight recorded runs, for the page. On two servers: the upgrade before and after its fix, a power cut, and the three versions of the payment. On a GitHub runner: NVIDIA's fault and the data of Google's chip | `python3 -m app` shows them |
| [NVIDIA](app/nvidia-0101-022610), [Google](app/chip-0101-021852) | Two recorded runs on a GitHub runner (nested), for the page: NVIDIA's fault at an error chance of 1/10,000, and Google's recorded chip data ([run](https://github.com/shritej6/team-spirit/actions/runs/53074419789)) | `KEEP=FOLDER` with `scripts/test-nvidia.sh` and `scripts/test-chip.sh` |
| [two-servers.json](two-servers.json) | Speed on two servers, and three power cuts | `scripts/test-lost-server.sh`, and the page |
| [change-connections.jsonl.gz](change-connections.jsonl.gz) | Open connections of a machine through 80 changes, one line for each change | `scripts/test-hold.sh` in the workflow `hold ours`, [run 53293006502](https://github.com/shritej6/team-spirit/actions/runs/53293006502) |
| [cudaq-qec-1010.json](cudaq-qec-1010.json) | The same bug without Virtax, by random shots | `repro/cudaq-qec-1010/reproduce.py` |
| [planner-claude.json](planner-claude.json) | Six upgrade plans from real Claude, each equal to the plan from the fixed rules | `scripts/try-planner.sh` |
| [upgrade-killed.json](upgrade-killed.json), [older shield](upgrade-killed-before.jsonl), [fixed shield](upgrade-killed-now.jsonl), [planted fault](upgrade-killed-cut.jsonl) | The upgrade killed at each of its steps, each in its own copy of a machine | `scripts/test-upgrade.sh` |
| [older shield](upgrade-repeated-before.jsonl), [fixed shield](upgrade-repeated-now.jsonl) | The same futures of the killed upgrade, run again without Virtax, three times each | `scripts/repeat-upgrade.sh` |
| [rehearsal.txt](rehearsal.txt) | Upgrade plans tried on a copy of a live machine, then the good one on the machine itself | `scripts/test-rehearsal.sh` |
| [same-state.json](same-state.json), [every future](same-state.jsonl), [another machine](same-state-fresh.jsonl), [first try](same-state-first.json) | The older and the fixed upgrade, both tried on copies of one machine that was saved once | `scripts/test-same-state.sh` |
| [ibm-physical](ibm-physical), [worlds](ibm-physical-virtax), [comparison](ibm-comparison.json) | Three small circuits on IBM's **real** quantum computer `ibm_fez`, each different outcome in a machine of its own | `python3 -m ibm.collect --send`, `scripts/test-ibm.sh`, `python3 -m ibm.compare` |
| [ibm-simulated](ibm-simulated), [worlds](ibm-simulated-virtax), [comparison](ibm-comparison.json) | Three small circuits, **simulated**, each different outcome in a machine of its own | `python3 -m ibm.collect --simulate`, `scripts/test-ibm.sh`, `python3 -m ibm.compare` |
| [group.json](group.json), [each save](group-copies.jsonl), [both logs of each world](group-logs.jsonl.gz), [with a network](group-network.worlds) | Three machines that send each other messages, copied together: what is lost, doubled, reordered or impossible | `scripts/test-group.sh`, `group.yml` |
| [live.json](live.json), [every future](live.jsonl.gz), [first run](live-first.json), [its futures](live-first.jsonl.gz), [packages](live-packages.txt) | The killed upgrade on copies of a live server in 13 states, and on a fresh start from the same disk | `scripts/test-live.sh`, `live.yml` |
| [live-after.json](live-after.json), [every future](live-after.jsonl.gz) | The 13 states of a live server again, after the shield was mended | `library.yml`, `scripts/test-live.sh` |
| [power.json](power.json), [each machine](power-machines.jsonl.gz), [first run](power-machines-first.jsonl.gz) | Each step of the upgrade saved once, then two fates from that instant: the upgrade is killed, or the machine loses its power | `scripts/test-power.sh`, `power.yml` |
| [points.json](points.json), [calls and samples](points.jsonl.gz) | How many saved points fit, by the size of the pool, with the engine before and now | `scripts/test-points.sh` |
| [power-sleep.json](power-sleep.json), [each machine](power-sleep-machines.jsonl.gz), [first run](power-sleep-machines-first.jsonl.gz), [quantum device](power-device.worlds) | The machine hibernated at each step of the upgrade, compared with a plain pause | `scripts/test-power.sh`, `demo/power/device.sh`, `power.yml` |
| [copy-speed.json](copy-speed.json), [each measurement](copy-speed.jsonl), [each future](copy-speed-futures.jsonl.gz), [the cause](copy-speed-cause.jsonl) | Why work was slower in a copy, and the nginx upgrade by copies before and after our second monitor patch, next to plain restarts | `scripts/test-copy-speed.sh`, `copy-speed.yml` |
| [copy-speed-mended.json](copy-speed-mended.json), [each measurement](copy-speed-mended.jsonl), [each future](copy-speed-mended-futures.jsonl.gz), [parts and memory](copy-speed-mended-parts.jsonl) | The same comparison with the mended patches, on six runners with three types of processor, and the parts on two more | `scripts/test-copy-speed.sh` |
| [packages.json](packages.json), [each machine](packages-machines.jsonl.gz), [first run](packages-machines-first.jsonl.gz), [with a network](packages-network.jsonl), [versions](packages.txt) | Ubuntu's own update of libc, OpenSSL and nginx, held at many steps: killed, power cut, or gone on ([more](../docs/PACKAGES.md)) | `scripts/test-packages.sh`, `packages.yml` |
| [instant.json](instant.json), [instants](instant-walk.jsonl.gz), [points](instant-points.jsonl.gz), [pairs](instant-pairs.jsonl.gz), [plain](instant-plain.jsonl.gz), [CRIU](instant-criu.jsonl), [the corrected check](instant-crash.jsonl.gz) | The upgrade saved in the middle of each step, many copies of one instant, and the repair killed too ([more](../docs/INSTANT.md)) | `scripts/test-instant.sh`, `instant.yml` |
| [measures.json](measures.json), [each measurement](measures.jsonl), [each future](measures-futures.jsonl.gz), [one future 2,400 times](measures-again.jsonl.gz) | The nginx upgrade run as copies, as plain processes and in fresh machines: time, processor, memory, disk | `scripts/test-nginx-start.sh`, `measures.yml` |
| [order.json](order.json), [played times](order-played.jsonl) | Six orders of work, compared in a simulation of recorded futures | `scripts/compare-order.py results` |
| [shield-upgrades-5.jsonl](shield-upgrades-5.jsonl), and [first](shield-upgrades.jsonl), [second](shield-upgrades-2.jsonl), [third](shield-upgrades-3.jsonl) and [fourth](shield-upgrades-4.jsonl) version | 1,000 live upgrades of nginx each | `shield/tests/thousand.py` |
| [evidence](evidence/README.md) | The killed upgrade, older and fixed shield, each as a package that anyone can check | `python3 -m evidence pack` |

## 1,000 live upgrades
Each upgrade is a fresh nginx with 20 open connections and new ones arriving all the time. It is switched to the new key exchange and back.

| Version of the shield | Upgrades failed | Connections lost | Answers on open connections, all correct | nginx process paused: median, longest |
|---|---|---|---|---|
| 5, now | 0 of 1,000 | 0 of 20,000 | 2,501,961 | 2.1 ms, 14 ms |
| 4 | 0 of 1,000 | 0 of 20,000 | 2,638,600 | 1.6 ms, 14 ms |
| 3 | 0 of 1,000 | 0 of 20,000 | 1,809,211 | 2.4 ms, 20 ms |
| 2 | 0 of 1,000 | 0 of 20,000 | 3,224,530 | 2.6 ms, 21 ms |
| 1 | 0 of 1,000 | 0 of 20,000 | 2,013,110 | 2.3 ms, 23 ms |

Nested x86-64, plain Linux, not in a Virtax machine. The number of answers depends on how busy the computer was: it is not a speed test. The `code` in a summary is Git's id of the folder that was tested: `git rev-parse COMMIT:shield`. Version 4 is the first after the fault below was fixed, and has the files of [pull request 21](https://github.com/shritej6/team-spirit/pull/21); it was the shield until 1 January. Version 5 has the changes of pull requests [60](https://github.com/shritej6/team-spirit/pull/60) and [63](https://github.com/shritej6/team-spirit/pull/63), and the files of `6bc8e92`. Version 3 is the first commit of [pull request 15](https://github.com/shritej6/team-spirit/pull/15/commits), `a975384`; only one test has changed since. Version 1 names its commit instead, `b0155aa`, which has the same files as `44e1312` here.

## The upgrade killed at each of its steps
nginx runs in one machine with 20 customers connected. The machine is copied once for each step of the upgrade, and the upgrade is killed just before that step. Then every old connection must answer, 8 new customers must be served, and a second upgrade must finish the work.

| Upgrade | Futures | Failed | Time |
|---|---|---|---|
| Shield before the fix | 95 | 33 | 32.4 s |
| Shield now | 53 | 0 | 20.6 s |
| Planted fault: ends one worker process of nginx | 6 | 3, as it must | 3.1 s |

[Run](https://github.com/shritej6/team-spirit/actions/runs/53070070526), on a GitHub runner with 4 CPUs (nested). Every future gave a verdict. In 22 of the 33, customers with an open connection were cut off. In the other 11, nginx's main process had died, so the upgrade could not be run again. The older shield called into nginx step by step, and nginx crashed when the shield was killed in between. Now nginx loads the agent alone, which also takes fewer steps. Without Virtax the same counts came out. They also came out on two boxd servers, started from Mission Control: [33 of 95](app/upgrade-before-0101-030518) before, and [0 of 53](app/upgrade-now-0101-020849) now.

The shield changed on 1 January, so this was [recorded again](https://github.com/shritej6/team-spirit/actions/runs/53143440636): 0 of 53 failed, 33 of 95 with the older shield, and 3 of 6 with the planted fault. [The package](evidence/README.md).

**Repeated without Virtax:** the checker ran all 148 futures again on a plain GitHub runner, three times each ([run](https://github.com/shritej6/team-spirit/actions/runs/53120179613)). Every run ended as in its Virtax machine, and for the same reason: 33 of 95 failed with the older shield, 0 of 53 with the fixed one. Only the number of connections cut off changed, 4 or 16 of 20, because it depends on which worker process held them. In the 11 futures without a main process, its workers still served pages: a check that only asks for a page would have missed them. It is the same mission on both sides, so this does not check how the mission judges.

One of the 33, step 30, passed in 25 of 2,400 more tries ([more](#did-every-way-give-the-same-verdict)). We now doubt that nginx survived in those: a crashed process looks alive until Linux has handed its memory to the crash reporter, and our check could be quicker ([why](../docs/INSTANT.md)). The check is corrected since 1 January. The fixed shield never failed.

Every future has the same share, so 33 of 95 counts steps. It is not the chance of a failure in real life: those steps last only a few milliseconds.

**The same futures, before and after the fix:** all 52 steps of the fixed upgrade are also in the older one. Of the 33 failures, 6 were at such a step, and now pass. The other 27 were at steps that the fix took out. No failure is new (`python3 -m app.compare`).

## The rehearsal on a copy of the live server
nginx runs in one Virtax machine, and one connection to it stays open during the whole test. The machine is copied from memory while it runs. The copy is alone on its own network, with no way out. The plan is tried there, and fixed rules judge what was measured.

| Plan | Tried on a copy | Answer | The live server |
|---|---|---|---|
| Leaves out the older key exchanges | yes | Refused: older customers would be locked out | unchanged |
| Is for another version of OpenSSL | yes | Refused: the server has 3.0.13 | unchanged |
| Has a field that is not allowed | no, refused before | Refused | unchanged |
| Good, written by Claude | yes | Accepted, then used on the live server | upgraded |

The open connection still answered after the refused plans, and after the upgrade of the live machine ([run](https://github.com/shritej6/team-spirit/actions/runs/53100224418), on a GitHub runner, nested). During that upgrade its three nginx processes were paused for 20.6, 6.8 and 11.2 ms. [The file](rehearsal.txt) has the lines of the script about the plans, without the times that GitHub puts in front.

This test does not kill the upgrade. [Another one does, on copies of the live machine](#does-a-copy-of-the-live-server-say-something-else-than-a-fresh-start-in-2-of-13-states).

## NVIDIA cudaq-qec #1010, 1,000 worlds for each row
| Chance of each error | Second shot wrong, at least | At most | Control | Time | Random shots for a range as narrow, calculated |
|---|---|---|---|---|---|
| 1/1,000 | 0.351% | 1.117% | 0 of 1,000 worlds | 136 s | 1,900 |
| 1/10,000 | 0.0394% | 0.0478% | 0 of 1,000 worlds | 136 s | 985,000 |
| 1/100,000 | 0.003994% | 0.004078% | 0 of 1,000 worlds | 147 s | 898,000,000 |

"At least" is rounded down and "at most" up, here and below. The time is for the program with the bug, on a GitHub runner with 4 CPUs, without installing. The checker repeated all 29 failed worlds of each row without Virtax and agrees.

Mission Control shows a later run of the second row. Its counts and both ends of its range are the same, but it was slower: 173 s with the start of the machine.

## A Valkey cluster whose links break, 211 cases
Six unchanged Valkey 9 servers run in one machine. One primary is killed. Before the others elect a new one, some of the 20 directed links between them break: none, one or two, so 211 cases. Each link breaks with a chance of 1/100.

The cluster does not heal in 74 of the 211 cases, and its failure rate is between 3.88% and 3.99%. Worked out by hand, four links matter and the rate is 3.94%. This is how an election must behave, not a fault in Valkey.

Every case was also run by starting a new cluster. **Both ways gave the same answer in all 211 cases, in each of six runs.** Time and processor time of each, on GitHub runners with 4 CPUs:

| Restarts at once | Copies, 16 at once | Restarts | |
|---|---|---|---|
| 24 | 113 s, 313 s | 304 s, 465 s | [run](https://github.com/shritej6/team-spirit/actions/runs/53057594588) |
| 32 | 100 s, 218 s | 252 s, 749 s | [run](https://github.com/shritej6/team-spirit/actions/runs/53057600681) |
| 48 | 107 s, 260 s | 194 s, 712 s | [run](https://github.com/shritej6/team-spirit/actions/runs/53057606607) |
| 64 | 116 s, 322 s | 182 s, 666 s | [run](https://github.com/shritej6/team-spirit/actions/runs/53059406336) |
| 96 | 103 s, 281 s | 134 s, 460 s | [run](https://github.com/shritej6/team-spirit/actions/runs/53059412584) |
| 128 | 97 s, 202 s | 152 s, 540 s | [run](https://github.com/shritej6/team-spirit/actions/runs/53059418212) |

Copies were about 1.3 times faster than the best setting of restarts (median 105 s against 134 s), with about 60% of its processor time. That is a small gain. The best setting of restarts was run once. The time of the copies does not count the one start of the cluster that they share. Each method ran on a runner of its own.

## When copies are worth it
Copies cost something too, so for a program that starts fast, starting again is better. To find the limit we ran the same program with starts of four lengths, 200 futures each, both ways on one GitHub runner with 4 CPUs (`scripts/test-start.sh`). The rival is the cheapest one we know: a plain process for each case, 4 at once. Three runs, each on its own runner, and the second with the restarts first. The table has the medians of [this run](https://github.com/shritej6/team-spirit/actions/runs/53081996153).

| The program is ready after | Copies, 8 at once | Restarts | Processor time, copies and restarts |
|---|---|---|---|
| 0.1 s | 16.2 s | **8.2 s** | 49 s and 33 s |
| 0.3 s | **16.4 s** | 24.3 s | 49 s and 97 s |
| 1 s | **16.5 s** | 80.9 s | 50 s and 323 s |
| 3 s | **19.1 s** | 243.3 s | 53 s and 971 s |

**For this made-up program with 200 futures, copies win from a start of about 0.2 seconds**, by a straight line between the first two rows. That is no general limit: [nginx starts in 0.3 s, and there copies lose](#is-a-copy-cheaper-than-a-new-start-for-nginx-no). Both ways gave the same answer in every case. The time of the copies includes the start of the one machine that they share.

**With few futures, copies lose.** Each change to this repository runs the same test with 20 futures and a start of 0.3 seconds. In [12 such runs](start-20.jsonl), copies took 5.5 to 8.4 s, and restarts 2.2 to 2.7 s. We did not measure at how many futures, between 20 and 200, copies begin to win.

What this does not show: the start is pure computing. A start that mostly waits can be restarted many times at once, and then copies win later, as with Valkey above. A program with much memory makes each copy dearer. And a plain process is not a whole machine: where each case needs a new machine, restarts cost more than here.

## A kill and a power cut, from one instant
Virtax saves memory and disk of one instant together. So each step of the upgrade was saved, and two machines were started from it: one with its memory, in which the upgrade was killed, and one from the disk alone, as after a power cut. The fixed shield passed both at all 53 steps, each saved at three times. The older shield failed the kill at 33 of 95 steps and no power cut. After a power cut nginx is safely back at the old encryption: the upgrade is not kept.

A planted fault, nginx's settings written in place, passed every kill and then stopped nginx from starting after the power cut. So a test that only kills programs does not see it. The test also found that `undo` ended with an error if the upgrade was killed at one certain step; nobody was cut off. One state of the disk for each save, not every order of writes.

Hibernated for 1, 10 or 60 seconds at any step, the upgrade finished and nobody in the machine was cut off (159 of 159). With only the upgrade paused for 10 seconds or more, customers were cut off at 14 of 53 steps. The two are not equals: a hibernated machine serves nobody while it sleeps. 1,103 and 354 machines, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53138431439)), counted again from the raw lines. [Details and limits](../docs/POWER.md).

## Ubuntu's own update, stopped halfway
Here nothing under test is ours. We held Ubuntu's normal update of libc, OpenSSL and nginx on a running web server at 66 of its 5,498 steps. From each we killed the update, or cut the power. **No instant gave the two different verdicts**, and nginx served and started again each time. At 60 steps, running the update again completed it. At 6 it did not, after a kill and after a power cut alike: the package must be installed again by its name, as dpkg itself says. With dpkg's faster setting from Ubuntu's container image, and with a module added to nginx, there was no difference either. So here the copies of one instant confirmed that the two fates agree, and found no fault. Three of our expectations were wrong, and [the document](../docs/PACKAGES.md) says so.

## Is a copy cheaper than a new start for nginx? No
These numbers are from before our second monitor patch. [With it](#why-were-copies-slow-and-what-did-we-change), copies tie or win with many futures on some processors, lose on one, and still lose with few.

**For our nginx upgrade, plain Linux processes started again for each future are faster than copies.** They needed 20 s where copies needed 32 s (53 futures, medians of three runs). They also needed less processor time and no disk. nginx with 20 customers is ready again in about 0.3 s, and that is too little to save.

We measured three ways to run the same futures, with the same checks, on the same GitHub runner with 4 CPUs (nested):
- **Plain processes:** each future starts nginx, connects its customers, then kills the upgrade and checks. Each has its own network, files and process numbers on ordinary Linux, so many run at once. No container engine, and nothing is written to disk.
- **Copies:** one Virtax machine starts nginx and connects the customers once. Each future is a copy of it. The time includes the start of that machine.
- **Fresh machines:** a new Virtax machine from the same disk for each future.

Each way ran at several settings, in three runs on three different runners, in a turning order. The table has the setting with the lowest median time.

| Upgrade | Way | Best at once | Time, median (range) | Processor time | Memory added, peak | Disk added, peak |
|---|---|---|---|---|---|---|
| Shield now, 53 futures | **Plain** | 8 | **20.3 s** (19.5 to 28.7) | 81 s | 344 MB | 0 |
| | Copies | 4 | 31.8 s (22.2 to 41.7) | 112 s | 388 MB | 279 MB |
| | Fresh machines | 8 | 43.2 s (41.1 to 59.9) | 171 s | 1,344 MB | 283 MB |
| Older shield, 95 futures | **Plain** | 4 | **35.8 s** (34.4 to 50.7) | 139 s | 233 MB | 8 MB |
| | Copies | 4 | 50.2 s (34.2 to 65.6) | 186 s | 418 MB | 276 MB |
| | Fresh machines | 8 | 74.0 s (70.3 to 100.6) | 294 s | 1,417 MB | 269 MB |
| Planted fault, 6 futures | **Plain** | 8 | **1.9 s** (1.9 to 2.6) | 7 s | 217 MB | 0 |
| | Copies | 16 | 5.8 s (4.2 to 6.2) | 12 s | 331 MB | 270 MB |
| | Fresh machines | 8 | 4.7 s (4.2 to 6.0) | 17 s | 956 MB | 270 MB |

The ranges are wide because the runners had different processors. On each runner by itself, plain was faster for the shield of now: 19.5 against 22.2 s, 20.3 against 31.8 s, and 28.7 against 41.7 s. The closest result was the older shield on the first runner, the only one with an Intel processor: 34.4 against 34.2 s, a tie. There, copies one at a time also used less processor time than plain at any setting. Copies did beat fresh machines, except with 6 futures.

[All measurements](https://github.com/shritej6/team-spirit/actions/runs/53118313607), `scripts/test-nginx-start.sh`. [Medians and ranges](measures.json), [one line for each measurement](measures.jsonl), [one line for each future](measures-futures.jsonl.gz).

### Did every way give the same verdict?
**In 153 of 154 futures, yes, in all 48 measurements of each. In one, no.** It is step 30 of the older, faulty shield, killed just after it changed the registers of nginx's main process. It failed in 47 measurements and passed in one, and that one was with plain processes.

So we ran that future 2,400 more times, only as plain processes, half of them before Virtax was on the host ([run](https://github.com/shritej6/team-spirit/actions/runs/53123396069), [lines](measures-again.jsonl.gz)). nginx survived in 25: 12 before Virtax was installed, and 13 after. 24 of the 25 were on one of the three runners, in 800 tries, so the chance depends on the computer. Later tests point to a race between the crash reporter of the computer and our check, and not to chance inside the shield ([why](../docs/INSTANT.md)). We did not catch such a case in the act. So these 25 are probably false passes. With the old check, "33 of 95 failed" held for most runs, and not for every run. The shield of now passed all its 53 futures in all 48 measurements.

### Where the time of a future goes
Median seconds for the shield of now, two at a time:

| Part | Plain | Copy | Fresh machine |
|---|---|---|---|
| Get a machine: copy the disk, start, wake up | | 0.14 | 0.92 |
| Start nginx, connect the customers | 0.32 | shared | 0.40 |
| The killed upgrade | 0.20 | 0.40 | 0.15 |
| The checks | 0.45 | 0.72 | 0.44 |
| Clean up | in the rest | 0.14 | 0.10 |

- A copy saves 0.3 s of preparation, and pays about that much to be made and removed.
- **The same work is slower in a copy:** 1.1 s for the upgrade and the checks, against 0.6 s in a fresh machine. So it is not the machine, but that it was just copied. We later [found the cause](#why-were-copies-slow-and-what-did-we-change): writes to memory that was read before.
- All copies together also share about 2.8 s: 1.8 s to start the machine, 0.2 s to save it and 0.7 s at the end. With 6 futures this is half of the time.

For copies to be as fast, the preparation would need about 0.9 s more of processor work for each future with the shield of now, and 0.6 s with the older one. This is calculated from the medians, not measured.

### How many at once
Seconds for the 53 futures of the shield of now, medians:

| At once | 1 | 2 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|---|
| Plain | 50.5 | 26.9 | 20.8 | **20.3** | 20.7 | 21.1 |
| Copies | 63.8 | 37.3 | **31.8** | 32.2 | 32.8 | not run |
| Fresh machines | not run | 60.2 | 43.6 | **43.2** | 44.4 | not run |

With 4 CPUs, more than 4 at once gains almost nothing and costs memory: 16 copies added 788 MB, 16 plain futures 701 MB, and 16 fresh machines 2,678 MB.

### Memory and disk: promised and used
- **Memory:** each machine is promised 512 MB, so 16 copies are promised 8 GB. The host used 0.8 GB more. Ten seconds after the end, 50 MB or less was still in use (median for the shield of now, at 4 or more at once).
- **Disk:** Virtax's pool is promised 24 GiB. At the end of a whole run its file took 0.50 to 0.55 GB. The first copies on a host added about 0.16 GB to that file, which stayed. Both ways with Virtax also took about 0.28 GB outside the pool while they ran, and gave it back. We did not find out for what.
- **Before any future runs:** to install Virtax took 73 to 110 s, and to make its boot disk 33 to 35 s. The folder for the plain way took 18 to 33 s. None of this is in the tables.
- Virtax at rest is no burden to the rival: the host used 0.2 to 0.5 s of processor time in 20 s with it, and 0.2 to 0.3 s without. Plain processes took 21.1 s before Virtax was installed and 20.8 s after, both 4 at once.

### What this does not show
- **It does not say that copies never help.** They won for a program with a longer start and 200 futures, and for the Valkey cluster. It says that they do not help for an nginx that starts in 0.3 s.
- The "0.2 seconds" of the made-up program is not a general limit. nginx needs more than that, and copies still lose. The likely reasons: fewer futures, and much more work after the copy.
- An nginx with many more customers takes longer to prepare, and there [copies win](#a-busy-nginx-copies-win-once-it-takes-half-a-second-to-prepare). We did not test one with a big cache on disk: a restart finds those files again.
- A part of the 0.3 s is the work of our own customers in this test, and not of nginx. With faster ones, 20 customers took 0.07 s, and plain won by a third.
- Plain processes share the kernel of the host. If a future can harm the kernel, or if the machine cannot be started again as it was, this rival is not possible. Then the fair rival is a fresh machine, and copies were faster than that with 53 and 95 futures.
- Everything ran nested, on runners whose neighbours we cannot see. On a server of our own the machines may be faster. Three runs are few.
- Memory and disk were read four times a second for the whole host, so a shorter peak is missed. Memory is the total less what Linux calls available. We cannot split it between futures.
- Of the other ways to copy processes without a virtual machine, only CRIU was tried, and only whether it can save nginx at each step: it refused at the 24 steps where nginx was held ([more](../docs/INSTANT.md)). How fast it is was not measured.

## Why were copies slow, and what did we change?
**A copy lost its time when it wrote to memory that it had already read.** Its first read maps the page of its parent. Its first write must then take that mapping away and make a page of its own. In a copy this happened about 2,050 times for each future, and in a fresh machine 1 to 3 times.

We tested this cause. When the same pages were made the copy's own before it ran, the upgrade and its checks took 0.64 s in place of 1.08 s. When the same pages were loaded for reading only, they took 1.84 s, so loading memory early is not the answer. (One GitHub runner, nested. A second runner showed the same: 0.82, 1.39 and 1.91 s.)

Our [second patch](../virtax/patches/0002-give-a-copy-the-pages-it-will-write.patch) does this. The first copy leaves a list of the pages that it wrote, and later copies of the same machine get these pages before they run. The list holds places and no contents. Only machines with our quantum device leave and use such a list, because it is left when the program gives its verdict. Other Virtax machines are as before. A wrong list costs time and changes no byte. In a test, 12 copies each checked 64 MB of memory and all were right. With a planted leak between copies, 7 of the 12 failed, as they must.

Three runs, each on its own GitHub runner with 4 CPUs (nested), in a turning order. Each row has the setting with the lowest median time:

| Upgrade | Way | Best at once | Time, median (range) | Processor time | Memory added, peak |
|---|---|---|---|---|---|
| Shield now, 53 futures | Plain | 32 | 29.3 s (29.2 to 30.1) | 117 s | 1,411 MB |
| | Copies, before | 4 | 41.3 s (40.3 to 42.4) | 153 s | 367 MB |
| | Copies, after | 4 | 28.9 s (28.9 to 30.2) | 105 s | 426 MB |
| Older shield, 95 futures | Plain | 4 | 51.2 s (49.4 to 52.0) | 200 s | 215 MB |
| | Copies, before | 4 | 66.3 s (64.5 to 66.9) | 254 s | 370 MB |
| | **Copies, after** | 4 | **44.6 s** (43.0 to 45.6) | 167 s | 484 MB |
| Planted fault, 6 futures | **Plain** | 8 | **2.7 s** (2.6 to 2.8) | 10 s | 193 MB |
| | Copies, before | 8 | 6.1 s (6.0 to 6.4) | 16 s | 342 MB |
| | Copies, after | 2 | 6.0 s (5.9 to 6.1) | 11 s | 316 MB |

- **Shield of now: a tie.** Plain needs only 191 MB at 4 at once, for 29.4 s.
- **Older shield: copies were faster on these three runners**, by 10 to 16%. On a newer processor it is a tie, see below.
- **Six futures: plain restarts are more than twice as fast.** The shared start of the machine costs too much.
- At 4 at once, the patch took 28 to 35% off the time of the two large cases. It added up to 118 MB to the peak of memory.
- All 7,392 verdicts agreed between the ways.

**On other processors.** Those three runners had the same one, an AMD EPYC 7763. We measured again on six runners, and list them all ([first three](https://github.com/shritej6/team-spirit/actions/runs/53203698046), [last three](https://github.com/shritej6/team-spirit/actions/runs/53212153403)). At 4 at once, the patch took 19 to 34% off the time of the two large cases on every one. Each number is the best setting of that way on one runner:

| Processor (runners) | Shield now: plain, copies after | Older shield: plain, copies after |
|---|---|---|
| AMD EPYC 7763 (2) | 28.3 and 28.8 s, 28.6 and 28.8 s | 49.5 and 50.4 s, **43.8 and 44.3 s** |
| AMD EPYC 9V74 (3) | **20.2 to 21.3 s**, 23.1 to 24.1 s | 35.5 to 36.9 s, 35.5 to 36.2 s |
| Intel Xeon 6975P-C (1) | 18.4 s, 18.1 s | 31.8 s, **28.1 s** |

**So for this small nginx copies do not always beat plain restarts:** on the EPYC 9V74 plain was faster for the shield of now, and equal for the older one. All 14,784 verdicts agreed. On two more Intel processors every byte was right in 12 of 12 copies, and a planted leak was found ([run](https://github.com/shritej6/team-spirit/actions/runs/53209177443)).

**A kernel that cannot tell what was written.** The patch needs a mark that Linux keeps for each written page. Some kernels, such as Linux 7.0 on arm64, take the order to mark and mark nothing. Before, the gain was then lost without a word. Now the monitor tries the marks on three pages of its own, and says in its log when they do not work.

What this does not show: compare times only within one table, as runners differ. We did not measure on a computer that is not nested, and the gain may be smaller there. [The comparison](https://github.com/shritej6/team-spirit/actions/runs/53137693432), [the cause](https://github.com/shritej6/team-spirit/actions/runs/53134463379).

## A busy nginx: copies win once it takes half a second to prepare
We gave nginx up to 1,600 open connections, or up to 4,000 earlier customers whose TLS sessions it keeps in memory. A plain restart must make all of that again by traffic. 53 futures, medians of three GitHub runners (nested), bold where a way won on all three:

| State | To prepare | Plain | Copies |
|---|---|---|---|
| 20 open connections | 0.07 s | **15.3 s** | 22.9 s |
| 200 open | 0.50 s | 26.1 s | 26.6 s |
| 400 open | 0.95 s | 37.8 s | **29.5 s** |
| 1,600 open | 3.7 s | 107.6 s | **69.9 s** |
| 4,000 customers gone | 4.9 s | 118.5 s | **30.0 s** |

- **The last row depends on a setting.** With session tickets, which nginx uses unless told otherwise, a restart would lose much less.
- **With few futures copies win only after a long preparation.** With 6 futures, plain won at 1,600 open connections (12.6 s against 21.7 s).
- Copies always needed more memory.
- All 7,722 verdicts agreed, so here copies saved time and found nothing more.
- Most of the preparation is work of our own test customers. A faster customer program would help the plain way.

Rules written before the run, four expectations that were wrong, and limits: [BUSY.md](../docs/BUSY.md). [The measurement](https://github.com/shritej6/team-spirit/actions/runs/53204067030), [the closer look](https://github.com/shritej6/team-spirit/actions/runs/53209494488).

## Does a copy of the live server say something else than a fresh start? In 2 of 13 states
A fresh nginx is faster to test, but it is not the server that runs now. So we brought a live nginx into 13 states that a restart ends, and ran the kill test both ways: on copies of the live machine, and on an nginx started from the same disk. The states were written down before the first run.

| State | Copies of the live server | Fresh start from its disk |
|---|---|---|
| libc updated on the disk, nginx still uses the older file | refused, 27 of 27 | passed, 53 of 53 |
| A change of the configuration is not finished | passed, 53 of 53 | nginx does not start |
| The 11 others | all passed | all passed |

**After the fix:** the shield now reads the libc file that nginx really uses. In [the same test again](https://github.com/shritej6/team-spirit/actions/runs/53143440636) (nested), all 53 copies passed after an update of libc, and the live server was upgraded. So one state still differs: nginx does not start from a disk with an unfinished configuration. [More](../docs/LIVE.md#after-the-fix). The table and the rest of this section are from before.

In the first, the shield refused without harm, and it would have done so on the live server too. In no state did a copy find customers cut off that a fresh start missed. Both differences can also be found by simpler checks: a look at the files that nginx uses, and `nginx -t`.

The live machine was saved once for each test. Each customer in another machine then waited once, for 105 to 195 ms. It was upgraded only after every copy had passed, and the same connections still answered. Two runs gave the same verdicts ([second](https://github.com/shritej6/team-spirit/actions/runs/53133817221), [first](https://github.com/shritej6/team-spirit/actions/runs/53132437141)), nested. The first is marked as failed because of a fault in our own check. [All states, planted faults and limits](../docs/LIVE.md).

## Machines that are copied together
Two machines send each other numbered messages, and a third has the group copied in the middle of that. **This is not one atomic snapshot:** Virtax saves one machine at a time. In the normal runs the saves of a group were done within 78 to 97 ms (medians of two runs), 988 ms at most. The engine answers no machine of the group until all are saved.

In 126 group saves with 843 messages under way, no copy lost, doubled or reordered a message, or had one that its sender never sent. That includes saves half a second apart, 46 planted failures of saves and starts, and an engine killed 15 times. With an engine that goes on answering between the saves, 63 of 64 worlds had such faults, so the test sees them.

This holds only for messages through the engine. Machines with a network cannot be copied as a group: Virtax refuses the copies, and those worlds stay unknown. Nested, on one server ([run](https://github.com/shritej6/team-spirit/actions/runs/53128961399)). [What is guaranteed and what is not](../docs/GROUPS.md).

## Two servers, and one that loses its power
1,000 futures of one machine on two boxd servers with 8 CPUs each ([numbers](two-servers.json), `scripts/test-lost-server.sh`). The servers share one disk, and Virtax places each copy by itself.

| Run | Time | Futures with a result |
|---|---|---|
| Both servers, undisturbed | 32.3 s | 1,000 |
| One server cut off after a third of that time | 62.5 s | 1,000 |
| Cut off from the page, live | 82.3 s | 1,000 |
| Cut off from the page, live, and silent machines given up after 30 s, not 60 | 53.6 s | 1,000 |

**Every future ended with the same verdict in all four runs.** 11, 10 and 10 had to start again on the server that was left. The cut is an instant restart of the kernel, with no goodbye and nothing written out. The server that holds the shared disk and the engine is the one that stays: if that one is lost, the run stops.

It took three tries to pass. In the first, all futures had run, but the record was thrown away because of a disk that the lost server still held. In the second, one future never got a result, and the test called that a pass because it compared files that were not there. Both faults are fixed and have tests. The two runs from the page came after that, and passed.

Two servers are not twice as fast. Before the fixes, the best setting of one server gave 1,174 futures a minute and the best of both 1,691, which is 1.4 times as many. With 32 at a time, two of the six runs failed: one on the second server alone, and one on both. After the fixes, three runs of three ended well, with 1,754 to 1,899 a minute.

## A server lost early, in the middle, late or for a moment
The power cut above is real, but it came at one moment only. For the other moments we had no two servers, so two other tests stand in for them.

**Real machines on one server** (nested, [numbers](recovery.jsonl), `scripts/test-recovery.sh`, [run](https://github.com/shritej6/team-spirit/actions/runs/53132464586)). 60 futures, 4 at a time, each slowed to last over 2 s, and given up after 10 s of silence. Undisturbed: 33.7 s.

| Loss | Ended before it: early, middle, late | Started again | Whole run |
|---|---|---|---|
| The monitors of all running futures killed | 3, 30, 56 | 1, 3, 3 | 36.6, 43.2, 44.1 s |
| The same monitors stand still for 3 s | 4, 30, 56 | none | 36.2, 37.4, 37.1 s |
| Virtax's worker stopped for 10 s | 4, 30, 56 | 4, 4, 0 | 45.3, 46.8, 45.1 s |
| The worker stopped for 45 s near the end | 56 | none | 65.3 s |

**In all ten runs each of the 60 futures ended with its undisturbed verdict, counted once, and the separate checker agreed with the totals.** After the monitors were killed, the last lost future had its result 12.0 to 12.2 s later; about 10 s of that is the wait for silence. In the last row the engine could not remove two disks and named them. `clear` removed them once the worker was back. This loss is longer than three waits for silence, so a future that begins in it can be lost three times and then stays unknown: that happened to one in a [later run](https://github.com/shritej6/team-spirit/actions/runs/53139796152). After Ctrl-C and after a kill of the engine, `clear` removed all that was left (14 and 17 things). A machine and a disk of somebody else stayed.

Two runs before this one failed and are kept. In the [first](recovery-first.jsonl), a lost future gave its place to another that was as likely, and ended without a result: a fault of the engine, now fixed. In the [second](recovery-second.jsonl), the test could not tell which machines were lost, and did not clear again after the worker was back.

**Two simulated servers** ([what each loss did](recovery-simulated.jsonl), `engine/tests/test_lost.py`): power or link lost early, in the middle and late, for a moment, during a save, and with one machine of a group on the lost server. The results were the same as undisturbed. A machine that came back after it was given up was not counted. Times in that file say nothing about real servers.

Not shown: futures that move to a second real server early or late in a run. If the first machine is lost before it was ever saved, all is unknown.

## A payment whose messages get lost
Three customers pay in a shop: two real processes, with a database on disk, in one machine. A request is lost with a chance of 1/100, an answer with 1/100, and the payment service is killed just after it took the money with 1/1000. **These chances are assumed, not measured.** A customer without an answer tries again, three times at most. Each version ran the same 150 futures, 16 at a time, on two servers ([recordings](app); the time is `ended` less `began` in `about.json`).

| Version | Failed futures | Chance of a wrong payment | By hand | Time with set-up |
|---|---|---|---|---|
| No fix | 130 of 150 | 3.2595% to 3.2610% | 3.2609% | 70.2 s |
| A receipt number, the usual fix | 27 of 150 | 0.0020% to 0.0034% | 0.0024%, or 1 in 41,000 | 69.8 s |
| Also "not known yet" when no answer came | 0 of 150 | 0% to 0.0014% | 0% | 69.6 s |

Without a fix, customers are charged twice. With the usual fix nobody is, but after three lost answers a customer hears that the payment failed, and it did not. The last version removes that too. We put these faults into our own example: they are well known, and no product is meant.

The checker calculated the totals again and agrees. It also ran all 450 futures again without Virtax, as normal processes on a Mac, and each ended as it did in its machine. `./run verify` does both.

## Open connections through a change

One machine with 64 MiB was changed 80 times with `vx change`, on GitHub runners. It stood still for 1, 3, 10 or 30 seconds, and the changes were committed and given up in turn. In each change one client only listened, while the machine sent it a line now and then ([all changes](change-connections.jsonl.gz)).

| Build | Where the machine ended | It goes on without a word from the client |
|---|---|---|
| With our patch | the same server | 24 of 24 |
| With our patch | the other server | 24 of 24 |
| Without its part in the worker | both | 0 of 16 |
| Without its part at the ingress | both | 0 of 16 |

No connection was reset during a change. The machine's memory was right in all.

It does not go on at once. After a change that was given up it took at most 1.4 seconds. After a commit it took up to 3.1 seconds when the machine had stood still for 10 seconds or less, and 20.8 to 24.0 seconds when it had stood still for 30. The reason is TCP, which waits longer after each try. So a short stop is what counts.

Not tested here: a server that dies meanwhile, several machines in one change, and connections that the machine itself opened.

## When this method helps, and when not
**Helps: rare failures.** Random tests must wait for a failure to happen. This engine runs the likeliest futures once each, and the smaller the chance of an error, the fewer futures matter. The files give a calculated number of random shots that would make a range as narrow. It comes from the usual 95% formula. We did not run those shots, and special methods for rare events need fewer.

**Helps: software that is slow or hard to start again.** A copy goes on from the middle, with everything loaded.

**Does not help: a small program that starts fast.** The two NVIDIA shots can also be repeated as an ordinary process, and that is faster than copying the machine. We use this case because the bug is real and the answer can be checked in both ways.

**Does not help: errors that are frequent.** With 136 possible errors of chance 1/1000 each, the range is still wide after 1,000 worlds, and about 1,900 random shots do as well.

Apart from the recorded data of Google and IBM, all quantum answers come from a simulated device.
