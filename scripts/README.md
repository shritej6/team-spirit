# Scripts

A point is the saved state of a running machine. A future, or world, is one copy that starts there and gets its own random answers.
Needs: Any is a Mac or Linux. KVM is x86-64 Linux with `/dev/kvm`. Cluster is Virtax there, with our monitor for most tests. Two is a cluster of two servers.
Call a script without arguments, or read its first lines, to see how to use it. Never start a copy on a Mac: it crashes the Linux VM.

| Purpose | Script | What it does | Needs |
|---|---|---|---|
| Check the code | `check.sh` | Fast checks of the whole repository. Run it before each pull request | Any |
| | `check-code.py` | Limits of length, unused imports, actions and images that are not pinned | Any |
| | `doctor.sh` | Says what works on this computer and what is missing | Any |
| | `test-engine.sh` | Runs all tests of the engine, several at a time | Any |
| | `test-the-tests.sh` | Makes small wrong changes and proves that the tests notice them | Any |
| Set up Virtax | `install-single-node.sh` | Installs Virtax on one server | KVM |
| | `install-two-servers.sh` | Installs Virtax on two servers that share a disk | Two |
| | `install-vmm.sh` | Puts our monitor in place of Virtax's own, or puts that back | KVM |
| | `ci-cluster.sh` | Does both for one job on a GitHub runner | KVM |
| | `local-cluster.sh` | Makes or deletes a cluster on a Mac, for normal machines only | Mac |
| | `serve-pool.sh` | Serves the disk that two servers share | Two |
| | `relay-engine.sh` | Lets machines on the second server ask the engine on the first | Two |
| | `rejoin-server.sh` | Brings the second server back after a restart | Two |
| | `cut-power.sh` | Restarts the second server at once, as a power cut does | Two |
| | `virtax-log.sh` | Prints what Virtax said, without the routine | Linux |
| Build | `install-build-tools.sh` | Installs what the builds need, except Rust | Linux |
| | `fetch-virtax.sh` | Gets the source of Virtax v0.1.29 | Any |
| | `prepare-kernel.sh` | Gets the guest kernel's source ready for modules | Linux |
| | `build-driver.sh` | Builds the driver `qpu.ko` | Linux |
| | `build-vmm.sh` | Builds the monitor with our patches | KVM |
| | `build-shield.sh` | Builds the shield, and damaged parts for its tests | Linux |
| | `build-decoder.sh` | Builds NVIDIA's decoding server for the CPU | Linux |
| | `fetch-chip-data.sh` | Gets Google's recorded chip data (315 MB) | Linux |
| | `note-build.sh` | Notes in a build of the shield which commit it comes from | Any |
| Source in a script | `env.sh` | Finds the address and key of the cluster | Any |
| | `host.sh` | Functions that prepare a Linux host | Linux |
| | `images.sh` | The images of our machines, by digest | Any |
| | `made.sh` | Removes what a script made when it fails or is stopped | Any |
| Make machines and runs | `make-disk.sh` | Makes a boot disk from an image, files and a command | Cluster |
| | `cached-disk.sh` | The same, but uses an equal disk again | Cluster |
| | `chip-disk.sh`, `nvidia-disk.sh`, `pay-disk.sh`, `upgrade-disk.sh` | The boot disks of four demos | Cluster |
| | `start-machine.sh` | Starts a machine with a program and the driver | Cluster |
| | `explore.sh` | Runs all futures of a machine and has the checker recalculate them | Cluster |
| | `run-program.sh` | One run for the app | Cluster |
| | `drop-kept.sh` | Removes failed machines that were kept to look inside | Cluster |
| | `all-ended.sh` | Fails unless each world has a verdict | Any |
| | `cpu-seconds.sh` | Measures the time and processor time of a command | Linux |
| Test the base | `smoke-fork.sh` | A copy of a machine carries on from its memory | Cluster |
| | `test-vmm.sh` | The tests of the monitor, in real machines | KVM |
| | `test-driver.sh` | The driver loads, registers and unloads | Cluster, Mac |
| | `test-ends.sh` | Scripts that fail or are stopped leave nothing behind | Cluster |
| Test the engine | `test-split.sh` | Teleportation (simulated) gives the exact result in every world | Cluster |
| | `test-kills.sh` | The result stays exact when the engine is killed at random | Cluster |
| | `test-recovery.sh` | Futures that are lost in mid-run are run again | Cluster |
| | `test-lost-server.sh` | No world is lost when the second server goes down | Two |
| | `test-group.sh` | Three machines that are copied together lose no message | Cluster |
| | `test-points.sh` | How many saved points one Virtax keeps | Cluster |
| Test the shield | `test-shield.sh` | The live upgrade of a private nginx | Linux |
| | `test-rehearsal.sh` | A plan is tried on a copy first, and bad plans are refused | Cluster |
| | `test-upgrade.sh` | The upgrade is killed at each step, each in its own copy | Cluster |
| | `test-same-state.sh` | The older and the fixed upgrade, from one saved machine | Cluster |
| | `test-live.sh` | The upgrade on servers in states that a restart ends | Cluster |
| | `test-instant.sh` | The upgrade is saved inside a step and copied from there | Cluster |
| | `test-power.sh` | A kill and a power cut at the same instant | Cluster |
| | `test-packages.sh` | Ubuntu's own update, broken off at many steps | Cluster |
| | `repeat-upgrade.sh` | Runs the recorded futures again without Virtax | Linux |
| | `pack-upgrade.sh` | Packs those runs as evidence. Run it after repeat-upgrade.sh | Linux |
| | `try-planner.sh`, `try-planner.py` | Asks Claude for upgrade plans and records each answer | Any |
| Test the demos | `test-join.sh` | Engine and shield together in one machine | Cluster |
| | `test-own.sh` | A program of your own, with and without Virtax | Cluster |
| | `test-nvidia.sh` | Bounds a fault of NVIDIA's cudaq-qec | Cluster |
| | `test-chip.sh` | Google's recorded shots through NVIDIA's decoding server | Cluster |
| | `test-ibm.sh` | Measurement records in IBM's format | Cluster |
| | `test-valkey.sh` | A Valkey cluster whose links break | Cluster |
| | `valkey-restart.sh` | The same cases with new containers, to compare | Linux |
| Measure | `bench-worlds.sh` | Worlds in a minute | Cluster |
| | `test-start.sh` | How slow a start must be before copies win | Cluster |
| | `test-nginx-start.sh` | Copies against new starts, for nginx | Cluster |
| | `test-busy.sh` | Copies against new starts, for a busy nginx | Cluster |
| | `test-copy-speed.sh` | Why work is slower in a new copy | Cluster |
| | `compare-order.py` | Simulates other orders of work with recorded futures | Any |
