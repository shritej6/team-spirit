# Decisions

What did we choose, why, and what did it cost us? The newest decision is last. A changed decision gets a new entry that names the old one.

| # | Decision | Why | Cost |
|---|---|---|---|
| 1 | The quantum device is a simulation, and we say so first | A machine cannot have quantum hardware of its own. One recorded experiment did run on a quantum computer of IBM ([results](../results/ibm-physical)). The engineering is in the splitting | No claim of quantum speed |
| 2 | The device lives in Virtax's machine monitor | The open request must be saved with the machine, at one instant | We keep a patch to Virtax |
| 3 | Changes to Virtax are patch files on v0.1.29 (`9b72aa87`) | A reader sees exactly what we changed | Patches must be rebuilt to move version |
| 4 | One `DRAW` picks a whole error pattern | Virtax allows 64 memory layers | The error model must be stated before the draw |
| 5 | The ledger is SQLite with full sync | How it behaves in a crash is known. We should not write a database in a week | One engine for each ledger |
| 6 | Copies are not merged when they look equal | Clocks differ, so memory never matches exactly. The bound holds without it | More copies to run |
| 7 | AI proposes upgrade plans, fixed rules approve | A wrong plan must cost only a rehearsal | AI cannot fix a refused plan by itself |
| 8 | Teleportation runs in one machine first | Virtax captures one machine at a time | Two servers became a later goal. Both came: [groups of machines](GROUPS.md) and [two servers](../results/README.md#two-servers-and-one-that-loses-its-power) |
| 9 | Forks run on x86-64 runners or boxd, never on the Mac | A start from a point crashes the Linux VM there | Slower feedback |
| 10 | The shield moves the group table and keeps nginx's contexts (`method` is `group-table`) | Certificates, keys, callbacks and server names stay untouched | Tied to OpenSSL 3.0 |
| 11 | The engine is Python with only its standard library, not Rust | It waits on Virtax and SQLite nearly all the time. It needs no build on the server | Slower for its own arithmetic |
| 12 | The engine tells copies apart by machine id, not by a "resumed" message | The device keeps no name to be copied wrongly, and Virtax's worker needs no change | The engine must start every copy itself |
| 13 | An engine that cannot be reached makes the request wait, not fail | The software under test must not see our faults | A stopped engine looks like a slow device |
