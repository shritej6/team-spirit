# Quantum-ready cloud

**Team Spirit's entry for the Virtax Holiday Hackathon 2026.**

> Run software that depends on quantum results, check its possible futures, and protect its connections against quantum attacks, on [Virtax](https://github.com/boxd-sh/virtax).

**Status:** all parts below work on x86-64. [Status](docs/STATUS.md) says what was checked, and where.

| Part | What it does | State |
|---|---|---|
| Futures engine | Splits a whole running computer at a random result and calculates how often its software fails | Works on x86-64: [engine](engine/README.md) |
| Quantum-safe shield | Moves a running server to quantum-safe key exchange without a restart | Works for nginx with OpenSSL 3.0: [shield](shield/README.md) |
| Independent checker | Recalculates the engine's result and repeats its worlds without Virtax | Works: [checker](checker/README.md) |
| Test bench | Installs a pinned Virtax and proves that a fork carries on from memory | Works |

**The quantum device is simulated.** The computer, Linux, the driver, the splitting and the software under test are real.

## Both together
`scripts/test-join.sh` runs one real machine in which each half needs the other. The shield upgrades a running nginx to quantum-safe key exchange. A program then teleports the state of a qubit, and its two measured bits travel through that nginx. The machine is copied while the connections are open. All 4 possible worlds end right. With one correction left out on purpose, exactly 1/4 fails.

[Results](results/README.md) has every number, and says when the method does not help.

## Read next
- [Architecture](docs/ARCHITECTURE.md): how the parts work and fail
- [Interfaces](docs/INTERFACES.md): the contracts between the two halves
- [Decisions](docs/DECISIONS.md): what we chose, and why
- [Status and tasks](docs/STATUS.md): who does what
- [Contributing](CONTRIBUTING.md): branches, reviews and checks

## Run the test bench
```bash
scripts/install-single-node.sh        # on an x86-64 Linux server with KVM
export VIRTAX_API=$(cat ~/virtax-one/address) VIRTAX_API_KEY=$(cat ~/virtax-one/.virtax-state/api-key)
scripts/smoke-fork.sh
```
`scripts/local-cluster.sh` builds a cluster on a Mac with an M3 or newer. It runs normal machines only: on Apple silicon, a start from a point crashes the Linux VM ([details](https://github.com/boxd-sh/virtax/issues/2030)).

## Licence
Our own code is Apache-2.0. The Linux driver and the changes to Virtax have other licences: see [Licensing](docs/LICENSING.md).
