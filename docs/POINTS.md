# Many saved points at the same time

**Question:** a point is a saved machine, memory and disk. With about 175 points, Virtax finished no more saves, and a whole run stood still ([INSTANT.md](INSTANT.md)). Why, and what must the engine do then?

**Answer:** the storage pool was full, and we had made it small (24 GiB). Virtax then waits for room, with no end and no error at the command. Our engine had no end for that wait. It now stops with the reason, and it keeps far fewer points, so the same trees finish.

## Method
Virtax 0.1.29 on GitHub runners with 4 processors, so the machines are nested. The quantum device is simulated. `scripts/test-points.sh` records each save and, every 15 s, what the host and the pool use. Each call has a time limit.
- **One machine** with 128 MiB, saved again and again: with a new small file before each save, or quiet.
- **Deep tree:** the engine, 40 random questions, 820 points in all. **Wide tree:** 9 questions, 511 points. We know both exact results before the run.

## Numbers
Saves that ended, in two runs ([first](https://github.com/shritej6/team-spirit/actions/runs/53209137305), [second](https://github.com/shritej6/team-spirit/actions/runs/53211682605); two trees of the second were run again). Each number is one try on a runner of its own:

| | 12 GiB | 24 GiB | 48 GiB |
|---|---|---|---|
| One machine, a new file each time | 35, 35 | 71, 71 | 142, 142 |
| One machine, quiet | | 173, 142 | 243 |
| Deep tree, engine as it was | | 154, 154: **stood still** until we killed it | |
| Deep tree, with an end for a save | | 154: stopped with the reason | 292: stopped with the reason |
| Deep tree, and newest first when room is short | | 154: stopped with the reason | **820, 820 of 820, exact result** |
| Wide tree, engine as it was | | 127, 127: **stood still** until we killed it | |
| Wide tree, with an end for a save | | 139: stopped with the reason | |
| Wide tree, and newest first when room is short | | **511, 511 of 511, exact result** | |

The engine that stood still left 139 and 166 machines, points and disks. The new one left 0 each time, and its range always held the exact result. At every stop the host still had over 12 GB of memory and 83 GB of disk, and nothing was killed for memory.

## Cause
- The pool is given out in pieces of 64 MiB. By its source a point takes at least two. We measured 133 to 259 MiB for each.
- Virtax keeps a quarter of the pool for new disks, points and memory. **A machine that writes to its disk waits once only that quarter is free**, and a machine with a write that waits is not saved. All runs with a new file each time stopped there, at 75 to 77% of the pool. Quiet machines with 24 GiB went on to 100%. The quiet one with 48 GiB stopped at 79% for the same reason as the others: also a quiet machine writes now and then. Virtax said that 10.1 GiB were free, under the 12 GiB that it keeps. After ten points were removed 10.8 GiB were free, which is still under it.
- It is the room and not the number: twice the pool gave twice the points, and after ten points were removed the save that waited ended, in 6 of 6 tries with a new file each time. Of 3 quiet tries it ended in none: more than ten must go there. After all were removed, room came back.

Virtax does what its source says, and `vx machine get` names the reason. It is no fault in Virtax. What we would ask for: an error or a limit in `vx point wait` when the pool is full.

## What we changed
- A save has 120 s (`--save-seconds`). When it is late and the pool is full, or when more are late in a row than worlds run at once, the run stops. It prints what is known, says how full the pool is, and removes its points. The rest stays unknown.
- A point goes as soon as no world is to start from it, also when the last such world was saved itself.
- Once an eighth of the room is used, the newest world starts first, and no longer the likeliest. The deep tree then needed at most 145 and 150 points at once, and the wide tree 28 and 34. The order does not change any chance. But a run that is ended early by a limit can know less than with the likeliest first.

## Limits
- With 24 GiB the deep tree still does not finish. A larger pool (`POOL_SIZE`) is the answer there.
- Each finished tree was seen twice. The deep tree with 24 GiB and the new order was run once.
- Virtax allows at most 64 layers of memory for one machine and joins older ones. We did not test that by itself.
- We did not repeat the tree of INSTANT.md that stood still first.
- Our numbers for quiet machines were too high: 176 and 368 expected, 173, 142 and 243 seen. For machines that write, we had not expected the quarter that is held back.

Raw: [each stop](../results/points.json), [each call and sample](../results/points.jsonl.gz). Run it: `scripts/test-points.sh`, `.github/workflows/points.yml`.

## What we expected, as it was written before the runs
From the source of Virtax 0.1.29: the pool is given out in pieces of 64 MiB, and each point takes at least two of them, one for its memory and one for its state. Our pool has 24 GiB, which is 384 pieces. So we expect that the pool is full, and that Virtax waits for room without an end and without an error.

| Pool | Expected last point |
|---|---|
| 12 GiB | about 80 |
| 24 GiB | about 176 |
| 48 GiB | about 368 |

If the last point is near 175 with every pool, this is wrong. It is also wrong if much of the pool is free at the stop, or if saves do not go on after a few points are removed.

### Of a new order, before its run
The engine starts the likeliest world first. In the deep tree, by a small count with no machines, 779 of its 820 points are then needed at the same time. If the engine starts the newest world first once an eighth of the room is used, that count says 150 (4 worlds at once). So we expect that the deep tree ends whole with 48 GiB, which had room for about 290 points. With 24 GiB, which had room for 154, it can fail or pass.
