# Status

Update this file in the same pull request as the work. States: open, claimed, review, done, cut.

## Gates (Milwaukee time, CST)
| Time | Must be true, or it is cut |
|---|---|
| 1 Jan 10:00 | Four worlds from one point (E3). One live upgrade (V1) |
| 1 Jan 20:00 | Halves joined (J1). Unfinished features are cut |
| 2 Jan 09:00 | Feature freeze. Only proof, fixes, README and video |
| 2 Jan 13:00 | First hand-in |
| 2 Jan 15:30 | Final hand-in (rules deadline 16:59) |

## Futures engine: Shritej + Claude
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| E1 | Driver that loads | Our own module loads in a Virtax machine | | done |
| E2 | Device in the monitor | `/dev/qpu0` answers `MEASURE` with a fixed result | E1 | done |
| E3 | Split | One open request, four copies, four different answers | E2 | done |
| E4 | Ledger and planner | F + P + U = 1 after the engine is killed at random | E3 | done |
| E5 | `DRAW` | 1,000 worlds from one point, worlds per minute recorded | E4 | done |
| E6 | NVIDIA cudaq-qec #1010 | Fault repeated and its rate bounded | E5, P1 | done |

## Quantum-safe shield: Venkata + Claude
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| V1 | Live upgrade of one nginx | New connection uses `X25519MLKEM768`, an old one still answers | | done, #4 (`shield/`) |
| V2 | Undo | New connections go back to the old group, nothing drops | V1 | done, #4 |
| V3 | Rehearsal on a copy | A bad plan is refused, the real server is untouched | V1 | done, #4 |
| V4 | Scanner and AI planner | Plan passes the format check. Rule-based fallback works | V3 | done, #4. Tried with real Claude in R7 |
| V5 | 1,000 upgrades under load | Raw results in `results/` | V2 | done, #4 |
| P1 | Reproduce cudaq-qec #1010 without Virtax | Wrong second shot shown by a script | | done |
| P2 | Independent checker | Finds each planted ledger fault | | done |

## Together
| Id | Task | Done when | Needs | State |
|---|---|---|---|---|
| J1 | Teleportation over the upgraded connection | Four worlds right, probabilities add to 1 | E4, V1 | done |
| J2 | README, video of 3 minutes or less, hand-in | Handed in by 13:00, then improved | J1 | open |
| S1 | Stretch: two servers | | all | now R4 |

## Second round: from 31 Dec, evening
`main` stays ready to hand in. Each task has its own branch, and is cut if it does not work by its time (CST). Claim a task here before you start.

| Id | Task | Owner | Done when | Cut at | State |
|---|---|---|---|---|---|
| R1 | Valkey cluster whose links break during an election | Shritej + Claude | Copies with no broken link all heal. Copies and restarts agree on each link. Time and processor time of both are published | 1 Jan 20:00 | done, #10. Copies 1.3 times faster, [table](../results/README.md#a-valkey-cluster-whose-links-break-211-cases) |
| R2 | Group worlds: machines that split together | Shritej + Claude | Teleportation between two machines: 4 worlds, failure rate 0, and exactly 1/4 with one correction left out. Kills between two captures lose nothing | 1 Jan 20:00 | done, #14 |
| R3 | Resident worlds: a finished copy goes back to its open question | Shritej + Claude | 1,000 resets, each with the same memory and processor state | 1 Jan 18:00 | not finished, and nothing else uses it. 300 worlds passed, but few machines went back. A run of 1,000 hit its time limit: not proven |
| R4 | Two servers | Shritej + Claude | The same exact result with worlds on both, and after one server is stopped | 1 Jan 14:00 without shared storage | done, [results](../results/README.md#two-servers-and-one-that-loses-its-power) |
| R5 | Google's recorded chip data through NVIDIA's decoding server | Venkata + Claude | First check: start time and memory, stop above 1 GB. Then the failure rate agrees with the published decoder answers, except for ties | 1 Jan 20:00 | done, #17 and #19 (`chip/`). Long recordings differ, and not in ties |
| R6 | Checker for groups and for recorded data | Venkata + Claude | Finds each planted fault in both new formats | 1 Jan 20:00 | done, #13. Not yet run on an export of real machines in a group, which needs R2 |
| R7 | Upgrade planner with real Claude | Venkata + Claude | One plan passes the format check and the rehearsal. The key stays out of Git | 1 Jan 20:00 | done, #16 |

Shritej + Claude write the formats for R5 and R6 in [INTERFACES.md](INTERFACES.md) first. Both review them.

## Third round: one product, from 31 Dec, night
**See every future of a live system before it happens, and know how likely each failure is.** One engine, one screen ([SCREEN.md](SCREEN.md)) and four missions. Nothing that is built is dropped: this round joins it. Shritej chose it on 31 Dec, and Venkata took N3 and N7 that night.

**1 January: one story.** Two reviews from outside said that no single result stands out. So the README, the [video](VIDEO.md) and the page now lead with mission 1, the live web server, and the other missions are extra examples. Nothing was removed and no result changed. Venkata asked for it and reports that Shritej agreed.

### Where everything that we built goes
| Built | Its place |
|---|---|
| Futures engine, ledger, `MEASURE` and `DRAW` | Runs every mission |
| Shield, rehearsal on a copy, planner with real Claude | Mission 1, safe upgrade |
| Teleportation, also over the upgraded connection (J1) | Proof that the engine is exact: the right answer is known |
| NVIDIA cudaq-qec #1010, Google's recorded chip data | Mission 3, quantum |
| Valkey cluster whose links break | Mission 4, your program: its first real example |
| Groups of machines (#14) | Missions of several machines |
| Two servers with one shared disk | Every mission, and the power cut |
| Independent checker | Recalculates every run |

### Missions
| Mission | It asks |
|---|---|
| 1. Safe upgrade | If the upgrade to quantum-safe encryption is killed at any step, is a customer cut off? |
| 2. Money | If a message or a disk write fails, is somebody charged twice? |
| 3. Quantum | How often does a decoder give a wrong correction? |
| 4. Your program | Which rare disk or network failure breaks it? |

### Tasks
| Id | Task | Owner | Done when | Needs | Cut at (1 Jan, CST) | State |
|---|---|---|---|---|---|---|
| N1 | Machines that cannot stop when 32 run at a time on two servers | Shritej + Claude | Three runs of 1,000 worlds at 32 at a time, no error | | 10:00 | done: three of three. A server under load took 78 s to let go of a disk, and the engine gave up after 60 |
| N2 | Lose a server in mid-run | Shritej + Claude | The same verdict in every world with server B cut off (`scripts/test-lost-server.sh`) | N1 | 12:00 | done, [results](../results/README.md#two-servers-and-one-that-loses-its-power). Three power cuts passed, two of them from the page with the engine after #14 |
| N3 | Mission 1: the upgrade is killed at each of its steps | Venkata + Claude | Each step has a world in which it is killed. Each world checks an old and a new connection. Planted fault: an upgrade that drops a connection must fail | | 16:00 | done, #21. 53 futures, 0 failed. It found a fault in the shield, now fixed. Needed no change in the engine. The same counts on two servers |
| N4 | Mission Control | Shritej + Claude | The points of [SCREEN.md](SCREEN.md) hold on a real run | | 16:00 | done, #23. Runs live: six missions, the power cut and the terminal. Still open: a look by a person who has not seen the project, and 60 frames a second measured in a real window |
| N5 | Step inside a failed machine | Shritej + Claude | A failed machine is kept, and a terminal in it opens from the screen | N4 | 18:00 | done, #23. The first three failed machines are kept until the next run |
| N6 | Missions 2 and 4: disk and network failures, before and after a fix | Shritej + Claude | Finds a planted double charge. The fixed version has none in the same worlds | | 20:00 | done, #26. [Three versions](../results/README.md#a-payment-whose-messages-get-lost) of a payment. Lost messages and a killed service. A disk that fails is not in it |
| N7 | Mission 3 on the screen | Venkata + Claude | A run of the NVIDIA fault and one of Google's data open in Mission Control | N4, #19 | 20:00 | done, #24. Both open as recorded runs. They cannot be started from the page |
| N8 | Replay page with recorded real runs | Shritej + Claude | Opens in a browser with nothing to install, and says that it is recorded | N4 | 20:00 | done. One file of about 260 KB, `./run demo`, and https://shritej6.github.io/team-spirit/ |
| N9 | README and script of the video | Claude drafts, both review | Every number comes from a file in `results/` | | 21:00 | review: a person of each half still reads them. [README](../README.md), and the [script](VIDEO.md) |
| N10 | Video of 3 minutes or less | Shritej | The five scenes below, filmed on real runs | N2, N3, N4 | 1 Jan, night | rough cut with captions is ready, 2:38. Open: a voice, and a last look |
| N11 | Hand-in, which is J2 | Shritej, Venkata checks it | The form is sent, and the link opens without signing in | N9, N10 | 2 Jan, 13:00 | open |
| N12 | `./run demo`, `./run verify`, `./run doctor`: one command, no server needed | Shritej + Claude | On a fresh copy of the repository, a recorded run opens, the checker checks a real run, and `doctor` says in plain words what is missing | N8 | 12:00 | done |
| N13 | Compare two runs: what the fix removed, and what it added | Shritej + Claude | The payment and the upgrade before and after. Steps are matched by what they do, not by their number. What cannot be matched is shown as that | N6 | 16:00 | done. The button "Before and after", and `python3 -m app.compare` |
| N14 | Evidence package: one folder for each run that anyone can check | Venkata + Claude | Says which checks were done and which not. A missing, double or changed record is found. Holds no key, address or machine memory | | 14:00 | done. [Two packages](../results/evidence/README.md) of the upgrade, older and fixed. Runs of the page can be packed too, but do not note which code they tested |
| N15 | Release decision: PASS, BLOCK or REVIEW | Venkata + Claude | The older shield gives BLOCK, the fixed one PASS, half a run REVIEW. A changed or missing result never gives PASS. The exit code can stop a release in CI | N14 | 18:00 | done, #30. Shown on the page too. [How to use it](../release/README.md). Half a run is a real ledger set back to its first 27 futures, in a test |
| N16 | How slow must a start be before copies beat restarts? | Shritej + Claude | The same program with starts of several lengths, both ways, three runs of each. Also published if restarts win | | 18:00 | done, #33. Copies win from a start of about 0.2 s, [results](../results/README.md) |
| N17 | Test as a judge: a fresh copy, the README, every number | Venkata + Claude | A list of what does not work or is not true, then fixed by the owner of the file | N9, N12 | 22:00 | done. Four passes, the last on `ee8bc5f`: the three commands and the public page work, and the numbers of the README and of the video script agree with their files. Every point on the list is fixed |

**Who may change what, so that both can work at once:**

| | Shritej + Claude | Venkata + Claude |
|---|---|---|
| Tasks, in this order | N8, N12, N13, N16, N9 | N7, N14, N15, N17 |
| Folders | `app/`, `engine/`, `demo/pay/`, `run`, `README.md` | `checker/`, `shield/`, `chip/`, `repro/`, `evidence/`, `release/` |
| Needs a server | N16, N10 | nothing: recorded runs in `results/` are enough |

The two halves meet in one place: the evidence package. Venkata writes its format into [INTERFACES.md](INTERFACES.md) first, by 10:00, and both approve it. `app/` then shows the decision, and `./run verify` uses the checker as it is today until the package is there. In `results/README.md` and this file, each changes only the rows and sections of their own tasks.

If time runs short, N16 goes first, then N13. N15 needs N14. Nothing new is merged after 2 Jan 09:00.

Only when time is left, in this order: a fair race against normal repeated tests, R3, a flight through the futures in 3D, moving a machine while it splits. The hunt for an unknown bug uses free machine time; a person decides on any report.

### Video
1. A live server with customers connected.
2. The upgrade starts, and its futures fill the screen from two servers.
3. One server loses its power. The run goes on to the same exact answer.
4. One future fails. We open it and see why.
5. The fix, and the same futures again.

If mission 1 has no failure, scenes 4 and 5 show mission 2. No failure is staged as real.

## Fourth round: 1 January
Collected on `shritej/integration` and joined to `main` on 1 January, as Shritej asked.

| Task | State |
|---|---|
| E1, E2: both versions from one saved machine | Tested on GitHub runners, three runs. [Result](../results/same-state.json) |
| B5: each run has its own release decision | Tested. The recorded runs are REVIEW, as they did not note which code they tested |
| E5: a report for each failed future; A7: the origin and chance of each execution | Tested. All 342 failed futures give a report |
| IBM measurement records through Virtax machines | Tested, with physical records of `ibm_fez` and with simulated ones. [Result](../ibm/README.md#result) |
| E7, A2: when the range closed, and why a run stopped (`python3 -m engine convergence`) | Tested on simulated machines. The recorded runs hold no times, so they give no curve |
| A1: orders of work compared on recorded runs | Done, in a simulation: the likeliest first stays. [Result](../results/order.json) |
| B3: review of #40 by the other half | Sound. Tested on simulated machines. It led to one older fault, now fixed: a finished run could leave its last saved point behind |
| A4: a program of your own under test ([one page](OWN_PROGRAM.md)) | Tested on a laptop and in Virtax machines, nested: the same verdict in all 49 futures of each version. The program must ask the simulated device at its uncertain points |
| A3: the smallest set of events that still fails (`python3 -m app.reduce`) | Tested, for the payment and `demo/own` only. Any failure counts, also one with another note |
| T6, A6, T3, T4: what copies cost for the nginx upgrade | Measured on three GitHub runners. **Plain restarts are faster here**: 20 s against 32 s (before the second monitor patch). Copies are faster than fresh machines ([all of it](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no)) |
| A5: what a copy of several machines guarantees ([GROUPS.md](GROUPS.md)) | Tested, nested. No atomic snapshot. Messages through the engine arrive once and in order: 0 faults in 126 group saves, and a planted fault is seen in 63 of 64 worlds. The fault that this test found, two groups that block each other when room is short, is fixed |
| The killed upgrade on copies of the live server ([LIVE.md](LIVE.md)) | Tested, nested, two runs with the same verdicts. 13 states, each on copies of the live machine and on a fresh start from its disk. Different in 2: libc updated on the disk (copies refused, fresh passed), configuration not finished (copies passed, fresh does not start). No customer was cut off without a planted fault. Both faults of the shield that it found are mended: it now upgrades a server whose libc was updated on the disk (53 of 53 copies, and the live server), and `status` names the right OpenSSL. One state still differs: an unfinished configuration, from which nginx does not start. The killed upgrade was recorded anew with this shield (0 of 53, each future repeated), and the release check says PASS |
| Faults of the engine found in a review (12) | Done, each with a test that failed before. A machine that restarted itself was given old answers: a rare error of 1/1000 was reported as failing always. Now it is exactly 1/1000 ([run](https://github.com/shritej6/team-spirit/actions/runs/53138819376), nested, quantum device simulated). `scripts/test-the-tests.sh` makes 172 small changes of the engine, the checker, the app, the demos and the scripts, and the tests notice each |
| A kill and a power cut from one instant, and hibernation in the middle of the upgrade ([POWER.md](POWER.md)) | Tested, nested. 1,103 and 354 machines, no unknown. The fixed shield passes both fates at each step, and planted faults are found. Found in the shield and fixed: `undo` ended with an error if the upgrade was killed before it filled its control file |
| Why work is slower in a copy, and a second monitor patch | Tested on GitHub runners, nested. The cause is the first write to a page that was read before. With the patch, copies need about 30% less time: 28.9 s against 29.3 s for plain restarts (a tie), 44.6 s against 51.2 s for the older shield (copies win), 6.0 s against 2.7 s with 6 futures (plain wins). It costs up to about 120 MB more memory at 4 at once. Measured again on six runners with three types of processor: the patch helps on each, by 19 to 34%, but on an AMD EPYC 9V74 plain restarts are faster for the shield of now and equal for the older one. A kernel that cannot mark written pages is noticed now, and an engine that stands still no longer holds up a save. [Result](../results/README.md#why-were-copies-slow-and-what-did-we-change) |
| A guest that repeats a refused request | The monitor writes one line of at most about 200 characters for each activation. Tested with a guest that asks in a loop |
| Two faults of the rehearsal tool | Fixed. All that a rehearsal makes carries its own label and is removed by it, also when a `vx` call fails or stays silent after it made something. What cannot be removed is named. Only the server that was copied is upgraded: a restart or a new setting meanwhile is refused, a plain reload is not. Tested on real copies with planted faults ([run](https://github.com/shritej6/team-spirit/actions/runs/53154030929), nested). Open: about 0.2 s between the last look and the upgrade |
| Saved in the middle of a step ([INSTANT.md](INSTANT.md)) | Done, nested. All 52 steps of the fixed upgrade and 94 of the older one were saved while held, and each copy held the same half-done state. Two kills in a row: 0 of 1,677 pairs failed. CRIU refused at the 24 steps where nginx was held. For finding faults in this upgrade, plain restarts reach the same verdicts, and faster. |
| A helper machine of the live test that stopped by itself | Open, cause unknown. Seen twice, about two seconds after its start; the test then gives no result for that state. 1,080 machines started the same way did not stop, with our monitor (720) or Virtax's own (360). Now the test keeps how its program ended, and Virtax's log of that moment |
| A busy nginx, copied and started again ([BUSY.md](BUSY.md)) | Measured, nested, 7,722 futures on three runners for each point. With 53 futures copies win once the preparation takes about half a second, and up to 3.95 times with 4,000 earlier customers whose sessions are in memory. With a light server or few futures plain restarts win. No verdict differed |
| Many saved points at once ([POINTS.md](POINTS.md)) | Done, nested. With about 154 points a pool of 24 GiB was full, Virtax waited for room without an end, and so did our engine. Now it stops with the reason, and it keeps fewer points: trees of 820 points (48 GiB) and 511 points (24 GiB) ended with the exact result, twice each. The deep tree still does not end with 24 GiB |
| A machine that Virtax gives up, a disk that stays behind, a removal whose answer was lost | Done, with a simulated cluster only. The first was noticed after the whole time limit, and now within seconds, with the words of Virtax |
| How much our tests notice | We drew wrong changes at random and ran the nearby tests. Before: 108 of 160 noticed (67.5%). After new tests: 141 of 160 (88.1%) and 140 of 160 (87.5%), two new draws. A change that alters no behaviour counts as not noticed. [Samples](../scripts/tests/samples). Simulated machines only |
| Two machines of a group taken for one | Fixed, with a test that failed before. When a group started, two threads could both take the machine that was added last, so the run stopped or a machine got no answers. Found with the samples above, on simulated machines. It came in on 1 January at 05:14, after the published runs of groups (05:09) |
| A machine that cannot be removed | Tested, with a simulated cluster only. Before, one such machine threw away the result of a whole run, also of one that was complete. Now the run goes on, prints its result, names the machine and ends with an error. More of them than futures run at once stop the run |
| Ubuntu's own package update, killed or cut from power at one instant ([PACKAGES.md](PACKAGES.md)) | Done, nested. 174 instants in four changes, 904 machines, none unknown. No case where the two fates differ. 14 instants need the reinstall that dpkg asks for, in both fates. Not every step was held |
| The shield looks at nginx while one of its processes ends | Mended: a worker that ended is left out. Before, `listening()` in `shield/nginx.py` could stop with a Python error, and nothing was upgraded. Seen by the live test on a runner, in 2 states of one run |
| Limits for the host | Done. The app holds only the end of what a failed machine writes, and knows a run that outlived it. The checker stops at a line without an end. `start-machine.sh`, `make-disk.sh`, `run-program.sh` and the tests that split and kill remove what they made when they fail or are stopped, and `explore.sh` stops its engine: tried with a stand-in and on a real cluster (nested, `scripts/test-ends.sh`). Every action is pinned by commit and every image by digest; `check.sh` checks that, and our limits for functions, files and imports. Open: a checked program that starts a session of its own is not stopped, and the longer test scripts do not yet clean up when they fail |
| T1, T5: recovery and cleanup | Tested. Real machines on one runner (nested): running futures killed, frozen for 3 s, or left without Virtax's worker, early, in the middle and late. Each of 60 futures kept its verdict and was counted once ([results](../results/README.md#a-server-lost-early-in-the-middle-late-or-for-a-moment)). Losses of one of two servers at those moments are simulated only. Five faults of the engine were found and fixed: under a limit, a lost future could give its place to another; `clear` left the run's first machine; the engine's socket stayed; groups could block each other; a broken guest could fill the log. |
| One future of the older shield, step 30 | It passed 25 of 2,400 times. These are probably false passes: a crashed nginx looked alive to our check while Linux reported the crash ([INSTANT.md](INSTANT.md)). The check is corrected. The fixed shield passed all 53 in all 48 measurements |
| T10: a check of everything by an agent that built none of it | Done on a fresh clone. Nearly all published numbers match the raw data. It found that `./run verify` said "All agree" after the failures were rewritten as passed: 14 of its 15 changes were missed. Now each file is held against [its checksum](../results/app.sha256) and each upgrade against its repeats on plain Linux, and all 15 are found. Also fixed: a damaged run hides no others, a busy port is said plainly, notes of another step are refused, the buttons are in sight on a small screen |
| Still open from that check | Venkata's points are fixed: the guide of `release/` names the five files that count, a note that contradicts its result is found, `.DS_Store` is left out, and the tests of `chip/` pass on a Mac. For both: README.md does not yet say that plain restarts are faster for nginx, nor that step 30 is not certain |

### Venkata's half: nothing says "fine" when it does not know
Shritej's list for Venkata's half. Pull requests go to `shritej/integration`. Each half adds its own rows.

| Id | Task | Owner | State |
|---|---|---|---|
| B1 | `./run verify` needs all eight recorded runs. It tells missing, invalid, not supported, disagreed and could not run apart, and a part that was asked for from the whole | Venkata + Claude | tested. Exit code 0, 1 or 2, as in `app/verify.py`. 15 tests on copies of the real runs |
| B2 | The changed result counts as found only when that one future ended otherwise than recorded. Anything else is an error | Venkata + Claude | tested, also with the shop missing, hanging, crashing or given other chances. The checker gives its reasons with `--json` ([README](../checker/README.md)) |
| B4 | Before and after: a record that is there twice, has two verdicts, or cannot be, is refused with a reason | Venkata + Claude | tested, one planted fault for each. The recorded pairs give the same counts as before |
| Two tests of `chip/` on a Mac | They read the memory of the decoding server from `/proc`, which a Mac does not have. There it is now taken when the server ends | Venkata + Claude | tested on Linux, also without `/proc`, and on a Mac |
| Review of the checksums in `./run verify` | They find every changed run. Added: the repeats on plain Linux are on the list too, an upgrade without repeats is refused, and the votes are worked out again | Venkata + Claude | tested, one planted change for each. Who rewrites a run and the list still gets past it for NVIDIA and Google: a test in CI compares their totals with the other published results. A changed note is then not found |
| E8 | Evidence says where it comes from and how far it was checked (`evidence 2`). Packages of format 1 keep their ids | Venkata + Claude | tested. [INTERFACES](INTERFACES.md#6-evidence-package), section 6, needs the yes of both |
| E6 | The release decision names its policy, commit, check level, and the checks that passed, failed and are missing | Venkata + Claude | tested. Section 7 needs the yes of both |
| T7 | Try to cheat the evidence | Venkata + Claude | tested. No attack gave `PASS`. A whole package made up without a contradiction passes when the forger also chooses the id (`release/README.md`) |

## People only
- Both members are in #virtax-hackathon on Discord.
- Email the boxd org id for the larger servers, if it is not sent yet.

## Checked so far
- 31 Dec: a fork carries on from memory on a GitHub x86-64 runner (`fork smoke test`).
- 31 Dec: our own module loads, registers and unloads in an arm64 machine (`scripts/test-driver.sh`). On x86-64 it runs in every test of the engine below.
- 31 Dec: a running nginx 1.24 with OpenSSL 3.0.13 (x86-64) switches to `X25519MLKEM768` and back under load, with no lost connection and no wrong byte (`scripts/test-shield.sh`). 1,000 fresh servers upgraded the same way, once for each of three versions of the shield, with 0 failures ([results](../results/README.md#1000-live-upgrades)). Those 3,000 ran on plain Linux. Inside a Virtax machine on a GitHub runner, the live tests and 50 upgrades passed in each of two runs ([run 1](https://github.com/shritej6/team-spirit/actions/runs/52972678212), [run 2](https://github.com/shritej6/team-spirit/actions/runs/52972688341)). Not run on arm64.
- 31 Dec: on a GitHub x86-64 runner (nested), the rehearsal refused two bad plans on real Virtax copies, and a malformed one before any copy. Then it applied the good plan to the live machine while an open connection kept answering (`scripts/test-rehearsal.sh`).
- 31 Dec, evening: a check of the whole project found no wrong result. In the shield it found and fixed: a server that only takes P-384 was refused as "no TLS 1.3", other groups for an upgraded server were answered as if applied, and three cases ended in a Python error. Each has a test. The checker's tests now run for each pull request.
- 31 Dec: R7. Real Claude was asked for a plan six times, three for each of two nginx settings (`scripts/try-planner.sh`, [raw answers](../results/planner-claude.json)). All six passed the format check, kept every group the server had and added only the new one. They took 3.0 to 7.3 seconds. All six are the same as the plans from the fixed rules, so this shows that the AI path works, not that it plans better. One plan, for Ubuntu's own settings, was then rehearsed on a real Virtax copy and applied to the live machine ([run](https://github.com/shritej6/team-spirit/actions/runs/53055307833)). The plan for the other settings was not rehearsed. Not tried live: a refusal by Claude, or an answer from a fallback model.
- 31 Dec: E2 and E3 on a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52970386570)). Teleportation in a real machine, copied with its measurement still open: 4 worlds, failure rate 0. With one correction left out: 6 worlds, failure rate exactly 1/4, as worked out by hand (`scripts/test-split.sh`).
- 31 Dec: the format that the checker (P2) assumes is right, and [INTERFACES.md](INTERFACES.md) now says so. The checker agrees with six exports of the engine, from simulated machines.
- 31 Dec: P1. cudaq-qec 0.9.1 gives a wrong second shot after `clear_corrections()`, on an x86-64 CPU without a graphics card. The control is right and 6 tests pass. [How to run it](../repro/cudaq-qec-1010/README.md). Next: E6 runs it inside Virtax.
- 31 Dec: P2. The checker recalculates F, P and U, and repeats worlds outside Virtax. It finds every planted fault in its tests (`python3 -m unittest discover -t . -s checker/tests`). Every engine run on real machines is recalculated by it too (`scripts/explore.sh`).
- 31 Dec: E4 on the same kind of runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52971592877)). The engine was killed 6 times at random while it ran real machines, and ended with F = 1/4, P = 3/4, U = 0, no world lost or repeated and nothing left behind (`scripts/test-kills.sh`). Against simulated machines: 36 seeds of 12 kills each.
- 31 Dec: E6 on a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52973323146)). cudaq-qec 0.9.1 in a real machine, two shots, 136 possible errors of chance 1/1000 each: after `clear_corrections()` the second shot is decoded wrongly between 0.35% and 1.19% of the time, from 140 worlds in 25.6 seconds. After `reset_decoder()` none of 140 worlds fails. The checker repeated the 4 failed worlds without Virtax and agrees. P1 counted 90 in 20,000 random shots (0.45%), which is inside the range (`scripts/test-nvidia.sh`).
- 31 Dec: E5 on a GitHub x86-64 runner with 4 CPUs ([run](https://github.com/shritej6/team-spirit/actions/runs/52974151112), [raw result](../results/worlds-1000.json)). 1,000 worlds from one saved machine in 84 seconds, 713 a minute. Each one gave a verdict, and the exact failure rate is inside the range. Shorter runs of 60 worlds gave 500 to 630 a minute.
- 31 Dec: the engine can repeat each world (`--repeat`) and counts one that changes its verdict as unknown.
- 31 Dec: E6 with 1,000 worlds at each of three error rates ([same run](https://github.com/shritej6/team-spirit/actions/runs/52974151112), [table](../results/README.md)). At a chance of 1/100,000 for each error, the wrong decodes are between 0.003994% and 0.004078%.
- 31 Dec: `--repeat 1` on real machines too: every teleportation world gave the same verdict twice.
- 31 Dec, night: N7. NVIDIA's fault and Google's recorded data ran again on real machines on a GitHub runner, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53074419789)), and this time their ledgers were kept (`python3 -m app.keep`, which refuses a run without the checker's agreement). Both open in Mission Control at 1920 x 1080. A test compares both ledgers with the published results: NVIDIA's second shot is wrong between 0.0394% and 0.0478% of the time at an error chance of 1/10,000, and Google's data gives exactly 397/25000. Not looked at yet by a person who has not seen the project.
- 31 Dec: J1 on a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52978949353)). nginx is upgraded while it runs, then teleportation sends its bits through it. The machine is copied with an old and a quantum-safe connection open, and both go on in every copy: 4 worlds, failure rate 0. With one correction left out: exactly 1/4 (`scripts/test-join.sh`).
- 31 Dec: R6. The checker reads tables of recorded data, counts the recorded shots again (`--records`), and repeats groups of machines (`--group`). It finds each planted fault in its 65 tests. By hand, on simulated machines: it agrees with an engine run over a table (#12), and with runs of the six group programs in the engine's own tests (#14), where it also found one changed verdict in each. A false alarm is fixed: a measurement that can give only one result has no record, but the checker asked for one, so it refused a correct teleportation. Totals were never affected.
- 31 Dec: R5, first check: NVIDIA's decoding server 0.9.1, built from source for the CPU, is ready in under 0.1 seconds and peaks at 34 MB. Then 26 of Google's recordings, 50,000 shots each, without Virtax ([raw results](../results/chip-recordings.json)). On the 16 short ones every answer is Google's published one. On the 10 of 25 rounds, 3,351 of 500,000 differ. None is a tie: NVIDIA's answer was the likelier one each time ([why](../chip/README.md#where-the-answers-differ)).
- 31 Dec: R5 in real machines, on a GitHub x86-64 runner, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53060687134), [raw result](../results/chip-virtax.json)). One short recording of 50,000 shots has 284 different ones. Each ran in a machine of its own, split from one in which NVIDIA's decoding server was already running, 24 seconds in all. The failure rate is exactly 397/25000, the one of Google's published answers, with nothing unknown. The checker counted the recorded shots again and repeated all 284 worlds without Virtax (`scripts/test-chip.sh`). Run once. The other recordings have not run in machines.
- 31 Dec, night: N3, without Virtax first. The upgrade was killed just before each of its steps, on a fresh nginx each time. With the older shield, 33 of 95 futures failed: in 22, customers with an open connection were cut off, and in 11, nginx's main process died, so the upgrade could not be finished. Cause: nginx needed the shield alive while it loaded the agent. Now nginx does that alone. The new upgrade has 52 steps, and none of its 53 futures fails, nor 20 kills at later and later moments of the call, under load (`shield/tests/test_killed.py`). On real Virtax machines the counts are the same: 33 of 95 before, 0 of 53 now, and exactly 1/2 for the planted fault ([run](https://github.com/shritej6/team-spirit/actions/runs/53070070526), [table](../results/README.md#the-upgrade-killed-at-each-of-its-steps)). 1,000 upgrades under load with the fixed shield: 0 failures.
- 1 Jan: round 4, E3. The killed upgrade now says what a customer saw: a cut connection, a client that had to connect again, a wrong page, or a page although nginx's main process is dead. It counts the requests before and after the kill. No verdict changed: on plain Linux 33 of 95 futures still fail with the older shield and 0 of 53 with the fixed one. Tested with one planted fault for each (`shield/tests/test_customers.py`). It also passed in real Virtax machines ([run](https://github.com/shritej6/team-spirit/actions/runs/53120177711)). The recorded runs have the notes from before.
- 1 Jan: round 4, E4. The checker runs every recorded future of the killed upgrade again on plain Linux, without Virtax (`scripts/repeat-upgrade.sh`, `checker/upgrade.py`): 95 of 95 with the older shield and 53 of 53 with the fixed one gave the recorded verdict, three times each, on a GitHub runner ([run](https://github.com/shritej6/team-spirit/actions/runs/53120179613), [raw lines](../results/README.md#the-upgrade-killed-at-each-of-its-steps)). A future that ends now one way and now the other "varies" and never agrees; none did. It compares verdicts, not how many connections were cut off, which changes from run to run. Tests plant a changed verdict, another step, and software that varies.
- 1 Jan: round 4, E8 and E4 together. `scripts/pack-upgrade.sh` packs both recorded runs of the killed upgrade anew after running each future again twice without Virtax. On an Ubuntu 24.04 computer both packages say `repeated: passed`, 95 and 53 futures. They are made in each run of the `shield` workflow and not published in `results/`: the published ones stay as they are. A release decision does not repeat the futures itself unless the program is given, so it shows `arithmetic` and, beside it, what the maker reached.
- 1 Jan: a fault in the engine, found by reading and repeated on simulated machines only. A point that Virtax has not finished keeping fails when its machine is removed, as it is when a world starts over. The next machine found that failed point by the world's name, so the world could never run and stayed unknown: 1/2 of a run of four worlds. It made ranges wider, not wrong, in that run. Now a point is named after its machine too, and a failed one is removed. An engine that goes on still finds the points of its own machines. The tests that show it fail on the engine before (`engine/tests/reused.py`).
- 1 Jan: E1 and E2 on GitHub x86-64 runners, nested ([1](https://github.com/shritej6/team-spirit/actions/runs/53116842389), [2](https://github.com/shritej6/team-spirit/actions/runs/53117370226), [3](https://github.com/shritej6/team-spirit/actions/runs/53117919684), [every future of run 2](../results/same-state.jsonl)). Both versions of the upgrade were tried on copies of one running machine, saved once. All 150 futures found the same random marker in memory, the same nginx processes and the same 20 open connections. The older upgrade failed in 33 of its 95 futures, the fixed one in 0 of 53, and both futures without an upgrade passed. At the 6 shared steps where the older one failed, the fixed one passed. The counts were the same in all three runs. Shares count futures, and are not chances in real life (`scripts/test-same-state.sh`).
- 1 Jan: each failed future has a report made by rules from its records (`python3 -m app.incident`), and each execution its origin and exact chance (`python3 -m app.lineage`). All 342 failed futures give a report. The 157 failed payments were repeated with the printed command and gave the recorded verdict. The upgrade command was not run on Linux.
- 1 Jan: measurement records of a real IBM quantum computer, `ibm_fez`. One job on the free plan, three circuits, 4,096 shots each, 6 seconds of quantum time. Then each of the 26 different outcomes was judged in a Virtax machine of its own, on a GitHub runner, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53118919830)). Wrong: 112, 107 and 1 of 4,096, and the machines give exactly the same rates. Only the classical machines are copied, never the quantum computer. It is no proof of entanglement, and our own `/dev/qpu0` stays simulated ([how](../ibm/README.md)). Run once.
- 1 Jan, evening: our half checked again on `6bc8e92`. 1,000 live upgrades with the shield of now: 0 failures, on plain Linux ([results](../results/README.md#1000-live-upgrades)). One fault of the checker is fixed, which Shritej's review found: with PROGRAM and no world with a verdict it said `ok`, and now it says that it could not check. Evidence packages already refused this.
