# WSL first run and AlmaLinux (2026-12-21, agy)
Done: setup creates its Linux user as UID 1000 and then does the distro's first plain `wsl -d X` launch quietly
(`windows.finish_first_run`), so AlmaLinux's "Please create a default UNIX user account" text never shows later.
Checked against AlmaLinux 10.3's real `/usr/lib/wsl/oobe` and Microsoft's WSL source (OOBE only for a plain launch).
The Linux half of setup passed end to end in the AlmaLinux 10.3 WSL rootfs under systemd (docker import of the .wsl).
Known gap: the quiet first launch only runs right after setup creates the user, so a rerun on a distro whose user
was made another way still shows the distro's own first-run text once (on purpose: it would run their login shell).
Next: one live run on Windows with AlmaLinux chosen in the picker; the person's failed run still needs its output.
