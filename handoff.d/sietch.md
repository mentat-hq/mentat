# Sietch, the protection layer (Dec 25-26 2026)

What it is: README "Sietch, the protection layer". Code: `src/mentat/sietch.py` (what a command in the sandbox sees),
wired in `approvals.sandbox_argv`. Tests: `tests/test_sietch.py`.

- **Landed in order:** the send check fix (PR 1240), the sandbox half (this file), then the trusted sites half: `sites.py`,
  `plaincurl.py`, `mentat sietch sites`, the Security page in Settings and Trust site on the approval card.
- **Decided:** a plain git push, fetch or `gh` command runs beside the sandbox (`signin.py`), and what git, gh and ssh sign in
  with is hidden from the rest. `git pull` stays in the sandbox. No rerun of a failed command outside it. Lists stay in `access.json` (`sites`, `project_sites`). Only a plain `curl` skips the card for a trusted site.
- **Good to know:** after each command in the sandbox, `sietch.settle` turns off hooks and
  settings that start programs in a repository that the command made. What a project
  points at outside itself is looked up once and kept in `~/.local/share/mentat/sietch/`.
- **Setup:** `boxsetup.py` installs bubblewrap in `mentat setup`, `mentat update` and `mentat sietch on`. Where AppArmor
  blocks it (Ubuntu 24.04 outside WSL), setup and `mentat sietch on` ask, yes by default (the person, Dec 26 2026), and load only Ubuntu's profile for `bwrap`.
- **Setup's check (Dec 27 2026):** `sietch.gap()` runs a real command in a made-up home folder, in setup and `mentat doctor`.
  Below Linux 6.12 `scope.others()` looks for programs a command could reach. Ubuntu 24.04's kernel 6.8 stops while a screen
  runs, its `linux-generic-hwe-24.04` passes (both tried in a virtual machine).
- **What a command may see** is a list (`_OPEN`), and `tests/test_sietch_inventory.py` fails on anything new, also as root.
- **With real tools:** `sietch-attack.yml` is no required check. By January 11, 2027 it is gone if it failed for nothing more than
  twice, else it becomes one. A failure's names go to the maintainer, never into an issue or a pull request.
- **Next:** decide on the network limit by January 9; a log of what was blocked, without the text.
