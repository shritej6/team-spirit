# One instant, two fates: a kill and a power cut

**The question:** an upgrade of a running nginx is stopped halfway. Is the server still right, if only the program was killed, and if the whole machine lost its power?

The change is held at a step. Virtax saves memory and disk of that instant as one point. Two machines start from it: a copy with memory, in which the change is killed, and a machine from a copy of the disk alone. Rules, results and limits: [docs/POWER.md](../../docs/POWER.md).

| File | Runs | What it does |
|---|---|---|
| `power.py` | on the host | holds, saves, starts both machines, writes one line for each |
| `rules.py` | on the host | the verdict after a power cut |
| `summary.py` | on the host | compares both fates, and checks the test itself |
| `sleep.py`, `slept.py` | on the host | the second test: the machine hibernates at the step and wakes |
| `clean.py` | on the host | the control: a normal stop and start |
| `device.sh` | on the host | hibernates a machine with the simulated quantum device |
| `inside.py`, `asleep.py` | in the machine | the customers, and the change that is held |
| `after.py` | in the machine | collects the facts after a start from the disk |
| `torn.py` | in the machine | the planted faults |
| `setup.sh`, `boot.sh` | in the machine | make the disk, and start nginx |

**The verdict.** After a kill, `demo/upgrade/mission.py` asks: does each old connection still answer, are new customers served, and can the upgrade be run again? After a power cut, `rules.py` asks: did nginx start by itself, with the old key exchange and the right page, and can it be upgraded again? A machine without an answer is tried three times. Then it is "unknown", which never counts as passed.

**Planted faults.** `cut` ends a worker process: only the kill finds it. `config` writes nginx's settings in place, in two halves: only the power cut finds it. `page` and `part` do the same to the page and to a part of the shield. `summary.py` ends with an error if one of them is not found.

**What it does not show.** There is one state of the disk for each save, and not every order of writes. A real disk can also lose writes that it had taken and not flushed. The customers are in the same machine, and the machine has no systemd.

Run it: `scripts/test-power.sh`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/power/tests`.
