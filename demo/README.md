# The software under test

Each folder holds one experiment: a program that runs in Virtax machines, and the code that judges or measures it. Most ask one question about real software. Some test the engine itself, because their right answer is known.

A **future** is one way that a program can go on. In most folders the program asks the quantum device of its machine (`/dev/qpu0`, simulated) what happens next. The engine saves the machine at that question, and each copy gets another answer. `power` and `packages` do not ask the device: they hold a change at a step, and save the machine there themselves.

## A change of a running web server
| Folder | Its question | Its page and its script |
|---|---|---|
| [upgrade](upgrade) | If the upgrade of nginx to quantum-safe encryption is killed at any step, is a customer cut off? | [Results](../results/README.md#the-upgrade-killed-at-each-of-its-steps), `scripts/test-upgrade.sh` |
| [same](same) | Did the older and the fixed upgrade begin in the same running machine? | [Result](../results/same-state.json), `scripts/test-same-state.sh` |
| [live](live) | Does a copy of the live server say something else than a fresh start? | [LIVE.md](../docs/LIVE.md), `scripts/test-live.sh` |
| [instant](instant) | Does a copy hold an upgrade that is saved in the middle of a step? What if the repair is killed too? | [INSTANT.md](../docs/INSTANT.md), `scripts/test-instant.sh` |
| [power](power) | What does a kill leave, and what does a power cut at the same instant leave? | [POWER.md](../docs/POWER.md), `scripts/test-power.sh` |
| [move](move) | Can the running machine move to another server at each step of the upgrade? | [Results](move/README.md), `demo/move/test.sh` |
| [packages](packages) | The same for Ubuntu's own package update | [PACKAGES.md](../docs/PACKAGES.md), `scripts/test-packages.sh` |

## What copies cost
| Folder | Its question | Its page and its script |
|---|---|---|
| [nginx-start](nginx-start) | Is a copy cheaper than a new start, for a small nginx? | [Results](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no), `scripts/test-nginx-start.sh` |
| [copy-speed](copy-speed) | Why was work slower in a copy, and what does our second monitor patch change? | [Results](../results/README.md#why-were-copies-slow-and-what-did-we-change), `scripts/test-copy-speed.sh` |
| [busy](busy) | Is a copy cheaper for an nginx with many customers? | [BUSY.md](../docs/BUSY.md), `scripts/test-busy.sh` |
| [start](start) | From how slow a start do copies beat restarts? | [Results](../results/README.md#when-copies-are-worth-it), `scripts/test-start.sh` |

## Other software
| Folder | Its question | Its page and its script |
|---|---|---|
| [pay](pay) | If messages get lost, is a customer charged twice, or told something false? | [Results](../results/README.md#a-payment-whose-messages-get-lost), `scripts/run-program.sh` |
| [valkey](valkey) | Does a Valkey cluster heal when links break during its election? | [Results](../results/README.md#a-valkey-cluster-whose-links-break-211-cases), `scripts/test-valkey.sh` |
| [nvidia](nvidia) | How often does a known bug of NVIDIA's decoder make the second shot wrong? | [Results](../results/README.md#nvidia-cudaq-qec-1010-1000-worlds-for-each-row), `scripts/test-nvidia.sh` |
| [chip](chip) | How often is NVIDIA's decoding server wrong on recorded data of Google's chip? | [chip/README.md](../chip/README.md), `scripts/test-chip.sh` |
| [own](own) | How do I test a program of my own? The example is a job queue | [OWN_PROGRAM.md](../docs/OWN_PROGRAM.md), `scripts/test-own.sh` |

## Tests of the engine
| Folder | Its question | Its page and its script |
|---|---|---|
| [teleport](teleport) | Do all futures of a quantum teleportation in one machine end right? | `scripts/test-split.sh` |
| [pair](pair) | The same between two machines that are copied together | [GROUPS.md](../docs/GROUPS.md), `scripts/test-split.sh` |
| [join](join) | The same with its two bits sent through an nginx that was upgraded while it ran | `scripts/test-join.sh` |
| [group](group) | Is a message lost, doubled or reordered when a group of machines is copied? | [GROUPS.md](../docs/GROUPS.md), `scripts/test-group.sh` |
| [vote](vote) | Does the range of the engine hold the exact failure rate of bits that are stored three times? | [Result](../results/worlds-1000.json), `scripts/bench-worlds.sh` |

## Shared files
- [qpu.py](qpu.py) is the quantum device for a program in Python, in a machine.
- [played](played/qpu.py) has the same class for a run without Virtax. There the checker or `own/laptop.py` plays the device.

On a laptop, `python3 demo/own/laptop.py demo/own before` runs one of them without Virtax. The tests of a folder that has some: `python3 -m unittest discover -s demo/FOLDER/tests`.
