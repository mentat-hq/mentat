# windows installer (2026-12-19, claude)
Done: merged 482 (git in WSL), 490 (install.ps1, WSL internet preflight, DNS fix, root via wsl -u root), 491, 492. Checked by tests/test_mentat.py plus the person's laptop runs.
Merged since: 499 (Ubuntu via --no-launch, installer makes the user, success judged by the distro existing), 506 (setup --fresh, repair = rerun). Open: #502 PR A (reuse existing Ubuntu*). 497 (backlog cleanup). Draft 494 (SCHEMA_CALLS experiment).
Next, one small PR at a time, Fable feedback pass on each diff:
2. (done in PR A) reuse an existing Ubuntu*: WSL default, else Ubuntu, else newest Ubuntu-*.
3. #502 PR B: os-release family (apt+sudo vs dnf+wheel), dnf git, probe without python3, reuse RHEL.
4. #500 hardening: tagged release, SHA256, script wrapped in a function.
Parked: #501 (generic WSL bootstrap), LoRA, #9, #295, #378. Related: #493 tier mismatch, #495 always-ask wsl.exe.
Test: person runs from the claude/wsl-network branch on a Windows laptop (WSL, VPN DNS).
