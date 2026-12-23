# GPU queue on odin

odin has one GPU, shared by mentat, agy, Claude threads and benchmarks. Jobs take turns behind one lock file,
`~/.cache/mentat/gpu.lock`.

| What | How |
|---|---|
| See the queue | `mentat gpu` (`--json` for tools), `python3 ~/.cache/mentat/gpu_queue.py`, mentat's `gpu_status` tool, the GPU section of the panel's Overview (inbox icon in the mode strip, which also shows what is working, queued and waiting on you), or the "GPU queue" live page installed as a desktop app |
| Run a GPU job | `~/.cache/mentat/gpu-run.sh <name> <cmd>`: waits until llama.cpp has been quiet for 90 s and for 6 GB free RAM, then holds the lock while `<cmd>` runs. While it runs, a watcher stops the job and unloads the models when free RAM stays under 2 GB (`GPU_STOP_FREE_GB`), and notes it in `~/.cache/mentat/gpu-run.log`. The job runs in its own systemd scope, so running out of memory never takes down the app that started it |
| Install or update the scripts | `scripts/gpu-wait.sh --install` (copies by rename, so running copies are untouched) |

## Chats and jobs

mentat takes the lock itself for each call to llama.cpp (`src/mentat/gputurn.py`): it waits while a job holds it, and
passes when it runs inside that job. Once `gpu-run.sh` holds the lock, it unloads llama.cpp's models, so the job gets the
whole GPU. A chat in mentat's panel waits while a benchmark holds the GPU. Run `scripts/gpu-wait.sh --install` after updating.
