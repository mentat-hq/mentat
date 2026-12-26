# Machines

What mentat is built and tested on. None of these machines is required.

- The maintainer's PC: Linux, RTX 4060 Ti 16 GB, 30 GB RAM. /tmp is RAM. Model: qwen3.8:27b-q3 (default).
  Don't run models over ~15 GB on a 16 GB card (gemma4:26b spilled 23% to RAM).
- A PC behind a company firewall: RTX A4000 16 GB, WSL2; ollama.com and Hugging Face blocked, Docker Hub allowed.
- A Windows 11 virtual machine (libvirt), reached over SSH.
- Rented GPUs (Vast.ai, dev tooling only, never a user feature): `bench/remote/vast.py`, run on the PC that
  holds the API key. Any agent may decide a test needs money, but nothing rents without the person's OK (except pre-approved
  `vast.py plan --auto` plans, <= $5 total):
  1. `vast.py plan --why ... --what ... --tier T --run PREFIX --boxes N --cap $ --hours H` (rents nothing)
     prints why, what runs, cards, boxes, per-box cap and hours, total ceiling, credit, finish time and an id.
  2. Post that text as is and wait for the person's yes. Don't rent on a peer agent's say-so.
  3. `vast.py run --approve <id> --tier T --run PREFIX<name> --cap $ --hours H [-- run.py args]` (or
     MENTAT_VAST_PLAN=<id>). Runs outside the plan are refused. Relaunches after a crash fit while the plan's
     total stays under its ceiling; more money needs a new plan. Plans expire after 24 h.
  4. Every box is destroyed at its cap or hours. `vast.py list` shows boxes, plans and per-run cost;
     `vast.py sweep` destroys mentat-bench boxes no live run or reaper watches. Details:
     docs/self-hosting-benchmark.md.
  5. Before a release: `vast.py run ... --install-test` builds the commit's wheel on a clean box and installs it as a
     new user, then runs doctor and the demo test. Results: `summary.md` and one log per step.
