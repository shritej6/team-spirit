# Moved in the middle of a step

**The question:** an upgrade of a running nginx is half done. Can the whole machine move to another server at that moment, without a lost customer, and does the upgrade then go on as if nothing had happened?

The upgrade is held before a step. Virtax moves the machine, running, to the other server, and there the step is done. So one upgrade takes as many moves as it has steps. The customers are in a second machine that stays where it is.

| | Moved before each step | Same stops, no move |
|---|---|---|
| Moves that landed at the first try | 52 of 52 | none asked |
| The half-done upgrade looked the same after the stop | 52 of 52 | 52 of 52 |
| Old customers still on their first connection | 12 of 12, with 9,790 answers | 12 of 12, with 16,650 answers |
| New customers served, none refused | 261 | 436 |
| Time of a move, middle and most | 0.35 s, 0.44 s | |
| The machine stood still, by Virtax's own clock, middle and most | 29 ms, 34 ms | |
| Longest wait for an answer while nginx was not held, middle and most | 0.83 s, 1.01 s | 0.01 s, 0.03 s |
| Longest wait while the upgrade held a worker of nginx | 17.1 s | 16.2 s |

One run, on 2 January 2027: [the jobs](https://github.com/shritej6/team-spirit/actions/runs/53278708380), [each step](../../results/move.json). The upgrade ended in the same processes, and new customers then got the quantum-safe key exchange. A machine with an open question to the simulated quantum device was moved four times before the answer came, and the answer was right.

| File | Runs | What it does |
|---|---|---|
| `cluster.sh` | on the host | two virtual servers in one GitHub runner, and the disk that they share |
| `test.sh`, `move.py` | on the host | hold, move, go on, one line for each step |
| `summary.py` | on the host | the verdict |
| `server.py`, `customers.py` | in the machines | the upgrade that is held, and its customers |
| `setup.sh`, `patient.sh` | in the machine, on the host | the settings of nginx, and a shield that waits longer |

**The verdict.** `summary.py` fails the run if a move did not reach the other server, if the half-done state changed, if a customer was lost or got a wrong page, or if the upgrade did not end in the same processes. Each old customer must answer after each move, unless the upgrade itself held nginx at that step (21 of 52).

**Planted faults**
- `cut`: an upgrade that ends a worker process. Its customers are lost.
- `slip`: the state changes between the look and the move. Found at 3 of 3 steps.
- `lost`, for the quantum device: a correction that is left out. It fails in half of its futures, as it must.

**What it does not show.** Live move is a feature of Virtax, and we did not change it. We add the move at each step of a half-done change, and the proof. It is one run with 12 customers. Both servers are virtual and on one runner, so a real network can take longer. The long waits come from the test, which holds each step for some seconds. The shield refuses to go on when it was held for more than 5 s, so this test uses one with a limit of 600 s (`patient.sh`).

Run it: `.github/workflows/move.yml`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/move/tests`.
