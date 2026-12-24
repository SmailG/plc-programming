# plc-programming (plugin source)

This repo is the source of a public Claude Code and Antigravity plugin.
This file is for people working on the repo; plugin users never see it.
Guidance for users goes in `skills/`.

@../CONTRIBUTING.md

## Easy to miss

- There are two hook files: `hooks/hooks.json` (Claude Code) and the root `hooks.json`
  (Antigravity). Check both when hook behaviour changes.
- Try changes with `claude --plugin-dir .`; an installed copy may be older.
- Before a PR, run the unit tests and `claude plugin validate . --strict`.
- Keep `CLAUDE.md` out of the repo root: strict validation fails on it.
