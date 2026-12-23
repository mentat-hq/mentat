# windows installer (2026-12-23, claude)
Done, all merged: Ubuntu or AlmaLinux menu, reuse of an existing distro, `setup --fresh`, the persistent `mentat` command (#531, #532, #534). Both distros worked on reshdesu's laptop on Dec 20.
#500 code: install.ps1 is one function called on its last line, checks the wheel's SHA256 before running it on Windows, and each release attaches its own install.ps1 (that release's wheel URL and SHA256 filled in) plus its hash in SHA256SUMS. Tests: fakes, plus a dry run of a real release in the Windows CI job. No full install on a real PC yet.
Next, needs a new release (reshdesu's yes for that version; push the tag from odin):
1. The latest release, v0.2.611, is from before the llama.cpp switch, so today's one-liner still installs the Ollama build while the docs describe llama.cpp.
2. When the release is out: check `irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1` works, then one docs PR (Closes #500) that moves the Windows line in README.md, docs/install.md and install.ps1's header to that URL and adds download, inspect, verify, run steps. Before the release that URL is a 404.
Open gap: the Linux side downloads the same wheel by URL without the hash check (setup_command in windows.py).
Never hand out a branch installer link: test with MENTAT_REF, and read the URL in a screenshot first.
Parked: LoRA, #9, #295, #378.
