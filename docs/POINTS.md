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
