# Changelog

All important changes. The newest is first.

## Unreleased
First version, made for the Virtax Holiday Hackathon 2026.

### Added
- **Quantum device** (simulated) for Virtax 0.1.29, with a Linux driver. A machine can be saved and copied while a request is open.
- **Futures engine.** It runs each way that a machine can go on, for one machine or a group, on one server or two. It gives exact limits for the chance of a failure.
- **Shield.** It gives a running nginx quantum-safe key exchange without a restart, can undo it, and rehearses it on a copy first.
- **Checker.** It calculates each result again, and shares no code with the engine.
- **Evidence packages and a release check** that answers PASS, BLOCK or REVIEW.
- **Mission Control.** It shows runs in the browser, live or recorded.
- **Faster copies.** A second patch loads the memory that a copy will write.
- **Live move at every step.** A test moves the running machine to another server before each of the 52 steps of the upgrade.
- **Examples:** a payment, a Valkey cluster, NVIDIA cudaq-qec, recorded data of Google's chip, records of a quantum computer of IBM, and Ubuntu's package update.

### Fixed
- The upgrade of nginx survives a kill at each of its steps. Before, 33 of 95 futures failed.
- More faults that our tests found are in [Validation](docs/VALIDATION.md).
