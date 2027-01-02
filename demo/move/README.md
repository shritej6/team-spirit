# Moved in the middle of a step

**The question:** an upgrade of a running nginx is half done. Can the whole machine move to another server at that moment, without a lost customer, and does the upgrade then go on as if nothing had happened?

The upgrade is held before a step. Virtax moves the machine, running, to the other server, and there the step is done. So one upgrade takes as many moves as it has steps. The customers are in a second machine that stays where it is.

| | Moved before each step: first run | Second run | Same stops, no move: both runs |
|---|---|---|---|
| Moves that landed at the first try | 52 of 52 | 52 of 52 | none asked |
| The half-done upgrade looked the same after the stop | 52 of 52 | 52 of 52 | 52 of 52, twice |
| Old customers still on their first connection | 12 of 12 | 12 of 12 | 12 of 12, twice |
| Answers that they got | 9,790 | 15,131 | 16,650 and 12,493 |
| New customers served, none refused | 261 | 247 | 436 and 355 |
| Time of a move, middle and most | 0.35 s, 0.44 s | 0.91 s, 1.46 s | |
| The machine stood still, by Virtax's own clock, middle and most | 29 ms, 34 ms | 65 ms, 235 ms | |
| Longest wait for an answer while nginx was not held, middle and most | 0.83 s, 1.01 s | 1.99 s, 2.97 s | 0.01 s, 0.03 s |
| Longest wait while the upgrade held a worker of nginx | 17.1 s | 46.6 s | 16.2 s and 16.0 s |

Both runs are of 2 January 2027, with the same test on two runners: [first](https://github.com/shritej6/team-spirit/actions/runs/53278708380), [second](https://github.com/shritej6/team-spirit/actions/runs/53282000683), [each step](../../results/move.json). Nobody was lost in either. The times differ by more than two, and we did not look for the reason. The upgrade ended in the same processes, and new customers then got the quantum-safe key exchange. In the first run, a machine with an open question to the simulated quantum device was moved four times before the answer came, and the answer was right.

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

**What it does not show.** Live move is a feature of Virtax, and we did not change it. We add the move at each step of a half-done change, and the proof. It is two runs with 12 customers each. Both servers are virtual and on one runner, so a real network can take longer. The waits of more than 3 s come from the test: it holds each step for some seconds, and a worker of nginx that the upgrade has stopped answers nobody until the upgrade lets go. The shield refuses to go on when it was held for more than 5 s, so this test uses one with a limit of 600 s (`patient.sh`).

Run it: `.github/workflows/move.yml`. Unit tests, without Virtax: `python3 -m unittest discover -s demo/move/tests`.
