# Saved in the middle of a step

**The questions:** does a copy of a machine hold a half-done upgrade exactly as it was? Is the result of a kill decided before the save or after it? Does it break anything to kill the repair too?

The upgrade runs under a stepper. While it is held just before a step, the program asks the simulated quantum device. At that question the engine saves the machine and makes one copy for each answer. Results and limits: [docs/INSTANT.md](../../docs/INSTANT.md).

| File | Runs | What it does |
|---|---|---|
| `program.sh`, `instant.py` | in the machine | nginx, its customers, and the upgrade that is saved and killed |
| `held.py` | in the machine | the stepper that holds a program before each step |
| `look.py` | in the machine | what the half-done state is, before the save and in each copy |
| `race.py`, `twice.py` | in the machine | planted faults |
| `models.py` | on the host | the engine's table for each question |
| `summary.py` | on the host | judges all futures together |
| `plain.py` | on the host | the same futures as plain processes, without Virtax |
| `rival.py` | in a container | CRIU, a program that saves processes, at the same steps |

**The verdict.** Each future asks what `demo/upgrade/mission.py` asks: do old connections answer, are new customers served, and does a second upgrade finish? Each copy also compares its state with the look from before the save. `summary.py` then checks that no step is missing, that all copies of one point are equal, and that a copy that goes on ends like an upgrade that nobody saved.

**Planted faults**
- `slip`: a process of nginx changes between the look and the save. The comparison must find it.
- `race.py`: a race of two threads, run before the save or after it. The test of many copies must tell which.
- `twice.py`: a repair that stops a worker process for a moment. Only two kills in a row show it.
- `cut`: an upgrade that ends a worker process.

**What it does not show.** Before each save the program waits until nothing else moves, so a kill a moment sooner is not tried. It is one nginx and one kind of upgrade. We count futures: the shares in the engine's records are not chances of real life.

Run it: `scripts/test-instant.sh`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/instant/tests`.
