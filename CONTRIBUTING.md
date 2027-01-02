# Contributing

How a change gets into `main`. Coding agents also follow [AGENTS.md](AGENTS.md).

1. Read [docs/STATUS.md](docs/STATUS.md), and note there what you will do. So nobody does it twice.
2. Branch from `main`: `claude/<topic>` for Shritej or `venky-<topic>` for Venkata.
3. Keep a pull request to one topic, under 400 changed lines when possible.
4. Run `scripts/check.sh`.
5. Open a pull request. The other half reviews it, and a person merges with "squash". [AGENTS.md](AGENTS.md) names the one exception.

**Commits:** a short command as the title ("Save open requests with the machine"), then why.

**Numbers:** every published number comes from a script here, with its raw output in `results/`.

**Tests:** each feature has a test, and each safety check has a planted fault that must trip it.

**Freeze:** no new features after 2 January 09:00 CST.
