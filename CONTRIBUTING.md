# Contributing

Thank you for your interest. This page says how a change gets into `main`.

## Before you start
- For a fault, open an issue with the form "Bug report". For a security fault, use [SECURITY.md](SECURITY.md) instead.
- For a larger change, open an issue first. So you learn early if it fits.
- Read [the architecture](docs/ARCHITECTURE.md) and, if you change a format, [the interfaces](docs/INTERFACES.md).

## Make a change
1. Make a branch from `main`: `feature/topic`, `fix/topic` or `docs/topic`.
2. Keep a pull request to one topic, and under 400 changed lines when possible.
3. Run `scripts/check.sh` and the tests of each folder that you changed.
4. Open a pull request. A code owner reviews it. All checks must pass before the merge.

```sh
scripts/check.sh                                   # scripts, lengths, links, private files
scripts/test-engine.sh                             # the engine, on simulated machines
python3 -m unittest discover -t . -s checker/tests # the same for app, evidence and release
python3 -m unittest discover -s shield/tests       # the same for each demo that has tests
scripts/test-the-tests.sh                          # plants wrong changes: the tests must notice each
```

Tests on real machines need an x86-64 Linux server with KVM. GitHub Actions runs them for each pull request. Do not start a machine from a saved point on a Mac: it crashes the Linux machine there. [All scripts](scripts/README.md)

## Rules
- **Tests:** each feature has a test. Each safety check has a planted fault that must trip it. Each repair has a test that failed before.
- **Numbers:** each published number comes from a script here, with its raw output in `results/`. A failed test is reported as failed.
- **Claims:** say that the quantum device is simulated, and where a test ran.
- **Size:** a function has at most 40 lines, and a file at most 500.
- **Versions:** Virtax stays at 0.1.29 for the cluster, `vx` and the SDK. A move to a newer one is a change of its own.
- **Formats:** a change to [the interfaces](docs/INTERFACES.md) needs the yes of both maintainers.
- **Commits:** a short command as the title ("Save open requests with the machine"), then why.
- **Private data:** never commit keys, organization ids or the state of a cluster.

## Licence
Your contribution gets the licence of the part that you change. See [Licensing](docs/LICENSING.md).
