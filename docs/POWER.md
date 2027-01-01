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

**Changed after the first run:** point 4 was wrong for 40 s. In 88 of 95 machines of the older shield the file was still empty then. Linux writes the words after 30 to 35 s and notes the new size up to 5 s later. The last save is now at 50 s. The verdicts did not depend on it.

## Hibernated in the middle: what we expect (written before the first run)
At each step of the fixed upgrade the machine is hibernated, left for 1, 10 or 60 seconds, and woken. Then the upgrade goes on.
1. **Hibernated:** the upgrade ends well at each step and after each time, and every connection still answers. The customers sleep with the machine, so they do not notice the time.
2. **Plain pause** of the program that makes the change, for the same time: at the steps where it holds a process of nginx stopped, customers of that process get no answer for as long as it lasts. After 10 and 60 seconds they give up (their limit is 5 seconds).
3. **Quantum device (simulated):** its qubits, and a question that waits for an answer, come through: teleportation stays right in all four worlds. Planted: qubits set back to 0 after the wake must fail in half.

**Changed after the first run:** the busy customers asked so often that nginx ended their connections by itself, after its normal 1,000 requests on one connection. So every plain pause of 60 s looked like a failure. They also all sat on one worker process. They now ask 5 times a second, and sit on both.
