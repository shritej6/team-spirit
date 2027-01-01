# Saved in the middle of a step

The test of the killed upgrade (`demo/upgrade`) chooses the step before the upgrade starts, so every copy runs the upgrade again up to its step. Here the upgrade is held just before a step, and the machine is saved there. The saved machine holds the half-done change: nginx stopped by the shield, its registers already changed, some files written, some not.

Everything runs on GitHub runners (nested). The quantum device is simulated.

## Questions, and the rules we set before the runs

**1. Does a copy really hold the half-done state?** At every step, before the save and again in every copy: which process is held and by whom, the system call, stack pointer and place in the code of each, the files, and a random marker in memory. The look waits until nothing moves: only one process is held, and a program that it just started goes on for a moment. All must be equal. From each point one copy is killed there and one goes on. The one that goes on must take the same steps and leave the same files as an upgrade that nobody saved.

**2. When is chance decided?** The older shield killed at step 30 nearly always ends nginx's main process, but nginx survived in 25 of 2,400 plain restarts, 24 of them on one runner. We take many copies from each of many points at that step.

- A point with both results: chance acts **after** that instant.
- Only points with one result each, and both kinds of points: it was decided **before**.
- Both results in a point, and points that differ more than chance allows (the verdicts dealt out again at random inside each runner, 10,000 times, p < 0.01): **both**.
- Fewer than 10 futures of the rarer result: **too few to say**.
- Size: 3 runners, 50 points each, 20 copies of each point: 3,000 futures. Each point comes from an nginx that was started anew, with its own random numbers. At a rate of 1% that gives about 30 survivors if chance acts after the save, and one or two whole points if before. No run is added because of what the result is.
- **A doubt, written down before the run.** A first small try gave no survivor in 60 copies. nginx is called with no way back, so it must crash. Perhaps it did not survive in those 25 either: while Linux hands the memory of a crashed process to a crash reporter, the process still looks alive, and our check may be quicker. So each future also notes whether its main process was being written down (`CoreDumping` in `/proc`). On each runner we repeat step 30 as plain processes, 300 times with the runner's own crash reporter, 300 times with none, and 50 times with a slow one of ours. If the doubt is right, every "survivor" was crashing, none is left without a reporter, and nearly all "survive" with the slow one.
- **First run, 06:05 CST.** Three runners: 0 of 3,000 copies survived, and 0 of 1,800 plain processes; all 50 per runner "survived" with the slow reporter. The raw lines of these were lost, because the upload stopped at a folder that it may not read. So the 3,000 copies run again, whatever the first showed.
- **Two more tries, decided after that.** *Survivors:* plain processes on four more runners, 600 times each with the runner's own reporter, and the time of each crash is noted. *Reporter:* machines with a crash reporter of ours that takes 0.2, 0.4, 0.6, 0.8, 1.0 or 1.4 seconds, 6 points and 20 copies for each. Where that is near the time of our check, one point should give both results.
- The same rules judge a **planted race**, run before the save in one try and after it in another.

**3. Does killing the repair break anything?** The fixed shield is killed at step *i*. The second upgrade should repair that, and is killed at its step *j*. A third one must finish. Each kill is made in a copy from that very instant, so the points form a tree.

- First a sample: *i* = 2, 7, 12 and so on, every fifth step, with every *j*. Then every *i*.
- A planted fault must fail: a repair that stops a worker process while it works. Each single kill of it passes.

**CRIU** saves processes on ordinary Linux. It is asked to save nginx at each of the same steps, and before and after as a control.

## Results
To come.
