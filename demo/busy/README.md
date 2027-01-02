# A busy nginx: copies or plain restarts?

**The question:** the killed upgrade needs a fresh, prepared nginx for each future. From how much preparation on is it faster to prepare one machine and copy it than to start nginx again each time?

Traffic alone prepares the server: `open-N` has N customers who stay connected, and `past-N` has N who have left and whose TLS sessions nginx still keeps. Both ways kill the same upgrade at the same steps, with the same checks. Rules, results and limits: [docs/BUSY.md](../../docs/BUSY.md).

| File | Runs | What it does |
|---|---|---|
| `busy.py` | in the machine, and as a plain process | prepares nginx, runs one future, takes the times |
| `program.sh` | in the machine | starts `busy.py` in the machine that is copied |
| `setup.sh` | in the machine and in a container | the settings of a busy server |
| `restarts.py`, `alone.sh` | on the host | the plain way: each future has its own view of files, network and processes |
| `breakeven.py` | on the host | who wins, and the first model |
| `closer.py` | on the host | the second model, and its check against new points |

**The verdict.** Each future is judged as in `demo/upgrade`. A way wins if its median time is at least 10% lower and it was faster on each of the three runners. Anything else is a tie. A model of the time was made from some points and checked against others.

**Planted faults.** Both ways must find the same ones: `cut`, an upgrade that ends a worker process, and `before`, the older shield, which fails at 33 of its 95 steps. `scripts/test-busy.sh faults` ends with an error if the two ways do not agree, or if nothing failed.

**What it does not show.** About two thirds of the preparation is work of our own customers, written in Python: a faster program would help the plain way. The largest gain depends on a setting of nginx, sessions in memory and no tickets. It is one small nginx on nested runners, with three runs for each point.

Run it: `scripts/test-busy.sh`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/busy/tests`.
