# Windows installer: always prompt to choose WSL distro, defaulting to existing

Date: 2026-12-21

**Decision:** Windows `mentat setup` always shows a WSL distro picker when a terminal is attached, even when Ubuntu or a RHEL-family distro is already installed. Option 1 (default on Enter, and fallback when unattended or non-interactive) is the user's existing supported distro (via `pick_distro`, or Ubuntu if none exists). The menu also lists any other installed supported distros and offers to install RHEL (AlmaLinux 10, free and compatible) or Ubuntu when that family is not yet installed. `MENTAT_DISTRO` selects either an existing distro by name or a new install without prompting.

**Why:** Users who already have Ubuntu in WSL could not install `mentat` into a new RHEL-compatible (AlmaLinux 10) WSL distro through the Windows installer, because `pick_distro` silently reused Ubuntu and never reached the menu or `MENTAT_DISTRO`. Defaulting to what they have keeps Enter zero-friction while giving the user the final choice.

**Links:** Issue 620; supersedes the silent-reuse rule in [2026-12-19-windows-installer-rules.md](2026-12-19-windows-installer-rules.md)
