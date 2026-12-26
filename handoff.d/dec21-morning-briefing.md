# Dec 21 overnight sprint & M1 re-eval (2026-12-21, agy)

## Merged to main (11 PRs, `59da0ea`, 0 open PRs)
- `#595` (`#535`): CPU-only `mentat demo` TRY.md guidance.
- `#596` (`#495`): WSL/Windows interop & `wsl -u` always-ask + Shai-Hulud hardening.
- `#598` (`#597`): Sealed bench task clones + missing-dir guard.
- `#599` (`#485`): `ctxguard` pre-call budget & `verify_reply` on all 6 paths.
- `#601` (`#600`): Atomic VSIX write fixing pytest-xdist `BadZipFile` flake.
- `#602` (`#534`), `#603` (`#531`), `#604` (`#532`): Windows/WSL setup (`uv tool install`, AlmaLinux `almalinux10-rhel`, skip WSL ext reinstall).
- `#607` (`#605`): M1 P0 fixes (length-cut overflow, `num_predict<=9600`, calibration EMA, SWA arg-trim, `LoopGuard` reset in `churn.py`, `replace_lines` re-indent, dirty-stop retry).
- `#608` (`#606`): Dotted `module.symbol` localise + `<2ms` AST export gate (`checks.verify_exports`).
- `#609` (`#580`): KiroCrew `~/.kiro/crew/` (`KIROCREW_HOME`) + `~/.kiro/agents/*.json` MCP discovery.

## Local branches ready
- `agy/wide-chat` (`2ef6e45`, `#526`): Carbon High approved, 1224 pytest + 74/74 uicheck + 3/3 real VS Code (`--my-profile`) + `approved.json` (`ui-approved` label ready). Push blocked only by the maintainer's PC's `/tmp` user quota (`<8 MB` free from desktop apps).
- `agy/ui-mockup-proposals` (`93ac7bf`): All 4 user-approved UI proposals (`active-turn`, `wide-chat`, `status-unified`, `worker-unified`); other 3 held post-M1.

## Vast M1 evals (credit `$17.46`)
- `m1-ho-s42` (`$0.48`, aborted -> `#598`), `m1-ho-c42` (`$1.18`, `3/15` -> autopsy -> `#607`+`#608`).
- Paired `--hinge` on `00710b3` (plan `9aa1c5f9cf`, `$1.14`, destroyed): `m1h-base-s42` (`5/10`, 0 overflows, 3 compacts, `$0.51`) beat `m1h-full-s42` (`REPOMAP+nemotron`, `4/10`, 6 compacts, `$0.63`).
- Running: `m1d-s42` (plan `09e8512d26`, `67111383`, `--heldout --limit 600`, default config, cap `$1.60`). If `>=5/15` & 0 overflows, launch `m1d-s43..s46`.
