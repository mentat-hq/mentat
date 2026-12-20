# windows installer (2026-12-19, claude)
Done: merged 482, 490, 491, 492, 499 (Ubuntu via --no-launch, installer makes the user), 506 (setup --fresh; repair = rerun), 508 (reuse an existing Ubuntu*), 512 (Red Hat family: dnf, wheel, probe without python3, --exec). Checked by tests/test_mentat.py plus the person's laptop runs. Not yet run on real Red Hat.
Done too: 515 (distro menu: Enter = Ubuntu, 2 = AlmaLinux 10, MENTAT_DISTRO picks).
Menu skipped report (Dec 19 23:51 UTC): cause was the old test link .../claude/wsl-network/install.ps1, whose installer pinned that branch (pre-515 code). Branch deleted; menu confirmed on the person's laptop from main (0.2.504). Never hand out a branch installer link: test with MENTAT_REF, and read the URL in a screenshot first. PR 520 (hardening): --yes still asks in a terminal, each no-ask path prints why, install.ps1 names leftover MENTAT_* variables, menu option 2 reads "RHEL (AlmaLinux 10, free and compatible)". Typing 2 (AlmaLinux) end to end is not yet tested on real Windows.
Next, one small PR at a time, Fable feedback pass on each diff:
1. reshdesu hand-tests Ubuntu, AlmaLinux (wsl --install -d AlmaLinux-10) and neither; fix what breaks (first-run prompts, --exec, systemd on EL8).
2. Ubuntu launcher warning: create /var/log/upgrade-policy-changed.log as root in WSL setup + README note (wsl -d Ubuntu avoids the launcher).
3. #500 hardening: tagged release, SHA256, script wrapped in a function.
Parked: #501 (generic WSL bootstrap), LoRA, #9, #295, #378. Related: #493 tier mismatch, #495 always-ask wsl.exe.
Test branch history: claude/wsl-network is old; test from main.
