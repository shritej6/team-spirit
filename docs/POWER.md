# A kill and a power cut, from one instant

A risky change on a running server can end badly in two ways: the program that makes the change is killed, or the whole machine loses its power. Does our upgrade of nginx pass both, at each of its steps? **The fixed shield does.** The older one fails the kill at 33 of its 95 steps, and no power cut. The test also found a fault of `undo` at one step, which is fixed. A planted fault shows why both are needed: it passes every kill, and then nginx does not start after the power cut.

Virtax saves memory and disk of one instant together. So both can be tried from the same instant.

- **Kill:** a copy with memory. The upgrade is killed there, and the customers look.
- **Power cut:** a machine that starts from a copy of the saved point's disk alone. What was only in memory is lost, also what Linux had not yet written to the disk.

Virtax's documents say of such a disk: "A copy of a disk that a running machine writes to holds what was on it at that instant, as after a power cut. Most file systems and databases recover from that. What a program kept only in memory is lost." ([Disks](https://docs.virtax.dev/concepts/disks))

## Result
Each step of the upgrade was held and saved after about 0, 8 and 50 seconds. These are 1,103 machines, each with a verdict, and none was tried twice ([numbers](../results/power.json), [each machine](../results/power-machines.jsonl.gz), [run](https://github.com/shritej6/team-spirit/actions/runs/53138431439)).

| Change | Instants | Both pass | Only the kill fails | Only the power cut fails | Both fail |
|---|---|---|---|---|---|
| Fixed shield | 159 | 159 | 0 | 0 | 0 |
| Older shield | 285 | 186 | **99** (33 steps) | 0 | 0 |
| Planted: writes nginx's settings in place | 12 | 8 | 0 | **4** | 0 |
| Planted: ends a worker process | 18 | 9 | 9 | 0 | 0 |
| Planted: page, or part of the shield, written in place | 24 | 12 | 4 | 0 | 8 |

- **After each power cut of a real upgrade** nginx started by itself at the old key exchange, served the right page, and could be upgraded again. That is safely back in the old state. It is not an upgrade that was kept.
- **The planted settings fault passes every kill**, because nginx has its settings in memory. After a power cut nginx does not start. A test that only kills programs does not see it.
- **The time of the save matters.** At 0 s that fault passes the power cut too: the damage is not on the disk yet.
- **What was on the disk:** a file that was written at the save and never synced was absent in 219 of 219 machines at 0 s, empty in 166 of 166 at 8 s, and whole in 166 of 166 at 50 s.
- **A fault in the shield, found here and now fixed:** if the upgrade was killed after it made its control file and before it filled it (step 16), `undo` ended with a Python error. Nobody was cut off, and `apply` worked. 1 of 53 steps. The numbers on this page are from before the fix. `Undo` in `demo/power/tests/test_power.py` and `shield/tests/test_control.py` repeat the case.

## Hibernated in the middle
At each step of the fixed upgrade the machine was hibernated for 1, 10 or 60 seconds and woken. Then the upgrade went on. To compare, only the upgrade was paused for the same time. 14 busy customers kept asking, and 20 more held a connection ([numbers](../results/power-sleep.json), [each machine](../results/power-sleep-machines.jsonl.gz), same run).

| | 1 s | 10 s | 60 s |
|---|---|---|---|
| **Hibernated:** steps at which nobody was cut off | 53 of 53 | 53 of 53 | 53 of 53 |
| of these, the upgrade was finished | 53 | 53 | 53 |
| **Only the upgrade paused:** steps at which nobody was cut off | 53 of 53 | 39 of 53 | 39 of 53 |
| of all 53, the upgrade was finished / undid itself | 53 / 0 | 47 / 6 | 47 / 6 |

- **Why the pause fails at 14 steps:** there the upgrade holds a worker process of nginx still. Its customers get no answer, and ours give up after 5 seconds. At 6 other steps the upgrade runs out of its own time, refuses, and leaves nginx in the old state. It then works when it is run again.
- **Why hibernation does not:** the clock that programs use for waiting stops with the machine. After 60 s away it had gone on by 0.24 s (median). The time of day was right again after the wake.
- The comparison is not between equals: a hibernated machine serves nobody while it sleeps. It shows that a machine can be put away in the middle of this change, not that customers outside notice nothing.
- To hibernate took 0.17 to 0.26 s and to wake 0.05 to 0.12 s (medians for each length of time).
- **The simulated quantum device** kept its qubits, and a question that waited for its answer, through 10 s: teleportation was right in all 4 worlds, both times. Planted: with the qubits set back to 0 after the wake, it failed in exactly half ([worlds](../results/power-device.worlds)).
- The planted fault that ends a worker was found in all 36 machines.

## Limits
- One state of the disk for each save, not every order of writes that a power cut could leave.
- The copy holds every write that Linux had handed to the disk. A real disk can also lose writes that it had taken and not flushed. That is not tried.
- The first save comes up to 0.9 s after the step, not at once.
- nginx is started by the machine's start command. The machine has no systemd.
- The customers are programs in the same machine, and sleep with it. Customers outside would wait, and could give up.
- Nested, on GitHub runners with one Virtax server. The quantum device is simulated.

## What we expected before the first run
| Expected | Found |
|---|---|
| The fixed shield passes each kill, the older one fails at the 33 known steps | yes |
| Both shields pass each power cut | yes |
| The unsynced file is absent at 0 s, empty at 8 s, whole at 40 s | not at 40 s: in the [first run](../results/power-machines-first.jsonl.gz) it was whole in 42 of 166 machines. The last save moved to 50 s. No verdict changed |
| Each planted fault is found where it should be | yes |
| Hibernated, the upgrade ends well at each step and nobody is cut off | yes |
| Paused for 10 s or more, customers of a held process give up | yes, at 14 steps. We did not expect the 6 that undo themselves |
| The quantum device comes through | yes |

In the [first run](../results/power-sleep-machines-first.jsonl.gz) every pause of 60 s failed. That was a fault of our test: the busy customers reached nginx's normal limit of 1,000 requests on one connection. They now ask less often.

If a saved point cannot be removed after its step, both verdicts stay, the row names the point (`left_over`), and the run ends with an error.

**The numbers and the check of `undo`:** `demo/power/summary.py` now has a check named `undo_works`. `results/power.json` is the record of the run as it was made, from before that check and before the shield was mended, and it says `ok: true`. Calculated again from [each machine](../results/power-machines.jsonl.gz), it differs: `undo_works` is false because of step 16, so `ok` is false. Every other check and every number is the same.

Repeat it: `scripts/test-power.sh DIRECTORY now before cut config page part undo clean`, then `python3 demo/power/summary.py DIRECTORY`. For the second part: `scripts/test-power.sh DIRECTORY sleep-now sleep-cut`, `python3 demo/power/slept.py DIRECTORY`, and `demo/power/device.sh PATH_TO_QPU_KO DIRECTORY`. `.github/workflows/power.yml` runs all of it.
