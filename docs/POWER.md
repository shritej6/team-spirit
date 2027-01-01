# A kill and a power cut, from one instant

A risky change on a running server can end badly in two ways: the program that makes the change is killed, or the whole machine loses its power. Virtax saves memory and disk of one instant together. So both can be tried from the same instant.

- **Kill:** a copy with memory. The upgrade is killed there, and the customers look.
- **Power cut:** a machine that starts from a copy of the saved point's disk alone. Nothing of the memory is there.

Virtax's documents say of such a disk: "A copy of a disk that a running machine writes to holds what was on it at that instant, as after a power cut. Most file systems and databases recover from that. What a program kept only in memory is lost." ([Disks](https://docs.virtax.dev/concepts/disks))

## What we expect (written before the first run, 1 January 2027)
1. **Kill, fixed shield:** passes at each step, as before. **Older shield:** fails at the 33 steps that are known from `results/upgrade-killed-before.jsonl`.
2. **Power cut, both shields:** passes at each step. The upgrade changes only the memory of nginx and its own folder, and it takes a new numbered folder each time. nginx is then back at the old key exchange: safely in the old state, not "upgraded and kept".
3. So "only the kill fails" at 33 steps of the older shield, and no step where only the power cut fails.
4. A file that was written just before the save and never synced is absent when the step was held for 0 s, empty after 8 s (Linux has written the name but not the words) and whole after 40 s.
5. **Planted:** `cut` (ends a worker) fails only with the kill. `config` (writes nginx's settings in place, no fsync, no rename) fails only with the power cut, and only when the save is some seconds old. `page` and `part` fail with both.
