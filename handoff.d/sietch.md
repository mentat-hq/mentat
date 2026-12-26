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
- **Next:** a log of what was blocked, without the text; a
  `mentat doctor` check that tries the sandbox; cut the network except trusted sites; the check on searches (`private.py`) also
  for public posts with `gh`.
