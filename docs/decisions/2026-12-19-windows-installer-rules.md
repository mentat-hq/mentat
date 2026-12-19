# Windows installer: one distro, no passwordless sudo, never unregister

Date: 2026-12-19. Decided by reshdesu.

- Install into the existing Ubuntu; with no distro, install Ubuntu with no prompt. Reuse an existing RHEL-family distro later (#502). No migration or copying between distros (too much work, kiss).
- mentat never runs `wsl --unregister` or resets a distro. It only prints the manual command.
- No NOPASSWD sudo: the sudo password is a second gate for the model. Root steps run through `wsl -u root` (probed first, sudo fallback).
- Success is judged by what exists (distro listed, user present), never by an exit code.
- No company DNS addresses or domains in the repo, tests, docs, commits or PR text: use `<company-dns-ip>` and `<company.domain>`.
- Issue labels are replaced by Type and fields (only `parked` stays).

Why: the person's laptop sits behind a company VPN and runs real work in WSL; a wrong guess there costs hours. Links: #487, #489, #498, #502, PRs 490, 499.
