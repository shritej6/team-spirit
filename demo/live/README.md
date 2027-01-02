# Rehearse a change on the server that runs now

**The question:** a fresh nginx is a cheap place to test an upgrade, but it is not the server that runs now. Does a copy of the live server ever give another answer?

A live nginx with customers is saved once. In copies of it, the upgrade is killed before each of its steps. The live server is upgraded only if every copy passed. Then the same test runs on an nginx started from the same disk, and the two answers are compared. Results for 13 states of a server, and limits: [docs/LIVE.md](../../docs/LIVE.md).

| File | Runs | What it does |
|---|---|---|
| `live.py` | on the host | the whole experiment for one state |
| `lab.py` | on the host | makes and removes the machines, the point and the copies |
| `rules.py` | on the host | may the upgrade go to the live server? |
| `summary.py` | on the host | checks the reports, and makes the table |
| `program.sh`, `guest.py` | in the live machine and its copies | nginx, its customers, and the killed upgrade |
| `states.py` | in the live machine | brings the server into its state, such as "libc was updated" |
| `outside.py` | in a second machine | customers who see how long the server stands still |
| `setup.sh` | in the machine that makes the disk | older packages, and their updates |

**The verdict.** The live server is upgraded only if no copy failed, none is unknown, no copy could reach the outside, each copy was equal to the live server, the independent checker agrees, and the live server has not changed since the save. If not, it stays as it is, and the report says why.

**Planted faults.** `cut` is an upgrade that ends a worker process: some copies must fail, and the live server must stay untouched. `reload` and `worker` change the live server after all copies passed: then it must not be upgraded. `summary.py check` ends with an error if one is not noticed.

**What it does not show.** How common a state is, and what other servers do. In these states no copy found a customer cut off that a fresh start missed. Connections from outside exist in a copy only on the side of nginx.

Run it: `scripts/test-live.sh`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/live/tests`.
