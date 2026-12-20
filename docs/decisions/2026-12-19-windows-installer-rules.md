# Windows installer: one distro, no passwordless sudo, never unregister

Date: 2026-12-19

**Decision:** Install into the existing Ubuntu; with no distro, show a short menu (Ubuntu preselected, AlmaLinux 10 as the second choice, labelled "RHEL (AlmaLinux 10, free and compatible)" at the person's request; Enter = Ubuntu, no terminal = Ubuntu, `MENTAT_DISTRO` picks by name; `--yes` in a terminal still asks, because `MENTAT_YES=1` lingers in a PowerShell window, and every path that does not ask prints why). An existing Ubuntu is reused first, then an existing RHEL-family distro (#502). No migration or copying between distros. mentat never runs `wsl --unregister` or resets a distro, it only prints the manual command. No NOPASSWD sudo: root steps run through `wsl -u root` (probed first, sudo fallback). Success is judged by what exists (distro listed, user present), never by an exit code. No company DNS addresses or domains in the repo, tests, docs, commits or PR text: use `<company-dns-ip>` and `<company.domain>`.

**Why:** The sudo password is a second gate for the model. The person's laptop sits behind a company VPN and runs real work in WSL, so a wrong guess there costs hours. One distro keeps the install to one path.

**Links:** Issues 487, 489, 498, 502; PRs 490, 499
