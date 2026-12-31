# Contributing

Agents also follow [AGENTS.md](AGENTS.md).

1. Claim a task in [docs/STATUS.md](docs/STATUS.md).
2. Branch from `main`: `claude/<topic>`, `codex/<topic>`, `shritej/<topic>` or `venkata/<topic>`.
3. Keep a pull request to one topic, under 400 changed lines when possible.
4. Run `scripts/check.sh`.
5. Open a pull request. The other half reviews it, and a person merges with "squash". [AGENTS.md](AGENTS.md) names the one exception.

**Commits:** a short order as the title ("Save open requests with the machine"), then why.

**Numbers:** every published number comes from a script here, with its raw output in `results/`.

**Tests:** each feature has a test, and each safety check has a planted fault that must trip it.

**Freeze:** no new features after 2 January 09:00 CST.
