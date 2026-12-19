# windows installer (2026-12-19, claude)
Done: merged 482 (git in WSL), 490 (install.ps1, WSL internet preflight, DNS fix, root via wsl -u root), 491, 492. Checked by tests/test_mentat.py plus the person's laptop runs.
Open: PR 499 (Ubuntu via --no-launch, user made by the installer, success judged by the distro existing; Closes #498, auto-merge armed). 497 (backlog cleanup). Draft 494 (SCHEMA_CALLS experiment).
Next, one small PR at a time, Fable feedback pass on each diff:
1. Repair/fresh for install.ps1: repair re-runs setup and never touches a working resolv.conf, .wslconfig keys, models or user; fresh = `mentat uninstall --models` then setup, typed "fresh", never under -Yes.
2. #502 PR A: reuse an existing Ubuntu* (WSL default, else Ubuntu, else newest Ubuntu-*), pass the name through windows.py and cli.py.
3. #502 PR B: os-release family (apt+sudo vs dnf+wheel), dnf git, probe without python3, reuse RHEL.
4. #500 hardening: tagged release, SHA256, script wrapped in a function.
Parked: #501 (generic WSL bootstrap), LoRA, #9, #295, #378. Related: #493 tier mismatch, #495 always-ask wsl.exe.
Test: person runs from the claude/wsl-network branch on a Windows laptop (WSL, VPN DNS).
