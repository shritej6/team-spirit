# Decisions

Newest last. A changed decision gets a new entry that names the old one.

| # | Decision | Why | Cost |
|---|---|---|---|
| 1 | The quantum device is a simulation, and we say so first | No quantum hardware exists for us. The engineering is in the splitting | No claim of quantum speed |
| 2 | The device lives in Virtax's machine monitor | The open request must be saved with the machine, at one instant | We keep a patch to Virtax |
| 3 | Changes to Virtax are patch files on v0.1.29 (`9b72aa87`) | A reader sees exactly what we changed | Patches must be rebuilt to move version |
| 4 | One `DRAW` picks a whole error pattern | Virtax allows 64 memory layers | The error model must be stated before the draw |
| 5 | The ledger is SQLite with full sync | Known crash behaviour. We should not write a database this week | One engine for each ledger |
| 6 | Copies are not merged when they look equal | Clocks differ, so memory never matches exactly. The bound holds without it | More copies to run |
| 7 | AI proposes upgrade plans, fixed rules approve | A wrong plan must cost only a rehearsal | AI cannot fix a refused plan by itself |
| 8 | Teleportation runs in one machine first | Virtax captures one machine at a time | Two servers become a stretch goal |
| 9 | Forks run on x86-64 runners or boxd, never on the Mac | A start from a point crashes the Linux VM there | Slower feedback |
| 10 | V1 moves the group table and keeps nginx's contexts (`method` would be `group-table`) | Certificates, keys, callbacks and server names stay untouched | Tied to OpenSSL 3.0. `docs/INTERFACES.md` still says `twin-context`; changing it needs both people |
