# GPU queue on odin

odin has one GPU, shared by mentat, agy, Claude threads and benchmarks. Jobs take turns behind one lock file,
`~/.cache/mentat/gpu.lock`.

| What | How |
|---|---|
| See the queue | `mentat gpu` (`--json` for tools), `python3 ~/.cache/mentat/gpu_queue.py`, mentat's `gpu_status` tool, the GPU section of the panel's Overview (inbox icon in the mode strip, which also shows what is working, queued and waiting on you), or the "GPU queue" live page installed as a desktop app |
| Run a GPU job | `~/.cache/mentat/gpu-run.sh <name> <cmd>`: waits for Ollama to go idle and for 6 GB free RAM, then holds the lock while `<cmd>` runs. While it runs, a watcher stops the job and unloads both engines' models when free RAM stays under 2 GB (`GPU_STOP_FREE_GB`), and notes it in `~/.cache/mentat/gpu-run.log`. The job runs in its own systemd scope, so running out of memory never takes down the app that started it |
| Install or update the scripts | `scripts/gpu-wait.sh --install` (copies by rename, so running copies are untouched) |
| Queue every Ollama call | `~/.cache/mentat/gpu-gate.sh on` / `off` / `status` (below) |

## llama.cpp

llama.cpp's server has no gate in front of it. mentat takes the lock itself for each call (`src/mentat/gputurn.py`), waits
while a job holds it, and passes when it runs inside that job. Before its model loads, it unloads Ollama's idle ones.
`gpu-run.sh` does the reverse: once it holds the lock, it unloads llama.cpp's models. A job starts once llama.cpp has been
quiet for 90 s, like Ollama. A queued job uses the machine's engine (llama.cpp unless you chose Ollama), or the one it sets in `MENTAT_ENGINE`. Run `scripts/gpu-wait.sh --install` after updating.

## The Ollama gate

`gpu-run.sh` only helps when a caller remembers to use it. The gate (`src/mentat/gpugate.py`) makes every
caller take its turn: with it on, Ollama listens on 127.0.0.1:11433 and the gate on 127.0.0.1:11434, where all
clients already point. It passes each connection through byte for byte; model calls (`/api/generate`,
`/api/chat`, `/api/embed`, `/v1/*completions`, ...) first wait for the GPU lock, first come first served among
the gate's callers. Anything already running under the lock (a `gpu-run.sh` job and everything it starts, such
as the mentat a benchmark drives) goes straight through, so a job never waits for itself. A caller that hangs
up while queued leaves the queue. Queued calls show in `mentat gpu` and the panel as "Ollama call, waits its
turn".

`gpu-gate.sh on` and `off` restart Ollama, so they queue like any job and hold the lock while they switch: no
running job is cut off. What they change:

- `/etc/systemd/system/ollama.service.d/zz-gpu-gate.conf`: `OLLAMA_HOST=127.0.0.1:11433` (sudo)
- `~/.config/systemd/user/mentat-gpu-gate.service`: the gate, started at login

`off` removes both and restarts Ollama on 11434.

Fail-safe: the gate's service restarts 2 s after any exit, and systemd's watchdog restarts it if its own
`/gate-health` stops answering for 30 s. While the gate is down, mentat (agent and orchestrator) notices within
10 s that 11434 is closed, says "GPU gate not answering: talking to Ollama directly" once, and uses 11433 until
the gate is back. `gpu-gate.sh unit` rewrites the service file; it queues and holds the lock while it restarts
the gate, so no call is cut off. The gate starts at login (no linger), so before login only mentat's fallback
reaches Ollama. Note that a chat in mentat's panel also waits while a
benchmark holds the GPU.
