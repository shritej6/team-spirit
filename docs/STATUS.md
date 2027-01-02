# Status

What works, where was it checked, and what are the known limits? The engine, the shield, the checker, the evidence package, the release check and Mission Control work. Each was tried on real Virtax machines, or on records from them. The quantum device is simulated in every test. [VALIDATION.md](VALIDATION.md) describes each test.

**Where:** "nested" means that our machines ran inside the virtual machine of a GitHub runner. "Plain Linux" means without Virtax. "Simulated machines" means the engine's own stand-in for Virtax, and no real machine.

## What works
| Part | What was shown | Checked on |
|---|---|---|
| Futures engine | 1,000 worlds from one saved machine, each with a verdict. Killed 6 times at random, it lost and repeated no world | x86-64, nested ([speed](https://github.com/shritej6/team-spirit/actions/runs/52974151112), [kills](https://github.com/shritej6/team-spirit/actions/runs/52971592877)) |
| The upgrade of nginx, killed at each step | The older shield fails in 33 of 95 futures, the fixed one in 0 of 53 ([results](../results/README.md#the-upgrade-killed-at-each-of-its-steps)) | Nested, on two boxd servers, and on plain Linux |
| Shield, normal upgrades | 1,000 live upgrades with each of four versions: 0 failed, 0 connections lost ([results](../results/README.md#1000-live-upgrades)). The newest version was not run 1,000 times | Plain Linux, nested x86-64. Not on arm64 |
| Rehearsal on a copy of the live server | Two bad plans were refused on copies, and a malformed one before any copy. The good plan was then used on the live server ([results](../results/README.md#the-rehearsal-on-a-copy-of-the-live-server)) | Nested |
| Two servers | One of two servers lost its power, and all 1,000 futures ended with the same verdict, in each of three power cuts ([results](../results/README.md#two-servers-and-one-that-loses-its-power)) | Two boxd servers |
| Groups of machines | In 126 group saves no message was lost, doubled or reordered. It is not an atomic snapshot ([GROUPS.md](GROUPS.md)) | Nested, one server |
| Independent checker | It calculates every total again and finds each planted fault in its tests ([README](../checker/README.md)) | Plain Linux and a Mac |
| Evidence and release check | The older shield gives BLOCK, the fixed one PASS, half a run REVIEW ([README](../release/README.md)) | On the recorded runs |
| Mission Control | Starts runs on a server, and shows recorded ones without one ([SCREEN.md](SCREEN.md)) | Two boxd servers, and a browser |
| Other programs | NVIDIA's bug, Google's recordings, a payment, a Valkey cluster, IBM's records ([list](../demo/README.md)) | Nested. The payment on two boxd servers |

**Copies are not always faster.** For our small nginx and the shield of now, plain restarts are as fast as copies or faster, and with 6 futures more than twice as fast. With 400 customers or more and 53 futures, copies win ([BUSY.md](BUSY.md)).

## Known limits
| Part | Limit |
|---|---|
| Mission Control | Not yet tried by a person who has not seen the project. Frames for each second are not measured |
| A finished copy that goes back to its open question | Not finished, and nothing else uses it. 300 futures passed. A run of 1,000 met its time limit |
| A helper machine of the live test that stopped by itself | Seen three times, cause unknown. The test then gives no result for that state, and fails |
| The rehearsal | About 0.2 s remain between the last look at the live server and the upgrade |
| Recorded runs of the page | They do not note which code they tested, so their release decision is REVIEW. They hold no times, so they give no curve of when the range closed |
| A tree of 820 saved points with a pool of 24 GiB | Does not end. With 48 GiB it does ([POINTS.md](POINTS.md)) |
| Checker | It does not stop a program that starts a session of its own |
| Longer test scripts | They do not yet remove what they made when they fail |
| Checker for groups | Not yet run on an export of real machines in a group |
| The server with the shared disk and the engine | If it is lost, the run stops |
