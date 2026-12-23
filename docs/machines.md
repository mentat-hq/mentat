# Machines

- odin: Linux, RTX 4060 Ti 16 GB, 30 GB RAM. /tmp is RAM. Models: qwen3.8:27b-q3 (default),
  nemotron-3-nano:4b (reviewer). Don't run models over ~15 GB (gemma4:26b spilled 23% to RAM).
- Work PC: RTX A4000 16 GB, WSL2; ollama.com and Hugging Face blocked, Docker Hub allowed.
- Windows 11 VM giskard-win11 (libvirt), ssh helper ~/development/giskard-win11-vm/vmssh.
- Rented GPUs (Vast.ai, dev tooling only, never a user feature): `bench/remote/vast.py` on odin (API key
  there). Any agent may decide a test needs money, but nothing rents without the person's OK (except pre-approved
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
