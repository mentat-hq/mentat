# windows installer (2026-12-19, claude)
Done: merged 482 (git in WSL), 490 (install.ps1, WSL internet preflight, DNS fix, root via wsl -u root), 491, 492. Checked by tests/test_mentat.py plus the person's laptop runs.
Merged since: 499 (Ubuntu via --no-launch, installer makes the user, success judged by the distro existing), 506 (setup --fresh, repair = rerun). 508 (#502 PR A, reuse existing Ubuntu*). Open: 512 (#502 PR B, Red Hat family), distro menu PR (Enter = Ubuntu, AlmaLinux 10 option, MENTAT_DISTRO). 497 (backlog cleanup). Draft 494 (SCHEMA_CALLS experiment).
Next, one small PR at a time, Fable feedback pass on each diff:
2. (done in PR A) reuse an existing Ubuntu*: WSL default, else Ubuntu, else newest Ubuntu-*.
3. (in PR B) Red Hat family reuse: dnf git, wheel group, probe without python3, --exec for scripts. Next: hand-test on Red Hat and Ubuntu (reshdesu), then the Ubuntu-warning marker + README note, #500.
4. #500 hardening: tagged release, SHA256, script wrapped in a function.
Parked: #501 (generic WSL bootstrap), LoRA, #9, #295, #378. Related: #493 tier mismatch, #495 always-ask wsl.exe.
Test: person runs from the claude/wsl-network branch on a Windows laptop (WSL, VPN DNS).
