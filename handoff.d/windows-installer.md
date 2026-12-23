# windows installer (2026-12-23, claude)
Done: #500. Each release attaches its own install.ps1, fixed to that release's wheel and SHA256; the docs point at `releases/latest/download/install.ps1`. install.ps1 is one function called on its last line. First such release: v0.2.705, the first with llama.cpp.
Before a release: `vast.py run --install-test` (docs/machines.md) on the exact commit. v0.2.705 passed all 7 steps on an RTX 4060 Ti.
Not tested: a full install on a real Windows PC since the llama.cpp switch. Next: reshdesu runs the front page's line on the laptop.
Open gap: the Linux side downloads the same wheel by URL without the hash check (setup_command in windows.py).
Never hand out a branch installer link: test with MENTAT_REF, and read the URL in a screenshot first.
Parked: LoRA, #9, #295, #378.
Linux: each release also attaches install.sh, pinned the same way, so Linux is one line too. The first release after v0.2.719 has it; only then change README.md and docs/install.md (404 before). Patch: /mnt/project-files/handoff/install-sh/. Not tested: a full install through it.
