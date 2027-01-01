# A kill and a power cut, from one instant

A risky change on a running server can end badly in two ways: the program that makes the change is killed, or the whole machine loses its power. Virtax saves memory and disk of one instant together. So both can be tried from the same instant.

- **Kill:** a copy with memory. The upgrade is killed there, and the customers look.
- **Power cut:** a machine that starts from a copy of the saved point's disk alone. What was only in memory is lost, also what Linux had not yet written to the disk.

Virtax's documents say of such a disk: "A copy of a disk that a running machine writes to holds what was on it at that instant, as after a power cut. Most file systems and databases recover from that. What a program kept only in memory is lost." ([Disks](https://docs.virtax.dev/concepts/disks))

## Result
Each step of the upgrade was held and saved after about 0, 8 and 50 seconds. 1,103 machines, each with a verdict, none tried twice ([numbers](../results/power.json), [each machine](../results/power-machines.jsonl.gz), [run](https://github.com/shritej6/team-spirit/actions/runs/53138431439)).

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
- **A fault in the shield, still open:** if the upgrade is killed after it makes its control file and before it fills it (step 16), `undo` ends with a Python error. Nobody is cut off, and `apply` works. 1 of 53 steps. `KnownFault` in `demo/power/tests/test_power.py` repeats it.

## Hibernated in the middle
Not finished: the second run is under way.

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

Repeat it: `scripts/test-power.sh DIRECTORY now before cut config page part undo clean`, then `python3 demo/power/summary.py DIRECTORY`. `.github/workflows/power.yml` does both.
