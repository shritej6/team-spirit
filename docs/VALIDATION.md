# Validation

What was tested, where, and with what result? Each section links to its run or its raw data. Faults that were found are here too, with their correction. [STATUS.md](STATUS.md) has the short version, and the [results](../results/README.md) have every number.

"Nested" means that our machines ran inside the virtual machine of a GitHub runner. "Simulated machines" means the engine's own stand-in for Virtax. The quantum device is simulated in every test. The checks were made on 31 December 2026 and 1 January 2027.

## Engine

### A machine that is copied while it runs
A fork carries on from memory on a GitHub x86-64 runner (`fork smoke test`). Our own module loads, registers and unloads in an arm64 machine (`scripts/test-driver.sh`). On x86-64 it runs in every test of the engine below.

### A machine copied with its question open
On a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52970386570)). Teleportation in a real machine, copied with its measurement still open: 4 worlds, failure rate 0. With one correction left out: 6 worlds, failure rate exactly 1/4, as worked out by hand (`scripts/test-split.sh`).

### One thousand futures of one machine
On a GitHub x86-64 runner with 4 CPUs ([run](https://github.com/shritej6/team-spirit/actions/runs/52974151112), [raw result](../results/worlds-1000.json)). 1,000 worlds from one saved machine in 84 seconds, 713 a minute. Each one gave a verdict, and the exact failure rate is inside the range. Shorter runs of 60 worlds gave 500 to 630 a minute.

### The engine killed at random
On a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52971592877)). The engine was killed 6 times at random while it ran real machines, and ended with F = 1/4, P = 3/4, U = 0, no world lost or repeated and nothing left behind (`scripts/test-kills.sh`). Against simulated machines: 36 seeds of 12 kills each.

### Futures that are run twice
The engine can repeat each world (`--repeat`) and counts one that changes its verdict as unknown. On real machines, every teleportation world gave the same verdict twice.

### Recovery and cleanup
Tested. Real machines on one runner (nested): running futures killed, frozen for 3 s, or left without Virtax's worker, early, in the middle and late. Each of 60 futures kept its verdict and was counted once ([results](../results/README.md#a-server-lost-early-in-the-middle-late-or-for-a-moment)). Losses of one of two servers at those moments are simulated only. Five faults of the engine were found and fixed: under a limit, a lost future could give its place to another; `clear` left the run's first machine; the engine's socket stayed; groups could block each other; a broken guest could fill the log.

### Several machines copied together
Tested, nested. No atomic snapshot. Messages through the engine arrive once and in order: 0 faults in 126 group saves, and a planted fault is seen in 63 of 64 worlds. The fault that this test found, two groups that block each other when room is short, is fixed. See [GROUPS.md](GROUPS.md).

### Many saved points at once
Nested. With about 154 points a pool of 24 GiB was full, Virtax waited for room without an end, and so did our engine. Now it stops with the reason, and it keeps fewer points: trees of 820 points (48 GiB) and 511 points (24 GiB) ended with the exact result, twice each. The deep tree still does not end with 24 GiB. See [POINTS.md](POINTS.md).

### When the range closed, and why a run stopped
Tested on simulated machines. The recorded runs hold no times, so they give no curve. Command: `python3 -m engine convergence`.

### Orders of work compared on recorded runs
In a simulation: the likeliest first stays. [Result](../results/order.json)

### Twelve faults found in a review
Each is fixed, with a test that failed before. A machine that restarted itself was given old answers: a rare error of 1/1000 was reported as failing always. Now it is exactly 1/1000 ([run](https://github.com/shritej6/team-spirit/actions/runs/53138819376), nested, quantum device simulated). `scripts/test-the-tests.sh` makes 177 small changes of the engine, the checker, the app, the demos and the scripts, and the tests notice each.

### A saved point that Virtax has not finished
A fault found by reading, and repeated on simulated machines only. A point that Virtax has not finished keeping fails when its machine is removed, as it is when a world starts over. The next machine found that failed point by the world's name, so the world could never run and stayed unknown: 1/2 of a run of four worlds. It made ranges wider, not wrong, in that run. Now a point is named after its machine too, and a failed one is removed. An engine that goes on still finds the points of its own machines. The tests that show it fail on the engine before (`engine/tests/reused.py`).

### A last saved point left behind
Fixed. A finished run could leave its last saved point behind. Tested on simulated machines.

### Two machines of a group taken for one
Fixed, with a test that failed before. When a group started, two threads could both take the machine that was added last, so the run stopped or a machine got no answers. Found with the samples of [our own tests](#tests-of-our-own-work), on simulated machines. The fault is younger than the published runs of groups, which are not affected.

### A machine that cannot be removed
Tested, with a simulated cluster only. Before, one such machine threw away the result of a whole run, also of one that was complete. Now the run goes on, prints its result, names the machine and ends with an error. More of them than futures run at once stop the run.

### Machines, disks and removals that go wrong in Virtax
Tested, with a simulated cluster only. A machine that Virtax gives up was noticed after the whole time limit, and now within seconds, with the words of Virtax.

## What copies cost

### The nginx upgrade: copies, plain restarts and fresh machines
Measured on three GitHub runners. **Plain restarts are faster here**: 20 s against 32 s (before the second monitor patch). Copies are faster than fresh machines ([all of it](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no))

### Why work is slower in a copy
Tested on GitHub runners, nested. The cause is the first write to a page that was read before. With the patch, copies need about 30% less time: 28.9 s against 29.3 s for plain restarts (a tie), 44.6 s against 51.2 s for the older shield (copies win), 6.0 s against 2.7 s with 6 futures (plain wins). It costs up to about 120 MB more memory at 4 at once. Measured again on six runners with three types of processor: the patch helps on each, by 19 to 34%, but on an AMD EPYC 9V74 plain restarts are faster for the shield of now and equal for the older one. A kernel that cannot mark written pages is noticed now, and an engine that stands still no longer holds up a save. [Result](../results/README.md#why-were-copies-slow-and-what-did-we-change)

### A busy nginx, copied and started again
Measured, nested, 7,722 futures on three runners for each point. With 53 futures copies win once the preparation takes about half a second, and up to 3.95 times with 4,000 earlier customers whose sessions are in memory. With a light server or few futures plain restarts win. No verdict differed. See [BUSY.md](BUSY.md).

### A guest that repeats a refused request
The monitor writes one line of at most about 200 characters for each activation. Tested with a guest that asks in a loop.

## The upgrade of nginx

### Upgrade and undo under load
A running nginx 1.24 with OpenSSL 3.0.13 (x86-64) switches to `X25519MLKEM768` and back under load, with no lost connection and no wrong byte (`scripts/test-shield.sh`). 1,000 fresh servers upgraded the same way, once for each of three versions of the shield, with 0 failures ([results](../results/README.md#1000-live-upgrades)). Those 3,000 ran on plain Linux. Inside a Virtax machine on a GitHub runner, the live tests and 50 upgrades passed in each of two runs ([run 1](https://github.com/shritej6/team-spirit/actions/runs/52972678212), [run 2](https://github.com/shritej6/team-spirit/actions/runs/52972688341)). Not run on arm64.

### The rehearsal on a copy
On a GitHub x86-64 runner (nested), the rehearsal refused two bad plans on real Virtax copies, and a malformed one before any copy. Then it applied the good plan to the live machine while an open connection kept answering (`scripts/test-rehearsal.sh`).

### What a rehearsal leaves behind, and which server it upgrades
Fixed. All that a rehearsal makes carries its own label and is removed by it, also when a `vx` call fails or stays silent after it made something. What cannot be removed is named. Only the server that was copied is upgraded: a restart or a new setting meanwhile is refused, a plain reload is not. Tested on real copies with planted faults ([run](https://github.com/shritej6/team-spirit/actions/runs/53154030929), nested). Open: about 0.2 s between the last look and the upgrade.

### The upgrade killed at each of its steps
The upgrade was killed just before each of its steps, on a fresh nginx each time. With the older shield, 33 of 95 futures failed: in 22, customers with an open connection were cut off, and in 11, nginx's main process died, so the upgrade could not be finished. Cause: nginx needed the shield alive while it loaded the agent. Now nginx does that alone. The new upgrade has 52 steps, and none of its 53 futures fails, nor 20 kills at later and later moments of the call, under load (`shield/tests/test_killed.py`). On real Virtax machines the counts are the same: 33 of 95 before, 0 of 53 now, and exactly 1/2 for the planted fault ([run](https://github.com/shritej6/team-spirit/actions/runs/53070070526), [table](../results/README.md#the-upgrade-killed-at-each-of-its-steps)). 1,000 upgrades under load with the fixed shield: 0 failures.

### What a customer saw
The killed upgrade now says what a customer saw: a cut connection, a client that had to connect again, a wrong page, or a page although nginx's main process is dead. It counts the requests before and after the kill. No verdict changed: on plain Linux 33 of 95 futures still fail with the older shield and 0 of 53 with the fixed one. Tested with one planted fault for each (`shield/tests/test_customers.py`). It also passed in real Virtax machines ([run](https://github.com/shritej6/team-spirit/actions/runs/53120177711)). The recorded runs have the notes from before.

### Both versions from one saved machine
On GitHub x86-64 runners, nested ([1](https://github.com/shritej6/team-spirit/actions/runs/53116842389), [2](https://github.com/shritej6/team-spirit/actions/runs/53117370226), [3](https://github.com/shritej6/team-spirit/actions/runs/53117919684), [every future of run 2](../results/same-state.jsonl)). Both versions of the upgrade were tried on copies of one running machine, saved once. All 150 futures found the same random marker in memory, the same nginx processes and the same 20 open connections. The older upgrade failed in 33 of its 95 futures, the fixed one in 0 of 53, and both futures without an upgrade passed. At the 6 shared steps where the older one failed, the fixed one passed. The counts were the same in all three runs. Shares count futures, and are not chances in real life (`scripts/test-same-state.sh`).

### A kill and a power cut from one instant
Tested, nested. 1,103 and 354 machines, no unknown. The fixed shield passes both fates at each step, and planted faults are found. Found in the shield and fixed: `undo` ended with an error if the upgrade was killed before it filled its control file. See [POWER.md](POWER.md).

### Saved in the middle of a step
Nested. All 52 steps of the fixed upgrade and 94 of the older one were saved while held, and each copy held the same half-done state. Two kills in a row: 0 of 1,677 pairs failed. CRIU refused at the 24 steps where nginx was held. For finding faults in this upgrade, plain restarts reach the same verdicts, and faster. See [INSTANT.md](INSTANT.md).

### Copies of the live server
Tested, nested, two runs with the same verdicts. 13 states, each on copies of the live machine and on a fresh start from its disk. Different in 2: libc updated on the disk (copies refused, fresh passed), configuration not finished (copies passed, fresh does not start). No customer was cut off without a planted fault. Both faults of the shield that it found are mended: it now upgrades a server whose libc was updated on the disk (53 of 53 copies, and the live server), and `status` names the right OpenSSL. One state still differs: an unfinished configuration, from which nginx does not start. The killed upgrade was recorded anew with this shield (0 of 53, each future repeated), and the release check says PASS. See [LIVE.md](LIVE.md).

### One future of the older shield, step 30
It passed 25 of 2,400 times. These are probably false passes: a crashed nginx looked alive to our check while Linux reported the crash ([INSTANT.md](INSTANT.md)). The check is corrected. The fixed shield passed all 53 in all 48 measurements.

### The shield looks at nginx while one of its processes ends
Fixed: a worker that ended is left out. Before, `listening()` in `shield/nginx.py` could stop with a Python error, and nothing was upgraded. Seen by the live test on a runner, in 2 states of one run.

### Plans proposed by an AI model
Claude was asked for a plan six times, three for each of two nginx settings (`scripts/try-planner.sh`, [raw answers](../results/planner-claude.json)). All six passed the format check, kept every group the server had and added only the new one. They took 3.0 to 7.3 seconds. All six are the same as the plans from the fixed rules, so this shows that the AI path works, not that it plans better. One plan, for Ubuntu's own settings, was then rehearsed on a real Virtax copy and applied to the live machine ([run](https://github.com/shritej6/team-spirit/actions/runs/53055307833)). The plan for the other settings was not rehearsed. Not tried live: a refusal by Claude, or an answer from a fallback model.

### Faults found in the first full check
No published result was wrong. Found in the shield, and fixed: a server that only takes P-384 was refused as "no TLS 1.3", other groups for an upgraded server were answered as if applied, and three cases ended in a Python error. Each has a test. The checker's tests now run for each pull request.

## Checker, evidence and release check

### The checker
The checker recalculates F, P and U, and repeats worlds outside Virtax. It finds every planted fault in its tests (`python3 -m unittest discover -t . -s checker/tests`). Every engine run on real machines is recalculated by it too (`scripts/explore.sh`). Its format is the one in [INTERFACES.md](INTERFACES.md). The checker agrees with six exports of the engine, from simulated machines.

### Recorded data and groups of machines
The checker reads tables of recorded data, counts the recorded shots again (`--records`), and repeats groups of machines (`--group`). It finds each planted fault in its 65 tests. By hand, on simulated machines: it agrees with an engine run over a table (#12), and with runs of the six group programs in the engine's own tests (#14), where it also found one changed verdict in each. A false alarm is fixed: a measurement that can give only one result has no record, but the checker asked for one, so it refused a correct teleportation. Totals were never affected.

### The upgrade repeated without Virtax
The checker runs every recorded future of the killed upgrade again on plain Linux, without Virtax (`scripts/repeat-upgrade.sh`, `checker/upgrade.py`): 95 of 95 with the older shield and 53 of 53 with the fixed one gave the recorded verdict, three times each, on a GitHub runner ([run](https://github.com/shritej6/team-spirit/actions/runs/53120179613), [raw lines](../results/README.md#the-upgrade-killed-at-each-of-its-steps)). A future that ends now one way and now the other "varies" and never agrees; none did. It compares verdicts, not how many connections were cut off, which changes from run to run. Tests plant a changed verdict, another step, and software that varies.

### Evidence packages that are made anew
`scripts/pack-upgrade.sh` packs both recorded runs of the killed upgrade anew after running each future again twice without Virtax. On an Ubuntu 24.04 computer both packages say `repeated: passed`, 95 and 53 futures. They are made in each run of the `shield` workflow and not published in `results/`: the published ones stay as they are. A release decision does not repeat the futures itself unless the program is given, so it shows `arithmetic` and, beside it, what the maker reached.

### `./run verify`
All eight recorded runs are necessary. It tells missing, invalid, not supported, disagreed and could not run apart. It finds every changed run, also a changed repeat on plain Linux. Tested with one planted change for each. A person who rewrites a run and also its list of checksums gets past it for NVIDIA and Google. For that, a test in CI compares their totals with the other published results. A changed note is then not found.

### A comparison of two runs
A record that is there twice, has two verdicts, or cannot be, is refused with a reason. Tested with one planted fault for each.

### Attempts to cheat the evidence
No attack gave `PASS`. A whole package that is made up without a contradiction passes when the forger also chooses its id ([why](../release/README.md)).

### Release decisions
Tested. The recorded runs are REVIEW, as they did not note which code they tested.

### Reports of failed futures
Each failed future has a report made by rules from its records (`python3 -m app.incident`), and each execution its origin and exact chance (`python3 -m app.lineage`). All 342 failed futures give a report. The 157 failed payments were repeated with the printed command and gave the recorded verdict. The upgrade command was not run on Linux.

## Other programs

### NVIDIA cudaq-qec #1010
Cudaq-qec 0.9.1 gives a wrong second shot after `clear_corrections()`, on an x86-64 CPU without a graphics card. The control is right and 6 tests pass. [How to run it](../repro/cudaq-qec-1010/README.md).

### The same fault in real machines
On a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52973323146)). cudaq-qec 0.9.1 in a real machine, two shots, 136 possible errors of chance 1/1000 each: after `clear_corrections()` the second shot is decoded wrongly between 0.35% and 1.19% of the time, from 140 worlds in 25.6 seconds. After `reset_decoder()` none of 140 worlds fails. The checker repeated the 4 failed worlds without Virtax and agrees. The run without Virtax counted 90 in 20,000 random shots (0.45%), which is inside the range (`scripts/test-nvidia.sh`). With 1,000 worlds at each of three error rates ([same run](https://github.com/shritej6/team-spirit/actions/runs/52974151112), [table](../results/README.md)). At a chance of 1/100,000 for each error, the wrong decodes are between 0.003994% and 0.004078%.

### Google's recorded chip data
NVIDIA's decoding server 0.9.1, built from source for the CPU, is ready in under 0.1 seconds and peaks at 34 MB. Then 26 of Google's recordings, 50,000 shots each, without Virtax ([raw results](../results/chip-recordings.json)). On the 16 short ones every answer is Google's published one. On the 10 of 25 rounds, 3,351 of 500,000 differ. None is a tie: NVIDIA's answer was the likelier one each time ([why](../chip/README.md#where-the-answers-differ)).

### Google's data in real machines
On a GitHub x86-64 runner, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53060687134), [raw result](../results/chip-virtax.json)). One short recording of 50,000 shots has 284 different ones. Each ran in a machine of its own, split from one in which NVIDIA's decoding server was already running, 24 seconds in all. The failure rate is exactly 397/25000, the one of Google's published answers, with nothing unknown. The checker counted the recorded shots again and repeated all 284 worlds without Virtax (`scripts/test-chip.sh`). Run once. The other recordings have not run in machines.

### Both as recorded runs
NVIDIA's fault and Google's recorded data ran again on real machines on a GitHub runner, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53074419789)), and this time their ledgers were kept (`python3 -m app.keep`, which refuses a run without the checker's agreement). Both open in Mission Control at 1920 x 1080. A test compares both ledgers with the published results: NVIDIA's second shot is wrong between 0.0394% and 0.0478% of the time at an error chance of 1/10,000, and Google's data gives exactly 397/25000.

### Teleportation through an upgraded nginx
On a GitHub x86-64 runner ([run](https://github.com/shritej6/team-spirit/actions/runs/52978949353)). nginx is upgraded while it runs, then teleportation sends its bits through it. The machine is copied with an old and a quantum-safe connection open, and both go on in every copy: 4 worlds, failure rate 0. With one correction left out: exactly 1/4 (`scripts/test-join.sh`).

### Records of a quantum computer of IBM
Measurement records of a real IBM quantum computer, `ibm_fez`. One job on the free plan, three circuits, 4,096 shots each, 6 seconds of quantum time. Then each of the 26 different outcomes was judged in a Virtax machine of its own, on a GitHub runner, nested ([run](https://github.com/shritej6/team-spirit/actions/runs/53118919830)). Wrong: 112, 107 and 1 of 4,096, and the machines give exactly the same rates. Only the classical machines are copied, never the quantum computer. It is no proof of entanglement, and our own `/dev/qpu0` stays simulated ([how](../ibm/README.md)). Run once.

### Ubuntu's own package update
Nested. 174 instants in four changes, 904 machines, none unknown. No case where the two fates differ. 14 instants need the reinstall that dpkg asks for, in both fates. Not every step was held. See [PACKAGES.md](PACKAGES.md).

### A program of your own
Tested on a laptop and in Virtax machines, nested: the same verdict in all 49 futures of each version. The program must ask the simulated device at its uncertain points. See [OWN_PROGRAM.md](OWN_PROGRAM.md).

### The smallest set of events that still fails
Tested, for the payment and `demo/own` only. Any failure counts, also one with another note. Command: `python3 -m app.reduce`.

## Tests of our own work

### How much our tests notice
We drew wrong changes at random and ran the nearby tests. Before: 108 of 160 noticed (67.5%). After new tests: 141 of 160 (88.1%) and 140 of 160 (87.5%), two new draws. A change that alters no behaviour counts as not noticed. [Samples](../scripts/tests/samples). Simulated machines only.

### Limits for the host
The app holds only the end of what a failed machine writes, and knows a run that outlived it. The checker stops at a line without an end. `start-machine.sh`, `make-disk.sh`, `run-program.sh` and the tests that split and kill remove what they made when they fail or are stopped, and `explore.sh` stops its engine: tried with a stand-in and on a real cluster (nested, `scripts/test-ends.sh`). Every action is pinned by commit and every image by digest; `check.sh` checks that, and our limits for functions, files and imports. Open: a checked program that starts a session of its own is not stopped, and the longer test scripts do not yet clean up when they fail.

### A helper machine that stopped by itself
Open, cause unknown. Seen three times. Twice it was about two seconds after the start of the machine, and [the third time](https://github.com/shritej6/team-spirit/actions/runs/53231036913) in the first state after the cluster began; the test then gives no result for that state. 1,080 machines started the same way did not stop, with our monitor (720) or Virtax's own (360). Now the test keeps how its program ended, and Virtax's log of that moment.

### An independent check of everything
Made on a fresh clone. Nearly all published numbers match the raw data. It found that `./run verify` said "All agree" after the failures were rewritten as passed: 14 of its 15 changes were missed. Now each file is held against [its checksum](../results/app.sha256) and each upgrade against its repeats on plain Linux, and all 15 are found. Also fixed: a damaged run hides no others, a busy port is said plainly, notes of another step are refused, the buttons are in sight on a small screen.
