# `mentat offline` is gone, with no new switch

Date: 2027-01-01

**Decision:** The command is removed. Someone who had it on gets `updateCheck` off and is told once. A failed download names the folder to copy, and one that mentat can do without is neither tried nor reported at every start.

**Why:** Beside Sietch, its name promised to block the internet. It only stopped mentat's own downloads and its question for updates, which has its own setting. Sietch covers the commands that mentat runs, not mentat's own downloads: those are for a firewall or the company's network to block.

**Links:** docs/offline.md, `src/mentat/settings.py` (`left_offline`), `src/mentat/cli.py` (`can_wait`)
