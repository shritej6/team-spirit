# Ubuntu's own update, stopped halfway

**The question:** `apt` updates libc, OpenSSL and nginx on a running web server. What does the owner meet if that update is killed, or if the power goes, in the middle?

The update is held at a step, a system call that changes the disk or waits for it. Three machines start from that instant: `kill` and `end` with its memory, and `power` from a copy of the disk alone. Rules, results and limits: [docs/PACKAGES.md](../../docs/PACKAGES.md).

| File | Runs | What it does |
|---|---|---|
| `packages.py` | on the host | holds, saves, starts the machines, writes one line for each |
| `points.py` | on the host | the fixed rule for the steps at which the update is held |
| `judge.py` | on the host | the fixed rules for the verdict |
| `together.py` | on the host | compares the fates, and checks the test itself |
| `guest.py` | in the machine | the customers, and the update that is held |
| `disk_steps.py` | in the machine | finds the steps, with no change to `apt` or `dpkg` |
| `owner.py` | in the machine | what the owner looks at and types |
| `planted.py` | in the machine | the planted faults |
| `setup.sh`, `boot.sh` | in the machine | make the disk, and start nginx |
| `network.sh`, `network.py` | in a container | the same kill on a server with a network |

**The verdict.** A machine fails if customers lose something, if nginx does not start again, if it does not start after the two usual repair commands, or if the update cannot be run again to a clean end. An unfinished package is only a note, because dpkg's manual allows it. A machine without an answer is "unknown", which never counts as passed.

**Planted faults.** Each writes a file in place, in two halves: `config` (nginx's settings), `page` (what customers get) and `status` (dpkg's list of packages). `together.py` ends with an error if one is not found, or if the control, a finished update and a normal restart, does not pass.

**What it does not show.** Not each step was held. It is one Ubuntu, one file system and one update. The machine has no systemd and no network. The share of steps that fail is not a chance: nobody measured how long an update stays in that state.

Run it: `scripts/test-packages.sh`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/packages/tests`.
