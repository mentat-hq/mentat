# Contributing to mentat

## Set up your machine
Follow [docs/maintainers.md](docs/maintainers.md): clone, run one check, fix what it lists.

## Keep PRs small
Small PRs get reviewed and merged faster, and they conflict less. Aim for under 800 new lines and 25 files
(tests, moved or deleted lines, lockfiles, generated files and snapshots don't count). Big feature? Land it as a series of small PRs, behind a
setting that is off until it's done. If a PR can't be split, say so in the PR and we'll review it as it is.

## Build for any hardware
Any machine can be gone tomorrow, the maintainer's own included. Avoid designs that only work on one machine or one kind
of hardware. If you need one, say why in the PR, and make sure mentat still works without it.

## Link the issue
Every PR says `Closes #N` or `Refs #N` (see the PR template). See AGENTS.md for how the agents here work.
