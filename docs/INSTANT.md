# Saved in the middle of a step

Can Virtax save a machine with a half-done change in it, and what do copies of that instant show? We asked three questions. Each copy held the same half-done state, at every step. The chance in step 30 of the older upgrade is most likely in our own check, and not in the upgrade. We have no proof, and the check is corrected. And to kill the repair too broke nothing, in 1,677 pairs of kills. For finding faults in this upgrade, plain restarts reach the same verdicts, and faster.

In the test of the killed upgrade (`demo/upgrade`), the step is chosen before the upgrade starts, so every copy runs the upgrade again up to its step. Here the upgrade is held just before a step, and the whole machine is saved there. GitHub runners, nested. The quantum device is simulated. All numbers: [instant.json](../results/instant.json).

## 1. Does a copy hold the half-done state?
**Yes, at all 52 steps of the fixed upgrade and all 94 of the older one.** We compared before the save and in every copy: who is held and by whom, the system call, stack pointer and place in the code of each process, the files, and a random marker in memory. At 24 of the 52 steps nginx itself was held, at some of them with its registers already changed.

From each point one copy was killed and one went on. Each one that went on took the same steps and left the same files as an upgrade that nobody saved. The killed ones gave the known results: 0 of 52 failed, and 33 of 94, at the same steps as before. One chain of saves did all 52 steps, so no step ran twice before its save. A planted change between the look and the save is found.

**CRIU** saves processes on ordinary Linux. On the same runner it saved nginx at all 28 steps of the fixed upgrade at which nobody held nginx. After the upgrade it ended nginx and put it back, with every customer still connected. At the 24 steps at which the shield held nginx, it refused, as its documents say: "tasks under gdb or strace cannot be dumped". This is no fault of CRIU. It also saves nginx alone, and not the upgrade that holds it.

## 2. When is the chance of step 30 decided?
Step 30 of the older upgrade failed nearly always, but passed [in 25 of 2,400 tries](../results/README.md#did-every-way-give-the-same-verdict). Does chance act before the save or after it? We set the rules before the run: 150 points, each from an nginx started anew, and 20 copies of each. Both results in one point: chance acts after the save. Each point with one result: before. Fewer than 10 of the rarer result: too few to say. Points that differ more than chance allows (p < 0.01, verdicts dealt out again inside each runner): both.

- **No copy survived, 0 of 3,000.** So these points cannot answer the question. A first run also gave 0 of 3,000, but its raw lines were lost in the upload.
- **The method works on a planted race** of our own. Run before the save: 24 points, each with one result. Run after it: both results in every point.
- **We now doubt that nginx ever survived.** While Linux hands the memory of a crashed process to a crash reporter, the process still looks alive, and our check can be quicker. Plain processes on eight runners, by the reporter in use:

| Crash reporter | nginx "survived" | Looked alive after the kill, middle and longest |
|---|---|---|
| The runner's own | 0 of 8,400 | 0.09 s, 0.27 s |
| None | 0 of 1,000 | 0.006 s, 0.019 s |
| A slow one of ours, 2 s | 400 of 400, all false | 2.0 s |

- In Virtax machines with our slow reporter, 120 copies each: 0 passed when it took 0.2 to 1.0 s. At 1.4 s, close to the time of the check, 63 passed, and all 6 points had both results. So that chance acts **after** the save, in a race between the reporter and our check, and not in the shield.
- The old lines fit this. 25 of the 26 unusual failures, where nginx went away during the check, were on the runner that had 24 of the 25 survivors. On a new runner with the same processor model, nginx passed every other check in 7 of 600 tries and was gone only at the very last look.
- **The check is corrected since:** `alive` in `demo/upgrade/mission.py` now also asks Linux whether the process is writing its crash (`CoreDumping`), and whether it still has memory. The second part came from [the first run of the new check](https://github.com/shritej6/team-spirit/actions/runs/53160492499): with a reporter that takes 1.4 s, 1 of 120 still passed, where 63 of 120 had passed before. In that one, the same check had found nginx dead a moment earlier. Between the end of the report and the end of the process, it has no memory and still looks alive. With both parts, [480 of 480](https://github.com/shritej6/team-spirit/actions/runs/53163067954) crashed servers were found dead, with reporters that take 1.2, 1.4, 1.5 and 3 s, 120 copies each ([every copy](../results/instant-crash.jsonl.gz)). In 317 of them nginx still looked alive by its state when the verdict was ready (`hidden`). The numbers on this page are from before. `instant.yml` fails if a crash that is reported slowly passes again.
- We did not catch a natural survivor in the act. One more try, decided after the first, had 1,500 plain processes on each of four other runners, and none "survived" there either. So this is a strong doubt, not a proof.

## 3. Does killing the repair break anything?
**No: 0 of 1,677 pairs failed.** That is the first upgrade killed at each of its 52 steps, and after each the second upgrade killed at every step that it then took, 1 to 52 of them. A third one always finished, and nobody was cut off. It shows how much we tried, and it found no fault.

A planted repair that stops a worker process fails in 3 pairs, and passes every single kill. The fixed rule for the first sample was every fifth step *i*, with every *j*.

**Plain restarts can do this too, and faster.** The 338 pairs of the sample took 168 s as plain processes, four at once, and 234 s in copies, without the start of the machines. All 338 ended the same both ways.

## What it does not show
- Before each save we wait until nothing else moves. A kill a moment sooner is not tried.
- One nginx, one processor in most machines, and only our upgrade. Shares in the records are for the engine: we count futures.
- The points of a run add up. With five first kills in one tree, Virtax finished no more saves once about 175 points were kept at the same time, and the run stood still ([try with a log](https://github.com/shritej6/team-spirit/actions/runs/53153959683)). Most likely the storage pool was full: we measured that cause later, with other trees ([POINTS.md](POINTS.md)). So each first kill got a tree of its own. All futures of the trees that stood still were run again.
- A planned run that gave too few survivors stays in the results. The two tries with reporters were decided after it.

Run it: `scripts/test-instant.sh`, `.github/workflows/instant.yml`. Rules before the runs: [first version of this page](https://github.com/shritej6/team-spirit/commits/quality/instant/docs/INSTANT.md).
