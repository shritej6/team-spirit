# Many saved points at the same time

**Question:** with about 175 saved points, Virtax finished no more saves, and a whole run stood still ([INSTANT.md](INSTANT.md)). Why, and what must the engine do then?

## What we expect, written before the run
From the source of Virtax 0.1.29: the pool is given out in pieces of 64 MiB, and each point takes at least two of them, one for its memory and one for its state. Our pool has 24 GiB, which is 384 pieces. So we expect that the pool is full, and that Virtax waits for room without an end and without an error.

| Pool | Expected last point |
|---|---|
| 12 GiB | about 80 |
| 24 GiB | about 176 |
| 48 GiB | about 368 |

If the last point is near 175 with every pool, this is wrong. It is also wrong if much of the pool is free at the stop, or if saves do not go on after a few points are removed.

## What we expect of a new order, written before its run
The engine starts the likeliest world first. In the deep tree, by a small count with no machines, 779 of its 820 points are then needed at the same time. If the engine starts the newest world first once an eighth of the room is used, that count says 150 (4 worlds at once). So we expect that the deep tree ends whole with 48 GiB, which had room for about 290 points. With 24 GiB, which had room for 154, it can fail or pass.
